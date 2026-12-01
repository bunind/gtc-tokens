#!/usr/bin/env python3
"""Deep-merge every *.json under global/ theme/ component/, then resolve every alias.
Fails on a dangling ref, a global token that aliases anything (global is the source of
truth and never points out), a theme/component token that stores a raw value (they only
alias), a reference cycle (a token must never resolve back to itself, directly or
through a chain), a color token under component (looks live in theme), a non-factual
scale key (global.size-unit.12 must be 12px), theme and size modes mixed in one token,
a $value that doesn't mirror the default mode (light / medium), a global token carrying
a theme or size mode (a mode on a global token is a brand; $value is the default brand),
a brand or combined mode (ocean-dark) on a theme/component token, or a colour ramp mixing
two step-key schemes (red.1 … 5 beside red.600), a top-level group other than global /
theme / component, a theme token aliasing a component token, a component token whose alias
chain ends in a colour (whatever $type it declares), a State (hover, disabled) that is not the last level, an Element named by
context plus type (sidebar-text, badge-color), a value in the DTCG draft string notation ("16px", "#fff":
DTCG 2025.10 wants { value, unit } and a colour object — migrate.py rewrites a tree), a mode named after a layout or screen
(tablet, dashboard), or a root that holds no tokens at all.
A mode word appearing in a token path is fine — it can be a Classifier/Identifier naming
a look or context slot.
Reads <root>/*/**/*.json plus a single-file root (tokens.json / *.tokens.json).
Run: python3 validate.py [token-root] (defaults to the script's folder)
     python3 validate.py --selftest"""
import json, re, sys, pathlib

HERE = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else pathlib.Path(__file__).parent
REF = re.compile(r"^\{([^}]+)\}$")
MODE = "com.buninux.mode"   # $extensions key holding per-mode values (DTCG asks for a vendor-specific key)
# DTCG 2025.10 value shapes: the keys a raw value of that $type must carry
SHAPE = {"dimension": ("value", "unit"), "duration": ("value", "unit"), "color": ("colorSpace", "components")}

def deep_merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            deep_merge(dst[k], v)
        else:
            dst[k] = v

def load():
    merged = {}
    for f in sorted([*HERE.glob("*/**/*.json"), *HERE.glob("tokens.json"), *HERE.glob("*.tokens.json")]):
        deep_merge(merged, json.loads(f.read_text()))
    return merged

def walk(node, path, tokens, raws, nodes):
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
        nodes[".".join(path)] = node
        return
    if isinstance(node, dict):
        for k, v in node.items():
            if k.startswith("$"): continue
            walk(v, path + [k], tokens, raws, nodes)

THEME_MODES = {"light", "dark", "high-contrast", "ios", "android"}
SIZE_MODES = {"2xsmall", "xsmall", "small", "medium", "large", "xlarge", "2xlarge"}
GROUPS = ("global", "theme", "component")
# ponytail: a mode named by layout or screen can only be caught by a word list; the rule pass
# (:audit `role-based names`) covers the names this list does not know
# ponytail: the interaction states the article names plus focus / pressed; `default` is left out (it also names a default look)
STATES = {"hover", "active", "focus", "disabled", "pressed"}
# ponytail: a context-plus-type Element (sidebar-text, badge-color) is caught by its last word; one that ends
# in another element (card-badge) cannot be told from alert-dialog here and is left to the rule pass
TYPE_WORDS = {"color", "typography", "text", "spacing", "size", "radius", "border", "surface", "icon", "shadow", "font"}
LAYOUT_MODES = {"phone", "tablet", "mobile", "desktop", "expanded", "marketing", "dashboard"}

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
    # Limit: raws also holds global $values (raw by design); filter them out here rather than branch in walk()
    for name, vals in raws.items():
        if not name.startswith("global."):
            for v in vals:
                errors.append(f"raw value in theme/component (forbidden): {name} = {json.dumps(v)}")

    # GTC model rules the merged tree can answer mechanically
    # one colour ramp, one step-key scheme: 1 … 10 (the template's) or 50 … 950 (Tailwind's), never both
    ramps = {}
    for n, nd in nodes.items():
        parts = n.split(".")
        if len(parts) == 4 and parts[:2] == ["global", "color"] and nd.get("$type") == "color" and parts[3].isdigit():
            ramps.setdefault(parts[2], set()).add(int(parts[3]))
    for hue, keys in sorted(ramps.items()):
        if min(keys) <= 10 and max(keys) >= 50:
            errors.append(f"two step-key schemes in one colour ramp: global.color.{hue} [{', '.join(map(str, sorted(keys)))}]")
    brands = {m for n, nd in nodes.items() if n.startswith("global.") for m in nd.get("$extensions", {}).get(MODE, {})} - THEME_MODES - SIZE_MODES - LAYOUT_MODES
    def reaches_color(n, seen=()):
        return any(r in nodes and r not in seen and (nodes[r].get("$type") == "color" or reaches_color(r, seen + (n,)))
                   for r in tokens.get(n, []))
    for name, node in nodes.items():
        modes = node.get("$extensions", {}).get(MODE, {})
        key = name.rsplit(".", 1)[-1]
        if "mode" in node.get("$extensions", {}):
            errors.append(f"draft-format modes ($extensions.mode; DTCG 2025.10 keeps them under {MODE} — run the skill's migrate.py): {name}")
        want = SHAPE.get(node.get("$type"))
        for v in [node["$value"], *modes.values()]:
            if want and not (isinstance(v, str) and REF.match(v)) and not (isinstance(v, dict) and all(k in v for k in want)):
                errors.append(f"not a DTCG 2025.10 {node['$type']} value (run the skill's migrate.py): {name} = {json.dumps(v)}")
        el = (name.split(".") + [""])[1]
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
        # effects keys (shadow.1…3, blur.1…3) are elevation roles, not factual px
        if name.startswith("global.") and key.isdigit() and not name.startswith("global.effects."):
            for v in [node["$value"], *modes.values()]:  # a brand value on a factual key must be factual too
                if node.get("$type") == "dimension" and v != {"value": int(key), "unit": "px"}:
                    errors.append(f'scale key not factual: {name} = {json.dumps(v)} (expected {int(key)}px)')
                if ".opacity." in name and node.get("$type") == "number" and v != int(key) / 100:
                    errors.append(f'scale key not factual: {name} = {v} (expected {int(key) / 100})')
        # a mode on a global token is a brand; theme and size modes belong to theme.* / component.*
        if name.startswith("global.") and modes.keys() & (THEME_MODES | SIZE_MODES):
            errors.append(f"theme/size mode on a global token (global modes are brands): {name} [{', '.join(modes)}]")
        if not name.startswith("global."):
            # brand, theme and size are independent switches: never a brand on Theme/Component, never a combined mode
            for m in modes:
                if m in brands:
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
    tokens, errors = check(load())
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
        "not a DTCG 2025.10 dimension": {"global": {**g, "border": {"1": {"$type": "dimension", "$value": "1px"}}}},
        "draft-format modes": {"global": g, "theme": {"a": {"$type": "color", "$value": "{global.color.base.1}", "$extensions": {"mode": {"dark": "{global.color.base.1}"}}}}},
        "scale key not factual": {"global": {**g, "border": {"2": {"$type": "dimension", "$value": {"value": 1, "unit": "px"}}}}},
        "no tokens found": {},
    }
    for want, data in bad.items():
        errs = check(data)[1]
        assert any(want in e for e in errs), (want, errs)
    ok = {"global": g, "theme": {"a": al("color", "{global.color.base.1}")}, "component": {"b": {"radius": al("dimension", "{global.radius.8}")}}}
    assert check(ok)[1] == [], check(ok)[1]
    print("selftest OK")

if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]: selftest(); sys.exit()
    main()
