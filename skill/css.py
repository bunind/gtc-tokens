#!/usr/bin/env python3
"""Write a GTC token tree as one browser-ready tokens.css.

Every token becomes a CSS variable named by its path (theme.button.surface → --theme-button-surface);
an alias becomes var(). Defaults go in :root. Modes become override blocks:
  a mode on a Global token is a brand      → [data-brand="ocean"]
  a platform mode on a Global token        → [data-platform="ios"], .ios
  a theme mode (dark, high-contrast …)     → [data-theme="dark"], .dark
  a size mode on a Component token         → [data-component="button"][data-size="small"]
Every mode switches on the page root or on any one element. A var() is computed where it is declared,
so Theme / Component defaults are declared again on every [data-brand] and platform element (they pick up its
Global overrides) and theme blocks reach one inside them. A set with no platform mode gets no platform selector.
Limit: a [data-brand] inside a light subtree inside a dark one reads dark; add per-depth selectors if that nesting matters.

Run: python3 css.py [token-root] [out.css]   (defaults: this script's folder, <root>/tokens.css)
     python3 css.py --selftest"""
import json, re, sys, pathlib

REF = re.compile(r"^\{([^}]+)\}$")
MODE = "com.buninux.mode"   # $extensions key holding per-mode values
SIZE_MODES = {"2xsmall", "xsmall", "small", "medium", "large", "xlarge", "2xlarge"}
DEFAULT_MODES = {"light", "medium"}
PLATFORM_MODES = ("ios", "android")

def platform_sel(m): return f'[data-platform="{m}"], .{m}'

def switches(platforms):
    """The selectors of every element that overrides Global values: a brand, and each platform the set uses."""
    return ["[data-brand]"] + [s for m in sorted(platforms) for s in platform_sel(m).split(", ")]

def defaults_sel(platforms): return ", ".join([":root", *switches(platforms), '[data-theme="light"]'])

def theme_sel(m, platforms):
    own = [f'[data-theme="{m}"]', f".{m}"]
    return ", ".join(own + [f"{o} {s}" for s in switches(platforms) for o in own])

def load(root):
    merged = {}
    for f in sorted([*root.glob("*/**/*.json"), *root.glob("tokens.json"), *root.glob("*.tokens.json")]):
        def merge(dst, src):
            for k, v in src.items():
                if isinstance(v, dict) and isinstance(dst.get(k), dict): merge(dst[k], v)
                else: dst[k] = v
        merge(merged, json.loads(f.read_text()))
    return merged

def tokens(node, path=()):
    if isinstance(node, dict) and "$value" in node:
        yield ".".join(path), node
    elif isinstance(node, dict):
        for k, v in node.items():
            if not k.startswith("$"): yield from tokens(v, path + (k,))

def var(path):
    return "--" + re.sub(r"[^a-z0-9-]+", "-", path.lower().replace(".", "-")).strip("-")

def render(t, v, warn, at):
    if isinstance(v, dict) and "unit" in v:   # DTCG dimension / duration
        return f"{round(v['value'], 4):g}{v['unit']}"
    if isinstance(v, dict) and "components" in v:   # DTCG colour
        a = v.get("alpha", 1)
        alpha = f"{round(a * 255):02x}" if a < 1 else ""
        if v.get("colorSpace") == "srgb" and all(isinstance(c, (int, float)) for c in v["components"]):
            return "#" + "".join(f"{round(c * 255):02x}" for c in v["components"]) + alpha
        if "hex" in v: return v["hex"] + alpha
        # Limit: color() covers the predefined RGB / XYZ spaces; oklch, lab, hsl need their own functions
        return f"color({v.get('colorSpace')} {' '.join(str(c) for c in v['components'])} / {a})"
    if isinstance(v, str):
        m = REF.match(v)
        return f"var({var(m.group(1))})" if m else v
    if isinstance(v, bool): return str(v).lower()
    if isinstance(v, (int, float)):
        n = f"{round(v, 4):g}"
        return n if t in ("number", "fontWeight") else f"{n}px"
    if t == "cubicBezier" and isinstance(v, list):
        return f"cubic-bezier({', '.join(render('number', x, warn, at) for x in v)})"
    if t == "fontFamily" and isinstance(v, list):
        return ", ".join(x if re.fullmatch(r"[\w-]+", x) else json.dumps(x) for x in v)
    if t == "shadow":
        layers = v if isinstance(v, list) else [v]
        return ", ".join(" ".join(["inset"] * bool(s.get("inset")) + [render("dimension", s.get(k, 0), warn, at)
                         for k in ("offsetX", "offsetY", "blur", "spread")] + [render("color", s.get("color", "transparent"), warn, at)])
                         for s in layers)
    warn(f"{at}: no CSS form for {t} {json.dumps(v)[:60]}; written as-is")
    return json.dumps(v)

def header(data):
    """How-to comment for tokens.css, read from the tree: brands, and the colour steps Theme reads per mode."""
    every = dict(t for k, v in data.items() for t in tokens(v, (k,)))
    brands = sorted({m for p, n in every.items() if p.startswith("global.")
                     for m in n.get("$extensions", {}).get(MODE, {})} - DEFAULT_MODES)
    platforms = [b for b in brands if b in PLATFORM_MODES]
    brands = [b for b in brands if b not in PLATFORM_MODES]
    reads, modes = {}, set()   # global colour token -> theme modes it is read in (None = every mode)
    for p, n in every.items():
        if not p.startswith("theme."): continue
        mv = {m: v for m, v in n.get("$extensions", {}).get(MODE, {}).items() if m not in SIZE_MODES}
        modes |= set(mv)
        for m, v in (mv.items() if mv else [(None, n["$value"])]):
            r = REF.match(v) if isinstance(v, str) else None
            if r and r.group(1).startswith("global.color.") and every.get(r.group(1), {}).get("$type") == "color":
                reads.setdefault(r.group(1), set()).add(m)
    ramps = {}
    for p in every:   # keep the tree's own step order
        if p in reads:
            ramp, _, step = p[len("global.color."):].partition(".")
            label = ", ".join(sorted(modes if None in reads[p] else reads[p], key=lambda m: (m not in DEFAULT_MODES, m)))
            ramps.setdefault(ramp, []).append((step, label))
    def runs(ramp, steps):   # 0 1 2 4 → 0–2, 4 (consecutive in the ramp's own order)
        order = [p.rsplit(".", 1)[-1] for p in every if p.startswith(f"global.color.{ramp}.")]
        out = []
        for st, lab in steps:
            if out and out[-1][2] == lab and order.index(st) == order.index(out[-1][1]) + 1: out[-1][1] = st
            else: out.append([st, st, lab])
        groups = {}
        for a, b, lab in out: groups.setdefault(lab, []).append(a if a == b else f"{a}–{b}")
        return ", ".join(f"{', '.join(v)} [{lab}]" if lab else ", ".join(v) for lab, v in groups.items())
    read = "; ".join(f"{r}: {runs(r, st)}" for r, st in ramps.items()) or "none"
    return ["/* Generated from the GTC token tree by css.py — do not edit; change the tokens and rerun.",
            "   Rebuild: python3 migrate.py . && python3 validate.py && python3 css.py",
            "   css.py then runs `drift.py --fix`, the override check beside tokens.css: where your code writes a changed token's colour by hand, it writes var() of the token there, so the change reaches the place. It lists what it leaves. Leave those colours to it: a --global step or the new colour written there by hand keeps one theme's value in every theme.",
            "   Lengths: a hand-written copy of a changed radius, font size, line height, padding or gap on its own component's element is written as var() of the token by the rebuild; any other copy is listed with its line. Fix those lines; then `python3 drift.py` lists what is left without a rebuild.",
            '   Colours: write "#rrggbb"; the rebuild fills in components.',
            f"   Brands (modes on global.*): {', '.join(brands) or 'none yet'}.",
            *([f"   Platforms (modes on global.*): {', '.join(platforms)}. Edit them in global/<type>/platform.<name>.json."] if platforms else []),
            f"   Colour steps Theme reads: {read}.",
            "   Retone for everyone: edit those steps' $value. For one brand: set them in global/color/brand.<name>.json.",
            "   Theme points at Global steps, not colours: a Theme edit applies to every brand; no brand file changes.",
            "   How to change a value: README.md, nothing else. REFERENCE.md only to add, rename or move a token. */"]

def emit(root, warn=lambda m: print("warning: " + m, file=sys.stderr)):
    data = load(root)
    globaldecls, rootdecls, blocks = {}, {}, {}
    platforms = {m for p, n in tokens(data.get("global", {})) for m in n.get("$extensions", {}).get(MODE, {}) if m in PLATFORM_MODES}
    for path, n in (t for k, v in data.items() for t in tokens(v, (k,))):
        t, name = n.get("$type", ""), var(path)
        group, element = path.split(".")[0], path.split(".")[1] if "." in path else ""
        (globaldecls if group == "global" else rootdecls)[name] = render(t, n["$value"], warn, path)
        for mode, mv in n.get("$extensions", {}).get(MODE, {}).items():
            if mode in DEFAULT_MODES or mv == n["$value"]: continue
            if group == "global" and mode in PLATFORM_MODES: sel, order = platform_sel(mode), 1
            elif group == "global": sel, order = f'[data-brand="{mode}"]', 1
            elif mode in SIZE_MODES: sel, order = f'[data-component="{element}"][data-size="{mode}"]', 3
            else: sel, order = theme_sel(mode, platforms), 2
            blocks.setdefault((order, sel), {})[name] = render(t, mv, warn, f"{path}@{mode}")
    ramp = dict(tokens(data.get("global", {}).get("color", {}).get("brand", {})))   # a brand that sets some of its steps draws the default brand's colour in the others
    used = {k for k in ramp if "{global.color.brand." + k + "}" in json.dumps({k: v for k, v in data.items() if k != "global"})}
    has = {}
    for k, n in ramp.items():
        for m in n.get("$extensions", {}).get(MODE, {}): has.setdefault(m, set()).add(k)
    for m, steps in has.items():
        if m not in DEFAULT_MODES and m not in PLATFORM_MODES and used - steps: warn(f"brand {m} sets no value for global.color.brand.{', '.join(sorted(used - steps))}, which Theme or Component tokens read: it draws the default brand's colour there")
    out = header(data) + [""]
    defaults = [((0, ":root"), globaldecls), ((0, defaults_sel(platforms)), rootdecls)]
    for sel, decls in defaults + sorted(blocks.items()):
        out += [f"{sel[1]} {{"] + [f"  {k}: {v};" for k, v in sorted(decls.items())] + ["}", ""]
    themes = sorted({k[1].split('"')[1] for k in blocks if k[0] == 2})
    if themes and "--theme-text-default" in rootdecls:   # an element that switches theme or brand sets its own text colour: inherited text was resolved by its parent
        out += [":where(" + ", ".join(switches(platforms)) + ', [data-theme="light"], ' + ", ".join(f'[data-theme="{m}"], .{m}' for m in themes) + ") {", "  color: var(--theme-text-default);", "}", ""]   # :where(): no specificity, a component's own colour still wins; no .light: no block declares it
    return "\n".join(out)

def selftest():
    import tempfile, shutil
    here = pathlib.Path(__file__).parent
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        for g in ("global", "theme", "component"): shutil.copytree(here / "template" / g if (here / "template").exists() else here / g, root / g)
        warns = []
        css = emit(root, warns.append)
        (root / "global/typography/platform.ios.json").write_text(json.dumps({"global": {"typography": {"font-family": {"sans": {"$extensions": {MODE: {"ios": ["SF Pro", "sans-serif"]}}}}}}}))
        ios = emit(root, warns.append)
        part = json.loads((root / "global/color/brand.ocean.json").read_text().replace('"ocean"', '"lake"')); part["global"]["color"]["brand"].pop("2")
        (root / "global/color/brand.lake.json").write_text(json.dumps(part)); partial = []; emit(root, partial.append)
    assert not warns, warns
    assert len(partial) == 1 and "brand lake sets no value for global.color.brand.2," in partial[0], f"a brand that leaves out a step Theme reads: {partial}"
    assert "Brands (modes on global.*): ocean." in css and "brand: 2 [dark], 3 [light]" in css and "base: 0, 3, 6, 9–10 [light, dark], 1–2, 4 [light]" in css, css.split("*/")[0]
    assert '--theme-surface-page: var(--global-color-base-1);' in css, "theme default not in :root"
    assert ':root, [data-brand], [data-theme="light"] {\n' in css, "theme/component defaults not redeclared per brand"
    assert '[data-theme="dark"], .dark, [data-theme="dark"] [data-brand], .dark [data-brand] {' in css and '--theme-surface-page: var(--global-color-base-10);' in css, "dark block"
    assert '\n[data-brand="ocean"] {\n  --global-color-brand-2: #22d3ee;\n  --global-color-brand-3: #0e7490;\n}' in css, "brand block (brand file)"
    assert '[data-component="button"][data-size="small"] {' in css, "size block"
    assert ':where([data-brand], [data-theme="light"], [data-theme="dark"], .dark) {\n  color: var(--theme-text-default);\n}' in css, "a theme on one element sets its own text colour"
    assert "platform" not in css.lower() and ".ios" not in css, "no platform mode, no platform selector"
    assert '\n[data-platform="ios"], .ios {\n  --global-typography-font-family-sans: "SF Pro", sans-serif;\n}' in ios and '[data-brand="ios"]' not in ios, "platform block"
    assert ':root, [data-brand], [data-platform="ios"], .ios, [data-theme="light"] {\n' in ios, "defaults redeclared per platform"
    assert '[data-theme="dark"], .dark, [data-theme="dark"] [data-brand], .dark [data-brand], [data-theme="dark"] [data-platform="ios"], .dark [data-platform="ios"], [data-theme="dark"] .ios, .dark .ios {' in ios, "dark reaches a platform inside it"
    assert "Brands (modes on global.*): ocean." in ios and "Platforms (modes on global.*): ios." in ios, "header"
    assert 'cubic-bezier(0, 0, 1, 1)' in css and '0px 1px 2px 0px #0000001a' in css, "composite values"
    print("selftest OK")

if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]: selftest(); sys.exit()
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else root / "tokens.css"
    out.write_text(emit(root))
    print(f"wrote {out}")
    check = out.resolve().parent / "drift.py"   # the override check, when it stands beside tokens.css: the rebuild carries a colour change into the code
    if check.exists():
        import subprocess
        subprocess.run([sys.executable, str(check), "--fix"])   # its exit code is not the build's: deliberate values may stay listed
