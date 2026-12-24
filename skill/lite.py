#!/usr/bin/env python3
"""GTC lite: the same model kept in one hand-edited tokens.css, with no JSON tree and no build.

A lite root is a folder whose tokens.css starts with the marker line below and that holds no
global/ theme/ component/ tree. The file uses the names and selectors css.py writes, so it reads
back into a token tree, and validate.py checks that tree against the same rules.

Run: python3 lite.py <root | tokens.css>        check a lite file against the GTC rules
     python3 lite.py --new <dir>                write a lite tokens.css from the starter template, with drift.py beside it
     python3 lite.py --json <root | tokens.css> write the JSON tree beside it (the move to the full package)
     python3 lite.py --selftest"""
import re, sys, shutil, pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.argv, _argv = sys.argv[:1], sys.argv   # validate.py reads its root from argv on import
import css, migrate, validate
sys.argv = _argv

MARKER = "/* GTC lite. This file is the source"
HEADER = MARKER + """: edit it by hand, nothing is generated.
   global: raw values. A brand is a [data-brand="<name>"] block that overrides Global colour steps.
   A platform (ios, android) is a [data-platform="ios"], .ios block that overrides Global values such as a font family.
   Name the platform in the defaults and theme selectors too: `lite.py` prints the exact ones.
   theme: looks. Each token points at a Global step with var(), once per theme block.
   component: structure. Each token points at a Global step, one block per component and size.
   Raw values live in Global only. Write colours as #rrggbb. Add a Global step before a token that needs one.
   Add a brand: copy a [data-brand] block, rename it and set its steps. Theme and Component stay as they are. Then run `python3 drift.py`.
   Redesign one theme: repoint the tokens in that theme's block. Then run `python3 drift.py`.
   Retone neutrals: point the Theme tokens at other base steps, block by block. Every brand follows. Then run `python3 drift.py`.
   Use a mode: data-brand="ocean", data-theme="dark" or class="dark" on <html> or on any one element;
   data-component="button" data-size="small" on the component's own element.
   Check after an edit: /gtc-tokens audit
   `python3 drift.py` lists the places in your code that write a changed token's colour by hand. The change does not reach them until you fix them. */"""
VAR = re.compile(r"var\((--[\w-]+)\)")
LENGTH = r"-?[\d.]+(?:px|rem)"
SHADOW = re.compile(rf"(inset )?({LENGTH}|0) ({LENGTH}|0) ({LENGTH}|0) ({LENGTH}|0) (#[0-9a-fA-F]{{3,8}})")


def is_lite(root):
    f = root / "tokens.css"
    return f.is_file() and f.read_text().startswith(MARKER) and not has_tree(root)


def has_tree(root):
    return any((root / g).is_dir() for g in validate.GROUPS) or any(root.glob("tokens.json")) or any(root.glob("*.tokens.json"))


def blocks(text):
    """-> [(selector, [(name, value)])] in file order."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return [(" ".join(s.split()), re.findall(r"(--[\w-]+)\s*:\s*([^;]+?)\s*;", b)) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", text)]


def words():
    """Level names that hold a hyphen themselves (size-unit, font-size): the template's own, plus the Global subgroups."""
    out = set(validate.GLOBAL_SUBGROUPS) | validate.THEME_MODES
    def keys(n):
        for k, v in n.items() if isinstance(n, dict) else ():
            if not k.startswith("$"): out.add(k); keys(v)
    keys(css.load(HERE / "template"))
    return {w for w in out if "-" in w}


def path(name, known):
    """--theme-button-primary-surface -> theme.button.primary.surface.
    Limit: a CSS name cannot tell a dot from a hyphen, so a hyphen is a level break unless the level is in
    `known`; the CSS written back is the same either way. Confirm the split with the user when moving to JSON."""
    for pre in validate.FACTUAL:   # global.size-unit.12, letter-spacing.-0-2: the key is whatever follows the scale
        if name.startswith(css.var(pre) + "-"):
            key = name[len(css.var(pre)) + 1:]
            return pre + (key if validate.FACTUAL_KEY.fullmatch(key) else key.replace("-", "."))
    parts, out = name[2:].split("-"), []
    while parts:
        n = next((n for n in (4, 3, 2) if "-".join(parts[:n]) in known and len(parts) >= n), 1)
        out.append("-".join(parts[:n])); parts = parts[n:]
    return ".".join(out)


def value(v, name, errors):
    """CSS value -> ($type, value in the notation migrate.py reads). An alias has no type of its own."""
    m = VAR.fullmatch(v)
    if m: return None, m.group(1)
    if re.match(r"(rgba?|hsla?|oklch|oklab|lab|lch|color)\(", v):
        errors.append(f"colour not written as #rrggbb: {name}: {v}")
    if re.fullmatch(r"#[0-9a-fA-F]{3,8}", v): return "color", v
    if re.fullmatch(LENGTH, v): return "dimension", v
    if re.fullmatch(r"-?[\d.]+m?s", v): return "duration", v
    if re.fullmatch(r"-?[\d.]+", v): return ("fontWeight" if "font-weight" in name else "number"), migrate.num(v)
    if v.startswith("cubic-bezier("): return "cubicBezier", [migrate.num(x) for x in re.findall(r"-?[\d.]+", v)]
    if all(SHADOW.fullmatch(x.strip()) for x in v.split(",")):
        layers = [{**({"inset": True} if m[1] else {}), "color": m[6], **dict(zip(("offsetX", "offsetY", "blur", "spread"), (x if x != "0" else "0px" for x in m.groups()[1:5])))}
                  for m in (SHADOW.fullmatch(x.strip()) for x in v.split(","))]
        return "shadow", layers[0] if len(layers) == 1 else layers
    if v in ("solid", "dashed", "dotted", "double", "groove", "ridge", "outset", "inset"): return "strokeStyle", v
    if "font-weight" in name: return "fontWeight", v
    return "fontFamily", [x.strip().strip("\"'") for x in v.split(",")] if "," in v else v.strip("\"'")


def read(text):
    """A lite tokens.css -> (token tree as validate.py reads it, errors a tree cannot carry)."""
    errors, flat, raw = [], {}, {}   # flat: dotted path -> node; raw: var name -> (type, value, modes)
    bl = blocks(text)
    comps = {m for s, _ in bl for m in re.findall(r'\[data-component="([\w-]+)"\]', s)}
    known = words() | {c for c in comps if "-" in c}
    platforms = {m for m in css.PLATFORM_MODES if any(s == css.platform_sel(m) for s, _ in bl)}
    defaults = css.defaults_sel(platforms)   # a platform the file uses is named in the defaults and theme selectors, as css.py writes them
    for sel, decls in bl:
        brand = re.fullmatch(r'\[data-brand="([\w-]+)"\]', sel)
        platform = re.fullmatch(r'\[data-platform="([\w-]+)"\], \.\1', sel) if sel in map(css.platform_sel, platforms) else None
        theme = re.match(r'\[data-theme="([\w-]+)"\], ', sel)
        want = css.theme_sel(theme[1], platforms) if theme else defaults if sel.startswith(":root,") else None
        if want and sel != want:
            errors.append(f"selector must be `{want}`: {sel}")
            if theme is None: sel = defaults   # read its tokens all the same, so one wrong selector is one error
        size = re.fullmatch(r'\[data-component="([\w-]+)"\]\[data-size="([\w-]+)"\]', sel)
        if re.fullmatch(r':where\(\[data-brand\](, \[data-(theme|platform)="[\w-]+"\]|, \.[\w-]+)*\)', sel): continue   # css.py's text colour for an element that switches theme: no token
        if not (sel in (":root", defaults) or brand or platform or theme or size):
            errors.append(f"selector is not a GTC block (:root, the defaults block, a brand, a platform, a theme or a component size): {sel}")
            continue
        for name, v in decls:
            group = name[2:].split("-")[0]
            t, v = value(v, name, errors)
            node = raw.setdefault(name, [None, None, {}])
            if sel in (":root", defaults):
                if (sel == ":root") != (group == "global"):
                    errors.append(f"default in the wrong block (Global in :root, Theme and Component in `{defaults}`): {name}")
                node[0], node[1] = t, v
                continue
            if brand and brand[1] in css.PLATFORM_MODES:
                errors.append(f"platform written as a brand (use `{css.platform_sel(brand[1])}`): {name} [{brand[1]}]")
            if platform and group != "global":
                errors.append(f"platform block sets a {group} token (a platform overrides Global only): {name} [{platform[1]}]")
            if brand and group != "global":
                errors.append(f"brand block sets a {group} token (a brand overrides Global only): {name} [{brand[1]}]")
            if size and not name.startswith(f"--component-{size[1]}-"):
                errors.append(f"size block of {size[1]} sets another element's token: {name}")
            node[2][(brand or platform or theme or size)[size and 2 or 1]] = v
            node[0] = node[0] or t
    ref = lambda v: "{" + path(v, known) + "}" if isinstance(v, str) and v.startswith("--") else v
    def typ(name, seen=()):   # an alias takes the type of the token it points at
        t, v, modes = raw.get(name, (None, None, {}))
        nxt = next((x for x in [v, *modes.values()] if isinstance(x, str) and x.startswith("--")), None)
        return t or (typ(nxt, seen + (name,)) if nxt and nxt not in seen else None)
    for name, (t, v, modes) in raw.items():
        if v is None:
            errors.append(f"no default value (a mode block sets it, no defaults block does): {name}")
            continue
        t, group = typ(name), name[2:].split("-")[0]
        conv = lambda x: migrate.conv(t, ref(x))
        node = {**({"$type": t} if t else {}), "$value": conv(v)}
        if modes:
            first = {} if group == "global" else {"medium" if modes.keys() & validate.SIZE_MODES else "light": conv(v)}
            node["$extensions"] = {validate.MODE: {**first, **{m: conv(x) for m, x in modes.items()}}}
        flat[path(name, known)] = node
    tree = {}
    for p, node in flat.items():
        at = tree
        for k in p.split(".")[:-1]:
            at = at.setdefault(k, {})
            if "$value" in at: errors.append(f"a token and a group share one name: {p}"); break
        else:
            at[p.split(".")[-1]] = node
    return tree, errors


def check(text):
    tree, errors = read(text)
    tokens, more = validate.check(tree)
    return tree, tokens, errors + more


def new():
    """The starter template as a lite file: every Theme and Component token, the Global steps they point at,
    and each colour ramp whole. A type the product does not use stays out until a token needs it."""
    bl = blocks(css.emit(HERE / "template", lambda m: None))
    used = {n for _, ds in bl for n, _ in ds if not n.startswith("--global-")}
    while True:
        more = {m for _, ds in bl for n, v in ds if n in used for m in VAR.findall(v)} - used
        if not more: break
        used |= more
    ramps = {n.rsplit("-", 1)[0] for n in used if n.startswith("--global-color-")}
    used |= {n for _, ds in bl for n, _ in ds if n.rsplit("-", 1)[0] in ramps}
    order = lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)]   # base-2 before base-10
    out = [HEADER, ""]
    for sel, ds in bl:
        ds = sorted((d for d in ds if d[0] in used), key=lambda d: order(d[0]))
        if ds: out += [f"{sel} {{"] + [f"  {n}: {v};" for n, v in ds] + ["}", ""]
    return "\n".join(out)


def to_json(text, root):
    """Write the tree under root in the template's layout: one file per folder, one file per brand or platform."""
    tree, tokens, errors = check(text)
    if errors: return errors
    flat = dict(t for k, v in tree.items() for t in css.tokens(v, (k,)))
    files = {}
    for p, node in flat.items():
        g, sub = p.split(".")[:2]
        modes = node.get("$extensions", {}).get(validate.MODE, {})
        parts = [(f"{g}/{sub}/{sub}.json", {k: v for k, v in node.items() if g != "global" or k != "$extensions"})]
        if g == "global":   # a brand or platform file holds only that mode's values
            parts += [(f"{g}/{sub}/{'platform' if m in css.PLATFORM_MODES else 'brand'}.{m}.json", {"$extensions": {validate.MODE: {m: v}}}) for m, v in modes.items()]
        for f, n in parts:
            at = files.setdefault(f, {})
            for k in p.split(".")[:-1]: at = at.setdefault(k, {})
            at[p.split(".")[-1]] = n
    for f, t in files.items():
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text(migrate.dump(t) + "\n")
    back, _ = read(css.emit(root, lambda m: None))   # the tree must write the CSS it came from
    if back != tree:
        for g in validate.GROUPS: shutil.rmtree(root / g, ignore_errors=True)
        return ["the tree does not write the same CSS back; nothing was kept. Report this file as a lite.py bug."]
    return []


def selftest():
    import tempfile
    lite = new()
    tree, tokens, errors = check(lite)
    assert not errors, errors
    assert "theme.button.primary.alpha.hover" in tokens and "component.button.spacing-gap" in tokens and "global.size-unit.24" in tokens, sorted(tokens)
    assert "--global-motion" not in lite and "--global-color-base-5" in lite, "unused types stay out, a ramp stays whole"
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / "tokens.css").write_text(lite)
        assert is_lite(d)
        assert not to_json(lite, d) and not is_lite(d), "the tree is written and the root is no longer lite"
        decls = lambda t: {(s, n, v) for s, ds in blocks(t) for n, v in ds}
        assert decls(css.emit(d, lambda m: None)) == decls(lite), "css.py writes the same declarations back"
        assert (d / "global/color/brand.ocean.json").exists() and "ocean" not in (d / "global/color/color.json").read_text()
    full = css.emit(HERE / "template", lambda m: None)   # every value shape css.py writes reads back
    assert read(full) == (css.load(HERE / "template"), []), "the whole template reads back as the tree it was written from"
    assert path("--global-typography-letter-spacing--0-2", set()) == "global.typography.letter-spacing.-0-2"
    assert path("--global-border-style-solid", set()) == "global.border.style.solid"
    assert path("--theme-alert-dialog-surface", {"alert-dialog"}) == "theme.alert-dialog.surface"
    bad = lambda css_text, want: any(want in e for e in check(css_text)[2]) or (_ for _ in ()).throw(AssertionError((want, check(css_text)[2])))
    bad(lite.replace("--theme-surface-page: var(--global-color-base-1)", "--theme-surface-page: #f5f5f5"), "raw value in theme/component")
    bad(lite.replace("--component-button-radius: var(--global-radius-8)", "--component-button-radius: var(--global-color-base-1)"), "looks live in theme")
    bad(lite.replace('[data-brand="ocean"] {', '[data-brand="ocean"] {\n  --theme-surface-page: var(--global-color-base-2);'), "a brand overrides Global only")
    ios = (lite.replace("[data-theme=\"light\"] {", '[data-platform="ios"], .ios, [data-theme="light"] {').replace(css.theme_sel("dark", ()), css.theme_sel("dark", {"ios"}))
           + '\n[data-platform="ios"], .ios {\n  --global-color-base-1: #f2f2f7;\n}\n')
    tree, _, errors = check(ios)
    assert not errors and tree["global"]["color"]["base"]["1"]["$extensions"][validate.MODE].keys() == {"ios"}, errors
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        assert not to_json(ios, d) and (d / "global/color/platform.ios.json").exists() and css.defaults_sel({"ios"}) in css.emit(d, lambda m: None), "a platform moves to JSON and back"
    bad(lite + '\n[data-platform="ios"], .ios {\n  --global-color-base-1: #f2f2f7;\n}\n', "selector must be `:root, [data-brand], [data-platform")
    bad(ios.replace("--global-color-base-1: #f2f2f7", "--theme-surface-page: var(--global-color-base-2)"), "a platform overrides Global only")
    bad(lite.replace('[data-brand="ocean"]', '[data-brand="ios"]'), "platform written as a brand")
    bad(lite + ".card { --theme-card-surface: var(--global-color-base-0); }\n", "not a GTC block")
    bad(lite.replace("--theme-text-default: var(--global-color-base-10)", "--theme-text-default: var(--global-color-base-99)"), "dangling ref")
    bad(lite.replace("--global-radius-8: 8px", "--global-radius-8: 10px"), "scale key not factual")
    bad(lite.replace("#ffffff", "rgb(255, 255, 255)"), "not written as #rrggbb")
    print("selftest OK")


def main(args):
    if args[:1] == ["--selftest"]: return selftest()
    if args[:1] == ["--new"] and len(args) == 2:
        root = pathlib.Path(args[1])
        if (root / "tokens.css").exists() or has_tree(root): sys.exit(f"{root} already holds tokens; nothing written")
        root.mkdir(parents=True, exist_ok=True)
        (root / "tokens.css").write_text(new())
        shutil.copy(HERE / "drift.py", root)   # the override check; it compares with the last committed tokens.css
        return print(f"wrote {root / 'tokens.css'} and drift.py")
    to_tree = args[:1] == ["--json"]
    if len(args) != 1 + to_tree: sys.exit(__doc__)
    root = pathlib.Path(args[-1])
    root = root.parent if root.is_file() else root
    if has_tree(root): sys.exit(f"{root} holds a JSON tree: it is a full GTC root and its tokens.css is generated. Use validate.py and css.py.")
    if not is_lite(root): sys.exit(f"{root} is not a lite root: tokens.css must start with `{MARKER}`")
    text = (root / "tokens.css").read_text()
    errors = to_json(text, root) if to_tree else check(text)[2]
    if errors: sys.exit("\n".join(errors))
    if to_tree: return print(f"wrote the JSON tree under {root}. tokens.css is generated from now on: run css.py to rewrite it.")
    print(f"OK: {len(check(text)[1])} tokens in a lite tokens.css pass the GTC rules.")


if __name__ == "__main__":
    main(sys.argv[1:])
