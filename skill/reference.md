# GTC Tokens — Starter Template

> Background for people: [the article](https://buninux.com/design-tokens) explains the model, and the numbered rules are [published there too](https://buninux.com/design-tokens/rules.md). Agents work from this file and don't need to fetch either.

A design system's token starter built on the **GTC model** [Global / Theme / Component]. This file (`REFERENCE.md` in a project) is written for AI agents: read it before adding, renaming, or wiring a token. To change a value only, the project's short `README.md` is enough.

## What GTC model is

Three groups. A value travels only as far as it needs to.

- **Global** — the primitive scale. Raw colors, sizes, weights, easings. Aliases nothing.
- **Theme** — how things *look*. Light/dark decisions. Every token aliases Global.
- **Component** — how things are *built and sized*. Per-component structural tokens [radius, border, size-unit, font-size] that reference **Global**. Component never ships color tokens — a component's look [surface, text color] lives in Theme [`theme.button.*`].

GTC is a **non-linear** token model: `theme` and `component` branch out from `global` in parallel, each connecting to its own members along a specificity axis [general → specific]. They are siblings, not a chain — neither sits "under" the other.

```
global.                  [primitives · the source of truth, no aliases]
│
├── theme.               [how it looks · modes: light / dark]
│   ├── surface
│   ├── text
│   ├── icon
│   ├── border
│   ├── button
│   └── input
│
└── component.           [how it's built & sized · size modes]
    ├── button
    └── input
```

`theme` ships shared looks [`surface`, `text`, `icon`, `border`] plus per-component `button` / `input`; `component` ships `button` / `input`. Extend either with new members [`card`, `badge`…] the same way [see Working the tokens].

## File layout

Three top-level folders = the three groups. Each scale / component is its own folder with its own JSON file, so every change is isolated and easy to trace.

```
gtc-tokens-template/
├── global/                         [primitives · no aliases, one folder per token type]
│   ├── color/color.json            [palettes + opacity]
│   ├── color/brand.ocean.json      [one brand: its mode values only]
│   ├── typography/typography.json
│   ├── effects/effects.json        [shadow + blur]
│   ├── radius/radius.json
│   ├── border/border.json          [border widths + stroke styles]
│   ├── size-unit/size-unit.json    [unit scale · spacing, gaps, sizes]
│   ├── motion/motion.json          [easing + duration]
│   └── z-index/z-index.json        [stacking order · roles]
├── theme/                          [modes: light / dark]
│   ├── surface/surface.json        [elevation: page, container, overlay, modal]
│   ├── text/text.json              [default, secondary, muted]
│   ├── icon/icon.json              [default, secondary, muted]
│   ├── border/border.json          [default, secondary]
│   ├── button/button.json
│   └── input/input.json
└── component/                      [modes: small / medium / large]
    ├── button/button.json
    └── input/input.json
```

Every file keeps the full name-path [`global.color…`, `theme.button…`] so aliases resolve when the files are merged. Merge order doesn't matter: two files may add to one token [a brand file adds its mode to a step in `color.json`], but never set the same key to different values. `validate.py` fails on that, because one value would be lost.

## Modes

A mode is a property that tells a token which value to use in a given context. One token holds one value per mode; switch the mode and the element repaints/resizes.

- **Theme** groups tokens by element [`theme.surface.*`, `theme.text.*`, `theme.button.*`]; a token keeps one name in every mode, each mode pointing it at a Global token.
- **Theme modes:** `light`, `dark` [and `high-contrast` when needed]. A platform is a mode of Global, not of Theme [see Platforms].
- **Component modes:** size modes — `small`, `medium`, `large` [add `xsmall` / `2xlarge` only when a component needs them]. Mode values live under the `$extensions["com.buninux.mode"]` keys, each mapping to a factual global token [e.g. `small → {global.size-unit.16}`]. A mode word may also appear in a token name — `dark` in `theme.surface.dark.page` is an ordinary Classifier/Identifier for the level it precedes, same as `dark` naming a dark palette variant. Name and mode keys are independent; a mode word in the path is never wrong by itself.

Modes are selected by **scope**: flip one component or the whole page at once. A single token can answer to more than one mode [e.g. a brand and a component size], activated independently: a Component token carries its size modes and picks up the brand through the Global step it aliases. One token never carries two kinds of mode keys of its own.

```
   one token · one value per mode

   theme.input.surface     ← [swaps on theme mode]
   ├── light   → global.color.base.0
   └── dark    → global.color.base.9

   component.button.size   ← [swaps on size mode]
   ├── small   → global.size-unit.16
   ├── medium  → global.size-unit.24
   └── large   → global.size-unit.28
```

Modes live under `$extensions`, in the vendor key `com.buninux.mode` [DTCG asks for a vendor-specific key there]. `$value` carries the default [light / medium] so a mode-unaware tool still resolves the token:

```json
"surface": {
  "$type": "color",
  "$value": "{global.color.base.1}",
  "$extensions": { "com.buninux.mode": {
    "light": "{global.color.base.1}",
    "dark":  "{global.color.base.9}"
  } }
}
```

**Brands.** A brand is a mode of **Global** tokens — never of Theme or Component. A Global token holds one raw value per brand under the same `com.buninux.mode` key, keyed by the brand's name [any lowercase name]; `$value` is the default brand:

```json
"3": { "$type": "color",
       "$value": { "colorSpace": "srgb", "components": [0.5569, 0.5647, 0.9608], "hex": "#8e90f5" },
       "$extensions": { "com.buninux.mode": {
         "ocean": { "colorSpace": "srgb", "components": [0.0549, 0.4549, 0.5647], "hex": "#0e7490" } } } }
```

Theme tokens keep aliasing the same Global steps per theme mode, so light, dark and every size come out right for every brand with no new theme lines: brand, theme and size stay three independent switches and never multiply. A brand that needs a different dark look gets different values on the Global steps the dark mode aliases — never a combined mode [`ocean-dark`] and never a brand mode on a Theme token. A brand overrides only the steps it changes; the rest fall back to the default brand.

Each brand lives in its own file, `global/color/brand.<name>.json`, holding only its mode values on the steps it changes [`"3": {"$extensions": {"com.buninux.mode": {"ocean": "#0e7490"}}}`]; `$type` and `$value` stay in `color.json`, and the files merge into one token.

In CSS a brand is one block of Global overrides [`[data-brand="ocean"] { --global-color-brand-3: #0e7490; }`]. Like every mode, it switches on the page root or on a single element: `css.py` declares the Theme and Component defaults again on each `[data-brand]` element so they pick up its Global values.

**Platforms.** A platform mode [`ios`, `android`] is a mode of **Global** tokens too, never of Theme or Component. It lives in its own file, `global/<token-type>/platform.<name>.json` [`global/typography/platform.ios.json`: `"font-family": {"sans": {"$extensions": {"com.buninux.mode": {"ios": ["SF Pro", "sans-serif"]}}}}`]; `$value` stays the default for every other platform. Theme and Component keep aliasing the same Global token, so platform, color scheme and brand switch together: `<html class="ios dark" data-brand="ocean">`. In CSS a platform is one block of Global overrides [`[data-platform="ios"], .ios { … }`].

- One Global token holds brand values or platform values, never both: one of the two would win. There is no combined mode [`ocean-ios`].
- Only a token named by a role or a step can switch [a font family, a shadow, an easing curve, a color]. A token named by its value cannot: `global.size-unit.44` is 44px on every platform. Where platforms ask for different sizes [a 44px and a 48px touch target], use the larger step on both, or select a different size mode per platform.

## Alias direction

- **Global** aliases nothing — the source of truth for raw values.
- **Theme** and **Component** reference Global — never a token of their own group. A Component token may route through Theme when its value changes with a visual mode — see below. Theme never references Component.
- The one rule that never bends: a token can never resolve back to itself, directly or through a chain — **no cycles**.
- A value resolves straight into a Component, or passes through a Theme first — only as far as it needs to go.

The default flow: Component aliases Global for structural values; a component's look lives in Theme [`theme.button.*`], never as Component color tokens. The edge case: a structural value that must switch on a theme mode routes through Theme first. Say text should be bolder in light mode and thinner in dark: `component.button.font-weight → theme.button.font-weight`, with modes `light → {global.typography.font-weight.700}`, `dark → {global.typography.font-weight.400}`. The group is decided by *what the value varies by* [theme mode → Theme], not by token type.

`validate.py` enforces this:

- every `{alias}` resolves
- no `global.*` token holds an alias
- no `theme.*` / `component.*` token stores a raw value
- no reference cycle exists

It also enforces the model rules it can see mechanically.

**Groups and aliases**
- every token starting with `global` / `theme` / `component`
- a Global level 2 that is one of the eight subgroups
- no Component token outside a component folder [`component.radius`]
- no color tokens under `component.*`
- no Theme aliasing Theme or Component aliasing Component
- no Theme token aliasing a Component token
- no Component token whose alias chain ends in a colour [whatever `$type` it declares]

**Modes**
- no theme and size modes mixed in one token
- no theme mode on a Component token [route it through Theme] and no size mode on a Theme token
- no theme or size mode on a Global token [a Global mode is a brand or a platform]
- no brand and platform modes mixed in one Global token
- no brand, platform or combined mode [`ocean-dark`] on a Theme or Component token
- no mode named after a layout or screen [`tablet`, `dashboard`]
- `$value` mirroring the default mode [`light` / `medium`]

**Naming**
- no Theme or Component name over five levels
- no State [`hover`, `disabled`] before the last level
- no Element named by context plus type [`sidebar-text`, `badge-color`]
- no Global last level naming a value [`size-unit.small`, `duration.fast`, `color.white`, `color.indigo`; see Scale keys]
- factual numeric scale keys [`size-unit.12` = 12px, `opacity.8` = `0.08`; effects keys are elevation roles and exempt]

**Values**
- no `$type` outside the DTCG list [GTC invents no type]
- DTCG 2025.10 value shapes and units [no `"16px"` or `"#fff"` strings, shadow layers included; `px`/`rem`, `ms`/`s`; a `$type` on a group applies to its tokens; no `$extensions.mode`]
- a root that holds at least one token

Run `python3 validate.py`.

## Working the tokens

**Where does it go?** Pick the group by what varies:

```
fixed raw value [hex, px, weight…]         → global/<token-type>/<token-type>.json
varies by brand or platform                → global/<token-type>/brand.<name>.json or platform.<name>.json
varies by light / dark, or a semantic look → theme/<component>/<component>.json
varies by size, or per-component structure → component/<component>/<component>.json
```

Global holds raw values and aliases nothing. Theme and Component never store raw values — Theme aliases Global for a look; Component aliases Global for structure [Theme only in the mode-dependent edge case above].

**Font family:** the typeface is app-wide, so it is set once on the page from `global.typography.font-family.*` and components inherit it. A component needs no `font-family` token; add `component.<x>.font-family` only when a component genuinely diverges. Its absence is correct, never a gap.

**Components and screens.** Global tokens are never applied to a component directly: a component reads its own Component tokens for structure and Theme tokens for look. This is about where a value is used [a component's code or Figma layer], not about tokens: a Component token aliasing Global is the default flow. A screen is a composition, not a component, and gets no tokens of its own: its structure reads a Global step [`global.radius.12` on a one-off panel], its look reads a Theme role [`theme.surface.page`, `theme.text.default`]. A value per breakpoint is a layout specification and stays in the screen's code, never a mode.

> **Figma only — variant-switcher variables.** A Figma library may hold STRING variables whose per-mode values are variant names — `badge/item/size`: `XSmall → "XSmall"`, or `list/item/badge-size` pointing a nested badge at a size per mode. They exist to switch a nested instance's variant when a mode flips — a Figma mechanism, not a design token. They stay in Figma, are **excluded from the DTCG export**, and are never audit findings [not a raw-value violation]. Pure-code token sets never contain them.

**Common requests → what to edit.** Always finish with `python3 validate.py`.

- *"Change the brand color / a primitive"* → edit `global/color/color.json` [or the relevant `global/<token-type>`]. Every token that aliases it updates automatically.
- *"Make the button bigger / retune a size"* → edit `component/button/button.json`; point the `size` / `spacing-gap` mode values at different `{global.size-unit.*}`.
- *"Add a second brand"* → copy `global/color/brand.ocean.json` to `brand.<name>.json`, rename the `ocean` keys and set a value on every Global step the Theme aliases for that look, in every theme mode [light aliases `global.color.brand.3`, dark aliases `brand.2`: `brand.3` → `ocean: #0e7490`, `brand.2` → `ocean: #22d3ee`]; Theme and Component are not touched [see Modes]. A step left out keeps the default brand in that theme mode.
- *"Add a dark-mode value for X"* → in the theme token, set `dark` under `$extensions["com.buninux.mode"]`; keep `$value` mirroring the `light` value [see Modes].
- *"Add a danger / semantic variant"* → add a theme token aliasing `{global.color.red.3}` [e.g. `theme.button.danger.surface`] — the variant's look is complete in Theme; Component holds no color tokens to repoint.
- *"Add a new component [e.g. card]"* → copy `component/button/` to `component/card/`, rename the `button` key to `card`, repoint the structural aliases at `{global.*}` per size mode [e.g. `component.card.radius` from `{global.radius.*}`], and add `theme/card/` if it needs its own look [e.g. `theme.card.surface`].

**Authoring shape** [DTCG]: a token is `{ "$type": …, "$value": … }`. Alias another token with `"$value": "{group.path.to.token}"`. For modes, put per-mode values under `$extensions["com.buninux.mode"]` and mirror the default in `$value`. Values follow the DTCG Format Module 2025.10; a tree in the older string notation [`"16px"`, `"#8e90f5"`, `$extensions.mode`] is rewritten by the skill's `migrate.py <token-root>`.

## Value type formats

| `$type`       | format                      | example                                     |
|---------------|-----------------------------|---------------------------------------------|
| `color`       | object: `colorSpace`, `components`, optional `alpha`, 6-digit `hex` fallback that must match `components` | `{ "colorSpace": "srgb", "components": [0.5569, 0.5647, 0.9608], "hex": "#8e90f5" }` |
| `dimension`   | object: `value` + `unit` [`px` / `rem`] | `{ "value": 16, "unit": "px" }`  |
| `number`      | unitless number             | `1.5` [line-height, opacity 0–1, z-index]   |
| `fontWeight`  | number                      | `500`                                       |
| `fontFamily`  | one name, or an array of names | `["Inter", "sans-serif"]`                |
| `strokeStyle` | keyword string              | `"solid"` / `"dashed"` / `"dotted"`         |
| `duration`    | object: `value` + `unit` [`ms` / `s`] | `{ "value": 200, "unit": "ms" }`  |
| `cubicBezier` | `[x1, y1, x2, y2]`          | `[0.42, 0, 0.58, 1]`                        |
| `shadow`      | object, or an array of them; colour and lengths inside take the shapes above | `{ color, offsetX, offsetY, blur, spread, inset? }` |
| alias         | `{name-path}` of any token  | `"{global.color.base.5}"`                   |

For `color`, write `"#rrggbb"`; `migrate.py` fills in `components`.

## Tokens naming taxonomy

Every name is a path of levels plus a value at the end. Each level narrows what the token means, so the number of levels equals the token's specificity. A good taxonomy comes down to one best practice: **balance clarity against simplicity**. Use the minimum number of levels required to describe a token, and add a level only when removing it would leave the token ambiguous. The opposite is a *rigid grammar*, where one fixed chain is applied to every token, so each name carries the same slots whether it needs them or not.

`Group . Element . Classifier . Identifier . State` → `value`

```
   theme.button.primary.base.hover
   ├── theme    Group       global / theme / component
   ├── button   Element     UI thing: button, input
   ├── primary  Classifier  variant: primary, danger
   ├── base     Identifier  distinguishing tag
   └── hover    State       interaction: default, hover, active
```

**A name has two parts.** The *name-path*: a dot-separated chain of levels that shows where the token belongs. The *value*: the final level, holding the actual reference used in code [a `{global.*}` alias or a raw value]. `global.color.base.1` is three levels [`global`, `color`, `base`] and the value `1`; in `component.button.font-size` the value is `font-size`, and it names the value type [spacing, color, font spec], so `component.input.spacing-gap` reads as group, element and value type; in `theme.input.surface` the value is `surface`. A complex token has no separate value: in `theme.button.primary.base.hover` the final State level `hover` already carries the alias. There is no fixed "property" slot before the value, and no level is added just to hold one.

Separators follow one rule: **a dot separates levels, a hyphen joins words inside one level** [`size-unit`, `font-size`, `spacing-gap` are single levels; `surface.page`, `base.1`, `font-size.16` are level boundaries — never `surface-page` or `base-1`].

| Level      | Meaning                                        | Example             |
|------------|------------------------------------------------|---------------------|
| Group      | Always first: `global` / `theme` / `component` | `theme`             |
| Element    | UI element [button, input, surface, icon]; in Global, the token type [color, radius] | `button` |
| Classifier | Alternative variant or category of token       | `primary`, `danger` |
| Identifier | Recognizes one token inside its level          | `blue`, `dark`      |
| State      | Interaction or condition, always last          | `default`, `hover`, `disabled` |

**Classifier** defines alternative token variants or categories [e.g. `secondary`, `tertiary`]. Use it only after the Group or Element level. Include it where the value is variant-specific — appearance/semantic tokens that pick a variant's look [`surface`, `text`] — and leave variant-agnostic structural tokens bare [`spacing-gap`, `radius`, `size`], since geometry is the same across variants. A structural value that differs per variant does take it [`component.button.icon-only.size` for an icon-only button; `component.button.icon.size` is the glyph inside].

A component's default variant is named `primary` [or `base`], never `default` — `default` is a State and always comes last. As the last level of a shared look [`theme.text.default`, `theme.border.default`] it is that State — the look in its default condition — not a variant name. A single-variant component may omit the Classifier entirely:

```
theme.button.primary.surface          variant-specific → classified
component.button.font-size            structural       → bare
component.button.radius               structural       → bare
theme.input.surface                   single variant   → omitted
```

The taxonomy rests on three rules:

1. **Why before where.** A name reflects *why* a token exists before *where* it's used, encoding the full path down to its value.
2. **A clear order, with no missing group.** Levels keep their order and every name starts with a Group: `Group → Element/Classifier/Identifier/State → value`, or the short `Group → value`. Never lead with a value or drop the Group. The Group may be carried by the container instead of the path: in Figma the *collection name* is the Group and variable paths start at Element [`avatar/size` in a `component` collection = `component.avatar.size`] — that satisfies this rule.
3. **Design role, not screen.** Name tokens and modes by design role, never by screen, feature, or layout — keep the abstraction high. `color` · `typography` · `spacing` · `button` · `badge` and modes `ios` · `android` · `small` · `large` · `dark` ✓ — `badge-color` · `ios-typography` · `sidebar-text` · `login-spacing` · `card-badge` and modes `phone` · `tablet` · `expanded` · `marketing` · `dashboard` ✗. A part of a component is a level under it, not a compound Element: `component.card.title.font-size`, `component.table.head.font-size` ✓ — `component.card-title.font-size` ✗.

## Token types

Global holds the full set of token types; each maps to a DTCG `$type` [`size-unit` and `radius` are dimensions, `opacity` and `z-index` numbers]. Related types share a subgroup [one visual aspect each — color, typography, effects], and each Theme and Component token resolves to whichever Global subgroup it needs, so a primitive type has one predictable place. In Global the subgroup fills the Element slot, so `global.<level 2>` is always one of the eight folders below. A type the product does not use stays out of the set. The full catalog:

- **size-unit**: unit scale values for spacing, gaps, and sizes
- **color**: UI hierarchy, semantic meaning, and brand presence
- **opacity**: transparency and dimming for UI elements
- **font-family**: the typefaces and fonts
- **font-size**: font scaling and text-size values
- **line-height**: vertical rhythm across the UI
- **font-weight**: weight scaling across text elements
- **letter-spacing**: spacing between letters
- **radius**: border radius for UI surfaces and elements
- **border**: border thickness and stroke styles for UI elements
- **shadow**: shadow appearance and elevation
- **blur**: background-blur for UI surfaces
- **motion**: transition easings and animation timings
- **z-index**: stacking order for modals, overlays, and floating elements

These are *token types*, not folders. Related types share one folder/file under `global/`, so there is no `opacity/` or `font-size/` folder — open the file that owns the type:

| Token type(s)                                                    | File                                |
|------------------------------------------------------------------|-------------------------------------|
| size-unit                                                        | `global/size-unit/size-unit.json`   |
| color, opacity                                                   | `global/color/color.json`           |
| font-family, font-size, line-height, font-weight, letter-spacing | `global/typography/typography.json` |
| radius                                                           | `global/radius/radius.json`         |
| border                                                           | `global/border/border.json`         |
| shadow, blur                                                     | `global/effects/effects.json`       |
| motion                                                           | `global/motion/motion.json`         |
| z-index                                                          | `global/z-index/z-index.json`       |

## Scale keys

Each token type's keys are the actual scale. A Global last level is the value itself, a step in order, or a role — never the value's name: `size-unit.12` ✓ `size-unit.small` ✗, `color.base.0` ✓ `color.white` ✗, `color.brand` ✓ `color.indigo` ✗. Anything that can be named by its value is: **numeric keys are factual** — `size-unit.12` is `12px`, `font-size.16` is `16px`, `radius.8` is `8px`, `font-weight.700` is `700`, `duration.200` is `200ms`. A decimal or negative value keeps one level with hyphens [`line-height.1-5` = `1.5`, `letter-spacing.-0-2` = `-0.2px`]. Only what can't be named by its value — a colour, a shadow or blur [an elevation step, paired with its shadow], an easing curve, a stacking layer — takes a step or a role. The key *is* the value, so an agent never has to guess.

The steps listed below are the starter template's defaults, **not a closed set**: a project extends any scale with new factual keys (`size-unit.14`, `font-size.11`, new ramp steps) whenever its design uses the value — membership in these lists is never an audit finding. Conventions per type:

- **color** — neutral ramp `base.0…base.10`, light → dark [`base.0` = `#ffffff`, `base.10` = `#0a0a0a`]. Hue ramps `brand`, `blue`, `red`, `green`, `yellow`, `orange`, `teal`, `purple` each run `1…5`, light → dark [`3` is the mid/base hue].
- **opacity** — nested under color, so the path is `global.color.opacity.N`, **not** `global.opacity.N`. Keys `0, 8, 16, 24, 32, 48, 64, 80, 100` = percent; value is `0–1`.
- **size-unit** — `0, 1, 2, 4, 6, 8, 12, 16, 20, 24, 28, 32, 40, 44` [px].
- **radius** — `0, 4, 8, 12, full` [`full` = `1000px`, a pill].
- **border** — widths `0, 1, 2, 4` [px]; stroke styles `style.{solid, dashed, dotted}`.
- **typography** — `font-size` is numeric [`12…30`, px]; `line-height` `1-1, 1-2, 1-75` [unitless]; `letter-spacing` `-0-2, 0, 0-4` [px]; `font-weight` `400, 500, 700`; `font-family` is `sans / mono` [a family is a role, not a measurable value].
- **effects** — `shadow.1…3` and `blur.1…3` [low → high elevation].
- **motion** — `easing.{linear, ease-in, ease-out, ease-in-out}`, `duration.{100, 200, 300}` [ms].
- **z-index** — role keys `base, dropdown, sticky, overlay, modal, toast, tooltip` [low → high].
