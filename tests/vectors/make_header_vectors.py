"""Write the provider (online Bitcoin header) conformance vectors (spec 1B, 8.4) from recorded replies.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_header_vectors.py
Each case gets request.json and replies.json (or evidence.json) and expected.json; see headers/README.md.
Every case runs offline: the harness serves the recorded replies in order and keeps a fake clock.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from bitcoin.core import CBlockHeader, b2lx  # noqa: E402

from tallylock import _http, headers, receipt  # noqa: E402
from tallylock.errors import TallyLockError  # noqa: E402
from test_headers import REGTEST_BITS, synthetic_chain  # noqa: E402


OUT = HERE/"headers"
FIXTURES = HERE.parent/"fixtures"/"headers"
BLOCKSTREAM, MEMPOOL = headers.PROVIDERS
OBSERVED = 1794087110  # 2026-11-07T21:31:50Z, when mainnet-replies.json was recorded


def recorded(name="mainnet-replies.json") -> dict:
    return json.loads((FIXTURES/name).read_text())["providers"]


class Replay:
    """Serve replies in order per URL, record every URL and keep a fake clock that starts at 0."""

    def __init__(self, replies: dict):
        self.replies = {url: list(items) for url, items in replies.items()}
        self.requests, self.sleeps, self.now = [], [], 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def fetch(self, url: str, *, deadline: float):
        self.requests.append(url)
        if not self.replies.get(url):
            raise AssertionError(f"no recorded reply left for {url}")
        reply = self.replies[url].pop(0)
        self.now += reply.get("elapsed", 0)
        if reply.get("network_error"):
            raise _http.NetworkError()
        return _http.Response(reply["status"], reply["body"].encode("latin-1"), reply.get("retry_after"))


@contextmanager
def parameters(request: dict):
    """A test-only difficulty table and work limit, when the case names them; the page never does."""
    saved = headers.DIFFICULTY, headers.POW_LIMIT
    if "difficulty" in request:
        headers.DIFFICULTY = tuple(request["difficulty"])
    if "pow_limit_bits" in request:
        headers.POW_LIMIT = headers.compact_target(request["pow_limit_bits"])
    try:
        yield
    finally:
        headers.DIFFICULTY, headers.POW_LIMIT = saved


def run(request: dict, replies: dict | None = None, evidence: dict | None = None) -> dict:
    """The Python reference result for one case."""
    replay = Replay(replies or {})
    with parameters(request):
        try:
            if evidence is not None:
                summary = headers.check(evidence).summary
            else:
                summary = receipt.observe_online(
                    request["heights"], blocks_on_top=request["blocks_on_top"], fetch=replay.fetch,
                    sleep=replay.sleep, clock=replay.clock, now=lambda: request["now"]).summary
            result = {"ok": True, "kind": None, "code": 0, "summary": summary}
        except TallyLockError as error:
            result = {"ok": False, "kind": error.kind, "code": error.code, "summary": None}
    return {**result, "requests": replay.requests, "sleeps": replay.sleeps}


def ok(body: str) -> dict:
    return {"status": 200, "body": body, "retry_after": None}


def script(maps: dict, heights, blocks_on_top: int) -> dict:
    """The exact replies one successful run needs, in request order, from a provider-to-path table."""
    replies = {}

    def add(provider, path):
        replies.setdefault(provider + path, []).append(ok(maps[provider][path]))
    tips = []
    for provider in headers.PROVIDERS:
        add(provider, "/blocks/tip/height")
        add(provider, "/blocks/tip/hash")
        tips.append(int(maps[provider]["/blocks/tip/height"]))
    ranges = headers._ranges(sorted(set(heights)), blocks_on_top, min(tips))
    for provider in headers.PROVIDERS:
        for start, top in ranges:
            for height in (start, top):
                add(provider, f"/block-height/{height}")
    for start, top in ranges:
        name = maps[BLOCKSTREAM][f"/block-height/{top}"]
        for _ in range(top - start + 1):
            path = f"/block/{name}/header"
            add(BLOCKSTREAM, path)
            name = b2lx(CBlockHeader.deserialize(bytes.fromhex(maps[BLOCKSTREAM][path])).hashPrevBlock)
    return replies


def header_at(table: dict, height: int) -> str:
    return table[f"/block/{table[f'/block-height/{height}']}/header"]


def relink(maps: dict, low: int, high: int, change) -> dict:
    """Rewrite headers low..high with change(header) and fix every link and answer, so only the change is wrong."""
    prev = None
    for height in range(low, high + 1):
        header = CBlockHeader.deserialize(bytes.fromhex(header_at(maps[BLOCKSTREAM], height)))
        forged = change(CBlockHeader(nVersion=header.nVersion, hashPrevBlock=prev or header.hashPrevBlock,
                                     hashMerkleRoot=header.hashMerkleRoot, nTime=header.nTime, nBits=header.nBits,
                                     nNonce=header.nNonce), height)
        prev, name = forged.GetHash(), b2lx(forged.GetHash())
        for table in maps.values():
            table[f"/block-height/{height}"] = name
            table[f"/block/{name}/header"] = forged.serialize().hex()
    return maps


def table_bits() -> list[int]:
    return list(headers.DIFFICULTY)


def cases():
    """Yield (name, request, replies or None, evidence or None, note or None)."""
    def request(heights, blocks_on_top=10, **extra):
        return {"heights": list(heights), "blocks_on_top": blocks_on_top, "now": OBSERVED, **extra}

    def case(name, heights, maps=None, blocks_on_top=10, edit=None, note=None, **extra):
        maps = recorded() if maps is None else maps
        replies = script(maps, heights, blocks_on_top)
        if edit:
            edit(replies)
        return name, request(heights, blocks_on_top, **extra), replies, None, note

    yield case("real-358391", [358391])
    yield case("real-genesis", [0], blocks_on_top=3)
    yield case("real-840000", [840000])
    sample = json.loads((FIXTURES/"sample-replies.json").read_text())
    recorded_at = int(datetime.strptime(sample["recorded_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    yield ("real-sample-975020", request(sample["heights"], 100, now=recorded_at),
           script(sample["providers"], sample["heights"], 100), None, None)

    def tips(second):
        maps = recorded()
        maps[MEMPOOL]["/blocks/tip/height"] = str(second)
        return maps
    yield case("tips-one-apart", [358391], tips(974991))
    yield case("tips-two-apart", [358391], tips(974992))

    def secondary_boundary(replies):
        replies[f"{MEMPOOL}/block-height/358401"] = [ok(recorded()[MEMPOOL]["/block-height/840000"])]
    yield case("secondary-boundary-hash-changed", [358391], edit=secondary_boundary)

    def primary_start(replies):
        replies[f"{BLOCKSTREAM}/block-height/358391"] = [ok(recorded()[BLOCKSTREAM]["/block-height/358392"])]
    yield case("primary-start-answer-changed", [358391], edit=primary_start)

    def nonce_changed(replies):
        url = next(url for url in replies if url.endswith("/header"))
        raw = bytearray(bytes.fromhex(replies[url][0]["body"]))
        raw[-1] ^= 1
        replies[url] = [ok(raw.hex())]
    yield case("header-nonce-changed", [358391], edit=nonce_changed)
    forged = relink(recorded(), 358401, 358401, lambda header, height: CBlockHeader(
        nVersion=header.nVersion, hashPrevBlock=header.hashPrevBlock, hashMerkleRoot=header.hashMerkleRoot,
        nTime=header.nTime, nBits=header.nBits, nNonce=header.nNonce ^ 1))
    yield case("work-fails-with-links-intact", [358391], forged)
    easy = relink(recorded(), 840000, 840010, lambda header, height: CBlockHeader(
        nVersion=header.nVersion, hashPrevBlock=header.hashPrevBlock, hashMerkleRoot=header.hashMerkleRoot,
        nTime=header.nTime, nBits=0x1D00FFFF, nNonce=header.nNonce))
    yield case("difficulty-changed-at-tabled-height", [840000], easy)
    yield case("table-27-periods-old", [840000], difficulty=table_bits()[:390])
    yield case("table-26-periods-old", [840000], difficulty=table_bits()[:391])

    regtest = {"difficulty": [REGTEST_BITS], "pow_limit_bits": REGTEST_BITS}

    def extension(changes):
        return synthetic_chain({}, 2026, lambda height: REGTEST_BITS if height < 2016 else changes.get(height, changes[0]))
    yield case("synthetic-past-table-within-four-times", [2016], extension({0: 0x203FFFFF}), **regtest)
    yield case("synthetic-mid-period-change", [2016], extension({0: 0x203FFFFF, 2020: 0x201FFFFF}), **regtest)
    yield case("synthetic-step-over-four-times", [2016], extension({0: 0x200FFFFF}), **regtest)

    def replace(path, *replies_):
        def edit(replies):
            replies[BLOCKSTREAM + path] = list(replies_) + replies[BLOCKSTREAM + path][1:]
        return edit
    tip = "/blocks/tip/height"
    good_tip = ok(recorded()[BLOCKSTREAM][tip])
    yield case("reply-404", [358391], edit=replace(tip, {"status": 404, "body": "", "retry_after": None}))
    yield case("reply-301-redirect", [358391], edit=replace(tip, {"status": 301, "body": "", "retry_after": None}))
    yield case("reply-429-twice-then-200", [358391], edit=replace(
        tip, {"status": 429, "body": "", "retry_after": None}, {"status": 429, "body": "", "retry_after": None},
        good_tip))
    yield case("reply-500-three-times", [358391], edit=replace(tip, *[{"status": 500, "body": "", "retry_after": None}] * 3))
    yield case("reply-network-error-three-times", [358391], edit=replace(tip, *[{"network_error": True}] * 3))
    yield case("reply-257-bytes", [358391], edit=replace(tip, ok("9" * 257)))
    yield case("reply-abc", [358391], edit=replace(tip, ok("abc")))
    yield case("reply-whitespace-around-body", [358391], edit=replace(tip, ok(" \t\r\n" + good_tip["body"] + "\n\x0b\x0c")))

    def slow(replies):
        for items in replies.values():
            for item in items:
                item["elapsed"] = 10
    yield case("replies-past-the-deadline", [358391], edit=slow)
    yield case("retry-after-past-the-deadline", [358391], edit=replace(
        tip, {"status": 429, "body": "", "retry_after": "500"}, good_tip),
        note="Python reads Retry-After and fails with wait_too_long. The page cannot read the header cross-origin "
             "(Open question 13), so it waits 1 second, retries and is accepted: see expected.json 'without_retry_after'.")
    yield name_only("seventeen-heights", request(range(1000, 1017), 100))
    yield name_only("four-ranges-404-headers", request([1000, 1200, 1400, 1600], 100))
    three = synthetic_chain({}, 1510)
    yield case("three-ranges-303-headers", [1000, 1200, 1400], three, 100, **regtest)

    evidence = observe(recorded(), [358391])
    linked = deepcopy(evidence)
    linked["segments"][0]["headers"][3] = linked["segments"][0]["headers"][0]
    yield "evidence-broken-link", request([358391]), None, linked, None
    worked = deepcopy(evidence)
    raw = bytearray(bytes.fromhex(worked["segments"][0]["headers"][10]))
    raw[-1] ^= 1
    worked["segments"][0]["headers"][10] = raw.hex()
    yield "evidence-work-fails", request([358391]), None, worked, None


def name_only(name, request):
    return name, request, {}, None, None


def observe(maps, heights, blocks_on_top=10):
    replay = Replay(script(maps, heights, blocks_on_top))
    return headers.observe(heights, blocks_on_top=blocks_on_top, fetch=replay.fetch, sleep=replay.sleep,
                           clock=replay.clock, now=lambda: OBSERVED)


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name, request, replies, evidence, note in cases():
        assert name not in names, name
        names.append(name)
        folder = out/name
        folder.mkdir()
        (folder/"request.json").write_text(json.dumps(request, indent=1) + "\n")
        if evidence is not None:
            (folder/"evidence.json").write_text(json.dumps(evidence, indent=1) + "\n")
        else:
            (folder/"replies.json").write_text(json.dumps(replies, indent=1, sort_keys=True) + "\n")
        result = run(request, replies, evidence)
        if note is not None:
            plain = {url: [{**item, "retry_after": None} for item in items] for url, items in replies.items()}
            result = {**result, "note": note, "without_retry_after": run(request, plain)}
        (folder/"expected.json").write_text(json.dumps(result, indent=1) + "\n")
    return names


def load(case: Path) -> tuple[dict, dict | None, dict | None]:
    request = json.loads((case/"request.json").read_text())
    replies = json.loads((case/"replies.json").read_text()) if (case/"replies.json").exists() else None
    evidence = json.loads((case/"evidence.json").read_text()) if (case/"evidence.json").exists() else None
    return request, replies, evidence


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} provider cases to {OUT}")
