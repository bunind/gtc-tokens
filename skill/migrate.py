#!/usr/bin/env python3
"""Rewrite a GTC token tree from the DTCG draft string notation to DTCG 2025.10, in place.

  color      "#6366f1" / "#0000001a"   → { colorSpace: "srgb", components: [r, g, b], alpha?, hex: "#rrggbb" }
             { colorSpace, hex } (no components) → the same, alpha kept
  dimension  "16px" / "1rem" / 16      → { value: 16, unit: "px" }
  duration   "200ms" / "0.2s"          → { value: 200, unit: "ms" }
  fontFamily "Inter, sans-serif"       → ["Inter", "sans-serif"]
  shadow     colour and lengths inside → the shapes above
  modes      $extensions.mode          → $extensions["com.buninux.mode"]; a token holding only modes
             (a brand file) takes its $type from the file that holds its $value

Aliases and values already in the new shape are left alone, so a second run changes nothing.
Run: python3 migrate.py <token-root>     (every *.json under it)
     python3 migrate.py --selftest"""
import json, re, sys, pathlib

MODE = "com.buninux.mode"
REF = re.compile(r"^\{[^}]+\}$")

def num(s):
    n = float(s)
    return int(n) if n == int(n) else n

def color(v):
    m = re.fullmatch(r"#([0-9a-fA-F]{3,8})", v)
    if not m or len(m.group(1)) in (5, 7): return v
    h = m.group(1).lower()
    if len(h) < 6: h = "".join(c * 2 for c in h)
    out = {"colorSpace": "srgb", "components": [num(round(int(h[i:i + 2], 16) / 255, 4)) for i in (0, 2, 4)]}
    if len(h) == 8 and h[6:] != "ff": out["alpha"] = num(round(int(h[6:], 16) / 255, 4))
    return {**out, "hex": "#" + h[:6]}

def unit(v, units, default):
    if isinstance(v, bool): return v
    if isinstance(v, (int, float)): return {"value": v, "unit": default}
    m = re.fullmatch(rf"(-?[\d.]+)({units})", v) if isinstance(v, str) else None
    return {"value": num(m.group(1)), "unit": m.group(2)} if m else v

def conv(t, v):
    if isinstance(v, str) and REF.match(v): return v
    if t == "color" and isinstance(v, str): return color(v)
    if t == "color" and isinstance(v, dict) and "components" not in v and isinstance(v.get("hex"), str):
        out = color(v["hex"])   # DTCG 2025.10 requires components; hex is only a fallback
        return {**out, "alpha": v["alpha"]} if "alpha" in v and isinstance(out, dict) else out
    if t == "dimension": return unit(v, "px|rem", "px")
    if t == "duration": return unit(v, "ms|s", "ms")
    if t == "fontFamily" and isinstance(v, str) and "," in v: return [x.strip().strip("\"'") for x in v.split(",")]
    if t == "shadow" and isinstance(v, list): return [conv(t, x) for x in v]
    if t == "shadow" and isinstance(v, dict):
        return {k: conv("color" if k == "color" else "dimension", x) if k != "inset" else x for k, x in v.items()}
    return v

def types(node, path=(), out=None):
    """path -> $type of every token, so a file holding only modes (brand.ocean.json) knows its types."""
    out = {} if out is None else out
    if isinstance(node, dict):
        if "$type" in node and "$value" in node: out[path] = node["$type"]
        for k, v in node.items():
            if not k.startswith("$"): types(v, path + (k,), out)
    return out

def migrate(node, known=None, path=()):
    if not isinstance(node, dict): return
    ext = node.get("$extensions")
    has_modes = isinstance(ext, dict) and ("mode" in ext or MODE in ext)
    if "$value" in node or has_modes:
        t = node.get("$type") or (known or {}).get(path)
        if "$value" in node: node["$value"] = conv(t, node["$value"])
        if has_modes:
            modes = ext.pop("mode") if "mode" in ext else ext[MODE]
            ext[MODE] = {k: conv(t, x) for k, x in modes.items()}
        return
    for k, v in node.items():
        if not k.startswith("$"): migrate(v, known, path + (k,))

# one token per line, groups indented: the tree stays readable with object values
def dump(n, d=0):
    if not isinstance(n, dict) or "$value" in n or "$extensions" in n: return json.dumps(n, ensure_ascii=False)
    pad = "  " * (d + 1)
    return "{\n" + ",\n".join(f"{pad}{json.dumps(k)}: {dump(v, d + 1)}" for k, v in n.items()) + "\n" + "  " * d + "}"

def selftest():
    t = {"g": {"a": {"$type": "color", "$value": "#0000001a", "$extensions": {"mode": {"ocean": "#fff", "x": "{g.b}"}}},
               "b": {"$type": "dimension", "$value": "-0.2px"}, "c": {"$type": "duration", "$value": "200ms"},
               "d": {"$type": "fontFamily", "$value": "Inter, sans-serif"}, "e": {"$type": "dimension", "$value": "{g.b}"},
               "h": {"$type": "color", "$value": {"colorSpace": "srgb", "hex": "#fb923c"}},
               "f": {"$type": "shadow", "$value": {"color": "#000000", "offsetX": "0px", "offsetY": "1px", "blur": "2px", "spread": "0px"}}}}
    migrate(t); once = json.dumps(t); migrate(t)
    assert json.dumps(t) == once, "second run changed the tree"
    g = t["g"]
    assert g["a"]["$value"] == {"colorSpace": "srgb", "components": [0, 0, 0], "alpha": 0.102, "hex": "#000000"}, g["a"]
    assert g["a"]["$extensions"] == {MODE: {"ocean": {"colorSpace": "srgb", "components": [1, 1, 1], "hex": "#ffffff"}, "x": "{g.b}"}}
    assert g["b"]["$value"] == {"value": -0.2, "unit": "px"} and g["c"]["$value"] == {"value": 200, "unit": "ms"}
    assert g["h"]["$value"] == {"colorSpace": "srgb", "components": [0.9843, 0.5725, 0.2353], "hex": "#fb923c"}, g["h"]
    assert g["d"]["$value"] == ["Inter", "sans-serif"] and g["e"]["$value"] == "{g.b}"
    assert g["f"]["$value"]["offsetY"] == {"value": 1, "unit": "px"} and g["f"]["$value"]["color"]["hex"] == "#000000"
    assert json.loads(dump(t)) == t
    brand = {"g": {"a": {"$extensions": {MODE: {"ocean": "#0e7490"}}}}}   # a brand file: modes only, $type lives in color.json
    migrate(brand, types({"g": {"a": {"$type": "color", "$value": "#fff"}}}))
    assert brand["g"]["a"]["$extensions"][MODE]["ocean"]["hex"] == "#0e7490", brand
    print("selftest OK")

if __name__ == "__main__":
    if sys.argv[1:2] == ["--selftest"]: selftest(); sys.exit()
    if len(sys.argv) < 2: sys.exit(__doc__)
    changed, files = 0, [f for f in sorted(pathlib.Path(sys.argv[1]).rglob("*.json"))
                         if not f.name.startswith("_") and "node_modules" not in f.parts]
    known = {}
    for f in files: types(json.loads(f.read_text()), out=known)
    for f in files:
        tree = json.loads(f.read_text())
        before = json.dumps(tree)
        migrate(tree, known)
        if json.dumps(tree) != before:
            f.write_text(dump(tree) + "\n"); changed += 1
    print(f"migrated {changed} file(s) to DTCG 2025.10")
