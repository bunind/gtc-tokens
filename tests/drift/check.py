"""Self-test of skill/drift.py; template/drift.py is the same file. Usage: python3 tests/drift/check.py"""
import contextlib, io, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skill"))
import drift
from drift import *


def selftest():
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
        (d / "src/b.tsx").write_text("const style = { color: 'rgb(14, 165, 233)', border: 'hsl(239 84% 76%)', className: 'bg-[#262626]' }\n")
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
        hits = [(f.name, n, text) for f, n, text, *_ in scan([d], listed, {(d / "tokens.css").resolve(), (d / "old.css").resolve()})[0]]
        assert hits == [("a.html", 1, "#8E90F5"), ("b.tsx", 1, "rgb(14, 165, 233)"), ("b.tsx", 1, "hsl(239 84% 76%)"), ("c.svg", 1, "oklch(0.6953 0.1464 281.02)")], hits
        assert run() == 1 and run(dirs=[d / "empty"]) == 2, "copies left: exit 1; nothing to search: exit 2"
        assert [reads(x) for x in ('<a style="width: 1px; color: ', "border: 1px solid ", 'class="p-2 bg-[', "{ borderColor: '", '<path fill="', "box-shadow: 0 0 2px ", 'class="')] == \
               ["text", "border", "surface", "border", "icon", None, None]
        (d / "src/d.css").write_text("a { color: #8e90f5 }\n")
        assert run(fixing=True) == 1, "a stylesheet and a place with no token for its property stay listed"
        assert (d / "src/a.html").read_text().splitlines()[0::2] == ['<a style="color: var(--theme-text-link)">x</a>', '<b style="color: #8e90f5">z</b> <!-- drift-ok -->']
        assert (d / "src/b.tsx").read_text() == "const style = { color: 'var(--theme-text-link)', border: 'hsl(239 84% 76%)', className: 'bg-[#262626]' }\n", "no border token held it: left"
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
        (d / "drift.py").write_text(Path(drift.__file__).read_text())   # the command line reads tokens.css beside the script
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
    writes_only_where_var_works()
    print("selftest ok")


def writes_only_where_var_works():
    """--fix writes var() where the value ends up in CSS. Every other place keeps its colour and is listed and marked."""
    yes = {"a.tsx": '<b style={{ background: "@" }}>a</b>', "b.tsx": '<b className={on ? "bg-[@]" : ""}>a</b>', "c.vue": "<style>\n.x { background: @; }\n</style>",
           "d.ts": "const A = styled.a`\n  background: @;\n`;", "e.tsx": 'const cardStyle = { background: "@" };', "f.tsx": 'const a: React.CSSProperties = { background: "@" };',
           "g.vue": """<b :style="{ background: '@' }">a</b>""", "h.ts": 'const cls = "px-2 bg-[@]";', "i.ts": 'el.style.background = "@";', "j.tsx": '<A sx={{ "&:hover": { background: "@" } }} />',
           "k.tsx": 'const styles = { a: { b: { background: "@" } } };', "l.html": '<input accept="image/*"><b style="background: @">a</b>', "m.html": '<a href="https://x.y/z" style="background: @">a</a>',
           "n.tsx": 'function A() { const style = { background: "@" }; return <b style={style} />; }', "o.tsx": '<A on={() => a > b} {...rest} style={{ background: "@" }} />',
           "r.ts": "const B = styled(A)<{ on: boolean; m: number }>`\n  ${(p) => p.on && css`margin: ${p.m}px;`}\n  background: @;\n`;", "p.ts": 'const a = css({ background: "@" });', "emailer/q.html": '<b style="background: @">a</b>'}
    no = {"a.ts": 'const data = { backgroundColor: "@" };', "b.tsx": 'import { StyleSheet } from "react-native";\nconst styles = StyleSheet.create({ a: { backgroundColor: "@" } });',
          "c.test.tsx": '<b style={{ background: "@" }}>a</b>', "d.ts": 'const swatches = [{ background: "@" }];', "e.tsx": '// const style = { background: "@" };', "f.html": '<!-- <b style="background: @">a</b> -->',
          "n.html": '<link rel="mask-icon" color="@">', "o.tsx": 'import { ImageResponse } from "next/og";\nconst a = <b style={{ background: "@" }}>a</b>;', **{f"{n}/p.html": '<b style="background: @">a</b>' for n in ("test", "tests", "spec", "e2e", "cypress", "__mocks__", "src/tests/unit")}, "m.vue": "<style>\n/* .x { background: @; } */\n</style>",
          "g.tsx": '<b>{/* <i style={{ background: "@" }} /> */}</b>', "emails/h.html": '<td style="background: @">a</td>', "i.html": '<!--[if mso]><p><![endif]--><td style="background: @">a</td>',
          "j.tsx": '<Chart options={{ background: "@" }} style={{ width: 4 }} />', "k.tsx": 'function A() { const c = { background: "@" }; return <b style={c} />; }', "l.ts": 'new Chart(el, { style: 1, data: { background: "@" } });'}
    for ok, files in ((True, yes), (False, no)):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t).resolve(); (d / "package.json").write_text("{}")
            for n, x in files.items(): (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_text(x.replace("@", "#0ea5e9") + "\n")
            (d / "x.json").write_text('{ "a": "#0ea5e9" }'); (d / "x.php").write_text('<b style="background: #0EA5E9">'); (d / "plain.md").write_text("#123456")
            for n in ("global", "theme"): (d / "tokens" / n).mkdir(parents=True)
            for n, x in (("export.json", '"$value": "#0ea5e9"'), ("tokens/README.md", "#0ea5e9"), ("tokens/global/color.json", "#0ea5e9")): (d / n).write_text(x)   # token files hold the colour by right
            css = ":root {\n  --theme-button-surface: %s;\n}\n"
            (d / "old.css").write_text(css % "#0ea5e9"); (d / "tokens.css").write_text(css % "#7c3aed")
            out = io.StringIO()
            with contextlib.redirect_stdout(out): r = main(d, [d], str(d / "old.css"), fixing=True)
            o = out.getvalue()
            for n, x in files.items(): assert ((d / n).read_text() == x.replace("@", "var(--theme-button-surface)" if ok else "#0ea5e9") + "\n"), f"{n} written: {not ok}: " + (d / n).read_text()
            assert o.count("  var() may not work here") == (0 if ok else len(no)) and r == (3 if ok else 1), o
            assert "2 more places in 2 files" in o and "x.php:1" in o and "plain.md" not in o and "0EA5E9" in (d / "x.php").read_text(), "a file type it does not read is named, never written: " + o
    with tempfile.TemporaryDirectory() as t:   # a length and a moved rule keep to it too
        d = Path(t).resolve(); (d / "package.json").write_text("{}"); (d / "emails").mkdir()
        page = '<button class="badge" style="border-radius: 8px; color: #525252">a</button>\n'
        tok = ":root {\n  --component-button-radius: %s;\n  --theme-text-secondary: #525252;\n  --theme-text-link: #0f766e;\n}\n"
        for n in ("a.html", "emails/a.html"): (d / n).write_text(page)
        (d / "tokens.css").write_text(tok % "8px"); (d / "app.css").write_text(".badge { color: var(--theme-text-secondary); }\n")
        for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a"]): subprocess.run(["git", *a], cwd=d, check=True)
        (d / "tokens.css").write_text(tok % "12px"); (d / "app.css").write_text(".badge { color: var(--theme-text-link); }\n")
        with contextlib.redirect_stdout(io.StringIO()): main(d, [d], fixing=True); main(d, [d], assign=["#525252=--theme-text-link"], only=[".badge"])
        assert (d / "a.html").read_text() == page.replace("8px", "var(--component-button-radius)").replace("#525252", "var(--theme-text-link)"), (d / "a.html").read_text()
        assert (d / "emails/a.html").read_text() == page, (d / "emails/a.html").read_text()
        def say(**kw):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): main(d, [d], **kw)
            return out.getvalue()
        o = say(); assert "1 on button.badge (var() may not work here)" in o and "drift.py --as" not in o, "only an e-mail is left: marked, and no command that would write nothing: " + o
        o = say(assign=["#525252=--theme-text-link"], only=[".badge"]); assert "in 0 places" in o and "Keep these edits" not in o and "drift.py --as" not in o, "a command that wrote nothing is not offered again: " + o
        (d / "a.html").write_text(page); o = say(); assert "python3 drift.py --as '#525252=--theme-text-link' --on '.badge'" in o and "1 on button.badge (var() may not work here)" in o, "a page and an e-mail: a command for the page: " + o
    with tempfile.TemporaryDirectory() as t:   # a colour that an unchanged token holds too
        d = Path(t).resolve() / "test"; (d / "emails").mkdir(parents=True); (d / "package.json").write_text("{}"); mail = '<b style="color: #525252">a</b>\n'; (d / "emails/a.html").write_text(mail)
        tok = ":root {\n  --theme-text-secondary: %s;\n  --theme-text-note: #525252;\n}\n"; (d / "old.css").write_text(tok % "#525252"); (d / "tokens.css").write_text(tok % "#404040")
        def say():
            out = io.StringIO()
            with contextlib.redirect_stdout(out): main(d, [d], str(d / "old.css"))
            return out.getvalue()
        o = say(); assert "var() may not work here" in o and "drift.py --as" not in o and "drift.py --fix" not in o, o
        (d / "a.html").write_text(mail); o = say(); assert "drift.py --as '#525252=<token>'" in o and o.count("var() may not work here") == 1, "a project folder called `test` is not a test folder: " + o


if __name__ == "__main__":
    selftest()
