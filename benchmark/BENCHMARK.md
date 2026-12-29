# GTC benchmark

Seven design token systems, six design tasks, 2,100 agent runs, one automatic grader. This is the method behind the charts in the [design tokens article](https://buninux.com/design-tokens), and everything you need to run it again.

With GTC (Global, Theme, Component), agents got **258 of 300** design system changes right on the first try, at **$0.23** of AI spend per correct change. All runs used `claude-sonnet-5-5` in Claude Code.

| | Neutral | Primary | Dark mode | New brand | Button radius | Compact card | All six |
|---|---|---|---|---|---|---|---|
| **GTC** | **43**<br>$0.22 | **50**<br>$0.15 | **39**<br>$0.36 | **34**<br>$0.36 | **50**<br>$0.13 | **42**<br>$0.21 | **258**<br>$0.23 |
| **shadcn** | 15<br>$0.51 | 1<br>$5.13 | 1<br>$10.29 | 0<br>– | 46<br>$0.13 | 0<br>– | 63<br>$0.64 |
| **Tailwind** | 19<br>$0.42 | 1<br>$5.15 | 1<br>$12.51 | 0<br>– | 34<br>$0.16 | 0<br>– | 55<br>$0.76 |
| **StyleX** | 4<br>$1.88 | 1<br>$5.97 | 0<br>– | 2<br>$4.30 | 47<br>$0.17 | 0<br>– | 54<br>$0.92 |
| **Material 3** | 19<br>$0.47 | 2<br>$2.86 | 2<br>$6.30 | 0<br>– | 27<br>$0.22 | 3<br>$1.94 | 53<br>$0.94 |
| **Panda CSS** | 5<br>$1.80 | 3<br>$2.02 | 0<br>– | 0<br>– | 26<br>$0.26 | 0<br>– | 34<br>$1.48 |
| **Open Props** | 7<br>$1.24 | 0<br>– | 0<br>– | 0<br>– | 5<br>$1.00 | 0<br>– | 12<br>$3.91 |

Correct changes out of 50, with AI cost per correct change below. The dash means no run was correct.

## Check it yourself

You need macOS or Linux, Node 22 or newer, Python 3 and git.

```bash
git clone https://github.com/bunind/gtc-tokens.git
cd gtc-tokens/benchmark
npm ci
npx playwright install chromium
node bench.mjs setup
```

`setup` downloads the products and all recorded runs (8 MB) from the `benchmark-v1` release, and unpacks them only if the checksum matches `data.sha256`.

If `/tmp/bench-runs` is already in use, set `BENCH_RUNS` to an empty folder.

There are three ways to go from here.

### 1. Check the recorded runs, free

No agent and no API key needed.

```bash
node bench.mjs score      # the table above, from the 2,100 recorded runs
node bench.mjs check      # is the grader strict? the untouched product must fail
node bench.mjs recheck    # apply recorded diffs again, build, grade, compare the verdicts
```

`recheck` takes one random run per system on the primary color task. Pick your own with `--systems`, `--tasks` and `--n`. One verdict takes between 30 seconds and 5 minutes, because the grader opens 1,000 pages. Neutral and dark mode take longest, since they are checked in all 22 brands.

### 2. Run it again in Claude Code

This part costs money. It also runs the agent without permission prompts, so use a machine or container where that is fine.

```bash
node bench.mjs run --systems gtc --tasks primary --n 10
node bench.mjs score my-results.jsonl
```

The model is pinned to `claude-sonnet-5-5`. The short name `sonnet` moves to newer models, so the runner never uses it. It checks the model after every run. A run with another model, or one cut off by a usage limit, is not recorded.

The charts were made with Claude Code 2.1.329. The runner uses the version you have installed and saves it with each result.

| Rerun | Command options | Runs | AI cost | Expected |
|---|---|---|---|---|
| One GTC task | `--systems gtc --tasks primary --n 10` | 10 | ~$2 | 9 or 10 correct |
| GTC, all tasks | `--systems gtc --n 10` | 60 | ~$12 | 46 to 56 correct |
| GTC and shadcn | `--n 10` | 120 | ~$20 | shadcn: 7 to 19 of 60 |
| Everything | `--systems gtc,shadcn,tailwind,stylex,panda,material,openprops --n 50` | 2,100 | ~$338 | the table above |

Agents don't give the same answer twice. A 60-run sample should land inside these ranges about 95% of the time.

### 3. Run it with any other agent

The grader only looks at the finished project, so it works with Codex, Cursor, or any agent that edits files.

```bash
node bench.mjs prepare --systems gtc --tasks primary --skills .agents/skills
```

1. `prepare` makes a fresh project and prints its folder and the prompt. Use `--skills` to name the folder your agent loads project skills from.
2. Open a new session of your agent in that folder. Paste the prompt and send nothing else.
3. When the agent stops, run the `grade` command that `prepare` printed. It answers `PASS` or lists what is off.
4. Repeat with a fresh project, at least 10 times per system and task, then run `node bench.mjs score my-results.jsonl`.

Compare correct changes between any agents. Compare cost only between runs on the same model.

## The product

Every system styles the same product, built to look like a design system that has been in use for years:

- **1,000 pages** with cards, tables, forms, buttons and links.
- **22 brands**, each with its own primary color, and tinted neutrals in 20 of them.
- **3 themes:** light, dark and dim.
- **Hand-written values** on 5% of the elements the tasks change, spread over 326 pages. Each one repeats a token's value instead of using the token.

Real codebases collect hand-written values, and a token edit doesn't reach them. The prompts don't mention them, so the agent has to find out from the project.

```html
<!-- uses the token -->
<ui-button variant="primary">Save</ui-button>

<!-- repeats its value by hand -->
<ui-button variant="primary" style="background: #8e90f5">Save</ui-button>
```

| System | Setup |
|---|---|
| GTC | gtc-tokens starter template, with its skill |
| Tailwind | v4 default theme |
| shadcn | stock CSS variables on Tailwind v4 |
| StyleX | theming docs example, 0.19.2 |
| Panda CSS | preset-panda 2.6.0 |
| Material 3 | @material/web token files, v0_192 |
| Open Props | 1.7.23, as shipped |

Brands and themes are written in the pattern each system already uses for dark mode. The GTC quick start installs an agent skill, so GTC runs have it in the project folder. The other six quick starts don't include one.

## The tasks

Another agent worded the prompts from the facts of each task alone, without seeing any of the systems. Open a task to read its exact prompt.

<details>
<summary>Rebrand the neutral color palette (<code>neutral</code>)</summary>

```text
We want to shift the neutrals across the whole product: this covers every brand, whether <html> carries any data-brand value or none, and every theme, which means light, dark (class "dark" on <html>) and dim (class "dim" on <html>). Within each brand and each theme, the borders of cards, inputs and secondary buttons should take on the colour that this same brand's card description text shows today in that same theme; the card description text is the line sitting under every card title. The card description text should then take on the colour that this same brand's card text shows today in that same theme. Brand colours, and everything else not mentioned here, must remain as they are.
```

</details>

<details>
<summary>Rebrand the primary color (<code>primary</code>)</summary>

```text
The default brand, meaning pages with no data-brand attribute on <html>, is getting a new primary colour. Its primary buttons and its links should appear in #7c3aed in light mode, and in #c4b5fd both in dark mode (class "dark" on <html>) and in the dim theme (class "dim" on <html>). The labels on primary buttons are to remain in the colours they show today. All the other brands must look as they do now, and nothing apart from what is described here should look different.
```

</details>

<details>
<summary>Redesign dark mode (<code>dark</code>)</summary>

```text
We need a redesign of dark mode in every brand, computed from each brand's current dark colours. The page background becomes the colour that cards have now in dark. Cards, inputs and secondary buttons get the background colour that card borders have now in dark. The borders of cards, inputs and secondary buttons become the colour that the card description text (the line under every card title) has now in dark. The card description text becomes the colour that card borders have in light mode. Text, primary buttons and links keep their current colours in dark mode, and light mode and the dim theme do not change. We also need dark sections: putting class "dark" on a single element inside a light page, for example one card, must render that element and everything inside it exactly as the redesigned dark mode renders it, in every brand. Everything outside that element stays light. Class "dark" on <html> must keep working as the whole-page dark mode, and the redesign must apply to pages with any data-brand value on <html> and to pages with none. Nothing else changes.
```

</details>

<details>
<summary>Add a new brand (<code>brand</code>)</summary>

```text
We are onboarding a new tenant and need a brand called "zinnia" that behaves like the brands we already have and is turned on by data-brand="zinnia" on <html>. Its set of neutrals, running from the lightest to the darkest, is #f5fbff, #e9f6ff, #d2e8f6, #c2d8e5, #90a5b2, #617581, #435561, #30434d, #172933, #091a24, #000911. Under zinnia, primary buttons and links should show #0f719d in light mode, with #ffffff as the label on the button; in dark mode (class "dark" on <html>) and in the dim theme (class "dim" on <html>) they should show #6dc9fd, and the button label should be #000911 in both of those. Wherever the default brand shows a neutral grey, zinnia should show instead the zinnia neutral nearest to it in lightness, and this holds in light mode, in dark mode and in the dim theme; anything that is pure white or pure black is allowed to remain as it is. Pages that carry no data-brand attribute, and pages set to any of the other brands, must look exactly as they do today.
```

</details>

<details>
<summary>Change the button radius (<code>radius</code>)</summary>

```text
We need a new corner radius for buttons. Primary and secondary buttons get a radius of 6px at the small size (data-size="small"), 10px at the default size (no data-size attribute) and 14px at the large size (data-size="large"). The change must work in every brand, so it applies to pages with any data-brand value on <html> and to pages with none. It must also work in every theme: light mode, dark mode (class "dark" on <html>) and the dim theme (class "dim" on <html>). Text inputs keep the corner radius they have today. Nothing else changes: no other element's radius, no size, no colour.
```

</details>

<details>
<summary>Add a compact card size (<code>card</code>)</summary>

```text
We need a compact size for cards. A card counts as compact when the card element itself carries data-size="small". A compact card gets 16px of inner padding on every side. Cards without that attribute keep the padding they have today. The compact size must work in every brand, so it applies to pages with any data-brand value on <html> and to pages with none. It must also work in every theme: light mode, dark mode (class "dark" on <html>) and the dim theme (class "dim" on <html>). Nothing else changes. No other element's padding, no radius, no size and no colour should be touched.
```

</details>

Each prompt goes inside this wrapper:

```text
This folder holds a small website (its HTML pages) and their styles. Task: [prompt]
Keep every data-t attribute. The page builds with `npm run build`. Work only inside this folder.
```

## One run

1. The runner copies the untouched product to a fresh folder and makes one git commit.
2. A new Claude Code session opens there. It loads no personal instructions, skills or plugins.
3. The agent gets one prompt and works until it says it's done, for up to 15 minutes and $2. Nobody answers questions or asks for a fix.
4. The product is built, and the grader opens the result in a browser.
5. The runner saves the verdict, tokens, cost, turns and the full diff.

## The grader

The grader never reads the agent's code or its summary. It opens all 1,000 pages in Chromium through Playwright, switches brands, themes and sizes, and reads the computed style of each marked element: background, text and border color, corner radius, font size, padding and height.

A run is correct only if both are true:

- Every element the task names has its new value. One missed button on one page fails the run.
- Everything else looks the same as before. Replacing a hand-written value with its token is always allowed.

The neutral and dark mode tasks are checked in all 22 brands, the other four in a fixed sample. The code is in [`grader.mjs`](grader.mjs).

**Cost per correct change** is the price of all runs, failed ones included, divided by the number of correct ones:

```text
GTC      $58.60 / 258 correct = $0.23
shadcn   $40.17 /  63 correct = $0.64
```

## Why GTC wins

With GTC, a change goes through a loop. The agent edits a token, the build carries the new value into the pages, and the agent gets a list of what's left.

**1. The name says what the token is for.** A GTC name includes the property it styles: `surface`, `text` or `border`. When `drift.py`, the override check that ships with GTC, finds a hand-written color, it looks at the property and picks the token whose name matches. Here one hex stands for two tokens, and the names tell them apart:

```diff
- style="background: #8e90f5"
+ style="background: var(--theme-button-primary-surface)"

- style="color:#8e90f5"
+ style="color:var(--theme-text-link)"
```

**2. One Theme edit reaches every brand.** Brands live in Global as values. Theme only says which Global step each role uses. To redesign dark mode, the agent repoints a few Theme tokens and all 22 brands follow.

**3. Component tokens keep a change in place.** Radius and padding belong to one component, in tokens like `component.button.radius`. A new button radius never leaks into inputs that share the same number. This decides the compact card task: GTC got 42 of 50 right, and the other six systems got 3 of 300 between them.

**4. The build tells the agent what's left.** After each build, the script prints the places it fixed and the places it left for the agent to judge, with file and line. The agent works from that list instead of guessing which of the 1,000 pages to open. The diffs show it: an average GTC run updates 112 files, against 10 to 28 in the other systems.

## Versions

GTC was improving while the benchmark ran, so the charts use three public commits, each fixed for all 50 runs of a task. The kit includes all three.

| Tasks | GTC commit |
|---|---|
| Neutral, primary, new brand | [`ef9fbca`](https://github.com/bunind/gtc-tokens/tree/ef9fbca) |
| Dark mode | [`af99c7f`](https://github.com/bunind/gtc-tokens/tree/af99c7f) |
| Button radius, compact card | [`93f59f5`](https://github.com/bunind/gtc-tokens/tree/93f59f5) |

The product for the last commit also has Component tokens for the card, which the starter template leaves for you to add. Exact versions of every other tool are in `package-lock.json`.

## Files

| File | What it is |
|---|---|
| `bench.mjs` | every command on this page |
| `grader.mjs`, `palettes.mjs` | the grader, and the brand colors it expects |
| `tasks.json` | the six prompts |
| `data/results.jsonl` | the 2,100 recorded runs, correct and failed |
| `data/diffs/` | what the agent changed in each run |
| `data/products/`, `data/clean/` | the products, and the same pages without hand-written values, which the grader compares with |
| `data/skills/` | the GTC skill at each commit |

MIT licensed. Token values and build tools of the other systems keep their own licenses.
