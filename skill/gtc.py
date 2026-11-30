#!/usr/bin/env python3
"""GTC token tool for agents. Lives in the token root next to validate.py.
  init                       write TOKENS.md + the pointer block in the project's CLAUDE.md and AGENTS.md
  map                        rewrite TOKENS.md (validate.py also does this when TOKENS.md exists)
  find <word> [<word> ...]   every token whose line holds all the words: path, value per mode, the app's own name for it
                             (--border, border-border), use count. Words: a name, a CSS variable or a hex
  get <path>                 file, type, modes, resolved value, what aliases it, where CSS uses it
  set <path[@mode]> <value> [<path[@mode]> <value> ...] [--type T] [--no-build]
                             change or create tokens, then validate, rewrite TOKENS.md, npm run tokens (else build) - one call.
                             A raw value on a theme/component token is stored as a global step for you. Prints every token
                             that moved (old -> new per mode), the app names it reaches and how many uses, then the theme roles
                             that held the old value and stayed. No @mode = the default mode, plus the size modes that
                             held the same value; @mode = that mode only
                             a brand is a mode of a global token: set global.color.brand.3@ocean '#0e7490'
  repoint <global> <global or raw value> [<from> <to> ...]
                             every token that aliases the first step aliases the second instead, all pairs at once:
                             a scale change (repoint global.radius.10 6px global.radius.8 4px). Same checks and receipt as set
  rm <path>                  delete a token; refused while a token or CSS still uses it
  sweep                      delete inline style overrides on components that pin a token's old value
                             (left by `set`, or by a CSS edit since TOKENS.md was written); nothing else
Exit: 0 ok, 1 refused or invalid (files untouched), 2 build failed (tokens written)."""
import json, os, re, sys, pathlib, subprocess, collections

ROOT = pathlib.Path(__file__).resolve().parent
PROJECT = ROOT.parent
REL = ROOT.name
REF = re.compile(r"^\{([^}]+)\}$")
# same sets as validate.py. Any other mode name is a brand, and lives on global tokens only: theme and
# component tokens follow through their aliases, so brand x theme x size never multiplies.
# ponytail: resolve() takes one mode, so `get` shows a theme token per theme, not per brand x theme
BRAND = re.compile(r"^[a-z][a-z0-9-]*$")
THEME_MODES = {"light", "dark", "high-contrast"}
SIZE_MODES = {"2xsmall", "xsmall", "small", "medium", "large", "xlarge", "2xlarge"}
SKIP_DIRS = {"node_modules", "dist", "build", "out", ".next", ".git"}  # build output repeats every class
SRC = {".css", ".tsx", ".jsx", ".ts", ".js", ".html", ".htm", ".vue", ".svelte", ".astro"}


def leaves(node, path=()):
    if isinstance(node, dict) and "$value" in node:
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if not k.startswith("$"):
                yield from leaves(v, path + (k,))


def load():
    trees = {f: json.loads(f.read_text()) for f in sorted(ROOT.glob("*/**/*.json"))}
    idx = {}
    for f in sorted(trees, key=lambda f: ("global", "theme", "component").index(f.relative_to(ROOT).parts[0])
                    if f.relative_to(ROOT).parts[0] in ("global", "theme", "component") else 9):
        for p, n in leaves(trees[f]):
            idx[".".join(p)] = (f, n)
    return trees, idx


def modes(n):
    return n.get("$extensions", {}).get("mode", {})


def refs(n):
    return [m[1] for v in [n["$value"], *modes(n).values()] if isinstance(v, str) and (m := REF.match(v))]


def resolve(idx, path, mode=None, depth=0):
    n = idx[path][1]
    v = modes(n).get(mode, n["$value"])
    m = REF.match(v) if isinstance(v, str) else None
    if m and m[1] in idx and depth < 50:
        return resolve(idx, m[1], mode, depth + 1)
    return v


def fmt(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": ")) if not isinstance(v, str) else v


def dump(n, ind=0):
    # one token per line: greppable, and a one-token edit is a one-line diff
    if not isinstance(n, dict) or "$value" in n:
        return json.dumps(n, ensure_ascii=False, separators=(", ", ": "))
    pad = "  " * (ind + 1)
    return "{\n" + ",\n".join(f"{pad}{json.dumps(k)}: {dump(v, ind + 1)}" for k, v in n.items()) + "\n" + "  " * ind + "}"


def css_rules(idx):
    # -> [(selector, [(prop, value with token paths)])]
    # ponytail: plain CSS only, naive rule regex (innermost braces); add .scss/.tsx scanning when a project needs it
    names = {"--" + p.replace(".", "-"): p for p in idx}
    out = []
    for f in sorted(PROJECT.rglob("*.css")):
        if SKIP_DIRS & set(f.parts) or ROOT in f.parents:
            continue
        text = re.sub(r"/\*.*?\*/", "", f.read_text(errors="ignore"), flags=re.S)
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
            decls = []
            for d in body.split(";"):
                prop, _, val = d.partition(":")
                prop = prop.strip()
                if prop.startswith("--") or "var(--" not in val:
                    continue  # custom-property definitions (e.g. generated tokens.css) are not usage
                new = re.sub(r"var\((--[\w-]+)\)", lambda m: names.get(m[1], m[0]), val.strip())
                if new != val.strip():
                    decls.append((prop, new))
            if decls:
                out.append((" ".join(sel.split()), decls))
    return out


def css_usage(idx):
    return [f"{sel}  " + " · ".join(f"{p}: {v}" for p, v in decls) for sel, decls in css_rules(idx)]


def reach(idx):
    # -> {token path: {"names": app names for it, "uses": n, "files": n}}
    # ponytail: text search, not a class resolver. An app name is `--x: var(--token)` in CSS. A use is --token anywhere
    # outside a custom-property definition, or a utility class ending in -x (bg-x, hover:text-x/90). Counts are a guide.
    names = {"--" + p.replace(".", "-"): p for p in idx}
    texts = []
    for d, dirs, files in os.walk(PROJECT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and pathlib.Path(d, x) != ROOT]
        texts += [(f, pathlib.Path(d, f).read_text(errors="ignore")) for f in files if pathlib.Path(f).suffix in SRC]
    out = collections.defaultdict(lambda: {"names": [], "uses": 0, "files": 0})
    alias = {}

    def definition(m):
        inner = re.findall(r"var\((--[\w-]+)\)", m[2])
        if m[1] not in names and len(inner) == 1 and inner[0] in names:
            alias[m[1][2:]] = names[inner[0]]
            out[names[inner[0]]]["names"].append(m[1])
        return ""

    texts = [(f, re.sub(r"(--[\w-]+)\s*:\s*([^;{}]+)", definition, t) if f.endswith(".css") else t) for f, t in texts]
    cls = re.compile(r"(?<![\w-])(?:[^\s\"'`:]+:)*[a-z]+-(" + "|".join(sorted(map(re.escape, alias), key=len, reverse=True)) + r")(?:/[\w\[\].%]+)?(?![\w-])") if alias else None
    for _, t in texts:
        seen = collections.Counter(names[m] for m in re.findall(r"--[\w-]+", t) if m in names)
        if cls:
            seen.update(alias[m] for m in cls.findall(t))
            seen.update(alias[m] for m in re.findall(r"var\(--([\w-]+)\)", t) if m in alias)
        for p, c in seen.items():
            out[p]["uses"] += c
            out[p]["files"] += 1
    return out


def used(r):
    return (" ".join(r["names"]) + " · " if r["names"] else "") + (f"{r['uses']} uses in {r['files']} files" if r["uses"] else "0 uses")


def default_mode(n):
    ms = set(modes(n))
    return "light" if ms & THEME_MODES else "medium" if ms & SIZE_MODES else ""


def show(idx, p):
    # value per mode with what it resolves to; the first one is the default and says which mode that is
    n = idx[p][1]
    one = lambda label, v, m: (label + " " if label else "") + fmt(v) + (f" = {fmt(r)}" if fmt(r := resolve(idx, p, m)) != fmt(v) else "")
    d = default_mode(n)
    return " · ".join([one(d and f"{d} (default)", n["$value"], None)] + [one(m, v, m) for m, v in modes(n).items() if m != d])


def block(idx):
    rc = reach(idx)
    theme = [p for p in idx if p.startswith("theme.")]
    pick = [p for p in theme if rc[p]["names"]] or theme
    roles = ", ".join(p + (f" ({' '.join(rc[p]['names'])})" if rc[p]["names"] else "") for p in pick[:40])
    comp = [p for p in idx if p.startswith("component.")]
    props = " ".join(k for k, _ in collections.Counter(p.rsplit(".", 1)[1] for p in comp).most_common(10))
    eg = next((p for p in comp if ".button." in p), comp[0] if comp else "component.button.size")
    return f"""<!-- gtc-tokens -->
Design tokens (GTC) live in {REL}/. A styling change is one call: `python3 {REL}/gtc.py set <path>[@mode] <value> [<path> <value> ...]`.
The value is raw ('#7c3aed', 45px) or an alias ({{global.x}}). `set` validates, rebuilds the CSS, and prints every token that moved (old -> new per mode), the app names it reaches and the use count. That receipt is the check: do not grep to confirm it. No @mode sets the default (light / medium), and sizes that held the same value move with it; @dark, @medium, @small, @large set that mode only. The receipt also lists other roles that held the old value and stayed: set those too when the request covers what they style.
Colors: {roles}{" ..." if len(pick) > 40 else ""}.
One component's {props}: component.<name>.<property>, or component.<name>.<part>.<property> for a part (card title), e.g. {eg}.
Path unknown: `python3 {REL}/gtc.py find <word> ...` (a name, a CSS variable or a hex), once. Do not read {REL}/TOKENS.md whole. Not listed, or the receipt says 0 uses: the style is set in the file (one variant, state or screen). In a component file change it with a role's class or var(--theme-...). A screen file has no tokens of its own: structure reads a global step (`gap-(--global-size-unit-16)`), look reads a theme role. Never a raw value.
A whole scale moves (every 10px radius becomes 6px): `python3 {REL}/gtc.py repoint global.radius.10 6px global.radius.8 4px` re-aliases every token on those steps, and every class that reads them, in one call.
Never hand-edit {REL}/**/*.json, validate.py or gtc.py. Run `python3 {REL}/gtc.py sweep` only when `set` reports inline overrides.
<!-- /gtc-tokens -->"""


def home(idx, path, v):
    # global step for a raw value given to a theme/component token: one that already holds the value, else a new key in
    # the group this token (or a sibling) aliases, when that group's keys are its values (a hex, or N for Npx).
    # ponytail: a named ramp (brand.3) is not extended by guessing; that still takes an explicit global path
    sibs = [path] if path in idx else [p for p in idx if p.rsplit(".", 1)[0] == path.rsplit(".", 1)[0]]
    target = next((r for p in sibs for r in refs(idx[p][1]) if r in idx), None)
    if target and target.startswith("global.radius.") and isinstance(v, str) and (v == "full" or ((m := re.fullmatch(r"(\d+(?:\.\d+)?)px", v)) and float(m[1]) >= 1000)):
        pill = next((p for p in ("global.radius.full", "global.radius.1000") if p in idx), None)  # a pill is one step, whatever large number was typed
        if pill:
            return pill
    typ = idx[target][1].get("$type") if target else guess_type(v, idx)
    want = norm(f"{v}px" if isinstance(v, (int, float)) and typ == "dimension" else v)
    same = [p for p, (_, n) in idx.items() if p.startswith("global.") and not modes(n) and norm(n["$value"]) == want and n.get("$type") in (typ, None)]
    own = [p for p in same if p.rsplit(".", 1)[0] == (target or "").rsplit(".", 1)[0]]
    if own or (same and typ != "dimension"):
        return (own or same)[0]
    groups = collections.defaultdict(list)
    for p, (_, n) in idx.items():
        if p.startswith("global."):
            groups[p.rsplit(".", 1)[0]].append((p.rsplit(".", 1)[1], n["$value"]))
    hexv, px = re.fullmatch(r"#([0-9a-f]{6}|[0-9a-f]{8})", want), re.fullmatch(r"(\d+(?:\.\d+)?)px", want)
    for group in sorted(groups, key=lambda g: g != (target or "").rsplit(".", 1)[0]):  # the group it aliases today first
        kids = groups[group]
        if hexv and all(norm(val) == "#" + k for k, val in kids):
            return f"{group}.{hexv[1]}"
        # a size goes to the scale the token already uses, never to another one (border widths, radii)
        if px and target and group == target.rsplit(".", 1)[0] and all(val == f"{k[:1] + k[1:].replace('-', '.')}px" for k, val in kids if k != "full"):  # `full` is the pill, the one named radius step
            return f"{group}.{px[1].replace('.', '-')}"
    return same[0] if same else None  # a radius of 0 borrows global.border.0 only when its own scale has named steps


# --- inline overrides: style="" on a component that repeats a token's value, so it pins that value when the token moves
MARKUP = {".html", ".htm", ".vue", ".svelte", ".astro"}  # ponytail: style="..." strings only; add JSX style={{}} parsing when a React project needs it
TAG = re.compile(r"<([a-zA-Z][\w-]*)((?:\s+[^\s=>/]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?)*)\s*(/?)>")
PENDING = ".overrides"


def norm(v):
    v = re.sub(r"\s+", " ", re.sub(r"\s*!important\s*$", "", str(v).strip().lower()))
    return re.sub(r"#([0-9a-f])([0-9a-f])([0-9a-f])\b", lambda m: "#" + "".join(c * 2 for c in m.groups()), v)


def value(expr, idx):
    # declaration value with every token path resolved (default mode); px-only calc() evaluated
    v = re.sub(r"\b[a-z][\w-]*(?:\.[\w-]+)+", lambda m: str(resolve(idx, m[0])) if m[0] in idx else m[0], expr)
    inner = v[5:-1] if v.startswith("calc(") and v.endswith(")") else ""
    if "px" in inner and re.fullmatch(r"[\d.\s+\-*/()]+", inner.replace("px", "")):
        v = f"{eval(inner.replace('px', '')):g}px"  # ponytail: digits and operators only, checked above; rem/% calc stays as text
    return norm(v)


def map_rules():
    # CSS usage as of the last TOKENS.md write: the baseline that shows a CSS edit made since
    f = ROOT / "TOKENS.md"
    text = f.read_text() if f.exists() else ""
    if "## CSS usage" not in text:
        return None
    rules = []
    for line in text.split("## CSS usage", 1)[1].split("\n## ", 1)[0].splitlines()[1:]:
        sel, sep, body = line.partition("  ")
        if sep:
            rules.append((sel, [tuple(x.strip() for x in d.partition(":")[::2]) for d in body.split(" · ")]))
    return rules


def pinned(old_rules, old_idx, new_rules, new_idx):
    # declarations whose value moved: [prop, old value, old parts that changed]. A removed declaration is skipped:
    # its overrides now carry the style, deleting them would change the page.
    new = {(s, p): v for s, ds in new_rules for p, v in ds}
    out = []
    for s, ds in old_rules:
        for p, v in ds:
            if (s, p) not in new:
                continue
            a, b = value(v, old_idx), value(new[(s, p)], new_idx)
            c = [p, a, [x for x in a.split() if x not in b.split()]]
            if a != b and c not in out:
                out.append(c)
    return out


def hit(crit):
    # an override matches the property and the old value, or is a longhand (border-color) of a changed shorthand part
    return lambda p, v: any((p == cp and v == old) or (p.startswith(cp + "-") and v in parts) for cp, old, parts in crit)


def scan(drop=None):
    # every inline declaration on a component in the markup -> [(file, prop, value, dropped)]; drop(prop, value) deletes it.
    # Component = custom element (<ui-button>) or a class a token-using CSS selector names. Others (<i style="height: 36px">) are skipped.
    _, idx = load()
    classes = {c for sel, _ in css_rules(idx) for c in re.findall(r"\.([\w-]+)", sel)}
    out = []
    for f in sorted(PROJECT.rglob("*")):
        if f.suffix not in MARKUP or ROOT in f.parents or {"node_modules", "dist", ".git"} & set(f.parts):
            continue
        text = f.read_text(errors="ignore")

        def tag(m):
            name, attrs, end = m[1], m[2], m[3]
            st = re.search(r"\sstyle=\"([^\"]*)\"", attrs)
            cl = re.search(r"\sclass(?:Name)?=\"([^\"]*)\"", attrs)
            if not st or not ("-" in name or (cl and classes & set(cl[1].split()))):
                return m[0]
            keep = []
            for d in filter(str.strip, st[1].split(";")):
                p, _, v = (x.strip() for x in d.partition(":"))
                gone = bool(drop and drop(p.lower(), norm(v)))
                out.append((f, p.lower(), norm(v), gone))
                gone or keep.append(d.strip())
            attrs = attrs.replace(st[0], f' style="{"; ".join(keep)}"' if keep else "")
            return f"<{name}{attrs}{' ' if end and not attrs.endswith(' ') else ''}{end}>" if end else f"<{name}{attrs}>"

        new = TAG.sub(tag, text)
        if drop and new != text:
            f.write_text(new)
    return out


def pending(new):
    # criteria saved by an earlier set, plus new ones
    f = ROOT / PENDING
    old = json.loads(f.read_text()) if f.exists() else []
    return old + [c for c in new if c not in old]


def cmd_sweep():
    _, idx = load()
    base = map_rules()
    crit = pending(pinned(base, idx, css_rules(idx), idx) if base else [])
    gone = [h for h in scan(hit(crit)) if h[3]] if crit else []
    (ROOT / PENDING).unlink(missing_ok=True)
    write_map()
    props = sorted({f"{p}: {v}" for _, p, v, _ in gone})
    print(f"ok: removed {len(gone)} inline overrides in {len({h[0] for h in gone})} files" + (" (" + ", ".join(props) + ")" if props else ""))


def render(idx):
    lines = [
        f"# Design tokens - generated by {REL}/gtc.py, do not edit. Spec: https://buninux.com/design-tokens",
        "",
        f"Change: `python3 {REL}/gtc.py set <path>[@mode] <value> [<path>[@mode] <value> ...]` - validates, rewrites this file, runs npm run tokens (else build).",
        f"Also: `gtc.py get <path>` (aliases, usage), `gtc.py rm <path>`. Never hand-edit the JSON, validate.py or gtc.py.",
        f"Example: `python3 {REL}/gtc.py set global.color.brand.4 '#7c3aed' theme.text.link@dark {{global.color.brand.2}}` (one call, many tokens).",
        "Rules: global holds raw values only. theme and component hold aliases only ({global.x}); a new raw value goes in global first.",
        "Colors and anything that differs per theme -> theme.*. Size, radius, font-size of one component, per size mode -> component.*.",
        "CSS variable = -- + path with . -> -  (theme.text.link -> --theme-text-link). New token file: <group>/<2nd segment>/<2nd segment>.json.",
        "Modes: theme light|dark|high-contrast, size small|medium|large; one kind per token. Changing a global value moves every alias of it.",
        "Brand: a mode of global tokens only, any name (global.color.brand.3@ocean '#0e7490'). Theme tokens follow through their alias: never add a brand or 'ocean-dark' mode to theme/component.",
        "",
        "## CSS usage (selector  property: tokens)",
        *css_usage(idx),
        "",
        "## Tokens (path  default · mode value)",
    ]
    groups = {}
    for p, (_, n) in idx.items():
        groups.setdefault(p.rsplit(".", 1)[0], []).append((p.rsplit(".", 1)[1], n))
    done = set()
    for p, (_, n) in sorted(idx.items(), key=lambda i: ("component", "theme", "global").index(i[0].split(".")[0])):
        parent = p.rsplit(".", 1)[0]
        kids = groups[parent]
        # a global ramp/scale of plain raw values collapses to one line
        if p.startswith("global.") and len(kids) >= 3 and all(not modes(k) and isinstance(k["$value"], (str, int, float)) for _, k in kids):
            if parent in done:
                continue
            done.add(parent)
            if all(k["$value"] == f"{key}px" for key, k in kids):
                lines.append(f"{parent}  (key = px) " + " ".join(key for key, _ in kids))
            else:
                lines.append(f"{parent}  " + " · ".join(f"{key} {fmt(k['$value'])}" for key, k in kids))
            continue
        default = n["$value"]
        extra = [f"{m} {fmt(v)}" for m, v in modes(n).items() if v != default]
        lines.append(f"{p}  {fmt(default)}" + "".join(f" · {e}" for e in extra))
    return "\n".join(lines) + "\n"


def write_map():
    _, idx = load()
    text = render(idx)
    (ROOT / "TOKENS.md").write_text(text)
    return f"TOKENS.md: {len(idx)} tokens, {text.count(chr(10))} lines"


def init():
    for f, t in load()[0].items():
        f.write_text(dump(t) + "\n")  # gtc.py's own format, so the first set is a one-line diff
    msg = write_map()
    BLOCK = block(load()[1])
    for name in ("CLAUDE.md", "AGENTS.md"):
        f = PROJECT / name
        old = f.read_text() if f.exists() else ""
        pat = re.compile(r"<!-- gtc-tokens -->.*?<!-- /gtc-tokens -->", re.S)
        new = pat.sub(lambda _: BLOCK, old) if pat.search(old) else (old.rstrip() + "\n\n" if old.strip() else "") + BLOCK + "\n"
        f.write_text(new)
    return msg + "; pointer block in CLAUDE.md, AGENTS.md"


def cmd_find(words):
    # ponytail: plain substring AND over one line per token; add ranking if projects outgrow it
    _, idx = load()
    rc = reach(idx)
    twins = collections.defaultdict(list)
    for p in idx:
        if p.startswith("theme."):
            twins[fmt(resolve(idx, p))].append(p)
    lines = []
    for p in sorted(idx, key=lambda p: ("component", "theme", "global").index(p.split(".")[0])):
        also = [t for t in twins.get(fmt(resolve(idx, p)), []) if t != p] if p.startswith("theme.") else []
        lines.append(f"{p}  {show(idx, p)}" + ("" if p.startswith("global.") else f"  | {used(rc[p])}")
                     + (f"  | other roles at this value: {', '.join(also)}" if 0 < len(also) <= 3 else ""))
    hits = [l for l in lines + css_usage(idx) if all(w.lower() in l.lower() for w in words)]
    own = (f"A style of one variant, one state or one screen has no token unless it is listed: it is set in the file. In a component file change it "
           f"with a role's class or var(--theme-...). In a screen file structure reads a global step (p-(--global-size-unit-16), "
           f"text-(length:--global-typography-font-size-14)) and look reads a theme role. Never a raw value. A look no role holds: "
           f"`python3 {REL}/gtc.py set theme.<element>.<classifier>.<identifier> <value>` makes the role and prints the variable to use.")
    if not hits:
        near = sorted(lines, key=lambda l: -sum(w.lower() in l.split("  ")[0].lower() for w in words))[:6]
        near = [l for l in near if any(w.lower() in l.split("  ")[0].lower() for w in words)]
        print(f"no token holds all of: {' '.join(words)}." + ("\nNearest by name:\n" + "\n".join(near) if near else "") + "\nIf it is none of these, stop searching. " + own)
        return
    print(f"{len(hits)} match {' '.join(words)}:")
    print("\n".join(hits[:40]) + (f"\n... {len(hits) - 40} more, add a word" if len(hits) > 40 else ""))
    if len(hits) <= 6:  # few enough to act on: say where each is read, so no grep is needed
        for h in hits:
            at = where(h.split("  ")[0])
            if at:
                print(f"{h.split('  ')[0]} is read at: " + ", ".join(at))
    print(f"Change: python3 {REL}/gtc.py set <path>[@mode] <raw value or {{alias}}> ...  (no @mode = the default; it reports what moved)\nNot in this list: " + own)


def sources():
    for d, dirs, files in os.walk(PROJECT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and pathlib.Path(d, x) != ROOT]
        for f in files:
            if pathlib.Path(f).suffix in SRC - {".css"}:
                yield pathlib.Path(d, f)


def where(path, limit=4):
    # file:line of each place a source file names the token's variable
    var, out = re.compile(re.escape("--" + path.replace(".", "-")) + r"(?![\w-])"), []
    for f in sources():
        for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
            if var.search(line):
                out.append(f"{f.relative_to(PROJECT)}:{i}")
    return out[:limit] + ([f"and {len(out) - limit} more"] if len(out) > limit else [])


def fail(msg, code=1):
    print(msg)
    sys.exit(code)


def parse(s):
    try:
        return json.loads(s)
    except ValueError:
        return s


def guess_type(v, idx):
    m = REF.match(v) if isinstance(v, str) else None
    if m:
        return idx[m[1]][1].get("$type") if m[1] in idx else None
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str) and re.match(r"^(#[0-9a-fA-F]{3,8}|(rgba?|hsla?|oklch)\(.*\))$", v):
        return "color"
    if isinstance(v, str) and re.match(r"^-?\d+(\.\d+)?(px|rem|em)$", v):
        return "dimension"


def cmd_set(args):
    typ = args[args.index("--type") + 1] if "--type" in args else None
    build = "--no-build" not in args
    args = [a for i, a in enumerate(args) if a not in ("--type", "--no-build") and (i == 0 or args[i - 1] != "--type")]
    for i in [i for i, a in enumerate(args) if a.startswith("@") and i][::-1]:  # `path @dark v` = `path@dark v`
        args[i - 1:i + 1] = [args[i - 1] + args[i]]
    if not args or len(args) % 2:
        fail("usage: gtc.py set <path>[@mode] <value> [<path>[@mode] <value> ...] [--type T] [--no-build]\n"
             + (f"{args[-1]} has no value. The shell drops an unquoted # and everything after it: quote the value, e.g. set {args[-1]} '#7c3aed'" if args else ""))
    _, old_idx = load()
    old_rules = map_rules() or css_rules(old_idx)
    trees, idx = load()
    before = {f: f.read_text() for f in trees}
    dirty, done, ops = set(), [], []
    for key, raw in zip(args[::2], args[1::2]):
        p = key.partition("@")[0]
        kin = idx.get(p) or next((idx[q] for q in idx if q.rsplit(".", 1)[0] == p.rsplit(".", 1)[0]), None)
        if re.fullmatch(r"[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", raw) and kin and kin[1].get("$type") == "color":
            raw = "#" + raw  # a hex typed without its #
        v = parse(raw)
        g = None if key.startswith("global.") or (isinstance(v, str) and REF.match(v)) else home(idx, key.partition("@")[0], v)
        if g:
            if g not in idx and all(o[0] != g for o in ops):
                ops.append((g, raw))
            raw = "{" + g + "}"
        ops.append((key, raw))
    for key, raw in ops:
        path, _, mode = key.partition("@")
        v = parse(raw)
        glob = path.startswith("global.")
        if mode and glob and (mode in THEME_MODES | SIZE_MODES or not BRAND.match(mode)):
            fail(f"refused: {path}@{mode}: a global token takes brand modes only (lowercase name, e.g. @ocean). "
                 "Theme modes go on theme.*, size modes on component.*.")
        if mode and not glob and mode not in THEME_MODES | SIZE_MODES:
            fail(f"refused: mode '{mode}' unknown on {path}. Theme modes: {' '.join(sorted(THEME_MODES))}; size modes: {' '.join(sorted(SIZE_MODES))}.\n"
                 f"If it is a brand: a brand is a mode of the global tokens, not of theme/component. Give the brand its own values "
                 f"on the global steps this token aliases, per theme mode, e.g.\n"
                 f"  python3 {REL}/gtc.py set global.color.brand.3@{mode.split('-')[0]} '#0e7490'\n"
                 "Light, dark and every size then follow through the aliases.\n"
                 "If it is a new theme mode (not a brand): this tool does not support one yet; stop and report it.\n"
                 "Either way, do not combine modes ('ocean-dark') or edit validate.py or gtc.py.")
        if not path.startswith("global.") and not (isinstance(v, str) and REF.match(v)):
            fail(f"refused: raw value {raw} in {path}: no global group is keyed by its values, so the step needs a name. Add it to global first, e.g.\n"
                 f"  python3 {REL}/gtc.py set global.<group>.<step> {raw} {key} {{global.<group>.<step>}}")
        if path.startswith("global.") and isinstance(v, str) and REF.match(v):
            fail(f"refused: {path} is global; global holds raw values, never aliases")
        if path in idx:
            f, n = idx[path]
        else:
            parent = path.rsplit(".", 1)[0]
            sib = next((n for p, (_, n) in idx.items() if p.rsplit(".", 1)[0] == parent), None)
            t = typ or (sib or {}).get("$type") or guess_type(v, idx)
            if t == "dimension" and isinstance(v, (int, float)):
                v = f"{v}px"  # ponytail: assumes px; a rem group would need the sibling's unit
            if not t:
                fail(f"refused: new token {path}: pass --type (color, dimension, number, fontWeight, ...)")
            group, seg = path.split(".")[:2]
            f = next((g for p, (g, _) in idx.items() if p.split(".")[:2] == [group, seg]), ROOT / group / seg / f"{seg}.json")
            tree = trees.setdefault(f, {})
            node = tree
            for part in path.split(".")[:-1]:
                node = node.setdefault(part, {})
            n = node[path.rsplit(".", 1)[1]] = {"$type": t, "$value": v}
            idx[path] = (f, n)
        ms = modes(n)
        if mode:
            if not ms:
                default = "medium" if mode in SIZE_MODES else "light"
                # a brand mode has no default key: $value is the default brand
                ms = n.setdefault("$extensions", {}).setdefault("mode", {} if glob else {default: n["$value"]})
            ms[mode] = v
            if mode in ("light", "medium"):
                n["$value"] = v
        else:
            # size modes that hold the default's value are one decision (a radius shared by every size): they move with it.
            # Modes that differ (heights per size) and theme modes (dark) stay; @mode still sets exactly one
            was = n["$value"]
            n["$value"] = v
            for m in ms:
                if m in ("light", "medium") or (m in SIZE_MODES and ms[m] == was):
                    ms[m] = v
        dirty.add(f)
        done.append(key)
    for f in dirty:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(dump(trees[f]) + "\n")
    r = subprocess.run([sys.executable, str(ROOT / "validate.py"), str(ROOT)], capture_output=True, text=True)
    if r.returncode:
        for f in dirty:  # put every touched file back exactly as it was
            f.write_text(before[f]) if f in before else f.unlink()
        fail("invalid, nothing written:\n" + r.stdout.strip())
    write_map()
    _, idx = load()
    crit = pending(pinned(old_rules, old_idx, css_rules(idx), idx))
    rows = [r for r in scan() if hit(crit)(r[1], r[2])] if crit else []
    if rows:
        (ROOT / PENDING).write_text(json.dumps(crit))
        what = sorted({f"{p}: {v}" for _, p, v, _ in rows})
        note = (f"\n{len(rows)} inline overrides in {len({r[0] for r in rows})} files pin the old value ({', '.join(what[:6])}"
                f"{', ...' if len(what) > 6 else ''}). Run: python3 {REL}/gtc.py sweep")
    else:
        note = ""
    out = " · ".join(f"{k} = {fmt(resolve(idx, k.partition('@')[0], k.partition('@')[2] or None))}" for k in done)
    rc, moved, kept = reach(idx), [], []
    for p in sorted(idx, key=lambda p: ("component", "theme", "global").index(p.split(".")[0])):
        n, o = idx[p][1], old_idx.get(p)
        for m in dict.fromkeys([None, *modes(n)]):
            if m is not None and m == default_mode(n):
                continue
            new, was = fmt(resolve(idx, p, m)), fmt(resolve(old_idx, p, m)) if o else None
            label = f"{p} {m or default_mode(n)}".rstrip()
            if new != was:
                moved.append(f"  {label}: {was + ' -> ' if o else 'new, '}{new}" + ("" if p.startswith("global.") else f"  | {used(rc[p])}")
                             + ("" if o or p.startswith("global.") or rc[p]["uses"] else f": a new token, nothing reads it yet. Read it as var(--{p.replace('.', '-')}); in a Tailwind class: bg-(--{p.replace('.', '-')}), text-(...), border-(...), rounded-(...)"))
            elif p in {k.partition("@")[0] for k in done}:
                kept.append(f"{label} {new}")
    twins = []
    for k in done:
        p, _, m = k.partition("@")
        if not p.startswith("theme.") or p not in old_idx or (was := fmt(resolve(old_idx, p, m or None))) == fmt(resolve(idx, p, m or None)):
            continue
        twins += [f"  {q} {m or default_mode(idx[q][1])}".rstrip() + f" {was}  | {used(rc[q])}" for q in idx
                  if q != p and q.startswith("theme.") and q in old_idx and rc[q]["uses"]
                  and fmt(resolve(old_idx, q, m or None)) == was == fmt(resolve(idx, q, m or None))]
    twins = list(dict.fromkeys(twins))
    note = ("\nmoved:\n" + "\n".join(moved[:14]) + (f"\n  ... {len(moved) - 14} more" if len(moved) > 14 else "") if moved else "\nnothing moved") \
        + ("\nunchanged: " + ", ".join(kept[:6]) if kept else "") \
        + ("\nheld the same value, not moved (separate roles; set one only if the request covers what it styles):\n" + "\n".join(twins[:4]) if twins else "") + note
    pkg = PROJECT / "package.json"
    scripts = json.loads(pkg.read_text()).get("scripts", {}) if pkg.exists() else {}
    script = "tokens" if "tokens" in scripts else "build"  # tokens: just regenerate tokens.css, not the whole app
    if build and script in scripts:
        b = subprocess.run(["npm", "run", script, "--silent"], cwd=PROJECT, capture_output=True, text=True)
        if b.returncode:
            fail(f"tokens written ({out}), build FAILED:\n" + "\n".join((b.stdout + b.stderr).strip().splitlines()[-15:]) + note, 2)
        out += " · built"
    print("ok: " + out + note)


def cmd_repoint(args):
    # every theme/component token that aliases <from> aliases <to> instead, all pairs at once (10 -> 6 and 6 -> 2 do not chain)
    flags, args = [a for a in args if a == "--no-build"], [a for a in args if a != "--no-build"]
    if not args or len(args) % 2:
        fail("usage: gtc.py repoint <global path> <global path or raw value> [<from> <to> ...]")
    _, idx = load()
    pairs, ops = {}, []
    for a, b in zip(args[::2], args[1::2]):
        if a not in idx or not a.startswith("global."):
            fail(f"refused: {a} is not a global token. `python3 {REL}/gtc.py find <word>` lists them.")
        if b not in idx:
            who = next((p for p, (_, n) in idx.items() if a in refs(n)), None)
            g = None if b.startswith("global.") or not who else home(idx, who, parse(b))
            if not g:
                fail(f"refused: {b} is not a token, and no step for it fits the scale of {a}. Create it first: python3 {REL}/gtc.py set global.<group>.<step> <value>")
            if g not in idx and all(o != g for o in ops[::2]):
                ops += [g, b]
            b = g
        pairs["{" + a + "}"] = "{" + b + "}"
    for p, (_, n) in idx.items():
        ms = modes(n)
        for m, v in (ms.items() if ms else [("", n["$value"])]):
            if v in pairs:
                ops += [p + ("@" + m if m else ""), pairs[v]]
    # screen files read a global step straight from a class: those references move with the step
    swap = {"--" + a[1:-1].replace(".", "-"): "--" + b[1:-1].replace(".", "-") for a, b in pairs.items()}
    var = re.compile("(" + "|".join(map(re.escape, sorted(swap, key=len, reverse=True))) + r")(?![\w-])")
    edits = {f: (t, var.sub(lambda m: swap[m[1]], t)) for f in sources() if var.search(t := f.read_text(errors="ignore"))}
    aliased = any(not o.startswith("global.") for o in ops[::2])
    if not aliased and not edits:
        fail(f"nothing aliases or reads {' or '.join(args[::2])}")
    if ops:
        cmd_set(ops + flags)
    for f, (_, new) in edits.items():
        f.write_text(new)
    if edits:
        n = sum(len(var.findall(old)) for old, _ in edits.values())
        print(f"classes reading the step: {n} references in {len(edits)} files now read the new step")


def users(idx, path):
    return [p for p, (_, n) in idx.items() if path in refs(n)], [u for u in css_usage(idx) if re.search(rf"\b{re.escape(path)}\b(?![.\w-])", u)]


def cmd_get(path):
    _, idx = load()
    if path not in idx:
        hits = [p for p in idx if path in p]
        fail(f"no token {path}" + (". Close: " + ", ".join(hits[:15]) if hits else ""))
    f, n = idx[path]
    toks, css = users(idx, path)
    print(f"{path}  ({n.get('$type')}, {f.relative_to(PROJECT)})")
    for m, v in ({"default": n["$value"]} | modes(n)).items():
        print(f"  {m}: {fmt(v)} -> {fmt(resolve(idx, path, None if m == 'default' else m))}")
    print("  aliased by: " + (", ".join(toks) or "-"))
    print("  css: " + (" | ".join(css) or "-"))


def cmd_rm(path):
    trees, idx = load()
    if path not in idx:
        fail(f"no token {path}")
    toks, css = users(idx, path)
    if toks or css:
        fail(f"refused: {path} still used by " + ", ".join(toks + css))
    f = idx[path][0]
    node, parts = trees[f], path.split(".")
    chain = []
    for part in parts[:-1]:
        chain.append(node)
        node = node[part]
    del node[parts[-1]]
    for parent, part in zip(reversed(chain), reversed(parts[:-1])):  # prune emptied groups
        if parent[part]:
            break
        del parent[part]
    f.write_text(dump(trees[f]) + "\n") if trees[f] else f.unlink()
    print("ok: removed " + path + " · " + write_map())


def selftest():
    # set path (alias moved via global, calc height, shorthand border) and CSS-edit path (padding rewired); decoys stay
    import tempfile
    global ROOT, PROJECT
    with tempfile.TemporaryDirectory() as d:
        PROJECT = pathlib.Path(d)
        ROOT = PROJECT / "tokens"
        tok = lambda t: (ROOT / "global/x/x.json").parent.mkdir(parents=True, exist_ok=True) or (ROOT / "global/x/x.json").write_text(json.dumps(t))
        g = {"a": "#8e90f5", "b": "#d4d4d4", "s24": "24px", "s32": "32px", "s6": "6px", "b1": "1px"}
        tok({"global": {"x": {k: {"$value": v} for k, v in g.items()}}})
        (ROOT / "theme/y").mkdir(parents=True)
        (ROOT / "theme/y/y.json").write_text('{"theme": {"y": {"brand": {"$value": "{global.x.a}"}}}}')
        css = (".btn { background: var(--theme-y-brand); height: calc(var(--global-x-s24) + 2 * var(--global-x-s6)); "
               "border: var(--global-x-b1) solid var(--global-x-b); }\n.card { padding: var(--global-x-s24); }\n"
               ".chart i { height: 36px; background: #8e90f5; }\n")
        (PROJECT / "page.css").write_text(css)
        page = ('<ui-button style="background: #8E90F5">a</ui-button>\n<ui-button style="background: #000">b</ui-button>\n'
                '<ui-button style="height: 36px; border-color: #d4d4d4; gap: 2px">c</ui-button>\n<i style="height: 36px"></i>\n'
                '<div class="btn" style="background:#8e90f5"></div>\n<ui-card style="padding: 24px"></ui-card>\n')
        (PROJECT / "p.html").write_text(page)
        write_map()
        _, old = load()
        tok({"global": {"x": {k: {"$value": v} for k, v in (g | {"a": "#7c3aed", "b": "#a8a29e", "s24": "33px"}).items()}}})
        _, new = load()
        crit = pinned(map_rules(), old, css_rules(new), new)
        assert ["background", "#8e90f5", ["#8e90f5"]] in crit and ["height", "36px", ["36px"]] in crit, crit
        assert ["border", "1px solid #d4d4d4", ["#d4d4d4"]] in crit, crit
        scan(hit(crit))
        (PROJECT / "page.css").write_text(css.replace("padding: var(--global-x-s24)", "padding: var(--global-x-s32)"))
        tok({"global": {"x": {k: {"$value": v} for k, v in g.items()}}})  # tokens back: only the CSS edit differs from TOKENS.md
        _, idx = load()
        crit = pinned(map_rules(), idx, css_rules(idx), idx)
        assert crit == [["padding", "24px", ["24px"]]], crit
        scan(hit(crit))
        got = (PROJECT / "p.html").read_text()
        want = ('<ui-button>a</ui-button>\n<ui-button style="background: #000">b</ui-button>\n'
                '<ui-button style="gap: 2px">c</ui-button>\n<i style="height: 36px"></i>\n'
                '<div class="btn"></div>\n<ui-card></ui-card>\n')
        assert got == want, got
        assert (PROJECT / "page.css").read_text().count("#8e90f5") == 1  # CSS never touched by sweep
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cmd_find(["theme", "BRAND"])
        assert "theme.y.brand  {global.x.a} = #8e90f5  | 1 uses in 1 files" in out.getvalue() and "2 match" in out.getvalue(), out.getvalue()
        # app names and uses: a bridge variable, a utility class on it; a longer name sharing the suffix is not counted
        (PROJECT / "b.css").write_text(":root { --primary: var(--theme-y-brand); --color-primary: var(--primary); }")
        (PROJECT / "q.tsx").write_text('<a className="hover:bg-primary/90 text-sidebar-primary" />')
        r = reach(idx)["theme.y.brand"]
        assert r == {"names": ["--primary"], "uses": 2, "files": 2}, r
        # raw value on a theme token: reuse the global step that holds it; else a new key where keys are values; never guess a named ramp
        assert home(idx, "theme.y.brand", "#D4D4D4") == "global.x.b" and home(idx, "theme.y.brand", "#123456") is None
        fake = {"global.c.aaaaaa": (None, {"$type": "color", "$value": "#aaaaaa"}), "global.u.8": (None, {"$type": "dimension", "$value": "8px"}),
                "theme.t.x": (None, {"$type": "color", "$value": "{global.c.aaaaaa}"}), "component.b.size": (None, {"$type": "dimension", "$value": "{global.u.8}"})}
        assert home(fake, "theme.t.x", "#7C3AED") == "global.c.7c3aed" and home(fake, "theme.t.new", "#abc") == "global.c.aabbcc"
        assert home(fake, "component.b.size", 45) == "global.u.45" and home(fake, "component.b.size", "8px") == "global.u.8"
        rad = {"global.radius.8": (None, {"$type": "dimension", "$value": "8px"}), "global.radius.full": (None, {"$type": "dimension", "$value": "1000px"}),
               "component.b.radius": (None, {"$type": "dimension", "$value": "{global.radius.8}"})}
        assert home(rad, "component.b.radius", "9999px") == home(rad, "component.b.radius", "full") == "global.radius.full"  # a pill is one step
        assert home(rad, "component.b.radius", "12px") == "global.radius.12"
        fake |= {"global.u.-4": (None, {"$type": "dimension", "$value": "-4px"}), "global.w.1": (None, {"$type": "dimension", "$value": "1px"})}
        assert home(fake, "component.b.size", "11.25px") == "global.u.11-25" and home(fake, "component.new.size", "3px") is None and home(fake, "theme.t.x", "oklch(0.5 0.1 200)") is None
        assert home(fake | {"global.w.3": (None, {"$type": "dimension", "$value": "3px"})}, "component.b.size", "3px") == "global.u.3"  # own scale first
        # set: shared size modes move together, a differing one stays; the receipt names the role that held the old color
        (ROOT / "theme/y/y.json").write_text(json.dumps({"theme": {"y": {"brand": {"$value": "{global.x.a}"}, "ring": {"$value": "{global.x.a}"}}}}))
        (ROOT / "component/btn").mkdir(parents=True)
        md = lambda a, b, c: {"$type": "dimension", "$value": a, "$extensions": {"mode": {"medium": a, "small": b, "large": c}}}
        (ROOT / "component/btn/btn.json").write_text(json.dumps({"component": {"btn": {
            "radius": md("{global.x.s6}", "{global.x.s6}", "{global.x.s6}"), "size": md("{global.x.s32}", "{global.x.s24}", "{global.x.s32}")}}}))
        (PROJECT / "b.css").write_text(":root { --primary: var(--theme-y-brand); --ring: var(--theme-y-ring); }\n.r { outline-color: var(--ring); }")
        if pathlib.Path(__file__).with_name("validate.py").exists():  # ponytail: skipped when gtc.py is copied alone
            import shutil
            shutil.copy(pathlib.Path(__file__).with_name("validate.py"), ROOT / "validate.py")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                cmd_set(["component.btn.radius", "{global.x.b1}", "component.btn.size", "{global.x.s6}", "theme.y.brand", "{global.x.b}", "--no-build"])
            _, idx = load()
            assert modes(idx["component.btn.radius"][1]) == dict.fromkeys(["medium", "small", "large"], "{global.x.b1}"), idx["component.btn.radius"][1]
            assert modes(idx["component.btn.size"][1]) == {"medium": "{global.x.s6}", "small": "{global.x.s24}", "large": "{global.x.s6}"}, idx["component.btn.size"][1]
            (ROOT / "global/c").mkdir(parents=True)  # input slips: hex without #, @mode as its own argument, value eaten by the shell
            (ROOT / "global/c/c.json").write_text('{"global": {"c": {"111111": {"$type": "color", "$value": "#111111"}}}}')
            (ROOT / "theme/z").mkdir(parents=True)
            (ROOT / "theme/z/z.json").write_text('{"theme": {"z": {"ink": {"$type": "color", "$value": "{global.c.111111}", "$extensions": {"mode": {"light": "{global.c.111111}", "dark": "{global.c.111111}"}}}}}}')
            with contextlib.redirect_stdout(io.StringIO()) as slip:
                try:
                    cmd_set(["theme.z.ink", "@dark", "575340", "--no-build"])
                except SystemExit:
                    sys.stderr.write(slip.getvalue())
                    raise
                try:
                    cmd_set(["theme.z.ink"])
                except SystemExit:
                    pass
            _, idx = load()
            assert resolve(idx, "theme.z.ink", "dark") == "#575340" and resolve(idx, "theme.z.ink") == "#111111", idx["theme.z.ink"][1]
            assert "quote the value" in slip.getvalue(), slip.getvalue()
            (PROJECT / "screen.tsx").write_text("<p className='p-(--global-x-s24) rounded-(--component-btn-radius)' />\n")  # a screen reads the step straight
            with contextlib.redirect_stdout(io.StringIO()) as rp:  # repoint: both pairs at once, no chaining; a miss in find ends the search
                cmd_repoint(["global.x.b1", "global.x.s24", "global.x.s24", "global.x.s32", "--no-build"])
                cmd_find(["btn", "nonesuch"])
                cmd_find(["component.btn.radius"])
            assert "p-(--global-x-s32)" in (PROJECT / "screen.tsx").read_text() and "1 references in 1 files" in rp.getvalue(), rp.getvalue()
            assert "component.btn.radius is read at: screen.tsx:1" in rp.getvalue(), rp.getvalue()
            _, idx = load()
            assert resolve(idx, "component.btn.radius", "small") == "24px" and resolve(idx, "component.btn.size", "small") == "32px", rp.getvalue()
            assert "stop searching" in rp.getvalue() and "component.btn.radius" in rp.getvalue().split("Nearest by name:")[1], rp.getvalue()
            assert "not moved" in out.getvalue() and "  theme.y.ring #8e90f5  | --ring" in out.getvalue(), out.getvalue()
    print("ok: selftest")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["set"]:
        cmd_set(a[1:])
    elif a[:1] == ["get"] and len(a) == 2:
        cmd_get(a[1])
    elif a[:1] == ["find"] and len(a) > 1:
        cmd_find(a[1:])
    elif a[:1] == ["repoint"]:
        cmd_repoint(a[1:])
    elif a[:1] == ["rm"] and len(a) == 2:
        cmd_rm(a[1])
    elif a[:1] == ["sweep"]:
        cmd_sweep()
    elif a[:1] == ["selftest"]:
        selftest()
    elif a[:1] == ["map"]:
        print(write_map())
    elif a[:1] == ["init"]:
        print(init())
    else:
        fail(__doc__)
