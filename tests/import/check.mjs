#!/usr/bin/env node
// :import fixture check — shadcn's own button.tsx + a globals.css with
// @theme and .dark. Fails exactly when the router breaks.
// Usage: node check.mjs <deps-repo>   (any Tailwind v4 repo whose node_modules
// supply typescript/postcss/@tailwindcss/node; or set $GTC_DEPS)
// Setup, once:
//   mkdir -p /tmp/gtc-deps && cd /tmp/gtc-deps && echo '{"name":"d","private":true}' > package.json
//   npm i typescript@6 postcss tailwindcss@4 @tailwindcss/node
//   node <repo>/tests/import/check.mjs /tmp/gtc-deps
import assert from 'node:assert'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const DEPS = process.argv[2] || process.env.GTC_DEPS
if (!DEPS || !fs.existsSync(path.join(DEPS, 'node_modules')))
  { console.error('usage: node check.mjs <repo with node_modules holding typescript/postcss/@tailwindcss/node>'); process.exit(2) }

const globalsCss = fs.readFileSync(path.join(HERE, 'fixture/globals.css'), 'utf8')
const tmps = []
// synthetic repo: button.tsx + the given css files + borrowed deps (`links`: path in repo → path in DEPS)
function importRepo(cssFiles, links = { node_modules: 'node_modules' }) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gtc-import-check-'))
  tmps.push(tmp)
  for (const [rel, text] of Object.entries({ ...cssFiles, 'components/ui/button.tsx': fs.readFileSync(path.join(HERE, 'fixture/button.tsx'), 'utf8') })) {
    fs.mkdirSync(path.dirname(path.join(tmp, rel)), { recursive: true })
    fs.writeFileSync(path.join(tmp, rel), text)
  }
  fs.writeFileSync(path.join(tmp, 'package.json'), '{"name":"gtc-import-fixture","version":"0.0.0"}\n')
  for (const [at, from] of Object.entries(links)) {
    fs.mkdirSync(path.dirname(path.join(tmp, at)), { recursive: true })
    fs.symlinkSync(path.join(DEPS, from), path.join(tmp, at), 'junction')
  }
  const out = path.join(tmp, 'gtc-import')
  const counts = JSON.parse(execFileSync(process.execPath, [path.join(HERE, '../../skill/import/import.mjs'), '--repo', tmp, '--out', out, '--json'], { stdio: ['ignore', 'pipe', 'inherit'] }))
  return { out, counts }
}

// flatten an emitted tree the way validate.py does: path -> token node
function readTokens(dir) {
  const tree = {}, tokens = {}
  const merge = (dst, src) => { for (const [k, v] of Object.entries(src)) { if (v && typeof v === 'object' && dst[k] && typeof dst[k] === 'object') merge(dst[k], v); else dst[k] = v } }
  const walk = d => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (e.name.endsWith('.json') && !e.name.startsWith('_')) merge(tree, JSON.parse(fs.readFileSync(p, 'utf8'))) } }
  const flat = (node, pre) => { if (node && typeof node === 'object') { if ('$value' in node) { tokens[pre] = node; return } for (const [k, v] of Object.entries(node)) if (!k.startsWith('$')) flat(v, pre ? pre + '.' + k : k) } }
  walk(dir); flat(tree, '')
  return tokens
}

try {
  const { out, counts } = importRepo({ 'app/globals.css': globalsCss })
  assert.ok(counts.shadcn, 'shadcn not detected on the inline-vars fixture')

  const tokens = readTokens(out)

  // 1 — component.button.size exists with exactly three modes
  const size = tokens['component.button.size']
  assert.ok(size, 'component.button.size missing')
  const sizeModes = Object.keys(size.$extensions?.['com.buninux.mode'] ?? {})
  assert.deepStrictEqual(sizeModes.sort(), ['large', 'medium', 'small'], `component.button.size modes: ${sizeModes}`)

  // 2 — theme.button.primary.surface with light and dark values
  const surf = tokens['theme.button.primary.surface']
  assert.ok(surf, 'theme.button.primary.surface missing')
  assert.ok(surf.$extensions?.['com.buninux.mode']?.light && surf.$extensions?.['com.buninux.mode']?.dark, 'theme.button.primary.surface lacks light/dark modes')

  // 3 — $value mirrors light / medium; 4 — no color $type under component.*
  for (const [name, t] of Object.entries(tokens)) {
    const m = t.$extensions?.['com.buninux.mode'] ?? {}
    if (name.startsWith('theme.') && 'light' in m) assert.strictEqual(t.$value, m.light, `$value !== light on ${name}`)
    if (name.startsWith('component.') && 'medium' in m) assert.strictEqual(t.$value, m.medium, `$value !== medium on ${name}`)
    if (name.startsWith('component.')) assert.notStrictEqual(t.$type, 'color', `color token under component: ${name}`)
  }

  // 5 — ring colors captured: button's focus-visible:ring-ring/50 must surface
  // as a --ring-color binding (Tailwind writes ring colours to --tw-ring-color)
  const rep = JSON.parse(fs.readFileSync(path.join(out, '_import-report.json'), 'utf8'))
  assert.ok(rep.bindings.some(b => b.property === '--ring-color' && b.state === 'focus'),
    'no focus --ring-color binding in report — ring capture regressed')

  // 5b — a component never reads Global directly: font-medium comes in as a Component token
  assert.match(tokens['component.button.font-weight']?.$value ?? '', /^\{global\.typography\.font-weight\./, 'component.button.font-weight missing')
  assert.ok(!rep.bindings.some(b => b.property === 'font-weight' && /^\{global\./.test(b.token ?? '')), 'font-weight still bound straight to Global')

  // 5c — nothing a component uses is left bound straight to Global: the off-scale `icon` size key is a
  // variant level named `icon-only` (`icon` stays free for the glyph part), shadow-xs is a Global step behind a Theme token, the default easing a Component token
  assert.ok(tokens['component.button.icon-only.size'], 'component.button.icon-only.size missing: the icon size key was not read as a variant')
  assert.ok(!tokens['component.button.icon-only.width'], 'component.button.icon-only.width emitted: size-9 is a square, one size token')
  assert.ok(!tokens['component.button.icon.size'], 'component.button.icon.size emitted: `icon` must stay free for the glyph part')
  assert.strictEqual(tokens['theme.button.primary.shadow']?.$value, '{global.effects.shadow.1}', 'shadow-xs did not come in as theme.button.primary.shadow → global.effects.shadow.1')
  assert.strictEqual(tokens['component.button.easing']?.$type, 'cubicBezier', 'component.button.easing missing')
  const direct = rep.bindings.filter(b => !b.screen && /^\{global\./.test(b.token ?? ''))
  assert.deepStrictEqual(direct, [], `component bound straight to Global: ${JSON.stringify(direct[0])}`)

  // 6 — validate.py exits 0 on the emitted tree
  execFileSync('python3', [path.join(HERE, '../../skill', 'validate.py'), out], { stdio: ['ignore', 'pipe', 'inherit'] })

  // 7 — CSS entry at a path the importer does not know (found by scanning for @import "tailwindcss"),
  // with the shadcn vars in an @imported file: shadcn is still detected
  const [head, ...vars] = globalsCss.split('\n')
  const split = importRepo({ 'src/css/main.css': head + '\n@import "./theme.css";\n', 'src/css/theme.css': vars.join('\n') })
  assert.ok(split.counts.shadcn, 'shadcn not detected when the vars live in an @imported file')
  assert.strictEqual(split.counts.unnamedRole, rep.unnamedRole.length, 'split entry yields different unnamed roles than inline')

  // 8 — pnpm layout: only the direct dep (tailwindcss) is linked at the top; postcss,
  // @tailwindcss/node and typescript sit in node_modules/.pnpm/node_modules
  importRepo({ 'app/globals.css': globalsCss }, {
    'node_modules/tailwindcss': 'node_modules/tailwindcss',
    'node_modules/.pnpm/node_modules': 'node_modules',
  })

  // 9 — Elements come from how a file is used, never from its folder. A card under app/ that forwards
  // props is a component and its CardTitle a level under it; a page under components/ that nobody
  // reuses is a screen: no component.* or theme.* tokens of its own, its colour listed for a Theme role
  const kinds = importRepo({ 'app/globals.css': globalsCss,
    'app/card.tsx': "export function Card({ className, ...props }) { return <div className={className + ' rounded-xl'} {...props} /> }\n" +
      "export function CardTitle({ className, ...props }) { return <div className={className + ' rounded-sm'} {...props} /> }\n",
    'components/login-page.tsx': "export default function LoginPage() { return <main className='rounded-lg bg-sky-500'>Sign in</main> }\n" })
  const kt = readTokens(kinds.out)
  assert.ok(kt['component.card.radius'], 'component.card.radius missing: a card under app/ was not read as a component')
  assert.ok(kt['component.card.title.radius'], 'component.card.title.radius missing: a part is a level under its component')
  assert.ok(!Object.keys(kt).some(n => n.includes('card-title')), 'compound Element card-title emitted')
  assert.ok(!Object.keys(kt).some(n => n.includes('login-page')), 'a screen got tokens of its own')
  const krep = JSON.parse(fs.readFileSync(path.join(kinds.out, '_import-report.json'), 'utf8'))
  assert.ok(krep.screenColors.some(c => c.element === 'login-page' && c.class === 'bg-sky-500'), 'screen colour not listed for a Theme role')
  // a structural value with a dark variant routes through Theme: component → theme [light / dark] → global
  const dk = importRepo({ 'app/globals.css': globalsCss,
    'ui/tag.tsx': "export function Tag(props) { return <span className='font-medium dark:font-light' {...props} /> }\n" })
  const dt = readTokens(dk.out)
  assert.strictEqual(dt['component.tag.font-weight']?.$value, '{theme.tag.font-weight}', 'dark font-weight was not routed through Theme')
  assert.ok(dt['theme.tag.font-weight']?.$extensions?.['com.buninux.mode']?.dark, 'theme.tag.font-weight lacks a dark mode')
  assert.ok(krep.bindings.some(b => b.element === 'login-page' && b.screen && /^\{global\.radius\./.test(b.token)), 'screen radius does not read a Global step')

  // 10 — classes picked from a plain object map (`sizes[size]`, `variants[variant]`) come through
  // like cva variants: size modes from the size map, one role per variant even when two variants
  // share a class; transparent is no colour token; a lookup it cannot read is reported, not dropped
  const maps = importRepo({ 'app/globals.css': '@import "tailwindcss";\n',
    'ui/pill.tsx': "import { other } from './other'\n" +
      "const sizes = { sm: 'h-8', md: 'h-10', lg: 'h-12' }\n" +
      "const variants = { primary: 'bg-indigo-600 text-white', danger: 'bg-red-600 text-white', ghost: 'bg-transparent' }\n" +
      "export function Pill({ size = 'md', variant = 'primary', ...props }) { return <span className={`${sizes[size]} ${variants[variant]} ${other[size]}`} {...props} /> }\n" })
  const mt = readTokens(maps.out)
  assert.deepStrictEqual(Object.keys(mt['component.pill.size']?.$extensions?.['com.buninux.mode'] ?? {}).sort(), ['large', 'medium', 'small'], 'size map did not give component.pill.size three modes')
  assert.ok(mt['theme.pill.primary.text'] && mt['theme.pill.danger.text'], 'a class shared by two variants gave only one role')
  assert.ok(!Object.keys(mt).some(n => n.includes('.custom.')), 'transparent was minted as a colour token')
  const mrep = JSON.parse(fs.readFileSync(path.join(maps.out, '_import-report.json'), 'utf8'))
  assert.ok(mrep.unreachable.some(u => u.expr.includes('other[size]')), 'a map from another file was dropped without a report')

  // 11 — a literal colour that equals a Tailwind palette step takes the step's name, not a hex key
  assert.ok(Object.keys(tokens).some(n => n.startsWith('global.color.zinc.')), 'shadcn oklch roles were not named by palette step')
  assert.ok(tokens['global.color.base.0'] && !tokens['global.color.white'], 'white was not read as the lightest neutral step global.color.base.0')
  const valueNamed = Object.keys(tokens).filter(n => n.startsWith('global.color.') && /^(white|black|[0-9a-f]{6}([0-9a-f]{2})?)$/.test(n.split('.').pop()) && !/^\d+$/.test(n.split('.').pop()))
  assert.deepStrictEqual(valueNamed, [], `global colour named by its value: ${valueNamed}`)

  // 12 — part owners: a folder that groups a component's parts (data-table/*) owns them, and a helper
  // declared inside another component's file is that component's part
  const own = importRepo({ 'app/globals.css': '@import "tailwindcss";\n',
    'ui/data-table/pagination.tsx': "export function DataTablePagination(props) { return <div className='rounded-md' {...props} /> }\n",
    'ui/data-table/toolbar.tsx': "export function DataTableToolbar(props) { return <div className='rounded-lg' {...props} /> }\n",
    'ui/drawer.tsx': "function Row(props) { return <div className='rounded-sm' {...props} /> }\nexport function Drawer(props) { return <div className='rounded-xl' {...props}><Row /></div> }\n" })
  const orep = JSON.parse(fs.readFileSync(path.join(own.out, '_import-report.json'), 'utf8'))
  const names = orep.elements.map(e => e.element).sort()
  assert.deepStrictEqual(names, ['button', 'data-table.pagination', 'data-table.toolbar', 'drawer', 'drawer.row'], `part owners: ${names}`)

  console.log(`check OK — ${Object.keys(tokens).length} fixture tokens, all assertions hold`)
} finally {
  for (const t of tmps) fs.rmSync(t, { recursive: true, force: true })
}
