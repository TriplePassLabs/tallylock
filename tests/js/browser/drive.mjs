// Runs inside the page in Mobile Safari, added by server.mjs when the address holds ?drive=NAME, because
// no driver reaches every simulator. It uses the page the way a reader does (files into the inputs,
// clicks) and posts what it saw to /report. ios.mjs reads the reports.

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
async function until(fn, what, ms = 60000) {
  const end = performance.now() + ms;
  while (!fn()) {
    if (performance.now() > end) throw new Error(`waited for ${what}; status: ${$('status').textContent}`);
    await wait(15);
  }
}
const bytesOf = async (path) => new Uint8Array(await (await fetch(path)).arrayBuffer());
function give(input, bytes, name) {
  const list = new DataTransfer();
  list.items.add(new File([bytes], name, { type: 'application/json' }));
  $(input).files = list.files;
  $(input).dispatchEvent(new Event('change'));
}
async function check(bytes, name) {
  $('status').textContent = '';
  give('file', bytes, name);
  await until(() => $('status').textContent.startsWith('Checked'), name);
  return [$('result-title').textContent, document.querySelector('#row-integrity span').textContent, [...document.querySelectorAll('#row-time p')].map((e) => e.textContent)];
}

function layout() {
  const seen = (e) => e.getClientRects().length > 0;
  const width = document.documentElement.clientWidth;
  const box = (e) => e.getBoundingClientRect();
  // Of file text every letter must fit. Only a space at the end of a line may hang over the edge.
  const letterPast = (t) => [...t.data.matchAll(/\S/g)].some(({ index: i }) => {
    const r = document.createRange();
    r.setStart(t, i);
    r.setEnd(t, i + 1);
    return [...r.getClientRects()].some((x) => x.width > 0 && x.right > width + 0.5);
  });
  const past = (e) => box(e).right > width + 0.5 && (e.tagName !== 'BDI' || letterPast(e.firstChild));
  // A button inside a sentence reaches past its box through ::after, so that it is large enough for a finger.
  const high = (e) => {
    const more = getComputedStyle(e, '::after');
    return more.position === 'absolute' ? box(e).height - parseFloat(more.top) - parseFloat(more.bottom) : box(e).height;
  };
  return {
    width, height: window.innerHeight, scale: window.visualViewport.scale, root: getComputedStyle(document.documentElement).fontSize,
    scroll: document.documentElement.scrollWidth - width,
    hidden: [...document.querySelectorAll('[hidden]')].filter(seen).map((e) => e.id),
    out: [...document.querySelectorAll('main *')].filter((e) => seen(e) && !e.closest('.table-wrap') && past(e)).map((e) => e.id || e.tagName),
    small: [...document.querySelectorAll('button, input:not([type=file]), summary, .brand a')].filter((e) => seen(e) && (box(e).width < 44 || high(e) < 44)).map((e) => e.id || e.textContent),
    broken: [...document.querySelectorAll('h1, h2, h3')].filter(seen).filter((e) => {
      e.style.setProperty('overflow-wrap', 'normal');
      const broken = e.scrollWidth > e.clientWidth + 1;
      e.style.removeProperty('overflow-wrap');
      return broken;
    }).map((e) => e.textContent),
    ground: getComputedStyle(document.body).backgroundColor,
    text: [...document.querySelectorAll('input:not([type=file])')].map((e) => parseFloat(getComputedStyle(e).fontSize)),
  };
}

// A 5 MB receipt, with the longest time the page did not answer, its list on show included.
async function heavy(name) {
  const bytes = await bytesOf(`/made/${name}`);
  let last = performance.now();
  let longest = 0;
  const timer = setInterval(() => { longest = Math.max(longest, performance.now() - last); last = performance.now(); }, 15);
  const start = performance.now();
  const [verdict] = await check(bytes, name);
  const took = performance.now() - start;
  await wait(300);
  clearInterval(timer);
  return { verdict, took, longest, size: bytes.length };
}

async function warned(base, cand) {
  give('file-base', await bytesOf(`/made/${base}`), base);
  give('file-cand', await bytesOf(`/made/${cand}`), cand);
  await until(() => $('comparison-warnings').textContent !== '', 'the warning');
  const got = { title: $('comparison-title').textContent, warning: [...$('comparison-warnings').children].map((e) => e.textContent), page: layout() };
  $('comparison').scrollIntoView();
  return got;
}

const SCENES = {
  // Every shared receipt, checked in the worker.
  async verdicts() {
    const files = await (await fetch('/made/receipts.json')).json();
    const got = [];
    for (const f of files) got.push(await check(await bytesOf(`/${f}`), f));
    return { got };
  },
  async look() {
    const out = { start: layout() };
    $('sample').click();
    await until(() => $('status').textContent.startsWith('Checked the sample'), 'the sample');
    out.sample = layout();
    $('every').open = true;
    out.every = layout();
    out.focus = document.activeElement.id;
    out.verdict = $('result-title').textContent;
    $('tamper').click();
    await until(() => $('back'), 'the changed copy');
    out.tampered = $('result-title').textContent;
    give('file-base', await bytesOf('/made/baseline.json'), 'baseline.json');
    give('file-cand', await bytesOf('/made/worse.json'), 'worse.json');
    await until(() => !$('comparison').hidden && $('comparison-title').textContent !== 'Comparing…', 'the comparison');
    out.compared = [$('comparison-title').textContent, [...document.querySelectorAll('#moved li')].map((e) => e.textContent), $('claims').innerText, $('comparison-notes').innerText];
    out.markup = document.querySelectorAll('#moved img, #moved script, #moved b, #moved a').length;
    out.comparison = layout();
    return out;
  },
  // An eval that got no answer: the warning under the heading of the comparison.
  errors: () => warned('baseline.json', 'errors.json'),
  // Metrics of DeepEval that are not the same on both sides.
  metrics: () => warned('strict.json', 'easy.json'),
  // A forged timestamp beside a good one: as a side of a comparison, and then alone.
  async token() {
    const bytes = await bytesOf('/made/bad-token.json');
    give('file-base', bytes, 'bad-token.json');
    give('file-cand', await bytesOf('sample.tallylock.json'), 'sample.json');
    await until(() => !$('comparison').hidden, 'the comparison');
    const compared = [$('comparison-title').textContent, $('state-base').textContent];
    const [verdict, , time] = await check(bytes, 'bad-token.json');
    $('every').open = true;
    const got = { compared, verdict, time, mark: document.querySelector('#row-time p').className, page: layout() };
    $('row-time').scrollIntoView({ block: 'center' });
    return got;
  },
  large: () => heavy('large.json'),
  // The same with lists of 100,000 fields and 1,000 attempts.
  async crowd() {
    const out = await heavy('crowd.json');
    return { ...out, facts: document.querySelectorAll('#facts > div').length, rows: document.querySelectorAll('#attempts tbody tr').length };
  },
  async worker() {
    if (!navigator.serviceWorker) return { ready: false, why: 'no navigator.serviceWorker' };
    // The page registers it; this only waits and says how far it came.
    const ready = await Promise.race([navigator.serviceWorker.ready.then(() => true), wait(30000).then(() => false)]);
    if (!ready) {
      const reg = await navigator.serviceWorker.getRegistration();
      return { ready, why: reg ? ['installing', 'waiting', 'active'].map((k) => `${k} ${reg[k] && reg[k].state}`).join(', ') : 'no registration' };
    }
    const names = await caches.keys();
    return { ready: true, names, files: (await (await caches.open(names[0])).keys()).length };
  },
};

const name = new URLSearchParams(location.search).get('drive');
let report;
try {
  await until(() => $('status').textContent === '' || location.hash !== '', 'the page to start');
  report = { name, ok: true, ...(await SCENES[name]()) };
} catch (e) {
  report = { name, ok: false, error: String(e && e.message ? e.message : e) };
}
report.agent = navigator.userAgent;
await fetch('/report', { method: 'POST', body: JSON.stringify(report) });
