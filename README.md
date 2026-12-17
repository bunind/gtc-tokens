# GTC Design Tokens

GTC is a design token framework that lets teams and AI agents halve design system maintenance with a non-linear taxonomy and a strict naming convention.

The repo includes a Claude Code skill and a starter template for the [GTC tokens model](https://buninux.com/design-tokens).

The model solves four problems:

- **Naming**: how to name tokens so they stay clear as the system grows.
- **Composition**: how to group tokens so they're easy to manage and extend.
- **Scope**: how far a change travels, so a value updates globally, per theme, or per component, and never further than it needs to.
- **Predictability**: strict token groups make every level a logical position, so the next token name can be written without looking it up.

## Using as a Claude Code skill

Clone this repo and copy the skill into your skills folder:

```bash
git clone https://github.com/bunind/gtc-tokens.git
cp -r gtc-tokens/skill ~/.claude/skills/gtc-tokens
```

Then in any [Claude Code](https://claude.com/claude-code) session, run `/gtc-tokens`.

If you plan to edit the skill, symlink it instead of copying:

```bash
ln -s "$PWD/gtc-tokens/skill" ~/.claude/skills/gtc-tokens
```

## Importing from code

`:import` can extract GTC tokens from Tailwind v4 and shadcn-styled repos.

- Extracted tokens are named by design role, with parts sitting under the component level, e.g. `component.card.title`.
- The import's report lists unreachable classes and raw, off-scale and near-duplicate values.
- `:sync` shows the diff and writes the files.

Tailwind v4 is supported, but v3 is not, so upgrade the project to v4 before initiating the import.

## Using the tokens in code

`python3 css.py` writes `tokens.css` with one CSS variable per token and aliases as `var()`. Every `:new` project gets a copy, and the skill reruns it after each change. It needs Python 3 only. In GTC lite there is no `css.py`: `tokens.css` is the file you edit. Link the file once:

```css
.button {
  background: var(--theme-button-primary-surface);
  height: var(--component-button-size);
}
```

Switch modes with attributes: `class="dark"` or `data-theme="dark"` and `data-brand="ocean"` on `<html>`, `data-component="button" data-size="small"` on the component's own element.

Token files follow the DTCG Format Module 2025.10. For a set in the older string notation, run `python3 skill/migrate.py <token-root>`. Figma variables come in through [tokens-sync](https://github.com/bunind/tokens-sync), and `:sync` reads its export.

## GTC lite

For a small system, `:new` can write GTC lite instead: one `tokens.css` that you edit by hand, with no JSON tree and no build. It uses the same model, token names and selectors, and `:audit` checks it against the same rules.

Both packages come with `drift.py`. After you change a colour, run `python3 drift.py`: it compares `tokens.css` with the last committed one and lists every place in your code that writes a changed token's colour by hand, so you see where the change does not reach. In the full package the rebuild runs it for you and writes `var()` of the token over those places in markup and component files, never in a stylesheet.

- Pick lite when the tokens live in one codebase and CSS variables are all you need.
- Pick the full package when a tool needs the tokens as JSON: Figma variables, `:sync` or `:import`.

To move from lite to the full package, ask the skill for it, or run `python3 skill/lite.py --json <folder>`. It writes the JSON tree from the file, and `tokens.css` is generated from then on.

## What's here

- **`skill/`**: the `/gtc-tokens` Claude Code skill. It bundles its own copy of the template so `:new` works standalone, and that copy stays identical to `template/`.

- **`skill/rules.md`**: the GTC rules quoted word for word from the [design tokens article](https://buninux.com/design-tokens), with which ones `validate.py` enforces. The skill follows the article only through these rules. The site serves the same file for agents at [buninux.com/design-tokens/rules.md](https://buninux.com/design-tokens/rules.md), and `python3 skill/validate.py --article` checks that every quote is still in the article.

- **`skill/lite.py`**: GTC lite. It writes the lite `tokens.css` from the template, checks one with `validate.py`'s rules, and writes the JSON tree from one.

- **`skill/drift.py`**: the override check `:new` copies beside `tokens.css`, in a lite root and a full one. It finds the colours in your code that repeat a changed token by hand, written as hex, `rgb()`, `hsl()` or `oklch()`, and `--fix` writes `var()` of the token over them.

- **`skill/import/`**: the `:import` extractor, `import.mjs`. `tests/import/check.mjs` runs it against a shadcn button fixture and asserts the routing still holds. Run it after any change to `import.mjs`:

  ```
  mkdir -p /tmp/gtc-deps && cd /tmp/gtc-deps && echo '{"name":"d","private":true}' > package.json
  npm i typescript@6 postcss tailwindcss@4 @tailwindcss/node
  node <repo>/tests/import/check.mjs /tmp/gtc-deps
  ```

- **`template/`**: the starter token set: `global/`, `theme/`, and `component/`, one JSON file per scale or component. Rebuild with `python3 migrate.py . && python3 validate.py && python3 css.py`: `migrate.py` fills in colour `components` from `"#rrggbb"`, `validate.py` checks the set against the GTC model, `css.py` writes `tokens.css`. `drift.py` is the override check, run after a colour change.

- **`template/README.md`**: the short how-to: the three groups and how to change a value. Enough for a retone or a new brand.
- **`template/REFERENCE.md`**: the GTC rulebook. It covers the model, taxonomy, modes, and scale keys. AI reads it before adding or renaming a token.

- **`.github/workflows/check.yml`**: CI. On every push it checks that the skill's template copy matches `template/`, both token sets pass `validate.py`, `css.py` writes every mode block, the lite file reads back as the tree it came from, the override check finds what it should, and the importer checks.

## Skill commands

- `:audit` — review the token set against the GTC model.
- `:create` — add tokens or a component.
- `:sync` — sync tokens with another `.json` file.
- `:import` — extract tokens from a Tailwind v4 codebase.
- `:new` — start a new GTC project from the template, as the full package or as GTC lite.
- `:css` — write the tokens as one `tokens.css` (full package only).

## Glossary

- **Token**: a named design value, like a colour or a size, that design and code both read (`theme.button.primary.surface`).
- **Alias**: a token whose value points at another token (`{global.color.brand.3}`), so it changes when that one does.
- **Mode**: one of several values a token can switch between, like light and dark, a brand, or small and large.
- **Global / Theme / Component**: the three groups. Global holds the raw values, Theme decides how things look in each theme, Component decides how each component is built and sized.
- **DTCG**: the Design Tokens Community Group, whose JSON format the token files follow so other tools can read them.

## License

[MIT LICENSE](LICENSE)
