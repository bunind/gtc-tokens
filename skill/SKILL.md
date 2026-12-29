---
name: gtc-tokens
description: Audit, create, sync, import, or bootstrap GTC (Global/Theme/Component) design tokens, as a JSON token tree or as GTC lite (one hand-edited tokens.css). Use when the user types /gtc-tokens (with :audit, :create, :new, :sync, :import, or :css), asks to review design tokens, mentions the GTC model or token taxonomy, wants a new token set from the GTC starter template, or wants tokens extracted from an existing Tailwind/shadcn codebase.
---

# GTC Tokens

Operate design token sets built on the GTC model. The rulebook is `reference.md` in this skill folder — **read it before doing anything**. `rules.md`, also in this folder, is the full rule set, numbered, each with its outcome. Work from these local files only; never fetch rules from the web. For the explanation behind a rule, point the user to https://buninux.com/design-tokens. A rule quotes the article or is marked `repo rule`; both count the same. Checking the skill against the article means checking those rules only — a gap must break a numbered rule. `python3 validate.py --selftest` fails when a `check` rule has no test, and `python3 validate.py --article` fails when a rule's quote or section link is no longer in the article.

## Startup (every invocation)

1. Read `reference.md`.
2. Locate the **token root**: a folder containing `global/` + `theme/` + `component/`, or a single `tokens.json` / `*.tokens.json`. Search the cwd, then ask the user if nothing is found. `:new` skips this — it creates the root. A folder with no JSON tree whose `tokens.css` starts with `/* GTC lite. This file is the source` is a **lite root**: follow "GTC lite" below for every command.
3. Route on the command word. Accept it in any form the user types — normalize by lowercasing and stripping a leading `:` or `/gtc-tokens` prefix, then match the bare word `audit` / `create` / `new` / `sync` / `import` / `css`. All of these route to `:sync`: `/gtc-tokens:sync`, `/gtc-tokens :sync`, `/gtc-tokens sync`, and a bare arg of `sync` or `:sync`. No command word, or an unrecognized one → show the menu.

**Output convention:** every data set shown to the user — audit findings, sync diffs, mapping proposals, created-token lists, bootstrap trees — is rendered as vertical records, never wide multi-column tables (they wrap unreadably in narrow terminals). One record per token/finding, one `label: value` line per field. Separate records with a single blank line — no divider lines. Fence as ` ```yaml ` so the field labels (`token:`, `value:`, `modes:`) get the highlighter's key color, and keep the `{}` braces on alias values so they read as real token references:

```yaml
  token: theme.card.border
  value: {global.color.base.2}
  modes: light {global.color.base.2} / dark {global.color.base.8}

  token: component.card.radius
  value: {global.radius.8}
  modes: small {global.radius.4} / medium {global.radius.8} / large {global.radius.12}
```

Short two-column summaries (check → result) may stay tabular. Prose is for verdicts and questions only. No filler section headers or preamble lines ("Mechanical + rule pass results:", "Findings:", "Audit done.") — lead with the verdict, then the records.

## Menu (bare `/gtc-tokens`)

Present via AskUserQuestion — one question, "GTC Tokens — what do you want to do? (Other → ask a question about the GTC model/skill)", four options. A free-text "Other" answer is treated as a question about the GTC model or this skill: answer it from reference.md, then re-offer the menu.

| Option              | Routes to | Description                                 |
|---------------------|-----------|---------------------------------------------|
| `Audit`             | `:audit`  | Review the token set against the GTC model  |
| `Create`            | `:create` | Add tokens or components                    |
| `Sync`              | `:sync`   | Sync tokens with another .json file         |
| `New from template` | `:new`    | Start new GTC project from template         |
| `Import from code`  | `:import` | Extract tokens from a Tailwind v4 codebase  |

Six commands, four option slots: order by context and drop the least relevant — token root found → `:audit` first, drop `:new`; no token root → `:new` first, drop `:audit`. `:css` is never a menu option (every command that writes tokens already rewrites `tokens.css`); a free-text "Other" answer naming `:css` or a dropped command routes to it. Run the chosen command's procedure.

## :audit — read-only review

1. Mechanical pass: `python3 <skill-dir>/validate.py <token-root>` (its checks are listed in reference.md, "Alias direction").
2. Rule pass — check every token against reference.md rules the validator can't see. Report each under its short rule name (use these exact labels in the output):
   - `name order` — starts with a Group; level order `Group → Element → Classifier → Identifier → State`. In a Figma variable export the collection name carries the Group and variable paths start at Element (`avatar/size` under a `component` collection) — that is compliant, never a missing-Group finding.
   - `separators` — dots separate levels, hyphens only join words inside one level (`size-unit` ✓, `surface-page` ✗).
   - `classifier use` — only after Group/Element; on variant-specific appearance tokens; absent on structural tokens the variants share and on single-variant components. A structural value that differs per variant takes it (`component.button.icon-only.size`).
   - `theme routing` — structural values alias Global directly, and route through Theme only when they switch on a theme mode.
   - `role-based names` — design role, never screen/feature (`sidebar-text`, `login-spacing` → flag). An Element joining two elements (`card-badge`) → flag; the part is a level under its owner (`card.badge`). A component whose own name is two words (`alert-dialog`) is one Element, not a finding.
   - `value-named global` — a Global last level is the value (`size-unit.12`, `font-weight.700`, `duration.200`), a step in order (`base.0`, `shadow.1`) or a role (`brand`, `z-index.modal`), never the value's name (`size-unit.small`, `color.white`, `color.indigo`). Only what can't be named by its value — a colour, a shadow or blur (an elevation step), an easing curve, a stacking layer — takes a step or role. The validator catches hue words, hex and named keys on measurable scales; flag rarer colour words (`salmon`) here.
   - `component reads global` — a component (a code class or a Figma layer) bound straight to a Global variable with no Component token between (`paragraphSpacing → {global.size-unit.12}`), even when the value is the same in every size mode. Fix: add `component.<x>.<property>` aliasing that step and bind to it. Rank it last, with style. Not a finding: `font-family` (set once on the page and inherited), and a screen or composition, whose structure reads Global by rule. A Component *token* aliasing Global is the default flow, never this finding.

   **Not rule breakers — never report:**
   - A value or key missing from the reference.md starter scales (`size-unit` lacking `14`, `font-size` below `12`, a hex not on a listed ramp step, an opacity between listed stops). Those scales are the *template's* defaults, not a closed set — every project extends them freely, and a project's own scale is the audit baseline. The only scale rule that audits is factual keys (key mirrors value); the validator covers it.
   - A mode word in a token path (`theme.surface.dark.page`). A mode name is a legitimate Classifier/Identifier for the level it precedes — never flag it, don't second-guess whether it "names a context".
   - An Identifier naming a look (`base`, `dark`, `green` in `green.3`) rather than a semantic role — as a level before the last only; a last level naming the value is `value-named global`. Suggesting a semantic rename (`success`, `offline`) is allowed only as an optional note, never as an issue in the count.
   - A component with no `font-family` token — the typeface is set once on the page from `global.typography.font-family.*` and inherited; absence of `component.<x>.font-family` is correct, not a gap.
   - A Figma variant-switcher variable — a STRING variable whose per-mode values are variant names driving a nested instance (`badge/item/size`: `XSmall → "XSmall"`). A Figma-only mechanism, excluded from DTCG export — never a raw-value violation. Mention it at most as a Figma-awareness note, outside the issue count.
3. Report findings ranked: breaks resolution → breaks the model → breaks the taxonomy → style. Each finding: token, file, rule, suggested fix. Count issues as `issues`; a rule's scope over mode-carrying tokens is `mode tokens`. **Do not edit** — offer to fix on request.

## :create — add tokens / components

**Input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — ask for the folder path: "Enter the path to the token set folder." Show the tip: `Tip: folder path, e.g. ~/Projects/my-app/tokens`. Wait for the path; verify it exists and contains token JSON (`global/`+`theme/`+`component/`, or `*.tokens.json` / `tokens.json`) or is a lite root (the marker line in `tokens.css` — then follow `:create` under "GTC lite"); if neither, say what's missing and re-ask.
- Step 2 — ask the intent: "What do you want to do?" (e.g. `add a card component`, `add a danger button variant`, `add a size-unit step`).

`:create` covers add, delete, and move/rename of tokens and components — all three are edits under this command.

1. Parse intent from step 2: new primitive, theme look, variant, or component — or delete / move an existing one.
2. Pick the group by *what the value varies by* (reference.md "Where does it go?"): fixed raw → global; theme mode or semantic look → theme; size or per-component structure → component.
3. Follow the reference.md recipes (Working the tokens): new component = copy the `component/button/` shape, rename the key, repoint structural aliases per size mode, add `theme/<name>/` only if it needs its own look; variant = theme token aliasing a hue ramp; primitive = extend the factual scale (key = value).
4. Name by the taxonomy: minimum levels; Classifier only if multi-variant; State last.
5. Never write a raw value in theme/component — if no fitting global primitive exists, add the primitive first and say so. Write a colour as `"#rrggbb"`; `migrate.py` fills in `components`.
6. Finish each intent before starting the next: run `migrate.py` and the validator, rewrite `tokens.css` (`:css`), then show the unified success confirmation — same shape for every `:create` action (created, deleted, moved), no emoji. One line stating the action and count, then a yaml record per affected token:

```yaml
  created: card (6 tokens)

  token: component.card.radius
  value: {global.radius.8}
  modes: small / medium / large
```

Use the matching verb per action — `created` / `deleted` / `moved` — and for a move show `from:` and `to:` paths. If the validator fails, show its error instead of the success message.

A new brand: copy `global/color/brand.ocean.json` to `global/color/brand.<name>.json` and rename the mode key; give it a value on **every** Global step the Theme aliases for the look that changes, in every theme mode — list them first (`grep` the Theme for `{global.color.brand.`), e.g. light aliases `brand.3` and dark aliases `brand.2`, so ocean needs both. A step left out keeps the default brand in that mode; say which steps you set and which you left.

## :new — bootstrap a project

1. Ask the user for the target folder; create it if missing. Ask which package via `AskUserQuestion`: `Full` (JSON token tree, built into `tokens.css`; what Figma sync, `:sync` and `:import` need) or `Lite` (one hand-edited `tokens.css`, no build). `Lite` → "GTC lite" below; the steps here are the full package.
2. If it already contains `global/`, `theme/`, or `component/` — stop and report. Never overwrite an existing token set.
3. Copy `<skill-dir>/template/` contents into it, plus `<skill-dir>/migrate.py`, `<skill-dir>/validate.py`, `<skill-dir>/css.py`, `<skill-dir>/drift.py` and `<skill-dir>/reference.md` (rename to `REFERENCE.md`). `drift.py` is the override check (see GTC lite below); it stands beside the `tokens.css` that `css.py` writes, so move it when `tokens.css` is written elsewhere. The template's own `README.md` is the short how-to; it sends agents to `REFERENCE.md` before adding or renaming a token.
4. Run `python3 migrate.py . && python3 validate.py && python3 css.py` in the new root (writes `tokens.css`); report the token count, the tree and the CSS path. Commit `tokens.css`: after a later colour change, the rebuild (`css.py`) runs `drift.py --fix`, which compares it with the committed one and edits code (see `:css`).

## GTC lite — one hand-edited tokens.css

The same model, names and selectors as the full package, kept in one file. `tokens.css` is the source: there is no JSON tree and nothing is generated. `lite.py` reads the file back into a token tree and runs `validate.py`'s checks on it, so every rule in `reference.md` applies unchanged.

Which package a root is comes from what is on disk, never from its size: a JSON tree (`global/` + `theme/` + `component/`, or `tokens.json`) is a full root, and a `tokens.css` there is generated. No tree and the marker line is a lite root. A tree **and** the marker line: the full package wins — say the move to JSON is half done and that `css.py` must rewrite `tokens.css`; change nothing until the user confirms.

- `:new` → `python3 <skill-dir>/lite.py --new <dir>`. Writes `tokens.css` and copies `drift.py` beside it (see the override check below). The tokens are every Theme and Component token of the template, the Global steps they point at, each colour ramp whole. A token type the product does not use stays out until a token needs it. Then run the check below; report the token count and the path.
- `:audit` → mechanical pass is `python3 <skill-dir>/lite.py <root>`; the rule pass is unchanged. A CSS name cannot tell a dot from a hyphen, so `lite.py` reads a hyphen as a level break unless the level is one the template uses (`size-unit`, `font-size`, `spacing-gap`) or a component named in a size block. A `more than 5 levels` finding on a name with a two-word level is that limit, not a rule break: say so.
- `:create` → edit `tokens.css` by hand, following its header and the same recipes: a raw value goes in `:root` as a Global step; a Theme or Component token goes in the defaults block (`:root, [data-brand], [data-theme="light"]`) as a `var()` to a Global step, and once more in each theme or size block where it differs; a brand is a `[data-brand="<name>"]` block of Global steps; a platform is a `[data-platform="ios"], .ios` block of Global values, and the defaults and theme selectors then name it too (`lite.py` prints the exact selector). Keep the selectors exactly as written. No `migrate.py`, no `css.py`. Finish with `lite.py <root>` and the same confirmation.
- Override check → `python3 drift.py [folder ...]` in the root, after any change to a colour value. A colour written by hand in the code that repeats a token's value does not follow the token. The script compares `tokens.css` with the last committed one (`--old <git ref | file>` for another), takes every token that holds another colour now in any brand or theme and every Theme or Component token the change adds, and lists by file and line each place that writes one of that token's colours as hex, `rgb()`, `hsl()` or `oklch()`. Exit 1 while a place is listed, 2 when it had nothing to compare or search, 3 when only shared colours (below) or files of a type it does not read are left. It keeps no file of its own and edits nothing without `--fix`. `--fix` writes `var()` of the token over a listed colour where the property it sits under leaves one token to choose (background: a `surface` token, color: `text`, border and outline: `border`, fill and stroke: `icon`; tokens that hold the same colours in every brand and theme count as one). It edits markup and component files, never a stylesheet or an `.svg`, and only where the value ends up in CSS (a style or class attribute, a `<style>` block, a CSS template, an object declared as styles). A chart's settings, stored data, a comment, a test, an e-mail and a React Native file are listed and marked instead. Files of other types (`.json`, `.md`, `.php`, `.erb` and the like) that hold a changed colour are named, never written. In a full root `css.py` runs `drift.py --fix` after each rebuild. Lengths too (rules.md C6): a radius, font-size, line-height, padding or gap token whose value changed has its old value listed under the properties its name is for (an axis token such as `padding-x` only under its longhand: `padding-inline`, `px-[…]`). Lengths do not change the exit code. `--fix` writes `var()` of a Component length token only where the element or rule it sits on is that token's component (its tag, class or `data-component`), never in a stylesheet or inside a shorthand with several values; every other copy is listed only. Show the list; the user decides which places stand for the token. Size, width and height tokens are not looked for: a rendered height is usually the token plus padding.
  - Fix a listed place by writing `var()` of the Theme or Component token named on its line. Delete the value only where a rule that reads the token already styles the element. Never write the new colour or a Global step there.
  - A colour that an unchanged Theme or Component token also holds (white, most often) is grouped by colour with up to 20 places each; `--all` lists every place when a group is cut. Read each before changing it: tell the user which ones you took as copies and why. Leave a place that stands for something else. Exit 3 is not a clean run and not a failure: the check is done once you have reported those colours to the user.
  - Where a listed colour may be several tokens and every copy stands for one, `python3 drift.py --as '<colour>=<token>'` (a Theme or Component token) writes `var()` of that token over each copy whose property fits its role; other colours, other properties, stylesheets and `drift-ok` lines stay. It writes nothing else unless `--fix` is given too.
  - A stylesheet rule that reads another token since the compared commit moves without its hand-written copies: no token value changed. The script lists the places that still hold the colour the rule had, by element, exit 3. The same colour on another element may still belong to the old token, so name the elements the rule styles: `python3 drift.py --as '<colour>=<new token>' --on '<element>'` (a tag, class or attribute, `--on` repeats). This changes how those elements look, unlike `--fix`: name them in your report. Copies in a stylesheet are listed, never written.
  - A value the user wants kept as written gets `drift-ok` in a comment on its line. Ask first; never add it to make the run pass.
  - Limits to state when you report a clean run: colour names, `color-mix()`, `lab()` and `lch()` are not read; a token value written as `color()` (a wide-gamut colour in a full root) is not read, and the run says how many; a colour built at run time is not found; lengths are not checked. For a moved rule: one in a `<style>` block or in a stylesheet renamed by the same change, a selector that was rewritten, `@apply` and a class swapped in markup are not seen, and without git, or with an `--old` file, moved rules are not checked at all.
- `:css` → **refuse**: on a lite root `css.py` would overwrite the source file. Say the file is already the CSS.
- `:sync`, `:import`, Figma variables → these need the JSON tree. Say so and offer the move to the full package; run it only on a yes.

**Move to the full package** (one way): `python3 <skill-dir>/lite.py --json <root>` writes the tree beside `tokens.css` in the template's layout (one file per folder, one file per brand) and checks that the tree writes the same CSS back. Show the user every token whose name holds a level split by the hyphen rule above and confirm the split (`spacing.gap` or `spacing-gap`); fix the keys in the JSON before going on. Then copy `migrate.py`, `validate.py`, `css.py`, `reference.md` (as `REFERENCE.md`) and the template's `README.md` into the root and run `python3 validate.py && python3 css.py`. `tokens.css` is generated from then on. `drift.py` stays in the root and still works: it reads the generated `tokens.css`.

## :import — extract tokens from a Tailwind v4 codebase

Extractor only: emits a DTCG tree + loss report, then hands off to `:sync` as source A. Tailwind v4 only — a v3 repo (`@tailwind base`, no `@theme`) gets "upgrade to v4 first" and stops. The script resolves `typescript` / `postcss` / `@tailwindcss/node` out of the target repo, then pnpm's `node_modules/.pnpm/node_modules`, then `--deps <dir>`; no install step.

**TypeScript 7 repos, or repos missing a dep, need `--deps`** (alias `--ts`). The class scan uses the classic compiler API, which the TS 7 native port dropped. The script detects a missing or TS 7-only dep and prints the fix; pass it on, never work around it (no `NODE_PATH`): install `typescript@6 postcss @tailwindcss/node` in a throwaway directory and run with `--deps <that dir>`, leaving the target repo's own dependencies untouched.

**Input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — "Enter the path to the repo to import from." Tip: `Tip: repo root, e.g. ~/Projects/my-app`. Verify it exists and holds a Tailwind v4 setup (a CSS file with `@import "tailwindcss"`).
- Step 2 — "Enter the path to the token root to sync into (B), or `new` to bootstrap one." `new` routes to `:new` first, then continues.

1. Run `node <skill-dir>/import/import.mjs --repo <repo> --out <tmp-dir>`. If the repo has docs/examples chrome alongside its component library, offer `--only <subdir>` (e.g. `--only components/ui`) to scope extraction. The script detects the CSS entry (or pass `--css`), detects shadcn by `--background`/`--primary` cssVars in the compiled CSS (so vars in an `@import`ed file count), and does both legs: AST class inventory with component/variant/size attribution, Tailwind compile of exactly that inventory, join, GTC routing, DTCG emit.
2. Run `python3 <skill-dir>/validate.py <tmp-dir>` — must exit 0 before anything is shown as a token set.
3. **Elements.** The report's `elements` list says how each Element was read: `component`, `part` (a level under its component: `CardTitle` in `card.tsx` → `component.card.title`), or `screen` (no tokens of its own). The kind comes from how a file is used, never from its folder: a file 2+ files import (directly or through an `index` re-export) or that forwards props to its markup (`{...props}`) is a component; the rest are screens. Show the screens and components as two lists and confirm via `AskUserQuestion`; a wrong pick is fixed by rerunning with `--ui <path,...>` or `--screen <path,...>`. A screen's structure reads Global steps (`bindings` with `screen: true`); its colours are in `screenColors` — propose a Theme role for each like `unnamedRole`, never a screen-named token.
4. **Role proposal** (non-shadcn repos only — shadcn cssVars are already roles and are bridge-inverted). The report's `unnamedRole` records are proposals from usage: confirm each via `AskUserQuestion`, never guess. Rename confirmed tokens in the emitted tree before sync.
5. **Colour scales.** Imported hues keep the codebase's own step keys (Tailwind's `slate.50 … 950`, `indigo.600`); a single named colour (`--color-brand`) comes in as one token (`global.color.brand`). When the token root's ramps use other keys (the template's `1 … 5`), list each imported hue next to the root's ramp of the same name and ask via `AskUserQuestion`: map each used step onto the root's nearest step (show both values; mapping changes the colour), or keep the imported steps as a ramp of their own — under a new name when the root already has a ramp of that name (`red-600` cannot join `red.1 … 5`). A hue the root lacks keeps its own name and keys. Never mix two key schemes inside one ramp.
6. Present the loss report from `<tmp-dir>/_import-report.json` — counts first, then records as yaml. Six categories, ranked: `unreachable` (class arrives via variable/prop — static analysis cannot see it), `off-scale` (new factual primitive minted), `raw literal` (arbitrary values like `bg-[#2563eb]`), `near-duplicate` (two primitives within ~2% — the drift finding), `unnamed role`, `unmappable`. Every record carries `file:line` or the source var. Also surface `conflicts` (same token, two values — kept/dropped) and `compoundVariants` (reported, never modeled). Then the smaller notes, when not empty: `filledModes` (a size mode the code lacks, mirrored from medium), `renamedDefault` (a token that also had children, moved to `.default`), `darkOnlyDimensions` (a size set only in dark, not tokenised), `unknownSizeKeys` (a size name the importer could not place) and `skippedSelectors` (CSS rules it could not read). A component never reads Global directly: font-weight, line-height, letter-spacing, z-index, border-style, duration and easing come in as `component.<x>.<property>`; opacity, shadow and blur (looks) as `theme.<x>.<property>`; a binding's `via` names the Global step behind it. Shadows and blurs become elevation steps low → high (`shadow-xs`, `shadow-sm` → `global.effects.shadow.1`, `.2`); easing keeps the codebase's own curve name (`global.motion.easing.ease-in`); font-weight, duration and line-height keys are the value (`font-weight.600`, `duration.150`, `line-height.1-5`). A size key off the scale is a variant level (shadcn's `icon` → `component.button.icon-only.size`; `icon` stays free for the glyph part). A structural value with a dark variant is routed through Theme (`routedThroughTheme`: `component.x.p` → `theme.x.p` [light / dark] → Global); one that cannot be (a sized token, no light value) stays in `darkOnlyDimensions`. An arbitrary value (`shadow-[…]`) stays a `value` on its binding and a `raw literal` record. State what did not come through and why — a confident wrong token set is worse than a short one.
7. Hand off to `:sync` with A = the emitted tree, B = the token root from step 2. `:sync` owns the diff, confirmation, write, and final validator run.

## :sync — reconcile two token sources

A = the source (incoming tokens — another `.json`, or a `/tokens-sync` DTCG export); B = the set to sync/diff against, and the one written to (token root). Direction is always A → B unless the user says otherwise.

**Path input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — ask for folder A (source): "Enter the path to the source folder holding the incoming tokens (.json) (A)." Show the tip: `Tip: folder path, e.g. ~/Projects/my-app/tokens`
- Step 2 — ask for folder B (set to sync against): "Enter the path to the folder holding the token set to sync/diff against (B)." Same tip format.
- Each step: wait for the user's path, verify it exists and contains token JSON (`global/`+`theme/`+`component/`, or `*.tokens.json` / `tokens.json`); if not, say what's missing and re-ask. Known candidates on disk may be listed as a convenience, but the user types the path.
- From `:import`: A and B are already set (the emitted tree and the root from its step 2) — skip both steps.

1. Load both; flatten to `name → {$type, $value, modes}` (deep-merge folder trees the way validate.py does). Values are DTCG 2025.10 shapes and modes sit under `$extensions["com.buninux.mode"]`; a side still in the draft string notation (`"16px"`, `"#fff"`, `$extensions.mode`) is rewritten first with `python3 <skill-dir>/migrate.py <folder>` — say so before running it on the user's files, it edits them in place. Detect B's shape rather than assuming — a /tokens-sync export is a DTCG tree and may or may not carry `$extensions.mode`.
2. Diff: added / removed / value-changed / mode-changed / type-changed. If there are zero deltas — whether A and B are the same path, or two different paths whose flattened tokens are identical — stop here and show the unified message `Token files are identical! Congrats` (nothing to sync, no confirmation, no validator run).
3. Map incoming names that don't fit GTC into the taxonomy (Figma collection paths → `global.color.*` etc.); list unmappable names instead of guessing. **Match on `$type` + design role, never on raw value alone** — equal values across types (`font-size 12` vs `radius.12`, `letter-spacing 0` vs `opacity.0`) are coincidences, not mappings. **Shape clash:** A holds a token where B holds a group of the same name, or the reverse (an imported `global.color.brand` against B's `brand.1 … 5` ramp) — never overwrite either side; propose a name for the incoming value (B's step when the value matches one, else a new name) and confirm it.
4. Present the diff grouped by change type; wait for confirmation. When `drift.py` stands beside `tokens.css`, say that the rebuild in step 6 runs `drift.py --fix` on the code (see `:css`). Never silently delete tokens that exist only in B — list them and let the user decide.
5. Apply confirmed changes to B, preserving B's file layout (one file per folder stays one file per folder).
6. Finish: run the validator, rewrite `tokens.css` (`:css`); report applied / skipped counts.

## :css — write tokens.css

`python3 <skill-dir>/css.py <token-root> [out.css]` (default `<token-root>/tokens.css`). Every token becomes a CSS variable named by its path (`theme.button.surface` → `--theme-button-surface`), aliases become `var()`. Defaults go in `:root` (Theme and Component defaults are declared again on every `[data-brand]` element); a brand mode on Global → `[data-brand="<brand>"]`; a platform mode on Global (`ios`, `android`) → `[data-platform="ios"], .ios`; a theme mode → `[data-theme="dark"], .dark`; a size mode → `[data-component="<component>"][data-size="<size>"]`. Never run it on a lite root (see "GTC lite"): there the file is the source. When `drift.py` stands beside the output, `css.py` then runs `drift.py --fix`: it rewrites hand-written copies of a changed token's colour in markup and component files to `var()` of the token (never a stylesheet or an `.svg`, and only where `var()` works). It warns about a brand that sets some of its steps and not all that Theme or Component reads. Every command that rewrites `tokens.css` (`:create`, `:sync`, `:new`) does this — say so before the rebuild. Report the path, any warning it prints, and every file `drift.py` changed. Tell the user how to switch: every mode works on the page root or on one element — `data-theme` / `class="dark"`, `data-brand`, `data-platform` / `class="ios"`, and `data-component` + `data-size` on the component's own element.
