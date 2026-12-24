// Hands a job to the worker and its progress back to the page.

import { JOBS } from './jobs.js';

const START_MS = 4000;
const QUIET_MS = 20000;
const waiting = new Map();
let worker = null;
let ready = null;
let last = 0;
let quiet = null;

// While a job waits, the worker must say something from time to time. One that hangs is given up.
function heard() {
  clearTimeout(quiet);
  if (waiting.size) quiet = setTimeout(stop, QUIET_MS);
}

// Without a working worker, every waiting job runs here on the page instead.
function stop() {
  clearTimeout(quiet);
  if (worker !== null) worker.terminate();
  worker = null;
  const jobs = [...waiting.values()];
  waiting.clear();
  for (const { here } of jobs) here();
}

// The worker starts with the page, so a check still works when the network goes away later. One of another version
// (version.js) is not asked.
export function startWorker(page) {
  if (typeof Worker === 'undefined') return;
  worker = new Worker('worker.js', { type: 'module' });
  worker.onerror = stop;
  ready = new Promise((resolve) => {
    worker.onmessage = ({ data }) => {
      if (data.ready) {
        resolve(data.ready === page);
        return;
      }
      const w = waiting.get(data.id);
      if (!w) return;
      if (data.progress !== undefined) {
        w.progress(data.progress);
        heard();
        return;
      }
      waiting.delete(data.id);
      heard();
      if (data.error !== undefined) w.reject(new Error(data.error));
      else w.resolve(data.done);
    };
  });
}

// job: 'check' with one file or 'compare' with two, as Uint8Arrays. Without a worker, or when it does
// not start, is of another version or falls silent, the same code runs here.
export async function runJob(job, files, progress) {
  const here = () => JOBS[job](files, progress);
  if (worker !== null && !(await Promise.race([ready, new Promise((resolve) => { setTimeout(resolve, START_MS, false); })]))) stop();
  if (worker === null) return here();
  return new Promise((resolve, reject) => {
    const id = last += 1;
    waiting.set(id, { resolve, reject, progress, here: () => here().then(resolve, reject) });
    worker.postMessage({ id, job, files });
    heard();
  });
}
export const P_808639c2 = true; // see version.js
