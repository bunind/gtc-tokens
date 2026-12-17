# GTC Design Tokens

GTC is a design token framework that lets teams and AI agents halve design system maintenance with a non-linear taxonomy and a strict naming convention.

The repo includes a Claude Code skill and a starter template for the [GTC tokens model](https://buninux.com/design-tokens).

The model solves four problems:

- **Naming**: how to name tokens so agents never fall back to raw values.
- **Composition**: how to structure tokens so the system grows without losing order.
- **Scope control**: how far a token should go, globally, per product, or per component.
- **Predictability**: how agents use design tokens to build components, fix issues, and extend the system without human intervention.

## Using as a Claude Code skill

Clone this repo and copy the skill into your skills folder:

```bash
git clone https://github.com/bunind/gtc-tokens.git
cp -r gtc-tokens/skill ~/.claude/skills/gtc-tokens
```

Then run `/gtc-tokens` in any [Claude Code](https://claude.com/claude-code) session.

> If you plan to tailor the skill to your particular case or system, use a symlink instead of copying:

```bash
ln -s "$PWD/gtc-tokens/skill" ~/.claude/skills/gtc-tokens
```

## Importing from code

`:import` extracts GTC tokens from Tailwind v4 and shadcn-styled repos.

- The import's report lists unreachable classes and raw, off-scale and near-duplicate values.
- Extracted tokens are named by design role, with parts sitting under the component level, e.g. `component.card.title`.
- `:sync` shows the diff from the `:import` and writes the files.

Tailwind v3 is not supported. Please upgrade the project to v4 before initiating `:import`.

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

- Pick lite when the tokens live in one codebase and CSS variables are all you need.
- Pick the full package when a tool needs the tokens as JSON: Figma variables, `:sync` or `:import`.

To move to the full package, ask the skill or run `python3 skill/lite.py --json <folder>`.

## What's here

- **`skill/`**: the `/gtc-tokens` Claude Code skill.

- **`template/`**: the starter token set: `global/`, `theme/`, and `component/`.
- **`template/README.md`**: the short how-to: the three groups and how to change a value.
- **`template/REFERENCE.md`**: the guide for AI agents in a project: read it before adding, renaming, or wiring a token. It follows `skill/rules.md`.

- **`skill/rules.md`**: the numbered GTC rules, each quoted from the article. The source of truth.
- **`skill/import/`**: the `:import` extractor, `import.mjs`.

- **`skill/lite.py`**: converts between GTC lite and the JSON tree.

- **`skill/drift.py`**: the override check.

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
- **Mode**: one variant a token can switch to, like dark, a brand, or a size.
- **Global / Theme / Component**: the three groups: raw values, look per theme, and component structure.
- **DTCG**: the [token file format](https://www.designtokens.org/tr/2025.10/format/) by the Design Tokens Community Group.

## License

[MIT LICENSE](LICENSE)
