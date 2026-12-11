# GTC tokens

Design tokens in three groups. Each folder path is a token name (`theme/surface` holds `theme.surface.*`).

- `global/`: raw values (colours, sizes, type). Aliases nothing. A brand is a mode on these values.
- `theme/`: looks. Aliases Global, one value per theme mode (`light`, `dark`).
- `component/`: structure. Aliases Global (or Theme), one value per size mode (`small`, `medium`, `large`).

`tokens.css` is generated, so don't edit it. Its header lists the brands and the colour steps Theme reads in each mode.

## Change a value

- Retone for everyone: edit the `$value` of the Global steps that the `tokens.css` header lists, in `global/color/color.json`.
- Rebrand the primary: the primary is `theme.button.primary.surface`. Edit the `brand` steps the header lists for it (one per theme mode) in `global/color/color.json`. For one named brand, edit them in its `global/color/brand.<name>.json`.
- Add a brand: copy `global/color/brand.ocean.json` to `brand.<name>.json`, rename the `ocean` keys and set the values. Set every step the header lists under `brand`. Theme and Component stay as they are.
- Redesign one theme: edit that mode's key (`dark`) under `$extensions["com.buninux.mode"]` in the `theme/` files.
- Retone neutrals: point the Theme tokens at other `base` steps, mode by mode. `base` runs light to dark.

Write colours as `"#rrggbb"`. Then rebuild:

```
python3 migrate.py . && python3 validate.py && python3 css.py
```

Read `REFERENCE.md` before you add, rename or move a token. It holds the rules that `validate.py` enforces.
