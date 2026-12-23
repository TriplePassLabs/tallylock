// Runs a job off the page's own thread, so the page stays responsive on a large receipt (I-6).
// It makes no request of its own.

import { JOBS } from './jobs.js';
import { P_ec049db0 as PAGE } from './version.js';

self.postMessage({ ready: PAGE });
self.onmessage = async ({ data: { id, job, files } }) => {
  try {
    const done = await JOBS[job](files, (progress) => self.postMessage({ id, progress }));
    self.postMessage({ id, done });
  } catch (e) {
    self.postMessage({ id, error: String(e && e.message ? e.message : e) });
  }
};
