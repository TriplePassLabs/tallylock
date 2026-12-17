"""Bounded standard detached OTS inspection and explicit offline verification."""

from __future__ import annotations

import re

from bitcoin.core import CBlockHeader
from opentimestamps.core.notary import (
    BitcoinBlockHeaderAttestation, PendingAttestation, TimeAttestation,
    VerificationError,
)
from opentimestamps.core.op import (
    BinaryOp, CryptOp, Op, OpAppend, OpHexlify, OpKECCAK256, OpPrepend, OpReverse, OpRIPEMD160, OpSHA1, OpSHA256,
)
from opentimestamps.core.serialize import BytesDeserializationContext, DeserializationError
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp

from .canonical import MAX_SAFE_INTEGER
from .chain import ChainView
from .errors import TallyLockError


MAX_PROOF_BYTES = 16 * 1024 * 1024
# Match the pinned upstream timestamp decoder's default recursion policy.
MAX_TIMESTAMP_DEPTH = 256
MAX_TIMESTAMP_ITEMS = 100000
DIGEST_MISMATCH = "detached timestamp digest differs from the expected core SHA256"
# Per-run evaluation budget across every proof one verification reads (1B, r2 resolution 12).
MAX_RUN_OPS = 1_000_000
MAX_RUN_BYTES = 64 * 1024 * 1024
# A Keccak-256 op counts as this many ops: pure-JS Keccak costs about six SHA-256 ops of the same size (r4.1 note 22).
KECCAK_OP_WEIGHT = 6
_MESSAGE_LIMIT = 4096


class BudgetExceeded(Exception):
    """The proofs of one verification run need more than MAX_RUN_OPS operations or MAX_RUN_BYTES hashed."""


class EvaluationBudget:
    """Totals of op entries and bytes read by ops, summed over the proofs of one run in seq order."""

    def __init__(self) -> None:
        self.ops = self.bytes = 0

    def add(self, ops: int, size: int) -> None:
        self.ops += ops
        self.bytes += size
        if self.ops > MAX_RUN_OPS or self.bytes > MAX_RUN_BYTES:
            raise BudgetExceeded()


def _error(message: str, kind: str, code: int = 2) -> TallyLockError:
    """An OpenTimestamps failure with its 1B kind: malformed, unsupported, digest_mismatch, no_witness or contradicted."""
    error = TallyLockError(message, code=code)
    error.kind = kind
    return error


def _expected_digest(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise TallyLockError("expected SHA256 must be exactly 64 lowercase hex characters")


def _detached_header(ctx, expected_sha256: str) -> bytes:
    ctx.assert_magic(DetachedTimestampFile.HEADER_MAGIC)
    major = ctx.read_uint8()
    if major != DetachedTimestampFile.MAJOR_VERSION:
        raise _error(f"unsupported detached timestamp major version: {major}", "unsupported", 4)
    file_hash_op = CryptOp.deserialize(ctx)
    if not isinstance(file_hash_op, OpSHA256):
        raise _error("unsupported detached file hash algorithm", "unsupported", 4)
    digest = ctx.read_bytes(file_hash_op.DIGEST_LENGTH)
    if digest.hex() != expected_sha256:
        raise _error(DIGEST_MISMATCH, "digest_mismatch")
    return digest


def _length(operation: Op, size: int) -> int:
    """The output length of one op on a message of size bytes, with the upstream message limits applied."""
    limit = _MESSAGE_LIMIT // 2 if isinstance(operation, OpHexlify) else _MESSAGE_LIMIT
    if size > limit or size == 0 and isinstance(operation, (OpReverse, OpHexlify)):
        raise TallyLockError("timestamp operation message is too long or empty")
    if isinstance(operation, (OpSHA1, OpRIPEMD160)):
        result = 20
    elif isinstance(operation, (OpSHA256, OpKECCAK256)):
        result = 32
    elif isinstance(operation, (OpAppend, OpPrepend)):
        result = size + len(operation[0])
    elif isinstance(operation, OpHexlify):
        result = 2 * size
    else:
        result = size
    if result > _MESSAGE_LIMIT:
        raise TallyLockError("timestamp operation result is too long")
    return result


def _preflight_timestamp(ctx, size: int = 32) -> tuple[int, int]:
    """Walk upstream framing and bounds, without invoking any proof operation.

    Tracks every message length from size, the root message length, and returns the evaluation cost:
    the number of op entries, each Keccak-256 entry counted KECCAK_OP_WEIGHT times, and the bytes those ops read
    (input plus argument).
    """
    items = ops = read = 0

    def count_item():
        nonlocal items
        items += 1
        if items > MAX_TIMESTAMP_ITEMS:
            raise TallyLockError("timestamp exceeds the aggregate item limit")

    def node(depth, size):
        nonlocal ops, read
        if depth > MAX_TIMESTAMP_DEPTH:
            raise TallyLockError("timestamp exceeds the depth limit")
        count_item()
        operations = set()

        def entry(tag):
            nonlocal ops, read
            if tag == b"\x00":
                count_item()
                TimeAttestation.deserialize(ctx)
            else:
                operation = Op.deserialize_from_tag(ctx, tag)
                if operation in operations:
                    raise TallyLockError("timestamp repeats an operation at the same node")
                operations.add(operation)
                result = _length(operation, size)
                ops += KECCAK_OP_WEIGHT if isinstance(operation, OpKECCAK256) else 1
                read += size + (len(operation[0]) if isinstance(operation, BinaryOp) else 0)
                node(depth + 1, result)

        tag = ctx.read_bytes(1)
        while tag == b"\xff":
            entry(ctx.read_bytes(1))
            tag = ctx.read_bytes(1)
        entry(tag)

    node(1, size)
    return ops, read


def _load(data: bytes, expected_sha256: str, budget: EvaluationBudget | None = None) -> Timestamp:
    """Header and pass 1 (framing, lengths and cost), then the budget, then pass 2 (upstream evaluation)."""
    _expected_digest(expected_sha256)
    if not isinstance(data, bytes):
        raise _error("detached timestamp must be bytes", "malformed")
    if len(data) > MAX_PROOF_BYTES:
        raise _error("detached timestamp exceeds 16 MiB", "malformed")
    try:
        ctx = BytesDeserializationContext(data)
        _detached_header(ctx, expected_sha256)
        cost = _preflight_timestamp(ctx)
        ctx.assert_eof()
        if budget is not None:
            budget.add(*cost)
        # Only fully bounded framing reaches upstream operation evaluation.
        ctx = BytesDeserializationContext(data)
        digest = _detached_header(ctx, expected_sha256)
        stamp = Timestamp.deserialize(ctx, digest, _recursion_limit=MAX_TIMESTAMP_DEPTH)
        ctx.assert_eof()
        return stamp
    except TallyLockError as error:
        if error.kind is None:
            error.kind = "malformed"
        raise
    except (DeserializationError, ValueError) as error:
        raise _error(f"invalid detached timestamp: {error}", "malformed") from error


def parse_timestamp(data: bytes, commitment: bytes) -> Timestamp:
    """Bound raw calendar framing before evaluating standard upstream operations."""
    if not isinstance(data, bytes) or len(data) > 10000:
        raise TallyLockError("calendar timestamp exceeds its byte limit")
    if not isinstance(commitment, bytes) or not 1 <= len(commitment) <= 4096:
        raise TallyLockError("invalid calendar commitment")
    try:
        ctx = BytesDeserializationContext(data)
        _preflight_timestamp(ctx, len(commitment))
        ctx.assert_eof()
        ctx = BytesDeserializationContext(data)
        stamp = Timestamp.deserialize(ctx, commitment, _recursion_limit=MAX_TIMESTAMP_DEPTH)
        ctx.assert_eof()
        return stamp
    except (DeserializationError, ValueError) as error:
        raise TallyLockError("invalid raw calendar timestamp") from error


def _evidence(stamp: Timestamp):
    bitcoin = []
    pending = unsupported = 0
    for message, attestation in stamp.all_attestations():
        if isinstance(attestation, BitcoinBlockHeaderAttestation):
            bitcoin.append((message, attestation))
        elif isinstance(attestation, PendingAttestation):
            pending += 1
        else:
            unsupported += 1
    heights = sorted({attestation.height for _, attestation in bitcoin})
    return bitcoin, heights, pending, unsupported


def evaluate(data: bytes, expected_sha256: str, budget: EvaluationBudget | None = None) -> tuple:
    """Read and evaluate one detached proof once and keep only its evidence, not the tree.

    A proof with no Bitcoin or pending witness fails here."""
    evidence = _evidence(_load(data, expected_sha256, budget))
    if not evidence[0] and not evidence[2]:
        raise _error("proof contains no supported Bitcoin or pending witness", "no_witness", 4)
    return evidence


def heights(evidence: tuple) -> list[int]:
    return evidence[1]


def inspect(data: bytes, expected_sha256: str) -> dict:
    stamp = _load(data, expected_sha256)
    _, heights, pending, unsupported = _evidence(stamp)
    return {
        "format": "prove.ots-inspection.v1", "sha256": expected_sha256, "bytes": len(data),
        "bitcoin_heights": heights, "pending_count": pending,
        "unsupported_attestations": unsupported,
    }


def verify(
    data: bytes | None, expected_sha256: str, chain_view: ChainView | None,
    *, minimum_confirmations: int = 6, budget: EvaluationBudget | None = None,
) -> dict:
    _expected_digest(expected_sha256)
    if type(minimum_confirmations) is not int or not 1 <= minimum_confirmations <= MAX_SAFE_INTEGER:
        raise TallyLockError("minimum confirmations must be a positive safe integer")
    if chain_view is not None and not isinstance(chain_view, ChainView):
        raise TallyLockError("chain view must be an explicit prepared ChainView")
    result = {
        "state": "missing", "height": None, "hash": None, "time": None,
        "confirmations": None, "required_heights": [],
        "ignored_invalid_attestations": 0, "unsupported_attestations": 0,
    }
    if data is None:
        return result
    return _verified(_evidence(_load(data, expected_sha256, budget)), chain_view, minimum_confirmations, result)


def verify_evaluated(evidence: tuple, chain_view: ChainView | None, *, minimum_confirmations: int = 6) -> dict:
    """verify() for a proof already read by evaluate(), so no proof is evaluated twice."""
    result = verify(None, "0" * 64, chain_view, minimum_confirmations=minimum_confirmations)
    return _verified(evidence, chain_view, minimum_confirmations, result)


def _verified(evidence: tuple, chain_view, minimum_confirmations: int, result: dict) -> dict:
    bitcoin, heights, pending, unsupported = evidence
    result["required_heights"] = heights
    result["unsupported_attestations"] = unsupported
    valid = []
    invalid = 0
    if chain_view is not None:
        for message, attestation in bitcoin:
            block = chain_view.block(attestation.height)
            if block is None:
                continue
            try:
                attestation.verify_against_blockheader(message, CBlockHeader.deserialize(block.header))
            except VerificationError:
                invalid += 1
            else:
                valid.append(block)
    if valid:
        qualifying = [block for block in valid if block.confirmations >= minimum_confirmations]
        selected = min(qualifying or valid, key=lambda block: block.height)
        result.update(
            state="anchored" if qualifying else "insufficient_confirmations",
            height=selected.height, hash=selected.hash, time=selected.time,
            confirmations=selected.confirmations, ignored_invalid_attestations=invalid,
        )
    elif invalid:
        raise _error("no valid cached Bitcoin witness; a cached header contradicts the proof", "contradicted")
    elif bitcoin:
        result["state"] = "insufficient_chain"
    elif pending:
        result["state"] = "pending"
    else:
        raise _error("proof contains no supported Bitcoin or pending witness", "no_witness", 4)
    return result
