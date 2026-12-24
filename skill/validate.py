#!/usr/bin/env python3
"""Deep-merge every *.json under global/ theme/ component/, then resolve every alias.
Fails on a dangling ref, a global token that aliases anything (global is the source of
truth and never points out), a theme/component token that stores a raw value (they only
alias), a reference cycle (a token must never resolve back to itself, directly or
through a chain), a color token under component (looks live in theme), a non-factual
scale key (global.size-unit.12 must be 12px), theme and size modes mixed in one token,
a $value that doesn't mirror the default mode (light / medium), a global token carrying
a theme or size mode (a mode on a global token is a brand or a platform; $value is the default),
brand and platform modes mixed in one global token, a brand, platform or combined mode (ocean-dark) on a theme/component token, a $type that is not a DTCG
type (spacing), a component token outside a component folder (component.radius), a top-level group other than global /
theme / component, a theme token aliasing a component token, a component token whose alias
chain ends in a colour (whatever $type it declares), a State (hover, disabled) that is not the last level, an Element named by
context plus type (sidebar-text, badge-color), a value in the DTCG draft string notation ("16px", "#fff":
DTCG 2025.10 wants { value, unit } and a colour object — migrate.py rewrites a tree), an sRGB hex that
disagrees with its components (components is the colour, hex its fallback), a mode named after a layout or screen
(tablet, dashboard), a Global last level that names a value instead of a step or role
(size-unit.small, duration.fast, color.white, color.indigo, color.raw.2563eb), a theme aliasing a theme
token or a component aliasing a component token, a theme mode on a component token or a size mode on a
theme token, a theme/component name over five levels, a DTCG 2025.10 shape or unit
broken anywhere (inside a shadow too; a $type set on a group applies to its tokens), a value two
files set differently (a brand file and color.json both setting ocean on one step), or a root
that holds no tokens at all.
A mode word appearing in a token path is fine — it can be a Classifier/Identifier naming
a look or context slot.
Reads <root>/*/**/*.json plus a single-file root (tokens.json / *.tokens.json).
Run: python3 validate.py [token-root] (defaults to the script's folder)
     python3 validate.py --selftest
     python3 validate.py --article <file or URL>   (every rules.md quote and section link still in the article?)"""
import json, re, sys, pathlib

def article_quotes(rules_text):
    """(rule id, quote) for every "…" in the Quote column of rules.md; a quote cut with ' … ' gives one part each."""
    out = []
    for line in rules_text.splitlines():
        m = re.match(r"\| (\w+\d) \|", line)
        if m:
            for q in re.findall(r'"([^"]+)"', line.split("|")[3]):
                out += [(m.group(1), p.strip()) for p in q.split("…") if p.strip()]
    return out

def article_text(html):
    """Text nodes outside <script>/<style>, joined with nothing, whitespace collapsed."""
    from html.parser import HTMLParser
    class P(HTMLParser):
        skip, parts = 0, []
        def handle_starttag(self, t, a): self.skip += t in ("script", "style")
        def handle_endtag(self, t): self.skip -= t in ("script", "style")
        def handle_data(self, d): self.skip or self.parts.append(d)
    p = P(); p.parts = []; p.feed(html)
    return re.sub(r"\s+", " ", "".join(p.parts))

def article_missing(rules_text, html):
    text = article_text(html)
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    return [f"{r}: quote not in the article: {q}" for r, q in article_quotes(rules_text) if q not in text] \
        + [f"[{label}]: no such section in the article: #{a}" for label, a in re.findall(r"^\[([^\]]+)\]: \S+#(\S+)", rules_text, re.M) if a not in ids]

HERE = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else pathlib.Path(__file__).parent
REF = re.compile(r"^\{([^}]+)\}$")
MODE = "com.buninux.mode"   # $extensions key holding per-mode values (DTCG asks for a vendor-specific key)
# DTCG 2025.10 units per $type
UNITS = {"dimension": {"px", "rem"}, "duration": {"ms", "s"}}
# DTCG Format Module 2025.10 types; GTC invents none (rules.md GL2)
DTCG_TYPES = {"color", "dimension", "fontFamily", "fontWeight", "duration", "cubicBezier", "number",
              "strokeStyle", "border", "transition", "shadow", "gradient", "typography"}
FONT_WEIGHTS = {"thin", "hairline", "extra-light", "ultra-light", "light", "normal", "regular", "book", "medium",
                "semi-bold", "demi-bold", "bold", "extra-bold", "ultra-bold", "black", "heavy", "extra-black", "ultra-black"}

def bad_shape(t, v):
    """True when a raw value is not the DTCG 2025.10 shape of its $type (aliases always pass)."""
    if isinstance(v, str) and REF.match(v): return False
    if t == "shadow":
        return any(not isinstance(s, dict) or bad_shape("color", s.get("color"))
                   or any(bad_shape("dimension", s.get(k)) for k in ("offsetX", "offsetY", "blur", "spread"))
                   for s in (v if isinstance(v, list) else [v]))
    if t in UNITS:
        return not (isinstance(v, dict) and isinstance(v.get("value"), (int, float)) and v.get("unit") in UNITS[t])
    if t == "color":
        return not (isinstance(v, dict) and "colorSpace" in v and isinstance(v.get("components"), list))
    if t == "cubicBezier":
        return not (isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v))
    if t == "fontWeight":
        return not ((isinstance(v, (int, float)) and 1 <= v <= 1000) or v in FONT_WEIGHTS)
    return False

def hex_off(t, v):
    """The components an sRGB hex stands for, when the stored components say another colour (else None).
    DTCG 2025.10: components is the colour, hex only its fallback, so the two must agree."""
    if t != "color" or not isinstance(v, dict) or v.get("colorSpace") != "srgb": return None
    h, c = v.get("hex"), v.get("components")
    if not (isinstance(h, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", h) and isinstance(c, list) and len(c) == 3
            and all(isinstance(x, (int, float)) for x in c)): return None
    want = [round(int(h[i:i + 2], 16) / 255, 4) for i in (1, 3, 5)]
    want = [int(x) if x == int(x) else x for x in want]
    return want if [round(x * 255) for x in c] != [round(x * 255) for x in want] else None

def deep_merge(dst, src, clashes=None, path=()):
    """Files merge into one tree; a key two files set to different values is a clash (one would be lost)."""
    for k, v in src.items():
        whole = k == "$value" or path[-1:] == (MODE,)   # a value is one unit: a colour object clashes once, not per field
        if isinstance(v, dict) and isinstance(dst.get(k), dict) and not whole:
            deep_merge(dst[k], v, clashes, path + (k,))
        else:
            if clashes is not None and k in dst and dst[k] != v: clashes.append(".".join(path + (k,)))
            dst[k] = v

def load(errors=None):
    merged = {}
    for f in sorted([*HERE.glob("*/**/*.json"), *HERE.glob("tokens.json"), *HERE.glob("*.tokens.json")]):
        clashes = []
        deep_merge(merged, json.loads(f.read_text()), clashes)
        if errors is not None:
            errors += [f"set in two files with different values, one is lost ({f.relative_to(HERE)} and an earlier file): {c}" for c in clashes]
    return merged

def walk(node, path, tokens, raws, nodes, typ=None):
    if isinstance(node, dict):
        typ = node.get("$type", typ)   # DTCG: a $type on a group applies to every token under it
    if isinstance(node, dict) and "$value" in node:
        refs = []
        def grab(v):
            m = REF.match(v) if isinstance(v, str) else None
            if m:
                refs.append(m.group(1))
            else:
                raws.setdefault(".".join(path), []).append(v)
        grab(node["$value"])
        for mv in node.get("$extensions", {}).get(MODE, {}).values():
            grab(mv)
        tokens[".".join(path)] = refs
        nodes[".".join(path)] = {**node, "$type": typ} if typ else node
        return
    if isinstance(node, dict):
        for k, v in node.items():
            if k.startswith("$"): continue
            walk(v, path + [k], tokens, raws, nodes, typ)

THEME_MODES = {"light", "dark", "high-contrast"}
PLATFORM_MODES = {"ios", "android"}   # modes of Global, beside brands
SIZE_MODES = {"2xsmall", "xsmall", "small", "medium", "large", "xlarge", "2xlarge"}
GROUPS = ("global", "theme", "component")
# in Global the Element slot is the token type's subgroup (rules.md GL1)
GLOBAL_SUBGROUPS = {"color", "typography", "effects", "radius", "border", "size-unit", "motion", "z-index"}
# Limit: a mode named by layout or screen can only be caught by a word list; the rule pass
# (:audit `role-based names`) covers the names this list does not know
# the states the article names (default, hover, active, disabled) plus focus / pressed; a default
# variant is a Classifier named `primary` / `base`, never `default`
STATES = {"default", "hover", "active", "focus", "disabled", "pressed"}
# Limit: a context-plus-type Element (sidebar-text, badge-color) is caught by its last word; one that ends
# in another element (card-badge) cannot be told from alert-dialog here and is left to the rule pass
TYPE_WORDS = {"color", "typography", "text", "spacing", "size", "radius", "border", "surface", "icon", "shadow", "font"}
LAYOUT_MODES = {"phone", "tablet", "mobile", "desktop", "expanded", "marketing", "dashboard"}
# Global scales whose last level is the value itself (global.size-unit.12 = 12px); `12-8` = 12.8px, `-0-2` = -0.2
# (rules.md GL6: a size is named by its value; only what can't be — a colour, a shadow, a curve — takes a step or role)
FACTUAL = ("global.size-unit.", "global.radius.", "global.border.", "global.typography.font-size.", "global.color.opacity.",
           "global.typography.line-height.", "global.typography.letter-spacing.", "global.typography.font-weight.",
           "global.motion.duration.")
FACTUAL_KEY = re.compile(r"-?\d+(-\d+)?")
MAX_LEVELS = 5   # Group, Element, Classifier, Identifier, State: a Theme or Component name takes up to five

def factual(name, t, v, n):
    """True when a raw value equals what its factual key says (duration keys are ms)."""
    if t == "dimension": return v == {"value": n, "unit": "px"}
    if t == "duration": return isinstance(v, dict) and v.get("value", 0) * (1000 if v.get("unit") == "s" else 1) == n
    if t == "number": return v == (n / 100 if ".opacity." in name else n)
    if t == "fontWeight": return v == n
    return True
FACTUAL_ROLES = {"full"}   # radius.full = a pill
# Limit: a colour named by its value is caught by CSS/Tailwind hue words and hex; a rarer colour
# word (salmon, khaki) is left to the :audit rule pass `value-named global`
COLOR_WORDS = {"white", "black", "transparent", "gray", "grey", "slate", "zinc", "neutral", "stone", "red", "orange",
               "amber", "yellow", "lime", "green", "emerald", "teal", "cyan", "sky", "blue", "indigo", "violet",
               "purple", "fuchsia", "pink", "rose", "brown", "navy", "maroon", "olive", "silver", "gold", "magenta"}
HEX_KEY = re.compile(r"(?=.*[a-f])[0-9a-f]{6}([0-9a-f]{2})?")

def check(data):
    tokens, raws, nodes = {}, {}, {}
    for k, v in data.items():
        walk(v, [k], tokens, raws, nodes)

    errors = []
    if not tokens:
        return tokens, [f"no tokens found under {HERE} (expected global/ theme/ component/ folders, or tokens.json)"]
    for k in data:
        if k not in GROUPS and not k.startswith("$"):
            errors.append(f"unknown group (every token starts with global / theme / component): {k}")
    for name, refs in tokens.items():
        for r in refs:
            if r not in tokens:
                errors.append(f"dangling ref: {name} -> {{{r}}}")
            elif name.startswith("global."):
                errors.append(f"global aliases out (forbidden): {name} -> {{{r}}}")
            elif name.startswith("theme.") and r.startswith("component."):
                errors.append(f"theme aliases component (forbidden): {name} -> {{{r}}}")
            elif name.split(".")[0] == r.split(".")[0]:
                errors.append(f"{r.split('.')[0]} aliases {r.split('.')[0]} (alias Global; a Component may route through Theme): {name} -> {{{r}}}")
    # Limit: raws also holds global $values (raw by design); filter them out here rather than branch in walk()
    for name, vals in raws.items():
        if not name.startswith("global."):
            for v in vals:
                errors.append(f"raw value in theme/component (forbidden): {name} = {json.dumps(v)}")

    # GTC model rules the merged tree can answer mechanically
    brands = {m for n, nd in nodes.items() if n.startswith("global.") for m in nd.get("$extensions", {}).get(MODE, {})} - THEME_MODES - SIZE_MODES - LAYOUT_MODES - PLATFORM_MODES
    def reaches_color(n, seen=()):
        return any(r in nodes and r not in seen and (nodes[r].get("$type") == "color" or reaches_color(r, seen + (n,)))
                   for r in tokens.get(n, []))
    for name, node in nodes.items():
        modes = node.get("$extensions", {}).get(MODE, {})
        key = name.rsplit(".", 1)[-1]
        if "mode" in node.get("$extensions", {}):
            errors.append(f"draft-format modes ($extensions.mode; DTCG 2025.10 keeps them under {MODE} — run `python3 migrate.py .`): {name}")
        for v in [node["$value"], *modes.values()]:
            if bad_shape(node.get("$type"), v):
                errors.append(f"not a DTCG 2025.10 {node['$type']} value (run `python3 migrate.py .`): {name} = {json.dumps(v)}")
            elif hex_off(node.get("$type"), v):
                errors.append(f"hex and components disagree (DTCG reads components; for {v['hex']} use {hex_off(node.get('$type'), v)}): {name}")
        if node.get("$type") not in DTCG_TYPES | {None}:
            errors.append(f"not a DTCG type (GTC invents none): {name} [$type {node['$type']}]")
        if name.startswith("component.") and len(name.split(".")) < 3:
            errors.append(f"component token outside a component folder (component.<component>.<token>): {name}")
        el = (name.split(".") + [""])[1]
        if name.startswith("global.") and el not in GLOBAL_SUBGROUPS:
            errors.append(f"global level 2 is not a token-type subgroup ({', '.join(sorted(GLOBAL_SUBGROUPS))}): {name}")
        if not name.startswith("global.") and "-" in el and el.rsplit("-", 1)[-1] in TYPE_WORDS:
            errors.append(f"element named by context, not design role (make the part a level: {el.replace('-', '.')}): {name}")
        for seg in set(name.split(".")[:-1]) & STATES:
            errors.append(f"state is not the last level (State always comes last): {name} [{seg}]")
        if name.startswith("component.") and node.get("$type") == "color":
            errors.append(f"color token in component (looks live in theme): {name}")
        elif name.startswith("component.") and reaches_color(name):
            errors.append(f"component token resolves to a colour (looks live in theme): {name}")
        for m in modes.keys() & LAYOUT_MODES:
            errors.append(f"mode named by layout or screen (name modes by design role): {name} [{m}]")
        # a Global last level is the value (size-unit.12), a step (base.0) or a role (brand) — never a value's name
        if name.startswith(FACTUAL) and not name.startswith("global.border.style.") and not FACTUAL_KEY.fullmatch(key) and key not in FACTUAL_ROLES:
            errors.append(f"global key names a value, not the value itself (global.size-unit.12 = 12px): {name}")
        if name.startswith("global.color.") and ".opacity." not in name and (key in COLOR_WORDS or HEX_KEY.fullmatch(key)):
            errors.append(f"global key names a value, not a step or role (global.color.base.0, global.color.brand): {name}")
        # effects keys (shadow.1…3, blur.1…3) are elevation steps, not factual px
        if name.startswith("global.") and FACTUAL_KEY.fullmatch(key) and not name.startswith("global.effects.") \
                and (name.startswith(FACTUAL) or node.get("$type") == "dimension"):
            n = float(key[0] + key[1:].replace("-", "."))
            n = int(n) if n.is_integer() else n
            for v in [node["$value"], *modes.values()]:  # a brand value on a factual key must be factual too
                if not factual(name, node.get("$type"), v, n):
                    errors.append(f"scale key not factual: {name} = {json.dumps(v)} (the key {key} is the value)")
        if not name.startswith("global.") and len(name.split(".")) > MAX_LEVELS:
            errors.append(f"more than {MAX_LEVELS} levels (Group, Element, Classifier, Identifier, State): {name}")
        # theme modes live in Theme, size modes in Component; a structural value that switches on the theme routes through Theme
        if name.startswith("component.") and modes.keys() & THEME_MODES:
            errors.append(f"theme mode on a component token (route through Theme: {name} -> {{theme.{name.split('.', 1)[1]}}}): {name}")
        if name.startswith("theme.") and modes.keys() & SIZE_MODES:
            errors.append(f"size mode on a theme token (size modes live in Component): {name}")
        # a mode on a global token is a brand or a platform; theme and size modes belong to theme.* / component.*
        if name.startswith("global.") and modes.keys() & (THEME_MODES | SIZE_MODES):
            errors.append(f"theme/size mode on a global token (global modes are brands and platforms): {name} [{', '.join(modes)}]")
        if name.startswith("global.") and modes.keys() & PLATFORM_MODES and modes.keys() & brands:
            errors.append(f"brand and platform modes mixed in one token (one of the two would win): {name} [{', '.join(modes)}]")
        for m in modes:
            if "-" in m and set(m.split("-")) & PLATFORM_MODES:
                errors.append(f"combined mode (platform is its own switch): {name} [{m}]")
        if not name.startswith("global."):
            # brand, platform, theme and size are independent switches: never a brand or platform on Theme/Component, never a combined mode
            for m in modes:
                if m in PLATFORM_MODES:
                    errors.append(f"platform mode on a {name.split('.')[0]} token (a platform is a mode of Global: set it on the Global token this one aliases): {name} [{m}]")
                elif m in brands:
                    errors.append(f"brand mode on a {name.split('.')[0]} token (a brand is a mode of Global): {name} [{m}]")
                elif "-" in m and set(m.split("-")) & {"light", "dark"}:
                    errors.append(f"combined mode (brand, theme and size never multiply): {name} [{m}]")
        if modes:
            if modes.keys() & THEME_MODES and modes.keys() & SIZE_MODES:
                errors.append(f"theme and size modes mixed in one token: {name} [{', '.join(modes)}]")
            default = modes.get("light", modes.get("medium"))
            if default is not None and node["$value"] != default:
                errors.append(f"$value does not mirror the default mode: {name} = {json.dumps(node['$value'])} vs {json.dumps(default)}")

    # cycle check: a token must never resolve back to itself (DFS over resolvable refs)
    WHITE, GREY, BLACK = 0, 1, 2
    state = {n: WHITE for n in tokens}
    def visit(n, stack):
        state[n] = GREY
        for r in tokens.get(n, []):
            if r not in tokens:
                continue
            if state[r] == GREY:
                errors.append("cycle: " + " -> ".join(stack[stack.index(r):] + [r]))
            elif state[r] == WHITE:
                visit(r, stack + [r])
        state[n] = BLACK
    for n in tokens:
        if state[n] == WHITE:
            visit(n, [n])

    return tokens, errors

def main():
    clashes = []
    tokens, errors = check(load(clashes))
    errors = clashes + errors
    if errors:
        print("\n".join(errors)); sys.exit(1)
    print(f"OK: {len(tokens)} tokens — aliases resolve, alias direction holds, no raw values in theme/component, "
          f"no cycles, no component colors, scale keys factual, one mode type per token, $value mirrors default mode.")

def selftest():
    g = {"color": {"base": {"1": {"$type": "color", "$value": {"colorSpace": "srgb", "components": [1, 1, 1], "hex": "#ffffff"}}}},
         "radius": {"8": {"$type": "dimension", "$value": {"value": 8, "unit": "px"}}}}
    al = lambda t, v, modes=None: {"$type": t, "$value": v, **({"$extensions": {MODE: modes}} if modes else {})}
    bad = {
        "unknown group": {"global": g, "brandx": {"login": al("color", "{global.color.base.1}")}},
        "theme aliases component": {"global": g, "component": {"b": {"radius": al("dimension", "{global.radius.8}")}},
                                    "theme": {"card": {"surface": al("dimension", "{component.b.radius}")}}},
        "resolves to a colour": {"global": g, "component": {"b": {"fill": al("dimension", "{global.color.base.1}")}}},
        "mode named by layout": {"global": g, "theme": {"a": al("color", "{global.color.base.1}",
                                 {"light": "{global.color.base.1}", "dashboard": "{global.color.base.1}"})}},
        "state is not the last level": {"global": g, "theme": {"button": {"hover": {"surface": al("color", "{global.color.base.1}")}}}},
        "element named by context": {"global": g, "theme": {"sidebar-text": {"default": al("color", "{global.color.base.1}")}}},
        "hex and components disagree": {"global": {"color": {"base": {"1": {"$type": "color",
                                        "$value": {"colorSpace": "srgb", "components": [1, 1, 1], "hex": "#000000"}}}}}},
        "not a DTCG 2025.10 dimension": {"global": {**g, "border": {"1": {"$type": "dimension", "$value": "1px"}}}},
        "draft-format modes": {"global": g, "theme": {"a": {"$type": "color", "$value": "{global.color.base.1}", "$extensions": {"mode": {"dark": "{global.color.base.1}"}}}}},
        "scale key not factual": {"global": {**g, "border": {"2": {"$type": "dimension", "$value": {"value": 1, "unit": "px"}}}}},
        "no tokens found": {},
        "not a token-type subgroup": {"global": {**g, "primary": {"color": g["color"]["base"]["1"]}}},
        "names a value, not the value": {"global": {**g, "size-unit": {"small": al("dimension", {"value": 12, "unit": "px"})}}},
        "names a value, not a step": {"global": {"color": {"white": g["color"]["base"]["1"]}}},
        "not a DTCG 2025.10 shadow": {"global": {**g, "effects": {"shadow": {"1": al("shadow", {"color": "#000", "offsetX": "0px",
                                      "offsetY": "1px", "blur": "2px", "spread": "0px"})}}}},
        "not a DTCG 2025.10 dimension value": {"global": {**g, "blur": {"1": al("dimension", {"value": 4, "unit": "em"})}}},
        "component token resolves to a colour (looks live in theme): component.b.fill": {"global": {"color": {"$type": "color", "base": {"1": {"$value": g["color"]["base"]["1"]["$value"]}}}},
                                             "component": {"b": {"fill": {"$value": "{global.color.base.1}"}}}},
        "theme aliases theme": {"global": g, "theme": {"a": al("color", "{global.color.base.1}"), "b": al("color", "{theme.a}")}},
        "component aliases component": {"global": g, "component": {"b": {"r": al("dimension", "{global.radius.8}"), "s": al("dimension", "{component.b.r}")}}},
        "theme mode on a component token": {"global": g, "component": {"b": {"r": al("dimension", "{global.radius.8}", {"light": "{global.radius.8}", "dark": "{global.radius.8}"})}}},
        "size mode on a theme token": {"global": g, "theme": {"a": al("color", "{global.color.base.1}", {"small": "{global.color.base.1}", "medium": "{global.color.base.1}"})}},
        "more than 5 levels": {"global": g, "theme": {"button": {"primary": {"blue": {"alpha": {"x": {"hover": al("color", "{global.color.base.1}")}}}}}}},
        "names a value, not the value itself (global.size-unit.12 = 12px): global.typography.font-size.large":
            {"global": {**g, "typography": {"font-size": {"large": al("dimension", {"value": 18, "unit": "px"})}}}},
        "names a value, not the value itself (global.size-unit.12 = 12px): global.motion.duration.fast":
            {"global": {**g, "motion": {"duration": {"fast": al("duration", {"value": 100, "unit": "ms"})}}}},
        "not factual: global.typography.letter-spacing.-0-2": {"global": {**g, "typography": {"letter-spacing": {"-0-2": al("dimension", {"value": 0.2, "unit": "px"})}}}},
        "not factual: global.typography.font-weight.700": {"global": {**g, "typography": {"font-weight": {"700": al("fontWeight", 600)}}}},
        "raw value in theme/component": {"global": g, "theme": {"a": al("color", "#fff")}},
        "global aliases out": {"global": {**g, "radius": {"8": al("dimension", "{global.color.base.1}")}}},
        "theme/size mode on a global token": {"global": {**g, "radius": {"8": al("dimension", {"value": 8, "unit": "px"}, {"dark": {"value": 8, "unit": "px"}})}}},
        "brand mode on a theme token": {"global": {**g, "radius": {"8": al("dimension", {"value": 8, "unit": "px"}, {"ocean": {"value": 8, "unit": "px"}})}},
                                        "theme": {"a": al("color", "{global.color.base.1}", {"ocean": "{global.color.base.1}"})}},
        "platform mode on a theme token": {"global": g, "theme": {"a": al("color", "{global.color.base.1}", {"ios": "{global.color.base.1}"})}},
        "platform mode on a component token": {"global": g, "component": {"b": {"r": al("dimension", "{global.radius.8}", {"android": "{global.radius.8}"})}}},
        "brand and platform modes mixed": {"global": {**g, "typography": {"font-family": {"sans": al("fontFamily", "Inter", {"ocean": "Sora", "ios": "SF Pro"})}}}},
        "combined mode (platform": {"global": {**g, "typography": {"font-family": {"sans": al("fontFamily", "Inter", {"ocean-ios": "SF Pro"})}}}},
        "scale key not factual: global.radius.8": {"global": {**g, "radius": {"8": al("dimension", {"value": 8, "unit": "px"}, {"ios": {"value": 10, "unit": "px"}})}}},
        "not a DTCG type": {"global": {**g, "size-unit": {"8": al("spacing", {"value": 8, "unit": "px"})}}},
        "outside a component folder": {"global": g, "component": {"radius": al("dimension", "{global.radius.8}")}},
        "combined mode": {"global": g, "theme": {"a": al("color", "{global.color.base.1}", {"light": "{global.color.base.1}", "ocean-dark": "{global.color.base.1}"})}},
        "State always comes last): theme.button.default.primary": {"global": g, "theme": {"button": {"default": {"primary": al("color", "{global.color.base.1}")}}}},
    }
    covers = {"unknown group": "G1 G2", "state is not the last level": "L2", "State always comes last": "L2",
              "element named by context": "L5", "mode named by layout": "L5", "more than 5 levels": "L6",
              "not a token-type subgroup": "GL1", "not a DTCG type": "GL2", "raw value in theme/component": "GL5",
              "global aliases out": "GL5", "names a value": "GL6", "scale key not factual": "GL6", "not factual": "GL6",
              "theme/size mode on a global token": "GL7", "theme aliases component": "T1", "theme aliases theme": "T1",
              "size mode on a theme token": "T4", "brand mode on a theme token": "T4", "platform mode on a theme token": "T4",
              "platform mode on a component token": "C5", "brand and platform modes mixed": "GL7", "resolves to a colour": "C1",
              "component aliases component": "C2", "outside a component folder": "C4", "theme mode on a component token": "C5",
              "DTCG 2025.10": "F1", "draft-format modes": "F1", "combined mode": "M1",
              "hex and components disagree": "F1"}
    tested = {r for w, rs in covers.items() if any(w in b for b in bad) for r in rs.split()} | {"C3"}  # C3: the `ok` tree
    rules = pathlib.Path(__file__).with_name("rules.md")
    if rules.exists():
        need = set(re.findall(r"^\| (\w+\d) \|.*\| check[^|]*\|\s*$", rules.read_text(), re.M))
        assert need <= tested, f"check rules with no fixture: {sorted(need - tested)}"
        qs = article_quotes(rules.read_text())
        rows = [l.split("|") for l in rules.read_text().splitlines() if re.match(r"\| \w+\d \|", l) and l.count("|") == 7]
        assert len(rows) >= 30, "rules.md rows not parsed"
        bare = [c[1].strip() for c in rows if c[1].strip() not in {r for r, _ in qs} and not c[3].strip().startswith("repo rule")]
        assert not bare, f"rules with neither an article quote nor the `repo rule` mark: {bare}"
        links = dict(re.findall(r"^\[([^\]]+)\]: \S+?(?:#(\S+))?$", rules.read_text(), re.M))
        assert not (lost := {x for c in rows for x in re.findall(r"\[([^\]]+)\]", c[5])} - links.keys()), f"section links with no address: {lost}"
        page = "".join(f'<i id="{a}"></i>' for a in links.values() if a) + "<p>" + "</p><p>".join(q for _, q in qs) + "</p><script>x</script>"
        assert article_missing(rules.read_text(), page) == []
        assert article_missing(rules.read_text(), page.replace(qs[0][1], ""))[0].startswith(qs[0][0] + ":")
        assert article_missing(rules.read_text(), page.replace('id="modes"', "")) == ["[Token modes]: no such section in the article: #modes"]
    for want, data in bad.items():
        errs = check(data)[1]
        assert any(want in e for e in errs), (want, errs)
    ok = {"global": {**g, "typography": {"line-height": {"1-5": al("number", 1.5)}, "letter-spacing": {"-0-2": al("dimension", {"value": -0.2, "unit": "px"})},
                                         "font-weight": {"700": al("fontWeight", 700)}},
                     "motion": {"duration": {"150": al("duration", {"value": 0.15, "unit": "s"})}},
                     "effects": {"blur": {"1": al("dimension", {"value": 4, "unit": "px"}, {"ocean": {"value": 6, "unit": "px"}}),
                                          "2": al("dimension", {"value": 8, "unit": "px"}, {"ios": {"value": 20, "unit": "px"}, "android": {"value": 8, "unit": "px"}})}}},
          "theme": {"a": al("color", "{global.color.base.1}"), "b": {"weight": al("fontWeight", "{global.typography.font-weight.700}",
                    {"light": "{global.typography.font-weight.700}", "dark": "{global.typography.font-weight.700}"})}},
          "component": {"b": {"radius": al("dimension", "{global.radius.8}"), "weight": al("fontWeight", "{theme.b.weight}")}}}
    assert check(ok)[1] == [], check(ok)[1]
    clashes = []   # a brand file and color.json both setting ocean on one step
    deep_merge({"g": {"a": {"$value": 1, "$extensions": {MODE: {"ocean": {"hex": "#000000", "components": [0, 0, 0]}}}}}},
               {"g": {"a": {"$extensions": {MODE: {"ocean": {"hex": "#ffffff", "components": [1, 1, 1]}}}}}}, clashes)
    deep_merge({"g": {"a": {"$type": "color"}}}, {"g": {"a": {"$type": "color"}}}, clashes)   # same value twice is no clash
    assert clashes == ["g.a.$extensions.com.buninux.mode.ocean"], clashes
    print("selftest OK")

if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]: selftest(); sys.exit()
    if sys.argv[1:2] == ["--article"]:
        src = sys.argv[2] if len(sys.argv) > 2 else "https://buninux.com/design-tokens"
        if src.startswith("http"):
            import urllib.request
            html = urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "gtc-tokens"})).read().decode()
        else:
            html = pathlib.Path(src).read_text()
        miss = article_missing(pathlib.Path(__file__).with_name("rules.md").read_text(), html)
        print("\n".join(miss) or "article OK: every rules.md quote and section link is in the article")
        sys.exit(1 if miss else 0)
    main()
