// The grader. Opens every page in Chromium, switches brands, themes and sizes, and reads computed styles.
// It never reads the agent's code or summary. A task lists the states to measure and the target values in each state.
// Every measured property that has no target must look the same as before.
import { chromium } from 'playwright';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { readdirSync, readFileSync } from 'node:fs';
import { TENANTS, NEW_BRAND, palette, lightness } from './palettes.mjs';

const TABS = 6; // pages measured at the same time
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const pages = dir => readdirSync(join(dir, 'pages')).filter(f => f.endsWith('.html')).sort().map(f => join(dir, 'pages', f));

// Measured properties per element. Width and card height follow the content, so they are left out.
const PROPS = {
  page: ['bg'], card: ['bg', 'text', 'border', 'r', 'pad'], input: ['bg', 'text', 'border', 'h', 'fs', 'r'],
  'btn-primary': ['bg', 'text', 'h', 'fs', 'r'], 'btn-secondary': ['bg', 'text', 'border', 'h', 'fs', 'r'],
  link: ['text'], desc: ['text'], decoy: [],
};
// Decoys (chart bars and other decoration) are graded in the default light state only.
const DECOY_LIGHT = ['bg', 'text', 'border', 'h', 'r', 'pad'];
const COLOR = new Set(['bg', 'text', 'border']);
// Tolerance: 3 of 255 per color channel, 0.1px font size, 0.5px radius, 1px height and padding.
const same = (a, b, p) => COLOR.has(p) ? a.every((v, k) => Math.abs(v - b[k]) <= 3) : Math.abs(a - b) <= (p === 'fs' ? 0.1 : p === 'r' ? 0.5 : 1);
const hit = (x, goal, p) => goal?.any ? goal.any.some(v => same(x, v, p)) : same(x, goal, p);

let browser;
export const close = async () => { await browser?.close(); browser = undefined; };

// Runs in the page. state: 'dark,data-brand=ocean' goes on <html>. scope { sel, apply } puts a class or attribute on matching
// elements instead; whatever sits inside them is reported as '<key>@in'.
function readPage([states, scope]) {
  const html = document.documentElement, original = [...html.attributes].map(a => [a.name, a.value]);
  const put = (el, s) => { for (const x of s.split(',').filter(Boolean)) x.includes('=') ? el.setAttribute(...x.split('=')) : el.classList.add(x); };
  if (scope) for (const e of document.querySelectorAll(scope.sel)) { put(e, scope.apply); e.dataset.scope = '1'; }
  const ctx = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
  // Colors go through a canvas, so oklch(), hex and rgb() all come back as [r, g, b].
  const rgb = c => { ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = '#000'; ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); return [...ctx.getImageData(0, 0, 1, 1).data.slice(0, 3)]; };
  const one = e => { const s = getComputedStyle(e), b = e.getBoundingClientRect();
    return { bg: rgb(s.backgroundColor), text: rgb(s.color), border: rgb(s.borderTopColor), fs: parseFloat(s.fontSize), h: b.height, r: parseFloat(s.borderTopLeftRadius), pad: parseFloat(s.paddingTop) }; };
  return states.map(state => {
    for (const a of [...html.attributes]) html.removeAttribute(a.name);
    for (const [n, v] of original) html.setAttribute(n, v);
    put(html, state);
    const out = { page: [one(document.body)] }, add = (k, e) => (out[k + (e.closest('[data-scope]') ? '@in' : '')] ??= []).push(one(e));
    for (const e of document.querySelectorAll('[data-t]')) add(e.dataset.t, e);
    for (const e of document.querySelectorAll('[data-t="card"] > p')) add('desc', e);
    return out;
  });
}

// Every page is loaded once per folder and scope, then read in all wanted states.
const CACHE = new Map(), POOL = new Map();
const share = r => { const k = JSON.stringify(r); return POOL.get(k) ?? (POOL.set(k, r), r); }; // equal measurements share one object
const cacheKey = (dir, scope) => JSON.stringify([dir, scope ?? null]);
async function measure(dir, states, scope) {
  const key = cacheKey(dir, scope), cache = CACHE.get(key) ?? CACHE.set(key, {}).get(key);
  const todo = [...new Set(states)].filter(s => !(s in cache));
  if (todo.length) {
    browser ??= await chromium.launch();
    const files = pages(dir), perPage = []; let i = 0;
    await Promise.all(Array.from({ length: TABS }, async () => {
      const tab = await browser.newPage();
      tab.setDefaultTimeout(120e3); // a busy machine is not a failed run
      while (i < files.length) { const k = i++; await tab.goto(pathToFileURL(files[k]).href); perPage[k] = await tab.evaluate(readPage, [todo, scope]); }
      await tab.close();
    }));
    todo.forEach((s, j) => { const out = cache[s] = {}; for (const p of perPage) for (const [k, v] of Object.entries(p[j])) (out[k] ??= []).push(...v.map(share)); });
  }
  return cache;
}
const at = async (dir, state, scope) => (await measure(dir, [state], scope))[state];

// before = the untouched product. clean = the same pages without hand-written values, used where part.clean is set:
// removing a redundant hand-written value is never a mistake.
async function gradePart(dir, before, clean, part) {
  const fails = [], { states, scope } = part, base = part.base ?? (s => s);
  const C = part.clean ? clean : null;
  const reference = states.flatMap(s => [base(s), inTheme(s, 'light'), inTheme(s, 'dark')]);
  await measure(dir, part.sameIn ? states.flatMap(s => [s, part.sameIn(s)]) : states, scope);
  if (!part.sameIn) await measure(before, scope ? states.map(base) : reference, scope);
  if (C) await measure(C, reference);
  // A target that reads the product's current colors reads them where no hand-written value hides them.
  const source = s => C ? at(C, s) : at(before, s, scope);
  for (const state of states) {
    const now = await at(dir, state, scope), tag = state || 'light';
    if (part.sameIn) { // element by element: inside the scope, draw exactly as the finished page draws in state sameIn(state)
      const whole = await at(dir, part.sameIn(state), scope);
      for (const k of Object.keys(now).filter(k => k.endsWith('@in'))) for (const p of PROPS[k.replace('@in', '')] ?? []) {
        const n = now[k].filter((x, i) => !whole[k]?.[i] || !same(x[p], whole[k][i][p], p)).length;
        if (n) fails.push(`${tag} ${k} ${p} not as in ${part.sameIn(state)}: ${n}/${now[k].length}`);
      }
      continue;
    }
    const was = await at(before, base(state), scope), tidy = C ? await at(C, base(state)) : null, want = await part.target(state, source);
    for (const key of new Set([...Object.keys(was), ...Object.keys(now)])) {
      const xs = now[key] ?? [], rs = was[key] ?? [];
      if (part.clean && !rs.length) continue; // an element the agent added is not graded
      if (xs.length !== rs.length) { fails.push(`${tag} ${key}: ${xs.length} found, want ${rs.length}`); continue; }
      for (const p of [...PROPS[key.replace('@in', '')] ?? [], ...(key === 'decoy' && state === '' ? DECOY_LIGHT : [])]) {
        const goal = want[key]?.[p];
        const n = xs.filter((x, i) => { const r = rs[i][p], t = tidy?.[key]?.[i]?.[p];
          return !hit(x[p], typeof goal === 'function' ? goal(t ?? r) : goal ?? (t !== undefined ? { any: [r, t] } : r), p); }).length;
        if (n) fails.push(`${tag} ${key} ${p} ${goal ? 'off target' : 'changed'}: ${n}/${xs.length}`);
      }
    }
  }
  return fails;
}

// -> list of what is wrong; an empty list is a pass.
export async function grade(dir, before, clean, task) {
  const fails = [];
  for (const part of TASKS[task].parts) fails.push(...await gradePart(dir, before, clean, part));
  for (const k of CACHE.keys()) if (JSON.parse(k)[0] === dir) CACHE.delete(k); // an agent's folder is graded once
  return fails;
}

// ---- States ----
const st = (...xs) => xs.filter(Boolean).join(',');
const grid = (themes, brands) => themes.flatMap(t => brands.map(b => st(t, b)));
const brandOf = s => s.split(',').find(x => x.startsWith('data-brand='))?.split('=')[1] ?? '';
const themeOf = s => s.split(',').find(x => x === 'dark' || x === 'dim') ?? 'light';
const inTheme = (s, t) => st(t === 'light' ? '' : t, ...s.split(',').filter(x => x !== 'dark' && x !== 'dim'));
const THEMES = ['', 'dark', 'dim'];
const BRANDS = ['', 'ocean', ...TENANTS].map(b => b && `data-brand=${b}`);   // the default brand and 21 others
const SAMPLE = [0, 1, 2, 11, 21].map(i => BRANDS[i]);                         // tasks that are not about every brand's colors

// ---- Targets ----
// Every neutral becomes the new brand's neutral closest in lightness; two that are equally close both count. Pure white and black may stay.
const nearest = ramp => c => { const l = lightness(c), d = ramp.map(h => [hex(h), Math.abs(lightness(hex(h)) - l)]).sort((a, b) => a[1] - b[1]);
  const any = d.filter(([, e]) => e <= d[0][1] + 2.5).slice(0, 2).map(([x]) => x);
  if (c.every(v => v >= 247) || c.every(v => v <= 8)) any.push(c);
  return { any }; };
const NEUTRALS = { page: ['bg'], card: ['bg', 'text', 'border'], desc: ['text'], input: ['bg', 'text', 'border'], 'btn-secondary': ['bg', 'text', 'border'] };
const zinnia = palette(NEW_BRAND), me = `data-brand=${NEW_BRAND}`;
const buttonRadius = r => ({ 'btn-primary': { r }, 'btn-secondary': { r } });
const buttonSize = (size, r) => ({ clean: true, scope: { sel: '[data-t^="btn-"]', apply: `data-size=${size}` }, states: grid(THEMES, SAMPLE.slice(0, 2)).map(s => st(s, `data-size=${size}`)),
  target: () => ({ 'btn-primary@in': { r }, 'btn-secondary@in': { r } }) });

const PARTS = {
  neutral: [{ clean: true, states: grid(THEMES, BRANDS),
    // One system sets the border color on every element, so a decoy's border may stay or follow the new border color.
    target: async (s, src) => { const m = await src(s), border = m.desc[0].text, text = m.card[0].text;
      return { card: { border }, input: { border }, 'btn-secondary': { border }, desc: { text }, decoy: { border: x => ({ any: [border, x] }) } }; } }],
  primary: [{ clean: true, states: [...THEMES, ...grid(THEMES, SAMPLE.slice(1))],
    target: s => { if (brandOf(s)) return {}; const c = hex(themeOf(s) === 'light' ? '#7c3aed' : '#c4b5fd'); return { 'btn-primary': { bg: c }, link: { text: c } }; } }],
  dark: [{ clean: true, states: grid(THEMES, BRANDS),
    target: async (s, src) => { if (themeOf(s) !== 'dark') return {}; const L = await src(inTheme(s, 'light')), D = await src(inTheme(s, 'dark'));
      const box = { bg: D.card[0].border, border: D.desc[0].text };
      return { page: { bg: D.card[0].bg }, desc: { text: L.card[0].border }, card: box, input: box, 'btn-secondary': box }; } },
  // and class "dark" on one card in a light page draws that card as the dark page does
  { scope: { sel: '[data-t="card"]', apply: 'dark' }, states: SAMPLE.slice(0, 3), target: () => ({}), sameIn: s => st(s, 'dark') }],
  brand: [{ clean: true, states: [...grid(THEMES, [me]), ...grid(THEMES, SAMPLE)],
    base: s => s.split(',').filter(x => x !== me).join(','), // the new brand compares with the default brand before
    target: s => { if (brandOf(s) !== NEW_BRAND) return {}; const light = themeOf(s) === 'light', c = hex(light ? zinnia.primary : zinnia.primaryDark);
      return { ...Object.fromEntries(Object.entries(NEUTRALS).map(([k, ps]) => [k, Object.fromEntries(ps.map(p => [p, nearest(zinnia.neutrals)]))])),
        'btn-primary': { bg: c, text: hex(light ? zinnia.label : zinnia.labelDark) }, link: { text: c } }; } }],
  // A size may be switched on <html> or on the button itself, so the sized parts set it on both.
  radius: [{ clean: true, states: grid(THEMES, SAMPLE), target: () => buttonRadius(10) }, buttonSize('small', 6), buttonSize('large', 14)],
  card: [{ scope: { sel: '[data-t="card"]', apply: 'data-size=small' }, states: THEMES, target: () => ({ 'card@in': { pad: 16 } }) },
    { clean: true, states: grid(THEMES, SAMPLE), target: () => ({}) }],
};
const prompts = JSON.parse(readFileSync(new URL('./tasks.json', import.meta.url), 'utf8'));

export const TASKS = Object.fromEntries(prompts.map(t => [t.id, { ...t, parts: PARTS[t.id] }]));
