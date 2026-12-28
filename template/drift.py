#!/usr/bin/env python3
"""GTC override check, for a lite root and a full one. Usage: python3 drift.py [folder ...] [--old <git ref | file>] [--all] [--fix] [--as <colour>=<token> ...] [--on <element> ...] [--selftest]

A colour written by hand in the code that repeats a token's value does not follow the token. After you change
a colour in tokens.css, this lists every such place, so you see where the change does not reach.

- It compares tokens.css beside this file with the last committed one (git HEAD). In a full root tokens.css is
  generated: commit it, rebuild after a change, then run this. --old names another commit
  (--old main, --old HEAD~1) or a file that holds the earlier tokens. No file of its own is kept.
- A token that holds another colour now, in any brand or theme, has changed. Every colour it held before is
  looked for in the code, and so is every colour of a Theme or Component token the change adds: a place that
  writes it by hand may stand for the new token. They are looked for written as hex, rgb(), hsl() or oklch().
  Colour names, color-mix(), lab() and lch() are not read.
- A token whose value is written as color(), which css.py writes for a wide-gamut colour, is not read either:
  the run says how many, and a change to one of them is not checked.
- A colour that an unchanged Theme or Component token also holds may belong to either: a hand-written white,
  for one. Those are grouped by colour, up to 20 places each. --all lists every place.
- With no folder it searches the project: the nearest folder above this file with .git or package.json.
- A line that holds `drift-ok` is skipped: the value is meant to stay as written.
- Exit 0: nothing found. Exit 1: places listed. Exit 2: nothing could be compared or searched.
  Exit 3: only colours that an unchanged token holds too, or copies a moved rule left behind (below), are left. Read
  them and report them; then the run is done.

- --fix writes var() of the token in place of a listed colour where the property it sits under leaves one token
  to choose: background reads a `surface` token, color a `text` one, border and outline a `border` one, fill and
  stroke an `icon` one. A token that held the colour in the default theme goes before one that held it only in
  another. Tokens that hold the same colours in every brand and theme count as one. It edits markup
  and component files, never a stylesheet or an .svg: a colour there may be a rule of its own, so it stays listed.
- --as '#525252=--theme-text-description' (repeat it for more colours): where a listed colour may stand for several
  tokens, you name the one, a Theme or Component token. Every listed copy of that colour whose property reads that
  token's role (color for a text token, background for a surface one, and so on) gets var() of it. Other colours,
  other properties, stylesheets and drift-ok lines stay as they are; add --fix to also write what --fix settles.

- A stylesheet rule that reads another token since the compared commit (color: var(--A) to var(--B)) changes no token
  value, so the rule moves and the hand-written copies of A's colour on its elements stay. They are listed by element.
  The same colour on another element may still belong to A, so --as writes var(--B) only on the elements you name:
  --as '#525252=--theme-text-link' --on '.badge'. --on takes one tag, class or attribute, or several joined
  (span.badge, [data-component="badge"]); repeat it for more. Unlike --fix, this changes how those elements look.
  The rule is found in any stylesheet of the repository, inside @layer and @media too; the copies are looked for in the
  folders you name. Not seen: a rule in a <style> block or in a stylesheet renamed by the same change, a selector that
  was rewritten, @apply, and a class swapped in markup. It needs git: with an --old file this part is skipped.

- Lengths too: a radius, font size, line height, padding or gap token whose px or rem value changed in any size mode
  has its old value listed under the properties its name is for (a `radius` token under border-radius and
  rounded-[...], a `font-size` one under font-size and text-[...], a padding-x one under padding-inline and px-[...],
  and so on). Lengths do not change the exit code. --fix writes var() of a Component length token only where the
  element or rule the length sits on is that token's component (its tag, class or data-component), outside
  stylesheets and not inside a shorthand with several values. Every other copy is listed only: 8px is common,
  so whether a place stands for the token is yours to judge. A size, width or height token is not looked for: an
  element's height is usually the token plus padding, so a hand-written height rarely repeats the token's own value.

Nothing is edited without --fix or --as. It does not know the framework, or which rule wins on an element."""
import colorsys, itertools, math, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP = {"node_modules", "dist", "build", "out", "coverage", "vendor"}   # and every folder whose name starts with a dot
EXT = {".html", ".htm", ".css", ".scss", ".sass", ".less", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".mdx", ".svg"}
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch)\([^()]*\)")
SHEETS = {".css", ".scss", ".sass", ".less", ".svg"}   # --fix leaves these alone
READS = "hex, rgb(), hsl() and oklch() are read; colour names, color-mix(), lab() and lch() are not"


def colour(text):
    """A colour as written -> ((r, g, b, a) in 0..255, tolerance per channel), or None when this does not read it."""
    c = text.strip().lower()
    if c.startswith("#"):
        h = c[1:] if len(c) not in (4, 5) else "".join(x * 2 for x in c[1:])
        if len(h) not in (6, 8) or not re.fullmatch(r"[0-9a-f]+", h): return None
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(h[6:8] or "ff", 16),), 0
    m = re.fullmatch(r"(rgb|hsl|oklch)a?\(([^()]*)\)", c)
    parts = [p for p in re.split(r"[\s,/_]+", m[2].strip()) if p] if m else []   # _ is a space in a Tailwind arbitrary value
    if len(parts) not in (3, 4): return None
    num = lambda x, whole: float(x[:-1]) / 100 * whole if x.endswith("%") else float(x)
    try:   # `none`, calc(), var() and angles other than deg are not read
        alpha = round(min(max(num(parts[3], 1), 0), 1) * 255) if len(parts) == 4 else 255
        if m[1] == "rgb":
            rgb, tol = [num(p, 255) / 255 for p in parts[:3]], int("%" in m[2] or "." in m[2])
        elif m[1] == "hsl":
            h, s, l = float(parts[0].removesuffix("deg")), num(parts[1], 1), num(parts[2], 1)
            if not (parts[1].endswith("%") and parts[2].endswith("%")): return None
            rgb, tol = colorsys.hls_to_rgb(h % 360 / 360, l, s), 2
        else:
            rgb, tol = oklch(num(parts[0], 1), num(parts[1], 0.4), float(parts[2].removesuffix("deg"))), 2
    except ValueError:
        return None
    # Limit: tolerance 2 of 255 for hsl() and oklch(), whose rounded numbers rarely land on the exact hex.
    # Two tokens closer than that read as one colour; narrow it if a ramp ever holds such steps.
    return tuple(round(min(max(x, 0), 1) * 255) for x in rgb) + (alpha,), tol


def oklch(l, c, h):
    """OKLCH -> sRGB in 0..1, unclamped (Ottosson's OKLab matrices)."""
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    l_, m_, s_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3, (l - 0.1055613458 * a - 0.0638541728 * b) ** 3, (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    lin = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
           -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
           -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
    return [12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in lin]


def blocks(css):
    """-> ([(selector, body)] for the rules at the top level, the number of rules nested in @media and the like)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, nested, depth, start = [], 0, 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            depth += 1
            if depth == 1: sel, body = css[start:i].rsplit(";", 1)[-1].strip(), i + 1
            else: nested += 1
        elif ch == "}" and depth:
            depth -= 1
            if not depth:
                if not sel.startswith("@"): out.append((sel, css[body:i]))
                start = i + 1
    return out, nested


def colours(css):
    """(brand, theme, token) -> (r, g, b, a), for every brand and theme block the file holds. '' is the default.
    A platform block counts as one more brand: a Global token holds brand or platform values, never both, so no colour
    exists only where the two meet."""
    base, brands, themes = {}, {}, {}
    for sel, body in blocks(css)[0]:
        d = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+?)\s*(?:;|$)", body))
        brand, theme = re.match(r'\[data-(?:brand|platform)="([\w-]+)"\]', sel), re.search(r'\[data-theme="([\w-]+)"\]', sel)
        if ":root" in sel: base.update(d)
        elif "data-component" in sel: continue   # sizes: lengths, not colours
        elif brand: brands.setdefault(brand[1], {}).update(d)
        elif theme: themes.setdefault(theme[1], {}).update(d)
    out = {}
    for (b, bd), (t, td) in itertools.product([("", {}), *brands.items()], [("", {}), *themes.items()]):
        env = {**base, **bd, **td}
        for name, v in env.items():
            for _ in range(20):   # follow var() to the raw value
                m = re.fullmatch(r"var\((--[\w-]+)\)", v)
                if not m: break
                v = env.get(m[1], "")
            if colour(v): out[b, t, name] = colour(v)[0]
    return out


def stale(now, before):
    """-> (listed, shared): colour -> the changed tokens that held it.
    A token that holds another colour now, in any brand or theme, has changed, and an element that writes one of its
    colours by hand is pinned out of it. A new brand or theme is compared with the one it falls back to. `shared`
    holds the colours that a Theme or Component token which did not change holds as well."""
    new, old = colours(now), colours(before)
    brands, themes = {k[0] for k in old}, {k[1] for k in old}
    was = lambda b, t, name: old.get((b if b in brands else "", t if t in themes else "", name))
    changed = {k[2] for k, c in new.items() if was(*k) not in (None, c)}
    kept = {c for (_, _, name), c in old.items() if name not in changed and not name.startswith("--global-")}
    listed, shared = {}, {}
    for (_, _, name), c in old.items():
        if name in changed: (shared if c in kept else listed).setdefault(c, set()).add(name)
    added = {k[2] for k in new} - {k[2] for k in old}   # a new Theme or Component token: hand-written copies of its colours may stand for it
    for (_, _, name), c in new.items():
        if name in added and not name.startswith("--global-"): (shared if c in kept else listed).setdefault(c, set()).add(name)
    return listed, shared


def find(text, old):
    """A colour as written -> the colour of `old` it repeats, or None."""
    got = colour(text)
    if not got: return None
    c, tol = got
    return c if c in old else next((o for o in old if tol and max(abs(x - y) for x, y in zip(c, o)) <= tol), None)


def reads(before):
    """The text of a line up to a colour -> the word a token that fits there carries (surface, text, border, icon), or None."""
    m = re.search(r"(\w+)-\[$", before) or re.search(r"([\w-]+)\s*[:=]\s*[\"']?[^;:{}\"'=]*$", before)   # bg-[ in a class, or the property
    p = m[1].lower().replace("-", "") if m else ""
    return ("surface" if p in ("background", "backgroundcolor", "bg") else "border" if p.startswith("border") or p in ("outline", "outlinecolor", "ring")
            else "icon" if p in ("fill", "stroke") else "text" if p in ("color", "text") else None)


def chooser(now, before, moved):
    """-> pick(colour, word): the token to write for a hand-written `colour` under a property that reads `word`, or None.
    `moved`: colour -> the changed or added tokens that held it. A token fits when it held the colour and carries the word.
    Those that held it in the default theme go before those that held it only in another: a value written with no theme
    around it was read off the default one. One must be among the moved ones, and all that fit must hold the same colours
    in every brand and theme now."""
    new, old = colours(now), colours(before)
    held, value = {}, {}
    for (b, t, name), c in new.items(): value.setdefault(name, set()).add((b, t, c))
    was = {k[2] for k in old}
    for (_, theme, name), c in [*old.items(), *((k, c) for k, c in new.items() if k[2] not in was)]:   # and a token the change adds
        if not name.startswith("--global-"): held.setdefault(c, {}).setdefault(name, set()).add(theme)
    def pick(c, word):
        fits = {n for n in held.get(c, ()) if word in n.split("-")}
        fits = {n for n in fits if "" in held[c][n]} or fits
        if not fits & moved.get(c, set()) or len({frozenset(value.get(n, ())) for n in fits}) != 1: return None
        return min(fits, key=lambda n: (not n.startswith("--theme"), n))
    return pick


def rewrite(f, line):
    """Applies `line` to every line of `f` and writes it back only when the text changed. A file that is not UTF-8 is left
    as it is (its places stay listed): decoding it loosely and writing it back would drop the characters it could not read."""
    try:
        text = f.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return
    new = "".join(line(l) for l in text.splitlines(keepends=True))
    if new != text: f.write_bytes(new.encode("utf-8"))


def fix(hits, old, pick, assign=None):
    """Writes var() of the token over each hit that `pick` settles, outside stylesheets -> {token: places written}."""
    done = {}
    for f in sorted({h[0] for h in hits if h[0].suffix not in SHEETS}):
        def line(text):
            if "drift-ok" in text: return text
            def one(m):
                c = find(m[0], old)
                word = c and reads(text[:m.start()])
                named = assign and word and next((t for (a, tol), t in assign.items() if max(abs(x - y) for x, y in zip(a, c)) <= tol), None)   # rgb() or oklch() a step off still names it
                name = named if named and word in named.split("-") else c and word and pick(c, word)
                if name: done[name] = done.get(name, 0) + 1
                return f"var({name})" if name else m[0]
            return COLOUR.sub(one, text)
        # Limit: the property is read from the same line as the colour. A value split over lines, or a colour that a script
        # hands to something that cannot read var() (canvas), is not seen as such; the edits are printed, check them with git diff.
        rewrite(f, line)
    return done


def unread(css):
    """The number of token values written as color(): css.py writes those for a colour outside sRGB."""
    return len(re.findall(r"--[\w-]+\s*:\s*color\(", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))


# ---- lengths ----
LENGTH = re.compile(r"(?<![\w.#-])(\d*\.?\d+)(px|rem)\b", re.I)
# The properties a length token is for, by a word of its name. Class prefixes are Tailwind's arbitrary values (rounded-[8px]).
FAMILY = {"radius": ("borderradius", "bordertopleftradius", "bordertoprightradius", "borderbottomleftradius", "borderbottomrightradius", "rounded"),
          "fontsize": ("fontsize", "text"), "lineheight": ("lineheight", "leading"),
          "padding": ("padding", "paddinginline", "paddingblock", "paddingtop", "paddingright", "paddingbottom", "paddingleft", "p", "px", "py", "pt", "pr", "pb", "pl"),
          "gap": ("gap", "rowgap", "columngap", "gapx", "gapy")}


def family(name):
    """A token name -> the key of FAMILY it is for, or None (sizes, widths, heights and the rest are not looked for)."""
    words, flat = name.lstrip("-").split("-"), name.replace("-", "")
    return next((k for k in FAMILY if (k in words if k in ("radius", "padding", "gap") else k in flat)), None)


PROPERTY = {"radius", "font", "line", "padding", "gap", "spacing", "border", "size", "height", "width"}


def component_of(token):
    """--component-icon-button-radius -> icon-button: every word between `component` and the first property word,
    since a GTC level may hold hyphens (component.icon-button.radius). None for a token outside Component."""
    words = token.lstrip("-").split("-")
    if words[0] != "component": return None
    return "-".join(itertools.takewhile(lambda w: w not in PROPERTY, words[1:])) or None


def components(css):
    """The component names tokens.css knows: from its --component-* tokens and its [data-component] size-mode blocks."""
    out = {component_of(n) for n in re.findall(r"(--component-[\w-]+)\s*:", css)} | set(re.findall(r'\[data-component="([\w-]+)"\]', css))
    return {c.lower() for c in out if c}


def owner(seg, known):
    """The component the element or rule in `seg` (the text since the last `<` or `}`) belongs to, or None.
    Exact first: its tag (<icon-button>, <IconButton>), a whole class or data-component; in a CSS rule its selector's tag,
    class or [data-component]. Only when nothing known matches exactly, a custom element's suffix (<ui-button> -> button),
    the longest known one. A name inside another word or an attribute value (button-group, aria-label="Close button")
    does not count. Two exact matches -> None: the element is not one component's."""
    compact = {k.replace("-", ""): k for k in known}
    head = seg.split("{")[0]
    if "{" in seg and ("<" not in head or ">" in head):   # a CSS rule (in a stylesheet or a <style> on the same line): read its selector
        exact = set()
        for simple in re.split(r"[\s>+~,]+", head[head.rfind(">") + 1:].lower()):
            tag = re.match(r"[\w-]+", simple)
            exact |= {tag[0]} & known if tag else set()
            exact |= set(re.findall(r"\.([\w-]+)", simple)) & known
            exact |= set(re.findall(r"""\[data-component=["']?([\w-]+)["']?\]""", simple)) & known
        return exact.pop() if len(exact) == 1 else None
    tag = re.match(r"\s*<\s*([\w.-]+)", seg)
    t = tag[1].lower() if tag else ""
    exact = ({t} & known) | ({compact[t]} if t in compact else set())
    exact |= {m.lower() for m in re.findall(r"""\bdata-component\s*=\s*["']([\w-]+)["']""", seg)} & known
    for v in re.findall(r"""\bclass(?:Name)?\s*=\s*\{?\s*["'`]([^"'`]*)""", seg): exact |= set(v.lower().split()) & known
    if exact: return exact.pop() if len(exact) == 1 else None
    tail = [k for k in known if t.endswith("-" + k)]
    return max(tail, key=len) if tail else None


def others(line, at, ok, known):
    """`ok` without the Component tokens of another component: a length on an element or rule that belongs to a component
    tokens.css knows (an <input>, a .card) is that component's, not a copy of a changed button token. A place whose
    owner is not known stays listed."""
    seg = line[max(line.rfind("<", 0, at), line.rfind("}", 0, at), 0):at]
    own = owner(seg, known)
    return {n for n in ok if not own or component_of(n) in (None, own)}


def px(text):
    """'8px', '0.5rem' -> 8.0; anything else -> None."""
    m = re.fullmatch(r"(\d*\.?\d+)(px|rem)", text.strip().lower())
    return m and float(m[1]) * (16 if m[2] == "rem" else 1)


def lengths(css):
    """(scope, token) -> px, for :root ('') and every other top-level block (a size mode, a brand), var() followed.
    A scope is the block's first selector: the rest of a theme block's list grows when the set gets a platform."""
    blocks_, base = blocks(css)[0], {}
    for sel, body in blocks_:
        if ":root" in sel: base.update(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+?)\s*(?:;|$)", body))
    out = {}
    for sel, body in [(":root", "")] + [b for b in blocks_ if ":root" not in b[0]]:
        own = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+?)\s*(?:;|$)", body)); env = {**base, **own}
        for name in (env if sel == ":root" else own):
            v = env[name]
            for _ in range(20):
                m = re.fullmatch(r"var\((--[\w-]+)\)", v)
                if not m: break
                v = env.get(m[1], "")
            if family(name) and px(v) is not None: out["" if sel == ":root" else sel.split(",")[0], name] = px(v)
    return out


def moved_lengths(now, before):
    """-> old px value -> the changed tokens that held it, in any scope."""
    new, old = lengths(now), lengths(before)
    looked = {}
    for (scope, name), v in new.items():
        was = old.get((scope, name), old.get(("", name)))
        if was is not None and was != v: looked.setdefault(was, set()).add(name)
    return looked


def prop(before):
    """The text of a line up to a length -> the property or class prefix it sits under, flattened (border-radius -> borderradius)."""
    m = re.search(r"([\w-]+?)-\[$", before) or re.search(r"([\w-]+)\s*[:=]\s*[\"']?[^;:{}\"'=]*$", before)
    return m[1].lower().replace("-", "") if m else ""


AXES = {"x", "y", "inline", "block", "top", "right", "bottom", "left", "row", "column", "start", "end"}
# A longhand property -> the axis or side words a token must carry to fill it. A property not listed is a shorthand
# (padding, gap, border-radius, p-[], rounded-[]) or has no axis (font-size): only a token with no axis word fills it.
SIDE = {"paddinginline": {"x", "inline"}, "px": {"x", "inline"}, "paddingblock": {"y", "block"}, "py": {"y", "block"},
        "paddingtop": {"top"}, "pt": {"top"}, "paddingright": {"right"}, "pr": {"right"}, "paddingbottom": {"bottom"}, "pb": {"bottom"},
        "paddingleft": {"left"}, "pl": {"left"}, "rowgap": {"row", "y"}, "gapy": {"row", "y"}, "columngap": {"column", "x"}, "gapx": {"column", "x"},
        "bordertopleftradius": {"top", "left"}, "bordertoprightradius": {"top", "right"}, "borderbottomleftradius": {"bottom", "left"},
        "borderbottomrightradius": {"bottom", "right"}}


def fits(p, names):
    """The tokens of `names` whose family has property `p` and whose axis is the property's: padding-x fills padding-inline
    and px-[], never the padding shorthand, which sets all four sides."""
    def axis_ok(n):
        ax = set(n.lstrip("-").split("-")) & AXES
        want = SIDE.get(p)
        return not ax if want is None else bool(ax) and (ax <= want if len(want) == 2 and want & {"x", "y"} else ax == want)
    return {n for n in names if (p in FAMILY[family(n)] or (family(n) == "radius" and p.startswith("rounded"))) and axis_ok(n)}


def length_hits(dirs, looked, own, known=frozenset()):
    """-> ([(file, line number, text as written, px, tokens that fit, column)], files searched)."""
    hits, files = [], 0
    for d in dirs:
        for at, subs, names in os.walk(d):
            subs[:] = sorted(s for s in subs if s not in SKIP and not s.startswith("."))
            for f in sorted(Path(at) / n for n in names):
                if f.suffix not in EXT or f.resolve() in own: continue
                files += 1
                for n, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if "drift-ok" in line: continue
                    for m in LENGTH.finditer(line):
                        v = float(m[1]) * (16 if m[2].lower() == "rem" else 1)
                        ok = fits(prop(line[:m.start()]), looked.get(v, ()))
                        ok = others(line, m.start(), ok, known) if ok and known else ok
                        if ok: hits.append((f, n, m[0], v, ok, m.start()))
    return hits, files


def pick_length(line, at, ok, known):
    """The one Component token to write for a length at `at` in `line`, or None. Written only where the element or rule the
    length sits in belongs to that token's component (see owner); a length that only shares a size with it stays listed."""
    seg = line[max(line.rfind("<", 0, at), line.rfind("}", 0, at), 0):at]
    own = owner(seg, known)
    ok = {n for n in ok if own and component_of(n) == own}
    return ok.pop() if len(ok) == 1 else None


SHORTHAND = {"padding", "gap", "borderradius", "margin", "inset"}


def fix_lengths(hits, looked, known):
    """--fix: writes var() of the token over each listed length its own component's element or rule holds, outside
    stylesheets -> {token: places written}. A shorthand with several values is left: which value is which side is its own."""
    done = {}
    for f in sorted({h[0] for h in hits if h[0].suffix not in SHEETS}):
        def line(text):
            if "drift-ok" in text: return text
            def one(m):
                v = float(m[1]) * (16 if m[2].lower() == "rem" else 1)
                p = prop(text[:m.start()])
                ok = fits(p, looked.get(v, ()))
                if ok and p in SHORTHAND:
                    decl = re.split(r"[;\"'`{}]", text[text.rfind(":", 0, m.start()) + 1:].lstrip().lstrip("\"'`"))[0]
                    if len(re.sub(r"!\s*important", "", decl, flags=re.I).split()) != 1: ok = set()
                name = ok and pick_length(text, m.start(), ok, known)
                if name: done[name] = done.get(name, 0) + 1
                return ("length:" if text[:m.start()].endswith("text-[") else "") + f"var({name})" if name else m[0]
            return LENGTH.sub(one, text)
        rewrite(f, line)
    return done


def length_part(dirs, looked, own, known=frozenset(), fixing=False):
    """Lists hand-written copies of changed length tokens; with --fix first writes var() over those on the token's own
    component (see fix_lengths). Never sets the exit code: a length such as 8px is shared by much that is not the token."""
    hits = length_hits(dirs, looked, own, known)[0]
    if fixing and hits:
        done = fix_lengths(hits, looked, known)
        print(f"drift: --fix wrote var() over {sum(done.values())} of {len(hits)} hand-written lengths: "
              + (", ".join(f"{n} x var({t})" for t, n in sorted(done.items(), key=lambda d: -d[1])) or "none on its own component") + "."
              + " Each now follows the token in every size, brand and theme. Keep these edits. Name in your report the places whose look changes." * bool(done))
        hits = length_hits(dirs, looked, own, known)[0]
    shown = ", ".join(f"{v:g}px" for v in sorted(looked))
    if not hits:
        print(f"drift: no hand-written copy of a changed length ({shown}) was found under the properties those tokens are for")
        return
    print(f"drift: {len(hits)} hand-written lengths in {len({h[0] for h in hits})} files repeat a length token you changed ({shown}). "
          + ("--fix leaves these: each is in a stylesheet, holds several values (padding: 8px 12px), or does not sit on the token's own component alone. " if fixing else "They are listed, never edited, and do not change the exit code. ")
          + "Each place, the line as written, and the token it repeats:")
    lines = {}
    for f, n, text, v, ok, at in hits:
        if (f, n) not in lines: lines[f, n] = f.read_text(errors="ignore").splitlines()[n - 1]
        line = lines[f, n]; snip = line[max(at - 60, 0):at + len(text) + 20].strip()
        print(f"  {os.path.relpath(f)}:{n}  {'…' * (at > 60)}{snip}{'…' * (at + len(text) + 20 < len(line))}  was {', '.join(sorted(ok)[:3])}")
    print("Where a place stands for the token named, write var() of that token in place of the length. A value meant to stay as written stays: put `drift-ok` on its line.")
    print(f"drift: until then the change does not reach {'this place' if len(hits) == 1 else f'these {len(hits)} places'}. After fixing them, `python3 drift.py` lists what is left, no rebuild needed.")


# ---- rules pointed at another token ----
RULES = {".css", ".scss", ".sass", ".less"}
TOKEN = re.compile(r"var\(\s*(--(?:theme|component)-[\w-]+)")
PART = re.compile(r"""\.([\w-]+)|\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]|(::?[\w-]+(?:\([^()]*\))?)""")


def simple(sel):
    """'.card span.badge' -> (tag, classes, attributes, pseudos, it has an ancestor), read off its last part; None when it is not read."""
    parts = [p for p in re.split(r"[\s>+~]+(?![^\[(]*[\])])", sel.strip()) if p]
    m = re.match(r"[A-Za-z][\w.-]*?(?=[.\[:]|$)", parts[-1]) if parts else None
    rest, tag = parts[-1][m.end() if m else 0:] if parts else "", m[0] if m else ""
    if not (tag or rest) or PART.sub("", rest): return None
    got = [p.groups() for p in PART.finditer(rest)]
    return tag, {g[0] for g in got if g[0]}, {g[1]: g[2] for g in got if g[1]}, {g[3] for g in got if g[3]}, len(parts) > 1


def commas(sel):
    return [" ".join(x.split()) for x in re.split(r",(?![^\[(]*[\])])", sel) if x.strip()]


def element(text, at, sheet):
    """What the colour at `at` sits on -> (label, [its simple() parts]): a start tag, over several lines too, or a rule's
    selector in a stylesheet or a <style> block. (None, []) for a colour in a script's own object."""
    lo = max(at - 4000, 0)   # Limit: a start tag or a rule longer than this is not seen
    if not sheet:
        tag = None
        for tag in re.finditer(r"<([A-Za-z][\w.-]*)(?=[\s/>])", text[lo:at]): pass
        if not tag: return None, []
        start = lo + tag.end()
        if not re.search(r"(?<!=)>", text[start:at]):
            end = re.compile(r"(?<!=)>").search(text, at)
            seg = text[start:end.start() if end else at]
            attrs = {k: v[1:-1] for k, v in re.findall(r"""([\w:-]+)\s*=\s*("[^"]*"|'[^']*'|\{[^{}]*\})""", seg)}
            cls = attrs.get("class") or attrs.get("className") or ""
            classes = cls.split() if re.search(r"""\bclass(?:Name)?\s*=\s*["']""", seg) else [c for c in re.split(r"[^\w-]+", cls) if c]
            label = tag[1] + (f".{classes[0]}" if classes and re.fullmatch(r"[a-z][a-z0-9]*", tag[1]) else "")
            return label, [(tag[1], set(classes), attrs, set(), False)]
        if tag[1] != "style" or "</style" in text[start:at]: return None, []
        lo = start
    depth, i = 0, at - 1
    while i >= lo and (depth or text[i] != "{"):
        depth += (text[i] == "}") - (text[i] == "{"); i -= 1
    if i < lo: return None, []
    sel = re.split(r"[;{}]|\*/|<style[^>]*>", text[lo:i])[-1].strip().lstrip(">").strip()
    if not sel or sel.startswith("@"): return None, []
    return " ".join(sel.split()), [simple(x) for x in commas(sel)]


def on(need, parts):
    """Whether every part of a place is an element that `need` names."""
    return bool(parts) and all(p and need[0] in ("", p[0]) and need[1] <= p[1] and need[3] == p[3]
                               and all(k in p[2] and v in ("", None, p[2][k]) for k, v in need[2].items()) for p in parts)


def rules(css):
    """(at-rules and outer selectors, one selector, property) -> the Theme and Component tokens its value reads."""
    css = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m[0]), css, flags=re.S)
    out, stack, start = {}, [], 0
    for m in re.finditer(r"[{};]", css):
        part, start = css[start:m.start()].strip(), m.end()
        if m[0] == "{": stack.append(" ".join(part.split())); continue
        name, colon, value = part.partition(":")
        if colon and stack and not stack[-1].startswith("@"):
            for sel in commas(stack[-1]): out[tuple(stack[:-1]), sel, name.strip()] = TOKEN.findall(value)
        if m[0] == "}" and stack: stack.pop()
    return out


def edited(dirs, own, ref):
    """-> [(file, its text at `ref` or "", its text now)] for the files that differ from git `ref`, in the whole repository of each folder."""
    out = {}
    for d in dirs:
        run = lambda *a, **k: subprocess.run(["git", *a], cwd=d, capture_output=True, **k).stdout
        try:
            top = Path(os.fsdecode(run("rev-parse", "--show-toplevel").rstrip(b"\n")) or "/")
            names = run("diff", "--name-only", "--no-renames", "--no-relative", "-z", ref)
        except OSError:
            return []
        take = []
        for n in filter(None, os.fsdecode(names).split("\0")):
            f = (top / n).resolve()
            if f.suffix not in EXT or f in own or f in out or "\n" in n or not f.is_file(): continue
            if not any(p in SKIP or p.startswith(".") for p in Path(n).parts[:-1]): take.append((f, n))
        if not take: continue
        raw, at = run("cat-file", "--batch", input=b"".join(os.fsencode(f"{ref}:{n}\n") for _, n in take)), 0
        for f, n in take:   # one process for every file: "<id> blob <size>", the text, a line end; or "<name> missing"
            end = raw.find(b"\n", at)
            if end < 0: break
            head, at, was = raw[at:end].split(), end + 1, b""
            if len(head) == 3 and head[1] == b"blob": was, at = raw[at:at + int(head[2])], at + int(head[2]) + 1
            out[f] = (f, was.decode(errors="ignore"), f.read_text(errors="ignore"))
    return list(out.values())


def moved_rules(files, now, before):
    """-> {(old colour, word, new token): [(file, selector, old token, the at-rules and selectors around it)]}.
    The old colour is the one the old token held in the default brand and theme: a value written by hand was read off that one."""
    new, old, out = colours(now), colours(before), {}
    held = lambda env, t: {k[:2]: c for k, c in env.items() if k[2] == t}
    for f, was, text in files:
        if f.suffix not in RULES: continue
        a = rules(was)
        for (around, sel, p), to in rules(text).items():
            frm, word = a.get((around, sel, p), []), reads(p + ":")
            if not word or len(frm) != len(to): continue
            for x, y in zip(frm, to):
                c = old.get(("", "", x))
                if x != y and c and ("", "", y) in new and held(old, x) != held(new, y): out.setdefault((c, word, y), []).append((f, sel, x, around))
    return out


def copies(dirs, own, moves, files):
    """One pass over the code -> {move: [(file, start, end, line number, element label, its parts)]}: each hand-written copy of
    the colour a moved rule had, and each place this change already wrote as var() of the token the rule read before."""
    out, cols, seen = {k: [] for k in moves}, {k[0]: 1 for k in moves}, {}
    was = {f: text.splitlines() for f, text, _ in files}
    for d in dirs:
        for at, subs, names in os.walk(d):
            subs[:] = sorted(s for s in subs if s not in SKIP and not s.startswith("."))
            for f in sorted((Path(at) / n).resolve() for n in names):
                if f.suffix not in EXT or f in own: continue
                text = f.read_bytes().decode(errors="ignore")
                hits = []
                for m in COLOUR.finditer(text):
                    if m[0] not in seen: seen[m[0]] = find(m[0], cols)
                    if seen[m[0]]: hits.append((m.start(), m.end(), seen[m[0]], None))
                if f in was and f.suffix not in SHEETS: hits += [(m.start(), m.end() + 1, None, m[1]) for m in TOKEN.finditer(text) if text[m.end():m.end() + 1] == ")"]
                if not hits: continue
                lines, before = text.splitlines(), was.get(f, [])
                for a, b, c, tok in hits:
                    left = text.rfind("\n", 0, a) + 1
                    n, word = text.count("\n", 0, a), reads(text[left:a])
                    line = text[left:(text + "\n").index("\n", a)]
                    if not word or "drift-ok" in line: continue
                    for k, rows in moves.items():
                        if k[1] != word: continue
                        if tok:   # Limit: only while the change keeps the number of lines
                            if tok not in {r[2] for r in rows} or len(before) != len(lines) or not any(find(m[0], {k[0]: 1}) and reads(before[n][:m.start()]) == word for m in COLOUR.finditer(before[n])): continue
                        elif k[0] != c: continue
                        out[k].append((f, a, b, n + 1, *element(text, a, f.suffix in RULES)))
    return {k: list(dict((r[:2], r) for r in rows).values()) for k, rows in out.items()}


def write(rows, token):
    """var(token) over each place -> the places written. All of a file's places go in one call: a write moves the ones after it.
    A file that is not UTF-8 is left as it is."""
    done = set()
    for f in sorted({r[0] for r in rows}):
        try:
            text = f.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        for a, b in sorted({r[1:3] for r in rows if r[0] == f}, reverse=True):
            text = text[:a] + f"var({token})" + text[b:]; done.add((f, a))
        f.write_bytes(text.encode("utf-8"))
    return done


def moved_part(dirs, own, moves, files, named, names):
    """Lists what each moved rule left behind, by element; --as with --on writes the elements named first. -> places left."""
    found, left = copies(dirs, own, moves, files), 0
    take = {k: [r for r in found[k] if r[0].suffix not in SHEETS and any(on(n, r[5]) for n in names)] for k in moves if named.get(k[0]) == k[2]}
    done = write([r for rows in take.values() for r in rows], next(iter(named.values()))) if take else set()   # --on goes with one --as: one token
    wrote = {k: sum(r[:2] in done for r in rows) for k, rows in take.items()}
    if done: found = copies(dirs, own, moves, edited_again(files))
    hexa = lambda c: "#" + "".join(f"{x:02x}" for x in (c[:3] if c[3] == 255 else c))
    def show(rows, most):
        groups = {}
        for r in rows: groups.setdefault((r[4] or "(no element: a value in a script)") + " (stylesheet, by hand)" * (r[0].suffix in SHEETS), []).append(r)
        for label, at in sorted(groups.items(), key=lambda g: -len(g[1]))[:most]: print(f"  {len(at)} on {label}  {', '.join(f'{os.path.relpath(r[0])}:{r[3]}' for r in at[:3])}{' ...' * (len(at) > 3)}")
        if len(groups) > most: print(f"  and {sum(sorted(map(len, groups.values()))[:-most])} on {len(groups) - most} more elements or rules")
    for k, rows_ in moves.items():
        c, _, to = k
        if k in wrote: print(f"drift: --as wrote var({to}) in {wrote[k]} places on the elements --on names. They take the look the moved rule has now. Keep these edits.")
        if not found[k]: continue
        left += len(found[k])
        needs = [simple(r[1]) for r in rows_]
        plain = [r[1] for r, n in zip(rows_, needs) if n and not n[4] and all(a.startswith("@layer") for a in r[3])]
        its, rest = [], []
        for r in found[k]: (its if any(n and on(n, r[5]) for n in needs) else rest).append(r)
        f, sel, frm, around = rows_[0]
        print(f"drift: {', '.join(dict.fromkeys(r[1] for r in rows_))}{' inside ' + ' '.join(around) if around else ''} in {os.path.relpath(f)} read {frm} and reads {to} now. {len(found[k])} places hold the colour it had ({hexa(c)}) and do not follow it.")
        ready = its and len(plain) == len(rows_) and any(r[0].suffix not in SHEETS for r in its)
        if ready or k in wrote:
            if its: print(f" On the element the rule names, {len(its)}:"); show(its, 20)
            if rest: print(f" On other elements, {len(rest)}. Each may still belong to {frm}: leave it unless you know that the moved rule styles it."); show(rest, 5 if its else 20)
        else:
            print(f" By element. The rule alone does not show which of these it styles, and the others may still belong to {frm}: open one place of each and check."); show(found[k], 20)
        flags = " ".join(f"--on '{x}'" for x in dict.fromkeys(plain)) if ready else "--on '<element>'"
        if ready: print(f"To give the element the rule names its new look: python3 drift.py --as '{hexa(c)}={to}' {flags}")
        elif all(r[0].suffix in SHEETS for r in found[k]): print(f"Read each: where the moved rule styles it, write var({to}) there by hand.")
        elif k not in wrote: print(f"Name every element the moved rule styles: python3 drift.py --as '{hexa(c)}={to}' {flags} (a tag, class or attribute; repeat --on for each). Where it styles only some places of an element, write var({to}) there by hand.")
    return left


def edited_again(files):
    return [(f, was, f.read_text(errors="ignore")) for f, was, _ in files]


def project(root):
    return next((p for p in (root, *root.parents) if (p / ".git").exists() or (p / "package.json").exists()), root)


def scan(dirs, old, own):
    """-> ([(file, line number, text as written, colour)], files searched)."""
    hits, files = [], 0
    for d in dirs:
        for at, subs, names in os.walk(d):
            subs[:] = sorted(s for s in subs if s not in SKIP and not s.startswith("."))
            for f in sorted(Path(at) / n for n in names):
                if f.suffix not in EXT or f.resolve() in own: continue
                files += 1
                for n, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if "drift-ok" in line: continue
                    hits += [(f, n, m[0], find(m[0], old)) for m in COLOUR.finditer(line) if find(m[0], old)]
    return hits, files


def earlier(root, old):
    """The tokens to compare against -> (text, where they came from), or (None, why not)."""
    if old and Path(old).is_file(): return Path(old).read_text(), old
    ref = old or "HEAD"
    try:
        r = subprocess.run(["git", "show", f"{ref}:./tokens.css"], cwd=root, capture_output=True, text=True)
    except OSError:
        return None, "git is not installed"
    return (r.stdout, ref) if r.returncode == 0 else (None, f"git has no tokens.css at {ref}")


def main(root=ROOT, dirs=(), old=None, everything=False, fixing=False, assign=(), only=()):
    """The token check, then the rules that read another token now."""
    before, ref = earlier(root, old)
    moves, files = {}, []
    dirs = list(dirs) or [project(root)]
    own = {(root / "tokens.css").resolve(), Path(__file__).resolve()}
    if before is not None and not (old and Path(old).is_file()):   # an --old file names no commit to compare the code with
        now = (root / "tokens.css").read_text()
        files = edited([root, *dirs], own, ref)
        moves = moved_rules(files, now, before)
    pairs = [(colour(p.partition("=")[0].strip()), p.partition("=")[2].strip()) for p in assign]
    named = {k[0]: k[2] for k in moves for got, tok in pairs if got and tok == k[2] and max(abs(x - y) for x, y in zip(got[0], k[0])) <= got[1]}
    names = [simple(x) for x in only]
    if only and (len(assign) != 1 or not named or not all(n and not n[4] for n in names)):
        print("drift: --on goes with one --as whose token a stylesheet rule reads since the compared commit, and names an element by tag, class or attribute, with no ancestor: --as '#525252=--theme-text-link' --on '.badge'. Nothing was written.")
        return 2
    if named and not only:
        print("drift: a stylesheet rule was pointed at that token, and the same colour on other elements may belong to another one. Name the elements the rule styles: --on '.badge'. Nothing was written. Run python3 drift.py to list them.")
        return 2
    # --fix writes files the list above does not hold: moved_part gets a new one
    code = tokens_part(root, dirs, old, everything, fixing, () if only else assign)
    left = moved_part(dirs, own, moves, edited([root, *dirs], own, ref), named, names) if moves and code != 2 else 0
    return code or (3 if left else 0)


def tokens_part(root, dirs, old, everything, fixing, assign):
    tokens = root / "tokens.css"
    before, source = earlier(root, old)
    if before is None:
        print(f"drift: nothing to compare with: {source}. Commit tokens.css once, or name the earlier tokens: python3 drift.py --old <git ref | file>")
        return 2
    now = tokens.read_text()
    named = {}
    for pair in assign:   # --as <colour>=<token>
        text, _, tok = pair.partition("=")
        got = colour(text.strip())
        if not got or not re.search(rf"{re.escape(tok.strip())}\s*:", now) or not tok.strip().startswith(("--theme-", "--component-")):
            print(f"drift: --as {pair}: give a colour and a Theme or Component token that tokens.css declares, as in --as '#525252=--theme-text-description'. A --global step is never written in code.")
            return 2
        named[got] = tok.strip()
    if unread(now) or unread(before):
        print(f"drift: {max(unread(now), unread(before))} token values are written as color() and are not read. A change to one of them is not checked: search the code for its old colour yourself.")
    if blocks(now)[1]:
        print(f"drift: tokens.css holds rules inside @media or another at-rule ({blocks(now)[1]}). They are not read: a GTC block stands at the top level.")
    listed, shared = stale(now, before)
    looked = moved_lengths(now, before)
    if not listed and not shared and not looked:
        print(f"drift: no colour or length token differs from {source}, so there is nothing to look for. For a change that is already committed: python3 drift.py --old <git ref>")
        return 0
    own = {tokens.resolve(), Path(__file__).resolve(), Path(old or tokens).resolve()}   # an --old file is not source
    code = colour_part(dirs, own, listed, shared, now, before, source, everything, fixing, named) if listed or shared else 0
    if looked:
        if not (listed or shared): print(f"drift: compared with {source}; no colour token differs")
        length_part(dirs, looked, own, components(now), fixing)
    return code


def colour_part(dirs, own, listed, shared, now, before, source, everything, fixing, named=None):
    hits, files = scan(dirs, {**shared, **listed}, own)
    if (fixing or named) and hits:   # --as alone writes only the colours it names; --fix also writes what the property settles
        pick = chooser(now, before, {c: listed.get(c, set()) | shared.get(c, set()) for c in {*listed, *shared}}) if fixing else (lambda c, word: None)
        done = fix(hits, {**shared, **listed}, pick, named)
        print(f"drift: {'--fix' if fixing else '--as'} wrote var() in {sum(done.values())} of {len(hits)} places: " + (", ".join(f"{n} x var({t})" for t, n in sorted(done.items(), key=lambda d: -d[1])) or "none fits") + "."
              + (" Each place still draws the same colour in the brand and theme its token held that colour in. In the others it now follows the token, as the rest of its element does."
                 " Keep these edits: a --global step, the new colour or a rule scoped to one brand or theme there keeps one theme's value in every theme. Name in your report the places whose look changes.") * bool(done))
        hits, files = scan(dirs, {**shared, **listed}, own)
    print(f"drift: compared with {source}; searched {files} source files under {', '.join(os.path.relpath(d) for d in dirs)} ({READS})")
    if not files:
        print("drift: nothing to search there, so nothing was checked. Name the folders that hold your code: python3 drift.py <folder> ...")
        return 2
    sure, maybe = [h for h in hits if h[3] in listed], [h for h in hits if h[3] not in listed]
    hexa = lambda c: "#" + "".join(f"{x:02x}" for x in (c[:3] if c[3] == 255 else c))
    def show(rows, held):
        for f, n, text, c in rows:
            names = sorted(held[c], key=lambda t: (t.startswith("--global"), not t.startswith("--theme"), t))
            names = [t for t in names if not t.startswith("--global")] or names
            same = "" if colour(text)[0] == c and text.startswith("#") else f" = {hexa(c)}"
            print(f"  {os.path.relpath(f)}:{n}  {text}{same}  was {', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}")
    if sure:
        print(f"drift: {len(sure)} hand-written colours in {len({h[0] for h in sure})} files repeat a token you changed or added. The change does not reach them.")
        show(sure, listed)
        print("Read the rest: --fix leaves a stylesheet alone. Where a place stands for the token named, write var() of that token by hand; a value meant to stay as written stays." if fixing else
              "Fix each by hand: write var() of the Theme or Component token named on its line in place of the colour.")
        print("Delete the value instead only where a rule that reads the token already styles the element.")
        print("Do not write the new colour, a --global step or a rule scoped to one brand or theme there: each keeps one theme's value in every theme.")
        print("A value its own code marks as deliberate (a comment, a partner's or a chart's colour) stays as written: name it in your report. Put `drift-ok` in a comment on its line once the user confirms it.")
    if maybe:
        print(f"drift: {len(maybe)} {'more ' if sure else ''}hand-written colours in {len({h[0] for h in maybe})} files may repeat a token you changed or added. A token that did not change holds each of these colours too, so read them:")
        for c in sorted({h[3] for h in maybe}, key=lambda c: -sum(h[3] == c for h in maybe)):
            rows = [h for h in maybe if h[3] == c]
            names = sorted(t for t in shared[c] if not t.startswith("--global")) or sorted(shared[c])
            print(f"  {hexa(c)}  {len(rows)} places in {len({h[0] for h in rows})} files  may be {', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}")
            # Limit: 20 places per colour, so a repointed white stays short. One example place read as the whole answer; raise or drop the cap if 20 hides too much.
            for f, n, text, _ in rows if everything else rows[:20]: print(f"    {os.path.relpath(f)}:{n}  {text}")
            if not everything and len(rows) > 20: print(f"    and {len(rows) - 20} more: python3 drift.py --all")
        print("Read every place. Where it stands for the token named, write var() of that token there. Leave a place that stands for something else.")
        ex = next(iter(sorted({h[3] for h in maybe}, key=lambda c: -sum(h[3] == c for h in maybe))))
        print(f"Where every copy of a colour stands for one token, name it once: python3 drift.py --as '{hexa(ex)}=<token>' writes var() of it over each copy whose property fits that token (color for a text token, background for a surface one).")
    if hits and not fixing:
        print("`python3 drift.py --fix` writes var() of the token for you where the property the colour sits under leaves one token to choose. It edits markup and component files, never a stylesheet: read those places yourself.")
    if not hits:
        print("drift: no hand-written copy of a changed token's colour was found")
    return 1 if sure else 3 if maybe else 0


def selftest():
    import contextlib, io, tempfile
    rgba = lambda s: colour(s) and colour(s)[0]
    assert [rgba(x) for x in ("#FFF", "#8E90F5", "rgb(142, 144, 245)", "rgb(142 144 245 / 50%)", "#8e90f5ff", "8px", "#12", "rgb(var(--x))", "hsl(none 0% 0%)")] == \
           [(255, 255, 255, 255), (142, 144, 245, 255), (142, 144, 245, 255), (142, 144, 245, 128), (142, 144, 245, 255), None, None, None, None]
    assert rgba("oklch(1 0 0)") == (255, 255, 255, 255) and rgba("oklch(62.8% 0.2577 29.23)") == (255, 0, 0, 255) and rgba("hsl(0 100% 50%)") == (255, 0, 0, 255)
    one = {(142, 144, 245, 255): 1}
    assert all(find(x, one) for x in ("hsl(239, 84%, 76%)", "hsla(239deg 84% 76% / 1)", "oklch(0.6953 0.1464 281.02)", "oklch(0.6953_0.1464_281.02)", "rgb(55.7% 56.5% 96.1%)", "#8e90f5"))
    assert not any(find(x, one) for x in ("#8e90f6", "rgb(142, 144, 246)", "hsl(239 84% 70%)", "#8e90f580"))   # hex and whole-number rgb() match exactly
    assert unread(":root { --a: color(display-p3 1 0 0 / 1); --b: #fff; /* --c: color(srgb 0 0 0) */ }") == 1
    assert blocks("@import 'a'; :root { --a: #fff }\n@media (prefers-color-scheme: dark) { :root { --a: #000; } }\n.x { }") == ([(":root", " --a: #fff "), (".x", " ")], 1)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        tok = (':root { --global-color-brand-3: #8e90f5; --global-color-base-0: #ffffff; --global-color-base-9: #262626; --global-size-unit-8: 8px; }\n'
               '[data-brand="ocean"] { --global-color-brand-3: #0ea5e9; }\n'
               ':root, [data-brand], [data-theme="light"] { --theme-text-link: var(--global-color-brand-3); --theme-surface-page: var(--global-color-base-0);\n'
               '  --theme-surface-card: var(--global-color-base-0); --theme-text-default: var(--global-color-base-9); }\n'
               '[data-theme="dark"], .dark, [data-theme="dark"] [data-brand], .dark [data-brand] { --theme-surface-page: var(--global-color-base-9); --theme-text-default: var(--global-color-base-0); }\n')
        (d / "tokens.css").write_text(tok); (d / "old.css").write_text(tok)
        (d / "src").mkdir(); (d / "node_modules").mkdir(); (d / ".cache").mkdir(); (d / "empty").mkdir()
        (d / "package.json").write_text("{}")
        (d / "src/a.html").write_text('<a style="color: #8E90F5">x</a>\n<i style="color: #ff0000; width: 8px; background: #fff">y</i>\n<b style="color: #8e90f5">z</b> <!-- drift-ok -->\n')
        (d / "src/b.tsx").write_text("const s = { color: 'rgb(14, 165, 233)', border: 'hsl(239 84% 76%)', className: 'bg-[#262626]' }\n")
        (d / "src/c.svg").write_text('<path fill="oklch(0.6953 0.1464 281.02)"/>\n')
        (d / "node_modules/c.css").write_text("a { color: #8e90f5 }\n"); (d / ".cache/c.css").write_text("a { color: #8e90f5 }\n")
        def run(**k):
            with contextlib.redirect_stdout(io.StringIO()): return main(d, **{"old": str(d / "old.css"), **k})
        assert project(d / "src") == d, "the project is the nearest folder above with package.json or .git"
        assert run() == 0 and stale(tok, tok) == ({}, {}), "nothing changed, nothing to look for"
        assert run(old="no-such-ref") == 2, "no earlier tokens: nothing is compared, and it says so"
        new = tok.replace("#8e90f5", "#7c3aed")   # the default brand gets a new brand-3
        listed, shared = stale(new, tok)
        link = {"--global-color-brand-3", "--theme-text-link"}
        assert listed == {(142, 144, 245, 255): link, (14, 165, 233, 255): link} and not shared, (listed, shared)
        (d / "tokens.css").write_text(new)
        hits = [(f.name, n, text) for f, n, text, _ in scan([d], listed, {(d / "tokens.css").resolve(), (d / "old.css").resolve()})[0]]
        assert hits == [("a.html", 1, "#8E90F5"), ("b.tsx", 1, "rgb(14, 165, 233)"), ("b.tsx", 1, "hsl(239 84% 76%)"), ("c.svg", 1, "oklch(0.6953 0.1464 281.02)")], hits
        assert run() == 1 and run(dirs=[d / "empty"]) == 2, "copies left: exit 1; nothing to search: exit 2"
        assert [reads(x) for x in ('<a style="width: 1px; color: ', "border: 1px solid ", 'class="p-2 bg-[', "{ borderColor: '", '<path fill="', "box-shadow: 0 0 2px ", 'class="')] == \
               ["text", "border", "surface", "border", "icon", None, None]
        (d / "src/d.css").write_text("a { color: #8e90f5 }\n")
        assert run(fixing=True) == 1, "a stylesheet and a place with no token for its property stay listed"
        assert (d / "src/a.html").read_text().splitlines()[0::2] == ['<a style="color: var(--theme-text-link)">x</a>', '<b style="color: #8e90f5">z</b> <!-- drift-ok -->']
        assert (d / "src/b.tsx").read_text() == "const s = { color: 'var(--theme-text-link)', border: 'hsl(239 84% 76%)', className: 'bg-[#262626]' }\n", "no border token held it: left"
        assert (d / "src/d.css").read_text() == "a { color: #8e90f5 }\n" and "oklch" in (d / "src/c.svg").read_text()
        (d / "src/d.css").unlink()
        forest = tok + '[data-brand="forest"] { --global-color-brand-3: #15803d; }\n'   # a new brand: a copy of the default it replaces does not follow it
        assert set(stale(forest, tok)[0]) == {(142, 144, 245, 255), (14, 165, 233, 255)}
        plat = tok.replace(':root, [data-brand],', ':root, [data-brand], [data-platform="ios"], .ios,').replace(".dark [data-brand] {", '.dark [data-brand], [data-theme="dark"] [data-platform="ios"], .dark [data-platform="ios"], [data-theme="dark"] .ios, .dark .ios {')
        assert colours(plat) == colours(tok), "platform selectors alone change no colour"
        plat += '[data-platform="ios"], .ios { --global-color-base-9: #1c1c1e; }\n'
        assert colours(plat)["ios", "dark", "--theme-surface-page"] == colours(plat)["ios", "", "--theme-text-default"] == (28, 28, 30, 255) and colours(plat)["ocean", "dark", "--theme-surface-page"] == (38, 38, 38, 255)
        assert set(stale(plat, tok)[0]) | set(stale(plat, tok)[1]) >= {(38, 38, 38, 255)}, "a new platform is compared with the default it replaces"
        role = tok.replace("--theme-text-default: var(--global-color-base-9); }", "--theme-text-default: var(--global-color-base-9); --theme-card-description: var(--global-color-base-9); }")
        assert stale(role, tok) == ({}, {(38, 38, 38, 255): {"--theme-card-description"}}), "a new token: copies of its colour may stand for it"
        dark = tok.replace("--theme-surface-page: var(--global-color-base-9);", "--theme-surface-page: var(--global-color-brand-3);")   # one theme repointed
        listed, shared = stale(dark, tok)
        assert not listed and set(shared) == {(255, 255, 255, 255), (38, 38, 38, 255)}, "the card and the text still hold white and base-9: counted, not listed"
        (d / "tokens.css").write_text(dark)
        assert run() == 3 and run(everything=True) == 3, "only shared colours found: exit 3, to be read, and not a clean run"
        (d / "src/e.html").write_text('<p style="color: #FFFFFF">e</p>\n<p style="background: #ffffff">f</p>\n<p style="color: #ffffff">g</p> <!-- drift-ok -->\n')
        assert run(assign=["#fff=--theme-text-nope"]) == 2, "a token tokens.css does not declare: refused"
        assert run(assign=["#fff=--global-color-base-0"]) == 2, "a Global step: refused"
        run(assign=["rgb(99.7% 100% 100%)=--theme-text-default"])
        assert (d / "src/e.html").read_text().startswith('<p style="color: var(--theme-text-default)">e'), "--as with an rgb() a step off the colour still names it"
        (d / "src/f.html").write_text('<p style="color: #ffffff">h</p>\n'); (d / "src/g.html").write_text('<a style="color: #262626">i</a>\n')
        (d / "drift.py").write_text(Path(__file__).read_text())   # the command line reads tokens.css beside the script
        r = subprocess.run([sys.executable, str(d / "drift.py"), "--old", str(d / "old.css"), "--as", "#fff=--theme-text-default"], cwd=d, capture_output=True, text=True)
        (d / "drift.py").unlink()
        assert "Usage" not in r.stdout and (d / "src/f.html").read_text() == '<p style="color: var(--theme-text-default)">h</p>\n', "--as from the command line"
        assert (d / "src/g.html").read_text() == '<a style="color: #262626">i</a>\n', "--as alone leaves a colour it does not name, even one --fix would write"
        assert (d / "src/e.html").read_text().splitlines() == ['<p style="color: var(--theme-text-default)">e</p>', '<p style="background: #ffffff">f</p>', '<p style="color: #ffffff">g</p> <!-- drift-ok -->'], "only a property that reads the token's role, never drift-ok"
    with tempfile.TemporaryDirectory() as d:   # lengths: listed, written by --fix only on their own component, exit code untouched
        d = Path(d)
        tok = (':root { --global-radius-8: 8px; --global-radius-12: 12px; --global-font-size-16: 1rem; --global-size-unit-24: 24px;\n'
               '  --component-button-radius: var(--global-radius-8); --component-card-radius: var(--global-radius-12);\n'
               '  --component-button-font-size: var(--global-font-size-16); --component-button-size: var(--global-size-unit-24); }\n'
               '[data-component="button"][data-size="large"] { --component-button-radius: var(--global-radius-12); }\n')
        assert family("--component-button-radius") == "radius" and family("--component-button-font-size") == "fontsize" and family("--component-button-size") is None
        assert lengths(tok)["", "--component-button-font-size"] == 16 and lengths(tok)['[data-component="button"][data-size="large"]', "--component-button-radius"] == 12
        (d / "tokens.css").write_text(tok); (d / "old.css").write_text(tok); (d / "package.json").write_text("{}"); (d / "src").mkdir()
        src = {"a.html": '<button style="border-radius: 8PX !important; width: 8px">a</button>\n<i class="rounded-[8px] p-[8px]">b</i>\n'
                         '<button style="border-radius: 0.5rem">c</button> <!-- drift-ok -->\n<div style="height: 24px">d</div>\n<button class="text-[16px]">f</button>\n',
               "b.tsx": "const s = { borderRadius: '0.5rem', fontSize: 16 }\n",
               "c.css": ".btn { border-radius: 8px }\n"}
        for n, t in src.items(): (d / "src" / n).write_text(t)
        def run(**k):
            with contextlib.redirect_stdout(io.StringIO()) as o: return main(d, **{"old": str(d / "old.css"), **k}), o.getvalue()
        assert run()[0] == 0
        (d / "tokens.css").write_text(tok.replace("--component-button-radius: var(--global-radius-8)", "--component-button-radius: var(--global-radius-12)")
                                      .replace("--global-size-unit-24: 24px", "--global-size-unit-24: 28px").replace("var(--global-font-size-16); --component-button-size", "14px; --component-button-size"))
        assert moved_lengths((d / "tokens.css").read_text(), tok) == {8.0: {"--component-button-radius"}, 16.0: {"--component-button-font-size"}}, "a size token changed too, and is not looked for"
        code, out = run()
        assert code == 0 and out.count("was --component-button-radius") == 4 and out.count("was --component-button-font-size") == 1, out   # 8PX, rounded-[], 0.5rem in tsx, the stylesheet, text-[]; not width, p-[], drift-ok, fontSize: 16
        assert run(fixing=True)[0] == 0
        assert (d / "src/a.html").read_text().splitlines()[:3] == ['<button style="border-radius: var(--component-button-radius) !important; width: 8px">a</button>',
               '<i class="rounded-[8px] p-[8px]">b</i>', '<button style="border-radius: 0.5rem">c</button> <!-- drift-ok -->'], "--fix writes a length on its own component only"
        assert (d / "src/b.tsx").read_text() == src["b.tsx"] and (d / "src/c.css").read_text() == src["c.css"], "no owner, or a stylesheet: left"
        (d / "h.html").write_bytes("<p>café</p>\n".encode("latin-1")); rewrite(d / "h.html", lambda l: l.upper())
        assert (d / "h.html").read_bytes() == "<p>café</p>\n".encode("latin-1"), "a file that is not UTF-8 is left byte for byte"
    with tempfile.TemporaryDirectory() as d:   # a length on another component's element or rule is that component's, not listed
        d = Path(d); (d / "package.json").write_text("{}")
        tok = (':root { --global-radius-8: 8px; --global-radius-12: 12px; --component-button-radius: var(--global-radius-8);'
               ' --component-input-radius: var(--global-radius-8); --component-icon-button-radius: var(--global-radius-8); }\n')
        (d / "old.css").write_text(tok); (d / "tokens.css").write_text(tok.replace("button-radius: var(--global-radius-8); --component-input", "button-radius: var(--global-radius-12); --component-input"))
        (d / "x.html").write_text('<ui-button style="border-radius: 8px">a</ui-button>\n<ui-input style="border-radius: 8px">b</ui-input>\n'
                                  '<input class="input" style="border-radius:8px">\n<icon-button style="border-radius: 8px">c</icon-button>\n'
                                  '<div class="partner" style="border-radius: 8px">d</div>\n<style>input.o-1 { border-radius: 8px; } button.o-1 { border-radius: 8px; }</style>\n')
        (d / "y.css").write_text(".input { border-radius: 8px }\n.button, .input { border-radius: 8px }\n")
        with contextlib.redirect_stdout(io.StringIO()) as o: main(d, old=str(d / "old.css"))
        rows = [Path(l.split()[0]).name for l in o.getvalue().splitlines() if "was --component-button-radius" in l]
        assert rows == ["x.html:1", "x.html:5", "x.html:6", "y.css:2"], o.getvalue()   # button, unknown div, button.o-1 rule, two components in one rule
        assert owner('<ui-input style="', {"button", "input"}) == "input" and component_of("--component-icon-button-radius") == "icon-button"
    assert fits("padding", {"--component-b-padding-x", "--component-b-padding"}) == {"--component-b-padding"} and fits("px", {"--component-b-padding-x", "--component-b-padding"}) == {"--component-b-padding-x"}
    assert fits("paddinginline", {"--component-b-padding-inline"}) and not fits("paddingtop", {"--component-b-padding-y"}) and fits("borderradius", {"--component-b-radius"})
    with tempfile.TemporaryDirectory() as d:   # the excerpt shows the length that was found, not the first equal one on the line
        d = Path(d); (d / "package.json").write_text("{}")
        tok = ':root { --global-radius-8: 8px; --global-radius-12: 12px; --component-button-radius: var(--global-radius-8); }\n'
        (d / "old.css").write_text(tok); (d / "tokens.css").write_text(tok.replace("button-radius: var(--global-radius-8)", "button-radius: var(--global-radius-12)"))
        (d / "x.html").write_text('<button style="width: 8px; height: 40px; margin: 0 auto; padding: 0 12px; color: inherit; font: inherit; border-radius: 8px">x</button>\n')
        with contextlib.redirect_stdout(io.StringIO()) as o: main(d, old=str(d / "old.css"))
        row = next(l for l in o.getvalue().splitlines() if "x.html:1" in l)
        assert "border-radius: 8px" in row and "width: 8px" not in row, row
    assert simple(".card span.badge") == ("span", {"badge"}, {}, set(), True) and simple("ui-tag[data-size='s']:hover") == ("ui-tag", set(), {"data-size": "s"}, {":hover"}, False)
    assert simple(r".md\:x") is None and simple("") is None and commas(".a, :is(.b, .c) p") == [".a", ":is(.b, .c) p"]
    assert rules("@layer a { .x, .y { color: var(--theme-a); } }\n.z { color: red }")[("@layer a",), ".y", "color"] == ["--theme-a"]
    jsx = '<Badge\n  onClick={() => go()}\n  style={{ color: "#525252" }}\n  className={cn("badge", big)}\n>'
    assert element(jsx, jsx.index("#"), False)[0] == "Badge" and on(simple(".badge"), element(jsx, jsx.index("#"), False)[1])
    with tempfile.TemporaryDirectory() as d:   # rules pointed at another token
        d = Path(d).resolve(); git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d, capture_output=True, check=True)
        for x in ("css", "pages"): (d / x).mkdir()
        (d / "tokens.css").write_text(":root { --theme-text-secondary: #525252; --theme-text-link: #1d4ed8; --theme-card-description: #262626; }\n")
        sheet = "@layer components {\n  .badge, .link { color: var(--theme-text-secondary); }\n}\n.help, .card p { color: var(--theme-text-secondary); }\n"
        page = ('<b class="badge" style="color: #525252">a</b>\n<i class="link" style="color: #525252">b</i>\n' + '<p class="help" style="color: #525252">c</p>\n' * 6
                + '<b class="badge" style="background: #525252">d</b>\n<b class="badge" style="color: #525252">e</b> <!-- drift-ok -->\n')
        (d / "css/app.css").write_text(sheet); (d / "css/print.css").write_text(".badge { color: #525252; }\n"); (d / "pages/x.html").write_text(page)
        git("init", "-q"); git("add", "-A"); git("commit", "-qm", "a")
        def go(**k):
            with contextlib.redirect_stdout(io.StringIO()) as o: r = main(d, **k)
            return r, o.getvalue()
        assert go()[0] == 0, "an untouched project has nothing to list"
        moved = sheet.replace(".badge, .link { color: var(--theme-text-secondary); }", ".badge { color: var(--theme-text-link); }\n  .link { color: var(--theme-card-description); }")
        (d / "css/app.css").write_text(moved)
        r, o = go(fixing=True, dirs=[d / "pages"])
        assert r == 3 and "--as '#525252=--theme-text-link' --on '.badge'" in o and "--as '#525252=--theme-card-description' --on '.link'" in o, "a rule in @layer, outside the folder named: " + o
        assert "6 on p.help" in o and (d / "pages/x.html").read_text() == page, "listed, not written: " + o
        r, o = go(); assert "1 on .badge (stylesheet, by hand)" in o, o
        for bad in ({}, {"only": [".card p"]}, {"only": [""]}):
            r, o = go(assign=["#525252=--theme-text-link"], **bad); assert r == 2 and (d / "pages/x.html").read_text() == page, "--as on a moved rule names its element: " + o
        r, o = go(assign=["#525252=--theme-text-link"], only=[".badge"])
        want = page.replace('class="badge" style="color: #525252">a', 'class="badge" style="color: var(--theme-text-link)">a')
        assert "--on '.badge'" not in o and "'<element>'" not in o, "once written, no command is offered for the elements left: " + o
        assert r == 3 and (d / "pages/x.html").read_text() == want and "#525252" in (d / "css/print.css").read_text(), "only .badge, and no stylesheet: " + o
        go(assign=["#525252=--theme-card-description"], only=[".link"])
        assert (d / "pages/x.html").read_text() == want.replace('class="link" style="color: #525252"', 'class="link" style="color: var(--theme-card-description)"')
        (d / "css/app.css").write_text(sheet.replace(".help, .card p { color: var(--theme-text-secondary)", ".help, .card p { color: var(--theme-text-link)")); (d / "pages/x.html").write_text(page)
        r, o = go(); assert "--on '<element>'" in o and "leave it" not in o and "6 on p.help" in o and "2 on b.badge" not in o, "a rule with an ancestor gets no ready command, and its elements are listed as equals: " + o
        (d / "css/app.css").write_text(moved); (d / "pages/x.html").write_text(page.replace("color: #525252", "color: var(--theme-text-secondary)", 1))
        r, o = go(assign=["#525252=--theme-text-link"], only=[".badge"]); assert (d / "pages/x.html").read_text() == want, "a copy this change wrote as the old token moves as well: " + o
        (d / "pages/x.html").write_text("")
        r, o = go(); assert r == 3 and "1 on .badge (stylesheet, by hand)" in o and "drift.py --as" not in o, "no command for a stylesheet, which it never writes: " + o
        both = ".badge { color: var(--theme-text-secondary); border-color: var(--theme-text-secondary); }\n"
        one = '<b class="badge" style="border-color: #525252; color: #525252">a</b><b class="badge" style="color: #525252; border-color: #525252">b</b>\n'
        (d / "css/app.css").write_text(both); (d / "pages/x.html").write_text(one); git("add", "-A"); git("commit", "-qm", "b")
        (d / "css/app.css").write_text(both.replace("text-secondary", "text-link"))
        r, o = go(assign=["#525252=--theme-text-link"], only=[".badge"])
        assert (d / "pages/x.html").read_text() == one.replace("#525252", "var(--theme-text-link)"), "two properties of one rule, written in one pass: " + (d / "pages/x.html").read_text()
        (d / "css/app.css").write_text(sheet); (d / "css/print.css").write_text(""); (d / "pages/x.html").write_text(page.replace("background: #525252", "margin: 0")); git("add", "-A"); git("commit", "-qm", "c")
        (d / "css/app.css").write_text(moved); (d / "tokens.css").write_text((d / "tokens.css").read_text().replace("#525252", "#404040"))
        r, o = go(fixing=True)
        assert r == 3 and "1 on b.badge" in o and "1 on i.link" in o, "--fix wrote the old token in this run, on elements whose rule has moved off it: " + o
        go(assign=["#525252=--theme-text-link"], only=[".badge"]); t = (d / "pages/x.html").read_text()
        assert t.count("color: var(--theme-text-link)") == 1 and t.count("color: var(--theme-text-secondary)") == 7, t
    print("selftest ok")


if __name__ == "__main__":
    argv, old = sys.argv[1:], None
    if "--selftest" in argv: sys.exit(selftest())
    if "--old" in argv:
        i = argv.index("--old")
        if i + 1 == len(argv): sys.exit(__doc__)
        old = argv[i + 1]; del argv[i:i + 2]
    named = []
    while "--as" in argv:
        i = argv.index("--as")
        if i + 1 == len(argv): sys.exit(__doc__)
        named.append(argv[i + 1]); del argv[i:i + 2]
    only = []
    while "--on" in argv:
        i = argv.index("--on")
        if i + 1 == len(argv): sys.exit(__doc__)
        only.append(argv[i + 1]); del argv[i:i + 2]
    if any(a.startswith("--") and a not in ("--all", "--fix") for a in argv): sys.exit(__doc__)
    sys.exit(main(dirs=[Path(a) for a in argv if not a.startswith("--")], old=old, everything="--all" in argv, fixing="--fix" in argv, assign=named, only=only))
