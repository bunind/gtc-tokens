#!/usr/bin/env node
/**
 * /gtc-tokens:import — extract a GTC token set from a Tailwind v4 (+ shadcn) repo.
 *
 * Usage: node import.mjs --repo <path> [--css <entry.css>] [--out <dir>] [--only <subdir>]
 *                        [--ui <path,...>] [--screen <path,...>] [--deps <dir>] [--json]
 *
 * --deps (alias --ts): a dir whose node_modules supplies what the repo lacks —
 * a classic-API typescript (TS 7 repos), or postcss / @tailwindcss/node.
 *
 * scanClasses (AST) collects the class inventory and attributes each class to a
 * component / cva variant / cva size. compileCss compiles Tailwind against
 * exactly that inventory; walkCss reads the emitted rules. Joined on class name, routed
 * into GTC, written as a DTCG tree + loss report (<out>/_import-report.json).
 *
 * Limit: zero new deps — typescript, postcss and @tailwindcss/node resolve
 * out of the target repo (then pnpm's hidden hoist dir, then --deps).
 */
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import { execFileSync } from 'node:child_process'

// ---------- cli ----------
function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name)
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : dflt
}
const REPO = path.resolve(arg('repo', '.'))
const OUT = path.resolve(arg('out', path.join(REPO, 'gtc-import')))
const ONLY = arg('only')          // e.g. --only components/ui: scope the class scan, keep docs chrome out
const DEPS_FROM = arg('deps', arg('ts'))   // fallback dir for typescript / postcss / @tailwindcss/node
const list = name => (arg(name) || '').split(',').filter(Boolean)
const UI_EXTRA = list('ui')            // path prefixes always read as UI components
const SCREEN_EXTRA = list('screen')    // path prefixes always read as screens
const JSON_ONLY = process.argv.includes('--json')

function die(msg) { console.error('error: ' + msg); process.exit(2) }
if (!fs.existsSync(REPO)) die(`repo not found: ${REPO}`)

// ---------- repo deps ----------
// pnpm links only direct deps into node_modules; transitive ones (postcss, @tailwindcss/node)
// sit in node_modules/.pnpm/node_modules — the default public-hoist dir — so try that next.
const PNPM_HOIST = path.join(REPO, 'node_modules', '.pnpm', 'node_modules')
const reqs = [
  createRequire(path.join(REPO, 'package.json')),
  fs.existsSync(PNPM_HOIST) && createRequire(path.join(PNPM_HOIST, 'x.js')),
  DEPS_FROM && createRequire(path.join(path.resolve(DEPS_FROM), 'package.json')),
].filter(Boolean)
function dep(name, ok = () => true) {
  for (const r of reqs) { try { const m = r(name); if (ok(m)) return m } catch {} }
  return null
}
const DEPS_HINT = `\n\n       Install it in the repo, or in any directory and point the import at it:\n\n`
  + `         mkdir -p /tmp/gtc-deps && cd /tmp/gtc-deps && npm init -y && npm i typescript@6 postcss @tailwindcss/node\n`
  + `         node import.mjs --repo ${REPO} --deps /tmp/gtc-deps`
// Tailwind's default palette by value: a colour written as a literal (shadcn's oklch roles) that
// equals a palette step takes that step's name (global.color.slate.900), not a hex key.
const PALETTE = new Map()
for (const r of reqs) {
  let css = null
  try { css = fs.readFileSync(r.resolve('tailwindcss/theme.css'), 'utf8') } catch { continue }
  for (const m of css.matchAll(/--color-([a-z]+)(?:-(\d+))?:\s*([^;]+);/g)) {
    const hex = cssColorToHex(m[3].trim())
    if (hex && !PALETTE.has(hex)) PALETTE.set(hex, `global.color.${m[1]}${m[2] ? '.' + m[2] : ''}`)
  }
  break
}
const postcss = dep('postcss')
const twNode = dep('@tailwindcss/node')
if (!postcss) die('no `postcss` resolvable from the target repo' + (DEPS_FROM ? ` or ${DEPS_FROM}` : '') + DEPS_HINT)

// scanClasses needs the classic compiler API (createSourceFile + forEachChild + the is* guards).
// TypeScript 7 is the native port: its npm package exports only `version`, and the AST moved to
// `typescript/unstable/*`, where parsing goes through a project/snapshot handle API instead.
// Limit: take the first classic TypeScript on the resolve path and say so when there is none,
// rather than porting the scan onto an `unstable` surface. Port it when TS 7 is the only line left.
const ts = dep('typescript', t => typeof t.createSourceFile === 'function')
if (!ts) {
  const any = dep('typescript')
  die(any
    ? `\`typescript\` ${any.version ?? '7+'} no longer exposes the classic compiler API the class scan needs`
      + ` — a classic-API TypeScript (6) is needed, leaving the target repo untouched.` + DEPS_HINT
    : 'no `typescript` resolvable from the target repo' + (DEPS_FROM ? ` or ${DEPS_FROM}` : '') + DEPS_HINT)
}

// ---------- css entry + v4 gate ----------
const CSS_CANDIDATES = ['app/globals.css', 'src/app/globals.css', 'styles/globals.css',
  'src/styles/globals.css', 'app/index.css', 'src/index.css', 'src/styles/index.css', 'src/app.css']
// before findCss: its walkFiles fallback reads this, and a const is unreadable until its line runs
const IGNORE_DIRS = new Set(['node_modules', 'dist', 'build', 'out', 'coverage', 'public', 'vendor'])
function findCss() {
  const given = arg('css')
  if (given) {
    const p = path.resolve(given)
    if (!fs.existsSync(p)) die(`css entry not found: ${p}`)
    return p
  }
  for (const rel of CSS_CANDIDATES) {
    const p = path.join(REPO, rel)
    if (fs.existsSync(p)) return p
  }
  for (const f of walkFiles(REPO, ['.css']))
    if (/@import\s+["']tailwindcss/.test(fs.readFileSync(f, 'utf8'))) return f
  die('no Tailwind CSS entry found — pass --css <path>')
}
const ENTRY = findCss()
const entryCss = fs.readFileSync(ENTRY, 'utf8')
if (/@tailwind\s+(base|components|utilities)/.test(entryCss))
  die('Tailwind v3 setup detected (`@tailwind base`). :import is v4-only — upgrade the repo to v4 first.')
if (!/@import\s+["']tailwindcss/.test(entryCss))
  die(`${path.relative(REPO, ENTRY)} does not \`@import "tailwindcss"\` — not a Tailwind v4 entry. Pass --css <path>.`)

// ---------- shared helpers ----------
function* walkFiles(dir, exts) {
  let entries
  try { entries = fs.readdirSync(dir, { withFileTypes: true }) } catch { return }
  for (const e of entries) {
    if (e.name.startsWith('.') || IGNORE_DIRS.has(e.name)) continue
    const p = path.join(dir, e.name)
    if (e.isDirectory()) yield* walkFiles(p, exts)
    else if (exts.includes(path.extname(e.name))) yield p
  }
}
const kebab = s => s.replace(/([A-Z]+)([A-Z][a-z])/g, '$1-$2').replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase()   // InputOTPSlot → input-otp-slot
function fmtNum(n) {
  const r = Math.round(n * 1000) / 1000
  return String(r)
}
function toPx(v) {
  const m = /^(-?[\d.]+)(px|rem|em)?$/.exec(String(v).trim())
  if (!m) return null
  const n = parseFloat(m[1])
  return m[2] === 'rem' || m[2] === 'em' ? n * 16 : n
}

// ---------- color → hex ----------
function clamp255(x) { return Math.max(0, Math.min(255, Math.round(x * 255))) }
function hex2(n) { return n.toString(16).padStart(2, '0') }
function srgb(x) { return x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1 / 2.4) - 0.055 }
function oklchToRgb(L, C, H) {
  const a = C * Math.cos(H * Math.PI / 180), b = C * Math.sin(H * Math.PI / 180)
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b
  const m_ = L - 0.1055613458 * a - 0.0638541728 * b
  const s_ = L - 0.0894841775 * a - 1.2914855480 * b
  const l = l_ ** 3, m = m_ ** 3, s = s_ ** 3
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
  ].map(srgb)
}
function hslToRgb(h, s, l) {
  const f = n => {
    const k = (n + h / 30) % 12
    return l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1))
  }
  return [f(0), f(8), f(4)]
}
function cssColorToHex(v) {
  v = String(v).trim()
  let m
  if ((m = /^#([0-9a-fA-F]{3,8})$/.exec(v))) {
    let h = m[1].toLowerCase()
    if (h.length === 3 || h.length === 4) h = [...h].map(c => c + c).join('')
    return '#' + h
  }
  if ((m = /^oklch\(\s*([\d.]+)(%?)\s+([\d.]+%?|none)\s+(-?[\d.]+(?:deg)?|none)(?:\s*\/\s*([\d.]+%?))?\s*\)$/.exec(v))) {
    const L = parseFloat(m[1]) / (m[2] ? 100 : 1)
    const C = m[3] === 'none' ? 0 : m[3].endsWith('%') ? parseFloat(m[3]) * 0.004 : parseFloat(m[3])   // 100% = 0.4
    const H = m[4] === 'none' ? 0 : parseFloat(m[4])
    const [r, g, b] = oklchToRgb(L, C, H)
    let hex = '#' + hex2(clamp255(r)) + hex2(clamp255(g)) + hex2(clamp255(b))
    if (m[5]) {
      const a = m[5].endsWith('%') ? parseFloat(m[5]) / 100 : parseFloat(m[5])
      if (a < 1) hex += hex2(clamp255(a))
    }
    return hex
  }
  if ((m = /^hsl\(\s*([\d.]+)(?:deg)?[,\s]+([\d.]+)%[,\s]+([\d.]+)%(?:\s*[/,]\s*([\d.]+%?))?\s*\)$/.exec(v))) {
    const [r, g, b] = hslToRgb(parseFloat(m[1]), parseFloat(m[2]) / 100, parseFloat(m[3]) / 100)
    let hex = '#' + hex2(clamp255(r)) + hex2(clamp255(g)) + hex2(clamp255(b))
    if (m[4]) {
      const a = m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4])
      if (a < 1) hex += hex2(clamp255(a))
    }
    return hex
  }
  if ((m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[/,]\s*([\d.]+%?))?\s*\)$/.exec(v))) {
    const ch = x => Math.max(0, Math.min(255, Math.round(parseFloat(x))))
    let hex = '#' + hex2(ch(m[1])) + hex2(ch(m[2])) + hex2(ch(m[3]))
    if (m[4]) {
      const a = m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4])
      if (a < 1) hex += hex2(clamp255(a))
    }
    return hex
  }
  if (v === 'white') return '#ffffff'
  if (v === 'black') return '#000000'
  if (v === 'transparent') return '#00000000'
  return null
}

// =========================================================================
// scanClasses — AST class inventory
// =========================================================================
const CLASS_FNS = new Set(['cn', 'clsx', 'cx', 'classNames', 'twMerge', 'twJoin', 'tw', 'cls'])
const CVA_FNS = new Set(['cva', 'tv'])
const SIZE_KEYS = {
  '2xs': '2xsmall', xs: 'xsmall', sm: 'small', default: 'medium', md: 'medium',
  base: 'medium', lg: 'large', xl: 'xlarge', '2xl': '2xlarge',
}
const VALUE_STEP = { 'global.color.white': 'global.color.base.0', 'global.color.black': 'global.color.base.10' }
const COLOR_WORDS = new Set(['white', 'black', 'gray', 'grey', 'slate', 'zinc', 'neutral', 'stone', 'red', 'orange', 'amber',
  'yellow', 'lime', 'green', 'emerald', 'teal', 'cyan', 'sky', 'blue', 'indigo', 'violet', 'purple', 'fuchsia', 'pink', 'rose'])
const VARIANT_KEYS = { default: 'primary', destructive: 'danger', error: 'danger' }

// Component or screen is read from how a file is used, never from its folder: a file that 2+ other
// files import, or that forwards props to its markup ({...props}), is a UI component; the rest
// (route files, one-off feature files) are screens. --ui / --screen <prefix,...> override.
// Limit: import specifiers by regex, aliases tried as src/<x> and <x>; read tsconfig paths if a repo needs it
let groupDirs = new Set()   // folders whose components are parts of one component named like the folder
function fileKinds() {
  const SRC = ['.tsx', '.jsx', '.ts', '.js', '.mjs']
  const files = [...walkFiles(REPO, SRC)], known = new Set(files), users = new Map(), via = []
  const target = (from, spec) => {
    const bases = spec.startsWith('.') ? [path.resolve(path.dirname(from), spec)]
      : /^[@~#]\//.test(spec) ? [path.join(REPO, 'src', spec.slice(2)), path.join(REPO, spec.slice(2))] : []
    for (const b of bases) for (const ext of ['', ...SRC, ...SRC.map(e => '/index' + e)]) if (known.has(b + ext)) return b + ext
  }
  // a folder groups a component's parts when 2+ components in it carry the folder's name (data-table/*: DataTable…)
  const prefixed = new Map()
  for (const f of files) {
    const dir = kebab(path.basename(path.dirname(f)))
    for (const m of fs.readFileSync(f, 'utf8').matchAll(/\b(?:function|const|class)\s+([A-Z]\w*)/g))
      if (kebab(m[1]).startsWith(dir + '-')) prefixed.set(f, (prefixed.get(f) ?? 0) + 1)
  }
  const perDir = new Map()
  for (const [f, n] of prefixed) perDir.set(path.dirname(f), (perDir.get(path.dirname(f)) ?? 0) + n)
  groupDirs = new Set([...perDir].filter(([, n]) => n >= 2).map(([d]) => d))
  for (const f of files)
    for (const m of fs.readFileSync(f, 'utf8').matchAll(/(?:\b(export)\b[^;'"]*?\bfrom\s*|\bfrom\s*|\bimport\s*\(\s*)['"]([^'"]+)['"]/g)) {
      const t = target(f, m[2])
      if (!t || t === f) continue
      if (!users.has(t)) users.set(t, new Set())
      users.get(t).add(f)
      if (m[1]) via.push([f, t])   // a barrel (index.ts) re-exports t: whoever imports the barrel uses t
    }
  for (const [barrel, t] of via) for (const u of users.get(barrel) ?? []) users.get(t).add(u)
  return (file, text) => {
    const rel = path.relative(REPO, file)
    if (SCREEN_EXTRA.some(u => rel.startsWith(u))) return 'screen'
    if (UI_EXTRA.some(u => rel.startsWith(u))) return 'component'
    return (users.get(file)?.size ?? 0) >= 2 || /\{\s*\.\.\.\w+\s*\}/.test(text) ? 'component' : 'screen'
  }
}

const TEST_FILE = /(\.(test|spec|stories)\.[cm]?[jt]sx?$)|(\/__tests__\/)/
function scanClasses() {
  const kindOf = fileKinds()
  const elements = new Map()  // element -> {kind: component | part | screen, file}
  const classes = new Map()   // class -> [{element, classifier, size, rawSize, file, line}]
  const unreachable = []      // {file, line, expr, element}
  const compounds = []        // {file, line, element}
  const unknownSizes = []     // {key, element, file, line}

  const srcRoot = ONLY ? path.join(REPO, ONLY) : REPO
  if (ONLY && !fs.existsSync(srcRoot)) die(`--only path not found: ${srcRoot}`)
  for (const file of walkFiles(srcRoot, ['.tsx', '.jsx', '.ts', '.js', '.mjs'])) {
    if (TEST_FILE.test(file)) continue   // tests and stories are not the app
    const text = fs.readFileSync(file, 'utf8')
    if (!/class(Name)?\s*[=:{"']|\bcva\s*\(|\btv\s*\(/.test(text)) continue
    const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
    const rel = path.relative(REPO, file)
    const fileElem = kebab(path.basename(file).replace(/\.[^.]+$/, ''))
    const kind = kindOf(file, text)
    // a part of a component is a level under it. Its owner is the file's component (CardTitle in card.tsx →
    // card.title), the folder that groups the parts (DataTablePagination in data-table/ → data-table.pagination),
    // or, for a helper with a name of its own, the component its file declares (RadioGroupItem in
    // config-drawer.tsx → config-drawer.radio-group-item). A screen gets no Element.
    const owner = fileElem === 'index' ? kebab(path.basename(path.dirname(file))) : fileElem
    const owners = [owner, groupDirs.has(path.dirname(file)) && kebab(path.basename(path.dirname(file)))].filter(Boolean).sort((a, b) => b.length - a.length)
    const declared = new Set()
    const findDecl = n => {
      const nm = (ts.isFunctionDeclaration(n) || ts.isVariableDeclaration(n)) && n.name && ts.isIdentifier(n.name) ? n.name.text : null
      if (nm && /^[A-Z]/.test(nm)) declared.add(kebab(nm))
      ts.forEachChild(n, findDecl)
    }
    findDecl(sf)
    const note = e => {
      const own = owners.find(o => e !== o && e.startsWith(o + '-'))
      if (kind !== 'screen' && own) e = `${own}.${e.slice(own.length + 1)}`
      else if (kind !== 'screen' && declared.has(owner) && e !== owner && !owners.includes(e)) e = `${owner}.${e}`
      const k = kind === 'screen' ? 'screen' : e.includes('.') ? 'part' : 'component'
      if (!elements.has(e) || elements.get(e).kind === 'screen') elements.set(e, { kind: k, file: rel })
      return e
    }
    const cvaVars = new Set()
    const line = n => sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1

    const add = (str, attr) => {
      for (const c of String(str).split(/\s+/)) {
        if (!c || c.length > 150) continue
        if (!classes.has(c)) classes.set(c, [])
        classes.get(c).push(attr)
      }
    }
    const propName = p => {
      if (!p || !p.name) return null
      if (ts.isIdentifier(p.name) || ts.isStringLiteral(p.name) || ts.isNumericLiteral(p.name)) return p.name.text
      return null
    }
    const calleeName = c => {
      const e = c.expression
      if (ts.isIdentifier(e)) return e.text
      if (ts.isPropertyAccessExpression(e)) return e.name.text
      return null
    }
    const enclosingElement = node => {
      for (let n = node; n; n = n.parent) {
        let nm = null
        if ((ts.isFunctionDeclaration(n) || ts.isClassDeclaration(n)) && n.name) nm = n.name.text
        else if ((ts.isFunctionExpression(n) || ts.isArrowFunction(n)) && n.parent &&
          ts.isVariableDeclaration(n.parent) && ts.isIdentifier(n.parent.name)) nm = n.parent.name.text
        else if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name)) nm = n.name.text
        if (nm) {
          const m = /^(.+)Variants$/.exec(nm)
          if (m) return kebab(m[1])
          if (/^[A-Z]/.test(nm)) return kebab(nm)
        }
      }
      return fileElem
    }

    function collectFrom(node, attr) {
      if (!node) return
      if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return add(node.text, attr)
      if (ts.isTemplateExpression(node)) {
        add(node.head.text, attr)
        for (const s of node.templateSpans) { add(s.literal.text, attr); collectFrom(s.expression, attr) }
        return
      }
      if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node) ||
        ts.isNonNullExpression(node) || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(node)))
        return collectFrom(node.expression, attr)
      if (ts.isConditionalExpression(node)) { collectFrom(node.whenTrue, attr); collectFrom(node.whenFalse, attr); return }
      if (ts.isBinaryExpression(node)) { collectFrom(node.left, attr); collectFrom(node.right, attr); return }
      if (ts.isArrayLiteralExpression(node)) { node.elements.forEach(e => collectFrom(e, attr)); return }
      if (ts.isObjectLiteralExpression(node)) {
        for (const p of node.properties) {           // clsx object form — key is the class
          const k = propName(p)
          if (k) add(k, attr)
        }
        return
      }
      if (ts.isCallExpression(node)) {
        const name = calleeName(node)
        if (CVA_FNS.has(name)) return collectCva(node, attr)
        if (CLASS_FNS.has(name)) { node.arguments.forEach(a => collectFrom(a, attr)); return }
        // cva variant fns are harvested at their definition (here or another file);
        // any other call is a blind spot — report it instead of dropping silently
        if (!cvaVars.has(name) && !/Variants$/.test(name || ''))
          unreachable.push({ file: rel, line: line(node), expr: (name || '<call>') + '()', element: attr.element })
        return
      }
      if (ts.isElementAccessExpression(node) && ts.isIdentifier(node.expression) && maps.has(node.expression.text))
        return collectAxis(axisOf(node.expression.text), maps.get(node.expression.text), attr)
      if (ts.isIdentifier(node) || ts.isPropertyAccessExpression(node)) {
        const name = ts.isIdentifier(node) ? node.text : node.name.text
        if (name !== 'className' && name !== 'class' && !cvaVars.has(name))
          unreachable.push({ file: rel, line: line(node), expr: name, element: attr.element })
        return
      }
      if ([ts.SyntaxKind.NullKeyword, ts.SyntaxKind.TrueKeyword, ts.SyntaxKind.FalseKeyword, ts.SyntaxKind.NumericLiteral].includes(node.kind)) return
      // anything else (a lookup into a map from another file, a tagged template …): report, never drop
      unreachable.push({ file: rel, line: line(node), expr: node.getText(sf).slice(0, 80), element: attr.element })
    }

    // one variant axis: { sm: '…', md: '…' } under `size`, { primary: '…' } under `variant`
    function collectAxis(axis, obj, attr) {
      for (const valP of obj.properties) {
        const k = propName(valP)
        const a = { ...attr, line: line(valP) }
        if (axis === 'size') {
          a.size = SIZE_KEYS[k] ?? null
          a.rawSize = k
          // `icon` is shadcn's square-button variant, not a size-scale mode — known, not unknown
          if (!a.size && k !== 'icon') unknownSizes.push({ key: k, element: attr.element, file: rel, line: line(valP) })
        } else if (axis === 'variant' || axis === 'intent' || axis === 'color') {
          a.classifier = VARIANT_KEYS[k] ?? k
        } else { a.extraAxis = `${axis}=${k}` }
        collectFrom(valP.initializer, a)
      }
    }
    // a class map picked by key (`sizes[size]`): the map's name says which axis its keys are
    const axisOf = name => /size/i.test(name) ? 'size' : /variant|intent|colou?r|tone|kind|appearance/i.test(name) ? 'variant' : name
    const unwrap = n => n && (ts.isAsExpression(n) || ts.isParenthesizedExpression(n) || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(n))) ? unwrap(n.expression) : n
    const maps = new Map()   // name -> object literal of class strings declared in this file
    const findMaps = n => {
      if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name)) {
        const init = unwrap(n.initializer)
        if (init && ts.isObjectLiteralExpression(init)) maps.set(n.name.text, init)
      }
      ts.forEachChild(n, findMaps)
    }
    findMaps(sf)

    function collectCva(call, attr) {
      collectFrom(call.arguments[0], attr)   // base classes
      const cfg = call.arguments[1]
      if (!cfg || !ts.isObjectLiteralExpression(cfg)) return
      for (const p of cfg.properties) {
        const key = propName(p)
        if (key === 'variants' && p.initializer && ts.isObjectLiteralExpression(p.initializer)) {
          for (const axisP of p.initializer.properties)
            if (axisP.initializer && ts.isObjectLiteralExpression(axisP.initializer)) collectAxis(propName(axisP), axisP.initializer, attr)
        } else if (key === 'compoundVariants' && p.initializer && ts.isArrayLiteralExpression(p.initializer)) {
          compounds.push({ file: rel, line: line(p), element: attr.element })
          for (const el of p.initializer.elements) {
            if (!ts.isObjectLiteralExpression(el)) continue
            for (const q of el.properties) {
              const qn = propName(q)
              if (qn === 'class' || qn === 'className') collectFrom(q.initializer, { ...attr, compound: true })
            }
          }
        }
      }
    }

    const visit = node => {
      if (ts.isJsxAttribute(node)) {
        const an = node.name.getText(sf)
        if (an === 'className' || an === 'class') {
          const attr = { element: note(enclosingElement(node)), file: rel, line: line(node) }
          const init = node.initializer
          if (init) collectFrom(ts.isJsxExpression(init) ? init.expression : init, attr)
        }
      }
      if (ts.isVariableDeclaration(node) && node.initializer && ts.isCallExpression(node.initializer) &&
        CVA_FNS.has((() => { const e = node.initializer.expression; return ts.isIdentifier(e) ? e.text : null })())) {
        if (ts.isIdentifier(node.name)) cvaVars.add(node.name.text)
        collectCva(node.initializer, { element: note(enclosingElement(node)), file: rel, line: line(node) })
      }
      ts.forEachChild(node, visit)
    }
    visit(sf)
  }
  return { classes, unreachable, compounds, unknownSizes, elements }
}

// =========================================================================
// compileCss + walkCss — Tailwind compile, then walk emitted rules
// =========================================================================
async function compileCss(candidates) {
  if (twNode) {
    let compiler
    // An `@import` the entry makes of a package (`tw-animate-css`, a workspace CSS export)
    // fails here with a resolver stack and no hint. Every error ends in a command.
    try {
      compiler = await twNode.compile(entryCss, { base: path.dirname(ENTRY), onDependency() {} })
    } catch (e) {
      const miss = /Can't resolve '([^']+)'/.exec(e.message)?.[1]
      if (!miss) throw e
      die(`the CSS entry imports \`${miss}\`, which is not installed in the target repo:\n\n`
        + `         ${ENTRY}\n\n`
        + `       Install the repo's own dependencies, then re-run:\n\n`
        + `         cd ${REPO} && npm install`)
    }
    return compiler.build(candidates)
  }
  // Limit: fallback when @tailwindcss/node is absent — proxy entry next to the
  // real one so relative @imports resolve, then npx the v4 CLI.
  console.error('warning: no `@tailwindcss/node` resolvable — falling back to `npx @tailwindcss/cli@4` (network); pass --deps to avoid')
  const dir = path.dirname(ENTRY)
  const proxy = path.join(dir, '.gtc-import-entry.css')
  const content = path.join(dir, '.gtc-import-candidates.txt')
  fs.writeFileSync(content, candidates.join('\n'))
  fs.writeFileSync(proxy, `@import "./${path.basename(ENTRY)}";\n@source "./${path.basename(content)}";\n`)
  try {
    const out = path.join(dir, '.gtc-import-out.css')
    execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['-y', '@tailwindcss/cli@4', '-i', proxy, '-o', out], { cwd: REPO, stdio: ['ignore', 'ignore', 'inherit'] })
    const css = fs.readFileSync(out, 'utf8')
    fs.unlinkSync(out)
    return css
  } finally { fs.unlinkSync(proxy); fs.unlinkSync(content) }
}

const STATE_MAP = [
  ['hover', 'hover'], ['focus-visible', 'focus'], ['focus-within', 'focus'],
  ['focus', 'focus'], ['active', 'active'], ['disabled', 'disabled'],
]
function walkCss(css, candidateSet) {
  const root = postcss.parse(css)
  const vars = { light: new Map(), dark: new Map() }    // --name -> value
  const hits = []            // {cls, prop, value, mode, state, important}
  const skippedSelectors = new Set()

  const fullSelectors = rule => {
    let sels = rule.selectors
    for (let p = rule.parent; p && p.type !== 'root'; p = p.parent) {
      if (p.type !== 'rule') continue              // climb through at-rules (@media hover, @supports)
      const ps = p.selectors
      sels = ps.flatMap(a => sels.map(s => (s.includes('&') ? s.replace(/&/g, a) : a + ' ' + s)))
    }
    return sels
  }
  const atContext = rule => {
    let dark = false
    for (let p = rule.parent; p; p = p.parent) {
      if (p.type !== 'atrule') continue
      if (p.name === 'media' && /prefers-color-scheme:\s*dark/.test(p.params)) dark = true
      else if (p.name === 'supports' && !p.params.includes('color-mix')) return { skip: true }
      else if (/keyframes/.test(p.name)) return { skip: true }
      else if (p.name === 'media' && !/prefers-color-scheme|hover:\s*hover/.test(p.params)) return { skip: true }
    }
    return { dark }
  }
  // decls of a rule; nested @supports(color-mix) branch overrides the fallback
  const collectDecls = (container, map) => {
    for (const n of container.nodes || []) {
      if (n.type === 'decl') map.set(n.prop, n.value)
      else if (n.type === 'atrule' && n.name === 'supports' && n.params.includes('color-mix')) collectDecls(n, map)
    }
  }
  const unesc = s => s.replace(/\\(.)/g, '$1')
  const targetClass = sel => {
    const re = /\.((?:\\.|[\w-])+)/g
    let best = null, m
    while ((m = re.exec(sel))) {
      const c = unesc(m[1])
      if (c !== 'dark' && c !== 'light' && candidateSet.has(c)) best = { cls: c, end: m.index + m[0].length }
    }
    return best
  }
  const tailState = tail => {
    let t = tail.trim().replace(/:is\(\.(dark|light)\s*\*\)/g, '')
    if (t === '') return { state: null }
    let state = null
    for (const [k, v] of STATE_MAP) if (t.includes(':' + k)) { state = v; break }
    const stripped = t
      .replace(/:(hover|focus-visible|focus-within|focus|active|disabled)/g, '')
      .replace(/\[disabled\]/g, '').replace(/:not\(\)/g, '').trim()
    if (stripped !== '') return { reject: true }
    return { state }
  }

  root.walkRules(rule => {
    const at = atContext(rule)
    if (at.skip) return
    const decls = new Map()
    collectDecls(rule, decls)
    if (!decls.size) return
    for (const sel of fullSelectors(rule)) {
      const darkSel = /\.dark(\s|$|[.:[)])/.test(sel)
      const mode = at.dark || darkSel ? 'dark' : 'light'
      // custom-property table — any rule may define vars (:root, .dark, scope classes)
      for (const [p, v] of decls) {
        if (!p.startsWith('--') || p.startsWith('--tw-')) continue
        const nm = p.slice(2)
        // size-scope plumbing (`--x: var(--x-small)` under .size-* scopes) switches
        // modes at runtime — it is not a token definition; keep the base value
        const pm = /^var\(\s*--([\w-]+)\s*\)$/.exec(v.trim())
        if (pm && GTC_PREFIX.test(nm) && GTC_PREFIX.test(pm[1]) && gtcPath(nm).path === gtcPath(pm[1]).path) continue
        vars[mode].set(nm, v)
      }
      const target = targetClass(sel)
      if (!target) continue
      const { state, reject } = tailState(sel.slice(target.end))
      if (reject) { skippedSelectors.add(sel); continue }
      for (const [p, v] of decls) {
        // ring color rides a Tailwind-private var — surface it as --ring-color (COLOR_ID)
        if (p === '--tw-ring-color') { hits.push({ cls: target.cls, prop: '--ring-color', value: v, mode, state }); continue }
        // shadow and backdrop blur ride private vars too; the box-shadow / backdrop-filter declarations are var plumbing
        if (p === '--tw-shadow') { hits.push({ cls: target.cls, prop: '--shadow', value: v, mode, state }); continue }
        if (p === '--tw-border-style') { hits.push({ cls: target.cls, prop: 'border-style', value: v, mode, state }); continue }
        if (p === '--tw-backdrop-blur') { hits.push({ cls: target.cls, prop: '--backdrop-blur', value: v, mode, state }); continue }
        if (p.startsWith('--') || p.startsWith('-webkit-') || p.startsWith('-moz-')) continue
        hits.push({ cls: target.cls, prop: p, value: v, mode, state })
      }
    }
  })
  return { vars, hits, skippedSelectors: [...skippedSelectors] }
}

// =========================================================================
// Resolution — var chains, calc, color-mix
// =========================================================================
const GTC_PREFIX = /^(global|theme|component)-/
// multi-word levels kept whole when a CSS var name is re-dotted
const JOINED = ['size-unit', 'font-family', 'font-size', 'line-height', 'font-weight',
  'letter-spacing', 'spacing-gap', 'padding-inline', 'padding-block', 'padding-top',
  'padding-bottom', 'border-width', 'border-style', 'z-index', 'icon-size', 'icon-only',
  'inverse-primary', 'inverse-secondary', 'inverse-tertiary', 'high-contrast',
  'min-width', 'max-width', 'min-height', 'max-height', 'underline-offset',
  // compound element names stay one level (a dot would invent fake levels)
  'alert-dialog', 'context-menu', 'dropdown-menu', 'navigation-menu', 'hover-card',
  'input-otp', 'radio-group', 'scroll-area', 'toggle-group', 'button-group',
  'input-group', 'item-group', 'chart-tooltip', 'aspect-ratio', 'alpha-base', 'alpha-red',
].sort((a, b) => b.length - a.length)
const SIZE_MODES = new Set(['2xsmall', 'xsmall', 'small', 'medium', 'large', 'xlarge', '2xlarge'])

function segs(name) {
  const parts = []
  let rest = name
  while (rest.length) {
    const hit = JOINED.find(j => rest === j || rest.startsWith(j + '-'))
    if (hit) { parts.push(hit); rest = rest.slice(hit.length + 1) }
    else {
      const i = rest.indexOf('-')
      if (i === -1) { parts.push(rest); rest = '' }
      else { parts.push(rest.slice(0, i)); rest = rest.slice(i + 1) }
    }
  }
  return parts.join('.')
}
// --component-button-spacing-gap-small → {path: component.button.spacing-gap, sizeMode: small}
function gtcPath(varName) {
  const dotted = segs(varName)
  const parts = dotted.split('.')
  if (parts[0] === 'component') {
    const last = parts[parts.length - 1]
    if (SIZE_MODES.has(last)) return { path: parts.slice(0, -1).join('.'), sizeMode: last }
    return { path: dotted, sizeMode: 'medium' }
  }
  return { path: dotted }
}

function makeResolver(vars) {
  function chase(name, mode, seen = new Set(), stopAtGtc = true) {
    if (stopAtGtc && GTC_PREFIX.test(name)) return { gtc: gtcPath(name) }
    if (seen.has(name)) return { unknownVar: name }
    seen.add(name)
    // deliberate cross-mode fallback: a var defined only in .dark still resolves
    // for light — a labeled value beats unmappable; put() flags real conflicts
    const v = (mode === 'dark' && vars.dark.get(name)) || vars.light.get(name) || vars.dark.get(name)
    if (v == null) return { unknownVar: name }
    const m = /^var\(\s*--([\w-]+)\s*(?:,\s*([^()]+))?\)$/.exec(v.trim())
    if (m) {
      const r = chase(m[1], mode, seen, stopAtGtc)
      if (!r.unknownVar) return r
      // Limit: non-nested fallback only — var(--x, var(--y)) stays lossy
      if (m[2]) return { varName: name, value: m[2].trim() }
      return { varName: name, value: v }
    }
    return { varName: name, value: v.trim() }
  }
  function evalCalc(expr, mode, depth = 0) {
    if (depth > 4) return null                      // var→calc→var cycle guard
    // substitute vars with px numbers, then evaluate pure arithmetic
    let bad = false
    const sub = expr.replace(/var\(\s*--([\w-]+)\s*(?:,\s*([^()]+))?\)/g, (_, n, fb) => {
      const r = chase(n, mode)
      let px = r.value != null ? toPx(r.value) : null
      if (px == null && r.value && /^calc\(/.test(r.value) && r.value.endsWith(')'))
        px = evalCalc(r.value.slice(5, -1), mode, depth + 1)   // var defined as calc(…)
      if (px == null && fb) px = toPx(fb.trim())
      if (px == null) { bad = true; return '0' }
      return String(px)
    })
    if (bad) return null
    const clean = sub.replace(/calc\(/g, '(')       // nested calc() reads as plain parens
      .replace(/(-?[\d.]+)(px|rem|em)/g, (_, n, u) => String(u === 'px' ? +n : +n * 16))
    if (!/^[-+*/(). \d]+$/.test(clean)) return null
    try { return Function(`"use strict"; return (${clean})`)() } catch { return null }
  }
  // → {gtc:{path,sizeMode}} | {varName?, value} | {colorMix:{inner, pct}} | {calcPx} | {value} | {unknownVar}
  function resolve(raw, mode, stopAtGtc = true) {
    const v = String(raw).trim()
    let m
    if ((m = /^var\(\s*--([\w-]+)\s*(?:,\s*([^()]+))?\)$/.exec(v))) {
      const r = chase(m[1], mode, new Set(), stopAtGtc)
      if (r.unknownVar && m[2]) return resolve(m[2].trim(), mode, stopAtGtc)
      if (r.value && /^calc\(/.test(r.value) && r.value.endsWith(')')) {   // chain ends in calc
        const px = evalCalc(r.value.slice(5, -1), mode)
        if (px != null) return { calcPx: px, varName: r.varName }
      }
      return r
    }
    if ((m = /^color-mix\(in\s+[\w-]+,\s*(.+?)\s+([\d.]+)%\s*,\s*transparent\s*\)$/.exec(v))) {
      return { colorMix: { inner: resolve(m[1], mode), pct: Math.round(parseFloat(m[2])) } }
    }
    if (/^calc\(/.test(v) && v.endsWith(')')) {
      const px = evalCalc(v.slice(5, -1), mode)
      if (px != null) return { calcPx: px }
      return { value: v, opaque: true }
    }
    return { value: v }
  }
  return { resolve, chase }
}

// =========================================================================
// GTC router + tree
// =========================================================================
const STARTER = {
  'size-unit': new Set(['0', '1', '2', '4', '6', '8', '12', '16', '20', '24', '28', '32', '40', '44']),
  radius: new Set(['0', '4', '8', '12', '1000']),
  'font-size': new Set(['12', '14', '16', '18', '20', '24', '30']),
  border: new Set(['0', '1', '2', '4']),
}
const SHADCN_BRIDGE = {
  background: 'theme.surface.page', foreground: 'theme.text.default',
  card: 'theme.card.surface', 'card-foreground': 'theme.card.text',
  popover: 'theme.popover.surface', 'popover-foreground': 'theme.popover.text',
  primary: 'theme.button.primary.surface', 'primary-foreground': 'theme.button.primary.text',
  secondary: 'theme.button.secondary.surface', 'secondary-foreground': 'theme.button.secondary.text',
  muted: 'theme.surface.muted', 'muted-foreground': 'theme.text.muted',
  accent: 'theme.surface.accent', 'accent-foreground': 'theme.text.accent',
  destructive: 'theme.button.danger.surface', 'destructive-foreground': 'theme.button.danger.text',
  border: 'theme.border.default', input: 'theme.input.border', ring: 'theme.border.focus',
  'chart-1': 'theme.chart.1', 'chart-2': 'theme.chart.2', 'chart-3': 'theme.chart.3',
  'chart-4': 'theme.chart.4', 'chart-5': 'theme.chart.5',
}
// what the compiled property means in GTC
const COLOR_ID = {
  'background-color': 'surface', color: 'text', 'border-color': 'border',
  'border-top-color': 'border', 'border-bottom-color': 'border',
  'border-left-color': 'border', 'border-right-color': 'border',
  'border-block-color': 'border', 'border-inline-color': 'border',
  'outline-color': 'outline', fill: 'icon', stroke: 'icon', 'caret-color': 'text',
  'text-decoration-color': 'text', '--ring-color': 'ring',
}
const DIM_ID = {
  'border-radius': 'radius', 'border-top-left-radius': 'radius', 'border-top-right-radius': 'radius',
  'border-bottom-left-radius': 'radius', 'border-bottom-right-radius': 'radius',
  'border-start-start-radius': 'radius', 'border-start-end-radius': 'radius',
  'border-end-start-radius': 'radius', 'border-end-end-radius': 'radius',
  gap: 'spacing-gap', 'column-gap': 'spacing-gap', 'row-gap': 'spacing-gap',
  height: 'size', width: 'width', 'min-height': 'size', 'min-width': 'min-width',
  'max-height': 'max-height', 'max-width': 'max-width',
  padding: 'padding', 'padding-inline': 'padding-inline', 'padding-block': 'padding-block',
  'padding-left': 'padding-inline', 'padding-right': 'padding-inline',
  'padding-top': 'padding-block', 'padding-bottom': 'padding-block',
  'padding-inline-start': 'padding-inline', 'padding-inline-end': 'padding-inline',
  'font-size': 'font-size', 'border-width': 'border',
  'border-top-width': 'border', 'border-bottom-width': 'border',
  'border-left-width': 'border', 'border-right-width': 'border',
  'border-block-width': 'border', 'border-inline-width': 'border',
  'margin-inline': 'margin-inline', 'margin-block': 'margin-block', margin: 'margin',
  'margin-left': 'margin-inline', 'margin-right': 'margin-inline',
  'margin-top': 'margin-block', 'margin-bottom': 'margin-block',
}
const DIM_SCALE = {
  'border-radius': 'global.radius', 'border-top-left-radius': 'global.radius',
  'border-top-right-radius': 'global.radius', 'border-bottom-left-radius': 'global.radius',
  'border-bottom-right-radius': 'global.radius', 'border-start-start-radius': 'global.radius',
  'border-start-end-radius': 'global.radius', 'border-end-start-radius': 'global.radius',
  'border-end-end-radius': 'global.radius', 'font-size': 'global.typography.font-size',
  'border-width': 'global.border', 'border-top-width': 'global.border',
  'border-bottom-width': 'global.border', 'border-left-width': 'global.border',
  'border-right-width': 'global.border', 'border-block-width': 'global.border',
  'border-inline-width': 'global.border', 'letter-spacing': 'global.typography.letter-spacing',
  'line-height': 'global.typography.line-height',
}
// properties whose value is a Global step, not a size or a colour
const GLOBAL_BIND = new Set(['font-weight', 'font-family', 'line-height', 'letter-spacing',
  '--shadow', 'opacity', 'z-index', 'transition-duration', 'transition-timing-function',
  '--backdrop-blur', 'border-style'])
// a component never reads Global directly: each of these gets a Component token (structure) or,
// for opacity, a Theme token (look). font-family is page-wide and inherited, so it mints none.
// Shadow and blur are looks too (effects), so they go to Theme; motion and typography are structure.
const MINT = {
  'font-weight': { id: 'font-weight' }, 'line-height': { id: 'line-height' }, 'letter-spacing': { id: 'letter-spacing' },
  'z-index': { id: 'z-index' }, 'border-style': { id: 'border-style' }, 'transition-duration': { id: 'duration' }, 'transition-timing-function': { id: 'easing' },
  opacity: { group: 'theme', id: 'opacity' }, '--shadow': { group: 'theme', id: 'shadow' }, '--backdrop-blur': { group: 'theme', id: 'blur' },
}
// "0 1px 2px 0 rgb(0 0 0 / 0.05), …" → DTCG shadow layer(s); null when a layer does not parse
function parseShadow(v) {
  const layers = String(v).replace(/var\(\s*--tw-shadow-color\s*,\s*([^()]+(?:\([^()]*\))?)\s*\)/g, '$1').split(/,(?![^(]*\))/).map(l => {
    const m = /^(inset\s+)?((?:-?[\d.]+(?:px|rem|em)?\s+){2,4})(.+)$/.exec(l.trim())
    const color = m && cssColorToHex(m[3].trim())
    if (!color) return null
    const [offsetX, offsetY, blur = '0px', spread = '0px'] = m[2].trim().split(/\s+/).map(x => fmtNum(toPx(x)) + 'px')
    return { ...(m[1] ? { inset: true } : {}), color, offsetX, offsetY, blur, spread }
  })
  return layers.length && layers.every(Boolean) ? (layers.length === 1 ? layers[0] : layers) : null
}
const UNMAPPED_OK = new Set(['display', 'position', 'overflow', 'overflow-x', 'overflow-y',
  'align-items', 'justify-content', 'flex', 'flex-direction', 'flex-shrink', 'flex-grow', 'flex-wrap',
  'text-align', 'white-space', 'pointer-events', 'cursor', 'user-select', 'appearance',
  'text-decoration-line', 'text-overflow', 'outline-style', 'outline-offset', 'outline-width',
  'vertical-align', 'box-sizing', 'inset', 'top', 'right', 'bottom', 'left', 'visibility',
  'text-wrap', 'word-break', 'object-fit', 'aspect-ratio', 'grid-template-columns',
  'grid-template-rows', 'list-style', 'list-style-type', 'border', 'background-clip',
  'transition-property', 'transition-behavior', 'will-change', 'contain', 'isolation',
  'scroll-margin', 'scroll-padding', 'touch-action', 'resize', 'field-sizing',
  'font-variant-numeric', 'font-feature-settings', 'font-variation-settings',
  'text-transform', 'text-underline-offset', 'animation', 'transform', 'translate',
  'rotate', 'scale', 'filter', 'background-image', 'background-position', 'background-size',
  'mask-image', 'forced-color-adjust', 'color-scheme', 'interactivity', 'text-size-adjust',
  'inset-inline', 'inset-block', 'inset-inline-start', 'inset-inline-end',
  'container-type', 'container-name', 'clip-path', 'clip', 'order', 'flex-basis',
  'grid-column', 'grid-row', 'justify-self', 'align-self', 'place-items', 'place-content',
  'grid-column-start', 'grid-column-end', 'grid-row-start', 'grid-row-end',
  'transform-origin', 'scrollbar-width', 'overflow-wrap', 'word-wrap', 'hyphens',
  'border-top-style', 'border-bottom-style', 'border-left-style', 'border-right-style',
  'scroll-snap-type', 'scroll-snap-align', 'scroll-snap-stop', 'scrollbar-gutter',
  'overscroll-behavior', 'overscroll-behavior-x', 'overscroll-behavior-y',
  'justify-items', 'font-style', 'scroll-margin-top', 'scroll-margin-bottom',
  'scroll-margin-left', 'scroll-margin-right', 'scroll-margin-block', 'scroll-margin-inline',
  'scroll-padding-top', 'scroll-padding-bottom', 'scroll-padding-left', 'scroll-padding-right',
  'scroll-padding-block', 'scroll-padding-inline',
  'caption-side', 'grid-auto-rows', 'grid-auto-columns', 'grid-auto-flow',
  'contain-intrinsic-size', 'content-visibility', 'counter-increment', 'counter-reset',
  'border-block-style', 'border-inline-style', 'box-shadow', 'backdrop-filter'])

function build(inventory, compiled, resolver) {
  const { resolve, chase } = resolver
  // the first custom property in a value that resolves (var(--tw-ease, var(--default-…)) nests): its name and raw value
  const deep = (v, mode) => {
    const names = [...String(v).matchAll(/--([\w-]+)/g)].map(m => m[1]).filter(n => !n.startsWith('tw-'))
    if (!names.length) return { raw: String(v).trim() }
    for (const name of names) { const c = chase(name, mode, new Set(), false); if (c.value != null) return { name, raw: c.value } }
    return null
  }
  // a size key off the scale is a variant of its own: icon → component.button.icon-only.size, icon-sm → the same token, small.
  // shadcn's `icon` is the icon-only square button, so it lands on `icon-only`: `icon` stays free for the glyph part
  const VARIANT_LEVEL = { icon: 'icon-only' }
  const level = k => VARIANT_LEVEL[k] ?? kebab(k)
  const sizeSlot = at => {
    if (!at.rawSize || at.size) return { mode: at.size || 'medium' }
    const m = /^(.+)-([a-z0-9]+)$/.exec(at.rawSize)
    return m && SIZE_KEYS[m[2]] ? { variant: level(m[1]), mode: SIZE_KEYS[m[2]] } : { variant: level(at.rawSize), mode: 'medium' }
  }
  const tokens = new Map()     // path -> {type, modes: Map, sources: Set, group}
  const report = {
    shadcn: SHADCN, repo: REPO, entry: path.relative(REPO, ENTRY), out: OUT,
    unreachable: inventory.unreachable, compoundVariants: inventory.compounds,
    unknownSizeKeys: inventory.unknownSizes, offScale: [], rawLiteral: [],
    nearDuplicate: [], unnamedRole: [], unmappable: [], screenColors: [],
    elements: [...inventory.elements].map(([element, v]) => ({ element, ...v })),
    bindings: [], skippedSelectors: compiled.skippedSelectors,
    conflicts: [], filledModes: [], classes: inventory.classes.size, cssHits: compiled.hits.length,
  }
  const put = (p, type, mode, value, source) => {
    if (!tokens.has(p)) tokens.set(p, { type, modes: new Map(), sources: new Set() })
    const t = tokens.get(p)
    if (t.modes.has(mode) && t.modes.get(mode) !== value) {
      report.conflicts.push({ token: p, mode, kept: t.modes.get(mode), dropped: value, from: source })
      return p
    }
    t.modes.set(mode, value)
    if (source) t.sources.add(source)
    return p
  }
  // global primitive registration — key is factual
  const putGlobal = (p, type, value, source) => {
    const existing = tokens.get(p)
    if (existing && existing.modes.get('light') !== value) {
      report.conflicts.push({ token: p, mode: 'light', kept: existing.modes.get('light'), dropped: value, from: source })
      return p
    }
    return put(p, type, 'light', value, source)
  }
  // a Global colour's last level is a step or a role, never the value's name (global.color.base.0, not .white):
  // white / black join the neutral ramp; a lone hue word or a raw hex becomes a custom step to name by role
  const globalColor = (varName, hex, source) => {
    const named = varName && /^color-(.+)$/.exec(varName)
    let p = named ? 'global.color.' + segs(named[1]) : PALETTE.get(hex) || null
    p = VALUE_STEP[p] ?? p
    if (!p || COLOR_WORDS.has(p.split('.').pop())) {
      const custom = 'global.color.custom.' + hex.slice(1)   // renamed to custom.N, light → dark, at the end
      if (p) report.unnamedRole.push({ token: custom, var: '--' + varName, value: hex, why: 'colour named by its value — propose a role or a ramp step' })
      p = custom
    }
    if (!named && !PALETTE.has(hex)) report.offScale.push({ token: p, value: hex, from: source })
    return putGlobal(p, 'color', hex, source)
  }
  const globalDim = (prop, px, source) => {
    const scale = DIM_SCALE[prop] || 'global.size-unit'
    const n = fmtNum(px)
    const key = n.replace(/\./g, '-')      // 12.8px → key `12-8`: a dot would split levels
    const bucket = scale.split('.').pop()
    if (STARTER[bucket] && !STARTER[bucket].has(key)) report.offScale.push({ token: `${scale}.${key}`, value: `${n}px`, from: source })
    return putGlobal(`${scale}.${key}`, 'dimension', `${n}px`, source)
  }
  const globalOpacity = (pct, source) =>
    putGlobal(`global.color.opacity.${pct}`, 'number', pct / 100, source)

  // 1 — GTC-named custom properties transliterate directly
  for (const mode of ['light', 'dark']) {
    for (const [name, value] of compiled.vars[mode]) {
      if (!GTC_PREFIX.test(name)) continue
      const { path: p, sizeMode } = gtcPath(name)
      // global aliases nothing — chase a global var chain down to its literal
      const r = resolve(value, mode, !p.startsWith('global.'))
      const tokenMode = p.startsWith('component.') ? sizeMode : mode
      if (r.unknownVar) {
        report.unmappable.push({ token: p, value: `var(--${r.unknownVar}) unresolvable`, from: 'css var --' + name })
      } else if (r.gtc) {
        if (r.gtc.path !== p)                       // self-alias = scope plumbing, never a token
          put(p, aliasType(p, r.gtc.path), tokenMode, `{${r.gtc.path}}`, 'css var --' + name)
      } else if (r.calcPx != null) {
        if (p.startsWith('global.')) put(p, 'dimension', 'light', fmtNum(r.calcPx) + 'px', 'css var --' + name)
        else put(p, 'dimension', tokenMode, `{${globalDim(guessProp(p), r.calcPx, '--' + name)}}`, 'css var --' + name)
      } else if (r.value != null) {
        const v = r.value
        if (p.startsWith('global.')) {
          put(p, typeFor(p, v), 'light', normalizeGlobal(p, v), 'css var --' + name)
        } else {
          // theme/component never hold raws — mint the primitive first
          const hex = cssColorToHex(v)
          const px = toPx(v)
          if (hex) put(p, 'color', tokenMode, `{${globalColor(null, hex, '--' + name)}}`, 'css var --' + name)
          else if (px != null) put(p, 'dimension', tokenMode, `{${globalDim(guessProp(p), px, '--' + name)}}`, 'css var --' + name)
          else report.unmappable.push({ token: p, value: v, from: 'css var --' + name })
        }
      }
    }
  }

  // 2 — shadcn cssVars with literal values → bridge inversion
  if (SHADCN) {
    for (const [name, bridged] of Object.entries(SHADCN_BRIDGE)) {
      for (const mode of ['light', 'dark']) {
        const v = compiled.vars[mode].get(name)
        if (v == null) continue
        const r = resolve(v, mode)
        if (r.gtc) continue                       // repo has its own GTC theme layer already
        const lit = r.value ?? v
        const hex = cssColorToHex(lit)
        if (hex) put(bridged, 'color', mode, `{${globalColor(r.varName && r.varName !== name ? r.varName : null, hex, '--' + name)}}`, 'css var --' + name)
      }
    }
    for (const mode of ['light', 'dark']) {
      for (const [name, v] of compiled.vars[mode]) {
        if (/^sidebar/.test(name) && !GTC_PREFIX.test(name)) {
          if (mode === 'light') report.unnamedRole.push({ var: '--' + name, value: v, why: 'region name — GTC names by design role, not screen area; propose a role' })
        }
      }
    }
    const rad = compiled.vars.light.get('radius')
    if (rad) { const px = toPx(rad); if (px != null) globalDim('border-radius', px, '--radius') }
  }

  // 3 — class hits → component / theme tokens + global bindings
  const darkDims = []
  const isScreen = e => inventory.elements.get(e)?.kind === 'screen'
  for (const hit of compiled.hits) {
    const all = inventory.classes.get(hit.cls) || []
    if (/\[[^\]]*\]/.test(hit.cls.replace(/^\S*?:/, '')) && /[[#\d]/.test(hit.cls) && /\[(#|rgb|hsl|oklch|\d)/.test(hit.cls)) {
      const a0 = all[0] || {}
      report.rawLiteral.push({ class: hit.cls, property: hit.prop, value: hit.value, from: `${hit.cls}${a0.file ? `, ${a0.file}:${a0.line}` : ''}` })
    }
    // every component that uses the class gets its own token; the screens share one pass (they mint none)
    const groups = new Map()
    for (const a of all) {
      const k = !a.element ? 'shared' : isScreen(a.element) ? ' screen' : a.element
      if (!groups.has(k)) groups.set(k, [])
      groups.get(k).push(a)
    }
    if (!groups.size) groups.set('shared', [])
    for (const [k, attrs] of groups) route(hit, attrs, k === ' screen' ? attrs[0].element : k, k === ' screen')
  }

  function route(hit, attrs, el, screen) {
    const sample = attrs[0] || { element: null }
    const classifiers = [...new Set(attrs.map(a => a.classifier || null))]
    const src = `${hit.cls}${sample.file ? `, ${sample.file}:${sample.line}` : ''}`

    const r = resolve(hit.value, hit.mode)
    // runtime-measured library vars (Radix/Base UI popper sizes etc.) are never tokens
    if (r.unknownVar && /^((radix|reka|cmdk|vaul|bits)-|(anchor|available|trigger)-(width|height)$)/.test(r.unknownVar)) return
    const colorId = COLOR_ID[hit.prop]
    const dimId = DIM_ID[hit.prop]
    if (colorId && /^transparent$/i.test(String(r.value ?? hit.value).trim())) return   // no colour to token

    // resolve to a global alias (+ optional opacity)
    let alias = null, alphaPct = null, rawPx = null
    if (r.gtc) alias = `{${r.gtc.path}}`
    else if (r.colorMix) {
      alphaPct = r.colorMix.pct
      const inner = r.colorMix.inner
      if (inner.gtc) alias = `{${inner.gtc.path}}`
      else if (inner.value != null) {
        const hex = cssColorToHex(inner.value)
        if (hex) alias = `{${globalColor(inner.varName, hex, src)}}`
      }
    } else if (r.calcPx != null) rawPx = r.calcPx
    else if (r.value != null && !r.opaque) {
      const hex = cssColorToHex(r.value)
      const px = toPx(r.value)
      if (hex) alias = `{${globalColor(r.varName, hex, src)}}`
      else if (px != null) rawPx = px
    }

    if (colorId) {
      if (!alias) {
        if (!['currentcolor', 'inherit', 'transparent', 'initial', 'canvas', 'canvastext'].includes(String(r.value || hit.value).toLowerCase()))
          report.unmappable.push({ class: hit.cls, property: hit.prop, value: hit.value, from: src })
        return
      }
      if (r.gtc || (r.colorMix && r.colorMix.inner.gtc)) {
        // already themed in CSS — record binding only
        report.bindings.push({ element: el, classifier: sample.classifier || null, property: hit.prop, token: alias, state: hit.state, from: src })
      } else if (screen) {
        // a screen's look reads a Theme role: list the colour for a role, mint no screen token
        report.screenColors.push({ element: el, class: hit.cls, property: hit.prop, value: alias, alpha: alphaPct, from: src })
        return
      } else if (!SHADCN || !bridgeCovers(r)) {
        // raw-Tailwind color — needs a design role: propose, never guess. One token per variant
        // that uses the class (text-white on both primary and danger → two roles).
        for (const cl of classifiers) {
          const parts = ['theme', el]
          if (cl) parts.push(cl)
          parts.push(colorId)
          if (hit.state) parts.push(hit.state)
          const p = parts.join('.')
          put(p, 'color', hit.mode, alias, src)
          if (!SHADCN) report.unnamedRole.push({ token: p, class: hit.cls, property: hit.prop, from: src, why: 'role proposed from usage — confirm' })
        }
      } else {
        report.bindings.push({ element: el, classifier: sample.classifier || null, property: hit.prop, token: bridgeTokenFor(r), state: hit.state, from: src })
      }
      if (alphaPct != null) for (const cl of classifiers) {
        const parts = ['theme', el]
        if (cl) parts.push(cl)
        parts.push('alpha', hit.state || colorId)
        put(parts.join('.'), 'number', hit.mode, `{${globalOpacity(alphaPct, src)}}`, src)
      }
      return
    }

    if (dimId) {
      // a screen's widths and heights are layout (max-w-5xl), not spacing: keep the value, mint no step
      if (screen && /(^|-)(width|height)$/.test(hit.prop)) {
        report.bindings.push({ element: el, screen: true, property: hit.prop, value: String(r.value ?? hit.value), from: src })
        return
      }
      let a = alias
      if (!a && rawPx != null) a = `{${globalDim(hit.prop, rawPx, src)}}`
      // rounded-full emits calc(infinity * 1px) — the pill radius, 1000 on the starter scale
      if (!a && dimId === 'radius' && /infinity/.test(String(r.value ?? hit.value)))
        a = `{${globalDim(hit.prop, 1000, src)}}`
      if (!a) {
        const vv = String(r.value ?? hit.value).trim()
        // keywords, percentages, viewport units, %-mixed calc: layout values, not token material
        if (!/^(auto|none|inherit|initial|fit-content|min-content|max-content|0|[\d.]+%|[\d.]+[sld]?v[hw])$/.test(vv) && !vv.includes('%'))
          report.unmappable.push({ class: hit.cls, property: hit.prop, value: hit.value, from: src })
        return
      }
      if (r.gtc && !r.gtc.path.startsWith('global.')) {   // CSS already routes through a component token
        report.bindings.push({ element: el, property: hit.prop, token: a, from: src })
        return
      }
      if (screen) {   // a screen's structure reads a Global step, no component token
        report.bindings.push({ element: el, screen: true, property: hit.prop, token: a, from: src })
        return
      }
      // a dimension that switches on the theme is routed through Theme below (the article's font-weight case)
      if (hit.mode === 'dark') {
        darkDims.push({ el, id: dimId, alias: a, sized: attrs.some(at => at.size || at.rawSize), class: hit.cls, property: hit.prop, from: src })
        return
      }
      for (const at of attrs) {
        const s = sizeSlot(at)
        // `size-N` sets width and height to one value: a square, so one `size` token, no twin `width`
        const id = dimId === 'width' && /(^|:)size-/.test(hit.cls ?? '') ? 'size' : dimId
        put(['component', el, s.variant, id].filter(Boolean).join('.'), 'dimension', s.mode, a, src)
      }
      return
    }

    if (GLOBAL_BIND.has(hit.prop)) {
      const b = { element: el, property: hit.prop, state: hit.state, from: src }
      const named = (p, type, value) => { if (!tokens.has(p)) put(p, type, 'light', value, src); return `{${p}}` }
      if (r.gtc) b.token = `{${r.gtc.path}}`
      else if (hit.prop === 'font-weight') {
        const n = parseInt(r.value ?? hit.value, 10)
        if (!isNaN(n)) b.token = `{${putGlobal(`global.typography.font-weight.${n}`, 'fontWeight', n, src)}}`
      } else if (hit.prop === 'opacity') {
        const n = parseFloat(r.value ?? hit.value)
        if (!isNaN(n)) b.token = `{${globalOpacity(Math.round((n > 1 ? n / 100 : n) * 100), src)}}`
      } else if (hit.prop === 'font-size' || hit.prop === 'letter-spacing') {
        if (rawPx != null) b.token = `{${globalDim(hit.prop, rawPx, src)}}`
      } else if (hit.prop === 'line-height') {
        // 1.25 and calc(1.25 / 0.875) are ratios (number); 20px, 1.5rem and spacing-based values are lengths
        const raw = deep(hit.value, hit.mode)?.raw
        const rr = raw != null ? resolve(raw, hit.mode) : null
        const n = rr && (rr.calcPx ?? (/^-?[\d.]+(px|rem|em)?$/.test(rr.value ?? '') ? toPx(rr.value) : null))
        if (n == null) b.value = String(r.value ?? hit.value).slice(0, 120)
        else if (/px|rem|em|var\(/.test(raw)) b.token = `{${globalDim('line-height', n, src)}}`
        else b.token = `{${putGlobal(`global.typography.line-height.${fmtNum(n).replace('.', '-')}`, 'number', +fmtNum(n), src)}}`
      } else if (hit.prop === 'z-index') {
        const n = parseInt(r.value ?? hit.value, 10)
        if (!isNaN(n)) b.token = `{${putGlobal(`global.z-index.${n}`, 'number', n, src)}}`
      } else if (hit.prop === 'transition-duration') {
        const v = String(r.value ?? hit.value)
        // factual key in ms: 150ms and 0.15s are one step, global.motion.duration.150
        const ms = fmtNum(parseFloat(v) * (v.endsWith('ms') ? 1 : 1000))
        if (/^[\d.]+m?s$/.test(v)) b.token = `{${putGlobal(`global.motion.duration.${ms.replace('.', '-')}`, 'duration', `${ms}ms`, src)}}`
      } else if (hit.prop === 'transition-timing-function') {
        // the key is the codebase's own name (--ease-in, the default curve); a nameless curve stays a value
        const d = deep(hit.value, hit.mode), raw = d?.raw ?? ''
        const m = /^cubic-bezier\(([^)]+)\)$/.exec(raw)
        const curve = raw === 'linear' ? [0, 0, 1, 1] : m ? m[1].split(',').map(Number) : null
        const key = raw === 'linear' ? 'linear' : /^ease-/.test(d?.name ?? '') ? d.name : d?.name === 'default-transition-timing-function' ? 'default' : null
        if (key && curve?.length === 4 && !curve.some(isNaN)) b.token = named(`global.motion.easing.${key}`, 'cubicBezier', curve)
        else b.value = raw.slice(0, 120)
      } else if (hit.prop === '--shadow') {
        // keyed by the codebase's own step for now (shadow-sm), renumbered to elevation steps 1 … N below; an arbitrary shadow stays a value
        const key = hit.cls.split(':').pop().replace(/^shadow-?/, '') || 'default'
        const layers = parseShadow(deep(hit.value, hit.mode)?.raw ?? hit.value)
        if (layers && /^[\w-]+$/.test(key)) b.token = named(`global.effects.shadow.${key}`, 'shadow', layers)
        else b.value = String(hit.value).slice(0, 120)
      } else if (hit.prop === '--backdrop-blur') {
        const m = /^blur\((.+)\)$/.exec(String(hit.value).trim()), d = m && deep(m[1], hit.mode), px = d ? toPx(d.raw) : null
        if (px != null) b.token = `{${putGlobal(`global.effects.blur.${d.name?.replace(/^blur-?/, '') || fmtNum(px).replace('.', '-')}`, 'dimension', `${fmtNum(px)}px`, src)}}`
        else b.value = String(hit.value).slice(0, 120)
      } else if (hit.prop === 'border-style') {
        // `border` leaves the style to --tw-border-style, whose initial value is solid
        const kw = /^var\(\s*--tw-border-style\s*\)$/.test(String(hit.value).trim()) ? 'solid' : String(r.value ?? hit.value).trim()
        if (/^(solid|dashed|dotted|double)$/.test(kw)) b.token = `{${putGlobal(`global.border.style.${kw}`, 'strokeStyle', kw, src)}}`
        else b.value = kw.slice(0, 120)
      } else b.value = String(r.value ?? hit.value).slice(0, 120)
      const mint = MINT[hit.prop]
      if (mint && b.token && /^\{global\./.test(b.token) && !screen && el && el !== 'shared') {
        const g = b.token, type = tokens.get(g.slice(1, -1))?.type
        const name = (group, mid) => [group, el, mid, mint.id, hit.state].filter(Boolean).join('.')
        if (mint.group) {   // a look: one Theme token per variant, light / dark as the code has it
          for (const cl of classifiers) { put(name('theme', cl), type, hit.mode, g, src); b.token = `{${name('theme', cl)}}` }
        } else if (hit.mode === 'dark') {   // structure that switches on the theme: routed through Theme below
          const id = [mint.id, hit.state].filter(Boolean).join('.')
          darkDims.push({ el, id, alias: g, sized: attrs.some(at => at.size || at.rawSize), class: hit.cls, property: hit.prop, from: src })
          b.token = `{component.${el}.${id}}`
        } else for (const at of attrs) {
          const s = sizeSlot(at)
          put(name('component', s.variant), type, s.mode, g, src); b.token = `{${name('component', s.variant)}}`
        }
        if (b.token !== g) b.via = g
      }
      report.bindings.push(b)
      return
    }

    if (!UNMAPPED_OK.has(hit.prop))
      report.unmappable.push({ class: hit.cls, property: hit.prop, value: String(hit.value).slice(0, 120), from: src })
  }

  // a structural value with a dark variant: component.x.p → theme.x.p [light / dark] → global.
  // Limit: only an unsized token with a light value is routed; a dark value on a sized token, or with
  // no light counterpart, is listed in darkOnlyDimensions (a token holds one kind of mode)
  report.routedThroughTheme = []
  report.darkOnlyDimensions = []
  for (const d of darkDims) {
    const cp = `component.${d.el}.${d.id}`, tp = `theme.${d.el}.${d.id}`, c = tokens.get(cp)
    if (!c || d.sized || c.modes.size !== 1 || !c.modes.has('medium')) {
      report.darkOnlyDimensions.push({ el: d.el, dimId: d.id, class: d.class, property: d.property, from: d.from, why: c ? 'sized token' : 'no light value' })
      continue
    }
    if (c.modes.get('medium') !== `{${tp}}`) {
      put(tp, c.type, 'light', c.modes.get('medium'), d.from)
      c.modes.set('medium', `{${tp}}`)
      report.routedThroughTheme.push({ token: cp, through: tp })
    }
    put(tp, c.type, 'dark', d.alias, d.from)
  }

  // component tokens with size modes: always three (mirror medium, say so)
  for (const [p, t] of tokens) {
    if (!p.startsWith('component.')) continue
    const sized = [...t.modes.keys()].some(m => m !== 'medium' && SIZE_MODES.has(m))
    if (!sized) continue
    const med = t.modes.get('medium') ?? t.modes.get('small') ?? [...t.modes.values()][0]
    for (const need of ['small', 'medium', 'large']) {
      if (!t.modes.has(need)) { t.modes.set(need, med); report.filledModes.push({ token: p, mode: need, mirrored: med }) }
    }
  }

  // a Global last level that can't be the value is a step in order, never the value or its name:
  // custom colours light → dark (custom.1 … N), shadows and blurs low → high (shadow.1 … N, the article's shadow.1)
  const renumber = (prefix, rank) => {
    const keyed = [...tokens.keys()].filter(p => p.startsWith(prefix) && !p.slice(prefix.length).includes('.'))
      .sort((a, b) => rank(a) - rank(b))
    const to = new Map(keyed.map((p, i) => [p, prefix + (i + 1)]))
    if ([...to].every(([a, b]) => a === b)) return
    const re = new RegExp(prefix.replace(/\./g, '\\.') + '[\\w-]+', 'g')
    const swap = v => typeof v === 'string' ? v.replace(re, m => to.get(m) ?? m) : v
    const moved = new Map([...to].map(([from]) => [from, tokens.get(from)]))
    for (const from of to.keys()) tokens.delete(from)
    for (const [from, dest] of to) tokens.set(dest, moved.get(from))
    for (const t of tokens.values()) for (const [m, v] of t.modes) t.modes.set(m, swap(v))
    for (const [k, v] of Object.entries(report)) if (Array.isArray(v)) report[k] = JSON.parse(swap(JSON.stringify(v)))
  }
  {
    const lum = h => [1, 3, 5].reduce((s, i, k) => s + [0.2126, 0.7152, 0.0722][k] * parseInt(h.slice(i, i + 2), 16), 0)
    const light = p => tokens.get(p).modes.get('light')
    renumber('global.color.custom.', p => -lum(String(light(p))))
    // elevation: the deepest layer's offsetY + blur
    const lift = p => Math.max(0, ...[light(p)].flat().map(l => (parseFloat(l?.offsetY) || 0) + (parseFloat(l?.blur) || 0)))
    renumber('global.effects.shadow.', lift)
    renumber('global.effects.blur.', p => parseFloat(light(p)) || 0)
  }

  // a token nested under another token is invisible to DTCG walkers — give the
  // parent an explicit `default` Identifier (the repo's own -default convention)
  // Limit: O(n²) prefix scan; fine at <2k tokens
  {
    report.renamedDefault = []
    const names = [...tokens.keys()]
    for (const p of names) {
      if (names.some(q => q !== p && q.startsWith(p + '.'))) {
        if (!tokens.has(p + '.default')) {
          tokens.set(p + '.default', tokens.get(p))
          report.renamedDefault.push({ from: p, to: p + '.default' })
        } else report.conflicts.push({ token: p, mode: 'rename', kept: p + '.default', dropped: p })
        tokens.delete(p)
      }
    }
  }

  // near-duplicate colors (the drift finding)
  const colors = [...tokens].filter(([p, t]) => p.startsWith('global.color.') && !p.includes('.opacity.') && typeof t.modes.get('light') === 'string' && t.modes.get('light').startsWith('#'))
  for (let i = 0; i < colors.length; i++) {
    for (let j = i + 1; j < colors.length; j++) {
      const a = colors[i][1].modes.get('light'), b = colors[j][1].modes.get('light')
      if (a.length !== b.length) continue
      let d = 0
      for (let k = 1; k < 7; k += 2) d = Math.max(d, Math.abs(parseInt(a.slice(k, k + 2), 16) - parseInt(b.slice(k, k + 2), 16)))
      if (d > 0 && d <= 6) report.nearDuplicate.push({ a: colors[i][0], b: colors[j][0], values: `${a} / ${b}`, maxChannelDelta: d })
    }
  }
  // same class hit in light+dark (or repeated states) duplicates report rows — dedupe exact
  const dedupe = arr => { const seen = new Set(); return arr.filter(e => { const k = JSON.stringify(e); return seen.has(k) ? false : (seen.add(k), true) }) }
  report.unmappable = dedupe(report.unmappable)
  report.rawLiteral = dedupe(report.rawLiteral)
  report.unreachable = dedupe(report.unreachable)
  report.conflicts = dedupe(report.conflicts)
  // offScale repeats per source — one row per token+value, count kept, first source wins
  {
    const seen = new Map()
    report.offScale = report.offScale.filter(o => {
      const k = o.token + '|' + o.value
      if (seen.has(k)) { seen.get(k).count++; return false }
      o.count = 1; seen.set(k, o); return true
    })
  }
  return { tokens, report }
}
function bridgeCovers(r) {
  const n = r.varName || (r.colorMix && r.colorMix.inner.varName)
  return n ? SHADCN_BRIDGE[n] != null : false
}
function bridgeTokenFor(r) {
  const n = r.varName || (r.colorMix && r.colorMix.inner.varName)
  return n && SHADCN_BRIDGE[n] ? `{${SHADCN_BRIDGE[n]}}` : null
}
function guessProp(p) {
  if (/radius/.test(p)) return 'border-radius'
  if (/font-size/.test(p)) return 'font-size'
  if (/border/.test(p)) return 'border-width'
  return 'size'
}
function aliasType(own, target) {
  const t = target || ''
  if (t.includes('.opacity.')) return 'number'
  if (t.startsWith('global.color')) return 'color'
  if (t.includes('font-weight')) return 'fontWeight'
  if (t.includes('font-family')) return 'fontFamily'
  if (t.includes('duration')) return 'duration'
  if (t.includes('easing')) return 'cubicBezier'
  if (t.includes('shadow')) return 'shadow'
  if (t.includes('z-index')) return 'number'
  if (t.startsWith('global.') || t.startsWith('component.')) return 'dimension'
  if (own.startsWith('component.')) return 'dimension'   // component never carries looks
  if (/surface|\.text(\.|$)|border|icon|ring|fill|brand|danger|chart|outline/.test(own)) return 'color'
  return 'dimension'
}
function typeFor(p, v) {
  if (/\.opacity\./.test(p)) return 'number'
  if (p.includes('color') || (v && cssColorToHex(v))) return 'color'
  if (/font-weight/.test(p)) return 'fontWeight'
  if (/font-family/.test(p)) return 'fontFamily'
  if (/line-height/.test(p)) return typeof v === 'string' && toPx(v) != null ? 'dimension' : 'number'
  if (/duration/.test(p)) return 'duration'
  if (/easing|motion\.ease/.test(p)) return 'cubicBezier'
  if (/shadow/.test(p)) return 'shadow'
  if (/z-index/.test(p)) return 'number'
  if (v != null && toPx(v) != null) return 'dimension'
  return 'dimension'
}
function normalizeGlobal(p, v) {
  if (/\.opacity\./.test(p)) { const n = parseFloat(v); return isNaN(n) ? v : n > 1 ? n / 100 : n }
  const hex = cssColorToHex(v)
  if (hex) return hex
  const key = p.split('.').pop()
  if (/^\d+(\.\d+)?$/.test(key)) {                 // factual scale key — value must mirror it
    const px = toPx(v)
    if (px != null && typeFor(p, v) === 'dimension') return `${fmtNum(px)}px`
  }
  if (/font-weight/.test(p)) { const n = parseInt(v, 10); if (!isNaN(n)) return n }
  if (/line-height/.test(p) && /^[\d.]+$/.test(v)) return parseFloat(v)
  const px = toPx(v)
  if (px != null && !/line-height/.test(p)) return `${fmtNum(px)}px`
  return v
}

// =========================================================================
// Emit — DTCG tree, one file per scale/component, full name-path kept
// =========================================================================
const MODE_KEY = 'com.buninux.mode'   // $extensions key holding per-mode values
// internal values are CSS strings ("16px", "#0a0a0a"); the tree is written in DTCG 2025.10 shapes
function dtcg(type, v) {
  if (typeof v === 'string' && /^\{.+\}$/.test(v)) return v
  if (type === 'color' && typeof v === 'string') {
    const h = cssColorToHex(v)
    if (!h) return v
    const n = i => Math.round(parseInt(h.slice(i, i + 2), 16) / 255 * 1e4) / 1e4
    const a = h.length === 9 ? n(7) : 1
    return { colorSpace: 'srgb', components: [n(1), n(3), n(5)], ...(a < 1 ? { alpha: a } : {}), hex: h.slice(0, 7) }
  }
  if ((type === 'dimension' || type === 'duration') && typeof v === 'string') {
    const m = /^(-?[\d.]+)(px|rem|ms|s)$/.exec(v)
    return m ? { value: +m[1], unit: m[2] } : v
  }
  if (type === 'fontFamily' && typeof v === 'string' && v.includes(','))
    return v.split(',').map(s => s.trim().replace(/^["']|["']$/g, ''))
  if (type === 'shadow' && Array.isArray(v)) return v.map(l => dtcg('shadow', l))
  if (type === 'shadow' && v && typeof v === 'object')
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, k === 'inset' ? x : dtcg(k === 'color' ? 'color' : 'dimension', x)]))
  return v
}
// one token per line, groups indented (object values would otherwise run to twenty lines a token)
function dump(n, d = 0) {
  if (!n || typeof n !== 'object' || '$value' in n) return JSON.stringify(n)
  const pad = '  '.repeat(d + 1)
  return '{\n' + Object.entries(n).map(([k, v]) => `${pad}${JSON.stringify(k)}: ${dump(v, d + 1)}`).join(',\n') + '\n' + '  '.repeat(d) + '}'
}
function emit(tokens, report) {
  const files = new Map()   // relPath -> nested object
  const defaultOf = t => t.modes.get('light') ?? t.modes.get('medium') ?? [...t.modes.values()][0]
  for (const [p, t] of tokens) {
    const parts = p.split('.')
    const [group, scale] = parts
    if (!scale) continue
    const rel = `${group}/${scale}/${scale}.json`
    if (!files.has(rel)) files.set(rel, {})
    let node = files.get(rel)
    for (const seg of parts.slice(0, -1)) node = node[seg] ??= {}
    const leaf = parts[parts.length - 1]
    const entry = { $type: t.type, $value: dtcg(t.type, defaultOf(t)) }
    const modeKeys = [...t.modes.keys()]
    if (modeKeys.length > 1 || (modeKeys.length === 1 && modeKeys[0] !== 'light' && modeKeys[0] !== 'medium')) {
      entry.$extensions = { [MODE_KEY]: Object.fromEntries([...t.modes].map(([m, v]) => [m, dtcg(t.type, v)])) }
    }
    if (node[leaf] && node[leaf].$value !== undefined) {
      report.conflicts.push({ token: p, mode: 'emit', kept: 'existing node', dropped: 'duplicate path' })
      continue
    }
    node[leaf] = entry
  }
  fs.rmSync(OUT, { recursive: true, force: true })
  for (const [rel, obj] of files) {
    const f = path.join(OUT, rel)
    fs.mkdirSync(path.dirname(f), { recursive: true })
    fs.writeFileSync(f, dump(obj) + '\n')
  }
  fs.writeFileSync(path.join(OUT, '_import-report.json'), JSON.stringify(report, null, 2) + '\n')
  return files.size
}

// =========================================================================
// main
// =========================================================================
const inventory = scanClasses()
const candidates = [...inventory.classes.keys()]
if (!candidates.length) die('class scan found zero classes — is this the right repo?')
const css = await compileCss(candidates)
const compiled = walkCss(css, new Set(candidates))
// shadcn = its role vars exist. Read from the compiled CSS, not the entry file, so vars kept in
// an @imported file (a separate theme.css) count; build() reads this below.
const SHADCN = ['background', 'primary', 'color-background', 'color-primary'].some(v => compiled.vars.light.has(v))
const resolver = makeResolver(compiled.vars)
const { tokens, report } = build(inventory, compiled, resolver)
const nFiles = emit(tokens, report)

const counts = {
  tokens: tokens.size, files: nFiles, classes: inventory.classes.size, cssHits: compiled.hits.length,
  unreachable: report.unreachable.length, offScale: report.offScale.length,
  rawLiteral: report.rawLiteral.length, nearDuplicate: report.nearDuplicate.length,
  unnamedRole: report.unnamedRole.length, unmappable: report.unmappable.length,
  bindings: report.bindings.length, conflicts: report.conflicts.length,
  compoundVariants: report.compoundVariants.length, shadcn: SHADCN,
  components: report.elements.filter(e => e.kind !== 'screen').length,
  screens: report.elements.filter(e => e.kind === 'screen').length, screenColors: report.screenColors.length,
}
if (JSON_ONLY) console.log(JSON.stringify(counts))
else {
  console.log(`emitted ${tokens.size} tokens into ${nFiles} files under ${OUT}`)
  console.log(`shadcn detected: ${SHADCN}`)
  console.log('loss report: ' + path.join(OUT, '_import-report.json'))
  for (const k of ['unreachable', 'offScale', 'rawLiteral', 'nearDuplicate', 'unnamedRole', 'unmappable'])
    console.log(`  ${k}: ${counts[k]}`)
  console.log(`  bindings: ${counts.bindings}, conflicts: ${counts.conflicts}, compoundVariants: ${counts.compoundVariants}`)
  console.log(`  components: ${counts.components}, screens: ${counts.screens}, screenColors: ${counts.screenColors}`)
}
