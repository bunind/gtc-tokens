# GTC rules

Source: https://buninux.com/design-tokens. Served for agents at https://buninux.com/design-tokens/rules.md.

The article explains the model. This file is the full rule set. A rule quotes the article word for word, or is marked `repo rule` where the article does not state it. Both count the same. A gap counts only if it breaks a numbered rule here.

Tie to the article: `python3 validate.py --article <file or URL>` names any rule whose quote is no longer in the article text, and any section link that no longer leads to a section. CI runs it every day.

Kind: **check** means `validate.py` must reject a token that breaks it. **prose** means the rule is stated in `SKILL.md` / `reference.md` only, because a script can't judge it.

Outcome: what following the rule gets you. Use it to judge a prose rule in a case the quote doesn't cover.

## Groups

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| G1 | Every token is in Global, Theme or Component | "In GTC, only the first level is fixed: it's either Global, Theme, or Component." | Every token has a home, so people and agents look in one of three groups instead of one flat list | [Token groups] | check |
| G2 | Group is the first level and the only mandatory one | "Group: always the first level" / "In GTC, only the first level is fixed" | The first word tells you how far a change goes: across the system, per theme, or per component | [Taxonomy rules], [Token groups] | check |

## Level order

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| L1 | Fixed order: Group, Element, Classifier, Identifier, State; skip unused levels, never reorder | "The other levels keep a fixed order but appear only when the token needs them." | You could write the next token name without looking it up | [Token groups], [Taxonomy rules] | prose: the first level (G2) and the last (L2) are checked; a script can't tell an Element from a Classifier or Identifier |
| L2 | State is always last; nothing follows it | "State: the interaction or condition the value applies to, always last (e.g., default, hover, active, disabled)." | `theme.button.hover` is enough to write `theme.button.disabled` | [Taxonomy rules] | check |
| L3 | Classifier comes only after Group or Element | "Classifier … Can be used only after the Group or Element levels." | A variant like `primary` always reads as a variant of the level before it | [Taxonomy rules] | prose |
| L4 | Add a level only when needed to remove ambiguity | "Each level narrows the one before it, and the name stops as soon as it's clear." | Names stay short where they can be and specific where they need to be | [Taxonomy rules] | prose |
| L5 | Name by design role, never by screen, feature or layout (tokens and modes) | "Name tokens and modes by design role, never by screen, feature, or layout specification." Don't: badge-color, ios-typography, sidebar-text, login-spacing, card-badge; modes phone, tablet, expanded, marketing, dashboard | People and agents find the token they need instead of adding a near-duplicate for each screen | [Taxonomy rules] | check: an Element ending in a type word, and the layout modes. prose: any other context name, judged by the `:audit` rule pass |
| L6 | Theme and Component names take at most five levels; Global has no cap | "the State itself in a full five-level name (hover in theme.button.primary.base.hover)" + L1's five slots, each used once | A button hover color takes four levels (`theme.button.primary.hover`), not a seven-level chain | [Taxonomy rules] | check |
| L7 | A name says why the token exists before where it is used | "A token's name must always reflect why a token exists before where it's used, encoding the full path down to its value." | A reviewer reads the group, the element and the value type straight off the name | [Taxonomy rules] | prose |

## Global

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| GL1 | The token type fills the Element slot in Global | "Holds every token type, sorted into eight folders: color, typography, size-unit, radius, border, effects, motion, and z-index." / "global is the Group, color is the Element" | Every primitive type has a predictable place, so a person or an agent goes straight to it | [Token groups], [Naming convention] | check |
| GL2 | Types are DTCG types; none are invented | "Every token type in GTC maps to a type from Design Tokens Community Group (DTCG) format." | Design tools and codebases all read the same types | [Token types] | check |
| GL3 | Default types: size-unit, color, opacity, font-family, font-size, line-height, font-weight, letter-spacing, radius, border, shadow, blur, motion, z-index | "The GTC model recognizes the following token types by default" | A new set starts from the same types the template ships | [Token types] | prose: the template ships them; "by default" is not a closed list |
| GL4 | Leave out types the product doesn't use | repo rule | The set holds only the types the product uses, so there is less to maintain | this file | prose |
| GL5 | Raw values live only in Global | "Global tokens (also known as primitives) hold every raw value in the system" / "the underlying value lives in a single place" | Change a value once, and every token that aliases it updates too | [Global tokens], [What are design tokens] | check |
| GL6 | Last level is the value for sizes, weights, durations; a role or step for colors, shadows, z-index | "The last part of a Global token must name the value itself or its step on a scale." / "In tokens for sizes, weights, durations, and everything numerical, the last part of the name must match the value" Don't: global.size-unit.small, global.color.indigo, global.color.white | `global.size-unit.12` is always 12px, `global.color.base.0` always the lightest neutral | [Global tokens] | check |
| GL7 | Global modes: brand or platform (ios, android) | "Global: brand and platform modes (iOS, Android)." | A switch in Global mode flows into the existing modes in Theme and Component | [Token modes] | check |
| GL8 | Components never read Global directly | "They're never applied to components directly, but serve as a pool of values for Theme and Component tokens." | A Global change reaches a component only through the token it reads, so every change goes exactly as far as it needs to | [Global tokens] | prose |
| GL9 | Screens and one-off layouts get no tokens; sizes from Global, colors from Theme | "These objects get no tokens of their own, so they can take sizes straight from Global tokens and colors from Theme tokens." | The token set grows with components, not with pages | [Global tokens] | prose |
| GL10 | Code reads a Theme or Component token, never a hex copied from one; a value kept as written is marked deliberate | "People and agents use tokens in place of hardcoded values like hex colors (#FFFFFF) and font sizes (16px) to style the interface" / repo rule: a component or a screen reads a Theme or Component token, and a value that must stay as written, e.g., a partner's logo color or a chart series, is marked as deliberate in the code | Every color follows the next change; a hand-written copy keeps the old value in every theme and brand | [Article] | prose: a token tree can't show what code writes; `drift.py` lists a hand-written copy of a changed token's colour and skips a line marked `drift-ok` |

## Theme

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| T1 | Theme aliases only Global, never Component | "Theme tokens hold their names across every mode, with each name pointing at a different Global value" / repo rule: never at a Component token | Color decisions flow one way: from Global, through Theme, into the component | [Theme tokens] | check |
| T2 | One name across all modes; each mode points at a different Global token | "Theme tokens hold their names across every mode, with each name pointing at a different Global value" | Switch the mode and the element restyles, with no edits to the component | [Theme tokens] | prose: one name per token holds by construction; two modes may share a Global token when the looks agree |
| T3 | Theme groups tokens by element | "The Theme group sets how UI elements such as surfaces, icons, text, borders, and component states look in each mode" | A button's colors sit together in `theme.button` | [Theme tokens] | prose |
| T4 | Theme modes are color modes (light, dark, high-contrast) | "Theme: color modes (light, dark, high-contrast)." | A color scheme switch restyles the UI while every token name stays the same | [Token modes] | check |
| T5 | A background reads a `surface` token, text color `text`, borders and outlines `border`, icon fill and stroke `icon` | repo rule | Each CSS property has one place to look for its token | this file | prose: `drift.py --fix` picks the token for a place by this table |

## Component

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| C1 | Component tokens never hold colors | "Component tokens point at the Global group, but only for structural values such as size-unit, radius, border, font-size, etc." | A component's colors change with product modes, because they are Theme tokens | [Component tokens] | check |
| C2 | Component tokens alias Global for structure (radius, size, motion, typography) | "Component tokens point at the Global group, but only for structural values such as size-unit, radius, border, font-size, etc." | Component sizes stay on the Global scale, so one Global change reaches every component that uses it | [Component tokens] | check |
| C3 | Exception: a value that changes with visual mode may route through Theme | "a token that changes with visual mode can route through Theme first" | A structural value like font-weight can follow the color scheme without a second Component token | [Component tokens] | check (allowed, not rejected) |
| C4 | One sub-folder per component (a Component name has at least three levels) | "Each component gets its own folder inside the Component group" | A component's structural tokens sit in one place | [Component tokens] | check |
| C5 | Component modes are size modes | "Component: size variants (small, medium, large)." | Resizing a component means selecting a different mode | [Token modes] | check |
| C6 | Code reads a Component token for a structural value, never a length copied from one; a value kept as written is marked deliberate | "Component tokens point at the Global group, but only for structural values such as size-unit, radius, border, font-size, etc." / "People and agents use tokens in place of hardcoded values like hex colors (#FFFFFF) and font sizes (16px) to style the interface" / repo rule: a value that must stay as written is marked as deliberate in the code | Every radius, font size and spacing follows the next change; a hand-written copy keeps the old value in every size, brand and theme | [Component tokens], [Article] | prose: a token tree can't show what code writes; `drift.py` lists a hand-written copy of a changed radius, font-size, line-height, padding or gap token; `--fix` writes `var()` of the token only where the element or rule it sits on is that token's own component, outside stylesheets and shorthands with several values, and lists every other copy, since 8px is common; it skips a line marked `drift-ok` |

## Modes

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| M1 | Modes switch per page or per component, and combine | "Each token group owns its own mode axis" / "Because each axis lives in its own group, token names never change with context." / repo rule: a mode switches for the whole page or for a single component, and modes combine: a button can be small and belong to a sub-brand at the same time | One button can be small and sub-branded at once, with no extra tokens | [Token modes] | check: a combined mode (`ocean-dark`). prose: switching per page or per component |

## Format

| # | Rule | Quote | Outcome | Section | Kind |
|---|---|---|---|---|---|
| F1 | DTCG JSON (Format Module 2025.10) for tools, CSS variables for code | repo rule: token files follow the DTCG Format Module 2025.10 | Tools that work with DTCG also read a GTC set | reference.md | check |
| F2 | Figma collections map to the GTC groups, Figma modes to GTC modes | repo rule (a collection per Global subgroup or per component sits inside one group and holds) | A light/dark theme or a small/medium size is one variable with two values | this file | prose |

## Interpretations

How `validate.py` reads a rule where the article gives examples, not a closed list. Each is a reading of the rule named, never a rule of its own.

| Reads | What the skill does |
|---|---|
| L2 | States are `default`, `hover`, `active`, `disabled` (the article's list) plus `focus` and `pressed` |
| L5 | Layout modes are the article's `phone`, `tablet`, `expanded`, `marketing`, `dashboard` plus `mobile` and `desktop`; an Element is context-named when its last word is a type word (`text`, `color`, `spacing` …) |
| GL6 | Value-named scales: size-unit, radius, border, font-size, line-height, letter-spacing, font-weight, opacity, duration (opacity, line-height and letter-spacing are sizes or amounts named by value); `radius.full` is a role, not a value name; a hue word or a hex as the last colour level is a value name; effects keys (`shadow.1`, `blur.1`) are elevation steps, not values |
| GL5 | One key holds one value: two files that set one key to different values are rejected, because one value would be lost |
| GL7 | `ios` and `android` are platforms; any other Global mode that is not a theme, size or layout mode is a brand. One Global token holds brand values or platform values, never both |
| M1 | Modes combine as separate switches, so one mode named for two (`ocean-dark`) is rejected |
| F1 | `$value` mirrors the default mode (`light` / `medium`), so a tool that ignores modes reads the default; alias integrity (no dangling reference, no cycle); an sRGB `hex` must equal its `components`, and `components` wins (DTCG: `hex` is a fallback) |

A check in `validate.py` that reads no rule here is deleted, not kept. An empty root is an input error, not a rule check.

[Article]: https://buninux.com/design-tokens
[Component tokens]: https://buninux.com/design-tokens#component-tokens
[Global tokens]: https://buninux.com/design-tokens#global-tokens
[Naming convention]: https://buninux.com/design-tokens#naming-convention
[Taxonomy rules]: https://buninux.com/design-tokens#taxonomy-rules
[Theme tokens]: https://buninux.com/design-tokens#theme-tokens
[Token groups]: https://buninux.com/design-tokens#groups
[Token modes]: https://buninux.com/design-tokens#modes
[Token types]: https://buninux.com/design-tokens#types
[What are design tokens]: https://buninux.com/design-tokens#what-are-design-tokens
