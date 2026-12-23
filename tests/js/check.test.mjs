// I-6: the worker does the long jobs, and a worker that fails, never starts or is of another version does not stop a check.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const SAMPLE = new Uint8Array(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify', 'sample.tallylock.json')));
const { JOBS } = await import('../../web/verify/jobs.js');
const [PAGE] = Object.values(await import('../../web/verify/version.js'));
let made = null;
class FakeWorker {
  constructor(url, opts) {
    assert.deepEqual([url, opts], ['worker.js', { type: 'module' }]);
    this.jobs = [];
    made = this;
  }
  postMessage(m) { this.jobs.push(m); }
  terminate() { this.ended = true; }
  say(data) { this.onmessage({ data: structuredClone(data) }); }
}
let round = 0;
// A fresh copy of the module with its own worker.
async function fresh() {
  globalThis.Worker = FakeWorker;
  round += 1;
  const m = await import(`../../web/verify/check.js?${round}`);
  m.startWorker(PAGE);
  delete globalThis.Worker;
  return m;
}
const turn = () => new Promise((r) => { setTimeout(r, 5); });

test('a job goes to the worker, and answers go to the job that asked', async () => {
  const { runJob } = await fresh();
  made.say({ ready: PAGE });
  const steps = [];
  const a = runJob('check', [SAMPLE], (x) => steps.push(x));
  const b = runJob('compare', [SAMPLE, SAMPLE], () => assert.fail('not its progress'));
  await turn();
  assert.deepEqual(made.jobs.map((j) => [j.id, j.job]), [[1, 'check'], [2, 'compare']]);
  made.say({ id: 1, progress: 0.5 });
  made.say({ id: 2, error: 'no' });
  made.say({ id: 1, done: { x: 1 } });
  made.say({ id: 1, done: { x: 2 } });
  assert.deepEqual([await a, steps], [{ x: 1 }, [0.5]]);
  await assert.rejects(b, /^Error: no$/);
});

test('a worker that breaks: the job runs on the page', async () => {
  const { runJob } = await fresh();
  made.say({ ready: PAGE });
  const a = runJob('check', [SAMPLE], () => {});
  await turn();
  made.onerror();
  assert.equal((await a).integrity, 'intact');
  assert.equal(made.ended, true);
  assert.equal((await runJob('check', [SAMPLE], () => {})).claim, 'match');
});

test('a worker of another version gets no job', async () => {
  for (const ready of ['P_00000000', true]) {
    const { runJob } = await fresh();
    made.say({ ready });
    assert.equal((await runJob('check', [SAMPLE], () => {})).integrity, 'intact');
    assert.deepEqual([made.ended, made.jobs], [true, []]);
  }
});

test('a worker that never starts: the job runs on the page after a short wait', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { runJob } = await fresh();
  const a = runJob('check', [SAMPLE], () => {});
  t.mock.timers.tick(4001);
  assert.equal((await a).integrity, 'intact');
  assert.deepEqual([made.ended, made.jobs], [true, []]);
});

test('a worker that starts and then never answers: the job runs on the page', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const settle = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); };
  const { runJob } = await fresh();
  made.say({ ready: PAGE });
  let answer = null;
  const a = runJob('check', [SAMPLE], () => {}).then((r) => { answer = r; });
  await settle();
  assert.equal(made.jobs.length, 1);
  // Progress starts the wait again, also for a second job behind the first.
  t.mock.timers.tick(19000);
  made.say({ id: 1, progress: 0.2 });
  const b = runJob('check', [SAMPLE], () => {});
  await settle();
  t.mock.timers.tick(19000);
  await settle();
  assert.deepEqual([answer, made.ended], [null, undefined]);
  t.mock.timers.tick(1001);
  await a;
  assert.deepEqual([answer.integrity, (await b).integrity, made.ended], ['intact', 'intact', true]);
  // Later jobs do not wait for it again.
  assert.equal((await runJob('check', [SAMPLE], () => {})).integrity, 'intact');
});

test('a worker that has answered is not given up while it has nothing to do', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { runJob } = await fresh();
  made.say({ ready: PAGE });
  const a = runJob('check', [SAMPLE], () => {});
  for (let i = 0; i < 10; i++) await Promise.resolve();
  made.say({ id: 1, done: { x: 1 } });
  assert.deepEqual(await a, { x: 1 });
  t.mock.timers.tick(100000);
  assert.equal(made.ended, undefined);
});

test('worker.js runs both jobs and reports progress, results and errors as data', async () => {
  const sent = [];
  globalThis.self = { postMessage: (m) => sent.push(structuredClone(m)) };
  await import('../../web/verify/worker.js');
  assert.deepEqual(sent, [{ ready: PAGE }]);
  await self.onmessage({ data: { id: 7, job: 'check', files: [SAMPLE] } });
  const done = sent.at(-1);
  assert.deepEqual([done.id, done.done.integrity, done.done.signed_label, done.done.evidence], [7, 'intact', false, null]);
  const steps = sent.filter((m) => m.progress !== undefined).map((m) => m.progress);
  assert.ok(steps.length > 5 && steps.every((x, i) => x > 0 && x < 1 && (i === 0 || x >= steps[i - 1])), steps.join());
  await self.onmessage({ data: { id: 8, job: 'compare', files: [SAMPLE, SAMPLE] } });
  assert.equal(sent.at(-1).done.reason, 'no_lock');
  await self.onmessage({ data: { id: 9, job: 'check', files: null } });
  assert.equal(typeof sent.at(-1).error, 'string');
  delete globalThis.self;
  assert.equal(typeof JOBS.check, 'function');
});
