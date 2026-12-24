"""A static board of verified registry entries: one HTML file, entries.json and a receipt file per entry.

The page is plain HTML that works without scripts. A short inline script only adds the opening animation,
deep links, the Esc key and copy buttons; it never inserts entry text into the page.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from html import escape
import json
from pathlib import Path
import re
import shlex

from . import __version__, claims, compare, ledger, receipt, registry as registry_module, tally
from .errors import TallyLockError
from .terminal import inside_quotes


BOARD_FORMAT = "tallylock.board.v1"
NO_TIME, OLDER_TIME = "no checked time", "newest run without a checked time"
_BEST_FIRST = '<p class="note">The line in the file, as it was written. It begins with the best run, which is not the score:</p>'

_STYLE = """
:root { color-scheme: dark; --bg: #000000; --ink: #f4f6f8; --muted: #a5b0be; --faint: #8b98aa; --accent: #6aa8f0;
  --accent-soft: rgba(106,168,240,0.16); --rule: #243247;
  --panel: transparent; --panel-hi: #070c14; --warn: #ffd9a0; --bad: #ff9d8a; }
/* Dark by design. On paper, or when a reader asks for light and more contrast, it is black on white. */
@media print, (prefers-color-scheme: light) and (prefers-contrast: more) { :root { color-scheme: light; --bg: #ffffff; --ink: #000000; --muted: #444444; --faint: #555555;
  --accent: #1d5ca8; --accent-soft: rgba(29,92,168,0.12); --rule: #bbbbbb; --panel-hi: #f4f6f8; --warn: #7a5600; --bad: #a3271f; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scrollbar-width: none; }
html::-webkit-scrollbar { display: none; }
body { margin: 0; padding: 20px 18px 56px; background: var(--bg); color: var(--ink); font: 16px/1.55 "Schibsted Grotesk", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased; overflow-x: hidden; }
main { max-width: 1120px; margin: 0 auto; }
a { color: var(--accent); }
p, li, dd, strong, code, .claim, .warn, .title { overflow-wrap: anywhere; }
.mono, .claim, code, .num { font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
code { font-size: 0.92em; }
h1 { font-size: clamp(3rem, 11vw, 8rem); line-height: 0.88; letter-spacing: -0.05em; font-weight: 900; margin: 0 0 20px -0.04em; }
h2 { font-size: 1.05rem; font-weight: 700; color: var(--accent); margin: 0 0 6px; }
p.lead { color: var(--ink); max-width: 44em; margin: 0 0 14px; font-size: 1.06rem; }
p.from { max-width: 44em; margin: 0 0 22px; color: var(--muted); }
details.how { margin: 0 0 8px; border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule); }
details.how > summary { min-height: 44px; padding: 10px 0; font-weight: 700; cursor: pointer; }
details.how .legend { margin: 14px 0; }
p.asks { max-width: 44em; margin: 0 0 14px; }
p.note { color: var(--faint); font-size: 0.88rem; margin: 10px 0; }
.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 0 0 18px; padding: 0; }
.stats div { display: flex; flex-direction: column-reverse; justify-content: flex-end; }
.stats dt { font-size: 1rem; font-weight: 500; color: var(--muted); }
.stats dd { margin: 0; font-family: "Schibsted Grotesk", system-ui, sans-serif; font-size: 3.4rem; font-weight: 900; letter-spacing: -0.05em; line-height: 0.95; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 0.84rem; color: var(--muted); margin: 0 0 8px; }
.legend span { display: inline-flex; align-items: center; gap: 8px; }
.key { position: relative; display: inline-block; width: 22px; height: 12px; }
.key.k-dot::after, .key.k-band::after, .key.k-tick::after { content: ""; position: absolute; top: 50%; transform: translate(-50%, -50%); left: 50%; }
.key.k-dot::after { width: 10px; height: 10px; border-radius: 50%; background: var(--accent); }
.key.k-band::after { width: 22px; height: 6px; border-radius: 3px; background: var(--accent-soft); box-shadow: inset 0 0 0 1px var(--accent); }
.key.k-tick::after { width: 8px; height: 8px; border: 2px solid var(--ink); border-radius: 2px; transform: translate(-50%, -50%) rotate(45deg); }
.bench { margin-top: 44px; }
.bench-title { font-size: 1.9rem; font-weight: 800; letter-spacing: -0.035em; margin: 0 0 12px; line-height: 1.08; }
.setup { display: flex; flex-wrap: wrap; gap: 2px 18px; margin: 0 0 18px; }
.chip { display: inline-block; max-width: 100%; font-size: 0.86rem;
  color: var(--muted); background: var(--panel); overflow-wrap: anywhere; }
.chip b { color: var(--ink); font-weight: 600; }
.axis { display: grid; grid-template-columns: 2.2rem minmax(0, 30%) minmax(0, 1fr) 7.6rem 1.4rem; gap: 14px; padding: 0 18px; margin-bottom: 6px; }
.axis .scale { grid-column: 3; display: flex; justify-content: space-between; font-size: 0.72rem; color: var(--faint); }
ol.ladder { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; }
ol.ladder > li { margin: 0; }
.tie-link { display: flex; align-items: center; gap: 10px; padding: 3px 0 3px 34px; font-size: 0.76rem; color: var(--accent); }
.tie-link::before { content: ""; width: 2px; height: 18px; background: var(--accent); border-radius: 1px; opacity: 0.7; }
.gap { height: 10px; }
details.entry { border-top: 1px solid var(--rule); background: var(--panel); transition: background 0.3s, opacity 0.35s; }
details.entry[open] { border-top-color: var(--accent); background: var(--panel-hi); }
.ladder:has(details[open]) details.entry:not([open]) { opacity: 0.85; }
.ladder:has(details[open]) details.entry:not([open]):hover { opacity: 1; }
details.entry > summary { list-style: none; cursor: pointer; display: grid; align-items: center; gap: 14px;
  grid-template-columns: 2.2rem minmax(0, 30%) minmax(0, 1fr) 7.6rem 1.4rem; padding: 12px 18px; min-height: 64px; }
details.entry > summary::-webkit-details-marker { display: none; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
details.entry:not([open]) > summary:hover { background: var(--panel-hi); }
.rank { font-weight: 900; font-size: 1.4rem; color: var(--faint); text-align: center; }
details[open] .rank { color: var(--accent); }
.who { min-width: 0; display: grid; }
.who .title { font-weight: 700; font-size: 1.02rem; line-height: 1.25; }
.who .sub { color: var(--faint); font-size: 0.78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.track { position: relative; height: 22px; }
.track::before { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 1px; background: var(--rule); }
.band { position: absolute; top: 50%; height: 8px; transform: translateY(-50%); border-radius: 4px; background: var(--accent-soft);
  box-shadow: inset 0 0 0 1px var(--accent); }
.mean { position: absolute; top: 50%; width: 12px; height: 12px; margin-left: -6px; transform: translateY(-50%); border-radius: 50%;
  background: var(--accent); box-shadow: 0 0 0 3px var(--bg); }
.best { position: absolute; top: 50%; width: 9px; height: 9px; margin-left: -4.5px; border: 2px solid var(--ink); border-radius: 2px;
  transform: translateY(-50%) rotate(45deg); }
.run { position: absolute; top: 50%; width: 9px; height: 9px; margin-left: -4.5px; transform: translateY(-50%); border-radius: 50%;
  background: var(--ink); opacity: 0.85; box-shadow: 0 0 0 2px var(--panel-hi); }
.nums { text-align: right; white-space: nowrap; }
.nums .score { color: var(--accent); font-weight: 600; font-size: 1.02rem; }
.nums .pm { color: var(--muted); font-size: 0.8rem; margin-left: 4px; }
.nums .bestnum { display: block; color: var(--faint); font-size: 0.72rem; }
.untimed { color: var(--warn); }
.nums .untimed { display: block; font-size: 0.72rem; white-space: normal; }
.chev { width: 10px; height: 10px; border-right: 2px solid var(--faint); border-bottom: 2px solid var(--faint); transform: rotate(45deg);
  transition: transform 0.4s cubic-bezier(.2,.8,.2,1); justify-self: center; margin-top: -4px; }
details[open] .chev { transform: rotate(-135deg); margin-top: 4px; border-color: var(--accent); }
.panel { overflow: hidden; }
.panel-in { padding: 4px 22px 22px; display: grid; gap: 22px; }
.panel-in > .note a { display: inline-block; padding: 12px 0; margin: -12px 0; }
.fulltitle { margin: 0; color: var(--muted); font-size: 0.92rem; }
.panel h3 { font-size: 1.05rem; font-weight: 800; letter-spacing: -0.015em; color: var(--ink); margin: 0 0 8px; }
.runs .track { display: block; height: 30px; }
.runs .track .run { width: 11px; height: 11px; margin-left: -5.5px; }
.fails { margin-top: 6px; font-size: 0.82rem; color: var(--bad); }
.fails .x { font-weight: 800; margin-right: 2px; }
.facts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 0; }
.facts div { border-top: 1px solid var(--rule); padding: 8px 0; min-width: 0; }
.facts dt { font-size: 0.86rem; color: var(--muted); }
.facts dd { margin: 2px 0 0; font-size: 0.92rem; }
.tag { display: inline-block; padding: 1px 10px; border: 1px solid var(--accent); color: var(--accent); background: var(--accent-soft);
  border-radius: 3px; font-size: 0.82rem; }
ol.timeline { list-style: none; margin: 0; padding: 0 0 0 4px; }
ol.timeline li { position: relative; padding: 0 0 14px 24px; font-size: 0.9rem; }
ol.timeline li::before { content: ""; position: absolute; left: 0; top: 6px; width: 10px; height: 10px; border-radius: 50%;
  background: var(--bg); box-shadow: inset 0 0 0 2px var(--accent); }
ol.timeline li.done::before { background: var(--accent); }
ol.timeline li.wait::before { box-shadow: inset 0 0 0 2px var(--warn); }
ol.timeline li:not(:last-child)::after { content: ""; position: absolute; left: 4px; top: 18px; bottom: 0; width: 2px; background: var(--rule); }
ol.timeline strong { display: block; font-weight: 600; }
ol.timeline span { color: var(--muted); }
.versus { display: flex; flex-wrap: wrap; gap: 2px 18px; }
.versus .chip.ahead, .versus .chip.tied { color: var(--ink); }
.block { position: relative; }
.claim { color: var(--muted); font-size: 0.8rem; line-height: 1.6; margin: 0; padding: 2px 0 2px 14px; border-left: 3px solid var(--accent); }
code.cmd { display: block; padding: 10px 12px; background: var(--bg); border: 1px solid var(--rule); border-radius: 3px; font-size: 0.8rem;
  line-height: 1.5; user-select: all; overflow-wrap: anywhere; }
.bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.bar h3 { margin: 0; }
button.copy { font: 700 0.86rem/1 "Schibsted Grotesk", system-ui, sans-serif; color: #f4f6f8;
  background: #1b2635; border: 1px solid transparent; border-radius: 3px; min-height: 44px; padding: 0 15px; cursor: pointer; }
button.copy:hover { background: var(--accent); color: var(--bg); }
.warn { color: var(--warn); font-size: 0.88rem; }
.by { color: var(--faint); font-size: 0.82rem; }
ul.groups { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
ul.groups li { padding: 6px 0 6px 14px; border-left: 3px solid var(--accent); font-size: 0.92rem; }
ul.groups li.warn { border-left-color: var(--warn); }
.section { margin-top: 44px; }
footer { margin-top: 56px; padding-top: 18px; border-top: 1px solid var(--rule); color: var(--faint); font-size: 0.84rem; }
@media (max-width: 720px) {
  body { padding-top: 14px; }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stats dd { font-size: 2.8rem; }
  .axis { grid-template-columns: 2rem minmax(0, 1fr) auto 1.2rem; padding: 0 14px; }
  .axis .scale { grid-column: 1 / -1; }
  details.entry > summary { grid-template-columns: 2rem minmax(0, 1fr) auto 1.2rem; grid-template-areas: "rank who nums chev" "track track track track";
    gap: 6px 10px; padding: 12px 4px; }
  .rank { grid-area: rank; } .who { grid-area: who; } .nums { grid-area: nums; } .chev { grid-area: chev; }
  summary > .track { grid-area: track; }
  .panel-in { padding: 4px 14px 18px; }
  .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .tie-link { padding-left: 24px; }
}
/* A high-contrast mode takes the backgrounds away and shows the border of a button. The marks of the charts get the text colour. */
@media (forced-colors: active) { .mean, .run, .key.k-dot::after, .tie-link::before, ol.timeline li.done::before { background: CanvasText; }
  .band, .key.k-band::after, ol.timeline li::before { border: 1px solid CanvasText; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; scroll-behavior: auto !important; } }
"""

# Progressive enhancement only: animation, deep links, Esc and copy. It reads ids and text, never writes HTML.
_SCRIPT = """
(() => {
  const d = document, still = matchMedia("(prefers-reduced-motion: reduce)");
  d.documentElement.classList.add("js");
  const entries = [...d.querySelectorAll("details.entry")];
  const setHash = (id) => history.replaceState(null, "", id ? "#" + id : location.pathname + location.search);
  function toggle(el, open, quiet) {
    const panel = el.querySelector(".panel");
    if (el._anim) { el._anim.cancel(); el._anim = null; }
    if (still.matches || quiet || !panel.animate) { el.open = open; return; }
    if (open) {
      el.open = true;
      const h = panel.scrollHeight;
      el._anim = panel.animate([{ height: "0px", opacity: 0, transform: "translateY(-8px)" },
                                { height: h + "px", opacity: 1, transform: "none" }],
                               { duration: 520, easing: "cubic-bezier(.2,.8,.2,1)" });
    } else {
      const h = panel.offsetHeight;
      el._anim = panel.animate([{ height: h + "px", opacity: 1 }, { height: "0px", opacity: 0 }],
                               { duration: 300, easing: "cubic-bezier(.4,0,.2,1)" });
      el._anim.onfinish = () => { el.open = false; el._anim = null; };
    }
  }
  function show(el, quiet) {
    for (const other of entries) if (other !== el && other.open) toggle(other, false, quiet);
    toggle(el, true, quiet);
    setHash(el.id);
    requestAnimationFrame(() => el.scrollIntoView({ block: "nearest", behavior: still.matches || quiet ? "auto" : "smooth" }));
  }
  for (const el of entries) {
    el.querySelector("summary").addEventListener("click", (event) => {
      event.preventDefault();
      if (el.open && !(el._anim && el._anim.onfinish)) { toggle(el, false); setHash(""); } else show(el);
    });
  }
  d.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const el = entries.find((item) => item.open);
    if (el) { toggle(el, false); setHash(""); el.querySelector("summary").focus(); }
  });
  const fromHash = () => {
    const el = d.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (el && entries.includes(el)) show(el, true);
  };
  addEventListener("hashchange", fromHash);
  fromHash();
  for (const button of d.querySelectorAll("button.copy")) {
    button.hidden = false;
    button.addEventListener("click", () => {
      const source = d.getElementById(button.dataset.copy);
      if (!source || !navigator.clipboard) return;
      navigator.clipboard.writeText(source.textContent).then(() => {
        button.textContent = "Copied";
        setTimeout(() => { button.textContent = "Copy"; }, 1600);
      });
    });
  }
})();
"""


def recheck_command(plan_id: str, claim: str) -> str:
    return (f'd=$(mktemp -d) && cp -r REGISTRY/entries/{plan_id}/. "$d" && cd "$d" && git init -q '
            f'&& tallylock check {shlex.quote(claim)}')


def _sort_key(row):
    score = Decimal(row["score"]) if row["score"] is not None else Decimal("-1")
    return (-score, row["title"].lower(), row["plan_id"])


def _fraction(score):
    return None if score is None else Fraction(score["numerator"], score["denominator"])


def receipt_recheck_command(plan_id: str) -> str:
    return f"tallylock verify REGISTRY/entries/{plan_id}/{registry_module.RECEIPT_FILE}"


def _receipt_facts(path: Path) -> dict:
    """What a board row reads from a receipt-file entry: the ledger, the plan facts, the proofs and the case results, offline."""
    from . import canonical
    data = receipt._read(path)
    doc = json.loads(data)
    report, state = receipt.verify_state(data, check_proofs=True)
    entries = [canonical.loads(line.encode("utf-8")) for line in doc["ledger"]]
    info = canonical.loads(doc["plan"].encode("utf-8"))["metadata"]["tallylock_plan"]
    stamps = [{"seq": t["seq"], "tsa": None, "state": t["state"], "time": t["time"], "signer": t["signer"]}
              for t in report["time"].get("tokens", [])]
    # The report already evaluated every proof once under the run budget; read the heights from it.
    bitcoin = [{"seq": head["seq"], "state": head["state"], "heights": head["required_heights"]}
               for head in report["bitcoin"].get("heads", [])]
    return {"ledger": entries, "info": info, "instant_timestamps": stamps, "bitcoin": bitcoin,
            "cases": receipt.claim_inputs(state)[2] if "lock" in info else None}


def _row(item: dict, root: Path) -> dict:
    from . import boardlock
    entry = item["entry"]
    locked = tally.claim_fields(entry["claim"]) is None
    claim = boardlock.figures(entry["claim"], item["summary"]) if locked else tally.parse_claim(entry["claim"])
    scored = claim["mean"] != "unscored"
    folder = root/"entries"/entry["plan_id"]
    if item.get("kind") == "receipt":
        facts = _receipt_facts(folder/registry_module.RECEIPT_FILE)
        recheck = receipt_recheck_command(entry["plan_id"])
    else:
        checked = ledger.verify_ledger(folder, entry["plan_id"])
        facts = {"ledger": checked["ledger"],
                 "info": ledger.load_plan(folder, entry["plan_id"])["metadata"]["tallylock_plan"],
                 "instant_timestamps": [{k: s[k] for k in ("seq", "tsa", "state", "time", "signer")}
                                        for s in checked["instant_timestamps"]],
                 "bitcoin": [{"seq": a["seq"], "state": a["state"], "heights": a["heights"]} for a in checked["anchors"]],
                 "cases": claims.repo_attempts(folder, entry["plan_id"], checked["ledger"])[2] if locked else None}
        recheck = recheck_command(entry["plan_id"], entry["claim"])
    info = facts["info"]
    attempts = [{"seq": e["seq"], "outcome": e["outcome"], "duration_ms": e["duration_ms"],
                 "score": None if e["score"] is None else tally._display(_fraction(e["score"]))} for e in facts["ledger"]]
    return {"plan_id": entry["plan_id"], "title": entry["title"], "claim": entry["claim"],
            "best": claim["best"], "score": claim["mean"] if scored else None,
            "range": claim["half"], "runs": claim["runs"], "completed": claim["completed"],
            "failed": claim["failed"], "unscored": claim["unscored"], "trust": entry["trust"],
            "source": entry["source"], "submitted_by": entry["submitted_by"], "links": entry["links"],
            "other_plans_not_in_bundle": item["other_plans_not_in_bundle"],
            "recheck": recheck,
            "attempts": attempts, "setup": info.get("setup"), "head": info.get("head"), "argv": info.get("argv"),
            "instant_timestamps": facts["instant_timestamps"], "bitcoin": facts["bitcoin"],
            **(boardlock.details(entry["claim"], info, facts["cases"]) if locked else {}),
            "_kind": item.get("kind", "folder"), "_number": registry_module.place_in_repo(entry["claim"])[0],
            "_scores": [_fraction(e["score"]) for e in facts["ledger"] if e["outcome"] == "completed" and e["score"] is not None],
            "_raw": (raw := [e["score"] for e in facts["ledger"] if e["outcome"] == "completed"]), "_of": _counted_of(raw), "_check": "../verify/",
            "_allows": info["max_attempts"]}


def _cell(text):
    return escape(str(text), quote=True)


def _quote(text) -> str:
    """Somebody else's words in a sentence of ours. No mark in them looks like the end of the quote."""
    return f"“{_cell(inside_quotes(text))}”"


def _benchmark_key(setup):
    """Rows share a benchmark when every ranking field of their setups agrees; no setup is its own group."""
    if not isinstance(setup, dict):
        return None
    dataset = setup.get("dataset") or {}
    return json.dumps([dataset.get("sha256") or [dataset.get("name"), dataset.get("version")],
                       setup.get("harness"), setup.get("prompt_template_sha256"), setup.get("decoding")], sort_keys=True)


def _sections(rows):
    """Rows of one benchmark each. Plans under one lock share its cases and its pass rule, whatever their setups say."""
    from . import boardlock
    order, sections = [], {}
    for row in rows:
        key = row["lock"]["sha256"] if "lock" in row else _benchmark_key(row["setup"])
        if key not in sections:
            sections[key] = []
            order.append(key)
        sections[key].append(row)
    found = [sections[key] for key in order]
    return sorted(found, key=boardlock.since) if any("lock" in row for row in rows) else found


def _benchmark_name(setup) -> str:
    dataset = (setup or {}).get("dataset") or {} if isinstance(setup, dict) else {}
    return dataset.get("name") or ("No setup recorded" if not isinstance(setup, dict) else "Unnamed dataset")


def _axis(rows):
    values = []
    for row in rows:
        values += [float(s) for s in row["_scores"]]
        if row["score"] is not None and row["range"] is not None:
            values += [float(row["score"]) - float(row["range"]), float(row["score"]) + float(row["range"])]
    if not values:
        return None
    low, high = min(values), max(values)
    pad = (high - low) * 0.08 if high > low else 0.01
    return low - pad, high + pad


def _at(axis, value):
    low, high = axis
    return f"{max(0.0, min(100.0, (float(value) - low) / (high - low) * 100)):.2f}%"


def _band(row, axis):
    low = float(row["score"]) - float(row["range"])
    high = float(row["score"]) + float(row["range"])
    width = float(_at(axis, high)[:-1]) - float(_at(axis, low)[:-1])
    return f'<span class="band" style="left:{_at(axis, low)};width:{width:.2f}%"></span>'


def _track(row, axis, runs=False):
    if axis is None:
        return '<span class="track"></span>'
    parts = ['<span class="track">']
    if runs:
        for attempt in row["attempts"]:
            if attempt["score"] is not None:
                parts.append(f'<span class="run" style="left:{_at(axis, attempt["score"])}" title="run {attempt["seq"]}: {attempt["score"]}"></span>')
    else:
        if row["score"] is not None and row["range"] is not None:
            parts.append(_band(row, axis))
        if row["best"] not in (None, "unscored"):
            parts.append(f'<span class="best" style="left:{_at(axis, row["best"])}" title="best run {row["best"]}"></span>')
        if row["score"] is not None:
            parts.append(f'<span class="mean" style="left:{_at(axis, row["score"])}" title="score {row["score"]}"></span>')
    parts.append('</span>')
    return "".join(parts)


def _score(row):
    if row["score"] is None:
        return "unscored"
    return f"{row['score']} ± {row['range']}" if row["range"] is not None else f"{row['score']} (no range)"


def _slug(title, used):
    # The name before any "(" or "," makes a short link: "Quentin (Qwen3 0.6B)" becomes #quentin.
    short = re.split(r"[(,]", title, maxsplit=1)[0]
    base = re.sub(r"[^a-z0-9]+", "-", (short if short.strip() else title).lower()).strip("-")[:32].strip("-") or "entry"
    slug, number = base, 2
    while slug in used:
        slug, number = f"{base}-{number}", number + 1
    used.add(slug)
    return slug


def _verdict(row, other, names=None):
    """This row against another in the same benchmark, with the same Welch rule as tallylock compare."""
    name = _cell((names or {}).get(other["plan_id"], other["title"]))
    if len(row["_scores"]) < 2 or len(other["_scores"]) < 2:
        return "", f"Not enough runs to tell against {name}"
    result = compare.welch(row["_scores"], other["_scores"])
    if result["tied"]:
        return "tied", f"Tied with {name}"
    if result["positive"]:
        return "ahead", f"Ahead of {name} beyond noise"
    return "", f"Behind {name} beyond noise"


def _when(text):
    moment = datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")
    return f"{moment:%b} {moment.day}, {moment:%Y %H:%M} UTC"


def _duration(ms):
    seconds = round(ms / 1000)
    return f"{seconds // 60} min {seconds % 60} s" if seconds >= 60 else f"{seconds} s"


def _room(row):
    """The last runs can be cut off before somebody submits an entry. Then it only shows that there is room for more."""
    return (f'The record has room for {row["_allows"]:,} runs, so later ones may have been left out.' if row["runs"] < row["_allows"]
            else "This is the one run of the record." if row["runs"] == 1 else "These are all the runs of the record.")


def _untimed(row) -> str:
    """What an entry lacks when no timestamp that was verified here covers its newest run. Without one, a record that somebody
    rewrote from start to end would look the same."""
    covered = {stamp["seq"] for stamp in row["instant_timestamps"] if stamp["state"] == "verified"}
    return "" if row["runs"] in covered else OLDER_TIME if covered else NO_TIME


def _timeline(row):
    steps = []
    head = (row["head"] or "")[:7]
    command = " ".join(row["argv"] or [])
    steps.append(("done", "Fixed before the first run", f'Commit <span class="mono">{_cell(head) or "unknown"}</span>, command '
                  f'<span class="mono">{_cell(command)}</span>. Changing either starts a new record.'))
    total = sum(a["duration_ms"] for a in row["attempts"])
    # An eval that only read results from another run takes no time to speak of.
    spent = f', {_duration(total)} in all' if total >= 1000 else ""
    steps.append(("done", f'{row["runs"]} run{"s" if row["runs"] != 1 else ""} recorded',
                  f'{row["completed"]} completed, {row["failed"]} failed{spent}. {_room(row)}'))
    stamps = row["instant_timestamps"]
    good = [s for s in stamps if s["state"] == "verified" and s["time"]]
    if stamps:
        times = sorted(s["time"] for s in good)
        # The service name in a token's file name is not signed; count the certificates that verified.
        services = len({s["signer"] for s in good})
        span = f' from {_when(times[0])} to {_when(times[-1])}' if times else ""
        steps.append(("done" if len(good) == len(stamps) else "wait", "Instant timestamps",
                      f'{len(good)} of {len(stamps)} verified from {services} public service{"s" if services != 1 else ""}{span}.'))
    proofs = row["bitcoin"]
    if proofs:
        heights = sorted({h for p in proofs for h in p["heights"]})
        # Only the newest head covers every run; proofs of older heads say nothing about later runs.
        if not any(p["seq"] == len(row["attempts"]) for p in proofs):
            steps.append(("wait", "Bitcoin timestamp", 'The newest ledger update has no Bitcoin proof yet, so the latest runs '
                          'are not timestamped. Add one with <span class="mono">tallylock refresh</span>.'))
        elif heights and all(p["heights"] for p in proofs):
            blocks = ", ".join(f"{h:,}" for h in heights)
            # Building the page reads the proofs offline; it never checks that the named blocks exist.
            steps.append(("done", "Bitcoin timestamp", f'Every ledger update has a proof naming Bitcoin block {blocks}. '
                          'This page did not check the blocks; check them with <span class="mono">'
                          + ("tallylock verify FILE --online" if row.get("_kind") == "receipt" else "tallylock check --online")
                          + '</span>.'))
        else:
            waiting = sum(1 for p in proofs if not p["heights"])
            steps.append(("wait", "Bitcoin timestamp", f'{waiting} of {len(proofs)} proofs still waiting for a Bitcoin block. '
                          'They finish a few hours after each run with <span class="mono">tallylock refresh</span>.'))
    return ('<ol class="timeline">' + "".join(f'<li class="{css}"><strong>{title}</strong><span>{text}</span></li>'
                                               for css, title, text in steps) + '</ol>')


def _origin(row):
    """Who gave the entry, and what they say about it."""
    return [("Times", f'{_quote(row["trust"])} <span class="by">is the submitter\'s own word. What was checked stands under Record.</span>'),
            ("Source", f'{_cell(row["source"])}, by {_cell(row["submitted_by"])}')]


def _in_browser(row) -> str:
    """The first line of an opened card. A plan that is unsupported or too large for one file has no receipt file."""
    return (f'<p><a href="{_cell(row["_check"])}">Check it in your browser</a> · '
            f'<a href="receipts/{row["_receipt"]}" download>Receipt file</a></p>' if row["_receipt"] else "")


def _to_check(row, name):
    """The end of every card: the claim to copy, and the command that checks it."""
    short = row["plan_id"][:12]
    links = " ".join(f'<a href="{_cell(link)}" rel="noopener nofollow">{_cell(link)}</a>' for link in row["links"])
    # The locked plan number proves earlier plans exist; a larger claimed count alone is not checked. No warning: a board cannot tell
    # whether they are on it as entries of their own.
    earlier = (f'<p class="note">This record is number {row["_number"]} in the folder that it comes from. ' + (
        'The earlier one is not part of this entry. It can be an entry of its own.' if row["_number"] == 2 else
        'The earlier ones are not part of this entry. They can be entries of their own.') + '</p>' if row["_number"] > 1 else "")
    return [f'<div class="block"><div class="bar"><h3>{name}</h3><button class="copy" type="button" data-copy="c-{short}" hidden>Copy</button></div>'
            f'{_BEST_FIRST if re.match(r"[0-9.]+ best of ", row["claim"]) else ""}<p class="claim" id="c-{short}">{_cell(row["claim"])}</p>{earlier}</div>',
            f'<div class="block"><div class="bar"><h3>Re-check it yourself</h3><button class="copy" type="button" data-copy="r-{short}" hidden>Copy</button></div>'
            f'<code class="cmd" id="r-{short}">{_cell(row["recheck"])}</code>'
            f'<p class="note">Replace REGISTRY with the path of your registry checkout. Plan <span class="mono">{short}</span>.'
            f'{" Links: " + links if links else ""}</p></div>']


def _entry(row, rank, axis, peers, slug, names):
    shown = names[row["plan_id"]]
    setup = row["setup"] or {}
    model = (setup.get("model") or {}).get("name")
    sub = model or f"by {row['submitted_by']}"
    if row["score"] is None:
        nums = '<span class="score">unscored</span>'
    else:
        pm = f'<span class="pm">± {_cell(row["range"])}</span>' if row["range"] is not None else '<span class="pm">no range</span>'
        nums = f'<span class="score">{_cell(row["score"])}</span>{pm}'
    nums += f'<span class="bestnum">best {_cell(row["best"])}</span>' + (f'<span class="untimed">{row["_lacks"]}</span>' if row["_lacks"] else "")
    failed = [a for a in row["attempts"] if a["outcome"] != "completed"]
    fails = ""
    if failed:
        marks = " ".join(f'<span class="x" title="run {a["seq"]} failed">✕</span>' for a in failed)
        fails = (f'<div class="fails">{marks} {len(failed)} failed run{"s" if len(failed) != 1 else ""}: '
                 'counted in the claim, never averaged in.</div>')
    versus = "".join(f'<span class="chip {css}">{text}</span>' for css, text in (_verdict(row, other, names) for other in peers))
    facts = [("Score", _cell(_score(row))), ("Best run", f'{_cell(row["best"])} <span class="by">(not the score)</span>'),
             ("Runs", f'{row["runs"]} recorded, {row["failed"]} failed'), ("Model", _cell(model or "not recorded")), *_origin(row)]
    panel = [f'<p class="fulltitle">{_cell(row["title"])}</p>' if shown != row["title"] else "", _in_browser(row),
             f'<div class="runs"><h3>Each run</h3>{_track(row, axis, runs=True)}{fails}</div>',
             '<dl class="facts">' + "".join(f'<div><dt>{name}</dt><dd>{value}</dd></div>' for name, value in facts) + '</dl>',
             f'<div><h3>Record</h3>{_timeline(row)}</div>']
    if versus:
        panel.append(f'<div><h3>Against the others here</h3><div class="versus">{versus}</div></div>')
    panel += _to_check(row, "Claim line")
    return (f'<details class="entry" id="{slug}"><summary><span class="rank">{rank}</span>'
            f'<span class="who"><span class="title">{_cell(shown)}</span><span class="sub">{_cell(sub)}</span></span>'
            f'{_track(row, axis)}<span class="nums num">{nums}</span><span class="chev" aria-hidden="true"></span></summary>'
            f'<div class="panel"><div class="panel-in">{"".join(panel)}</div></div></details>')


def _short_titles(section):
    """Drop words that end every title in a benchmark, such as " on Dataset X", so each pill shows only the difference."""
    titles = [row["title"] for row in section]
    if len(titles) > 1:
        tail = titles[0]
        for title in titles[1:]:
            while not title.endswith(tail):
                tail = tail[1:]
        # Cut at a space where every remaining name is whole: brackets closed, no trailing comma.
        for index, char in enumerate(tail):
            rest = tail[index:]
            heads = [title[:-len(rest)].strip() for title in titles]
            if (char == " " and len(rest) >= 10 and all(heads)
                    and all(head.count("(") == head.count(")") and not head.endswith(",") for head in heads)):
                return {row["plan_id"]: head for row, head in zip(section, heads)}
    return {row["plan_id"]: row["title"] for row in section}


def _setup_chips(setup):
    if not isinstance(setup, dict):
        return '<p class="note">These entries recorded no setup file, so nothing says they share a benchmark.</p>'
    chips = []
    harness = setup.get("harness") or {}
    if harness.get("name"):
        chips.append(("Harness", harness["name"]))
    if setup.get("prompt_template_sha256"):
        chips.append(("Prompt template", setup["prompt_template_sha256"][:12]))
    dataset = setup.get("dataset") or {}
    if dataset.get("sha256"):
        chips.append(("Dataset", dataset["sha256"][:12]))
    for name, value in sorted((setup.get("decoding") or {}).items()):
        chips.append((name, value))
    return _closed_settings("".join(f'<span class="chip">{_cell(k)} <b>{_cell(v)}</b></span>' for k, v in chips))


def _closed_settings(chips: str) -> str:
    """The settings that all entries of a benchmark share. Closed, so that the first entry comes soon."""
    return f'<details class="how">\n<summary>Settings of this benchmark</summary>\n<div class="setup">{chips}</div>\n</details>' if chips else ""


def _dataset_digest(setup):
    dataset = setup.get("dataset") if isinstance(setup, dict) else None
    return dataset.get("sha256") if isinstance(dataset, dict) else None


def _asked(asks, digest) -> str:
    """What a benchmark asks, in the words of whoever keeps the registry."""
    return f'<p class="asks">The owner of this board says: {_quote(asks[digest])}</p>\n' if digest in asks else ""


def _as_percent(section) -> str:
    """0.294 means 29.4%, where every run counted right answers, such as 107 of 400. Nobody knows that of a plain decimal."""
    if not all(row["_of"] and row["score"] is not None for row in section):
        return ""
    row = section[0]
    first = next(score for score in row["_raw"] if score is not None)
    percent = Fraction(Decimal(row["score"])) * 100
    return (f'<p class="note">{row["score"]} means {float(percent):.1f}%. The runs recorded counts, such as '
            f'{first["numerator"]} of {first["denominator"]}.</p>\n')


def _counted_of(scores) -> int | None:
    """The number that every score is a share of, when a plan recorded counts. A decimal is stored over a power of ten."""
    found = {score["denominator"] for score in scores if score is not None}
    number = found.pop() if len(found) == 1 else None
    return number if number is not None and not re.fullmatch("10*", str(number)) else None


_LACKS = {NO_TIME: "“No checked time”: a record that somebody rewrote from start to end would look the same.",
          OLDER_TIME: "“Newest run without a checked time”: if somebody rewrote what came after the last run with one, it would look the same."}
_ALL_UNTIMED = ('<p class="warn">No entry here has a checked time. A record that somebody rewrote from start to end would look the same.</p>\n')


def _senders(rows) -> str:
    """Whom the entries name as their submitter, when that is one to three names. Nobody should have to open an entry to see that."""
    found = sorted(Counter(row["submitted_by"] for row in rows).items(), key=lambda item: (-item[1], item[0]))
    if not 1 <= len(found) <= 3:
        return ""
    if len(found) == 1:
        [(name, number)] = found
        who = "The entry names" if number == 1 else "Both entries name" if number == 2 else f"All {number:,} entries name"
        return f'<p class="from">{who} {_quote(name)} as {"its" if number == 1 else "their"} submitter.</p>\n'
    named = [f'{_quote(name)} ({number:,} {"entry" if number == 1 else "entries"})' for name, number in found]
    return f'<p class="from">The entries name {len(found)} submitters: {", ".join(named[:-1])} and {named[-1]}.</p>\n'


def _html(rows, excluded, groups, asks) -> str:
    from . import boardlock
    titles = {row["plan_id"]: row["title"] for row in rows}
    sections = _sections(rows)
    locked = any("lock" in row for row in rows)
    plain = not locked or any("lock" not in row for row in rows)
    # What holds for every entry stands once, at the top.
    none_timed = bool(rows) and all(_untimed(row) == NO_TIME for row in rows)
    for row in rows:
        row["_lacks"] = "" if none_timed else _untimed(row)
    parts = ['<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
             '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
             '<title>TallyLock Receipts Board</title>\n<style>' + _STYLE + (boardlock.STYLE if locked else "")
             + '</style>\n</head>\n<body>\n<main>\n'
             '<header>\n<h1>Receipts Board</h1>\n'
             '<p class="lead">Scores from AI tests, each with the record of its runs. When this page was built, TallyLock computed '
             'every score again from its recorded runs. This board ran no test. Tap an entry to see each run.</p>\n'
             + _senders(rows) + (_ALL_UNTIMED if none_timed else "") +
             '<dl class="stats">'
             f'<div><dt>Entries</dt><dd class="num">{len(rows)}</dd></div>'
             f'<div><dt>Runs recorded</dt><dd class="num">{sum(row["runs"] for row in rows)}</dd></div>'
             f'<div><dt>Failed runs</dt><dd class="num">{sum(row["failed"] for row in rows)}</dd></div>'
             f'<div><dt>Benchmarks</dt><dd class="num">{len(sections)}</dd></div></dl>\n'
             '<details class="how">\n<summary>How to read this board</summary>\n'
             '<p>The score is the average over the completed runs, with its 95% range. It is not the best run. '
             'Failed runs are shown as failed.</p>\n'
             '<p class="legend"><span><i class="key k-dot"></i>score (average of runs)</span><span><i class="key k-band"></i>95% range</span>'
             + ('<span><i class="key k-tick"></i>best single run</span>' if plain else "")
             + ('<span><i class="key k-run"></i>one run</span>' if locked else "") + '</p>\n'
             + "".join(f'<p>{text}</p>\n' for lack, text in _LACKS.items() if any(row["_lacks"] == lack for row in rows))
             + (boardlock.note(plain) if locked else "") + (boardlock.ORDER if locked and len(sections) > 1 else "") +
             '<p class="note">Each entry has a receipt file you can check yourself, in your browser at '
             '<a href="../verify/">/tallylock/verify/</a> or with <code>tallylock verify FILE</code>.</p>\n</details>\n</header>\n']
    remarks = boardlock.remarks(sections) if locked and len(sections) > 1 else [""] * len(sections)
    used, short_names = set(), {}
    for index, (section, remark) in enumerate(zip(sections, remarks), 1):
        if "lock" in section[0]:
            parts.append(boardlock.section(index, section, used, _asked(asks, section[0]["lock"]["sha256"]) + remark))
            continue
        setup = section[0]["setup"]
        axis = _axis(section)
        parts.append(f'<section class="bench">\n<h2>Benchmark {index}</h2>\n<p class="bench-title">{_cell(_benchmark_name(setup))}</p>\n'
                     f'{_asked(asks, _dataset_digest(setup))}{remark}{_setup_chips(setup)}\n{_as_percent(section)}')
        if axis is not None:
            low, high = axis
            parts.append(f'<div class="axis" aria-hidden="true"><span class="scale num"><span>{low:.3f}</span>'
                         f'<span>{(low + high) / 2:.3f}</span><span>{high:.3f}</span></span></div>\n')
        names = _short_titles(section)
        short_names.update(names)
        parts.append('<ol class="ladder">\n')
        for rank, row in enumerate(section, 1):
            if rank > 1:
                previous = section[rank - 2]
                css, _ = _verdict(previous, row)
                parts.append('<li class="tie-link" aria-hidden="true">statistical tie: the gap is within run-to-run noise</li>\n'
                             if css == "tied" else '<li class="gap" aria-hidden="true"></li>\n')
            peers = [other for other in section if other is not row]
            parts.append(f'<li>{_entry(row, rank, axis, peers, _slug(row["title"], used), short_names)}</li>\n')
        parts.append('</ol>\n</section>\n')
    if not rows:
        parts.append('<p class="note">No entries have passed verification yet.</p>\n')
    if groups:
        parts.append('<section class="section">\n<h2>Ties and warnings</h2>\n<ul class="groups">\n')
        for group in groups:
            names = " and ".join(_cell(short_names.get(plan_id, titles.get(plan_id, plan_id[:8]))) for plan_id in group["plan_ids"])
            css = ' class="warn"' if group["kind"] == "warning" else ""
            parts.append(f'<li{css}><strong>{_cell(group["label"])}</strong>: {names}</li>\n')
        parts.append('</ul>\n</section>\n')
    if excluded:
        parts.append('<section class="section">\n<h2>Could not verify</h2>\n<p class="note">These entries were left off the board.</p>\n<ul>\n')
        for item in excluded:
            parts.append(f'<li><code>{_cell(item["plan_id"][:12])}</code>: {_cell(item["reason"])}</li>\n')
        parts.append('</ul>\n</section>\n')
    parts.append('<footer>\n')
    if any(row["other_plans_not_in_bundle"] and row["_number"] == 1 for row in rows):
        parts.append('<p class="note">Some claims count other records in the folder that they come from. An entry here is one '
                     'record, and shows nothing about the others.</p>\n')
    parts.append('<p>Entries are ranked only against others on the same benchmark: same dataset, harness, prompt template and '
                 f'decoding settings. {"With a lock, that is the same lock and the same recorded settings. " if locked else ""}'
                 f'{"With the format deepeval-test-run-v2, the DeepEval metrics that decide are the same too. " if any(row.get("_metrics") or row.get("_unranked") for row in rows) else ""}'
                 f'Built with TallyLock {_cell(__version__)}. The data is in '
                 '<a href="entries.json">entries.json</a>.</p>\n</footer>\n'
                 '</main>\n<script>' + _SCRIPT + '</script>\n</body>\n</html>\n')
    return "".join(parts)


def _check_link(file: Path, data: bytes) -> str:
    """The check page with this receipt already open, when the registry is a clone from GitHub that holds these bytes in a commit.
    Else the page alone."""
    from . import share
    try:
        github, commit, path = share._from_git(file, data, share.Source(), "the receipt")
        return "../verify/#" + share.link(*github.split("/"), commit, path).partition("#")[2]
    except TallyLockError:
        return "../verify/"


def build(registry: Path, out_dir: Path, *, groups: list[dict] | None = None) -> dict:
    """Write index.html, entries.json and receipts/; groups overrides the tie groups and warnings from compare."""
    from . import boardlock
    registry = Path(registry)
    asks = registry_module.benchmarks(registry)
    report = registry_module.verify_registry(registry)
    rows = sorted((_row(item, registry) for item in report["entries"] if item["ok"]), key=_sort_key)
    excluded = [{"plan_id": item["plan_id"], "reason": item["reason"]} for item in report["entries"] if not item["ok"]]
    close = boardlock.compare(rows)
    if groups is None:
        groups = compare.groups_for_board(registry, report=report) + close
    groups = [{"kind": group.get("kind", "tie"), "label": str(group["label"]), "plan_ids": list(group["plan_ids"])}
              for group in groups]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir/"receipts").mkdir(exist_ok=True)
    for row in rows:
        if row["_kind"] == "receipt":
            # A receipt-file entry is copied unchanged.
            row["_receipt"] = receipt.default_name(row["plan_id"])
            file = registry/"entries"/row["plan_id"]/registry_module.RECEIPT_FILE
            data = file.read_bytes()
            (out_dir/"receipts"/row["_receipt"]).write_bytes(data)
            row["_check"] = _check_link(file, data)
            continue
        # A plan that is unsupported or too large for one file gets no receipt file and no link.
        try:
            label = receipt.make_label(row["title"], row["submitted_by"], row["links"])
            data, _ = receipt.build(registry/"entries"/row["plan_id"], row["plan_id"],
                                    label=None if receipt.label_problem(label) else label,
                                    plans=registry_module.place_in_repo(row["claim"])[1])
        except TallyLockError as error:
            if error.code != 4:
                raise
            row["_receipt"] = None
            continue
        row["_receipt"] = receipt.default_name(row["plan_id"])
        (out_dir/"receipts"/row["_receipt"]).write_bytes(data)
    public = [{key: value for key, value in row.items() if not key.startswith("_")} for row in rows]
    data = {"format": BOARD_FORMAT, "rows": public, "could_not_verify": excluded, "groups": groups}
    (out_dir/"entries.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    (out_dir/"index.html").write_text(_html(rows, excluded, groups, asks))
    # The repository that the links to the check page name, for whoever publishes the board of a private one.
    named = next((row["_check"].partition("#gh=")[2] for row in rows if "#gh=" in row["_check"]), None)
    return {"format": BOARD_FORMAT, "rows": len(rows), "excluded": len(excluded),
            "receipts": sum(1 for row in rows if row["_receipt"]), "check_links": named and "/".join(named.split("/")[:2]), "out": str(out_dir)}
