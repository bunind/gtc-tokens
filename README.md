# GTC Design Tokens

GTC (Global, Theme, and Component) is a design token model that installs design token rules into your project and cuts AI spend in half on common design tasks, such as color palette updates, component edits, and multi-brand management.

With GTC agents find right token 4.1× more often, and land changes correctly on the first try with an 86% success rate, while costing at least 64% less than any other popular token systems tested, including Tailwind, shadcn, and Material Design.

[Read the Benchmark and Model Description](https://buninux.com/design-tokens)

## Using as a Claude Code skill

Clone this repo and copy the skill into your skills folder:

```bash
git clone https://github.com/bunind/gtc-tokens.git
cp -r gtc-tokens/skill ~/.claude/skills/gtc-tokens
```

Then run `/gtc-tokens` in any [Claude Code](https://claude.com/claude-code) session. If you installed GTC as a plugin, the command is `/gtc-tokens:gtc-tokens`.

Example prompts:

- "Audit the design tokens in `~/Projects/my-app/tokens`."
- "Add a card component to my GTC tokens."
- "Import design tokens from my shadcn project at `~/Projects/my-app`."

If you plan to tailor the skill to your particular case or system, use a symlink instead:

```bash
ln -s "$(pwd)/gtc-tokens/skill" ~/.claude/skills/gtc-tokens
```

## Importing from code

`:import` extracts GTC tokens from Tailwind v4 and shadcn-styled repos.

- The import's report lists unreachable classes and raw, off-scale and near-duplicate values.
- Extracted tokens are named by design role, with parts sitting under the component level, e.g. `component.card.title`.
- `:sync` shows the diff from the `:import` and writes the files.

Tailwind v3 is not supported. Upgrade the project to v4 before initiating `:import`.

## Using the tokens in code

The skill writes every token as a CSS variable in `tokens.css` and updates it after each change.

```css
.button {
  background: var(--theme-button-primary-surface);
  height: var(--component-button-size);
}
```

## GTC lite

GTC lite is designed for smaller systems that live in one codebase and need only CSS variables.

In the lite setup, `:new` writes a single `tokens.css`, with no JSON or build included.

> Pick the full package when a tool needs the tokens as JSON: Figma variables, `:sync` or `:import`.
>
> To move to the full package, ask the skill or run `python3 skill/lite.py --json <folder>`.

## What's inside

**Skill**

- **`skill/`**: the `/gtc-tokens` Claude Code skill.
- **`skill/rules.md`**: the source of truth for GTC rules.
- **`skill/lite.py`**: converts between GTC lite and the JSON tree.
- **`skill/drift.py`**: the override check.
- **`skill/import/`**: the `:import` extractor, `import.mjs`.

**Template**

- **`template/`**: the starter token set: `global/`, `theme/`, and `component/`.
- **`template/README.md`**: the short how-to: the three groups and how to change a value.
- **`template/REFERENCE.md`**: agent guide and token reference.

## What it runs

- The skill runs its own Python and Node scripts on your machine. It has no server and collects no data.
- `:import` uses the `typescript`, `postcss`, and `@tailwindcss/node` packages already in your project. If one is missing, it stops and shows how to install it.
- Rebuilding `tokens.css` can also edit your code: when `drift.py` is next to the file, it replaces hand-written copies of a changed token's value with `var()` in markup and component files. Commit your work first.
- Only the maintainer check `validate.py --article` uses the network. It reads the [GTC article](https://buninux.com/design-tokens).

## Skill commands

- `:audit`: review the token set against the GTC model.
- `:create`: add tokens or a component.
- `:sync`: compare two token sources, show the diff, and write the files.
- `:import`: extract tokens from a shadcn/Tailwind v4 codebase.
- `:new`: start a new GTC project from the template.
- `:css`: write the tokens as one `tokens.css`.

## Glossary

- **Token**: a named design value, like a color or size (`theme.button.primary.surface`).
- **Alias**: a token that points at another token (`{global.color.brand.3}`).
- **Mode**: one variant a token can switch to, like dark, a brand, a platform, or a size.
- **Global / Theme / Component**: the three groups: raw values, look per theme, and component structure.
- **DTCG**: the [token file format](https://www.designtokens.org/tr/2025.10/format/) by the Design Tokens Community Group.

## Support

Read the [official GTC article](https://buninux.com/design-tokens) for the full model, or [open an issue](https://github.com/bunind/gtc-tokens/issues) for help.

## License

[MIT LICENSE](LICENSE)
