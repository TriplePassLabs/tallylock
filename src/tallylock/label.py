"""0.2 step 5: signed "tested by the builder" labels (docs/roadmap/V0.2_STEP5_SIGNED_LABELS.md).

A signed label is a Sigstore bundle v0.3 next to a receipt file: a DSSE envelope around an in-toto Statement v1
whose one subject is the receipt file's SHA-256. This module reads labels offline (Part 3) and writes them
(Part 2). Nothing here imports sigstore or cryptography at module level: they come with the optional
`tallylock[sign]` extra and are imported only on label code paths (D-2).
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import sys

from . import __version__, canonical, gate, ledger, receipt, rfc3161
from .errors import TallyLockError
from .filesystem import sync
from .terminal import named, printable


VERIFY_FORMAT = "tallylock.label-verify.v1"
SIGN_FORMAT = "tallylock.label-sign.v1"
PREDICATE_FORMAT = "tallylock.label.v1"
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PREDICATE_TYPE = "https://triplepasslabs.com/tallylock/label/v1"
PAYLOAD_TYPE = "application/vnd.in-toto+json"
BUNDLE_MEDIA_TYPE = "application/vnd.dev.sigstore.bundle.v0.3+json"
GITHUB_ISSUER = "https://token.actions.githubusercontent.com"
STATEMENTS = {"builder": "tested by the builder", "independent": "run independently"}
MAX_LABEL_BYTES = 256 * 1024
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_ROOT_BYTES = 1024 * 1024
SUFFIX = ".label.sigstore.json"
EXTRA_MISSING = "Signed labels need the sign extra: `pipx install 'tallylock[sign]'`."
INDEPENDENT = "Independent label: not supported in this version."
LIMIT = ("This shows who signed these exact bytes and when. It does not show that the tests were honest or complete, "
         "that anyone independent ran them, or that this identity belongs to who you think it does.")
ANY_IDENTITY = ("You did not say whose signature you expected. Compare the signer above with the one the project "
                "publishes.")
ALLOWED = "You allowed an unverified commit."
ALLOWED_TAG = "You allowed a declared tag."
NEVER_TRIGGERS = ("pull_request", "pull_request_target")
BUNDLED_ROOT = "data/sigstore/trusted_root.json"

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT = gate.COMMIT
_TAG_REF = re.compile(r"refs/tags/[\x21-\x7e]{1,200}\Z")
_VERSION = re.compile(r"[0-9A-Za-z.+-]{1,64}\Z")
_REPOSITORY = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}\Z")
_STATEMENT_KEYS = {"_type", "subject", "predicateType", "predicate"}
_PREDICATE_KEYS = {"format", "kind", "statement", "receipt_format", "plan_id", "plan_head", "ledger_head_sha256",
                   "attempts", "max_attempts", "claim", "git_tag", "tallylock_version"}
_OID = "1.3.6.1.4.1.57264.1."
# Fulcio extensions shown for GitHub Actions identities (Sources, Fulcio OIDs).
_GITHUB_FIELDS = (("repository", 12), ("repository_id", 15), ("owner", 16), ("owner_id", 17), ("workflow", 9),
                  ("workflow_digest", 10), ("trigger", 20), ("ref", 14), ("digest", 13), ("run", 21),
                  ("runner_environment", 11), ("visibility", 22))

EXIT = {"sign_extra_missing": 4, "receipt_broken": 2, "receipt_unsupported": 4, "label_too_large": 4,
        "label_malformed": 2, "trust_root_invalid": 5, "trust_root_outdated": 4, "signature_invalid": 2,
        "statement_invalid": 2, "kind_unsupported": 4, "label_mismatch": 2, "issuer_differs": 3,
        "identity_differs": 3, "github_repository_differs": 3, "github_workflow_differs": 3,
        "github_trigger_not_allowed": 3, "github_ref_not_tag": 3, "github_repository_id_differs": 3,
        "github_commit_unverified": 3, "github_commit_tag_declared": 3, "signed": 0,
        "signed_identity_not_checked": 0}


class _Stop(Exception):
    """The first failing check of 3.2: its stage, state, sentence and field."""

    def __init__(self, stage: int, state: str, reason: str, field: str | None = None):
        super().__init__(reason)
        self.stage, self.state, self.reason, self.field = stage, state, reason, field


def label_name(receipt_name: str) -> str | None:
    """The 1.1 name rule: the receipt file's final .json replaced by .label.sigstore.json."""
    return receipt_name[:-5] + SUFFIX if receipt_name.endswith(".json") and len(receipt_name) > 5 else None


def read_file(path: Path) -> bytes:
    """A label or root file without following a final link; at most the label limit plus one byte (stage 4)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as error:
        raise TallyLockError(f"cannot open the signed label: {error.strerror}", code=5) from None
    try:
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read(MAX_LABEL_BYTES + 1)
    finally:
        os.close(fd)


def extra_installed() -> bool:
    """Whether the sign extra's packages import; never imported at module level (D-2)."""
    try:
        import sigstore.verify  # noqa: F401
        import cryptography.x509  # noqa: F401
    except ImportError:
        return False
    return True


def plain(value, limit: int = 300) -> str:
    """3.4: certificate strings with control and bidi characters as \\u escapes, at most 300 characters."""
    return gate.plain(value, limit)


# Trust roots (V-4).

@dataclass
class Root:
    data: bytes
    source: str
    text: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    def sentence(self) -> str:
        return (f"Checked offline against the Sigstore trust root {self.text} (SHA-256 {self.sha256}). A key that "
                "Sigstore withdrew after this root was made is not known to this check.")


def bundled_root() -> Root:
    from importlib.resources import files
    data = files("tallylock").joinpath(BUNDLED_ROOT).read_bytes()
    return Root(data, "bundled", f"bundled with TallyLock {__version__}")


def file_root(path: Path) -> Root:
    with open(path, "rb") as handle:
        data = handle.read(MAX_ROOT_BYTES + 1)
    return Root(data, "file", f"from {named(path.name)}")


def root_date(data: bytes) -> str | None:
    """The date of a trust root: the latest validFor.start of any log, authority or key in it (S-6)."""
    try:
        value = canonical.loads(data, limit=MAX_ROOT_BYTES)
    except TallyLockError:
        return None
    starts = []
    for group, path in (("tlogs", ("publicKey", "validFor")), ("ctlogs", ("publicKey", "validFor")),
                        ("certificateAuthorities", ("validFor",)), ("timestampAuthorities", ("validFor",))):
        for item in value.get(group, []) if isinstance(value, dict) else []:
            for key in path:
                item = item.get(key) if isinstance(item, dict) else None
            start = item.get("start") if isinstance(item, dict) else None
            if isinstance(start, str) and re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
                starts.append(start[:10])
    return max(starts) if starts else None


# Policies (3.1).

@dataclass
class Policy:
    mode: str
    identity: str | None = None
    issuer: str | None = None
    repository: str | None = None
    workflow: str | None = None
    triggers: tuple = ("push",)
    repository_id: str | None = None
    allow_commit_unverified: bool = False
    allow_declared_tag: bool = False

    def report(self) -> dict:
        if self.mode == "identity":
            return {"mode": "identity", "identity": self.identity, "issuer": self.issuer}
        if self.mode == "github":
            return {"mode": "github", "repository": self.repository, "workflow": self.workflow,
                    "triggers": list(self.triggers), "repository_id": self.repository_id,
                    "allow_commit_unverified": self.allow_commit_unverified,
                    "allow_declared_tag": self.allow_declared_tag}
        return {"mode": "any_identity"}


def policy_problem(policy: Policy) -> str | None:
    """Argument rules of 3.1; the sentence for exit 2, or None."""
    if policy.mode == "github":
        if not _REPOSITORY.fullmatch(policy.repository or ""):
            return "--github takes OWNER/REPO"
        if any(trigger in NEVER_TRIGGERS for trigger in policy.triggers):
            return "--trigger never accepts pull_request or pull_request_target"
        if not policy.triggers or not all(re.fullmatch(r"[a-z_]{1,64}", trigger) for trigger in policy.triggers):
            return "--trigger takes a GitHub event name"
        if policy.repository_id is not None and not re.fullmatch(r"[1-9][0-9]{0,19}", policy.repository_id):
            return "--repository-id takes the repository's numeric ID"
        if policy.workflow is not None and not policy.workflow:
            return "--workflow takes the workflow file"
    elif policy.mode == "identity":
        if not policy.identity or not policy.issuer:
            return "--identity and --issuer go together"
    return None


# Reading the receipt (stages 2 and 3) and the label (stages 4 and 5).

def receipt_facts(data: bytes) -> tuple[dict, dict | None]:
    """The receipt's verification report and, when intact, the fields a statement covers (1.2)."""
    report, state = receipt._inspect(data)
    if state is None:
        return report, None
    doc = state["doc"]
    head = state["manifest"]["metadata"]["tallylock_plan"].get("head")
    facts = {"plan_id": doc["plan_id"], "plan_head": head if isinstance(head, str) and _COMMIT.fullmatch(head) else None,
             "ledger_head_sha256": hashlib.sha256(doc["ledger"][-1].encode("utf-8")).hexdigest(),
             "attempts": report["attempts_in_file"], "max_attempts": report["max_attempts"], "claim": doc["claim"]}
    return report, facts


def _b64(value) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, ValueError, binascii.Error):
        return None


_ENTRY_KEYS = {"logIndex", "logId", "kindVersion", "inclusionProof", "canonicalizedBody"}


def _u64(value) -> bool:
    """A protobuf uint64 in JSON: a decimal string, as Sigstore writes it, or a JSON integer."""
    if isinstance(value, str):
        return re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", value) is not None and int(value) < 2 ** 64
    return type(value) is int and 0 <= value < 2 ** 64


def _closed(value, required: set, optional=frozenset()) -> bool:
    """A JSON object with every required key and no key outside required and optional.

    Sigstore's bundle models also accept snake_case names for every field, so every object TallyLock or Sigstore
    reads is closed to the camelCase names here: a renamed field must not reach a check that reads the other name.
    """
    return isinstance(value, dict) and required <= set(value) <= set(required) | set(optional)


def _bundle_problem(doc) -> str | None:
    """L-4 and L-5 on the strict-parsed bundle; a sentence, or None."""
    if not isinstance(doc, dict):
        return "the label is not a JSON object"
    if doc.get("mediaType") != BUNDLE_MEDIA_TYPE:
        return f"mediaType must be {BUNDLE_MEDIA_TYPE}"
    if set(doc) != {"mediaType", "verificationMaterial", "dsseEnvelope"}:
        return "the content must be a dsseEnvelope, with no other top-level field"
    material, envelope = doc["verificationMaterial"], doc["dsseEnvelope"]
    if not isinstance(material, dict) or not {"certificate", "tlogEntries"} <= set(material) <= {
            "certificate", "tlogEntries", "timestampVerificationData"}:
        return "the verification material must be one certificate, the log entries and optional timestamps"
    certificate = material["certificate"]
    if not isinstance(certificate, dict) or set(certificate) != {"rawBytes"} or not _b64(certificate["rawBytes"]):
        return "the certificate must be one leaf certificate"
    entries = material["tlogEntries"]
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        return "there must be exactly one log entry"
    entry = entries[0]
    if not _closed(entry, _ENTRY_KEYS, {"integratedTime", "inclusionPromise"}):
        return ("the log entry must have exactly logIndex, logId, kindVersion, inclusionProof and canonicalizedBody, "
                "and optionally integratedTime and inclusionPromise, spelled so")
    log_id = entry["logId"]
    if not _closed(log_id, {"keyId"}) or _b64(log_id["keyId"]) is None:
        return "the log entry must name its log"
    if not all(_u64(entry[name]) for name in ("logIndex", "integratedTime") if name in entry) \
            or _b64(entry["canonicalizedBody"]) is None:
        return "the log entry's index, time and body must be numbers and base64"
    kind_version = entry["kindVersion"]
    if not _closed(kind_version, {"kind", "version"}) or not all(isinstance(v, str) for v in kind_version.values()):
        return "the log entry's kindVersion must have exactly kind and version"
    if "inclusionPromise" in entry and not (_closed(entry["inclusionPromise"], {"signedEntryTimestamp"})
                                            and _b64(entry["inclusionPromise"]["signedEntryTimestamp"])):
        return "the log entry's inclusionPromise must have exactly signedEntryTimestamp"
    proof = entry["inclusionProof"]
    if not _closed(proof, {"logIndex", "rootHash", "treeSize", "hashes"}, {"checkpoint"}) \
            or not (_u64(proof["logIndex"]) and _u64(proof["treeSize"]) and _b64(proof["rootHash"]) is not None
                    and isinstance(proof["hashes"], list) and all(_b64(item) is not None for item in proof["hashes"])) \
            or ("checkpoint" in proof and not (_closed(proof["checkpoint"], {"envelope"})
                                               and isinstance(proof["checkpoint"]["envelope"], str))):
        return ("the log entry's inclusionProof must have exactly logIndex, rootHash, treeSize, hashes and "
                "checkpoint (exactly envelope)")
    stamps = material.get("timestampVerificationData", {})
    if not isinstance(stamps, dict) or set(stamps) - {"rfc3161Timestamps"}:
        return "timestampVerificationData holds only RFC 3161 timestamps"
    tokens = stamps.get("rfc3161Timestamps", [])
    if not isinstance(tokens, list) or not all(
            isinstance(item, dict) and set(item) == {"signedTimestamp"} and _b64(item["signedTimestamp"])
            for item in tokens):
        return "every timestamp must be one RFC 3161 signed timestamp"
    if not isinstance(envelope, dict) or set(envelope) != {"payload", "payloadType", "signatures"}:
        return "the DSSE envelope must have exactly payload, payloadType and signatures"
    payload = _b64(envelope["payload"])
    if payload is None or not isinstance(envelope["payloadType"], str):
        return "the DSSE payload must be base64"
    if len(payload) > MAX_PAYLOAD_BYTES:
        return "the DSSE payload is over 64 KiB"
    signatures = envelope["signatures"]
    if not isinstance(signatures, list) or len(signatures) != 1 or not _closed(signatures[0], {"sig"}, {"keyid"}) \
            or _b64(signatures[0]["sig"]) is None:
        return "the DSSE envelope must have exactly one signature"
    return None


def _tokens(doc: dict) -> list[bytes]:
    stamps = doc["verificationMaterial"].get("timestampVerificationData", {})
    return [_b64(item["signedTimestamp"]) for item in stamps.get("rfc3161Timestamps", [])]


def gen_time(der: bytes) -> datetime:
    """genTime of an RFC 3161 TimeStampResponse (or a bare token), with TallyLock's DER reader (T-3)."""
    top = rfc3161._items(rfc3161._one(der, 0x30))
    info = rfc3161._items(rfc3161._expect(top[1], 0x30)) if top and top[0][0] == 0x30 else top
    signed = rfc3161._items(rfc3161._one(rfc3161._expect(info[1], 0xa0), 0x30))
    encapsulated = rfc3161._items(rfc3161._expect(signed[2], 0x30))
    tst = rfc3161._one(rfc3161._expect(encapsulated[1], 0xa0), 0x04)
    fields = rfc3161._items(rfc3161._one(tst, 0x30))
    return rfc3161._time(fields[4][0], fields[4][1])


# Trust root contents (stages 6 and 7).

def _load_root(root: Root):
    """Stage 6: strict JSON, a Sigstore TrustedRoot, at least one Fulcio authority and one log."""
    try:
        value = canonical.loads(root.data, limit=MAX_ROOT_BYTES)
    except TallyLockError as error:
        raise _Stop(6, "trust_root_invalid", f"The trust root is not strict JSON: {error.message}.") from None
    if not isinstance(value, dict) or not value.get("certificateAuthorities") or not value.get("tlogs"):
        raise _Stop(6, "trust_root_invalid", "The trust root names no Fulcio authority or no transparency log.")
    try:
        from sigstore.models import TrustedRoot
        from sigstore_models.trustroot import v1 as trustroot_v1
        trusted = TrustedRoot(trustroot_v1.TrustedRoot.from_json(root.data))
        trusted.get_fulcio_certs()
        trusted.rekor_keyring(_purpose())
    except Exception as error:  # sigstore's parsers raise several kinds; any of them means unreadable
        raise _Stop(6, "trust_root_invalid", f"The trust root cannot be read: {_message(error)}") from None
    return value, trusted


def _purpose():
    from sigstore._internal.trust import KeyringPurpose
    return KeyringPurpose.VERIFY


def _message(error: BaseException) -> str:
    text = " ".join(str(error).split()) or type(error).__name__
    return plain(text, 300)


def _authority_known(certificate, root_value: dict) -> bool:
    """Stage 7: the leaf's issuer is a certificate in one of the root's Fulcio authorities."""
    from cryptography import x509
    try:
        wanted = certificate.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value.key_identifier
    except x509.ExtensionNotFound:
        wanted = None
    for authority in root_value["certificateAuthorities"]:
        chain = authority.get("certChain", {}).get("certificates", []) if isinstance(authority, dict) else []
        for item in chain:
            raw = _b64(item.get("rawBytes")) if isinstance(item, dict) else None
            if raw is None:
                continue
            try:
                ca = x509.load_der_x509_certificate(raw)
            except ValueError:
                continue
            if wanted is not None:
                try:
                    if ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest == wanted:
                        return True
                except x509.ExtensionNotFound:
                    pass
            elif ca.subject == certificate.issuer:
                return True
    return False


def _log_url(root_value: dict, key_id: bytes) -> str | None:
    for log in root_value["tlogs"]:
        if isinstance(log, dict) and _b64((log.get("logId") or {}).get("keyId")) == key_id:
            return log.get("baseUrl")
    return None


# The certificate (stages 14 and 15).

def _ext(certificate, number: int, *, raw: bool = False) -> str | None:
    """A Fulcio extension as text: .1.1 to .1.6 hold raw bytes, .1.8 and later a DER UTF8String."""
    from cryptography import x509
    try:
        value = certificate.extensions.get_extension_for_oid(x509.ObjectIdentifier(f"{_OID}{number}")).value.value
    except x509.ExtensionNotFound:
        return None
    try:
        return value.decode("utf-8") if raw else rfc3161._one(value, 0x0c).decode("utf-8")
    except (TallyLockError, UnicodeDecodeError):
        return None


def san_values(certificate) -> list[tuple[str, str]]:
    """Every SAN value as (type, value); email, URI and Sigstore username other names are named."""
    from cryptography import x509
    try:
        names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return []
    out = []
    for name in names:
        if isinstance(name, x509.RFC822Name):
            out.append(("email", name.value))
        elif isinstance(name, x509.UniformResourceIdentifier):
            out.append(("uri", name.value))
        elif isinstance(name, x509.OtherName) and name.type_id.dotted_string == f"{_OID}7":
            try:
                out.append(("other_name", rfc3161._one(name.value, 0x0c).decode("utf-8")))
            except (TallyLockError, UnicodeDecodeError):
                out.append(("other_name", name.value.decode("utf-8", "replace")))
        else:
            out.append(("other", str(getattr(name, "value", name))))
    return out


def signer_of(certificate) -> dict:
    """3.4 signer object, read from the certificate only (R-T2)."""
    sans = san_values(certificate)
    identity, san_type = (sans[0][1], sans[0][0]) if sans else (None, None)
    issuer = _ext(certificate, 8) or _ext(certificate, 1, raw=True)
    github = None
    if issuer == GITHUB_ISSUER:
        github = {name: _ext(certificate, number) for name, number in _GITHUB_FIELDS}
        github["commit_binding"] = None
    return {"identity": identity, "san_type": san_type, "issuer": issuer, "github": github}


def _certificate_problem(certificate) -> str | None:
    """Stage 14."""
    if len(san_values(certificate)) != 1:
        return "the certificate must name exactly one Subject Alternative Name value"
    old, new = _ext(certificate, 1, raw=True), _ext(certificate, 8)
    if old is not None and new is not None and old != new:
        return "the certificate's two issuer extensions differ"
    return None


def _github_workflow(signer_uri: str, repository: str, ref: str) -> str | None:
    """V-2 step 3: the <file> of https://github.com/OWNER/REPO/.github/workflows/<file>@<ref>, or None."""
    prefix = f"https://github.com/{repository}/.github/workflows/"
    suffix = f"@{ref}"
    if not signer_uri.endswith(suffix) or len(signer_uri) <= len(prefix) + len(suffix):
        return None
    head = signer_uri[:len(prefix)]
    file = signer_uri[len(prefix):-len(suffix)]
    if head.lower() != prefix.lower() or not file or "/" in file:
        return None
    return file


def check_policy(policy: Policy, signer: dict, facts: dict, git_tag) -> tuple[str | None, str | None, list[str]]:
    """Stage 15 and V-2a: (failing state or None, its sentence, notes). Fills signer.github.commit_binding."""
    issuer, identity = signer["issuer"], signer["identity"]
    if policy.mode == "identity":
        if issuer != policy.issuer:
            return "issuer_differs", (f"The certificate's issuer is {plain(issuer)}, not {plain(policy.issuer)}."), []
        if identity != policy.identity:
            return "identity_differs", (f"The certificate names {plain(identity)}, not {plain(policy.identity)}."), []
        return None, None, []
    if policy.mode != "github":
        return None, None, []
    github = signer["github"] or {}
    if issuer != GITHUB_ISSUER:
        return "issuer_differs", (f"The certificate's issuer is {plain(issuer)}, not {GITHUB_ISSUER}. For other "
                                  "GitHub issuers, use --identity and --issuer."), []
    owner_repo = policy.repository
    source = github.get("repository") or ""
    if source.lower() != f"https://github.com/{owner_repo}".lower():
        text = f"The certificate names repository {plain(source)}, not https://github.com/{owner_repo}."
        if policy.repository_id is not None and github.get("repository_id") == policy.repository_id:
            text += (f" Its repository ID {policy.repository_id} matches, so the repository may have been renamed "
                     f"or transferred: use --github with the name in the certificate and --repository-id "
                     f"{policy.repository_id}.")
        return "github_repository_differs", text, []
    ref = github.get("ref") or ""
    file = _github_workflow(identity or "", owner_repo, ref) if ref else None
    wanted = policy.workflow
    if wanted is not None and wanted.startswith(".github/workflows/"):
        wanted = wanted[len(".github/workflows/"):]
    if file is None or (wanted is not None and file != wanted):
        return "github_workflow_differs", (f"The signer {plain(identity)} is not a workflow of {owner_repo} that ran "
                                           f"from {plain(ref)}" + (f" with the file {plain(wanted)}" if wanted else "")
                                           + "."), []
    if github.get("trigger") not in policy.triggers:
        return "github_trigger_not_allowed", (f"The workflow ran on {plain(github.get('trigger'))}, which is not in "
                                              f"the allowed triggers: {', '.join(policy.triggers)}."), []
    if not ref.startswith("refs/tags/"):
        return "github_ref_not_tag", f"The workflow ran from {plain(ref)}, not from a tag.", []
    if policy.repository_id is not None and github.get("repository_id") != policy.repository_id:
        return "github_repository_id_differs", (f"The certificate's repository ID is "
                                                f"{plain(github.get('repository_id'))}, not {policy.repository_id}."), []
    binding, sentence = commit_binding(github.get("digest"), ref, facts["plan_head"], git_tag)
    github["commit_binding"] = binding
    if binding == "unverified":
        if not policy.allow_commit_unverified:
            return "github_commit_unverified", sentence, []
        return None, None, [sentence, ALLOWED]
    if binding == "tag_declared":
        # The tag-to-commit step is only the signer's statement (L-11), so it passes only when the reader opts in;
        # --allow-commit-unverified, which accepts any other commit, accepts it too.
        if policy.allow_declared_tag:
            return None, None, [sentence, ALLOWED_TAG]
        if policy.allow_commit_unverified:
            return None, None, [sentence, ALLOWED]
        return "github_commit_tag_declared", sentence, []
    return None, None, [sentence]


def commit_binding(digest: str | None, ref: str, plan_head: str | None, git_tag) -> tuple[str, str]:
    """V-2a."""
    shown = plain(digest or "none")
    c8 = (plan_head or "none")[:8]
    if digest is not None and plan_head is not None and digest == plan_head:
        return "matched", f"The certificate names commit {c8}, the plan's commit."
    if git_tag is not None and digest is not None and git_tag["ref"] == ref and git_tag["object"] == digest:
        o8 = digest[:8]
        return "tag_declared", (f"The certificate names tag object {o8} of {plain(ref)}. The signer states that this "
                                f"tag points to commit {c8}, the plan's commit, and that its job checked it through "
                                f"GitHub. This check cannot confirm that offline; `git cat-file -p {plain(digest)}` "
                                "in a clone of the repository can.")
    return "unverified", (f"The certificate names {shown[:8]}, which is not the plan's commit {c8}. If {plain(ref)} "
                          "is an annotated tag, this is its tag object and may point to that commit; this check "
                          f"cannot tell offline. Check with `git rev-parse {plain(ref)}^{{commit}}` in a clone.")


# The statement (stages 9 to 13).

def statement_problem(statement) -> str | None:
    """Table 1.3; the first failing field, or None. Closed at every level."""
    if not isinstance(statement, dict) or set(statement) != _STATEMENT_KEYS:
        return "statement"
    if statement["_type"] != STATEMENT_TYPE:
        return "_type"
    subjects = statement["subject"]
    if not (isinstance(subjects, list) and len(subjects) == 1 and isinstance(subjects[0], dict)
            and set(subjects[0]) == {"name", "digest"}):
        return "subject"
    if not receipt.text_ok(subjects[0]["name"], 255):
        return "subject[0].name"
    digest = subjects[0]["digest"]
    if not (isinstance(digest, dict) and set(digest) == {"sha256"} and isinstance(digest["sha256"], str)
            and _HEX64.fullmatch(digest["sha256"])):
        return "subject[0].digest"
    if statement["predicateType"] != PREDICATE_TYPE:
        return "predicateType"
    predicate = statement["predicate"]
    if not isinstance(predicate, dict) or set(predicate) != _PREDICATE_KEYS:
        return "predicate"
    hex64 = lambda value: isinstance(value, str) and _HEX64.fullmatch(value) is not None  # noqa: E731
    commit = lambda value: isinstance(value, str) and _COMMIT.fullmatch(value) is not None  # noqa: E731
    checks = (("format", predicate["format"] == PREDICATE_FORMAT),
              ("kind", predicate["kind"] in STATEMENTS),
              ("statement", predicate["kind"] in STATEMENTS and predicate["statement"] == STATEMENTS[predicate["kind"]]),
              ("receipt_format", predicate["receipt_format"] == receipt.FORMAT),
              ("plan_id", hex64(predicate["plan_id"])),
              ("plan_head", predicate["plan_head"] is None or commit(predicate["plan_head"])),
              ("ledger_head_sha256", hex64(predicate["ledger_head_sha256"])),
              ("attempts", ledger.is_int(predicate["attempts"], 1, 10000)),
              ("max_attempts", ledger.is_int(predicate["max_attempts"], 1, 10000)),
              ("claim", predicate["claim"] is None or isinstance(predicate["claim"], str)),
              ("git_tag", _git_tag_ok(predicate["git_tag"])),
              ("tallylock_version", isinstance(predicate["tallylock_version"], str)
               and _VERSION.fullmatch(predicate["tallylock_version"]) is not None))
    return next((f"predicate.{name}" for name, ok in checks if not ok), None)


def _git_tag_ok(value) -> bool:
    if value is None:
        return True
    return (isinstance(value, dict) and set(value) == {"ref", "object", "commit"}
            and isinstance(value["ref"], str) and _TAG_REF.fullmatch(value["ref"]) is not None
            and all(isinstance(value[key], str) and _COMMIT.fullmatch(value[key]) for key in ("object", "commit")))


def build_statement(data: bytes, name: str, facts: dict, git_tag: dict | None) -> bytes:
    """1.2: the statement for a receipt file's bytes, as RFC 8785 canonical bytes (L-1)."""
    statement = {"_type": STATEMENT_TYPE,
                 "subject": [{"name": name, "digest": {"sha256": hashlib.sha256(data).hexdigest()}}],
                 "predicateType": PREDICATE_TYPE,
                 "predicate": {"format": PREDICATE_FORMAT, "kind": "builder", "statement": STATEMENTS["builder"],
                               "receipt_format": receipt.FORMAT, **facts, "git_tag": git_tag,
                               "tallylock_version": __version__}}
    return canonical.dumps(statement)


_MATCHED = ("plan_id", "plan_head", "ledger_head_sha256", "attempts", "max_attempts", "claim")


# Verification (3.2).

def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _shown(moment: str | None) -> str:
    return moment.replace("T", " ").rstrip("Z") if moment else "unknown"


def _report(policy: Policy, root: Root) -> dict:
    return {"format": VERIFY_FORMAT, "code": 0, "state": None, "reason": None, "field": None,
            "receipt": None, "statement": None, "signer": None, "identity_checked": policy.mode != "any",
            "time": None, "log": None, "policy": policy.report(),
            "trusted_root": {"source": root.source, "sha256": root.sha256}, "trust": [], "notes": [],
            "tallylock_version": __version__}


def verify(receipt_data: bytes, label_data: bytes, policy: Policy, root: Root) -> dict:
    """tallylock label verify: the checks of 3.2 in order; the first failure ends the check."""
    return check(receipt_data, label_data, policy, root)[0]


def check(receipt_data: bytes, label_data: bytes, policy: Policy, root: Root) -> tuple[dict, int | None]:
    """verify, with the stage that failed (None when every check held)."""
    report = _report(policy, root)
    try:
        _run(report, receipt_data, label_data, policy, root)
        return report, None
    except _Stop as stop:
        report.update(code=EXIT[stop.state], state=stop.state, reason=stop.reason, field=stop.field)
        if stop.state == "kind_unsupported":
            report.update(signer=None, statement=None, time=None, log=None, trust=[INDEPENDENT], notes=[])
        return report, stop.stage


def _run(report: dict, receipt_data: bytes, label_data: bytes, policy: Policy, root: Root) -> None:
    if not extra_installed():
        raise _Stop(1, "sign_extra_missing", EXTRA_MISSING)
    checked, facts = receipt_facts(receipt_data)
    report["receipt"] = {"file_sha256": hashlib.sha256(receipt_data).hexdigest(), "plan_id": checked["plan_id"],
                         "integrity": checked["integrity"], "attempts": checked["attempts_in_file"],
                         "claim_included": facts is not None and facts["claim"] is not None}
    if checked["integrity"] == "broken":
        raise _Stop(2, "receipt_broken", f"The receipt file is broken: {checked['reason']}.", checked["field"])
    if checked["integrity"] != "intact":
        raise _Stop(3, "receipt_unsupported", f"The receipt file is not supported: {checked['reason']}.")
    if len(label_data) > MAX_LABEL_BYTES:
        raise _Stop(4, "label_too_large", f"The label file is {len(label_data)} bytes, over the 256 KiB limit.")
    try:
        doc = canonical.loads(label_data, limit=MAX_LABEL_BYTES)
    except TallyLockError as error:
        raise _Stop(5, "label_malformed", f"The label file is not strict JSON: {error.message}.") from None
    problem = _bundle_problem(doc)
    if problem is not None:
        raise _Stop(5, "label_malformed", f"The label file is not a signed label: {problem}.")
    root_value, trusted = _load_root(root)

    from cryptography import x509
    entry = doc["verificationMaterial"]["tlogEntries"][0]
    key_id = _b64(entry["logId"]["keyId"])
    log_url = _log_url(root_value, key_id)
    outdated = ("Update TallyLock, or pass --tuf or --trusted-root.")
    if log_url is None:
        raise _Stop(7, "trust_root_outdated", f"The label's log entry names a log that this trust root does not "
                                              f"hold. {outdated}")
    try:
        certificate = x509.load_der_x509_certificate(_b64(doc["verificationMaterial"]["certificate"]["rawBytes"]))
    except ValueError:
        certificate = None
    if certificate is not None and not _authority_known(certificate, root_value):
        raise _Stop(7, "trust_root_outdated", f"The label's certificate names an issuing authority that this trust "
                                              f"root does not hold. {outdated}")

    import logging
    logging.getLogger("sigstore").addHandler(logging.NullHandler())
    try:
        from sigstore.models import Bundle
        from sigstore.verify import Verifier
        from sigstore.verify.policy import UnsafeNoOp
        bundle = Bundle.from_json(label_data)
        payload_type, payload = Verifier(trusted_root=trusted).verify_dsse(bundle, UnsafeNoOp())
    except Exception as error:  # every failure inside Sigstore's verification is stage 8
        raise _Stop(8, "signature_invalid", f"The signature did not check: {_message(error)}") from None

    certificate = bundle.signing_certificate
    certificate_problem = _certificate_problem(certificate)
    # A certificate that stage 14 refuses names no signer, not its first SAN value.
    signer = signer_of(certificate) if certificate_problem is None else None
    report["signer"] = signer
    report["log"] = {"log_id": key_id.hex(), "log_index": int(entry.get("logIndex", "0")),
                     "kind_version": f"{entry['kindVersion']['kind']}/{entry['kindVersion']['version']}"}
    report["time"], time_sentence = _time(doc, entry, certificate, log_url)

    if payload_type != PAYLOAD_TYPE:
        raise _Stop(9, "statement_invalid", f"The DSSE payload type is not {PAYLOAD_TYPE}.", "payloadType")
    try:
        statement = canonical.loads(payload, limit=MAX_PAYLOAD_BYTES)
    except TallyLockError as error:
        raise _Stop(10, "statement_invalid", f"The statement is not strict JSON: {error.message}.",
                    "statement") from None
    name = statement_problem(statement)
    if name is not None:
        raise _Stop(10, "statement_invalid", f"The statement's {name} breaks its rule.", name)
    predicate = statement["predicate"]
    subject = statement["subject"][0]
    report["statement"] = {"file_sha256": subject["digest"]["sha256"], "kind": predicate["kind"],
                           "statement": predicate["statement"], "subject_name": subject["name"],
                           "git_tag": predicate["git_tag"], "tallylock_version": predicate["tallylock_version"]}
    if predicate["kind"] == "independent":
        raise _Stop(11, "kind_unsupported", INDEPENDENT)
    if subject["digest"]["sha256"] != report["receipt"]["file_sha256"]:
        raise _Stop(12, "label_mismatch", "The label covers other bytes: its subject is not the SHA-256 of this "
                                          "receipt file.", "subject")
    for key in _MATCHED:
        if predicate[key] != facts[key]:
            raise _Stop(13, "label_mismatch", f"The signed statement's {key} differs from what the receipt file "
                                              "recomputes.", key)
    git_tag = predicate["git_tag"]
    if git_tag is not None and git_tag["commit"] != facts["plan_head"]:
        raise _Stop(13, "label_mismatch", "The signed git tag's commit is not the plan's commit.", "git_tag")

    if certificate_problem is not None:
        raise _Stop(14, "label_malformed", f"The signing certificate breaks the label rules: {certificate_problem}.")

    identity, issuer = plain(signer["identity"]), plain(signer["issuer"])
    trust = [f"{identity} (issuer {issuer}) signed a statement that covers these exact receipt-file bytes (SHA-256 "
             f"{report['receipt']['file_sha256']}). The statement says: tested by the builder.",
             f"The signing certificate was valid from {_shown(report['time']['not_before'])} to "
             f"{_shown(report['time']['not_after'])} UTC, and the signature was recorded in the transparency log "
             f"{plain(log_url)} (entry {report['log']['log_index']}).", time_sentence, LIMIT]
    if policy.mode == "any":
        trust.append(ANY_IDENTITY)
    trust.append(root.sentence())
    report["trust"] = trust
    state, reason, notes = check_policy(policy, signer, facts, git_tag)
    report["notes"] = notes + _github_notes(signer)
    if state is not None:
        raise _Stop(15, state, reason)
    report.update(code=0, state="signed" if policy.mode != "any" else "signed_identity_not_checked",
                  reason="Signed label: tested by the builder.")


def _github_notes(signer: dict) -> list[str]:
    github = signer.get("github")
    if not github:
        return []
    notes = [f"If this repository was deleted and its name reused, its ID changes. The ID in this certificate is "
             f"{plain(github.get('repository_id'))}."]
    if github.get("runner_environment") == "self-hosted":
        notes.append("This ran on a self-hosted runner, which the repository's owner controls.")
    return notes


def _time(doc: dict, entry: dict, certificate, log_url: str) -> tuple[dict, str]:
    """T-3: only sources stage 8 proves were verified."""
    tokens = _tokens(doc)
    out = {"not_before": _iso(certificate.not_valid_before_utc), "not_after": _iso(certificate.not_valid_after_utc),
           "source": None, "time": None, "tokens": len(tokens)}
    if "integratedTime" in entry and "inclusionPromise" in entry:
        moment = _iso(datetime.fromtimestamp(int(entry["integratedTime"]), tz=timezone.utc))
        out.update(source="log", time=moment)
        return out, f"Time from {plain(log_url)} (signed log promise): {_shown(moment)} UTC."
    out["source"] = "timestamp_authority"
    if len(tokens) == 1:
        try:
            moment = _iso(gen_time(tokens[0]))
        except TallyLockError:
            moment = None
        if moment is not None:
            out["time"] = moment
            return out, f"Time from a timestamp authority in the trust root: {_shown(moment)} UTC."
    return out, (f"At least one of {len(tokens)} timestamps from timestamp authorities in the trust root checked; "
                 "this check does not say which.")


# Human output (3.4).

def human_lines(report: dict) -> list[str]:
    if report.get("format") == SIGN_FORMAT:
        return _sign_lines(report)
    lines = []
    state = report["state"]
    if state in ("signed", "signed_identity_not_checked") or (EXIT.get(state) == 3 and report["signer"]):
        if state not in ("signed", "signed_identity_not_checked"):
            lines.append(f"Signer does not match ({state}): {report['reason']}")
        lines += _signed_block(report)
    elif state == "kind_unsupported":
        lines.append(INDEPENDENT)
    else:
        lines.append(f"Signed label: not checked ({state}).")
        if report["reason"]:
            lines.append(report["reason"] + (f" Field: {report['field']}." if report["field"] else ""))
    return lines


def _signed_block(report: dict) -> list[str]:
    signer, time, log = report["signer"], report["time"], report["log"]
    lines = ["Signed label: tested by the builder.", f"Signer      {plain(signer['identity'])}",
             f"Issuer      {plain(signer['issuer'])}"]
    github = signer.get("github")
    if github:
        binding = github.get("commit_binding")
        tail = {"matched": " = the plan's commit", "tag_declared": " (a tag object; the signer states the commit)",
                "unverified": " (not the plan's commit)"}.get(binding, "")
        trigger = "tag push" if github.get("trigger") == "push" else plain(github.get("trigger"))
        lines.append(f"Repository  {plain(github.get('repository'))} (ID {plain(github.get('repository_id'))}), "
                     f"{trigger} of {plain(github.get('ref'))}, commit {plain(github.get('digest'))[:8]}{tail}")
    statement = report.get("statement") or {}
    receipt_hex = report["receipt"]["file_sha256"]
    lines.append(f"Covers      receipt file SHA-256 {receipt_hex[:4]}...{receipt_hex[-4:]}, "
                 f"plan {report['receipt']['plan_id'][:8]}, {report['receipt']['attempts']} attempt"
                 + ("" if report['receipt']['attempts'] == 1 else "s") + ", "
                 + ("claim line included" if report["receipt"]["claim_included"] else "no claim line")
                 + (", git tag " + plain(statement['git_tag']['ref']) if statement.get("git_tag") else ""))
    when = f"between {_shown(time['not_before'])} and {_shown(time['not_after'])[11:]} UTC"
    shown = report['trust'][2]
    lines.append(f"Signed      {when}; {shown[0].lower()}{shown[1:]} Entry {log['log_index']}.")
    lines += report["trust"][3:]
    lines += report["notes"]
    return lines


def _sign_lines(report: dict) -> list[str]:
    if report["code"] != 0:
        return [f"No label written ({report['state']}).", report["reason"] or ""]
    lines = [f"Signed label written: {report['label_path']}", f"Signer      {plain(report['identity'])}",
             f"Issuer      {plain(report['issuer'])}", f"Log entry   {report['log_index']}",
             f"Covers      receipt file SHA-256 {report['receipt_sha256']}"]
    if report.get("bundled_root_problem"):
        lines.append(report["bundled_root_problem"]["text"])
    return lines


# Signing (Part 2).

def sign_report() -> dict:
    return {"format": SIGN_FORMAT, "code": 0, "state": None, "reason": None, "label_path": None,
            "label_sha256": None, "receipt_sha256": None, "identity": None, "issuer": None, "log_index": None,
            "log_id": None, "time": None, "git_tag": None, "staging": False,
            "signing_root": {"sha256": None, "date": None}, "bundled_root_verifies": None,
            "bundled_root_problem": None}


class SignStop(Exception):
    def __init__(self, code: int, state: str, reason: str):
        super().__init__(reason)
        self.code, self.state, self.reason = code, state, reason


def token_identity(token: str) -> tuple[str, str]:
    """S-4: the identity a token will put in the certificate's SAN, and its issuer, read without verification."""
    import json
    try:
        part = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        issuer = claims["iss"]
    except (IndexError, ValueError, KeyError, TypeError, binascii.Error):
        raise SignStop(2, "no_identity_token", "The identity token could not be read.") from None
    if issuer == GITHUB_ISSUER and isinstance(claims.get("job_workflow_ref"), str):
        return f"https://github.com/{claims['job_workflow_ref']}", issuer
    value = claims.get("email") or claims.get("sub")
    if not isinstance(value, str):
        raise SignStop(2, "no_identity_token", "The identity token names no identity.")
    return value, issuer


class Services:
    """What label sign needs from Sigstore and the terminal; tests replace it with a fake."""

    def trust_config(self, staging: bool):
        """S-5: one trust config through Sigstore's TUF repository, with the trusted root's exact bytes."""
        from sigstore._internal.tuf import DEFAULT_TUF_URL, STAGING_TUF_URL, TrustUpdater
        from sigstore.models import ClientTrustConfig
        from sigstore_models.trustroot import v1 as trustroot_v1
        updater = TrustUpdater(STAGING_TUF_URL if staging else DEFAULT_TUF_URL, False)
        root = Path(updater.get_trusted_root_path()).read_bytes()
        config = Path(updater.get_signing_config_path()).read_bytes()
        inner = trustroot_v1.ClientTrustConfig(
            media_type=ClientTrustConfig.ClientTrustConfigType.CONFIG_0_1.value,
            trusted_root=trustroot_v1.TrustedRoot.from_json(root),
            signing_config=trustroot_v1.SigningConfig.from_json(config))
        return ClientTrustConfig(inner), root

    def ambient_token(self) -> str | None:
        from sigstore.oidc import detect_credential
        return detect_credential()

    def interactive_token(self, staging: bool) -> str | None:
        from sigstore.oidc import Issuer
        issuer = Issuer.staging() if staging else Issuer.production()
        return str(issuer.identity_token()._raw_token)

    def sign(self, config, token: str, statement: bytes) -> bytes:
        from sigstore import dsse
        from sigstore.oidc import IdentityToken
        from sigstore.sign import SigningContext
        context = SigningContext.from_trust_config(config)
        with context.signer(IdentityToken(token), cache=True) as signer:
            bundle = signer.sign_dsse(dsse.Statement(statement))
        return bundle.to_json().encode("utf-8")

    def terminal(self) -> bool:
        try:
            return sys.stdin.isatty() and sys.stdout.isatty()
        except (AttributeError, ValueError):
            return False

    def ask(self, question: str) -> bool:
        sys.stderr.write(question)
        sys.stderr.flush()
        return sys.stdin.readline().strip().lower() in ("y", "yes")

    def say(self, text: str) -> None:
        sys.stderr.write(printable(text) + "\n")
        sys.stderr.flush()


def git_tag_statement(ref: str, plan_head: str | None, cwd: Path | None = None) -> dict:
    """S-9, --git-tag: peel the tag in the current repository; its commit must be the plan head."""
    import subprocess
    full = ref if ref.startswith("refs/tags/") else f"refs/tags/{ref}"
    if not _TAG_REF.fullmatch(full):
        raise SignStop(2, "git_tag_invalid", "--git-tag must name a tag of at most 200 printable characters.")

    def rev_parse(spec):
        try:
            done = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "--end-of-options", spec],
                                  capture_output=True, text=True, timeout=30, cwd=cwd)
        except (OSError, subprocess.SubprocessError):
            raise SignStop(2, "git_tag_not_found", "git could not be run to read the tag.") from None
        value = done.stdout.strip()
        if done.returncode != 0 or not _COMMIT.fullmatch(value):
            raise SignStop(2, "git_tag_not_found", f"The tag {plain(full)} was not found in this repository.")
        return value
    tag_object, commit = rev_parse(full), rev_parse(f"{full}^{{commit}}")
    if commit != plan_head:
        raise SignStop(2, "git_tag_not_plan_head", f"The tag {plain(full)} points to commit {commit[:8]}, not the "
                                                   f"plan's commit {(plan_head or 'none')[:8]}. Nothing was signed.")
    return {"ref": full, "object": tag_object, "commit": commit}


def _write_new(path: Path, data: bytes) -> None:
    """Atomic and never over an existing file: a private temporary file, then a hard link to the name."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            sync(handle.fileno())
        os.link(temp, path)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def _probe_writable(path: Path) -> None:
    """Before signing: the label's folder takes the temporary file and the hard link that _write_new needs."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.probe")
    link = path.with_name(f".{path.name}.{os.getpid()}.probe-link")
    made = []
    try:
        os.close(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        made.append(temp)
        os.link(temp, link)
        made.append(link)
    except OSError:
        raise SignStop(2, "output_not_writable", f"A new file cannot be written in {plain(str(path.parent))}. "
                                                 "Nothing was signed.") from None
    finally:
        for name in made:
            try:
                os.unlink(name)
            except OSError:
                pass


@dataclass
class SignOptions:
    out: Path | None = None
    token_file: Path | None = None
    git_tag: str | None = None
    git_tag_ref: str | None = None
    git_tag_object: str | None = None
    staging: bool = False
    public_log_ok: bool = False
    environ: dict = field(default_factory=lambda: dict(os.environ))


def sign(receipt_path: Path, options: SignOptions, services: Services | None = None) -> dict:
    """tallylock label sign (Part 2); always returns the tallylock.label-sign.v1 report."""
    services = services or Services()
    report = sign_report()
    report["staging"] = options.staging
    try:
        _sign(report, Path(receipt_path), options, services)
    except SignStop as stop:
        report.update(code=stop.code, state=stop.state, reason=stop.reason)
    return report


def _token(options: SignOptions, services: Services) -> str:
    """S-3, in order: a token file, TALLYLOCK_IDENTITY_TOKEN, the ambient CI token, an interactive sign-in."""
    if options.token_file is not None:
        try:
            text = Path(options.token_file).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            raise SignStop(2, "no_identity_token", "The identity token file could not be read.") from None
        if not text or len(text.split()) != 1:
            raise SignStop(2, "no_identity_token", "The identity token file must hold one token.")
        return text
    if options.environ.get("TALLYLOCK_IDENTITY_TOKEN"):
        return options.environ["TALLYLOCK_IDENTITY_TOKEN"].strip()
    try:
        ambient = services.ambient_token()
    except Exception:  # sigstore raises its own errors when a CI environment refuses a token
        ambient = None
    if ambient:
        return ambient
    if services.terminal():
        token = services.interactive_token(options.staging)
        if token:
            return token
    missing = (" In GitHub Actions, the job needs permissions: id-token: write."
               if options.environ.get("GITHUB_ACTIONS") == "true" else "")
    raise SignStop(2, "no_identity_token", "No identity token: pass --identity-token-file, set "
                                           "TALLYLOCK_IDENTITY_TOKEN, or run in a terminal to sign in." + missing)


def _sign(report: dict, path: Path, options: SignOptions, services: Services) -> None:
    if not extra_installed():
        raise SignStop(4, "sign_extra_missing", EXTRA_MISSING)
    try:
        with open(path, "rb") as handle:
            data = handle.read(receipt.MAX_FILE_BYTES + 1)
    except OSError:
        raise SignStop(2, "receipt_broken", "The receipt file could not be read.") from None
    checked, facts = receipt_facts(data)
    report["receipt_sha256"] = hashlib.sha256(data).hexdigest()
    if checked["integrity"] == "broken":
        raise SignStop(2, "receipt_broken", f"The receipt file is broken: {checked['reason']}. Nothing was signed.")
    if checked["integrity"] != "intact":
        raise SignStop(4, "receipt_unsupported", f"The receipt file is not supported: {checked['reason']}. Nothing "
                                                 "was signed.")
    out = Path(options.out) if options.out is not None else path.with_name(label_name(path.name) or
                                                                            path.name + SUFFIX)
    report["label_path"] = str(out)
    if os.path.lexists(out):
        raise SignStop(2, "label_exists", f"{named(out.name)} already exists. Nothing was signed.")
    git_tag = None
    if options.git_tag is not None:
        git_tag = git_tag_statement(options.git_tag, facts["plan_head"])
    elif options.git_tag_ref is not None:
        if not _TAG_REF.fullmatch(options.git_tag_ref) or not _COMMIT.fullmatch(options.git_tag_object or ""):
            raise SignStop(2, "git_tag_invalid", "--git-tag-ref takes refs/tags/NAME and --git-tag-object a full "
                                                 "lowercase object ID.")
        if facts["plan_head"] is None:
            raise SignStop(2, "git_tag_not_plan_head", "The plan has no commit ID, so no tag can point to it.")
        git_tag = {"ref": options.git_tag_ref, "object": options.git_tag_object, "commit": facts["plan_head"]}
    report["git_tag"] = git_tag
    statement = build_statement(data, path.name, facts, git_tag)
    # Everything that can fail here fails before the token is read: a log entry is public and permanent.
    name = statement_problem(canonical.loads(statement, limit=MAX_PAYLOAD_BYTES))
    if name is not None:
        raise SignStop(2, "statement_invalid", f"The statement built from this receipt breaks the rule for {name}, so "
                                               "no reader could check the label. Nothing was signed.")
    _probe_writable(out)

    token = _token(options, services)
    identity, _ = token_identity(token)
    services.say("Signing writes this identity, the time and the receipt file's SHA-256 to Sigstore's public "
                 f"transparency log, where they stay forever: {plain(identity)}")
    if not options.public_log_ok:
        if not services.terminal():
            raise SignStop(2, "public_log_not_confirmed", "Signing needs --public-log-ok when no terminal can ask.")
        if not services.ask("Continue? [y/N] "):
            raise SignStop(2, "public_log_not_confirmed", "You did not confirm. Nothing was signed.")

    try:
        config, root_bytes = services.trust_config(options.staging)
        signing_root = Root(root_bytes, "tuf", f"fetched through Sigstore's TUF repository at "
                                               f"{_iso(datetime.now(timezone.utc))}")
        bundle = services.sign(config, token, statement)
    except SignStop:
        raise
    except Exception as error:  # network, TUF and every Sigstore service failure are exit 5 (S-8)
        raise SignStop(5, "sigstore_failed", f"Signing failed: {_message(error)}") from None
    report["signing_root"] = {"sha256": signing_root.sha256, "date": root_date(root_bytes)}
    try:
        _write_new(out, bundle)
    except FileExistsError:
        raise SignStop(2, "label_exists", f"{named(out.name)} already exists.") from None
    except OSError:
        raise SignStop(5, "write_failed", f"{named(out.name)} could not be written.") from None

    # S-6 part 1: the hard self-check against the signing root, with the certificate's own identity.
    identity_policy = _own_identity(bundle)
    checked_report, stage = check(data, bundle, identity_policy, signing_root)
    if checked_report["code"] != 0:
        try:
            os.unlink(out)
        except OSError:
            pass
        raise SignStop(5, "self_check_failed", f"The new label did not pass its own check at stage {stage} "
                                               f"({checked_report['state']}): {checked_report['reason']} The label "
                                               "was deleted.")
    signer, log, time = checked_report["signer"], checked_report["log"], checked_report["time"]
    report.update(code=0, state="signed", reason="Signed label written.",
                  label_sha256=hashlib.sha256(bundle).hexdigest(), identity=signer["identity"],
                  issuer=signer["issuer"], log_index=log["log_index"], log_id=log["log_id"], time=time)
    if options.staging:
        return
    # S-6 part 2: the soft check against the bundled root.
    soft, soft_stage = check(data, bundle, identity_policy, bundled_root())
    report["bundled_root_verifies"] = soft["code"] == 0
    if soft["code"] != 0:
        date = report["signing_root"]["date"] or "unknown"
        report["bundled_root_problem"] = {
            "stage": soft_stage, "state": soft["state"],
            "text": (f"Readers with TallyLock {__version__} or older need tallylock label verify --tuf (or "
                     f"--trusted-root) for this label, until a TallyLock release whose bundled root is dated {date} "
                     "or later.")}


def _own_identity(bundle: bytes) -> Policy:
    from cryptography import x509
    doc = canonical.loads(bundle, limit=MAX_LABEL_BYTES)
    certificate = x509.load_der_x509_certificate(_b64(doc["verificationMaterial"]["certificate"]["rawBytes"]))
    signer = signer_of(certificate)
    return Policy("identity", identity=signer["identity"], issuer=signer["issuer"])
