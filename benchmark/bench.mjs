// One command for the whole benchmark. `node bench.mjs` prints the commands; BENCHMARK.md explains them.
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { promisify, parseArgs } from 'node:util';
import { appendFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';

const MODEL = 'claude-sonnet-5-5'; // the model behind the charts. The short alias `sonnet` moves to newer models.
const SYSTEMS = { gtc: 'GTC', shadcn: 'shadcn', tailwind: 'Tailwind', stylex: 'StyleX', panda: 'Panda CSS', material: 'Material 3', openprops: 'Open Props' };
const TASK_IDS = ['neutral', 'primary', 'dark', 'brand', 'radius', 'card'];
const RELEASE = 'https://github.com/bunind/gtc-tokens/releases/download/benchmark-v1/';
const LIMIT = 15 * 60e3;           // an agent gets 15 minutes and $2 per run

const HERE = import.meta.dirname, DATA = join(HERE, 'data'), MINE = join(HERE, 'my-results.jsonl'), PATCHES = join(HERE, 'my-diffs');
// Outside this folder, so an agent does not see the grader or the results. The path is in the agent's context, so keep the name neutral.
const RUNS = process.env.BENCH_RUNS ?? '/tmp/bench-runs';
const HELP = `node bench.mjs <command> [options]

  setup            download the products and the recorded runs, and verify them
  score [file]     charts from the recorded runs, or from your own results file
  check            free: the untouched product must fail, a recorded pass must pass, a recorded fail must fail
  recheck          free: grade recorded runs again and compare the verdicts
  run              paid: ${MODEL} in your Claude Code, graded and added to my-results.jsonl
  prepare          make one fresh project for any agent and print its prompt
  grade <folder>   grade the project an agent has finished

  --systems a,b    ${Object.keys(SYSTEMS).join(', ')}
  --tasks a,b      ${TASK_IDS.join(', ')}
  --n 10           runs per system and task (default: run 10, recheck 1)
  --jobs 2         runs at the same time
  --skills DIR     prepare: where your agent loads project skills (default .claude/skills)
  --model NAME     grade: the model you used
  --cost 0.21      grade: what the run cost in USD`;

const { values: o, positionals: [command, arg] } = parseArgs({ allowPositionals: true, options: {
  systems: { type: 'string' }, tasks: { type: 'string' }, n: { type: 'string' }, jobs: { type: 'string' },
  skills: { type: 'string', default: '.claude/skills' }, model: { type: 'string' }, cost: { type: 'string' } } });
const die = message => { console.error(message); process.exit(1); };
const sh = promisify(execFile), big = { maxBuffer: 1 << 28 };
const count = (value, fallback) => { const n = Number(value ?? fallback); if (!Number.isInteger(n) || n < 1) die(`Not a whole number above 0: ${value}`); return n; };
const pick = (value, all, fallback) => {
  const xs = value?.split(',') ?? fallback, bad = xs.filter(x => !all.includes(x));
  if (bad.length) die(`Unknown: ${bad.join(', ')}. Use: ${all.join(', ')}`);
  return xs;
};
const systemsOr = fallback => pick(o.systems, Object.keys(SYSTEMS), fallback), tasksOr = fallback => pick(o.tasks, TASK_IDS, fallback);
const lines = file => readFileSync(file, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l));
const recorded = () => lines(join(DATA, 'results.jsonl'));
const grader = () => import('./grader.mjs');
const tasks = Object.fromEntries(JSON.parse(readFileSync(join(HERE, 'tasks.json'), 'utf8')).map(t => [t.id, t]));
const prompt = task => `This folder holds a small website (its HTML pages) and their styles. Task: ${tasks[task].prompt}
Keep every data-t attribute. The page builds with \`npm run build\`. Work only inside this folder.`;

// GTC changed while the benchmark ran, so each task has its own GTC version.
const productOf = (system, task) => system === 'gtc' ? `gtc-${tasks[task].gtc}` : system;
const untouched = product => join(DATA, 'products', product);
const clean = product => join(DATA, 'clean', product); // the same pages without hand-written values
const git = (dir, ...args) => sh('git', ['-c', 'user.name=bench', '-c', 'user.email=bench@local', '-c', 'core.autocrlf=false',
  '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...args], { cwd: dir, ...big });

// The systems' build tools resolve from node_modules one folder above each run.
function runsFolder() {
  if (!existsSync(join(DATA, 'products'))) die('Run `node bench.mjs setup` first.');
  const link = join(RUNS, 'node_modules'), target = join(HERE, 'node_modules');
  if (!existsSync(target)) die('Run `npm ci` first.');
  mkdirSync(RUNS, { recursive: true });
  try { symlinkSync(target, link); } catch (e) { if (e.code !== 'EEXIST') throw e; }
  if (!existsSync(link) || realpathSync(link) !== realpathSync(target)) die(`${link} belongs to something else. Set BENCH_RUNS to an empty folder.`);
}
async function freshProject(system, task, dir, skills) {
  cpSync(untouched(productOf(system, task)), dir, { recursive: true });
  if (system === 'gtc') cpSync(join(DATA, 'skills', tasks[task].gtc), join(dir, skills, 'gtc-tokens'), { recursive: true });
  await git(dir, 'init', '-q');
  writeFileSync(join(dir, '.git', 'info', 'exclude'), `node_modules\n__pycache__\n${skills.split('/')[0]}\n`);
  await git(dir, 'add', '-A');
  await git(dir, 'commit', '-qm', 'start');
  return (await git(dir, 'rev-parse', 'HEAD')).stdout.trim();
}
async function buildAndGrade(dir, product, task) {
  try { await sh('npm', ['run', 'build'], { cwd: dir, ...big }); }
  catch (e) { return [`build failed: ${String(e.stderr || e.message).slice(0, 200)}`]; }
  return (await grader()).grade(dir, untouched(product), clean(product), task);
}
async function regrade(row) {
  const dir = mkdtempSync(join(RUNS, 'recheck-')), patch = join(DATA, 'diffs', row.id + '.patch');
  try {
    cpSync(untouched(row.product), dir, { recursive: true });
    await git(dir, 'init', '-q');
    if (readFileSync(patch).length) await git(dir, 'apply', '--whitespace=nowarn', patch);
    const fails = await buildAndGrade(dir, row.product, row.task);
    return { fails, same: !fails.length === row.pass };
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
async function saveRun(row, dir, start) {
  mkdirSync(PATCHES, { recursive: true });
  await git(dir, 'add', '-A');
  writeFileSync(join(PATCHES, row.id + '.patch'), (await git(dir, 'diff', '--cached', '--binary', start)).stdout);
  appendFileSync(MINE, JSON.stringify(row) + '\n');
}
const pool = (jobs, queue) => Promise.all(Array.from({ length: jobs }, async () => { while (queue.length) await queue.shift()(); }));
const show = (row, extra = '') => console.log([`${row.pass ? 'PASS' : 'FAIL'}  ${row.id} ${extra}`, ...row.fails.slice(0, 3)].join('\n      '));

const COMMANDS = {
  async setup() {
    const [sum, name] = readFileSync(join(HERE, 'data.sha256'), 'utf8').trim().split(/\s+/);
    let file = arg && resolve(arg);
    if (!file) {
      const r = await fetch(RELEASE + name);
      if (!r.ok) die(`Download failed: ${r.status} ${RELEASE + name}`);
      file = join(mkdtempSync(join(tmpdir(), 'bench-')), name);
      writeFileSync(file, Buffer.from(await r.arrayBuffer()));
    }
    const got = createHash('sha256').update(readFileSync(file)).digest('hex');
    if (got !== sum) die(`Checksum does not match, nothing was unpacked.\n  want ${sum}\n  got  ${got}`);
    rmSync(DATA, { recursive: true, force: true });
    mkdirSync(DATA);
    await sh('tar', ['-xzf', file, '-C', DATA]);
    if (!arg) rmSync(dirname(file), { recursive: true });
    console.log(`Checksum OK. ${recorded().length} recorded runs are ready in data/.`);
  },

  async score() {
    const file = arg ?? join(DATA, 'results.jsonl');
    if (!existsSync(file)) die(arg ? `No such file: ${arg}` : 'Run `node bench.mjs setup` first.');
    const rows = lines(file), ran = TASK_IDS.filter(t => rows.some(r => r.task === t));
    const cell = rs => {
      if (!rs.length) return '-';
      const ok = rs.filter(r => r.pass).length, priced = rs.every(r => typeof r.cost_usd === 'number'), usd = rs.reduce((a, r) => a + (r.cost_usd ?? 0), 0);
      return `${ok}/${rs.length}${priced && ok ? ` $${(usd / ok).toFixed(3)}` : ''}`;
    };
    for (const model of new Set(rows.map(r => r.model))) {
      const table = {};
      for (const [id, name] of Object.entries(SYSTEMS)) {
        const rs = rows.filter(r => r.system === id && r.model === model);
        if (rs.length) table[name] = { ...Object.fromEntries(ran.map(t => [t, cell(rs.filter(r => r.task === t))])), all: cell(rs) };
      }
      console.log(`${model}: correct changes, and AI cost per correct change`);
      console.table(table);
    }
  },

  async check() {
    runsFolder();
    let bad = 0;
    const say = (ok, text) => { bad += !ok; console.log(`${ok ? 'OK ' : 'BAD'}  ${text}`); };
    for (const task of tasksOr(['primary'])) for (const system of systemsOr(['gtc'])) {
      const product = productOf(system, task), p = untouched(product), fails = await (await grader()).grade(p, p, clean(product), task);
      say(fails.length, `${system} ${task}: untouched product ${fails.length ? 'fails' : 'PASSES'}`);
      for (const pass of [true, false]) {
        const row = recorded().find(r => r.system === system && r.task === task && r.pass === pass);
        if (!row) continue;
        const again = await regrade(row);
        say(again.same, `${system} ${task}: recorded ${pass ? 'pass' : 'fail'} ${again.fails.length ? 'fails' : 'passes'}`);
      }
    }
    if (bad) process.exitCode = 1;
  },

  async recheck() {
    runsFolder();
    const all = recorded(), n = count(o.n, 1), queue = [];
    let same = 0, total = 0;
    for (const task of tasksOr(['primary'])) for (const system of systemsOr(Object.keys(SYSTEMS))) {
      const rows = all.filter(r => r.system === system && r.task === task).map(r => [Math.random(), r]).sort((a, b) => a[0] - b[0]).slice(0, n);
      for (const [, row] of rows) queue.push(async () => {
        const again = await regrade(row);
        total++; same += again.same;
        console.log(`${again.same ? 'SAME     ' : 'DIFFERENT'}  ${row.id}: recorded ${row.pass ? 'pass' : 'fail'}, now ${again.fails.length ? 'fail' : 'pass'}`);
      });
    }
    await pool(count(o.jobs, 2), queue);
    console.log(`${same} of ${total} verdicts are the same.`);
    if (same !== total) process.exitCode = 1;
  },

  async run() {
    runsFolder();
    // Settings of the session you start this from (effort, model, parent session) must not reach the agent. Sign-in and provider settings stay.
    const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => /^CLAUDE_CODE_(OAUTH_TOKEN|USE_|SKIP_)/.test(k)
      || !/^(CLAUDECODE|CLAUDE_(EFFORT|PID)|CLAUDE_CODE_.*|ANTHROPIC_(MODEL|DEFAULT_.*|SMALL_.*)|MAX_THINKING_TOKENS)$/.test(k)));
    env.DISABLE_AUTOUPDATER = '1';
    const version = await sh('claude', ['--version'], { env }).then(r => r.stdout.trim().split(' ')[0], () => die('Claude Code is not installed: https://claude.com/claude-code'));
    const queue = [];
    let stop = '';
    for (let run = 1; run <= count(o.n, 10); run++) for (const task of tasksOr(TASK_IDS)) for (const system of systemsOr(['gtc', 'shadcn'])) queue.push(async () => {
      if (stop) return;
      const id = `${system}-${task}-${run}-${Date.now()}`, dir = join(RUNS, id), start = await freshProject(system, task, dir, '.claude/skills'), t0 = Date.now();
      const out = await sh('claude', ['-p', prompt(task), '--output-format', 'stream-json', '--verbose', '--model', MODEL, '--permission-mode', 'bypassPermissions',
        '--settings', '{"disableAllHooks":true}', '--no-session-persistence', '--setting-sources', 'project,local', '--max-budget-usd', '2'],
      { cwd: dir, env, timeout: LIMIT, ...big }).then(r => r.stdout, e => String(e.stdout ?? ''));
      const wall_ms = Date.now() - t0;
      const events = out.split('\n').flatMap(l => { try { return [JSON.parse(l)]; } catch { return []; } });
      const r = events.findLast(e => e.type === 'result'), u = r?.usage ?? {}, used = Object.keys(r?.modelUsage ?? {}).join(',');
      // No answer (limit, sign-in, network) or another model is not a result, so it is not recorded. Running out of time or budget is a result.
      const ended = r ? !r.is_error || r.subtype === 'error_max_budget_usd' : wall_ms >= LIMIT;
      if (!ended) { stop ||= `Stopped. ${id} is not recorded: ${r?.result ?? 'Claude Code gave no result'}`; return; }
      if (r && used !== MODEL) { stop ||= `Stopped. ${id} is not recorded: it used ${used || 'an unknown model'}, not ${MODEL}`; return; }
      const gradeIt = () => buildAndGrade(dir, productOf(system, task), task);
      let fails;
      try { fails = await gradeIt().catch(gradeIt); } // the browser can time out on a busy machine: that is never the agent's failure
      catch (e) { stop ||= `Stopped. ${id} is not recorded, the grader could not finish: ${e.message}\nThe finished project is still in ${dir}`; return; }
      const row = { id, system, task, run, product: productOf(system, task), model: MODEL, agent: `Claude Code ${version}`, pass: !fails.length, fails,
        cost_usd: r?.total_cost_usd ?? null, turns: r?.num_turns, wall_ms, input_tokens: u.input_tokens, cache_write_tokens: u.cache_creation_input_tokens,
        cache_read_tokens: u.cache_read_input_tokens, output_tokens: u.output_tokens };
      await saveRun(row, dir, start);
      show(row, `$${(row.cost_usd ?? 0).toFixed(3)} ${Math.round(wall_ms / 1000)}s`);
      rmSync(dir, { recursive: true });
    });
    console.log(`${queue.length} paid runs with ${MODEL} in Claude Code ${version}. Results go to ${basename(MINE)}.`);
    await pool(count(o.jobs, 2), queue);
    if (stop) { console.error(stop); process.exitCode = 1; }
  },

  async prepare() {
    runsFolder();
    const [task] = tasksOr(['primary']), [system] = systemsOr(['gtc']);
    if (/^\/|\.\.|^$/.test(o.skills)) die('--skills is a folder inside the project, for example .agents/skills');
    const id = `${system}-${task}-${Date.now()}`, dir = join(RUNS, id), start = await freshProject(system, task, dir, o.skills);
    mkdirSync(PATCHES, { recursive: true });
    writeFileSync(join(PATCHES, id + '.json'), JSON.stringify({ id, system, task, product: productOf(system, task), start })); // kept out of the agent's folder
    console.log(`Open a new session of your agent in this folder:\n\n${dir}\n`);
    if (system === 'gtc') console.log(`The GTC skill is in ${o.skills}/gtc-tokens. If your agent loads skills from another folder, prepare again with --skills.\n`);
    console.log(`Paste this prompt and send nothing else:\n\n${prompt(task)}\n\nWhen the agent stops:\n\nnode bench.mjs grade ${dir} --model NAME --cost USD`);
  },

  async grade() {
    if (!arg) die('Which folder? node bench.mjs grade <folder>');
    const dir = resolve(arg), note = join(PATCHES, basename(dir) + '.json'), cost = o.cost === undefined ? null : Number(o.cost);
    if (!existsSync(note)) die('This folder was not made by `prepare`, or it is already graded.');
    if (Number.isNaN(cost)) die('--cost is a number in USD, for example 0.21');
    const { start, ...about } = JSON.parse(readFileSync(note, 'utf8')), fails = await buildAndGrade(dir, about.product, about.task);
    const row = { ...about, model: o.model ?? 'unnamed model', pass: !fails.length, fails, cost_usd: cost };
    await saveRun(row, dir, start);
    rmSync(note);
    show(row);
  },
};

if (!COMMANDS[command]) { console.log(HELP); process.exit(command ? 1 : 0); }
try { await COMMANDS[command](); } finally { if (['check', 'recheck', 'run', 'grade'].includes(command)) await (await grader()).close(); }
