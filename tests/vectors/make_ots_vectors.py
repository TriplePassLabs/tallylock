"""Write the OpenTimestamps proof conformance vectors (spec 1B, 8.3) with no network.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_ots_vectors.py
Each case gets proof.ots (or proof.recipe.json), digest.hex, an optional chain.json and expected.json;
see ots/README.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from bitcoin.core import CBlockHeader  # noqa: E402
from opentimestamps.core.notary import (  # noqa: E402
    BitcoinBlockHeaderAttestation, LitecoinBlockHeaderAttestation, PendingAttestation, UnknownAttestation,
)
from opentimestamps.core.op import (  # noqa: E402
    OpAppend, OpHexlify, OpKECCAK256, OpPrepend, OpReverse, OpRIPEMD160, OpSHA1, OpSHA256,
)
from opentimestamps.core.serialize import BytesSerializationContext  # noqa: E402
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp  # noqa: E402

from tallylock import anchors, chain  # noqa: E402
from tallylock.errors import TallyLockError  # noqa: E402
from test_chain import cache_for  # noqa: E402


OUT = HERE/"ots"
HEADERS = HERE.parent/"fixtures"/"headers"
DIGEST = "12" * 32
MAGIC = DetachedTimestampFile.HEADER_MAGIC
PREFIX = MAGIC + b"\x01\x08" + bytes.fromhex(DIGEST)
BITCOIN_TAG = BitcoinBlockHeaderAttestation.TAG
PENDING_TAG = PendingAttestation.TAG


def encode(value) -> bytes:
    ctx = BytesSerializationContext()
    value.serialize(ctx)
    return ctx.getbytes()


def detached(stamp) -> bytes:
    return encode(DetachedTimestampFile(OpSHA256(), stamp))


def varuint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7f
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def attestation(tag: bytes, payload: bytes) -> bytes:
    """One attestation entry: 00, the 8-byte tag, then the payload as varbytes."""
    return b"\x00" + tag + varuint(len(payload)) + payload


def bitcoin(height: int) -> bytes:
    return attestation(BITCOIN_TAG, varuint(height))


def pending_proof() -> bytes:
    stamp = Timestamp(bytes.fromhex(DIGEST))
    stamp.attestations.add(PendingAttestation("https://example.invalid/calendar"))
    return detached(stamp)


def witness(heights=(1,), operations=()):
    """A proof attesting heights after operations, and a header whose merkle root is the attested message."""
    stamp = Timestamp(bytes.fromhex(DIGEST))
    end = stamp
    for op in operations:
        end = end.ops.add(op)
    for height in heights:
        end.attestations.add(BitcoinBlockHeaderAttestation(height))
    root = end.msg if len(end.msg) == 32 else hashlib.sha256(end.msg).digest()   # a 20-byte message never matches
    return detached(stamp), CBlockHeader(hashMerkleRoot=root, nTime=1700000000).serialize()


def other_header(seed: bytes = b"other") -> bytes:
    return CBlockHeader(hashMerkleRoot=hashlib.sha256(seed).digest(), nTime=1700000000).serialize()


def recipe(prefix: bytes, unit: bytes, count: int, suffix: bytes) -> dict:
    return {"prefix": prefix.hex(), "unit": unit.hex(), "count": count, "suffix": suffix.hex()}


def cases():
    """Yield (name, proof bytes or recipe dict, digest, chain cache or None)."""
    hello = (HEADERS/"hello-world.txt.ots").read_bytes()
    hello_digest = hashlib.sha256((HEADERS/"hello-world.txt").read_bytes()).hexdigest()
    recorded = json.loads((HEADERS/"mainnet-replies.json").read_text())["providers"]["https://blockstream.info/api"]
    header_358391 = bytes.fromhex(recorded[f"/block/{recorded['/block-height/358391']}/header"])
    yield "hello-world", hello, hello_digest, None
    yield "hello-world-with-chain", hello, hello_digest, cache_for({358391: header_358391}, 974990)
    yield "pending-only", pending_proof(), DIGEST, None

    chains = {"append": (OpAppend(b"salt"), OpSHA256()), "prepend": (OpPrepend(b"salt"), OpSHA256()),
              "reverse": (OpReverse(),), "hexlify": (OpHexlify(), OpSHA256()),
              "sha1-ripemd160-sha256": (OpSHA1(), OpRIPEMD160(), OpSHA256()), "keccak256": (OpKECCAK256(),)}
    for label, operations in chains.items():
        proof, header = witness((3, 1, 3), operations)
        yield f"op-{label}", proof, DIGEST, cache_for({1: header, 3: header}, 6)
    proof, header = witness()
    for confirmations in (5, 6, 7):
        yield f"confirmations-{confirmations}", proof, DIGEST, cache_for({1: header}, confirmations)
    yield "bitcoin-without-header", proof, DIGEST, cache_for({2: header}, 6)
    two, header = witness((1, 2))
    yield "invalid-extra-witness-ignored", two, DIGEST, cache_for({1: header, 2: other_header()}, 6)
    yield "wrong-cached-root", proof, DIGEST, cache_for({1: other_header()}, 6)
    stamp = Timestamp(bytes.fromhex(DIGEST))
    stamp.attestations.add(UnknownAttestation(b"unknown!", b"payload"))
    stamp.attestations.add(LitecoinBlockHeaderAttestation(7))
    yield "unsupported-attestations-only", detached(stamp), DIGEST, None
    sha1, header = witness((4,), (OpSHA1(),))
    yield "sha1-message-attested-as-bitcoin", sha1, DIGEST, cache_for({4: header}, 6)

    # Framing and header (test_invalid_framing_and_unsupported_header).
    att = bitcoin(1)
    framing = {
        "empty": b"", "bad-magic": b"X" + PREFIX[1:], "major-2": MAGIC + b"\x02",
        "file-hash-sha1": MAGIC + b"\x01\x02" + b"0" * 20, "file-hash-ripemd160": MAGIC + b"\x01\x03" + b"0" * 20,
        "file-hash-unknown-tag": MAGIC + b"\x01\x09", "op-unknown-fe": PREFIX + b"\xfe",
        "append-empty-argument": PREFIX + b"\xf0\x00", "varuint-ten-bytes": PREFIX + b"\xf0" + b"\x80" * 10,
        "attestation-payload-varuint-ten-bytes": PREFIX + b"\x00unknown!" + b"\x80" * 10,
        "attestation-payload-8193": PREFIX + b"\x00unknown!\x81\x40",
        "bitcoin-height-above-2-32": PREFIX + b"\x00" + BITCOIN_TAG + b"\x05\x80\x80\x80\x80\x10",
    }
    for label, data in framing.items():
        yield f"framing-{label}", data, DIGEST, None
    pending = pending_proof()
    for offset in range(len(pending)):
        yield f"truncated-{offset:03d}", pending[:offset], DIGEST, None
    yield "trailing-bytes", pending + b"garbage", DIGEST, None
    yield "digest-substituted", pending, "34" * 32, None
    yield "repeated-op-at-one-node", PREFIX + b"\xff\x08" + att + b"\x08" + att, DIGEST, None
    yield "append-4096-on-32-bytes", PREFIX + b"\xf0" + varuint(4096) + b"x" * 4096 + att, DIGEST, None
    yield "append-to-4096-accepted", PREFIX + b"\xf0" + varuint(4064) + b"x" * 4064 + att, DIGEST, None
    yield "hexlify-2049-bytes", PREFIX + b"\xf0" + varuint(2017) + b"x" * 2017 + b"\xf3" + att, DIGEST, None
    yield "depth-256", PREFIX + b"\x08" * 255 + att, DIGEST, None
    yield "depth-257", PREFIX + b"\x08" * 256 + att, DIGEST, None
    yield "items-100000", _items_recipe(anchors.MAX_TIMESTAMP_ITEMS), DIGEST, None
    yield "items-100001", _items_recipe(anchors.MAX_TIMESTAMP_ITEMS + 1), DIGEST, None
    yield "size-16-mib", _size_recipe(anchors.MAX_PROOF_BYTES), DIGEST, None
    yield "size-16-mib-plus-one", _size_recipe(anchors.MAX_PROOF_BYTES + 1), DIGEST, None
    yield "attestation-payload-8193-bytes", PREFIX + attestation(b"unknown!", b"x" * 8193), DIGEST, None
    yield "pending-uri-1000", PREFIX + attestation(PENDING_TAG, varuint(1000) + b"a" * 1000), DIGEST, None
    yield "pending-uri-1001", PREFIX + attestation(PENDING_TAG, varuint(1001) + b"a" * 1001), DIGEST, None
    yield "pending-uri-forbidden-byte", PREFIX + attestation(PENDING_TAG, varuint(5) + b"ab cd"), DIGEST, None
    yield "bitcoin-payload-trailing-byte", PREFIX + attestation(BITCOIN_TAG, varuint(1) + b"\x00"), DIGEST, None
    yield "varuint-non-minimal-80-00", PREFIX + attestation(BITCOIN_TAG, b"\x80\x00"), DIGEST, None


def _items_recipe(count: int) -> dict:
    """A proof of exactly count items: the root node, count - 2 unknown attestations and a Bitcoin attestation."""
    return recipe(PREFIX, b"\xff" + attestation(b"unknown!", b""), count - 2, bitcoin(1))


def _filler(n: int) -> bytes:
    return b"\xff" + attestation(b"filler!!", b"f" * n)


def _fill(room: int) -> bytes | None:
    """One or two filler entries of exactly room bytes, or None."""
    for n in range(8193):
        if len(_filler(n)) == room:
            return _filler(n)
    for n in range(8193):
        rest = room - len(_filler(n))
        if rest <= 0:
            break
        for m in range(8193):
            if len(_filler(m)) == rest:
                return _filler(n) + _filler(m)
    return None


def _size_recipe(size: int) -> dict:
    """A proof of exactly size bytes: 8 KiB unknown attestations, fillers, then a pending attestation."""
    unit = b"\xff" + attestation(b"unknown!", b"u" * 8192)
    tail = attestation(PENDING_TAG, varuint(21) + b"https://example.inval")
    count, room = divmod(size - len(PREFIX) - len(tail), len(unit))
    while (fill := _fill(room)) is None:
        count, room = count - 1, room + len(unit)
    return recipe(PREFIX, unit, count, fill + tail)


def materialize(case: Path) -> bytes:
    """The proof bytes of a case: proof.ots, or proof.recipe.json applied."""
    if (case/"proof.recipe.json").exists():
        spec = json.loads((case/"proof.recipe.json").read_text())
        return bytes.fromhex(spec["prefix"]) + bytes.fromhex(spec["unit"]) * spec["count"] + bytes.fromhex(spec["suffix"])
    return (case/"proof.ots").read_bytes()


def _outcome(call) -> dict:
    try:
        return call()
    except TallyLockError as error:
        return {"kind": error.kind, "code": error.code}


def expected(proof: bytes, digest: str, cache: dict | None) -> dict:
    view = None if cache is None else chain.prepare(cache)
    return {"inspect": _outcome(lambda: anchors.inspect(proof, digest)),
            "verify": _outcome(lambda: anchors.verify(proof, digest, view))}


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name, data, digest, cache in cases():
        assert name not in names, name
        names.append(name)
        folder = out/name
        folder.mkdir()
        if isinstance(data, dict):
            (folder/"proof.recipe.json").write_text(json.dumps(data, indent=1) + "\n")
        else:
            (folder/"proof.ots").write_bytes(data)
        (folder/"digest.hex").write_text(digest + "\n")
        if cache is not None:
            (folder/"chain.json").write_text(json.dumps(cache, indent=2) + "\n")
        result = expected(materialize(folder), digest, cache)
        (folder/"expected.json").write_text(json.dumps(result, indent=2) + "\n")
    return names


def load(case: Path) -> tuple[bytes, str, dict | None]:
    cache = json.loads((case/"chain.json").read_text()) if (case/"chain.json").exists() else None
    return materialize(case), (case/"digest.hex").read_text().strip(), cache


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} OpenTimestamps cases to {OUT}")
