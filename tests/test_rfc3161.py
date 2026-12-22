"""RFC 3161 requests, replies and offline token checks against recorded and synthetic services."""
import hashlib
import importlib.util
import re
from pathlib import Path

import pytest
from Cryptodome.Hash import SHA256
from Cryptodome.PublicKey import ECC, RSA
from Cryptodome.Signature import DSS, pkcs1_15

from tallylock import _http
from tallylock.errors import TallyLockError


FIXTURES = Path(__file__).parent/"fixtures"/"tsa"
DIGEST = hashlib.sha256(b"TallyLock RFC 3161 fixture\n").digest()
NONCES = {"freetsa": 37777802110563428264632080986, "digicert": 37777802110563709739608810917}


def api():
    assert importlib.util.find_spec("tallylock.rfc3161") is not None, "RFC 3161 module missing"
    from tallylock import rfc3161
    return rfc3161


def recorded(name, suffix="tsr"):
    return (FIXTURES/f"{name}.{suffix}").read_bytes()


# A small independent DER writer for the synthetic test service.
def tlv(tag, body):
    if len(body) < 128:
        return bytes([tag, len(body)]) + body
    size = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def seq(*items):
    return tlv(0x30, b"".join(items))


def der_set(*items):
    return tlv(0x31, b"".join(items))


def integer(value):
    if value < 0:
        return tlv(0x02, value.to_bytes((value + 1).bit_length() // 8 + 1, "big", signed=True))
    return tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big", signed=False))


def oid(dotted):
    parts = [int(p) for p in dotted.split(".")]
    body = bytes([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunk = [part & 0x7f]
        part >>= 7
        while part:
            chunk.append(0x80 | (part & 0x7f))
            part >>= 7
        body += bytes(reversed(chunk))
    return tlv(0x06, body)


def octets(data):
    return tlv(0x04, data)


SHA256_ALG = seq(oid("2.16.840.1.101.3.4.2.1"), b"\x05\x00")
SHA384_ALG = seq(oid("2.16.840.1.101.3.4.2.2"), b"\x05\x00")
SHA512_ALG = seq(oid("2.16.840.1.101.3.4.2.3"), b"\x05\x00")
ECDSA_SHA256 = seq(oid("1.2.840.10045.4.3.2"))
ECDSA_SHA384 = seq(oid("1.2.840.10045.4.3.3"))
SHA256_RSA = seq(oid("1.2.840.113549.1.1.11"), b"\x05\x00")
RSA_ENCRYPTION = seq(oid("1.2.840.113549.1.1.1"), b"\x05\x00")
TSTINFO = "1.2.840.113549.1.9.16.1.4"
CONTENT_TYPE, MESSAGE_DIGEST = "1.2.840.113549.1.9.3", "1.2.840.113549.1.9.4"
SIGNING_CERT, SIGNING_CERT_V2 = "1.2.840.113549.1.9.16.2.12", "1.2.840.113549.1.9.16.2.47"
TIME_STAMPING = "1.3.6.1.5.5.7.3.8"


def name(common, *, tag=0x0c, raw=None):
    """A Name with one CN, or with the given RDN elements in raw."""
    if raw is not None:
        return seq(*raw)
    return seq(der_set(seq(oid("2.5.4.3"), tlv(tag, common.encode() if isinstance(common, str) else common))))


def rdn(dotted, value, tag=0x0c):
    return der_set(seq(oid(dotted), tlv(tag, value)))


def extension(dotted, value, critical=False):
    return seq(oid(dotted), b"\x01\x01\xff" if critical else b"", octets(value))


def sign(key, data):
    if isinstance(key, RSA.RsaKey):
        return pkcs1_15.new(key).sign(SHA256.new(data))
    return DSS.new(key, "fips-186-3", encoding="der").sign(SHA256.new(data))


def algorithm_for(key):
    return SHA256_RSA if isinstance(key, RSA.RsaKey) else ECDSA_SHA256


def stamp_time(text):
    """UTCTime for 13 characters (YYMMDDHHMMSSZ), GeneralizedTime otherwise."""
    return tlv(0x17 if len(text) == 13 else 0x18, text.encode())


def spki(public):
    return public.export_key(format="DER")


def certificate(serial, issuer, subject, valid, public, signer, extensions, *, algorithm=None, inner=None,
                key=None, edit=None):
    """A v3 certificate; edit may change the TBS field list before it is signed."""
    algorithm = algorithm or algorithm_for(signer)
    fields = [tlv(0xa0, integer(2)), integer(serial), inner or algorithm, issuer,
              seq(stamp_time(valid[0]), stamp_time(valid[1])), subject,
              key if key is not None else spki(public), tlv(0xa3, seq(*extensions))]
    tbs = seq(*(edit(fields) if edit else fields))
    return seq(tbs, algorithm, tlv(0x03, b"\x00" + sign(signer, tbs)))


CA = extension("2.5.29.19", seq(b"\x01\x01\xff"), critical=True)
STAMPING = extension("2.5.29.37", seq(oid(TIME_STAMPING)), critical=True)


def ess_v2(certificate_der, *, algorithm=None, digest=None, issuer_serial=None, values=1):
    """A signingCertificateV2 attribute naming certificate_der."""
    body = b"" if algorithm is None else algorithm
    if digest is None:
        digest = hashlib.sha256(certificate_der).digest()
    cert_id = seq(body, octets(digest), issuer_serial or b"")
    value = seq(seq(cert_id))
    return seq(oid(SIGNING_CERT_V2), der_set(*([value] * values)))


def ess_v1(certificate_der, *, issuer_serial=None):
    cert_id = seq(octets(hashlib.sha1(certificate_der).digest()), issuer_serial or b"")
    return seq(oid(SIGNING_CERT), der_set(seq(seq(cert_id))))


def issuer_serial(issuer, serial, *, general_names=None, extra=b""):
    names = general_names if general_names is not None else [tlv(0xa4, issuer)]
    return seq(seq(*names), integer(serial), extra)


class Forge:
    """An explicitly synthetic test TSA: a root, optional intermediates and a responder (P-256 unless keys are given)."""

    def __init__(self, *, signer_valid=("210101000000Z", "391231235959Z"), eku=True, label="Synthetic",
                 root_key=None, signer_key=None, intermediates=0, signer_extensions=None, signer_subject=None,
                 root_valid=("200101000000Z", "491231235959Z"), intermediate_extensions=None, ski=None,
                 signer_certificate=None):
        self.root_key = root_key or ECC.generate(curve="P-256")
        self.signer_key = signer_key or ECC.generate(curve="P-256")
        self.root_name, self.signer_name = name(f"{label} Test Root"), signer_subject or name(f"{label} Test TSA")
        self.root = certificate(1, self.root_name, self.root_name, root_valid,
                                self.root_key.public_key(), self.root_key, [CA])
        issuer_name, issuer_key, self.intermediates = self.root_name, self.root_key, []
        for number in range(intermediates):
            key = ECC.generate(curve="P-256")
            subject = name(f"{label} Test CA {number + 1}")
            extensions = intermediate_extensions(number) if intermediate_extensions else [CA]
            self.intermediates.append(certificate(10 + number, issuer_name, subject, root_valid, key.public_key(),
                                                  issuer_key, extensions))
            issuer_name, issuer_key = subject, key
        self.issuer_name, self.issuer_key = issuer_name, issuer_key
        extensions = [extension("2.5.29.19", seq())]
        if eku:
            extensions.append(STAMPING)
        if ski is not None:
            extensions.append(extension("2.5.29.14", octets(ski)))
        if signer_extensions is not None:
            extensions = signer_extensions(extensions)
        self.ski = ski
        self.signer = signer_certificate or certificate(2, issuer_name, self.signer_name, signer_valid,
                                                        self.signer_key.public_key(), issuer_key, extensions)
        self.serial = 100

    def chain(self):
        return (self.signer, *reversed(self.intermediates), self.root)

    def reply(self, digest, *, nonce=None, gen_time="20261107120000Z", status=0, imprint=None,
              break_signature=False, wrong_message_digest=False, wrong_binding=False, certs=None,
              time_tag=0x18, tst=None, attributes=None, signer_info=None, signed_data=None,
              signature_algorithm=None, digest_algorithm=None, signature=None, response=None, content_info=None):
        """A TimeStampResp. tst, attributes, signer_info, signed_data, response and content_info may edit the
        element list of that structure before it is encoded; signature may replace the signature bytes."""
        self.serial += 1
        fields = [integer(1), oid("1.3.6.1.4.1.99999.1"), seq(SHA256_ALG, octets(imprint or digest)),
                  integer(self.serial), tlv(time_tag, gen_time.encode()), integer(nonce) if nonce is not None else b""]
        tst_bytes = seq(*(tst(fields) if tst else fields))
        digest_algorithm = digest_algorithm or SHA256_ALG
        hasher = {SHA256_ALG: hashlib.sha256, SHA384_ALG: hashlib.sha384, SHA512_ALG: hashlib.sha512}.get(
            digest_algorithm, hashlib.sha256)
        content = hasher(b"other" if wrong_message_digest else tst_bytes).digest()
        bound = self.root if wrong_binding else self.signer
        items = [seq(oid(CONTENT_TYPE), der_set(oid(TSTINFO))),
                 seq(oid(MESSAGE_DIGEST), der_set(octets(content))),
                 seq(oid(SIGNING_CERT_V2), der_set(seq(seq(seq(octets(hashlib.sha256(bound).digest()))))))]
        signed = der_set(*(attributes(items) if attributes else items))
        value = sign(self.signer_key, signed)
        if break_signature:
            value = sign(self.signer_key, signed + b"x")
        if signature is not None:
            value = signature(signed) if callable(signature) else signature
        sid = tlv(0x80, self.ski) if self.ski is not None else seq(self.issuer_name, integer(2))
        info = [integer(3 if self.ski is not None else 1), sid, digest_algorithm, b"\xa0" + signed[1:],
                signature_algorithm or algorithm_for(self.signer_key), octets(value)]
        chain = self.chain() if certs is None else certs
        data = [integer(3), der_set(digest_algorithm), seq(oid(TSTINFO), tlv(0xa0, octets(tst_bytes))),
                tlv(0xa0, b"".join(chain)), der_set(seq(*(signer_info(info) if signer_info else info)))]
        outer = [oid("1.2.840.113549.1.7.2"), tlv(0xa0, seq(*(signed_data(data) if signed_data else data)))]
        token = seq(*(content_info(outer) if content_info else outer))
        parts = [seq(integer(status)), token if status in (0, 1) else b""]
        return seq(*(response(parts) if response else parts))

    BAD = {"rejected": {"status": 2}, "digest": {"wrong_message_digest": True}, "binding": {"wrong_binding": True},
           "signature": {"break_signature": True}, "expired": {"gen_time": "20400101000000Z"},
           "unsupported": {"tst": lambda fields: [integer(2), *fields[1:]]}}

    def failing(self, kind, digest, **options):
        """A reply for digest that fails its check with this kind."""
        maker = Forge(label="Unknown") if kind == "untrusted" else self
        data = maker.reply(digest, **self.BAD.get(kind, {}), **options)
        return data[:-1] if kind == "malformed" else data


@pytest.fixture(scope="module")
def forge():
    return Forge()


def test_request_matches_bytes_real_services_accepted():
    rfc3161 = api()
    for service, nonce in NONCES.items():
        assert rfc3161.build_request(DIGEST, nonce) == recorded(service, "tsq")
    assert rfc3161.build_request(b"\x00" * 32, 1).hex() == (
        "303c0201013031300d060960864801650304020105000420" + "00" * 32 + "0201010101ff")
    for bad in (b"\x00" * 31, "00" * 32, None):
        with pytest.raises(TallyLockError):
            rfc3161.build_request(bad, 1)
    with pytest.raises(TallyLockError):
        rfc3161.build_request(DIGEST, 0)


@pytest.mark.parametrize("service, signer, root", [
    ("freetsa", "www.freetsa.org", "a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc"),
    ("digicert", "DigiCert SHA256 RSA4096 Timestamp Responder 2026 1",
     "552f7bdcf1a7af9e6ce672017f4f12abf77240c78e761ac203d1d9d20ac89988"),
])
def test_recorded_replies_verify_offline_against_bundled_roots(service, signer, root):
    rfc3161 = api()
    checked = rfc3161.verify(recorded(service), DIGEST, nonce=NONCES[service])
    assert checked["time"].startswith("2026-11-07T21:32:1") and checked["time"].endswith("Z")
    assert checked["tsa"] == signer
    assert checked["root_sha256"] == root
    assert checked["hash"] == "sha256"
    assert rfc3161.verify(recorded(service), DIGEST) == checked


def test_bundled_roots_match_their_recorded_digests():
    rfc3161 = api()
    readme = (Path(rfc3161.__file__).parent/"data"/"tsa"/"README.md").read_text()
    rows = re.findall(r"^\| ([a-z0-9.-]+\.(?:pem|crt)) \| (https://\S+) \| ([0-9a-f]{64}) \| ([0-9a-f]{64}) \|",
                      readme, re.M)
    assert len(rows) == 2
    for filename, url, file_sha, cert_sha in rows:
        data = (Path(rfc3161.__file__).parent/"data"/"tsa"/filename).read_bytes()
        assert hashlib.sha256(data).hexdigest() == file_sha
    roots = rfc3161.trusted_roots()
    assert sorted(hashlib.sha256(r).hexdigest() for r in roots) == sorted(row[3] for row in rows)


def test_wrong_imprint_and_wrong_nonce_are_named():
    rfc3161 = api()
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(recorded("digicert"), hashlib.sha256(b"other").digest())
    assert error.value.kind == "imprint"
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(recorded("freetsa"), DIGEST, nonce=NONCES["digicert"])
    assert error.value.kind == "nonce"


def flip(data, index):
    return data[:index] + bytes([data[index] ^ 1]) + data[index + 1:]


@pytest.mark.parametrize("service", ["freetsa", "digicert"])
def test_altered_real_replies_fail(service):
    rfc3161 = api()
    data = recorded(service)
    # The signer's signature is the final element of each recorded reply.
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(flip(data, len(data) - 1), DIGEST)
    assert error.value.kind == "signature"
    stamp = re.search(rb"\x18\x0f(20261107[0-9]{6}Z)", data).start(1)
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(flip(data, stamp + 13), DIGEST)
    assert error.value.kind == "digest"
    for broken in (data[:-1], data + b"\x00", b"", b"\x30\x80" + data[2:]):
        with pytest.raises(rfc3161.TSAError) as error:
            rfc3161.verify(broken, DIGEST)
        assert error.value.kind == "malformed"


def test_untrusted_chains_are_rejected():
    rfc3161 = api()
    freetsa_root = next(r for r in rfc3161.trusted_roots()
                        if hashlib.sha256(r).hexdigest().startswith("a6379e7c"))
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(recorded("digicert"), DIGEST, roots=[freetsa_root])
    assert error.value.kind == "untrusted"
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(recorded("freetsa"), DIGEST, roots=[])
    assert error.value.kind == "untrusted"


def test_synthetic_p256_service_verifies_only_with_its_own_root(forge):
    rfc3161 = api()
    data = forge.reply(DIGEST, nonce=7)
    checked = rfc3161.verify(data, DIGEST, nonce=7, roots=[forge.root])
    assert checked["tsa"] == "Synthetic Test TSA" and checked["time"] == "2026-11-07T12:00:00Z"
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(data, DIGEST)
    assert error.value.kind == "untrusted"
    other = Forge(label="Other")
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(data, DIGEST, roots=[other.root])
    assert error.value.kind == "untrusted"


@pytest.mark.parametrize("options, kind", [
    ({"break_signature": True}, "signature"),
    ({"wrong_message_digest": True}, "digest"),
    ({"wrong_binding": True}, "binding"),
    ({"imprint": b"\x11" * 32}, "imprint"),
    ({"status": 2}, "rejected"),
    ({"gen_time": "20450101000000Z"}, "expired"),
    ({"certs": ()}, "untrusted"),
])
def test_synthetic_failures_are_named(forge, options, kind):
    rfc3161 = api()
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(forge.reply(DIGEST, **options), DIGEST, roots=[forge.root])
    assert error.value.kind == kind


def test_expired_signer_and_missing_time_stamping_usage():
    rfc3161 = api()
    expired = Forge(signer_valid=("210101000000Z", "250101000000Z"))
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(expired.reply(DIGEST), DIGEST, roots=[expired.root])
    assert error.value.kind == "expired"
    assert rfc3161.verify(expired.reply(DIGEST, gen_time="20240601000000Z"), DIGEST, roots=[expired.root])
    unusable = Forge(eku=False)
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(unusable.reply(DIGEST), DIGEST, roots=[unusable.root])
    assert error.value.kind == "untrusted"


def test_request_uses_injected_post_and_checks_the_reply():
    rfc3161 = api()
    calls = []
    def post(url, body, **kwargs):
        calls.append((url, body))
        return recorded("digicert")
    data, checked = rfc3161.request("http://timestamp.digicert.com", DIGEST, post=post, nonce=NONCES["digicert"])
    assert data == recorded("digicert") and checked["tsa"].startswith("DigiCert")
    assert calls == [("http://timestamp.digicert.com", recorded("digicert", "tsq"))]
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.request("http://timestamp.digicert.com", DIGEST, post=post, nonce=12345)
    assert error.value.kind == "nonce"
    random_nonces = set()
    def capture(url, body, **kwargs):
        random_nonces.add(body)
        return recorded("digicert")
    for _ in range(2):
        with pytest.raises(rfc3161.TSAError):
            rfc3161.request("http://timestamp.digicert.com", DIGEST, post=capture)
    assert len(random_nonces) == 2


def fake_http(monkeypatch, responses):
    calls, sleeps = [], []
    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
    monkeypatch.setattr(_http, "request", request)
    monkeypatch.setattr(api().time, "sleep", sleeps.append)
    return calls, sleeps


def test_default_post_headers_bounds_and_retry_after(monkeypatch):
    rfc3161 = api()
    calls, sleeps = fake_http(monkeypatch, [_http.Response(429, b"", "3"), _http.Response(200, recorded("freetsa"), None)])
    data, checked = rfc3161.request("https://freetsa.org/tsr", DIGEST, nonce=NONCES["freetsa"])
    assert checked["tsa"] == "www.freetsa.org" and len(calls) == 2
    method, url, options = calls[0]
    assert method == "POST" and url == "https://freetsa.org/tsr"
    assert options["body"] == recorded("freetsa", "tsq")
    assert options["headers"]["Content-Type"] == "application/timestamp-query"
    assert options["response_limit"] == rfc3161.TOKEN_LIMIT
    assert 3 <= sleeps[0] <= 4
    calls, sleeps = fake_http(monkeypatch, [_http.NetworkError(), _http.Response(503, b"", None), _http.Response(500, b"", None)])
    with pytest.raises(TallyLockError) as error:
        rfc3161.request("https://freetsa.org/tsr", DIGEST)
    assert error.value.code == 5 and len(calls) == 3 and sleeps == [1, 2]
    calls, _ = fake_http(monkeypatch, [_http.Response(400, b"", None)])
    with pytest.raises(TallyLockError) as error:
        rfc3161.request("https://freetsa.org/tsr", DIGEST)
    assert error.value.code == 5 and len(calls) == 1
    calls, _ = fake_http(monkeypatch, [_http.Response(429, b"", "86400")])
    with pytest.raises(TallyLockError) as error:
        rfc3161.request("https://freetsa.org/tsr", DIGEST)
    assert error.value.code == 5 and len(calls) == 1


def test_oversized_and_rejected_replies():
    rfc3161 = api()
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(b"\x30\x84" + (rfc3161.TOKEN_LIMIT).to_bytes(4, "big") + b"\x00" * rfc3161.TOKEN_LIMIT, DIGEST)
    assert error.value.kind == "malformed"
    refused = seq(seq(integer(2), seq(tlv(0x0c, b"bad request"))))
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(refused, DIGEST)
    assert error.value.kind == "rejected"


# 1B parsing and chain rules (r2 resolutions 1, 2, 3, 6, 7, 10 and 11).

def failure_kind(data, roots, digest=DIGEST):
    rfc3161 = api()
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(data, digest, roots=roots)
    return error.value.kind


def with_signer(forge, **options):
    """Re-issue the forge's signer certificate with certificate() options, signed by the same issuer."""
    extensions = [extension("2.5.29.19", seq()), STAMPING]
    forge.signer = certificate(2, forge.issuer_name, options.pop("subject", forge.signer_name),
                               options.pop("valid", ("210101000000Z", "391231235959Z")),
                               forge.signer_key.public_key(), forge.issuer_key,
                               options.pop("extensions", extensions), **options)
    return forge


def test_certificate_extensions_must_be_der(forge):
    critical_01 = with_signer(Forge(), extensions=[extension("2.5.29.19", seq()),
                                                    seq(oid("2.5.29.37"), b"\x01\x01\x01", octets(seq(oid(TIME_STAMPING))))])
    assert failure_kind(critical_01.reply(DIGEST), [critical_01.root]) == "malformed"
    four = with_signer(Forge(), extensions=[extension("2.5.29.19", seq()), STAMPING,
                                            seq(oid("2.5.29.32"), b"\x01\x01\xff", octets(b""), octets(b""))])
    assert failure_kind(four.reply(DIGEST), [four.root]) == "malformed"
    assert api().verify(forge.reply(DIGEST), DIGEST, roots=[forge.root])["tsa"] == "Synthetic Test TSA"


@pytest.mark.parametrize("edit", [
    lambda fields: fields[1:],                                                   # no version element
    lambda fields: [tlv(0xa0, integer(0)), *fields[1:]],                         # version 1
    lambda fields: [fields[0], fields[1], ECDSA_SHA384, *fields[3:]],            # inner algorithm differs
    lambda fields: [*fields[:3], tlv(0x31, fields[3][2:]), *fields[4:]],         # issuer is not a SEQUENCE
    lambda fields: [*fields[:6], octets(fields[6]), *fields[7:]],                # SPKI is not a SEQUENCE
])
def test_certificate_version_names_and_algorithms_are_checked(edit):
    forged = with_signer(Forge(), edit=edit)
    assert failure_kind(forged.reply(DIGEST), [forged.root]) == "malformed"


def test_times_must_be_der_and_gen_time_generalized():
    rfc3161 = api()
    forge = Forge()
    assert rfc3161.verify(forge.reply(DIGEST, gen_time="20261107120018.5Z"), DIGEST,
                          roots=[forge.root])["time"] == "2026-11-07T12:00:18.5Z"
    for gen_time in ("20261107120018.50Z", "20261107120018.0Z", "20261107120060Z"):
        assert failure_kind(forge.reply(DIGEST, gen_time=gen_time), [forge.root]) == "malformed"
    assert failure_kind(forge.reply(DIGEST, gen_time="261107120000Z", time_tag=0x17), [forge.root]) == "malformed"
    early = with_signer(Forge(), valid=("20210101000000Z", "391231235959Z"))   # GeneralizedTime before 2050
    assert failure_kind(early.reply(DIGEST), [early.root]) == "malformed"
    late = with_signer(Forge(), valid=("210101000000Z", "20500101000000Z"))
    assert rfc3161.verify(late.reply(DIGEST), DIGEST, roots=[late.root])
    fraction = with_signer(Forge(), valid=("210101000000Z", "20500101000000.5Z"))
    assert failure_kind(fraction.reply(DIGEST), [fraction.root]) == "malformed"


@pytest.mark.parametrize("subject, expected", [
    (name("", raw=[rdn("2.5.4.10", b"No CN Org")]), "an unnamed signer"),
    (name("", raw=[rdn("2.5.4.3", b"")]), "an unnamed signer"),
    (name("", raw=[rdn("2.5.4.3", b"First"), rdn("2.5.4.3", b"Second")]), "First"),
    (name("", raw=[rdn("2.5.4.3", "Zoë".encode("utf-16-be"), 0x1e)]), "Zoë"),
    (name("", raw=[rdn("2.5.4.3", b"Plain", 0x13)]), "Plain"),
    (name("", raw=[rdn("2.5.4.3", b"a\\b\xff", 0x14)]), "a\\x5cb\\xff"),
    (name("", raw=[rdn("2.5.4.3", b"bad \xff utf8")]), "bad � utf8"),
])
def test_signer_names_decode_by_string_type(subject, expected):
    forge = with_signer(Forge(), subject=subject)
    assert api().verify(forge.reply(DIGEST), DIGEST, roots=[forge.root])["tsa"] == expected


def test_signed_data_version_digest_list_and_signature_hash():
    forge = Forge()
    version = forge.reply(DIGEST, signed_data=lambda items: [integer(2), *items[1:]])
    assert failure_kind(version, [forge.root]) == "unsupported"
    unlisted = forge.reply(DIGEST, signed_data=lambda items: [items[0], der_set(SHA384_ALG), *items[2:]])
    assert failure_kind(unlisted, [forge.root]) == "malformed"
    sha384 = forge.reply(DIGEST, signature_algorithm=ECDSA_SHA384)
    assert failure_kind(sha384, [forge.root]) == "unsupported"


def test_pool_holds_at_most_thirty_two_certificates():
    rfc3161 = api()
    forge = Forge()
    extra = certificate(50, forge.root_name, name("Spare"), ("210101000000Z", "391231235959Z"),
                        ECC.generate(curve="P-256").public_key(), forge.root_key, [CA])
    full = forge.reply(DIGEST, certs=(forge.signer, *[extra] * 30, forge.root))
    assert rfc3161.verify(full, DIGEST, roots=[forge.root])
    assert failure_kind(forge.reply(DIGEST, certs=(forge.signer, *[extra] * 31, forge.root)), [forge.root]) == "malformed"


def test_earliest_token_time_compares_parsed_times():
    from tallylock import receipt
    forge = Forge()
    tokens = [forge.reply(DIGEST, gen_time="20261107120018.5Z"), forge.reply(DIGEST, gen_time="20261107120018Z")]
    row = receipt._time_row([{"seq": 1, "digest": DIGEST.hex(), "tsr": tokens, "ots": None}], 1, [forge.root])
    assert row["state"] == "checked" and "signed at 2026-11-07T12:00:18Z by" in row["text"]


# 1B keys and signatures (r2 resolutions 4 and 5): SubjectPublicKeyInfo only, RSA ranges, DigestInfo with NULL.

P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


@pytest.fixture(scope="module")
def rsa_key():
    return RSA.generate(2048)


def rsa_spki(n, e):
    return seq(RSA_ENCRYPTION, tlv(0x03, b"\x00" + seq(integer(n), integer(e))))


def keyed(key_der=None, **options):
    forge = Forge(**options)
    return with_signer(forge, key=key_der) if key_der is not None else forge


def test_rsa_signers_verify_with_either_algorithm_form(rsa_key):
    rfc3161 = api()
    forge = Forge(signer_key=rsa_key)
    assert rfc3161.verify(forge.reply(DIGEST), DIGEST, roots=[forge.root])["tsa"] == "Synthetic Test TSA"
    assert rfc3161.verify(forge.reply(DIGEST, signature_algorithm=RSA_ENCRYPTION), DIGEST, roots=[forge.root])


@pytest.mark.parametrize("n_bits, e, kind", [
    (1024, 65537, "unsupported"), (2048, 65536, "unsupported"), (2048, (1 << 17) + 1, "unsupported"),
    (4097, 65537, "unsupported"), (6144, 65537, "unsupported"), (8192, 65537, "unsupported"),
    (2048, 1, "unsupported"), (2048, (1 << 17) - 1, "signature"), (4096, 65537, "signature"),
])
def test_rsa_key_ranges_are_checked_before_the_signature(n_bits, e, kind):
    n = (1 << (n_bits - 1)) | 1
    forge = keyed(rsa_spki(n, e))
    assert failure_kind(forge.reply(DIGEST, signature_algorithm=SHA256_RSA), [forge.root]) == kind


@pytest.mark.parametrize("parameters, kind", [
    ((), "unsupported"), ((b"\x05\x00", b"\x05\x00"), "unsupported"), ((b"\x04\x00",), "unsupported"),
    ((b"\x05\x00",), None),
])
def test_rsa_keys_need_exactly_null_parameters(rsa_key, parameters, kind):
    spki = seq(seq(oid("1.2.840.113549.1.1.1"), *parameters),
               tlv(0x03, b"\x00" + seq(integer(rsa_key.n), integer(rsa_key.e))))
    forge = with_signer(Forge(signer_key=rsa_key), key=spki)
    reply = forge.reply(DIGEST, signature_algorithm=SHA256_RSA)
    if kind is None:
        assert api().verify(reply, DIGEST, roots=[forge.root])["tsa"] == "Synthetic Test TSA"
    else:
        assert failure_kind(reply, [forge.root]) == kind


def test_rsa_digest_info_without_null_is_refused(rsa_key):
    forge = Forge(signer_key=rsa_key)

    def no_null(signed):
        info = bytes.fromhex("302f300b06096086480165030402010420") + hashlib.sha256(signed).digest()
        size = rsa_key.size_in_bytes()
        encoded = b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info
        return pow(int.from_bytes(encoded, "big"), rsa_key.d, rsa_key.n).to_bytes(size, "big")
    assert failure_kind(forge.reply(DIGEST, signature=no_null), [forge.root]) == "signature"


def test_ec_keys_curves_and_signature_encodings():
    rfc3161 = api()
    forge = Forge()
    point = forge.signer_key.public_key().pointQ
    compressed = seq(seq(oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7")),
                     tlv(0x03, b"\x00" + bytes([2 + int(point.y) % 2]) + int(point.x).to_bytes(32, "big")))
    assert failure_kind(keyed(compressed).reply(DIGEST), [forge.root]) == "signature"
    assert failure_kind(keyed(Forge().root).reply(DIGEST), [forge.root]) == "signature"   # a certificate as the key
    p521 = Forge(signer_key=ECC.generate(curve="P-521"))
    assert failure_kind(p521.reply(DIGEST), [p521.root]) == "unsupported"
    r_of = lambda value: rfc3161._items(rfc3161._one(value, 0x30))[0][1]
    s_of = lambda value: rfc3161._items(rfc3161._one(value, 0x30))[1][1]
    for build in (lambda r, s: seq(integer(0), tlv(0x02, s)), lambda r, s: seq(integer(P256_ORDER), tlv(0x02, s)),
                  lambda r, s: seq(tlv(0x02, b"\x00" + r), tlv(0x02, s))):
        def edit(signed, build=build):
            value = sign(forge.signer_key, signed)
            return build(r_of(value), s_of(value))
        assert failure_kind(forge.reply(DIGEST, signature=edit), [forge.root]) == "signature"


def test_unknown_and_parameterized_signature_algorithms_are_unsupported():
    forge = Forge()
    pss = seq(oid("1.2.840.113549.1.1.10"), seq())
    assert failure_kind(forge.reply(DIGEST, signature_algorithm=pss), [forge.root]) == "unsupported"
    assert failure_kind(forge.reply(DIGEST, signature_algorithm=seq(oid("1.2.3.4"))), [forge.root]) == "unsupported"


def test_largest_allowed_rsa_key_verifies():
    key = RSA.import_key((FIXTURES/"keys"/"rsa4096-e131071.pem").read_bytes())
    assert key.size_in_bits() == 4096 and key.e == (1 << 17) - 1
    forge = Forge(signer_key=key)
    assert api().verify(forge.reply(DIGEST), DIGEST, roots=[forge.root])["tsa"] == "Synthetic Test TSA"


# 1B binding (r2 resolution 8): one attribute value, IssuerSerial checked when present.

def bound(forge, value):
    """Replace the signingCertificateV2 attribute of the default reply with value."""
    return lambda items: [items[0], items[1], value]


def test_issuer_serial_must_name_the_signer():
    rfc3161 = api()
    forge = Forge()
    good = ess_v2(forge.signer, issuer_serial=issuer_serial(forge.issuer_name, 2))
    assert rfc3161.verify(forge.reply(DIGEST, attributes=bound(forge, good)), DIGEST, roots=[forge.root])
    cases = [
        (issuer_serial(forge.issuer_name, 3), "binding"),
        (issuer_serial(name("Someone Else"), 2), "binding"),
        (issuer_serial(forge.issuer_name, 2, general_names=[tlv(0xa4, forge.issuer_name)] * 2), "malformed"),
        (issuer_serial(forge.issuer_name, 2, general_names=[tlv(0x86, b"https://example.test")]), "malformed"),
        (issuer_serial(forge.issuer_name, 2, extra=tlv(0x03, b"\x00\x01")), "malformed"),
        (seq(seq(tlv(0xa4, forge.issuer_name)), octets(b"\x02")), "malformed"),
    ]
    for value, kind in cases:
        attribute = ess_v2(forge.signer, issuer_serial=value)
        assert failure_kind(forge.reply(DIGEST, attributes=bound(forge, attribute)), [forge.root]) == kind
    extra = seq(oid(SIGNING_CERT_V2), der_set(seq(seq(seq(octets(hashlib.sha256(forge.signer).digest()),
                                                          seq(seq(tlv(0xa4, forge.issuer_name)), integer(2)),
                                                          octets(b"x"))))))
    assert failure_kind(forge.reply(DIGEST, attributes=bound(forge, extra)), [forge.root]) == "malformed"


def test_binding_attribute_shapes():
    rfc3161 = api()
    forge = Forge()
    two = ess_v2(forge.signer, values=2)
    assert failure_kind(forge.reply(DIGEST, attributes=bound(forge, two)), [forge.root]) == "malformed"
    unknown = ess_v2(forge.signer, algorithm=seq(oid("1.2.3.4"), b"\x05\x00"))
    assert failure_kind(forge.reply(DIGEST, attributes=bound(forge, unknown)), [forge.root]) == "unsupported"
    sha384 = ess_v2(forge.signer, algorithm=SHA384_ALG, digest=hashlib.sha384(forge.signer).digest())
    assert rfc3161.verify(forge.reply(DIGEST, attributes=bound(forge, sha384)), DIGEST, roots=[forge.root])
    v1 = lambda items: [items[0], items[1], ess_v1(forge.signer)]
    assert rfc3161.verify(forge.reply(DIGEST, attributes=v1), DIGEST, roots=[forge.root])
    v1_wrong_v2_right = lambda items: [*items, ess_v1(forge.root)]
    assert rfc3161.verify(forge.reply(DIGEST, attributes=v1_wrong_v2_right), DIGEST, roots=[forge.root])
    none = lambda items: items[:2]
    assert failure_kind(forge.reply(DIGEST, attributes=none), [forge.root]) == "binding"
    v1_serial = lambda items: [items[0], items[1], ess_v1(forge.signer, issuer_serial=issuer_serial(forge.issuer_name, 9))]
    assert failure_kind(forge.reply(DIGEST, attributes=v1_serial), [forge.root]) == "binding"


# 1B signature budget per file (2.8a).

def test_signature_budget_counts_checks_and_memoizes_repeats():
    rfc3161 = api()
    forge = Forge()
    budget = rfc3161.SignatureBudget(limit=3)
    rfc3161.verify(forge.reply(DIGEST), DIGEST, roots=[forge.root], budget=budget)
    assert budget.used == 2                      # step 28 and the root's signature on the signer
    rfc3161.verify(forge.reply(DIGEST), DIGEST, roots=[forge.root], budget=budget)
    assert budget.used == 3                      # the chain step is memoized; only step 28 counts
    with pytest.raises(rfc3161.SignatureBudgetExceeded):
        rfc3161.verify(forge.reply(DIGEST), DIGEST, roots=[forge.root], budget=budget)
    assert budget.used == 3


def test_signature_budget_counts_failed_and_unsupported_calls_but_not_refused_algorithms():
    rfc3161 = api()
    forge = Forge()
    budget = rfc3161.SignatureBudget()
    with pytest.raises(rfc3161.TSAError):
        rfc3161.verify(forge.reply(DIGEST, signature_algorithm=seq(oid("1.2.3.4"))), DIGEST, roots=[forge.root],
                       budget=budget)
    assert budget.used == 1                      # S1 refuses inside check_signature: counted
    plain = with_signer(Forge(), algorithm=seq(oid("1.2.840.10045.4.3.2"), oid("1.2.3")))
    budget = rfc3161.SignatureBudget()
    with pytest.raises(rfc3161.TSAError) as error:
        rfc3161.verify(plain.reply(DIGEST), DIGEST, roots=[plain.root], budget=budget)
    # R8 refuses the child's algorithm before check_signature: not counted, and the token is unsupported
    assert error.value.kind == "unsupported" and budget.used == 1


def test_sid_serial_is_read_before_any_certificate_is_compared():
    """Spec 1B 2.6 step 24: a sid whose serial is not a DER INTEGER is malformed even when no issuer matches."""
    forge = Forge()
    bad_serial = forge.reply(DIGEST, signer_info=lambda info: [info[0], seq(name("Nobody"), b"\x02\x02\x00\x01"), *info[2:]])
    assert failure_kind(bad_serial, [forge.root]) == "malformed"
    unknown = forge.reply(DIGEST, signer_info=lambda info: [info[0], seq(name("Nobody"), integer(2)), *info[2:]])
    assert failure_kind(unknown, [forge.root]) == "untrusted"
