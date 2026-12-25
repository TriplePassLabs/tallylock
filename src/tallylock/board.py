"""A static board of verified registry entries: one HTML file, entries.json and a receipt file per entry.

Three levels: the tests, the models of a test, and one model with its record. The page is plain HTML that works without scripts. One inline
script adds the animation, the buttons for the settings, links to a test or an entry, the Esc key, copy buttons and an open page on paper; it
never inserts entry text into the page. Words that only the owner of the board can say come from board.json in the registry.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from html import escape
import json
from math import ceil, floor, log10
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
:root { color-scheme: dark; --bg: #000000; --ink: #f4f6f8; --read: #c9d3de; --muted: #a5b0be; --accent: #6aa8f0; --rule: #243247; --soft: #172131;
  --edge: #4a5d7a; --panel-hi: #0a111c; --warn: #ffd9a0; --bad: #ff9d8a; --grid: 300px minmax(0, 1fr) 200px 40px; --ease: cubic-bezier(.2,.8,.2,1);
  --sans: "Board font", "Schibsted Grotesk", system-ui, sans-serif; }
/* Dark by design. On paper, or when a reader asks for light and more contrast, it is black on white. */
@media print, (prefers-color-scheme: light) and (prefers-contrast: more) { :root { color-scheme: light; --bg: #ffffff; --ink: #000000; --read: #222222; --muted: #444444;
  --accent: #1d5ca8; --rule: #999999; --soft: #bbbbbb; --edge: #555555; --panel-hi: #f4f6f8; --warn: #7a5600; --bad: #a3271f; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scrollbar-width: none; scroll-padding-top: 12px; }
html::-webkit-scrollbar { display: none; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.45 var(--sans); -webkit-font-smoothing: antialiased; overflow-x: clip; }
a { color: var(--accent); }
p, h2, h3 { margin: 0; }
p, li, dd, h2, h3, code, .kind, .span b { overflow-wrap: anywhere; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.warn, .untimed { color: var(--warn); }
.bad { color: var(--bad); }
.top { display: flex; flex-wrap: wrap; align-items: center; gap: 0 22px; padding: 14px 24px; max-width: 1168px; margin: 0 auto; }
.top a { color: var(--ink); padding: 12px 0; font-weight: 600; font-size: 15px; text-underline-offset: 4px; }
.top nav { display: flex; flex-wrap: wrap; gap: 0 18px; }
.top .home { font-weight: 900; text-decoration: none; letter-spacing: 0.01em; }
.home i { color: var(--accent); font-style: normal; }
main { max-width: 1168px; margin: 0 auto; padding: 10px 24px 30px; }
h1 { font-size: clamp(3rem, 6vw, 4.8rem); line-height: 0.9; letter-spacing: -0.05em; font-weight: 900; margin: 0 0 16px -0.04em; }
.intro { display: flex; justify-content: space-between; align-items: baseline; gap: 24px; }
.lead { font-size: 18px; color: var(--read); max-width: 36em; }
.sum { color: var(--muted); font-size: 16px; white-space: nowrap; }
.sum b { color: var(--ink); font-weight: 800; font-size: 22px; letter-spacing: -0.02em; }
.sum b:not(:first-child) { margin-left: 14px; }
.intro ~ .warn { margin-top: 10px; font-size: 15px; }
summary { list-style: none; cursor: pointer; -webkit-tap-highlight-color: transparent; }
summary::-webkit-details-marker { display: none; }
/* A closed test: its name, every model as a dot, and from where to where the scores go. */
.scale { display: grid; grid-template-columns: var(--grid); gap: 24px; color: var(--muted); font-size: 14px; margin: 20px 0 4px; }
.scale .wide { display: flex; justify-content: space-between; }
.scale > :only-child { grid-column: 1 / -1; }
.slim { display: none; }
.bench { border-top: 1px solid var(--rule); }
.bench:last-of-type { border-bottom: 1px solid var(--rule); }
.test > summary { display: grid; grid-template-columns: var(--grid); gap: 24px; align-items: center; min-height: 76px; padding: 8px 0; }
.test h2, .span b { font-weight: 800; font-size: 26px; letter-spacing: -0.035em; line-height: 1.1; }
.test h2.long { font-size: 21px; letter-spacing: -0.025em; }
.kind, .span span { display: block; color: var(--muted); font-size: 15px; }
.name .warn { display: block; font-size: 14px; }
.span { text-align: right; }
.span b { display: block; font-size: 20px; letter-spacing: -0.02em; color: var(--accent); line-height: 1.3; }
.mini { position: relative; height: 16px; background: linear-gradient(var(--rule), var(--rule)) 0 50% / 100% 1px no-repeat; }
.mini u { position: absolute; left: calc(var(--x) * 1%); top: 50%; width: 12px; height: 12px; margin: -6px 0 0 -6px; border-radius: 50%; background: var(--accent);
  box-shadow: 0 0 0 2px var(--bg); transition: transform 0.35s var(--ease); }
.test > summary:hover .mini u { transform: scale(1.35); }
.test[open] > summary .mini { opacity: 0.35; }
.chev { width: 11px; height: 11px; border-right: 2.5px solid var(--muted); border-bottom: 2.5px solid var(--muted); transform: rotate(45deg); justify-self: center;
  margin-top: -5px; transition: transform 0.35s var(--ease); }
details[open] > summary > .chev { transform: rotate(-135deg); margin-top: 5px; border-color: var(--accent); }
.body { padding: 0 0 26px; }
.what { color: var(--read); max-width: 46em; margin-bottom: 14px; }
.body > .warn, .body > .asks { max-width: 46em; margin-bottom: 14px; }
.pick { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.pick button { font: 600 15px/1.1 var(--sans); color: var(--ink); background: none; border: 1px solid var(--edge); border-radius: 3px; padding: 13px; cursor: pointer;
  max-width: 100%; text-align: left; overflow-wrap: anywhere; }
.pick [aria-pressed=true] { background: var(--accent); border-color: var(--accent); color: var(--bg); font-weight: 700; }
html:not(.js) .pick { display: none; }
.js .set.off { display: none; }
.set + .set, .apart { margin-top: 18px; }
.setting { color: var(--muted); font-size: 14px; }
.setting b { color: var(--read); font-weight: 600; }
.chip { display: inline-block; max-width: 100%; margin: 0 14px 2px 0; overflow-wrap: anywhere; }
/* The models of a test. Each thin line is one run, the thick one is the average. */
.axis, .entry > summary { display: grid; grid-template-columns: var(--grid); gap: 0 24px; align-items: center; }
.axis span { grid-column: 2; position: relative; height: 20px; }
.axis i { position: absolute; left: calc(var(--x) * 1%); transform: translateX(-50%); font-style: normal; font-size: 13px; color: var(--muted); white-space: nowrap; }
.axis .own i, .axis .edge { transform: translateX(calc(var(--x) * -1%)); }
.ladder { list-style: none; margin: 0; padding: 0; }
.ladder > li { border-top: 1px solid var(--soft); }
.entry, .entry > summary { transition: background 0.25s, box-shadow 0.25s; }
.entry > summary { min-height: 46px; padding: 10px 0; }
.entry[open] { background: var(--panel-hi); box-shadow: -18px 0 var(--panel-hi), 18px 0 var(--panel-hi); }
@media (hover: hover) { .entry:hover { background: var(--panel-hi); box-shadow: -18px 0 var(--panel-hi), 18px 0 var(--panel-hi); } }
.who { min-width: 0; }
.who h3 { font-size: 17px; letter-spacing: -0.02em; line-height: 1.25; font-weight: 700; }
.flags { display: block; font-size: 13.5px; line-height: 1.35; }
.entry .num { font-size: 20px; font-weight: 800; letter-spacing: -0.02em; text-align: right; overflow-wrap: anywhere; }
.strip { position: relative; height: 24px; background: linear-gradient(var(--soft), var(--soft)) 0 50% / 100% 1px no-repeat; }
.strip i, .strip u { position: absolute; left: calc(var(--x) * 1%); top: 4px; bottom: 4px; width: 1.5px; margin-left: -0.75px; background: var(--ink); opacity: 0.7; }
.strip u { top: -1px; bottom: -1px; width: 4px; margin-left: -2px; border-radius: 2px; background: var(--accent); opacity: 1; }
.ladder > .tie-link { border: 0; font-size: 13.5px; line-height: 18px; color: var(--accent); margin: -9px 0; position: relative; z-index: 1; width: max-content; max-width: 100%;
  background: var(--bg); padding: 0 8px 0 0; }
.in { padding: 8px 0 22px; }
.big { display: flex; flex-wrap: wrap; gap: 10px 40px; margin: 0 0 16px; }
.big dt { color: var(--muted); font-size: 14px; }
.big dd { margin: 0; font-size: 30px; font-weight: 900; letter-spacing: -0.04em; line-height: 1.1; }
.big .us { color: var(--accent); }
.pm { font-size: 15px; color: var(--read); margin: -6px 0 16px; }
.go { display: flex; flex-wrap: wrap; gap: 8px; }
.btn { display: inline-block; background: var(--ink); color: var(--bg); font-weight: 700; font-size: 15px; line-height: 1; padding: 15px 14px; border-radius: 3px;
  text-decoration: none; }
.ghost { background: none; color: var(--ink); box-shadow: inset 0 0 0 1px var(--edge); }
.fine { color: var(--muted); font-size: 15px; max-width: 46em; margin-top: 16px; }
.near { margin: 0 0 10px; font-size: 14px; }
.more { margin-top: 8px; } .more + .more { margin-top: 0; }
.more > summary { display: inline-block; padding: 12px 0; font-weight: 700; font-size: 15px; text-decoration: underline; text-underline-offset: 4px;
  text-decoration-color: var(--edge); }
.more[open] > summary { color: var(--accent); }
/* The long record. */
.old { font-size: 15px; color: var(--read); max-width: 62em; overflow-wrap: anywhere; }
.old p, .old div, .old ol, .old ul { margin-top: 10px; }
.old h3 { font-size: 16px; color: var(--ink); margin: 18px 0 4px; }
.old .bench-title { font-weight: 800; color: var(--ink); }
.old .chip { margin-right: 16px; color: var(--muted); }
.old .chip b { color: var(--read); }
.old .note, .old .by { color: var(--muted); }
.old code, .old .mono, .old .claim, .each { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13px; }
.old .cmd { display: block; user-select: all; }
.old .each { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(86px, 1fr)); gap: 4px 12px; }
.each b { display: inline-block; min-width: 24px; color: var(--muted); font-weight: 500; }
.each .bad, .each .no { font-family: var(--sans); }
.old dl { margin: 0; }
.old dl div { margin-top: 8px; }
.old dt { color: var(--muted); font-size: 14px; }
.old dd { margin: 0; line-height: 1.4; }
.old .timeline { padding-left: 18px; margin: 0; }
.timeline li { margin-top: 8px; }
.timeline li.wait::marker { color: var(--warn); }
.timeline strong { display: block; color: var(--ink); }
button.copy { font: 600 14px/1 var(--sans); color: var(--ink); background: none; border: 1px solid var(--edge); border-radius: 3px; padding: 14px; margin: 6px 0; cursor: pointer; }
.after { margin-top: 26px; font-size: 15px; color: var(--read); }
.after h2 { font-size: 17px; color: var(--ink); }
.after ul { padding-left: 18px; margin: 6px 0 0; }
footer { color: var(--muted); font-size: 14px; margin-top: 18px; max-width: 52em; }
footer p + p { margin-top: 8px; }
@media (max-width: 900px) {
  .top { padding: 8px 18px; gap: 0 16px; } .top nav { gap: 0 14px; }
  main { padding: 10px 18px 20px; }
  h1 { font-size: 3.15rem; margin-bottom: 12px; } .lead { font-size: 17px; }
  .intro { display: block; } .sum { margin: 10px 0 14px; }
  .scale { display: block; margin: 0 0 10px; } .scale .wide { display: none; } .slim { display: inline; }
  .test > summary { grid-template-columns: minmax(38%, 1fr) auto 22px; gap: 2px 12px; padding: 14px 0 16px; min-height: 0; }
  .test h2 { font-size: 25px; } .test h2.long { font-size: 18px; } .warn + .scale { margin-top: 10px; } .kind, .span span { font-size: 14px; } .span b { font-size: 18px; line-height: 1.52; }
  .span { max-width: 46vw; }
  .mini { grid-column: 1 / -1; grid-row: 2; margin-top: 8px; } .test[open] > summary .mini { display: none; }
  .axis, .axis span { display: block; }
  .entry > summary { grid-template-columns: minmax(0, 1fr) auto 22px; gap: 0 12px; min-height: 62px; padding: 7px 0 10px; }
  .entry .strip { grid-column: 1 / -1; grid-row: 2; height: 20px; }
  .who h3 { font-size: 16px; } .entry .num { font-size: 18px; max-width: 46vw; }
  .big { gap: 8px 26px; } .big dd { font-size: 26px; }
  .ladder > .tie-link { line-height: 16px; margin: -8px 0; } .tie-link + li > .entry > summary { padding-top: 12px; }
}
@media (max-width: 350px) {
  .top { gap: 0 12px; } .top nav { gap: 0 12px; } .top a { font-size: 14px; }
  .test h2 { font-size: 22px; } .kind, .span span { font-size: 13px; } .who h3 { font-size: 15px; }
  .btn { padding: 15px 11px; } .sum b:not(:first-child) { margin-left: 8px; } .pick button { padding: 13px 9px; font-size: 14px; }
}
/* On paper everything is open, and there is nothing to press. */
@media print {
  details::details-content { display: block; content-visibility: visible; height: auto; }
  .js .set.off { display: block; } .pick, .go, .top nav, .chev, button.copy { display: none; }
  .entry[open] { background: none; box-shadow: none; } .entry > summary, .test > summary { break-after: avoid; }
  * { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
}
/* A high-contrast mode takes the backgrounds away. The marks of the charts get the text colour. */
@media (forced-colors: active) { .mini u, .strip i, .strip u { background: CanvasText; forced-color-adjust: none; } .btn, .pick button { border: 1px solid; }
  .pick [aria-pressed=true] { background: Highlight; color: HighlightText; forced-color-adjust: none; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; } }
"""

# Progressive enhancement only: opening and closing, the buttons for the settings, links, Esc, copy and print. It reads ids and text, never writes HTML.
_SCRIPT = """
(() => {
  const d = document, all = (q, p = d) => [...p.querySelectorAll(q)], still = matchMedia("(prefers-reduced-motion: reduce)");
  d.documentElement.classList.add("js");
  // The part under a line grows and shrinks by script: Safari does not open ::details-content after a tap.
  const stop = (el) => { if (el.run) { el.run.cancel(); el.run = null; } };
  const move = (el, open) => {
    const part = el.querySelector(":scope > summary ~ *");
    stop(el);
    if (open) el.open = true;
    el.want = open;
    if (still.matches || !part || !part.animate) { el.open = open; return; }
    const clip = { overflow: "clip", overflowClipMargin: "18px" };
    const ends = [{ height: "0px", opacity: 0, paddingBlock: 0, ...clip }, { height: part.offsetHeight + "px", opacity: 1, ...clip }];
    el.run = part.animate(open ? ends : ends.reverse(), { duration: open ? 420 : 260, easing: "cubic-bezier(.2,.8,.2,1)" });
    el.run.onfinish = () => { if (!open) el.open = false; el.run = null; };
  };
  const isOpen = (el) => (el.run ? el.want : el.open);
  const setHash = (id) => history.replaceState(null, "", id ? "#" + id : location.pathname + location.search);
  // The page keeps its height while a part grows. Else, near its end, the browser would have to scroll back.
  let timer = 0;
  const hold = () => {
    d.body.style.minHeight = d.documentElement.scrollHeight + "px";
    clearTimeout(timer);
    timer = setTimeout(() => { d.body.style.minHeight = ""; }, 450);
  };
  // Open one, close its neighbours at once, and keep the tapped line where the finger is.
  const toggle = (kind, el) => {
    const line = el.querySelector("summary"), open = !isOpen(el), y = line.getBoundingClientRect().top;
    if (open) hold();
    if (open) for (const other of all(kind)) if (other !== el && other.open) { stop(other); other.open = false; }
    scrollBy(0, line.getBoundingClientRect().top - y);
    move(el, open);
    setHash(open ? el.id : "");
  };
  for (const kind of [".test", ".entry", ".more"]) for (const el of all(kind)) {
    el.querySelector("summary").addEventListener("click", (event) => {
      event.preventDefault();
      if (kind === ".more") move(el, !isOpen(el)); else toggle(kind, el);
    });
  }
  addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const el = d.querySelector(".entry[open]") || d.querySelector(".test[open]");
    if (el) { move(el, false); setHash(""); el.querySelector("summary").focus({ preventScroll: true }); }
  });
  for (const test of all(".test")) {
    const buttons = all(".pick button", test), sets = all(".set", test);
    test.pick = (set) => {
      const at = sets.indexOf(set);
      if (at < 0 || !buttons.length) return;
      buttons.forEach((button, k) => button.setAttribute("aria-pressed", k === at));
      sets.forEach((other, k) => other.classList.toggle("off", k !== at));
    };
    buttons.forEach((button, k) => button.addEventListener("click", () => test.pick(sets[k])));
    test.pick(sets[0]);
  }
  const fromHash = () => {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch { return false; }
    const el = id && d.getElementById(id), test = el && el.closest(".test");
    if (!test) return false;
    for (const other of all(".test[open], .entry[open]")) { stop(other); other.open = false; }
    test.open = true;
    const entry = el.closest(".entry");
    if (entry) { test.pick(entry.closest(".set")); entry.open = true; }
    (entry || test).scrollIntoView({ block: "start" });
    return true;
  };
  if (!fromHash() && innerWidth > 900 && d.querySelector(".test")) d.querySelector(".test").open = true;
  addEventListener("hashchange", fromHash);
  let shut = [];
  addEventListener("beforeprint", () => { shut = all("details:not([open])"); for (const el of all("details")) { stop(el); el.open = true; } });
  addEventListener("afterprint", () => { for (const el of shut) el.open = false; shut = []; });
  for (const button of all("button.copy")) {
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


def _tests(rows) -> list[dict]:
    """The tests of the board: the rows of one lock, or the plain plans on one dataset, each with its lists. Only what TallyLock compares
    stands in one list: with the same lock or dataset, harness, prompt, settings and metrics. The oldest checked time comes first.
    digest: what the words of the owner go by. A plain plan can name any digest, so the one of a lock on the board belongs to that lock alone."""
    from . import boardlock
    found, locks = {}, {row["lock"]["sha256"] for row in rows if "lock" in row}
    for row in rows:
        dataset = (row["setup"].get("dataset") or {}) if isinstance(row["setup"], dict) else None
        key = (("lock", row["lock"]["sha256"]) if "lock" in row else ("none",) if dataset is None else
               ("dataset", json.dumps(dataset.get("sha256") or [dataset.get("name"), dataset.get("version")])))
        found.setdefault(key, []).append(row)
    return [{"rows": own, "lists": boardlock.groups(own), "digest": own[0]["lock"]["sha256"] if key[0] == "lock" else None if (named := _dataset_digest(own[0]["setup"])) in locks else named}
            for key, own in sorted(found.items(), key=lambda item: boardlock.since(item[1]))]


def _anchors(rows) -> dict[str, str]:
    """The name in the link of each entry, given out in the order that the page had up to 0.3.9: a link from then still opens the same entry."""
    from . import boardlock
    sections, used = {}, set()
    for row in rows:
        sections.setdefault(row["lock"]["sha256"] if "lock" in row else _benchmark_key(row["setup"]), []).append(row)
    order = list(sections.values())
    if any("lock" in row for row in rows):
        order.sort(key=boardlock.since)
    return {row["plan_id"]: _slug(row["title"], used) for section in order
            for group in (boardlock.groups(section) if "lock" in section[0] else [section]) for row in group}


def _benchmark_name(setup) -> str:
    dataset = (setup or {}).get("dataset") or {} if isinstance(setup, dict) else {}
    return dataset.get("name") or ("No setup recorded" if not isinstance(setup, dict) else "Unnamed dataset")


def _axis(rows):
    """From where to where the lines of a test go: every run and every 95% range, with some room. Equal scores get a scale too."""
    values = []
    for row in rows:
        values += [float(s) for s in row["_scores"]]
        if row["score"] is not None and row["range"] is not None:
            values += [float(row["score"]) - float(row["range"]), float(row["score"]) + float(row["range"])]
    if not values:
        return None
    low, high = min(values), max(values)
    pad = (high - low) * 0.08 if high > low else abs(high) * 0.01 or 0.01
    return low - pad, high + pad


def _at(axis, value) -> str:
    low, high = axis
    return f"{max(0.0, min(100.0, (float(value) - low) / (high - low) * 100)):.2f}"


def _ticks(axis, share: bool) -> list[tuple[str, str]]:
    """Two to five round numbers with their places. share: they are said as percentages."""
    low, high = (end * (100 if share else 1) for end in axis)
    most = floor(log10(high - low))
    steps = {(digit, power): range(ceil(low / (digit * 10.0**power) - 1e-9), floor(high / (digit * 10.0**power) + 1e-9) + 1)
             for power in range(most - 1, most + 1) for digit in (1, 2, 5)}
    digit, power = min(steps, key=lambda step: abs(len(steps[step]) - 3))
    return [(f"{k * digit * 10.0**power:,.{max(0, -power)}f}{'%' if share else ''}", _at((low, high), k * digit * 10.0**power)) for k in steps[digit, power]]


def _label(text: str, place: str) -> str:
    """A number of the scale. One near an end leans inwards, so that no part of it stands outside of a small screen."""
    edge = "" if 8 <= float(place) <= 92 else ' class="edge"'
    return f'<i{edge} style="--x:{place}">{text}</i>'


def _apart(ticks: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Those that do not lie on each other on a small phone: 284 pixels for the line and 7.5 for a character."""
    shown = []
    for text, place in ticks:
        wide = 7.5 * len(text) + 6
        # A number moves to the left by its place in percent, so that the last one ends with the line.
        if not shown or (float(place) - float(shown[-1][1])) * (284 - wide) >= 100 * wide:
            shown.append((text, place))
    return shown


def _figure(text: str, share: bool) -> str:
    """A score of the page. Only a share of cases is said in percent; any other number stays as it is."""
    return f"{_hundredfold(text)}%" if share else _cell(text)


def _hundredfold(text: str) -> str:
    number = Decimal(text) * 100
    return f"{number:.{max(1, -number.as_tuple().exponent - 2)}f}" if "." in text else f"{number:.1f}"


def _whole(text: str, share: bool) -> str:
    """The same without decimals, for a closed test. 99.6% is not 100%."""
    if not share:
        return _cell(text)
    number = Decimal(text) * 100
    whole = number.quantize(Decimal(1), ROUND_HALF_UP)
    return _figure(text, True) if whole in (0, 100) and whole != number else f"{whole}%"


def _shares(rows) -> bool:
    """Whether the scores of a test are shares of its cases: a pass rate under a lock, or counts such as 107 of 400 in every run."""
    if "lock" in rows[0]:
        return True
    return all(row["_of"] and all(0 <= score <= 1 for score in row["_scores"]) for row in rows if row["score"] is not None)


def _counted(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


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
    """The buttons of an opened card. A plan that is unsupported or too large for one file has no receipt file."""
    return (f'<p class="go"><a class="btn" href="{_cell(row["_check"])}">Check it in your browser</a>'
            f'<a class="btn ghost" href="receipts/{row["_receipt"]}" download>Receipt file</a></p>' if row["_receipt"] else "")


def _every_run(row) -> str:
    """Each run by its number: its score, or how it ended."""
    items = "".join(
        f'<li class="bad"><b>{attempt["seq"]}</b>✕ {_OUTCOMES[attempt["outcome"]]}</li>' if attempt["outcome"] != "completed" else
        f'<li class="no"><b>{attempt["seq"]}</b>no score</li>' if attempt["score"] is None else
        f'<li><b>{attempt["seq"]}</b>{attempt["score"]}</li>' for attempt in row["attempts"])
    if not row["failed"]:
        fails = ""
    elif "lock" in row:
        fails = f'<p class="bad">{_counted(row["failed"], "run")} without a result: counted in the claim as failed, never averaged in.</p>'
    else:
        fails = f'<p class="bad">{_counted(row["failed"], "failed run")}: counted in the claim, never averaged in.</p>'
    return f'<div class="runs"><h3>Each run</h3><ol class="each">{items}</ol>{fails}</div>'


def _to_check(row, name):
    """The end of every card: the claim to copy, and the command that checks it."""
    short = row["plan_id"][:12]
    links = " ".join(f'<a href="{_cell(link)}" rel="noopener nofollow">{_cell(link)}</a>' for link in row["links"])
    # The locked plan number proves earlier plans exist; a larger claimed count alone is not checked. No warning: a board cannot tell
    # whether they are on it as entries of their own.
    earlier = (f'<p class="note">This record is number {row["_number"]} in the folder that it comes from. ' + (
        'The earlier one is not part of this entry. It can be an entry of its own.' if row["_number"] == 2 else
        'The earlier ones are not part of this entry. They can be entries of their own.') + '</p>' if row["_number"] > 1 else "")
    return [f'<div class="block"><div class="bar"><h3>{name}</h3><button class="copy" type="button" data-copy="claim:{short}" hidden>Copy</button></div>'
            f'{_BEST_FIRST if re.match(r"[0-9.]+ best of ", row["claim"]) else ""}<p class="claim" id="claim:{short}">{_cell(row["claim"])}</p>{earlier}</div>',
            f'<div class="block"><div class="bar"><h3>Re-check it yourself</h3><button class="copy" type="button" data-copy="check:{short}" hidden>Copy</button></div>'
            f'<code class="cmd" id="check:{short}">{_cell(row["recheck"])}</code>'
            f'<p class="note">Replace REGISTRY with the path of your registry checkout. Plan <span class="mono">{short}</span>.'
            f'{" Links: " + links if links else ""}</p></div>']


def _panel(row, peers, names) -> list[str]:
    """The long record of a plain plan. peers: the others in its list."""
    versus = "".join(f'<span class="chip {css}">{text}</span>' for css, text in (_verdict(row, other, names) for other in peers))
    model = ((row["setup"] or {}).get("model") or {}).get("name")
    facts = [("Score", _cell(_score(row))), ("Best run", f'{_cell(row["best"])} <span class="by">(not the score)</span>'),
             ("Runs", f'{row["runs"]} recorded, {row["failed"]} failed'), ("Model", _cell(model or "not recorded")), *_origin(row)]
    return [_every_run(row), '<dl class="facts">' + "".join(f'<div><dt>{name}</dt><dd>{value}</dd></div>' for name, value in facts) + '</dl>',
            f'<div><h3>Record</h3>{_timeline(row)}</div>',
            f'<div><h3>Against the others here</h3><div class="versus">{versus}</div></div>' if versus else "", *_to_check(row, "Claim line")]


def _flags(row) -> str:
    """What a reader has to know before opening a card: runs that failed or have no score, and a time that nobody checked."""
    ends = Counter(attempt["outcome"] for attempt in row["attempts"])
    parts = [f'<span class="bad">✕ {ends[name]:,} of {_counted(row["runs"], "run")} {word}</span>' for name, word in _OUTCOMES.items() if ends[name]]
    if row["unscored"]:
        parts.append(f'<span class="bad">{_counted(row["unscored"], "run")} without a score</span>')
    if row["_lacks"]:
        parts.append(f'<span class="untimed">{row["_lacks"]}</span>')
    return f'<span class="flags">{", ".join(parts)}</span>' if parts else ""


def _entry(row, axis, share, slug, names, group) -> str:
    """One model of a test: a line with its name, its runs and its average, behind it the average with its range, and behind that the record."""
    from . import boardlock
    locked, shown, runs = "lock" in row, names[row["plan_id"]], [a["score"] for a in row["attempts"] if a["outcome"] == "completed" and a["score"] is not None]
    counted = _counted(row["runs"], "run") + (f', {row["failed"]:,} failed' if row["failed"] else "")
    if row["score"] is None:
        score, strip = "no score", '<span class="strip"></span>'
        inside = f'<p class="pm">{"No run ended with a result" if not row["completed"] else "No run has a score"}, so there is no average. The record has {counted}.</p>'
    else:
        low, high = min(runs, key=Decimal), max(runs, key=Decimal)
        score = _figure(row["score"], share)
        strip = (f'<span class="strip" role="img" aria-label="{counted}, from {_figure(low, share)} to {_figure(high, share)}">'
                 + "".join(f'<i style="--x:{_at(axis, run)}"></i>' for run in runs) + f'<u style="--x:{_at(axis, row["score"])}"></u></span>')
        half = row["range"] and (f"{_hundredfold(row['range'])} points" if share else _cell(row["range"]))
        spread = f"The average is good to ± {half} (95% range)." if half else "There is one run with a score, so nobody knows its range."
        inside = (f'<dl class="big"><div><dt>Average of {counted}</dt><dd class="us">{score}</dd></div><div><dt>Lowest run</dt><dd>{_figure(low, share)}</dd></div>'
                  f'<div><dt>Highest run</dt><dd>{_figure(high, share)}</dd></div></dl><p class="pm">{spread}</p>')
    # What is shortened on the line stands here in full.
    record = [f'<p class="fulltitle">{_cell(row["title"])}</p>' if shown != row["title"] else "",
              f'<p>In this record {row["score"]} means {score}. The score is the average, not the best run.</p>' if share and row["score"] is not None else ""]
    record += boardlock.panel(row, group, names) if locked else _panel(row, [other for other in group if other is not row], names)
    return (f'<details class="entry" id="{slug}"><summary><span class="who"><h3>{_cell(shown)}</h3>{_flags(row)}</span>{strip}'
            f'<span class="num">{score}</span><span class="chev" aria-hidden="true"></span></summary>\n<div class="in">{inside}{_in_browser(row)}'
            f'<details class="more"><summary>The full record</summary><div class="old">{"".join(record)}</div></details></div></details>')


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
_ALL_UNTIMED = '<p class="warn">No record here has a checked time. A record that somebody rewrote from start to end would look the same.</p>\n'
_OUTCOMES = {"failed": "failed", "aborted": "aborted", "budget_exceeded": "over budget"}


def _senders(rows) -> str:
    """Whom the records name as their submitter, when that is one to three names. Nobody should have to open one to see that."""
    found = sorted(Counter(row["submitted_by"] for row in rows).items(), key=lambda item: (-item[1], item[0]))
    if not 1 <= len(found) <= 3:
        return ""
    if len(found) == 1:
        [(name, number)] = found
        who = "The record names" if number == 1 else "Both records name" if number == 2 else f"All {number:,} records name"
        return f'<p class="from">{who} {_quote(name)} as {"its" if number == 1 else "their"} submitter.</p>\n'
    # Two names can be two spellings of one submitter, and nobody checks that. So the names are counted, and not the submitters.
    named = [f'{_quote(name)} ({_counted(number, "record")})' for name, number in found]
    return f'<p class="from">As their submitter, the records name {", ".join(named[:-1])} and {named[-1]}.</p>\n'


def _models(rows, lists) -> tuple[list, str]:
    """The dots of a test and how many models they are: its first setting, when every model has that one. Else every record is a dot,
    and where a model has two of them, or no name, only the records can be counted."""
    own = [[((row["setup"] or {}).get("model") or {}).get("name") for row in group] for group in lists]
    names = {name for group in own for name in group}
    if all(names) and all(len(set(group)) == len(group) for group in own):
        if names == set(own[0]):
            return lists[0], _counted(len(names), "model")
        if len(names) == len(rows):
            return rows, _counted(len(names), "model")
    return rows, _counted(len(rows), "record")


def _test(test, words, remark, name, anchors, names, asks) -> str:
    """One test: a closed line, and behind it its lists of models. words: what the owner of the board says of it, all optional."""
    from . import boardlock
    rows, lists = test["rows"], test["lists"]
    share, locked = _shares(rows), "lock" in rows[0]
    axis = boardlock.axis(rows) if share else _axis(rows)
    dotted, number = _models(rows, lists)
    scores = [row["score"] for row in dotted if row["score"] is not None] or [row["score"] for row in rows if row["score"] is not None]
    dots = "".join(f'<u style="--x:{_at((0, 1) if share else axis, score)}"></u>' for score in scores)
    low, high = (_whole(end(scores, key=Decimal), share) for end in (min, max)) if scores else ("", "")
    span = "no score" if not scores else low if low == high else f"{low} to {high}"
    facts = [number, _counted(sum(row["runs"] for row in rows), "run"), *([] if share else ["own scale"])]
    long, digest = _benchmark_name(rows[0]["setup"]) if not locked else rows[0]["lock"]["name"], test["digest"]
    shown = boardlock.text(words.get("name") or long)
    long_name = ' class="long"' if len(words.get("name") or long) > 28 else ""
    kind = f'<span class="kind">{boardlock.text(words["kind"])}</span>' if "kind" in words else ""
    twin = '<span class="warn">Not the only test with a name like this</span>' if remark else ""
    said = f'<p class="what">{boardlock.text(words["about"])}</p>\n' if "about" in words else _asked(asks, digest)

    # A list for each setting, and those that nobody can rank always in sight below them.
    lines, labels, shared = boardlock.settings(lists)
    ranked = [group for group in lists if not group[0].get("_unranked")]
    pick, parts = "", []
    if len(ranked) > 1:
        buttons = "".join(f'<button type="button" aria-pressed="{str(not k).lower()}">{boardlock.text(label)}</button>' for k, label in enumerate(labels))
        warm = any(label.startswith("Temperature ") for label in labels)
        pick = (f'<div class="pick" role="group" aria-label="Pick a setting">{buttons}</div>\n'
                + ('<p class="fine near">Temperature sets how freely a model picks its words. Even at 0, runs can differ a little.</p>\n' if warm else ""))
    scale = "" if axis is None else (f'<div class="axis" aria-hidden="true"><span class="{"" if share else "own"}">'
                                     + "".join(_label(text, place) for text, place in _apart(_ticks(axis, share))) + '</span></div>\n')
    for group, line in zip(lists, lines):
        why = group[0].get("_unranked")
        items = []
        for place, row in enumerate(group):
            if place and not why and (state := _next_to(group[place - 1], row)) != "apart":
                items.append('<li class="tie-link">' + ("These two are too close to call" if state == "close" else "Not enough runs to tell these two apart") + '</li>\n')
            items.append(f'<li>{_entry(row, axis, share, anchors[row["plan_id"]], names, group)}</li>\n')
        parts.append(f'<div class="{"apart" if why else "set"}">{line}{scale}<ol class="ladder">\n{"".join(items)}</ol>\n</div>\n')

    note = boardlock.text(words["order"]) if "order" in words else "Sorted by score." + (" All models of a list have the same recorded prompt and settings." if all(
        (row["setup"] or {}).get("prompt_template_sha256") and (row["setup"] or {}).get("decoding") for row in rows) else "")
    zoomed = "" if axis is None else " The scale is zoomed in." if share and axis != (0, 1) else "" if share else " These scores are no percentages, so the test has a scale of its own."
    marks = "Each thin line is one run, the blue one is the average, and that is the score." if scores else ""
    about = (f'<p class="bench-title">{boardlock.text(long)}</p>\n' + (_asked(asks, digest) if "about" in words else "") + (boardlock.about(rows, lists) if locked else "")
             + (f'<div class="setup">{shared}</div>\n' if shared else "") + ("" if locked else _as_percent(rows)))
    return (f'<section class="bench">\n<details class="test" id="test:{name}"><summary><span class="name"><h2{long_name}>{shown}</h2>{kind}{twin}</span>'
            f'<span class="mini" aria-hidden="true">{dots}</span><span class="span"><b>{span}</b><span>{", ".join(facts)}</span></span>'
            f'<span class="chev" aria-hidden="true"></span></summary>\n<div class="body">{said}{remark}{pick}{"".join(parts)}'
            f'<p class="fine">{marks}{zoomed} {note}</p>\n<details class="more"><summary>About this test</summary><div class="old">{about}</div></details></div></details>\n</section>\n')


def _next_to(upper, lower) -> str:
    """apart, close or few: whether two neighbours in a list are told apart by their runs."""
    if "lock" in lower:
        return lower["_against"][upper["plan_id"]]
    css, _ = _verdict(upper, lower)
    return "few" if min(len(upper["_scores"]), len(lower["_scores"])) < 2 else "close" if css == "tied" else "apart"


def _head(owner) -> str:
    """What the page needs of the site that it stands on. Every address is on that site."""
    font, icon, address = (owner.get(name) for name in ("font", "icon", "address"))
    return ((f'<link rel="icon" href="{_cell(icon)}">\n' if icon else "") + (f'<link rel="canonical" href="{_cell(address)}">\n' if address else ""),
            f'\n@font-face {{ font-family: "Board font"; src: url({font}) format("woff2"); font-weight: 100 900; font-display: swap; }}' if font else "")


def _top(owner) -> str:
    """The line above the title, with the name and the links of the owner."""
    home, links = owner.get("home"), "".join(f'<a href="{_cell(link["link"])}">{_cell(link["text"])}</a>' for link in owner.get("links", ()))
    name = ""
    if home:
        before, accent, after = home["text"].partition(home.get("accent") or "\0")
        name = f'<a class="home" href="{_cell(home["link"])}">{_cell(before)}{f"<i>{_cell(accent)}</i>" if accent else ""}{_cell(after)}</a>'
    return f'<header class="top">{name}{f"<nav>{links}</nav>" if links else ""}</header>\n' if name or links else ""


def _html(rows, excluded, groups, asks, words=None) -> str:
    from . import boardlock
    words = words or {}
    owner, own = words.get("owner", {}), {item["sha256"]: item for item in words.get("tests", ())}
    titles, order = {row["plan_id"]: row["title"] for row in rows}, list(own)
    tests = sorted(_tests(rows), key=lambda test: order.index(test["digest"]) if test["digest"] in own else len(order))
    chosen = any(test["digest"] in own for test in tests)
    locked, plain = any("lock" in row for row in rows), any("lock" not in row for row in rows)
    # What holds for every record stands once, at the top.
    none_timed = bool(rows) and all(_untimed(row) == NO_TIME for row in rows)
    for row in rows:
        row["_lacks"] = "" if none_timed else _untimed(row)
    links, font = _head(owner)
    failed, runs = sum(row["failed"] for row in rows), sum(row["runs"] for row in rows)
    parts = ['<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
             '<meta name="color-scheme" content="dark">\n<meta name="theme-color" content="#000000">\n'
             '<meta name="description" content="AI test scores, each with the record of its runs, computed again from that record.">\n'
             f'<title>TallyLock Receipts Board</title>\n{links}<style>{font}{_STYLE}</style>\n</head>\n<body>\n{_top(owner)}<main>\n<h1>Receipts Board</h1>\n'
             '<div class="intro"><p class="lead">AI test scores, each with the record of its runs. Open a test, then a model.</p>'
             f'<p class="sum"><b>{len(rows):,}</b> record{"" if len(rows) == 1 else "s"} <b>{runs:,}</b> run{"" if runs == 1 else "s"} '
             f'<b>{failed:,}</b> failed run{"" if failed == 1 else "s"}</p></div>\n' + (_ALL_UNTIMED if none_timed else "")]
    if tests:
        kinds, percent = {_models(test["rows"], test["lists"])[1].rpartition(" ")[2].rstrip("s") for test in tests}, [_shares(test["rows"]) for test in tests]
        dot, ends = "model" if kinds == {"model"} else "record", ", from 0% to 100%" if all(percent) else ", in percent from 0 to 100" if any(percent) else ""
        parts.append(f'<p class="scale"><span>Each dot is one {dot}<span class="{"slim" if all(percent) else "most"}">{ends}</span>.</span>'
                     + ('<span class="wide" aria-hidden="true"><span>0%</span><span>100%</span></span>' if all(percent) else "") + '</p>\n')
    else:
        parts.append('<p class="after">No entries have passed verification yet.</p>\n')
    anchors, names, used = _anchors(rows), {}, set()
    for test in tests:
        for group in test["lists"]:
            names.update(_short_titles(group))
    for test, remark in zip(tests, boardlock.remarks(tests, own)):
        said = own.get(test["digest"], {})
        long = test["rows"][0]["lock"]["name"] if "lock" in test["rows"][0] else _benchmark_name(test["rows"][0]["setup"])
        parts.append(_test(test, said, remark, _slug(said.get("name") or long, used), anchors, names, asks))
    if excluded:
        parts.append('<div class="after">\n<h2>Could not verify</h2>\n<p>These entries were left off the board.</p>\n<ul>\n')
        for item in excluded:
            parts.append(f'<li><code>{_cell(item["plan_id"][:12])}</code>: {_cell(item["reason"])}</li>\n')
        parts.append('</ul>\n</div>\n')
    if groups:
        kinds = Counter("not comparable" if group["kind"] == "warning" else "too close to call" for group in groups)
        said = " and ".join(f'{_counted(number, "pair")} {word}' for word, number in sorted(kinds.items(), reverse=True))
        parts.append(f'<details class="more"><summary>Ties and warnings: {said}</summary><div class="old"><ul class="groups">\n')
        for group in groups:
            named = " and ".join(_cell(titles.get(plan_id, plan_id[:8])) for plan_id in group["plan_ids"])
            parts.append(f'<li class="{"warn" if group["kind"] == "warning" else "tied"}"><strong>{_cell(group["label"])}</strong>: {named}</li>\n')
        parts.append('</ul></div></details>\n')
    ruled = any(row.get("_metrics") or row.get("_unranked") for row in rows)
    how = ['The score is the average over the completed runs, with its 95% range. It is not the best run. Failed runs are shown as failed.',
           *(text for lack, text in _LACKS.items() if any(row["_lacks"] == lack for row in rows)),
           *([boardlock.note(plain)] if locked else []),
           'Records stand in one list only when they are of the same test: same dataset, harness, prompt template and decoding settings.'
           + (" With a lock, that is the same lock and the same recorded settings." if locked else "")
           + (" With the format deepeval-test-run-v2, the DeepEval metrics that decide are the same too." if ruled else ""),
           *([_ORDER[chosen]] if len(tests) > 1 else []),
           *(["The short names and the descriptions of the tests are the words of whoever keeps this board. TallyLock does not check them."] if chosen else []),
           'Each entry has a receipt file you can check yourself, in your browser at <a href="../verify/">/tallylock/verify/</a> or with <code>tallylock verify FILE</code>.',
           *(["Some claims count other records in the folder that they come from. An entry here is one record, and shows nothing about the others."]
             if any(row["other_plans_not_in_bundle"] and row["_number"] == 1 for row in rows) else [])]
    parts.append('<details class="more"><summary>How to read this board</summary><div class="old">\n' + "".join(f'<p>{text}</p>\n' for text in how) + (_senders(rows) if "note" in owner else "") + '</div></details>\n<footer>\n'
                 + ("" if "note" in owner else _senders(rows)) + f'<p>{boardlock.text(owner["note"]) + " " if "note" in owner else ""}'
                 'When this page was built, TallyLock computed every score again from its recorded runs. This board ran no test. '
                 f'Built with TallyLock {_cell(__version__)}. The data is in <a href="entries.json">entries.json</a>.</p>\n</footer>\n'
                 '</main>\n<script>' + _SCRIPT + '</script>\n</body>\n</html>\n')
    return "".join(parts)


_ORDER = {False: "The tests stand in the order of their oldest checked time, not of their scores.",
          True: "The owner of this board chose the order of the tests. The others follow in the order of their oldest checked time, not of their scores."}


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
    asks, words = registry_module.benchmarks(registry), registry_module.words(registry)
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
    (out_dir/"index.html").write_text(_html(rows, excluded, groups, asks, words))
    # The repository that the links to the check page name, for whoever publishes the board of a private one.
    named = next((row["_check"].partition("#gh=")[2] for row in rows if "#gh=" in row["_check"]), None)
    return {"format": BOARD_FORMAT, "rows": len(rows), "excluded": len(excluded),
            "receipts": sum(1 for row in rows if row["_receipt"]), "check_links": named and "/".join(named.split("/")[:2]), "out": str(out_dir)}
