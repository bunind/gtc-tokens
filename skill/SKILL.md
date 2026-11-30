---
name: gtc-tokens
description: Audit, create, sync, import, or bootstrap GTC (Global/Theme/Component) design tokens. Use when the user types /gtc-tokens (with :audit, :create, :new, :sync, or :import), asks to review design tokens, mentions the GTC model or token taxonomy, wants a new token set from the GTC starter template, or wants tokens extracted from an existing Tailwind/shadcn codebase.
---

# GTC Tokens

Operate design token sets built on the GTC model. The rulebook is `reference.md` in this skill folder — **read it before doing anything**. The canonical spec is https://buninux.com/design-tokens; consult it only if reference.md is ambiguous.

## Startup (every invocation)

1. Read `reference.md`.
2. Locate the **token root**: a folder containing `global/` + `theme/` + `component/`, or a single `tokens.json` / `*.tokens.json`. Search the cwd, then ask the user if nothing is found. `:new` skips this — it creates the root.
3. Route on the command word. Accept it in any form the user types — normalize by lowercasing and stripping a leading `:` or `/gtc-tokens` prefix, then match the bare word `audit` / `create` / `new` / `sync` / `import`. All of these route to `:sync`: `/gtc-tokens:sync`, `/gtc-tokens :sync`, `/gtc-tokens sync`, and a bare arg of `sync` or `:sync`. No command word, or an unrecognized one → show the menu.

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

Five commands, four option slots: order by context and drop the least relevant — token root found → `:audit` first, drop `:new`; no token root → `:new` first, drop `:audit`. A free-text "Other" answer naming a dropped command routes to it. Run the chosen command's procedure.

## :audit — read-only review

1. Mechanical pass: `python3 <skill-dir>/validate.py <token-root>` — dangling refs, global-aliases-out, raw values in theme/component, cycles, color tokens in component, non-factual scale keys, mixed theme/size modes, `$value` not mirroring the default mode.
2. Rule pass — check every token against reference.md rules the validator can't see. Report each under its short rule name (use these exact labels in the output):
   - `name order` — starts with a Group; level order `Group → Element → Classifier → Identifier → State`. In a Figma variable export the collection name carries the Group and variable paths start at Element (`avatar/size` under a `component` collection) — that is compliant, never a missing-Group finding.
   - `separators` — dots separate levels, hyphens only join words inside one level (`size-unit` ✓, `surface-page` ✗).
   - `classifier use` — only after Group/Element; on variant-specific appearance tokens; absent on structural tokens and single-variant components.
   - `theme routing` — structural values alias Global directly, and route through Theme only when they switch on a theme mode.
   - `role-based names` — design role, never screen/feature (`sidebar-text`, `login-spacing` → flag).

   **Not rule breakers — never report:**
   - A value or key missing from the reference.md starter scales (`size-unit` lacking `14`, `font-size` below `12`, a hex not on a listed ramp step, an opacity between listed stops). Those scales are the *template's* defaults, not a closed set — every project extends them freely, and a project's own scale is the audit baseline. The only scale rule that audits is factual keys (key mirrors value); the validator covers it.
   - A mode word in a token path (`theme.surface.dark.page`). A mode name is a legitimate Classifier/Identifier for the level it precedes — never flag it, don't second-guess whether it "names a context".
   - An Identifier naming a look (`base`, `dark`, `green`) rather than a semantic role. Suggesting a semantic rename (`success`, `offline`) is allowed only as an optional note, never as an issue in the count.
   - A component with no `font-family` token — the typeface is set once on the page from `global.typography.font-family.*` and inherited; absence of `component.<x>.font-family` is correct, not a gap.
   - A Figma variant-switcher variable — a STRING variable whose per-mode values are variant names driving a nested instance (`badge/item/size`: `XSmall → "XSmall"`). A Figma-only mechanism, excluded from DTCG export — never a raw-value violation. Mention it at most as a Figma-awareness note, outside the issue count.
   - Semantic/role keys on a text-value scale (`font-size/body`, `font-size/large`). Role keys are a legitimate key scheme for typographic scales — text values are semantic. Never report as non-factual keys, not even as a note.
   - A component property bound straight to a global primitive when its value is constant across size modes (e.g. `paragraphSpacing → {global.size-unit.12}`). Not reported by `:audit`, regardless of whether sibling tokens route through a component token. In a screen (a composition) it is the rule: structure reads Global. `:import` and `gtc.py` never generate a direct Global binding inside a component.
3. Agent-tooling pass (outside the issue count, as notes): the root has no `TOKENS.md` / `gtc.py` (offer `:new`-style install), or its `validate.py` / `gtc.py` differ from `<skill-dir>/` (`cmp`) — a locally loosened validator is how agents passed checks they should have failed.
4. Report findings ranked: breaks resolution → breaks the model → breaks the taxonomy → style. Each finding: token, file, rule, suggested fix. Count issues as `issues`; a rule's scope over mode-carrying tokens is `mode tokens`. **Do not edit** — offer to fix on request.

## :create — add tokens / components

**Input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — ask for the folder path: "Enter the path to the token set folder." Show the tip: `Tip: folder path, e.g. ~/Projects/my-app/tokens`. Wait for the path; verify it exists and contains token JSON (`global/`+`theme/`+`component/`, or `*.tokens.json` / `tokens.json`); if not, say what's missing and re-ask.
- Step 2 — ask the intent: "What do you want to do?" (e.g. `add a card component`, `add a danger button variant`, `add a size-unit step`).

`:create` covers add, delete, and move/rename of tokens and components — all three are edits under this command.

1. Parse intent from step 2: new primitive, theme look, variant, or component — or delete / move an existing one.
2. Pick the group by *what the value varies by* (reference.md "Where does it go?"): fixed raw → global; theme mode or semantic look → theme; size or per-component structure → component.
3. Follow the reference.md recipes (Working the tokens): new component = copy the `component/button/` shape, rename the key, repoint structural aliases per size mode, add `theme/<name>/` only if it needs its own look; variant = theme token aliasing a hue ramp; primitive = extend the factual scale (key = value).
4. Name by the taxonomy: minimum levels; Classifier only if multi-variant; State last.
5. Never write a raw value in theme/component — if no fitting global primitive exists, add the primitive first and say so.
6. When the root holds `gtc.py`, write through it: `python3 <root>/gtc.py set <path>[@mode] <value> ...` creates or changes tokens, validates, undoes on failure, refreshes `TOKENS.md` and runs the project build in one call; `gtc.py rm <path>` deletes (refused while anything uses it). A raw value on a theme or component token is accepted: `set` creates or reuses the global step and prints a receipt (old value, new value, uses), which replaces a grep to confirm. The receipt also lists theme roles that held the old value and did not move; set those too when the request covers what they style. Without `@mode`, `set` writes the default mode and the size modes that held the same value; `@mode` writes that mode only. `gtc.py find <words>` lists matching tokens with values, uses and other roles at the same value; run it before a change that may span several roles (`theme.border.default` and `theme.input.border`). When `find` lists no token for the style, stop searching: one variant, state or screen is styled in the component's file; change it there with a role's class or `var(--theme-...)`, not a raw value, or `set` a new theme role and use the variable the receipt prints. A whole scale moves with `gtc.py repoint global.radius.10 6px global.radius.8 4px`: every token aliasing the first step aliases the second. A brand is a mode of a global token (`set global.color.brand.3@ocean '#0e7490'`); a brand or combined mode on a theme/component token is refused. When `set` reports inline `style=""` overrides that still hold the old value, or after a CSS edit, `gtc.py sweep` deletes them (CSS is never touched). No `gtc.py` → edit JSON by hand and offer to install it (copy `<skill-dir>/gtc.py`, run `gtc.py init`).
7. Finish: run the validator, then show the unified success confirmation — same shape for every `:create` action (created, deleted, moved), no emoji. One line stating the action and count, then a yaml record per affected token:

```yaml
  created: card (6 tokens)

  token: component.card.radius
  value: {global.radius.8}
  modes: small / medium / large
```

Use the matching verb per action — `created` / `deleted` / `moved` — and for a move show `from:` and `to:` paths. If the validator fails, show its error instead of the success message.

## :new — bootstrap a project

1. Ask the user for the target folder; create it if missing.
2. If it already contains `global/`, `theme/`, or `component/` — stop and report. Never overwrite an existing token set.
3. Copy `<skill-dir>/template/` contents into it, plus `<skill-dir>/validate.py` and `<skill-dir>/gtc.py`. Do not copy `reference.md`: agents working in the project read `TOKENS.md` instead, and an 18KB rulebook in the token root is what they opened before.
4. Run `python3 <root>/gtc.py init`: writes `TOKENS.md` (CSS usage + every token, one line each) and the `<!-- gtc-tokens -->` pointer block into the project's `CLAUDE.md` and `AGENTS.md` (idempotent, replaces an existing block).
5. Run `python3 validate.py` in the new root; report the token count and tree.

## :import — extract tokens from a Tailwind v4 codebase

Extractor only: emits a DTCG tree + loss report, then hands off to `:sync` as source A. Tailwind v4 only — a v3 repo (`@tailwind base`, no `@theme`) gets "upgrade to v4 first" and stops. The script resolves `typescript` / `postcss` / `@tailwindcss/node` out of the target repo, then pnpm's `node_modules/.pnpm/node_modules`, then `--deps <dir>`; no install step.

**TypeScript 7 repos, or repos missing a dep, need `--deps`** (alias `--ts`). The class scan uses the classic compiler API, which the TS 7 native port dropped. The script detects a missing or TS 7-only dep and prints the fix; pass it on, never work around it (no `NODE_PATH`): install `typescript@6 postcss @tailwindcss/node` in a throwaway directory and run with `--deps <that dir>`, leaving the target repo's own dependencies untouched.

**Input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — "Enter the path to the repo to import from." Tip: `Tip: repo root, e.g. ~/Projects/my-app`. Verify it exists and holds a Tailwind v4 setup (a CSS file with `@import "tailwindcss"`).
- Step 2 — "Enter the path to the token root to sync into (B), or `new` to bootstrap one." `new` routes to `:new` first, then continues.

1. Run `node <skill-dir>/import/import.mjs --repo <repo> --out <tmp-dir>`. If the repo has docs/examples chrome alongside its component library, offer `--only <subdir>` (e.g. `--only components/ui`) to scope extraction. The script detects the CSS entry (or pass `--css`), detects shadcn by `--background`/`--primary` cssVars in the compiled CSS (so vars in an `@import`ed file count), and does both legs: AST class inventory with component/variant/size attribution, Tailwind compile of exactly that inventory, join, GTC routing, DTCG emit.
2. Run `python3 <skill-dir>/validate.py <tmp-dir>` — must exit 0 before anything is shown as a token set.
3. **Role proposal** (non-shadcn repos only — shadcn cssVars are already roles and are bridge-inverted). The report's `unnamedRole` records are proposals from usage: confirm each via `AskUserQuestion`, never guess. Rename confirmed tokens in the emitted tree before sync.
4. Present the loss report from `<tmp-dir>/_import-report.json` — counts first, then records as yaml. Six categories, ranked: `unreachable` (class arrives via variable/prop — static analysis cannot see it), `off-scale` (new factual primitive minted), `raw literal` (arbitrary values like `bg-[#2563eb]`), `near-duplicate` (two primitives within ~2% — the drift finding), `unnamed role`, `unmappable`. Every record carries `file:line` or the source var. Also show `components` and `screens` (which files were read as UI components and which as screens: a screen gets no Element, its structure classes read Global steps; a wrong pick is fixed by rerunning with `--ui <path,...>`), `screenColors` (palette colours used in screens: each needs a Theme role, proposed and confirmed like `unnamedRole`, else the class stays), and `unread` (component tokens no class reads, not emitted). Also surface `conflicts` (same token, two values — kept/dropped) and `compoundVariants` (reported, never modeled). State what did not come through and why — a confident wrong token set is worse than a short one.
5. Hand off to `:sync` with A = the emitted tree, B = the token root from step 2. `:sync` owns the diff, confirmation, write, and final validator run.
6. After `:sync` writes, make sure the root holds `validate.py` and `gtc.py` (copy from `<skill-dir>/` if missing), then run `python3 <root>/gtc.py init`.
7. Wire the app so a token change shows on screen. Tokens build to CSS with [tokens-sync](https://github.com/bunind/tokens-sync) (`git clone https://github.com/bunind/tokens-sync ~/.claude/skills/tokens-sync` if missing). Add to the repo's `package.json` scripts: `"tokens": "node ~/.claude/skills/tokens-sync/converter/cli.ts css --tokens <root> --out <css-dir>/tokens.css --theme-extension mode"` and run `npm run tokens`. For shadcn, copy `<tmp-dir>/_bridge.css` to `<css-dir>/bridge.css` and import `tokens.css`, then `bridge.css`, after the file holding the cssVars. Check: `gtc.py set theme.button.primary.surface <value>` changes the primary button in the running app.
8. Connect the component classes. The import wrote copies of the source files under `<tmp-dir>/_wired/`: each class that sets one dimension of a component (`h-9`, `px-4`, `rounded-md`) reads its token instead (`h-(--component-button-size)`); a part reads its component's token (`CardTitle` reads `--component-card-title-font-size`, the token `component.card.title.font-size`); screen files read Global steps (`p-(--global-size-unit-16)`); classes with a breakpoint prefix are left as they are; `text-sm`, `size-9` and `border`, which set two properties, are rewritten whole (`text-(length:--component-button-font-size)/[calc(1.25/0.875)]` keeps the line-height ratio); and each element whose size variant picks a size mode carries `data-component` and `data-size`, so tokens-sync's size-mode blocks reach it. Show `diff -ru <repo> <tmp-dir>/_wired` (only the files under `_wired`), list `wireSkipped` from the report (components left on their own classes), and ask via `AskUserQuestion` before writing. On yes: `cp -R <tmp-dir>/_wired/. <repo>/`, `npm run tokens`, rebuild, and check that the app draws as before. Check: `gtc.py set component.button.size@medium '{global.size-unit.40}'` makes default buttons 40px tall.

Fixture check (run after any change to `import/import.mjs`): `node <skill-dir>/import/check.mjs <dir whose node_modules holds typescript@6 + postcss + tailwindcss@4 + @tailwindcss/node>` — asserts button size modes, theme light/dark, `$value` mirroring, no component colors, focus ring capture, validator exit 0, entry at a non-candidate path with vars in an `@import`ed file, pnpm layout. No such repo at hand:

```
mkdir -p /tmp/gtc-deps && cd /tmp/gtc-deps && echo '{"name":"d","private":true}' > package.json
npm i typescript@6 postcss tailwindcss@4 @tailwindcss/node
```

## :sync — reconcile two token sources

A = the source (incoming tokens — another `.json`, or a `/tokens-sync` DTCG export); B = the set to sync/diff against, and the one written to (token root). Direction is always A → B unless the user says otherwise.

**Path input (obligatory, two steps — never skip, never assume from cwd):**

- Step 1 — ask for folder A (source): "Enter the path to the source folder holding the incoming tokens (.json) (A)." Show the tip: `Tip: folder path, e.g. ~/Projects/my-app/tokens`
- Step 2 — ask for folder B (set to sync against): "Enter the path to the folder holding the token set to sync/diff against (B)." Same tip format.
- Each step: wait for the user's path, verify it exists and contains token JSON (`global/`+`theme/`+`component/`, or `*.tokens.json` / `tokens.json`); if not, say what's missing and re-ask. Known candidates on disk may be listed as a convenience, but the user types the path.

1. Load both; flatten to `name → {$type, $value, modes}` (deep-merge folder trees the way validate.py does). Detect B's shape rather than assuming — a /tokens-sync export is a DTCG tree and may or may not carry `$extensions.mode`.
2. Diff: added / removed / value-changed / mode-changed / type-changed. If there are zero deltas — whether A and B are the same path, or two different paths whose flattened tokens are identical — stop here and show the unified message `Token files are identical! Congrats` (nothing to sync, no confirmation, no validator run).
3. Map incoming names that don't fit GTC into the taxonomy (Figma collection paths → `global.color.*` etc.); list unmappable names instead of guessing. **Match on `$type` + design role, never on raw value alone** — equal values across types (`font-size 12` vs `radius.12`, `letter-spacing 0` vs `opacity.0`) are coincidences, not mappings.
4. Present the diff grouped by change type; wait for confirmation. Never silently delete tokens that exist only in B — list them and let the user decide.
5. Apply confirmed changes to B, preserving B's file layout (one file per folder stays one file per folder).
6. Finish: run the validator; report applied / skipped counts. If B holds `gtc.py`, run `python3 <B>/gtc.py init` so `TOKENS.md` and the pointer block match the new tokens.
