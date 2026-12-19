"""Write the signed-label vectors of 0.2 step 5 (spec 8.1). Test-only; never run by CI.

Recording, once, inside a GitHub Actions job of the public demo repository (there is no human OIDC token):
    python make_label_vectors.py --record OUT --receipts DIR --mode light|annot|reusable|dispatch
signs staging statements through sigstore-python's API with the job's ambient token. The production label is
made by `tallylock label sign` itself in the same job. The recordings are copied, unchanged, into
tests/vectors/label/recorded/.

Regeneration, deterministic, with no network and no clock:
    bash .planning/worker.sh script tests/vectors/make_label_vectors.py
builds every case under tests/vectors/label/ from the recordings, the roots and the cases below, and checks that
the Python reference gives each case the state this file names. See tests/vectors/label/README.md.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src",):
    if _path.is_dir() and str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from tallylock import canonical, cli, label  # noqa: E402


OUT = HERE/"label"
RECORDED = OUT/"recorded"
ROOTS = OUT/"roots"
DEMO = "TriplePassLabs/tallylock-action-demo"
DEMO_ID = "1503411597"
GITHUB = ["--github", DEMO]
RECEIPT, LABEL = "receipt.tallylock.json", "label.sigstore.json"
OTHER = hashlib.sha256(b"not this receipt").hexdigest()


# Recording (inside GitHub Actions).

def _statement(data: bytes, facts: dict, git_tag=None, **changes) -> dict:
    value = json.loads(label.build_statement(data, RECEIPT, facts, git_tag))
    for path, new in changes.items():
        target, *rest = path.split("__")
        if rest:
            value[target][rest[0]] = new
        else:
            value[target] = new
    return value


def _cases(mode: str, receipts: Path, env: dict):
    """(case, receipt key, statement bytes, payload type, Rekor major version) for one recording job."""
    data = {key: (receipts/f"{key}.tallylock.json").read_bytes() for key in ("C", "D")}
    facts = {key: label.receipt_facts(value)[1] for key, value in data.items()}
    ref, sha = env["GITHUB_REF"], env["GITHUB_SHA"]
    canon = lambda value: canonical.dumps(value)  # noqa: E731
    c, d = data["C"], data["D"]
    fc, fd = facts["C"], facts["D"]
    if mode == "light":
        claim = "another claim line" if fc["claim"] != "another claim line" else "a third claim line"
        yield "staging-github-builder", "C", canon(_statement(c, fc)), label.PAYLOAD_TYPE, 1
        yield "staging-rekor-v2", "C", canon(_statement(c, fc)), label.PAYLOAD_TYPE, 2
        yield "pretty-statement", "C", json.dumps(_statement(c, fc), indent=2).encode(), label.PAYLOAD_TYPE, 1
        yield "statement-payload-type", "C", canon(_statement(c, fc)), "application/json", 1
        yield "statement-predicate-type", "C", canon(_statement(c, fc, predicateType="https://example.com/other/v1")), \
            label.PAYLOAD_TYPE, 1
        yield "statement-unknown-field", "C", canon(_statement(c, fc, predicate__note="extra")), label.PAYLOAD_TYPE, 1
        two = _statement(c, fc)
        two["subject"].append({"name": "other.json", "digest": {"sha256": OTHER}})
        yield "statement-two-subjects", "C", canon(two), label.PAYLOAD_TYPE, 1
        yield "statement-sha512-subject", "C", canon(_statement(c, fc, subject=[{"name": RECEIPT, "digest": {
            "sha512": hashlib.sha512(c).hexdigest()}}])), label.PAYLOAD_TYPE, 1
        yield "statement-kind-tested", "C", canon(_statement(c, fc, predicate__kind="tested")), label.PAYLOAD_TYPE, 1
        yield "statement-text-mismatch", "C", canon(_statement(c, fc, predicate__statement="run independently")), \
            label.PAYLOAD_TYPE, 1
        for key, wrong in (("plan_id", OTHER), ("plan_head", fd["plan_head"]), ("ledger_head_sha256", OTHER),
                           ("attempts", fc["attempts"] + 1), ("max_attempts", fc["max_attempts"] + 1),
                           ("claim", claim)):
            yield f"mismatch-{key.replace('_', '-')}", "C", canon(_statement(c, fc, **{f"predicate__{key}": wrong})), \
                label.PAYLOAD_TYPE, 1
        independent = _statement(c, fc, predicate__kind="independent", predicate__statement="run independently")
        independent["subject"][0]["digest"]["sha256"] = OTHER
        yield "independent-wrong-subject", "C", canon(independent), label.PAYLOAD_TYPE, 1
        yield "binding-unverified", "D", canon(_statement(d, fd)), label.PAYLOAD_TYPE, 1
        yield "binding-tag-declared", "D", canon(_statement(d, fd, {"ref": ref, "object": sha, "commit": fd["plan_head"]})), \
            label.PAYLOAD_TYPE, 1
        yield "binding-object-differs", "D", canon(_statement(d, fd, {"ref": ref, "object": fd["plan_head"],
                                                                     "commit": fd["plan_head"]})), label.PAYLOAD_TYPE, 1
        yield "binding-commit-not-head", "C", canon(_statement(c, fc, {"ref": ref, "object": sha,
                                                                      "commit": fd["plan_head"]})), label.PAYLOAD_TYPE, 1
    elif mode == "annot":
        tag = label.git_tag_statement(ref, fc["plan_head"])
        yield "staging-annotated-git-tag", "C", canon(_statement(c, fc, tag)), label.PAYLOAD_TYPE, 1
        yield "staging-annotated-no-git-tag", "C", canon(_statement(c, fc)), label.PAYLOAD_TYPE, 1
    elif mode == "reusable":
        yield "staging-reusable-branch-ref", "C", canon(_statement(c, fc)), label.PAYLOAD_TYPE, 1
    elif mode == "dispatch":
        yield "staging-dispatch", "C", canon(_statement(c, fc)), label.PAYLOAD_TYPE, 1


def _sign_raw(signer, payload_type: str, payload: bytes):
    """sigstore-python's DSSE signing path with a chosen payload type and the payload's exact bytes."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from sigstore import dsse
    from sigstore_models.intoto import Envelope, Signature
    certificate = signer._signing_cert()
    key = signer._private_key
    signature = key.sign(dsse._pae(payload_type, payload), ec.ECDSA(hashes.SHA256()))
    envelope = dsse.Envelope(Envelope(payload=base64.b64encode(payload), payload_type=payload_type,
                                      signatures=[Signature(sig=base64.b64encode(signature))]))
    entry = signer._signing_ctx._rekor._build_dsse_request(envelope=envelope, certificate=certificate)
    return signer._finalize_sign(certificate, envelope, entry)


def record(out: Path, receipts: Path, mode: str) -> None:
    from sigstore.models import ClientTrustConfig
    from sigstore.oidc import IdentityToken, detect_credential
    from sigstore.sign import SigningContext
    token = IdentityToken(detect_credential())
    signers = {}
    env = {key: os.environ[key] for key in ("GITHUB_REF", "GITHUB_SHA", "GITHUB_EVENT_NAME", "GITHUB_WORKFLOW_REF")}
    for case, key, payload, payload_type, version in _cases(mode, receipts, env):
        if version not in signers:
            config = ClientTrustConfig.staging()
            config.force_tlog_version = version
            context = SigningContext.from_trust_config(config)
            signers[version] = context.signer(token, cache=True).__enter__()
        try:
            bundle = _sign_raw(signers[version], payload_type, payload)
        except Exception as error:  # a service that refuses a case is recorded as not available
            print(f"{case}: not recorded: {type(error).__name__}: {error}")
            continue
        folder = out/case
        folder.mkdir(parents=True)
        shutil.copyfile(receipts/f"{key}.tallylock.json", folder/RECEIPT)
        (folder/LABEL).write_text(bundle.to_json(), encoding="utf-8")
        (folder/"record.json").write_text(json.dumps({"case": case, "instance": "staging", "rekor_major": version,
                                                      "payload_type": payload_type, "mode": mode, **env}, indent=1)
                                          + "\n", encoding="utf-8")
        print(f"{case}: recorded, log index {bundle.log_entry._inner.log_index}")


# Regeneration.

def _edit(data: bytes, change) -> bytes:
    value = json.loads(data)
    change(value)
    return json.dumps(value, separators=(",", ":")).encode()


def _flip(value: str, index: int) -> str:
    raw = bytearray(base64.b64decode(value))
    raw[index] ^= 0x01
    return base64.b64encode(bytes(raw)).decode()


def _material(value: dict) -> dict:
    return value["verificationMaterial"]


def _entry(value: dict) -> dict:
    return value["verificationMaterial"]["tlogEntries"][0]


def _set(path, function):
    """A label edit that replaces one field with function(old)."""
    def change(value):
        *parents, last = path
        target = value
        for name in parents:
            target = target[name]
        target[last] = function(target[last])
    return change


def _checkpoint(envelope: str) -> str:
    lines = envelope.split("\n")
    lines[2] = ("B" if lines[2][0] != "B" else "C") + lines[2][1:]
    return "\n".join(lines)


def _snake_time(value: dict) -> None:
    """The two log time fields in snake_case and no timestamp tokens: read by name, the time would come from the log."""
    entry = _entry(value)
    entry["inclusion_promise"] = entry.pop("inclusionPromise")
    entry["integrated_time"] = entry.pop("integratedTime")
    _material(value).pop("timestampVerificationData", None)


def _receipt_byte(data: bytes) -> bytes:
    at = data.index(b'"plan_id":"') + len(b'"plan_id":"')
    return data[:at] + (b"1" if data[at:at + 1] != b"1" else b"2") + data[at + 1:]


def _reformatted(data: bytes) -> bytes:
    return json.dumps(json.loads(data), indent=1).encode() + b"\n"


def _duplicate_key(data: bytes) -> bytes:
    value = json.loads(data)
    raw = _material(value)["certificate"]["rawBytes"]
    text = json.dumps(value, separators=(",", ":"))
    single = f'"certificate":{{"rawBytes":"{raw}"}}'
    return text.replace(single, f'"certificate":{{"rawBytes":"{raw}","rawBytes":"{raw}"}}').encode()


def _without_current_fulcio(data: bytes) -> bytes:
    value = json.loads(data)
    value["certificateAuthorities"] = [item for item in value["certificateAuthorities"]
                                       if item["validFor"].get("end")]
    return json.dumps(value, indent=2).encode() + b"\n"


def _without_logs(data: bytes) -> bytes:
    value = json.loads(data)
    value["tlogs"] = []
    return json.dumps(value, indent=2).encode() + b"\n"


def cases():
    """(case, source recording, receipt source or edit, label edit, argv, root, expected state, field)."""
    prod = "prod-github-builder"
    san = "https://github.com/" + DEMO + "/.github/workflows/sigtest-step3.yml@refs/tags/sigtest/s3-light"
    issuer = label.GITHUB_ISSUER
    same = None
    # Valid recordings.
    yield prod, prod, same, same, GITHUB, "bundled", "signed", None
    yield "prod-identity", prod, same, same, ["--identity", san, "--issuer", issuer], "production", "signed", None
    yield "any-identity", prod, same, same, ["--any-identity"], "production", "signed_identity_not_checked", None
    yield "prod-github-workflow", prod, same, same, GITHUB + ["--workflow", "sigtest-step3.yml", "--repository-id",
                                                               DEMO_ID], "production", "signed", None
    yield "prod-github-workflow-path", prod, same, same, GITHUB + ["--workflow", ".github/workflows/sigtest-step3.yml"], \
        "production", "signed", None
    yield "prod-github-case-insensitive", prod, same, same, ["--github", DEMO.upper()], "production", "signed", None
    yield "prod-annotated-git-tag", "prod-annotated-git-tag", same, same, GITHUB, "production", "signed", None
    yield "staging-github-builder", "staging-github-builder", same, same, GITHUB, "staging", "signed", None
    yield "staging-rekor-v2", "staging-rekor-v2", same, same, GITHUB, "staging", "signed", None
    yield "pretty-statement", "pretty-statement", same, same, GITHUB, "staging", "signed", None
    yield "staging-annotated-git-tag", "staging-annotated-git-tag", same, same, GITHUB, "staging", "signed", None
    yield "staging-annotated-no-git-tag", "staging-annotated-no-git-tag", same, same, GITHUB, "staging", "signed", None
    # Tampering, no new signature.
    yield "receipt-one-byte", prod, _receipt_byte, same, GITHUB, "production", "receipt_broken", "plan"
    yield "receipt-reformatted", prod, _reformatted, same, GITHUB, "production", "label_mismatch", "subject"
    yield "label-on-other-receipt", prod, "binding-unverified", same, GITHUB, "production", "label_mismatch", "subject"
    yield "tamper-payload", prod, same, _set(("dsseEnvelope", "payload"), lambda v: _flip(v, 40)), GITHUB, \
        "production", "signature_invalid", None
    yield "tamper-signature", prod, same, lambda v: v["dsseEnvelope"]["signatures"][0].update(
        sig=_flip(v["dsseEnvelope"]["signatures"][0]["sig"], -1)), GITHUB, "production", "signature_invalid", None
    yield "tamper-certificate", prod, same, _set(("verificationMaterial", "certificate", "rawBytes"),
                                                 lambda v: _flip(v, -1)), GITHUB, "production", "signature_invalid", None
    yield "tamper-inclusion-proof", prod, same, lambda v: _entry(v)["inclusionProof"]["hashes"].__setitem__(
        0, _flip(_entry(v)["inclusionProof"]["hashes"][0], 0)), GITHUB, "production", "signature_invalid", None
    yield "tamper-checkpoint", prod, same, lambda v: _entry(v)["inclusionProof"]["checkpoint"].update(
        envelope=_checkpoint(_entry(v)["inclusionProof"]["checkpoint"]["envelope"])), GITHUB, "production", \
        "signature_invalid", None
    yield "tamper-set", prod, same, lambda v: _entry(v)["inclusionPromise"].update(
        signedEntryTimestamp=_flip(_entry(v)["inclusionPromise"]["signedEntryTimestamp"], -1)), GITHUB, \
        "production", "signature_invalid", None
    yield "tamper-integrated-time", prod, same, lambda v: _entry(v).update(
        integratedTime=str(int(_entry(v)["integratedTime"]) + 1)), GITHUB, "production", "signature_invalid", None
    yield "certificate-swapped", prod, same, "swap", GITHUB, "production", "signature_invalid", None
    yield "malformed-no-log-entry", prod, same, lambda v: _material(v).update(tlogEntries=[]), GITHUB, \
        "production", "label_malformed", None
    yield "malformed-two-signatures", prod, same, lambda v: v["dsseEnvelope"]["signatures"].append(
        dict(v["dsseEnvelope"]["signatures"][0])), GITHUB, "production", "label_malformed", None
    yield "malformed-public-key", prod, same, lambda v: _material(v).update(
        publicKey={"hint": "a public key in place of the certificate"}) or _material(v).pop("certificate"), \
        GITHUB, "production", "label_malformed", None
    yield "malformed-bundle-v0-2", prod, same, lambda v: v.update(
        mediaType="application/vnd.dev.sigstore.bundle+json;version=0.2"), GITHUB, "production", "label_malformed", None
    yield "malformed-message-signature", prod, same, "message", GITHUB, "production", "label_malformed", None
    yield "malformed-duplicate-key", prod, same, "duplicate", GITHUB, "production", "label_malformed", None
    # Sigstore's models also read snake_case names; TallyLock closes every object to the camelCase ones.
    yield "malformed-snake-kind-version", prod, same, lambda v: _entry(v).update(
        kind_version=_entry(v).pop("kindVersion")), GITHUB, "production", "label_malformed", None
    yield "malformed-snake-time-fields", prod, same, _snake_time, GITHUB, "production", "label_malformed", None
    yield "malformed-snake-inclusion-proof", prod, same, lambda v: _entry(v)["inclusionProof"].update(
        root_hash=_entry(v)["inclusionProof"].pop("rootHash")), GITHUB, "production", "label_malformed", None
    yield "malformed-snake-promise", prod, same, lambda v: _entry(v)["inclusionPromise"].update(
        signed_entry_timestamp=_entry(v)["inclusionPromise"].pop("signedEntryTimestamp")), GITHUB, "production", \
        "label_malformed", None
    yield "malformed-signature-extra-field", prod, same, lambda v: v["dsseEnvelope"]["signatures"][0].update(
        note="not part of a signature"), GITHUB, "production", "label_malformed", None
    yield "label-too-large", prod, same, "large", GITHUB, "production", "label_too_large", None
    yield "production-on-staging-root", prod, same, same, GITHUB, "staging", "trust_root_outdated", None
    yield "root-without-current-fulcio", prod, same, same, GITHUB, "no-current-fulcio", "trust_root_outdated", None
    yield "root-without-logs", prod, same, same, GITHUB, "no-logs", "trust_root_invalid", None
    # Validly signed wrong statements (staging).
    for case, field in (("statement-payload-type", "payloadType"), ("statement-predicate-type", "predicateType"),
                        ("statement-unknown-field", "predicate"), ("statement-two-subjects", "subject"),
                        ("statement-sha512-subject", "subject[0].digest"), ("statement-kind-tested", "predicate.kind"),
                        ("statement-text-mismatch", "predicate.statement")):
        yield case, case, same, same, GITHUB, "staging", "statement_invalid", field
    for key in ("plan_id", "plan_head", "ledger_head_sha256", "attempts", "max_attempts", "claim"):
        case = f"mismatch-{key.replace('_', '-')}"
        yield case, case, same, same, GITHUB, "staging", "label_mismatch", key
    yield "independent-wrong-subject", "independent-wrong-subject", same, same, GITHUB, "staging", \
        "kind_unsupported", None
    # Policy.
    yield "policy-wrong-issuer", prod, same, same, ["--identity", san, "--issuer", "https://accounts.google.com"], \
        "production", "issuer_differs", None
    yield "policy-wrong-identity", prod, same, same, ["--identity", san.replace("step3", "step0"), "--issuer", issuer], \
        "production", "identity_differs", None
    yield "policy-identity-trailing-slash", prod, same, same, ["--identity", san + "/", "--issuer", issuer], \
        "production", "identity_differs", None
    yield "policy-identity-upper-case", prod, same, same, ["--identity", san.upper(), "--issuer", issuer], \
        "production", "identity_differs", None
    yield "github-other-repository", prod, same, same, ["--github", "TriplePassLabs/tallylock-action"], "production", \
        "github_repository_differs", None
    yield "github-look-alike", prod, same, same, ["--github", "TriplePassLabs/tallylock-action-dem0"], "production", \
        "github_repository_differs", None
    yield "github-renamed", prod, same, same, ["--github", "TriplePassLabs/tallylock-demo-renamed", "--repository-id",
                                               DEMO_ID], "production", "github_repository_differs", None
    yield "github-other-workflow", prod, same, same, GITHUB + ["--workflow", "release.yml"], "production", \
        "github_workflow_differs", None
    yield "github-trigger-excluded", prod, same, same, GITHUB + ["--trigger", "workflow_dispatch"], "production", \
        "github_trigger_not_allowed", None
    yield "github-repository-id-differs", prod, same, same, GITHUB + ["--repository-id", "1"], "production", \
        "github_repository_id_differs", None
    yield "github-trigger-pull-request", prod, same, same, GITHUB + ["--trigger", "pull_request"], "production", \
        None, None
    yield "precedence-subject-before-identity", prod, "binding-unverified", same, \
        ["--identity", san.replace("step3", "step0"), "--issuer", issuer], "production", "label_mismatch", "subject"
    yield "staging-needs-a-root", "staging-github-builder", same, same, GITHUB + ["--staging"], "none", None, None
    # Commit binding (V-2a).
    yield "binding-matched", "staging-github-builder", same, same, GITHUB, "staging", "signed", None
    yield "binding-unverified", "binding-unverified", same, same, GITHUB, "staging", "github_commit_unverified", None
    yield "binding-unverified-allowed", "binding-unverified", same, same, GITHUB + ["--allow-commit-unverified"], \
        "staging", "signed", None
    yield "binding-tag-declared", "binding-tag-declared", same, same, GITHUB, "staging", "github_commit_tag_declared", \
        None
    yield "binding-tag-declared-allowed", "binding-tag-declared", same, same, GITHUB + ["--allow-declared-tag"], \
        "staging", "signed", None
    yield "binding-object-differs", "binding-object-differs", same, same, GITHUB, "staging", \
        "github_commit_unverified", None
    yield "binding-commit-not-head", "binding-commit-not-head", same, same, GITHUB, "staging", "label_mismatch", \
        "git_tag"
    yield "reusable-workflow-branch-ref", "staging-reusable-branch-ref", same, same, GITHUB, "staging", \
        "github_workflow_differs", None
    yield "reusable-workflow-exact-identity", "staging-reusable-branch-ref", same, same, "reusable-identity", \
        "staging", "signed", None
    yield "dispatch-trigger", "staging-dispatch", same, same, GITHUB, "staging", "github_trigger_not_allowed", None
    yield "dispatch-branch-ref", "staging-dispatch", same, same, GITHUB + ["--trigger", "workflow_dispatch"], \
        "staging", "github_ref_not_tag", None


def _root_args(root: str, folder: Path) -> list[str]:
    return {"bundled": [], "none": [], "production": ["--trusted-root", "../roots/production.json"],
            "staging": ["--trusted-root", "../roots/staging.json"]}.get(root, ["--trusted-root", "root.json"])


def run(case_dir: Path) -> dict:
    """Run one case through the command line, as a reader would; returns the parsed report."""
    args = json.loads((case_dir/"args.json").read_text())
    root = [item if not item.startswith("../") and item != "root.json" else str(case_dir/item)
            for item in args["root_argv"]]
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["label", "verify", str(case_dir/RECEIPT), str(case_dir/LABEL), *args["argv"], *root,
                         "--json"])
    report = json.loads(out.getvalue())
    report["_exit"] = code
    return report


def expected(report: dict) -> dict:
    if report.get("format") != label.VERIFY_FORMAT:
        return {"code": report["_exit"], "state": None, "field": None}
    out = {"code": report["_exit"], "state": report["state"], "field": report["field"]}
    if report["state"] in ("signed", "signed_identity_not_checked"):
        signer = report["signer"]
        out.update(identity=signer["identity"], issuer=signer["issuer"], log_index=report["log"]["log_index"],
                   time=report["time"],
                   commit_binding=(signer["github"] or {}).get("commit_binding"))
    if report["state"] == "kind_unsupported":
        out.update(signer=report["signer"], statement=report["statement"], trust=report["trust"])
    return out


def _reusable_identity() -> list[str]:
    """The reusable workflow's exact identity, read from its recorded certificate."""
    from cryptography import x509
    doc = json.loads((RECORDED/"staging-reusable-branch-ref"/LABEL).read_bytes())
    certificate = x509.load_der_x509_certificate(base64.b64decode(_material(doc)["certificate"]["rawBytes"]))
    return ["--identity", label.signer_of(certificate)["identity"], "--issuer", label.GITHUB_ISSUER]


def generate(out: Path = OUT) -> list[str]:
    """Write every case; returns their names. The roots and recordings are copied through unchanged."""
    if out != OUT:
        shutil.copytree(ROOTS, out/"roots")
        shutil.copytree(RECORDED, out/"recorded")
    names = []
    for case, source, receipt_edit, label_edit, argv, root, state, field in cases():
        recorded = RECORDED/source
        if not (recorded/LABEL).exists():
            continue
        folder = out/case
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        receipt_bytes = (recorded/RECEIPT).read_bytes()
        if isinstance(receipt_edit, str):
            receipt_bytes = (RECORDED/receipt_edit/RECEIPT).read_bytes()
        elif receipt_edit is not None:
            receipt_bytes = receipt_edit(receipt_bytes)
        label_bytes = (recorded/LABEL).read_bytes()
        if label_edit == "swap":
            other = json.loads((RECORDED/"step0-message-signature"/LABEL).read_bytes())
            label_bytes = _edit(label_bytes, lambda v: _material(v)["certificate"].update(
                rawBytes=_material(other)["certificate"]["rawBytes"]))
        elif label_edit == "message":
            label_bytes = (RECORDED/"step0-message-signature"/LABEL).read_bytes()
        elif label_edit == "duplicate":
            label_bytes = _duplicate_key(label_bytes)
        elif label_edit == "large":
            label_bytes = label_bytes + b" " * (label.MAX_LABEL_BYTES + 1 - len(label_bytes))
        elif label_edit is not None:
            label_bytes = _edit(label_bytes, label_edit)
        if root == "no-current-fulcio":
            (folder/"root.json").write_bytes(_without_current_fulcio((ROOTS/"production.json").read_bytes()))
        elif root == "no-logs":
            (folder/"root.json").write_bytes(_without_logs((ROOTS/"production.json").read_bytes()))
        (folder/RECEIPT).write_bytes(receipt_bytes)
        (folder/LABEL).write_bytes(label_bytes)
        argv = _reusable_identity() if argv == "reusable-identity" else argv
        (folder/"args.json").write_text(json.dumps({"argv": argv, "root_argv": _root_args(root, folder)}, indent=1)
                                        + "\n", encoding="utf-8")
        report = run(folder)
        found = expected(report)
        if found["state"] != state or found["field"] != field:
            raise SystemExit(f"{case}: the reference gives {found['state']}/{found['field']}, the spec {state}/{field}")
        (folder/"expected.json").write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        names.append(case)
    return names


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--mode", choices=["light", "annot", "reusable", "dispatch"])
    args = parser.parse_args(argv)
    if args.record is not None:
        record(args.record, args.receipts, args.mode)
        return 0
    names = generate()
    print(f"{len(names)} label vectors written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
