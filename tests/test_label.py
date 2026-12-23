"""0.2 step 5: signed labels (spec V0.2_STEP5_SIGNED_LABELS.md, Part 8.2)."""
import base64
from contextlib import redirect_stdout
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

import pytest

from tallylock import cli, label
from portable import HANG


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"label"
RECORDED = CASES/"recorded"
ROOTS = CASES/"roots"
CASE_DIRS = sorted(path for path in CASES.iterdir() if (path/"args.json").exists())
SOURCE = Path(__file__).parent.parent/"src"
DEMO = "TriplePassLabs/tallylock-action-demo"
SAN = f"https://github.com/{DEMO}/.github/workflows/sigtest-step3.yml@refs/tags/sigtest/s3-light"
HAS_EXTRA = importlib.util.find_spec("sigstore") is not None
needs_extra = pytest.mark.skipif(not HAS_EXTRA, reason="needs the sign extra")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_label_vectors")
SPEC_CASES = {
    "prod-github-builder", "staging-github-builder", "staging-rekor-v2", "any-identity", "pretty-statement",
    "receipt-one-byte", "receipt-reformatted", "label-on-other-receipt", "tamper-payload", "tamper-signature",
    "tamper-certificate", "tamper-inclusion-proof", "tamper-checkpoint", "tamper-set", "tamper-integrated-time",
    "certificate-swapped", "malformed-no-log-entry", "malformed-two-signatures", "malformed-public-key",
    "malformed-bundle-v0-2", "malformed-message-signature", "malformed-duplicate-key", "label-too-large",
    "production-on-staging-root", "root-without-current-fulcio", "statement-payload-type", "statement-predicate-type",
    "statement-unknown-field", "statement-two-subjects", "statement-sha512-subject", "statement-kind-tested",
    "statement-text-mismatch", "mismatch-plan-id", "mismatch-plan-head", "mismatch-ledger-head-sha256",
    "mismatch-attempts", "mismatch-max-attempts", "mismatch-claim", "independent-wrong-subject",
    "policy-wrong-issuer", "policy-wrong-identity", "policy-identity-trailing-slash", "policy-identity-upper-case",
    "github-other-repository", "github-look-alike", "github-renamed", "github-other-workflow",
    "github-trigger-excluded", "github-repository-id-differs", "binding-matched", "staging-annotated-git-tag",
    "binding-tag-declared", "binding-unverified", "binding-unverified-allowed", "binding-object-differs",
    "binding-commit-not-head", "reusable-workflow-branch-ref", "dispatch-trigger", "github-trigger-pull-request",
    "precedence-subject-before-identity"}


@pytest.fixture
def no_network(monkeypatch):
    """V-5: any socket use fails the test."""
    def refuse(*args, **kwargs):
        raise AssertionError("label verify used the network")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


def _json(argv):
    code, text = _run(argv + ["--json"])
    return code, json.loads(text)


def _case(name):
    return CASES/name


# 8.1: every vector, offline.

@needs_extra
@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_label_vector_gives_its_expected_state_offline(case, no_network):
    report = GENERATOR.run(case)
    assert GENERATOR.expected(report) == json.loads((case/"expected.json").read_text())


@needs_extra
def test_label_vectors_regenerate_byte_identical(tmp_path):
    out = tmp_path/"label"
    names = GENERATOR.generate(out)
    assert sorted(names) == [path.name for path in CASE_DIRS]
    for case in CASE_DIRS:
        for item in sorted(case.iterdir()):
            assert (out/case.name/item.name).read_bytes() == item.read_bytes(), f"{case.name}/{item.name}"
        assert sorted(p.name for p in (out/case.name).iterdir()) == sorted(p.name for p in case.iterdir())


def test_the_corpus_holds_every_case_the_spec_names():
    assert SPEC_CASES <= {path.name for path in CASE_DIRS}
    for case in CASE_DIRS:
        assert {p.name for p in case.iterdir()} >= {"receipt.tallylock.json", "label.sigstore.json", "args.json",
                                                    "expected.json"}


@needs_extra
def test_recordings_name_only_the_public_demo_identity():
    """Production and staging recordings use only the demo repository's workflow identities (8.1)."""
    from cryptography import x509
    for folder in RECORDED.iterdir():
        record = json.loads((folder/"record.json").read_text())
        assert record["instance"] in ("production", "staging"), folder.name
        doc = json.loads((folder/"label.sigstore.json").read_text())
        certificate = x509.load_der_x509_certificate(base64.b64decode(doc["verificationMaterial"]["certificate"]["rawBytes"]))
        assert label.signer_of(certificate)["identity"].startswith(f"https://github.com/{DEMO}/.github/workflows/")


# D-6: the bundled root.

def test_the_bundled_root_matches_its_recorded_digest():
    data = (SOURCE/"tallylock"/"data"/"sigstore"/"trusted_root.json").read_bytes()
    readme = (SOURCE/"tallylock"/"data"/"sigstore"/"README.md").read_text()
    digest = re.search(r"\| SHA-256 \| `([0-9a-f]{64})` \|", readme).group(1)
    assert hashlib.sha256(data).hexdigest() == digest
    assert f"| Bytes | {len(data)} |" in readme
    assert label.bundled_root().sha256 == digest
    assert (ROOTS/"production.json").read_bytes() == data
    roots_readme = (ROOTS/"README.md").read_text()
    for name in ("production.json", "staging.json"):
        assert hashlib.sha256((ROOTS/name).read_bytes()).hexdigest() in roots_readme


# The trust statement and the report (3.4).

@needs_extra
def test_a_signed_label_shows_the_trust_sentences_in_order(no_network):
    case = _case("prod-github-builder")
    code, report = _json(["label", "verify", str(case/GENERATOR.RECEIPT), str(case/GENERATOR.LABEL),
                          "--github", DEMO])
    assert code == 0 and report["state"] == "signed" and report["identity_checked"] is True
    trust = report["trust"]
    assert trust[0].startswith(f"{SAN} (issuer {label.GITHUB_ISSUER}) signed a statement that covers these exact "
                               f"receipt-file bytes (SHA-256 {report['receipt']['file_sha256']})")
    assert trust[1].startswith("The signing certificate was valid from 2026-12-19 18:38:55 to 2026-12-19 18:48:55 "
                               "UTC, and the signature was recorded in the transparency log https://rekor.sigstore.dev")
    assert trust[2] == "Time from https://rekor.sigstore.dev (signed log promise): 2026-12-19 18:38:55 UTC."
    assert trust[3] == label.LIMIT
    assert trust[4].startswith("Checked offline against the Sigstore trust root bundled with TallyLock ")
    assert len(trust) == 5
    assert report["signer"]["github"]["commit_binding"] == "matched"
    assert report["policy"]["allow_commit_unverified"] is False
    assert set(report) == {"format", "code", "state", "reason", "field", "receipt", "statement", "signer",
                           "identity_checked", "time", "log", "policy", "trusted_root", "trust", "notes",
                           "tallylock_version"}
    text = "\n".join(report["trust"]).lower()
    for word in ("trusted", "verified builder", "certified", "proven"):
        assert word not in text.replace("trust root", "")


@needs_extra
def test_any_identity_adds_sentence_four_and_is_not_an_identity_check(no_network):
    case = _case("any-identity")
    report = GENERATOR.run(case)
    assert report["identity_checked"] is False and report["trust"][4] == label.ANY_IDENTITY


@needs_extra
def test_human_output_follows_the_goal_example(no_network):
    case = _case("prod-github-builder")
    code, text = _run(["label", "verify", str(case/GENERATOR.RECEIPT), str(case/GENERATOR.LABEL), "--github", DEMO,
                       "--human"])
    lines = text.splitlines()
    assert code == 0 and lines[0] == "Signed label: tested by the builder."
    assert lines[1] == f"Signer      {SAN}" and lines[2] == f"Issuer      {label.GITHUB_ISSUER}"
    assert lines[3].startswith(f"Repository  https://github.com/{DEMO} (ID 1503411597), tag push of "
                               "refs/tags/sigtest/s3-light, commit bbc812f9 = the plan's commit")
    assert lines[4].startswith("Covers      receipt file SHA-256 ") and "1 attempt, claim line included" in lines[4]
    assert lines[5].startswith("Signed      between 2026-12-19 18:38:55 and 18:48:55 UTC; time from "
                               "https://rekor.sigstore.dev (signed log promise): 2026-12-19 18:38:55 UTC. Entry ")
    assert label.LIMIT in lines
    assert "If this repository was deleted and its name reused, its ID changes. The ID in this certificate is " \
           "1503411597." in lines


@needs_extra
def test_an_independent_label_shows_nothing_but_the_sentence(no_network):
    code, text = _run(["label", "verify", str(_case("independent-wrong-subject")/GENERATOR.RECEIPT),
                       str(_case("independent-wrong-subject")/GENERATOR.LABEL), "--github", DEMO, "--trusted-root",
                       str(ROOTS/"staging.json"), "--human"])
    assert code == 4 and text == label.INDEPENDENT + "\n"


@needs_extra
def test_commit_binding_sentences(no_network):
    declared = GENERATOR.run(_case("binding-tag-declared"))
    assert (declared["code"], declared["state"]) == (3, "github_commit_tag_declared")
    assert declared["reason"].startswith("The certificate names tag object bbc812f9 of refs/tags/sigtest/s3-light. "
                                         "The signer states that this tag points to commit 11783f9b")
    assert declared["signer"]["github"]["commit_binding"] == "tag_declared"
    opted = GENERATOR.run(_case("binding-tag-declared-allowed"))
    assert opted["code"] == 0 and opted["notes"][:2] == [declared["reason"], label.ALLOWED_TAG]
    assert opted["policy"]["allow_declared_tag"] is True
    code, text = _run(["label", "verify", str(_case("binding-tag-declared")/GENERATOR.RECEIPT),
                       str(_case("binding-tag-declared")/GENERATOR.LABEL), "--github", DEMO, "--trusted-root",
                       str(ROOTS/"staging.json"), "--human"])
    assert code == 3 and text.startswith("Signer does not match (github_commit_tag_declared): ")
    unverified = GENERATOR.run(_case("binding-unverified"))
    assert unverified["code"] == 3 and unverified["reason"].startswith("The certificate names bbc812f9, which is not "
                                                                       "the plan's commit 11783f9b.")
    allowed = GENERATOR.run(_case("binding-unverified-allowed"))
    assert allowed["code"] == 0 and allowed["notes"][:2] == [unverified["reason"], label.ALLOWED]
    assert allowed["policy"]["allow_commit_unverified"] is True
    assert allowed["signer"]["github"]["commit_binding"] == "unverified"


@needs_extra
def test_a_renamed_repository_message_suggests_the_old_name(no_network):
    report = GENERATOR.run(_case("github-renamed"))
    assert "use --github with the name in the certificate and --repository-id 1503411597" in report["reason"]


# The trust root options (V-4).

@needs_extra
def test_staging_needs_a_root_and_trusted_root_and_tuf_exclude_each_other(tmp_path):
    case = _case("staging-github-builder")
    base = ["label", "verify", str(case/GENERATOR.RECEIPT), str(case/GENERATOR.LABEL), "--github", DEMO]
    code, report = _json(base + ["--staging"])
    assert code == 2 and "--staging needs --trusted-root" in report["errors"][0]["message"]
    code, report = _json(base + ["--trusted-root", str(ROOTS/"staging.json"), "--tuf"])
    assert code == 2
    code, report = _json(base + ["--trusted-root", str(ROOTS/"staging.json"), "--staging"])
    assert code == 0 and report["trusted_root"] == {"source": "file", "sha256": hashlib.sha256(
        (ROOTS/"staging.json").read_bytes()).hexdigest()}
    assert report["trust"][-1].startswith("Checked offline against the Sigstore trust root from staging.json ")


def test_offline_mode_of_sigstore_is_never_used():
    text = (SOURCE/"tallylock"/"label.py").read_text() + (SOURCE/"tallylock"/"cli.py").read_text()
    for call in ("offline=True", "ClientTrustConfig.production(", "ClientTrustConfig.staging(", "Verifier.production(",
                 "Verifier.staging(", "get_trusted_root_path()\n"):
        assert call not in text, call
    assert "TrustUpdater(STAGING_TUF_URL if staging else DEFAULT_TUF_URL, False)" in text


@pytest.mark.parametrize("extra", [[], ["--identity", "x"], ["--github", DEMO, "--any-identity"],
                                   ["--github", "not a repository"], ["--any-identity", "--workflow", "x.yml"],
                                   ["--github", DEMO, "--trigger", "pull_request_target"],
                                   ["--github", DEMO, "--repository-id", "abc"]])
def test_label_verify_needs_exactly_one_valid_policy(extra):
    case = _case("prod-github-builder")
    code, report = _json(["label", "verify", str(case/GENERATOR.RECEIPT), str(case/GENERATOR.LABEL), *extra])
    assert code == 2 and report["format"] == "prove.command.v1"


# Hostile output (3.4) and SAN parsing (8.2), with synthetic certificates.

def _certificate(sans, extensions=()):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "synthetic")])
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    builder = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
               .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(minutes=10)))
    if sans:
        builder = builder.add_extension(x509.SubjectAlternativeName(sans), critical=False)
    for oid, value in extensions:
        builder = builder.add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier(oid), value), critical=False)
    return builder.sign(key, hashes.SHA256())


def _utf8(text):
    data = text.encode()
    return bytes([0x0c, len(data)]) + data if len(data) < 128 else bytes([0x0c, 0x82]) + len(data).to_bytes(2, "big") + data


@needs_extra
def test_san_types_and_identity_matching_are_exact():
    from cryptography import x509
    other = x509.OtherName(x509.ObjectIdentifier("1.3.6.1.4.1.57264.1.7"), _utf8("someone"))
    for san, kind, value in ((x509.RFC822Name("a@example.com"), "email", "a@example.com"),
                             (x509.UniformResourceIdentifier("https://example.com/x"), "uri", "https://example.com/x"),
                             (other, "other_name", "someone")):
        certificate = _certificate([san], [("1.3.6.1.4.1.57264.1.8", _utf8("https://issuer.example"))])
        signer = label.signer_of(certificate)
        assert (signer["identity"], signer["san_type"], signer["issuer"]) == (value, kind, "https://issuer.example")
        assert label._certificate_problem(certificate) is None
        policy = label.Policy("identity", identity=value, issuer="https://issuer.example")
        assert label.check_policy(policy, signer, {"plan_head": None}, None)[0] is None
        for wrong in (value.upper(), value + "/"):
            policy = label.Policy("identity", identity=wrong, issuer="https://issuer.example")
            assert label.check_policy(policy, signer, {"plan_head": None}, None)[0] == "identity_differs"
        policy = label.Policy("identity", identity=value, issuer="https://issuer.example/")
        assert label.check_policy(policy, signer, {"plan_head": None}, None)[0] == "issuer_differs"


@needs_extra
def test_two_sans_and_disagreeing_issuer_extensions_are_malformed():
    from cryptography import x509
    two = _certificate([x509.RFC822Name("a@example.com"), x509.RFC822Name("b@example.com")])
    assert label._certificate_problem(two) is not None
    old_only = _certificate([x509.RFC822Name("a@example.com")], [("1.3.6.1.4.1.57264.1.1", b"https://old.example")])
    assert label._certificate_problem(old_only) is None and label.signer_of(old_only)["issuer"] == "https://old.example"
    new_only = _certificate([x509.RFC822Name("a@example.com")], [("1.3.6.1.4.1.57264.1.8", _utf8("https://new.example"))])
    assert label._certificate_problem(new_only) is None and label.signer_of(new_only)["issuer"] == "https://new.example"
    both = _certificate([x509.RFC822Name("a@example.com")], [("1.3.6.1.4.1.57264.1.1", b"https://old.example"),
                                                             ("1.3.6.1.4.1.57264.1.8", _utf8("https://new.example"))])
    assert "differ" in label._certificate_problem(both)
    same = _certificate([x509.RFC822Name("a@example.com")], [("1.3.6.1.4.1.57264.1.1", b"https://same.example"),
                                                             ("1.3.6.1.4.1.57264.1.8", _utf8("https://same.example"))])
    assert label._certificate_problem(same) is None


@needs_extra
def test_hostile_certificate_strings_are_escaped_and_cut(no_network):
    report = GENERATOR.run(_case("prod-github-builder"))
    hostile = "\x1b[2J‮mallory​" + "x" * 10000
    report["signer"]["identity"] = hostile
    report["signer"]["github"]["repository"] = "https://github.com/‮evil"
    report["trust"][0] = report["trust"][0].replace(SAN, label.plain(hostile))
    lines = label.human_lines(report)
    text = "\n".join(lines)
    for bad in ("\x1b", "‮", "​"):
        assert bad not in text
    assert "\\u001b" in text and "\\u202e" in text
    signer_line = next(line for line in lines if line.startswith("Signer"))
    assert signer_line.endswith("...") and signer_line.count("x") == 300 - len("\x1b[2J\u202emallory\u200b") - 3


@needs_extra
def test_a_policy_mismatch_opens_with_the_mismatch_line(no_network):
    case = _case("policy-wrong-identity")
    args = json.loads((case/"args.json").read_text())
    root = [item if not item.startswith("../") and item != "root.json" else str(case/item)
            for item in args["root_argv"]]
    code, text = _run(["label", "verify", str(case/GENERATOR.RECEIPT), str(case/GENERATOR.LABEL), *args["argv"],
                       *root, "--human"])
    lines = text.splitlines()
    assert code == 3 and lines[0].startswith("Signer does not match (identity_differs): The certificate names ")
    assert lines[1] == "Signed label: tested by the builder."


@needs_extra
@pytest.mark.parametrize("name,state", [("prod-github-builder", "label_malformed"),
                                        ("statement-unknown-field", "statement_invalid")])
def test_a_certificate_that_stage_14_refuses_names_no_signer(name, state, monkeypatch, no_network):
    case = _case(name)
    real = label.san_values
    monkeypatch.setattr(label, "san_values", lambda cert: real(cert) + [("email", "second@example.com")])
    root = label.bundled_root() if name.startswith("prod") else label.file_root(ROOTS/"staging.json")
    report = label.verify((case/GENERATOR.RECEIPT).read_bytes(), (case/GENERATOR.LABEL).read_bytes(),
                          label.Policy("github", repository=DEMO), root)
    assert report["state"] == state and report["signer"] is None
    if state == "label_malformed":
        assert "exactly one Subject Alternative Name" in report["reason"]


def _snake(name):
    return re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()


def _mutations(value, path=()):
    """(path, kind, key, new value): each key renamed to snake_case or dropped, each value of a wrong type."""
    if isinstance(value, dict):
        for key in list(value):
            if _snake(key) != key:
                yield path, "rename", key, _snake(key)
            yield path, "drop", key, None
            for wrong in (None, 1, "", [], {}):
                yield path, "replace", key, wrong
            yield from _mutations(value[key], path + (key,))
    elif isinstance(value, list) and value:
        yield from _mutations(value[0], path + (0,))


def _mutated(doc, path, kind, key, new):
    copy = json.loads(json.dumps(doc))
    target = copy
    for step in path:
        target = target[step]
    if kind == "rename":
        target[new] = target.pop(key)
    elif kind == "drop":
        del target[key]
    else:
        target[key] = new
    return copy


@needs_extra
@pytest.mark.parametrize("name", ["prod-github-builder", "staging-rekor-v2"])
def test_no_internal_error_escapes_label_verify_on_any_bundle_mutation(name, no_network):
    case = _case(name)
    receipt_data = (case/GENERATOR.RECEIPT).read_bytes()
    doc = json.loads((case/GENERATOR.LABEL).read_bytes())
    root = label.bundled_root() if name.startswith("prod") else label.file_root(ROOTS/"staging.json")
    policy = label.Policy("github", repository=DEMO)
    seen = 0
    for path, kind, key, new in _mutations(doc):
        mutated = _mutated(doc, path, kind, key, new)
        report = label.verify(receipt_data, json.dumps(mutated).encode(), policy, root)
        where = f"{kind} {'/'.join(map(str, path + (key,)))}"
        assert report["state"] in label.EXIT and report["code"] == label.EXIT[report["state"]], where
        if report["code"] == 0:
            # Only optional parts can go, and the time shown is from a source the bundle still holds (T-3).
            assert kind != "rename", where
            entry = mutated["verificationMaterial"]["tlogEntries"][0]
            from_log = "integratedTime" in entry and "inclusionPromise" in entry
            assert (report["time"]["source"] == "log") == from_log, where
        if kind == "rename":
            # Sigstore would read the snake_case name; TallyLock refuses it before anything reads it.
            assert report["state"] == "label_malformed", where
        seen += 1
    assert seen > 100


# T-3: time selection, from the strict-parsed bundle after stage 8.

@needs_extra
def test_time_sources_are_named_only_when_stage_eight_proves_them():
    from cryptography import x509
    prod = json.loads((RECORDED/"prod-github-builder"/"label.sigstore.json").read_text())
    v2 = json.loads((RECORDED/"staging-rekor-v2"/"label.sigstore.json").read_text())
    certificate = x509.load_der_x509_certificate(base64.b64decode(prod["verificationMaterial"]["certificate"]["rawBytes"]))
    entry = prod["verificationMaterial"]["tlogEntries"][0]
    time, sentence = label._time(prod, entry, certificate, "https://rekor.sigstore.dev")
    assert time["source"] == "log" and sentence.startswith("Time from https://rekor.sigstore.dev (signed log promise)")
    # A promise absent, with exactly one token: that token's genTime.
    token = v2["verificationMaterial"]["timestampVerificationData"]["rfc3161Timestamps"][0]
    no_promise = {key: value for key, value in entry.items() if key != "inclusionPromise"}
    doc = json.loads(json.dumps(prod))
    doc["verificationMaterial"]["timestampVerificationData"] = {"rfc3161Timestamps": [token]}
    time, sentence = label._time(doc, no_promise, certificate, "https://rekor.sigstore.dev")
    assert time["source"] == "timestamp_authority" and time["time"] == "2026-12-19T18:39:00Z"
    assert sentence == "Time from a timestamp authority in the trust root: 2026-12-19 18:39:00 UTC."
    assert "rekor" not in sentence and str(entry["integratedTime"]) not in json.dumps(time)
    # Two tokens: no time printed.
    doc["verificationMaterial"]["timestampVerificationData"] = {"rfc3161Timestamps": [token, token]}
    time, sentence = label._time(doc, no_promise, certificate, "https://rekor.sigstore.dev")
    assert time["time"] is None and time["tokens"] == 2
    assert sentence == ("At least one of 2 timestamps from timestamp authorities in the trust root checked; this "
                        "check does not say which.")


@needs_extra
def test_an_integrated_time_without_a_promise_is_never_printed(monkeypatch, no_network):
    """Stage 8 stubbed: a bundle edited to drop its promise still shows only the token's time."""
    case = _case("prod-github-builder")
    doc = json.loads((case/GENERATOR.LABEL).read_text())
    entry = doc["verificationMaterial"]["tlogEntries"][0]
    integrated = datetime.datetime.fromtimestamp(int(entry["integratedTime"]), tz=datetime.timezone.utc)
    del entry["inclusionPromise"]
    from sigstore.verify import Verifier
    payload = base64.b64decode(doc["dsseEnvelope"]["payload"])
    monkeypatch.setattr(Verifier, "verify_dsse", lambda self, bundle, policy: (label.PAYLOAD_TYPE, payload))
    report = label.verify((case/GENERATOR.RECEIPT).read_bytes(), json.dumps(doc).encode(),
                          label.Policy("github", repository=DEMO), label.bundled_root())
    token = base64.b64decode(doc["verificationMaterial"]["timestampVerificationData"]["rfc3161Timestamps"][0]["signedTimestamp"])
    assert report["state"] == "signed" and report["time"]["source"] == "timestamp_authority"
    assert report["time"]["time"] == label._iso(label.gen_time(token))
    assert "signed log promise" not in json.dumps(report) and str(int(integrated.timestamp())) not in json.dumps(report)


# verify --signed-label (V-6, V-6a, V-7) and the receipt's own label field (N-3).

@needs_extra
def test_verify_with_a_signed_label_keeps_label_and_adds_signed_label(no_network):
    case = _case("prod-github-builder")
    code, report = _json(["verify", str(case/GENERATOR.RECEIPT), "--signed-label", str(case/GENERATOR.LABEL),
                          "--github", DEMO])
    assert code == 0
    assert report["label"] == json.loads((case/GENERATOR.RECEIPT).read_text())["label"]
    assert report["signed_label"]["state"] == "signed" and "format" not in report["signed_label"]
    code, text = _run(["verify", str(case/GENERATOR.RECEIPT), "--signed-label", str(case/GENERATOR.LABEL),
                       "--github", DEMO, "--human"])
    label_line = text.index("Label supplied by the file, not checked")
    assert text.index("Signed label:") > label_line and f"  Signer      {SAN}" in text
    # The signature covers the whole file, so here a change in the label would show.
    shared = json.loads((VECTORS/"display"/"verdict.json").read_text(encoding="utf-8"))
    assert f" {shared['label_signed']}\n" in text[label_line:] and shared["label"] not in text


@needs_extra
@pytest.mark.parametrize("name,code", [("prod-github-builder", 0), ("receipt-reformatted", 2),
                                       ("policy-wrong-identity", 3), ("github-other-workflow", 3),
                                       ("independent-wrong-subject", 4), ("production-on-staging-root", 4),
                                       ("root-without-logs", 5), ("tamper-signature", 2), ("label-too-large", 4)])
def test_verify_signed_label_exit_codes_map_by_meaning(name, code, no_network):
    case = _case(name)
    args = json.loads((case/"args.json").read_text())
    root = [item if not item.startswith("../") and item != "root.json" else str(case/item)
            for item in args["root_argv"]]
    got, report = _json(["verify", str(case/GENERATOR.RECEIPT), "--signed-label", str(case/GENERATOR.LABEL),
                         *args["argv"], *root])
    assert report["code"] == got == code
    if code == 3:
        _, text = _run(["verify", str(case/GENERATOR.RECEIPT), "--signed-label", str(case/GENERATOR.LABEL),
                        *args["argv"], *root, "--human"])
        assert text.rstrip().endswith("Exit 3 because: the signed label's signer is not the one you named.")


@needs_extra
def test_a_claim_mismatch_stays_exit_three_with_a_passing_label(monkeypatch, tmp_path):
    receipt_file = VECTORS/"receipt-file"/"claim-mismatch"/"receipt.tallylock.json"
    assert _json(["verify", str(receipt_file)])[0] == 3
    passing = GENERATOR.run(_case("prod-github-builder"))
    monkeypatch.setattr(label, "verify", lambda *args, **kwargs: dict(passing))
    code, report = _json(["verify", str(receipt_file), "--signed-label", str(_case("prod-github-builder")/"label.sigstore.json"),
                          "--github", DEMO])
    assert code == 3 and report["claim"]["state"] == "mismatch" and report["signed_label"]["state"] == "signed"
    _, text = _run(["verify", str(receipt_file), "--signed-label", str(_case("prod-github-builder")/"label.sigstore.json"),
                    "--github", DEMO, "--human"])
    assert text.rstrip().endswith("Exit 3 because: the claim line does not match this file.")


@needs_extra
def test_a_damaged_timestamp_stays_exit_three_with_a_passing_label(monkeypatch, tmp_path):
    sample = json.loads((VECTORS.parents[1]/"web"/"verify"/"sample.tallylock.json").read_text())
    token = sample["heads"][0]["tsr"][0]
    sample["heads"][0]["tsr"][0] = token[:-12] + ("A" if token[-12] != "A" else "B") + token[-11:]
    receipt_file = tmp_path/"damaged.tallylock.json"
    receipt_file.write_text(json.dumps(sample))
    passing = GENERATOR.run(_case("prod-github-builder"))
    monkeypatch.setattr(label, "verify", lambda *args, **kwargs: dict(passing))
    code, text = _run(["verify", str(receipt_file), "--signed-label", str(_case("prod-github-builder")/"label.sigstore.json"),
                       "--github", DEMO, "--human"])
    assert code == 3 and "timestamp 1 of attempt 1" in text
    assert text.rstrip().endswith("Exit 3 because: a timestamp in this file is damaged or not genuine.")


def test_a_label_next_to_the_receipt_is_named_and_never_checked(tmp_path):
    case = _case("prod-github-builder")
    receipt = tmp_path/"3f2a9c1d.tallylock.json"
    shutil.copyfile(case/GENERATOR.RECEIPT, receipt)
    code, before = _json(["verify", str(receipt)])
    assert "signed_label_file" not in before
    shutil.copyfile(case/GENERATOR.LABEL, tmp_path/"3f2a9c1d.tallylock.label.sigstore.json")
    again, after = _json(["verify", str(receipt)])
    assert again == code and after.pop("signed_label_file") == "3f2a9c1d.tallylock.label.sigstore.json"
    assert after == before
    _, text = _run(["verify", str(receipt), "--human"])
    assert "A signed label sits next to this file and was not checked. Run: `tallylock label verify RECEIPT LABEL " \
           "--identity ... --issuer ...`" in text


def test_policy_options_without_signed_label_are_refused():
    case = _case("prod-github-builder")
    code, report = _json(["verify", str(case/GENERATOR.RECEIPT), "--github", DEMO])
    assert code == 2 and "--signed-label" in report["errors"][0]["message"]


def test_gate_and_check_reports_ignore_labels_next_to_the_files(tmp_path):
    """V-8 and A-S7: byte-identical reports with and without a label next to the files."""
    gate = _load("make_gate_vectors")
    source = VECTORS/"gate"/"pass-equal"
    outputs = []
    for with_label in (False, True):
        case = tmp_path/f"gate-{with_label}"/"pass-equal"
        shutil.copytree(source, case)
        shutil.copytree(VECTORS/"gate"/"roots", case.parent/"roots")
        if with_label:
            for name in ("candidate", "baseline"):
                shutil.copyfile(_case("prod-github-builder")/GENERATOR.LABEL, case/f"{name}.tallylock.label.sigstore.json")
        report, summary = gate.run(case, tmp_path/f"out-{with_label}")
        outputs.append((json.dumps(report, sort_keys=True), summary))
    assert outputs[0] == outputs[1]
    checks = []
    for with_label in (False, True):
        folder = tmp_path/f"check-{with_label}"
        folder.mkdir()
        if with_label:
            shutil.copyfile(_case("prod-github-builder")/GENERATOR.LABEL, folder/"x.tallylock.label.sigstore.json")
        cwd = os.getcwd()
        os.chdir(folder)
        try:
            checks.append(_run(["check", "unscored best of 1 runs", "--json"]))
        finally:
            os.chdir(cwd)
    assert checks[0] == checks[1]


# label sign (Part 2) against a fake signing context.

def _token(claims):
    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    return f"{part({'alg': 'none'})}.{part(claims)}.c2ln"


GITHUB_TOKEN = _token({"iss": label.GITHUB_ISSUER, "sub": "repo:x", "job_workflow_ref": SAN[len("https://github.com/"):]})


class FakeServices(label.Services):
    """Returns a recorded bundle instead of calling Sigstore; records what it was asked."""

    def __init__(self, recording="prod-github-builder", root="production.json", *, ambient=GITHUB_TOKEN,
                 terminal=False, answer=False, fail=None):
        self.recording, self.root, self.ambient, self.is_terminal, self.answer, self.fail = \
            recording, root, ambient, terminal, answer, fail
        self.signed, self.said, self.asked = [], [], []
        self.token_asked = False

    def trust_config(self, staging):
        self.staging = staging
        return "config", (ROOTS/self.root).read_bytes()

    def ambient_token(self):
        self.token_asked = True
        return self.ambient

    def interactive_token(self, staging):
        return None

    def sign(self, config, token, statement):
        if self.fail:
            raise self.fail
        # The statement must be one a reader can check; the recorded bundle stands in for its signature.
        assert label.statement_problem(json.loads(statement)) is None
        self.signed.append((token, statement))
        return (RECORDED/self.recording/"label.sigstore.json").read_bytes()

    def terminal(self):
        return self.is_terminal

    def ask(self, question):
        self.asked.append(question)
        return self.answer

    def say(self, text):
        self.said.append(text)


def _receipt(tmp_path, recording="prod-github-builder"):
    target = tmp_path/"receipt.tallylock.json"
    shutil.copyfile(RECORDED/recording/"receipt.tallylock.json", target)
    return target


@needs_extra
def test_sign_writes_the_label_next_to_the_receipt_and_self_checks(tmp_path, no_network):
    receipt = _receipt(tmp_path)
    fake = FakeServices()
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert report["code"] == 0 and report["state"] == "signed", report
    out = tmp_path/"receipt.tallylock.label.sigstore.json"
    assert report["label_path"] == str(out) and out.read_bytes() == (RECORDED/"prod-github-builder"/"label.sigstore.json").read_bytes()
    assert report["identity"] == SAN and report["issuer"] == label.GITHUB_ISSUER and report["log_index"] == 4493928050
    assert report["signing_root"]["sha256"] == label.bundled_root().sha256 and report["signing_root"]["date"] == "2025-09-23"
    assert report["bundled_root_verifies"] is True and report["bundled_root_problem"] is None
    assert sorted(p.name for p in tmp_path.iterdir()) == ["receipt.tallylock.json", "receipt.tallylock.label.sigstore.json"]
    token, statement = fake.signed[0]
    assert token == GITHUB_TOKEN
    value = json.loads(statement)
    assert statement == label.canonical.dumps(value)
    assert value["subject"] == [{"name": "receipt.tallylock.json",
                                 "digest": {"sha256": hashlib.sha256(receipt.read_bytes()).hexdigest()}}]
    assert value["predicate"]["kind"] == "builder" and value["predicate"]["git_tag"] is None
    assert fake.said[0] == ("Signing writes this identity, the time and the receipt file's SHA-256 to Sigstore's "
                            f"public transparency log, where they stay forever: {SAN}")
    assert set(report) == {"format", "code", "state", "reason", "label_path", "label_sha256", "receipt_sha256",
                           "identity", "issuer", "log_index", "log_id", "time", "git_tag", "staging",
                           "signing_root", "bundled_root_verifies", "bundled_root_problem"}


@needs_extra
def test_sign_never_writes_over_an_existing_label(tmp_path):
    receipt = _receipt(tmp_path)
    (tmp_path/"receipt.tallylock.label.sigstore.json").write_text("mine")
    fake = FakeServices()
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (2, "label_exists") and not fake.signed
    assert (tmp_path/"receipt.tallylock.label.sigstore.json").read_text() == "mine"


@needs_extra
def test_sign_refuses_a_statement_no_reader_could_check_before_any_token(tmp_path):
    receipt = tmp_path/" leading-space.tallylock.json"
    shutil.copyfile(RECORDED/"prod-github-builder"/"receipt.tallylock.json", receipt)
    fake = FakeServices()
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (2, "statement_invalid"), report
    assert "subject[0].name" in report["reason"] and not fake.token_asked and not fake.signed and not fake.said
    assert sorted(p.name for p in tmp_path.iterdir()) == [" leading-space.tallylock.json"]


@needs_extra
def test_sign_refuses_an_output_folder_that_cannot_take_the_label_before_any_token(tmp_path):
    receipt = _receipt(tmp_path)
    fake = FakeServices()
    out = tmp_path/"missing"/"receipt.tallylock.label.sigstore.json"
    report = label.sign(receipt, label.SignOptions(out=out, public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (2, "output_not_writable"), report
    assert not fake.token_asked and not fake.signed and not fake.said
    code, shown = _json(["label", "sign", str(receipt), "--out", str(out), "--public-log-ok"])
    assert (code, shown["state"]) == (2, "output_not_writable")
    # The probe leaves nothing behind in a folder that does take files.
    fake = FakeServices(fail=RuntimeError("stop after the probe"))
    assert label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), fake)["code"] == 5
    assert sorted(p.name for p in tmp_path.iterdir()) == ["receipt.tallylock.json"]


@needs_extra
def test_sign_needs_consent_before_anything_is_sent(tmp_path):
    receipt = _receipt(tmp_path)
    fake = FakeServices()
    report = label.sign(receipt, label.SignOptions(environ={}), fake)
    assert (report["code"], report["state"]) == (2, "public_log_not_confirmed") and not fake.signed
    fake = FakeServices(terminal=True, answer=False)
    report = label.sign(receipt, label.SignOptions(environ={}), fake)
    assert report["state"] == "public_log_not_confirmed" and fake.asked == ["Continue? [y/N] "] and not fake.signed
    fake = FakeServices(terminal=True, answer=True)
    assert label.sign(receipt, label.SignOptions(environ={}), fake)["code"] == 0 and fake.signed


@needs_extra
def test_sign_takes_the_token_from_a_file_then_the_environment_then_the_ci(tmp_path):
    receipt = _receipt(tmp_path)
    email = _token({"iss": "https://oauth2.sigstore.dev/auth", "sub": "x", "email": "someone@example.com"})
    token_file = tmp_path/"token"
    token_file.write_text(email + "\n")
    fake = FakeServices(fail=RuntimeError("stop after the consent line"))
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, token_file=token_file,
                                                   environ={"TALLYLOCK_IDENTITY_TOKEN": GITHUB_TOKEN}), fake)
    assert report["code"] == 5 and fake.said[0].endswith(": someone@example.com")
    fake = FakeServices(fail=RuntimeError("stop"))
    label.sign(receipt, label.SignOptions(public_log_ok=True, environ={"TALLYLOCK_IDENTITY_TOKEN": email}), fake)
    assert fake.said[0].endswith(": someone@example.com")
    fake = FakeServices(ambient=None)
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={"GITHUB_ACTIONS": "true"}), fake)
    assert (report["code"], report["state"]) == (2, "no_identity_token")
    assert "permissions: id-token: write" in report["reason"]


def test_no_token_is_ever_accepted_on_the_command_line():
    parser = cli._parser()
    sign = parser._subparsers._group_actions[0].choices["label"]._subparsers._group_actions[0].choices["sign"]
    flags = {flag for action in sign._actions for flag in action.option_strings}
    assert "--identity-token" not in flags and "--identity-token-file" in flags
    code, report = _json(["label", "sign", "x.tallylock.json", "--identity-token", "abc"])
    assert code == 2


@needs_extra
def test_sign_refuses_broken_and_unsupported_receipts(tmp_path):
    broken = tmp_path/"broken.tallylock.json"
    broken.write_bytes(_load("make_label_vectors")._receipt_byte(
        (RECORDED/"prod-github-builder"/"receipt.tallylock.json").read_bytes()))
    fake = FakeServices()
    report = label.sign(broken, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (2, "receipt_broken") and not fake.signed
    unsupported = VECTORS/"receipt-file"/"unsupported-trace-plan"/"receipt.tallylock.json"
    target = tmp_path/"u.tallylock.json"
    shutil.copyfile(unsupported, target)
    report = label.sign(target, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (4, "receipt_unsupported") and not fake.signed
    assert sorted(p.name for p in tmp_path.iterdir()) == ["broken.tallylock.json", "u.tallylock.json"]


@needs_extra
def test_a_hard_self_check_failure_deletes_the_label(tmp_path, no_network):
    receipt = _receipt(tmp_path)
    fake = FakeServices(root="staging.json")
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), fake)
    assert (report["code"], report["state"]) == (5, "self_check_failed") and "stage 7" in report["reason"]
    assert not (tmp_path/"receipt.tallylock.label.sigstore.json").exists()


@needs_extra
def test_an_outdated_bundled_root_is_a_soft_failure(tmp_path, monkeypatch, no_network):
    receipt = _receipt(tmp_path)
    root = json.loads((ROOTS/"production.json").read_text())
    root["tlogs"] = [item for item in root["tlogs"] if item["baseUrl"] != "https://rekor.sigstore.dev"]
    old = label.Root(json.dumps(root).encode(), "bundled", "bundled with TallyLock test")
    monkeypatch.setattr(label, "bundled_root", lambda: old)
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}), FakeServices())
    assert report["code"] == 0 and report["bundled_root_verifies"] is False
    assert report["bundled_root_problem"]["stage"] == 7 and report["bundled_root_problem"]["state"] == "trust_root_outdated"
    assert report["bundled_root_problem"]["text"] == (
        f"Readers with TallyLock {label.__version__} or older need tallylock label verify --tuf (or --trusted-root) "
        "for this label, until a TallyLock release whose bundled root is dated 2025-09-23 or later.")
    assert (tmp_path/"receipt.tallylock.label.sigstore.json").exists()


@needs_extra
def test_staging_self_checks_against_the_staging_root(tmp_path, no_network):
    receipt = _receipt(tmp_path, "staging-github-builder")
    fake = FakeServices("staging-github-builder", "staging.json")
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, staging=True, environ={}), fake)
    assert report["code"] == 0 and report["staging"] is True and fake.staging is True
    assert report["bundled_root_verifies"] is None


@needs_extra
def test_a_sigstore_failure_is_exit_five_and_writes_nothing(tmp_path):
    receipt = _receipt(tmp_path)
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, environ={}),
                        FakeServices(fail=ConnectionError("Fulcio unreachable")))
    assert (report["code"], report["state"]) == (5, "sigstore_failed")
    assert [p.name for p in tmp_path.iterdir()] == ["receipt.tallylock.json"]


def _fake_git(tmp_path, values):
    """A git on PATH that answers rev-parse from a table; the worker images have no git."""
    folder = tmp_path/"bin"
    folder.mkdir()
    script = folder/"git"
    script.write_text("#!" + sys.executable + "\nimport sys\nvalues = " + repr(values)
                      + "\nvalue = values.get(sys.argv[-1])\nprint(value or '')\nsys.exit(0 if value else 1)\n")
    script.chmod(0o755)
    return str(folder)


@needs_extra
def test_git_tag_peels_in_the_repository_and_must_be_the_plan_head(tmp_path, monkeypatch):
    receipt = _receipt(tmp_path)
    head = label.receipt_facts(receipt.read_bytes())[1]["plan_head"]
    tag_object = "ab" * 20
    path = _fake_git(tmp_path, {"refs/tags/v1": tag_object, "refs/tags/v1^{commit}": head,
                                "refs/tags/old": "cd" * 20, "refs/tags/old^{commit}": "cd" * 20})
    monkeypatch.setenv("PATH", path + os.pathsep + os.environ["PATH"])
    assert label.git_tag_statement("v1", head) == {"ref": "refs/tags/v1", "object": tag_object, "commit": head}
    fake = FakeServices(fail=RuntimeError("stop"))
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, git_tag="old", environ={}), fake)
    assert (report["code"], report["state"]) == (2, "git_tag_not_plan_head") and not fake.said
    fake = FakeServices(fail=RuntimeError("stop"))
    report = label.sign(receipt, label.SignOptions(public_log_ok=True, git_tag_ref="refs/tags/v2",
                                                   git_tag_object=tag_object, environ={}), fake)
    assert report["git_tag"] == {"ref": "refs/tags/v2", "object": tag_object, "commit": head}


def test_git_tag_options_are_exclusive():
    code, report = _json(["label", "sign", "x.tallylock.json", "--git-tag", "v1", "--git-tag-ref", "refs/tags/v1",
                          "--git-tag-object", "ab" * 20])
    assert code == 2
    code, report = _json(["label", "sign", "x.tallylock.json", "--git-tag-ref", "refs/tags/v1"])
    assert code == 2


# D-2: without the sign extra.

BLOCK = """
import importlib.abc, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("sigstore", "sigstore_models", "rekor_types", "cryptography"):
            raise ImportError("blocked: " + name)
        return None
sys.meta_path.insert(0, Block())
"""


def test_without_the_extra_every_other_module_imports_and_label_commands_exit_four(tmp_path):
    case = _case("prod-github-builder")
    script = BLOCK + f"""
import importlib, io, json, pkgutil
from contextlib import redirect_stdout
import tallylock
for module in pkgutil.walk_packages(tallylock.__path__, "tallylock."):
    if module.name != "tallylock.__main__":
        importlib.import_module(module.name)
assert "sigstore" not in sys.modules
from tallylock import cli
out = []
for argv in (["label", "verify", {str(case/GENERATOR.RECEIPT)!r}, {str(case/GENERATOR.LABEL)!r}, "--github", "a/b"],
             ["verify", {str(case/GENERATOR.RECEIPT)!r}, "--signed-label", {str(case/GENERATOR.LABEL)!r}, "--github", "a/b"],
             ["label", "sign", {str(case/GENERATOR.RECEIPT)!r}, "--public-log-ok", "--out", {str(tmp_path/"x.json")!r}]):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = cli.main(argv + ["--json"])
    out.append((code, json.loads(buffer.getvalue())))
print(json.dumps(out))
"""
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=HANG,
                          env={**os.environ, "PYTHONPATH": str(SOURCE)})
    assert done.returncode == 0, done.stderr
    (verify_code, verify), (receipt_code, receipt_report), (sign_code, sign) = json.loads(done.stdout)
    assert (verify_code, verify["state"], verify["reason"]) == (4, "sign_extra_missing", label.EXTRA_MISSING)
    assert receipt_code == 4 and receipt_report["signed_label"]["state"] == "sign_extra_missing"
    assert (sign_code, sign["state"], sign["reason"]) == (4, "sign_extra_missing", label.EXTRA_MISSING)
    assert label.EXTRA_MISSING == "Signed labels need the sign extra: `pipx install 'tallylock[sign]'`."
    assert not (tmp_path/"x.json").exists()


def test_label_module_imports_nothing_from_the_extra_at_import_time():
    script = BLOCK + "import tallylock.label, tallylock.cli, tallylock.render\nprint('ok')\n"
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=HANG,
                          env={**os.environ, "PYTHONPATH": str(SOURCE)})
    assert done.returncode == 0 and done.stdout == "ok\n", done.stderr

