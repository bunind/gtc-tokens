# GTC rules: frozen contract

Source: https://buninux.com/design-tokens (13 Dec 2026 version)
Article text sha256 (first 16): `98581c0b28129cba`. Method: text nodes of the page outside `<script>` / `<style>` (Python `html.parser`), joined with nothing between them, whitespace collapsed to single spaces, ends stripped, UTF-8, sha256.

Every rule below quotes the article word for word. A gap counts only if it breaks a numbered rule here. If the article changes, update only the rules whose quoted text changed, then re-hash.

Kind: **check** means `validate.py` must reject a token that breaks it. **prose** means the rule is stated in `SKILL.md` / `reference.md` only, because a script can't judge it.

## Groups

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| G1 | Every token is in Global, Theme or Component | "Every token belongs to a group: Global, Theme, or Component." | Token groups | check |
| G2 | Group is the first level and the only mandatory one | "Group: always the first level" / "Only Group is a mandatory level" | Taxonomy rules | check |

## Level order

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| L1 | Fixed order: Group, Element, Classifier, Identifier, State; skip unused levels, never reorder | "Every name follows one fixed order: Group, then any of Element, Classifier, Identifier, and State. … the other levels never appear out of order. Omit any level the token does not need." | Taxonomy rules | prose: the first level (G2) and the last (L2) are checked; a script can't tell an Element from a Classifier or Identifier |
| L2 | State is always last; nothing follows it | "State: the interaction or condition the value applies to, always last (e.g., default, hover, active, disabled)." / "complex tokens like the one above don't include a value, because the final State level already carries a token aliased to the Global value." | Taxonomy rules | check |
| L3 | Classifier comes only after Group or Element | "Classifier … Can be used only after the Group or Element levels." | Taxonomy rules | prose |
| L4 | Add a level only when needed to remove ambiguity | "GTC uses the minimum number of levels required to describe a token, and adds a level only when removing it would leave the token ambiguous." | Taxonomy rules | prose |
| L5 | Name by design role, never by screen, feature or layout (tokens and modes) | "Name tokens and modes by design role, never by screen, feature, or layout specification." Don't: badge-color, ios-typography, sidebar-text, login-spacing, card-badge; modes phone, tablet, expanded, marketing, dashboard | Taxonomy rules | check: an Element ending in a type word (sidebar-text, badge-color) and the layout modes (phone, tablet, expanded, marketing, dashboard). prose: any other context name (card-badge, login-spacing), judged by the `:audit` rule pass |
| L6 | Theme and Component names take at most five levels; Global has no cap | "A Global token usually takes three (global.color.base.0), a Theme or Component token up to five (theme.button.primary.blue.hover)." + L1's five slots, each used once | FAQ, Taxonomy rules | check |
| L7 | A name says why the token exists before where it is used | "A token's name must always reflect why a token exists before where it's used, encoding the full path down to its value." | Taxonomy rules | prose |

## Global

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| GL1 | The token type fills the Element slot in Global | "In Global, which has no UI element, the parameter type fills this slot (e.g. color, radius)." / "The subgroup is always the second level of a Global token name, right after global: global.radius.8." / Global card: "Sets system-shared token types: typography, size-units, colors, effects, borders, radius, motion, and z-index." | Taxonomy rules, Global tokens, Token groups | check |
| GL2 | Types are DTCG types; none are invented | "In GTC, none of the token types are invented. Each one maps to a type from the Design Tokens Community Group (DTCG)" | Token types | check |
| GL3 | Default types: size-unit, color, opacity, font-family, font-size, line-height, font-weight, letter-spacing, radius, border, shadow, blur, motion, z-index | "The GTC model defines the following token types by default" | Token types | prose: the template ships them; "by default" is not a closed list |
| GL4 | Leave out types the product doesn't use | "If our product won't need a particular type, it's better to leave it outside the system." | Token types | prose |
| GL5 | Raw values live only in Global | "the underlying value lives in exactly one place: a Global token" | What are design tokens | check |
| GL6 | Last level is the value for sizes, weights, durations; a role or step for colors, shadows, z-index | "For sizes, weights and durations, the last level is the value itself … A color or a shadow can't be named by its value, so its last level is a role or a step in order" Don't: global.size-unit.small, global.color.indigo, global.color.white | Global tokens | check |
| GL7 | Brand is the only Global mode | "Brand is the only mode the Global group can have" | Global tokens | check |
| GL8 | Components never read Global directly | "Global tokens are never applied to components directly. Instead, Theme and Component tokens reference them, and a component reads only those." | Global tokens | prose |
| GL9 | Screens and one-off layouts get no tokens; sizes from Global, colors from Theme | "These objects and screens get no tokens of their own, so they take sizes straight from Global tokens and colors from Theme tokens." | Global tokens | prose |
| GL10 | Code reads a Theme or Component token, never a hex copied from one; a value kept as written is marked deliberate | "A component or a screen reads a Theme or Component token, never a hex value copied from one." / "If a value must stay as written, e.g., a partner's logo color or a chart series, mark it as deliberate in the code." | Global tokens | prose: a token tree can't show what code writes; `drift.py` lists a hand-written copy of a changed token's colour and skips a line marked `drift-ok` |

## Theme

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| T1 | Theme aliases only Global, never Component | "Theme tokens can only point at Global tokens, never at Component tokens." | Theme tokens | check |
| T2 | One name across all modes; each mode points at a different Global token | "A theme token keeps one name across every mode, and each mode points it at a different Global token." | Theme tokens | prose: one name per token holds by construction; two modes may share a Global token when the looks agree |
| T3 | Theme groups tokens by element | "Theme groups tokens by element" | Theme tokens | prose |
| T5 | A background reads a `surface` token, text color `text`, borders and outlines `border`, icon fill and stroke `icon` | "Four of these groups map to CSS properties: a background reads a surface token, text color reads a text token, borders and outlines read a border token, and icon fill and stroke read an icon token." | Theme tokens | prose: `drift.py --fix` picks the token for a place by this table |
| T4 | Theme modes: color scheme (light, dark, high-contrast) or platform (ios, android) | "a dark, high-contrast or platform mode (ios, android) in Theme" | Token modes | check |

## Component

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| C1 | Component tokens never hold colors | "Component tokens never hold colors." | Component tokens | check |
| C2 | Component tokens alias Global for structure (radius, size, motion, typography) | "component tokens link to the Global group for structural values like radius, size, motion, and typography" | Component tokens | check |
| C3 | Exception: a value that changes with visual mode may route through Theme | "a token that changes with visual mode can route through Theme first" | Component tokens | check (allowed, not rejected) |
| C4 | One sub-folder per component (a Component name has at least three levels) | "Each component is a sub-folder inside the Component group" | Component tokens | check |
| C5 | Component modes are size modes | "a size-specific mode as in the Component token group" / "(medium or small)" | Component tokens, Token modes | check |

## Modes

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| M1 | Modes switch per page or per component, and combine | "A mode can be switched for the whole page or for a single component. Modes also combine: a button can be small and belong to a sub-brand at the same time." | Token modes | prose |

## Format

| # | Rule | Quote | Section | Kind |
|---|---|---|---|---|
| F1 | DTCG JSON (Format Module 2025.10) for tools, CSS variables for code | "DTCG JSON file for tools and CSS variables for code. Token files follow the DTCG Format Module 2025.10" | FAQ | check |
| F2 | Figma collections map to the GTC groups, Figma modes to GTC modes | "Figma variable collections map to the three GTC groups, and Figma modes map to GTC modes" (a collection per Global subgroup or per component sits inside one group and holds) | FAQ | prose |

## Interpretations

How `validate.py` reads a rule where the article gives examples, not a closed list. Each is a reading of the rule named, never a rule of its own.

| Reads | What the skill does |
|---|---|
| L2 | States are `default`, `hover`, `active`, `disabled` (the article's list) plus `focus` and `pressed` |
| L5 | Layout modes are the article's `phone`, `tablet`, `expanded`, `marketing`, `dashboard` plus `mobile` and `desktop`; an Element is context-named when its last word is a type word (`text`, `color`, `spacing` …) |
| GL6 | Value-named scales: size-unit, radius, border, font-size, line-height, letter-spacing, font-weight, opacity, duration (opacity, line-height and letter-spacing are sizes or amounts named by value); `radius.full` is a role, not a value name; a hue word or a hex as the last colour level is a value name |
| GL7 | A Global mode that is not a theme, size or layout mode is a brand |
| M1 | Modes combine as separate switches, so one mode named for two (`ocean-dark`) is rejected |
| F1 | `$value` mirrors the default mode (`light` / `medium`), so a tool that ignores modes reads the default; alias integrity (no dangling reference, no cycle); an sRGB `hex` must equal its `components`, and `components` wins (DTCG: `hex` is a fallback) |

A check in `validate.py` that reads no rule here is deleted, not kept.
