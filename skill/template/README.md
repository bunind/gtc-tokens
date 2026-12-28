# GTC tokens

Design tokens in three groups. Each folder path is a token name (`theme/surface` holds `theme.surface.*`).

- `global/`: raw values (colours, sizes, type). Aliases nothing. A brand or a platform (`ios`, `android`) is a mode on these values.
- `theme/`: looks. Aliases Global, one value per theme mode (`light`, `dark`).
- `component/`: structure. Aliases Global (or Theme), one value per size mode (`small`, `medium`, `large`).

`tokens.css` is generated, so don't edit it. Its header lists the brands and the colour steps Theme reads in each mode.

## Change a value

- Retone for everyone: edit the `$value` of the Global steps that the `tokens.css` header lists, in `global/color/color.json`.
- Rebrand the primary: the primary is `theme.button.primary.surface`. Edit the `brand` steps the header lists for it (one per theme mode) in `global/color/color.json`. For one named brand, edit them in its `global/color/brand.<name>.json`.
- Add a brand: copy `global/color/brand.ocean.json` to `brand.<name>.json`, rename the `ocean` keys and set the values. Set every step the header lists under `brand`. Theme and Component stay as they are.
- Redesign one theme: edit that mode's key (`dark`) under `$extensions["com.buninux.mode"]` in the `theme/` files. Theme points at Global steps, not colours: a Theme edit applies to every brand; no brand file changes.
- Retone neutrals: point the Theme tokens at other `base` steps, mode by mode, in `theme/` only. `base` runs light to dark. Every brand follows, so no brand file changes.

Write colours as `"#rrggbb"`. Then rebuild:

```
python3 migrate.py . && python3 validate.py && python3 css.py
```

`css.py` then runs `drift.py --fix`, the override check in the folder that holds `tokens.css`. Where your code writes a changed token's colour by hand, it writes `var()` of the token there, so the change reaches the place in every brand and theme. It never edits a stylesheet, or a place where `var()` does not work (a chart's settings, an e-mail, a test): it lists the colours it leaves, and a value that is meant to stay as written stays. It does the same for a changed radius, font size, line height, padding or gap, but only on that token's own component (a button radius on a button), never in a stylesheet or a shorthand with several values; it lists every other copy. Leave the hand-written colours and lengths to it. Where it lists copies of a colour that may be several tokens, and they all stand for one, name it once: `python3 drift.py --as '#525252=--theme-text-description'`. Do not replace them yourself with a `--global` step, the new colour or a rule scoped to one brand or theme: each keeps one theme's value in every theme.

## Use a mode on a page

A brand, a platform or a theme goes on `<html>` or on any one element.

- A brand: `data-brand="ocean"`
- A platform, once a Global token has that mode: `data-platform="ios"` or `class="ios"`
- A theme: `data-theme="dark"` or `class="dark"`
- A size: `data-component="button"` and `data-size="small"` on the component's own element

A new value or brand needs only this file: do not read `REFERENCE.md` for it. Read `REFERENCE.md` only to add, rename or move a token. It holds the rules that `validate.py` enforces.
