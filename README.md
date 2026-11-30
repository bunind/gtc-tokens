# GTC Design Tokens

Skill and template for the **[GTC tokens model](https://buninux.com/design-tokens)**. GTC is a design token framework that helps product teams and AI manage and scale tokens in large-scale UI systems. The model is built around three principles:

- **Naming**: how to name tokens so they stay clear as the system grows.
- **Composition**: how to group tokens so they're easy to manage and extend.
- **Scope**: how far a change travels, so a value updates globally, per theme, or per component, and never further than it needs to.

You can teach AI to use the model by installing the `/gtc-tokens` skill.

## Using as a Claude Code skill

If you use [Claude Code](https://claude.com/claude-code), clone this repo and copy the skill into your skills folder:

```bash
git clone https://github.com/bunind/gtc-tokens.git
cp -r gtc-tokens/skill ~/.claude/skills/gtc-tokens
```

Then in any Claude Code session, run `/gtc-tokens`. The skill lets you audit a token set against the GTC model, create tokens and components, sync with another `.json` file, import tokens out of a Tailwind codebase, or start a new project from the bundled template.

If you plan to edit the skill, symlink it instead of copying — a copy drifts from the repo:

```bash
ln -s "$PWD/gtc-tokens/skill" ~/.claude/skills/gtc-tokens
```

## Importing from code

`:import` extracts a GTC token set out of an existing **Tailwind v4** repo (shadcn included). It reads the component sources for their class inventory, compiles Tailwind against those classes, routes results into `global/`, `theme/` and `component/`, and emits a DTCG tree plus a report naming issues: unreachable classes, off-scale values, raw literals, near-duplicates. `:import` hands the tree to `:sync`, which owns the diff and the write. Tokens are named by design role: a part of a component is a level under it (`component.card.title.font-size`), and a screen gets no tokens of its own, its structure classes read Global steps and its colours are listed for a Theme role. It also writes copies of the component files whose classes read the new component tokens; you review the diff and copy them in, so a size, padding, radius, font size or border width change becomes one token edit. Classes that set two properties are rewritten whole: `text-sm` reads the font-size token and keeps its line-height ratio, `size-9` becomes a width and a height class, `border` reads the border token.

Install the repo's dependencies first: the extractor uses the repo's own `typescript`, `postcss` and `@tailwindcss/node`. If one is missing, or the repo is on TypeScript 7, the script stops and prints the `--deps` fix.

## What's here

- **`skill/`**: the `/gtc-tokens` Claude Code skill. Copy it into `~/.claude/skills/gtc-tokens/` to use. It bundles its own copy of the template so `:new` works standalone, and that copy stays identical to `template/`.

- **`skill/import/`**: the `:import` extractor — `import.mjs` (no dependencies of its own) and `check.mjs`, which runs it against a shadcn button fixture and asserts the routing still holds.

- **`skill/gtc.py`**: the token tool for AI agents. `:new` places it next to `validate.py`. `gtc.py init` writes `TOKENS.md` and points `CLAUDE.md` and `AGENTS.md` to it, so agents read one file instead of every JSON file. The map lists which token each CSS selector uses, then every token on one line. `gtc.py set <path>[@mode] <value>` changes tokens in one call: it validates the edit, undoes it on failure and runs the build. A raw value on a theme or component token (`set theme.text.muted '#57534e'`) gets its global step created or reused in the same call, and `set` prints a receipt: old value, new value, how many classes and CSS rules read the token, and which other roles held the old value and stayed. Without `@mode` it writes the default mode and the size modes that held the same value. `gtc.py find <words>` returns the matching tokens with their values and uses, so an agent does not read the whole map. When no token matches, `find` says the style lives in the component's file and how to change it there. `gtc.py repoint <global path> <global path or value>` re-aliases every token on one global step to another in one call, for a change to a whole scale. `skill/check_gtc.py` is its self-check.

- **`template/`**: the starter token set: `global/`, `theme/`, and `component/`, one JSON file per scale or component. Run `python3 validate.py` to check it against the GTC model.

- **`README.md`**: the GTC rulebook, written for AI agents. It covers the model, taxonomy, modes, and scale keys. AI reads it before adding or editing a token.

- **`.github/workflows/check.yml`**: CI for maintainers. On every push it confirms the skill's bundled copy of the template hasn't drifted from `template/`, that both token sets still pass `validate.py`, and that the `:import` extractor still produces a valid tree from its fixture.

## Skill commands

- `:audit` — review the token set against the GTC model.
- `:create` — add tokens or a component.
- `:sync` — sync tokens with another `.json` file.
- `:import` — extract tokens from a Tailwind v4 codebase.
- `:new` — start a new GTC project from the template.

## License

[MIT LICENSE](LICENSE)
