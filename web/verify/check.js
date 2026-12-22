// Hands a job to the worker and its progress back to the page.

import { JOBS } from './jobs.js';

const waiting = new Map();
let worker = null;
let last = 0;

function stopped() {
  worker = null;
  for (const { retry } of waiting.values()) retry();
  waiting.clear();
}

// The worker starts with the page, so a check still works when the network goes away later.
export function startWorker() {
  if (typeof Worker === 'undefined') return;
  worker = new Worker('worker.js', { type: 'module' });
  worker.onerror = stopped;
  worker.onmessage = ({ data }) => {
    const w = waiting.get(data.id);
    if (!w) return;
    if (data.progress !== undefined) {
      w.progress(data.progress);
      return;
    }
    waiting.delete(data.id);
    if (data.error !== undefined) w.reject(new Error(data.error));
    else w.resolve(data.done);
  };
}

// job: 'check' with one file or 'compare' with two, as Uint8Arrays. Without a worker, or when it
// could not start, the same code runs here.
export function runJob(job, files, progress) {
  const here = () => JOBS[job](files, progress);
  if (worker === null) return here();
  return new Promise((resolve, reject) => {
    const id = last += 1;
    waiting.set(id, { resolve, reject, progress, retry: () => resolve(here()) });
    worker.postMessage({ id, job, files });
  });
}
