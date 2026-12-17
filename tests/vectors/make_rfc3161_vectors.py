"""Write the RFC 3161 token conformance vectors (spec 1B, 8.2) with fixed keys and no network.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_rfc3161_vectors.py
Each case gets reply.tsr, digest.hex, an optional roots/ folder and expected.json; see rfc3161/README.md.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from Cryptodome.Hash import SHA256  # noqa: E402
from Cryptodome.PublicKey import ECC, RSA  # noqa: E402
from Cryptodome.Signature import DSS, pkcs1_15  # noqa: E402

from tallylock import rfc3161  # noqa: E402
import test_rfc3161 as forge_module  # noqa: E402
from test_rfc3161 import (  # noqa: E402
    CA, ECDSA_SHA256, ECDSA_SHA384, RSA_ENCRYPTION, SHA256_RSA, SHA384_ALG, STAMPING, SIGNING_CERT_V2, TIME_STAMPING,
    certificate, der_set, ess_v2, extension, integer, issuer_serial, name, octets, oid, rdn, seq, tlv,
)


OUT = HERE/"rfc3161"
FIXTURES = HERE.parent/"fixtures"/"tsa"
DIGEST = hashlib.sha256(b"TallyLock RFC 3161 fixture\n").digest()
KEYS = FIXTURES/"keys"
_ORDERS = {"P-256": 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551,
           "P-384": int("FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFC7634D81F4372DDF581A0DB248B0A77AECEC196ACCC52973", 16),
           "P-521": (1 << 521) - 0x5AE79787C40D069948033FEB708F65A2FC44A36477663B851449048E16EC79BF7}


def ec_key(label: str, curve: str = "P-256"):
    """A fixed EC key derived from a label, so every byte repeats."""
    secret = 1 + int(hashlib.sha256(f"tallylock rfc3161 vectors {label}".encode()).hexdigest(), 16) % (_ORDERS[curve] - 1)
    return ECC.construct(curve=curve, d=secret)


def rsa_key(name_: str):
    return RSA.import_key((KEYS/f"{name_}.pem").read_bytes())


@contextmanager
def fixed(label: str):
    """Forge keys from the case label and RFC 6979 ECDSA signatures; RSA PKCS#1 v1.5 is deterministic already."""
    counter = iter(range(1000))
    saved = forge_module.ECC, forge_module.sign
    forge_module.ECC = type("FixedKeys", (), {
        "generate": staticmethod(lambda curve: ec_key(f"{label} {next(counter)}", curve))})

    def sign(key, data):
        if isinstance(key, RSA.RsaKey):
            return pkcs1_15.new(key).sign(SHA256.new(data))
        return DSS.new(key, "deterministic-rfc6979", encoding="der").sign(SHA256.new(data))
    forge_module.sign = sign
    try:
        yield
    finally:
        forge_module.ECC, forge_module.sign = saved


def real(service: str) -> bytes:
    return (FIXTURES/f"{service}.tsr").read_bytes()


def flip(data: bytes, index: int) -> bytes:
    return data[:index] + bytes([data[index] ^ 1]) + data[index + 1:]


def read(data: bytes):
    """(tag, content) of one whole DER element."""
    tag, content, _, _ = rfc3161._read(data)
    return tag, content


def items(content: bytes) -> list[bytes]:
    return [whole for _, _, whole in rfc3161._items(content)]


def edit_path(data: bytes, path: list[int], fn) -> bytes:
    """Re-encode data with the element at path (item indexes, one level per entry) replaced by fn(element).

    A context tag [0] EXPLICIT is one level: its single inner element is item 0."""
    if not path:
        return fn(data)
    tag, content = read(data)
    children = items(content)
    children[path[0]] = edit_path(children[path[0]], path[1:], fn)
    return tlv(tag, b"".join(children))


# Paths inside a TimeStampResp: response[1] ContentInfo, [1] the [0] wrapper, [0] SignedData.
SIGNED_DATA = [1, 1, 0]
SIGNER_INFO = [*SIGNED_DATA, -1, 0]


def signed_attrs_edit(fn):
    """Edit the signedAttrs [0] of the SignerInfo: fn takes and returns the list of attribute elements."""
    def edit(signer_info):
        tag, content = read(signer_info)
        parts = items(content)
        attr_tag, attr_content = read(parts[3])
        parts[3] = tlv(attr_tag, b"".join(fn(items(attr_content))))
        return tlv(tag, b"".join(parts))
    return edit


def attribute_oid(element: bytes) -> str:
    return rfc3161._oid(rfc3161._expect(rfc3161._items(read(element)[1])[0], 0x06))


def forge(**options):
    return forge_module.Forge(label="Vector", **options)


def rsa_spki(n: int, e: int) -> bytes:
    return seq(RSA_ENCRYPTION, tlv(0x03, b"\x00" + seq(integer(n), integer(e))))


def resigned(f, **certificate_options):
    """Re-issue a forge's signer certificate with certificate() options, signed by the same issuer."""
    extensions = certificate_options.pop("extensions", [extension("2.5.29.19", seq()), STAMPING])
    f.signer = certificate(2, f.issuer_name, certificate_options.pop("subject", f.signer_name),
                           certificate_options.pop("valid", ("210101000000Z", "391231235959Z")),
                           f.signer_key.public_key(), f.issuer_key, extensions, **certificate_options)
    return f


def der_of(element_list):
    return b"".join(element_list)


def cases():
    """Yield (name, reply bytes, digest, roots or None, intended kind or None) for every 8.2 case."""
    freetsa, digicert = real("freetsa"), real("digicert")
    freetsa_root = next(r for r in rfc3161.trusted_roots() if hashlib.sha256(r).hexdigest().startswith("a6379e7c"))

    # Positive.
    yield "freetsa-real", freetsa, DIGEST, None, None
    yield "digicert-real-ess-v1-and-v2-v2-wins", digicert, DIGEST, None, None

    def synthetic(label, make, kind=None, digest=DIGEST):
        with fixed(label):
            reply, roots = make()
        return label, reply, digest, roots, kind

    def plain(**reply_options):
        def make():
            f = forge()
            return f.reply(DIGEST, **reply_options), [f.root]
        return make

    def built(setup, **reply_options):
        def make():
            f = setup()
            return f.reply(DIGEST, **reply_options), [f.root]
        return make

    yield synthetic("synthetic-p256", plain())
    yield synthetic("synthetic-rsa2048", built(lambda: forge(signer_key=rsa_key("rsa2048-a"))))
    yield synthetic("synthetic-rsa-encryption-with-sha256", built(lambda: forge(signer_key=rsa_key("rsa2048-a")),
                                                                  signature_algorithm=RSA_ENCRYPTION))
    yield synthetic("synthetic-ski-signer", built(lambda: forge(ski=b"\x01\x02\x03\x04\x05")))
    yield synthetic("synthetic-fraction", plain(gen_time="20261107120018.5Z"))
    yield synthetic("synthetic-seven-intermediates", built(lambda: forge(intermediates=7)))

    def issuer_serial_case(serial=2, **options):
        def make():
            f = forge()
            value = issuer_serial(options.pop("issuer", f.issuer_name), serial, **options)
            attribute = ess_v2(f.signer, issuer_serial=value)
            return f.reply(DIGEST, attributes=lambda found: [found[0], found[1], attribute]), [f.root]
        return make

    yield synthetic("synthetic-issuer-serial", issuer_serial_case())

    def pool(count):
        def make():
            f = forge()
            spare = certificate(50, f.root_name, name("Spare CA"), ("210101000000Z", "391231235959Z"),
                                ec_key("spare").public_key(), f.root_key, [CA])
            return f.reply(DIGEST, certs=(f.signer, *[spare] * (count - 2), f.root)), [f.root]
        return make

    yield synthetic("synthetic-pool-32", pool(32))
    yield synthetic("rsa-largest-allowed-key", built(lambda: forge(signer_key=rsa_key("rsa8192-e131071"))))

    # DER, from the real FreeTSA reply.
    _, outer = read(freetsa)
    yield "der-high-tag-form", b"\x3f" + freetsa[1:], DIGEST, None, "malformed"
    header = len(freetsa) - len(outer)
    yield "der-indefinite-length", b"\x30\x80" + freetsa[header:], DIGEST, None, "malformed"
    status, rest = items(outer)[0], b"".join(items(outer)[1:])
    long_status = b"\x30\x81" + bytes([len(read(status)[1])]) + read(status)[1]
    yield "der-long-form-for-short-length", tlv(0x30, long_status + rest), DIGEST, None, "malformed"
    yield ("der-length-leading-zero", b"\x30\x83\x00" + len(outer).to_bytes(2, "big") + outer, DIGEST, None,
           "malformed")
    yield "der-five-length-bytes", b"\x30\x85" + len(outer).to_bytes(5, "big") + outer, DIGEST, None, "malformed"
    yield "der-length-past-end", b"\x30\x82" + (len(outer) + 1).to_bytes(2, "big") + outer, DIGEST, None, "malformed"
    yield "der-one-trailing-byte", freetsa + b"\x00", DIGEST, None, "malformed"
    yield "der-truncated-by-one", freetsa[:-1], DIGEST, None, "malformed"
    yield "der-empty", b"", DIGEST, None, "malformed"
    over = b"\x30\x83" + (rfc3161.TOKEN_LIMIT - 4).to_bytes(3, "big") + b"\x00" * (rfc3161.TOKEN_LIMIT - 4)
    yield "der-over-128-kib", over, DIGEST, None, "malformed"

    # Integers and OIDs.
    def tst_field(index, value):
        return plain(tst=lambda fields: [*fields[:index], value, *fields[index + 1:]])

    yield synthetic("int-serial-non-minimal-positive", tst_field(3, tlv(0x02, b"\x00\x05")), "malformed")
    yield synthetic("int-serial-non-minimal-negative", tst_field(3, tlv(0x02, b"\xff\x80")), "malformed")
    yield synthetic("int-serial-empty", tst_field(3, tlv(0x02, b"")), "malformed")
    yield synthetic("oid-policy-last-byte-high-bit", tst_field(1, tlv(0x06, b"\x2b\x81")), "malformed")
    yield synthetic("oid-policy-subidentifier-starts-80", tst_field(1, tlv(0x06, b"\x2b\x80\x01")), "malformed")

    # Structure.
    yield synthetic("status-rejected", plain(status=2), "rejected")
    yield synthetic("response-third-item", plain(response=lambda parts: [*parts, seq()]), "malformed")
    yield synthetic("contentinfo-wrong-oid", plain(content_info=lambda outer_: [oid("1.2.840.113549.1.7.1"),
                                                                             outer_[1]]), "malformed")
    yield synthetic("econtenttype-wrong", plain(signed_data=lambda data: [
        data[0], data[1], edit_path(data[2], [0], lambda _: oid("1.2.840.113549.1.7.1")), *data[3:]]), "malformed")
    yield synthetic("tstinfo-version-2", tst_field(0, integer(2)), "unsupported")
    yield synthetic("imprint-sha384", tst_field(2, seq(SHA384_ALG, octets(DIGEST))), "imprint")
    yield synthetic("imprint-non-null-parameters", tst_field(
        2, seq(seq(oid("2.16.840.1.101.3.4.2.1"), octets(b"")), octets(DIGEST))), "unsupported")
    yield "imprint-different-digest", freetsa, hashlib.sha256(b"other").digest(), None, "imprint"
    yield synthetic("gentime-second-60", plain(gen_time="20261107125960Z"), "malformed")
    yield synthetic("gentime-utctime", plain(gen_time="261107120000Z", time_tag=0x17), "malformed")
    yield synthetic("gentime-fraction-trailing-zero", plain(gen_time="20261107120018.50Z"), "malformed")

    def two_signers():
        f = forge()
        reply = f.reply(DIGEST)
        return edit_path(reply, [*SIGNED_DATA, -1], lambda signers: tlv(0x31, read(signers)[1] * 2)), [f.root]
    yield synthetic("two-signer-infos", two_signers, "unsupported")
    yield synthetic("no-signed-attributes", plain(signer_info=lambda info: [*info[:3], *info[4:]]), "malformed")
    yield synthetic("repeated-signed-attribute", plain(attributes=lambda found: [*found, found[0]]), "malformed")
    yield synthetic("two-content-type-values", plain(attributes=lambda found: [
        seq(oid("1.2.840.113549.1.9.3"), der_set(oid(forge_module.TSTINFO), oid(forge_module.TSTINFO))),
        *found[1:]]), "malformed")
    stamp = freetsa.index(b"\x18\x0f20261107") + 2
    yield "tstinfo-byte-changed", flip(freetsa, stamp + 13), DIGEST, None, "digest"
    yield synthetic("signed-data-version-2", plain(signed_data=lambda data: [integer(2), *data[1:]]), "unsupported")
    yield synthetic("signed-data-digest-not-listed", plain(signed_data=lambda data: [data[0], der_set(SHA384_ALG),
                                                                                      *data[2:]]), "malformed")
    yield synthetic("signature-hash-differs-from-digest", plain(signature_algorithm=ECDSA_SHA384), "unsupported")

    # Certificates.
    yield synthetic("certificate-version-missing", built(lambda: resigned(forge(), edit=lambda fields: fields[1:])),
                    "malformed")
    yield synthetic("certificate-version-1", built(lambda: resigned(
        forge(), edit=lambda fields: [tlv(0xa0, integer(0)), *fields[1:]])), "malformed")
    yield synthetic("certificate-inner-algorithm-differs", built(lambda: resigned(forge(), inner=ECDSA_SHA384)),
                    "malformed")
    yield synthetic("extension-critical-01", built(lambda: resigned(forge(), extensions=[
        extension("2.5.29.19", seq()), seq(oid("2.5.29.37"), b"\x01\x01\x01", octets(seq(oid(TIME_STAMPING))))])),
        "malformed")
    yield synthetic("extension-four-items", built(lambda: resigned(forge(), extensions=[
        extension("2.5.29.19", seq()), STAMPING, seq(oid("2.5.29.32"), b"\x01\x01\xff", octets(b""), octets(b""))])),
        "malformed")
    yield synthetic("certificate-generalized-time-before-2050", built(lambda: resigned(
        forge(), valid=("20210101000000Z", "391231235959Z"))), "malformed")

    # Signer and binding.
    yield synthetic("certificates-removed", plain(certs=()), "untrusted")
    yield synthetic("ski-matches-nothing", built(lambda: forge(ski=b"\x01\x02\x03"),
                                                 signer_info=lambda info: [info[0], tlv(0x80, b"\x09\x09"), *info[2:]]),
                    "untrusted")
    yield synthetic("ess-hash-of-another-certificate", plain(wrong_binding=True), "binding")
    no_ess = edit_path(digicert, SIGNER_INFO, signed_attrs_edit(lambda found: [
        element for element in found if attribute_oid(element) not in (SIGNING_CERT_V2, forge_module.SIGNING_CERT)]))
    yield "digicert-no-ess", no_ess, DIGEST, None, "binding"
    only_v1 = edit_path(digicert, SIGNER_INFO, signed_attrs_edit(lambda found: [
        element for element in found if attribute_oid(element) != SIGNING_CERT_V2]))
    yield "digicert-ess-v1-only", only_v1, DIGEST, None, "signature"

    def ess_case(make_attribute):
        def make():
            f = forge()
            return f.reply(DIGEST, attributes=lambda found: [found[0], found[1], make_attribute(f)]), [f.root]
        return make

    yield synthetic("ess-v2-unknown-hash", ess_case(lambda f: ess_v2(f.signer, algorithm=seq(oid("1.2.3.4"), b"\x05\x00"))),
                    "unsupported")
    yield synthetic("ess-v2-two-values", ess_case(lambda f: ess_v2(f.signer, values=2)), "malformed")
    yield synthetic("issuer-serial-wrong-serial", issuer_serial_case(serial=3), "binding")
    yield synthetic("issuer-serial-wrong-issuer", issuer_serial_case(issuer=name("Someone Else")), "binding")

    def general_names(make_names):
        def make():
            f = forge()
            value = issuer_serial(f.issuer_name, 2, general_names=make_names(f))
            return f.reply(DIGEST, attributes=lambda found: [found[0], found[1], ess_v2(f.signer, issuer_serial=value)]), \
                [f.root]
        return make

    yield synthetic("issuer-serial-two-general-names", general_names(lambda f: [tlv(0xa4, f.issuer_name)] * 2),
                    "malformed")
    yield synthetic("issuer-serial-not-directory-name", general_names(lambda f: [tlv(0x86, b"https://example.test")]),
                    "malformed")
    yield synthetic("issuer-serial-with-issuer-uid", issuer_serial_case(extra=tlv(0x03, b"\x00\x01")), "malformed")

    # Signature.
    yield "freetsa-signature-flipped", flip(freetsa, len(freetsa) - 1), DIGEST, None, "signature"
    yield "digicert-signature-flipped", flip(digicert, len(digicert) - 1), DIGEST, None, "signature"

    def ecdsa_signature(build):
        def make():
            f = forge()

            def edit(signed):
                value = forge_module.sign(f.signer_key, signed)
                r, s = (part[1] for part in rfc3161._items(rfc3161._one(value, 0x30)))
                return build(r, s)
            return f.reply(DIGEST, signature=edit), [f.root]
        return make

    yield synthetic("ecdsa-r-zero", ecdsa_signature(lambda r, s: seq(integer(0), tlv(0x02, s))), "signature")
    yield synthetic("ecdsa-r-equals-n", ecdsa_signature(lambda r, s: seq(integer(_ORDERS["P-256"]), tlv(0x02, s))),
                    "signature")
    yield synthetic("ecdsa-r-non-minimal", ecdsa_signature(lambda r, s: seq(tlv(0x02, b"\x00" + r), tlv(0x02, s))),
                    "signature")
    yield synthetic("rsa-pss-algorithm", plain(signature_algorithm=seq(oid("1.2.840.113549.1.1.10"), seq())),
                    "unsupported")
    yield synthetic("signature-algorithm-unknown", plain(signature_algorithm=seq(oid("1.2.3.4"))), "unsupported")

    def crafted_rsa(n_bits, e):
        n = (1 << (n_bits - 1)) | 1
        return built(lambda: resigned(forge(), key=rsa_spki(n, e)), signature_algorithm=SHA256_RSA)

    yield synthetic("rsa-1024", crafted_rsa(1024, 65537), "unsupported")
    yield synthetic("rsa-even-exponent", crafted_rsa(2048, 65536), "unsupported")
    yield synthetic("rsa-exponent-2-17-plus-1", crafted_rsa(2048, (1 << 17) + 1), "unsupported")
    yield synthetic("rsa-modulus-8193-bits", crafted_rsa(8193, 65537), "unsupported")

    def rsa_key_without_null():
        key = rsa_key("rsa2048-a")
        spki = seq(seq(oid("1.2.840.113549.1.1.1")), tlv(0x03, b"\x00" + seq(integer(key.n), integer(key.e))))
        return resigned(forge(signer_key=key), key=spki)
    yield synthetic("rsa-key-without-null-parameters", built(rsa_key_without_null), "unsupported")

    def no_null():
        key = rsa_key("rsa2048-a")
        f = forge(signer_key=key)

        def sign_without_null(signed):
            info = bytes.fromhex("302f300b06096086480165030402010420") + hashlib.sha256(signed).digest()
            size = key.size_in_bytes()
            encoded = b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info
            return pow(int.from_bytes(encoded, "big"), key.d, key.n).to_bytes(size, "big")
        return f.reply(DIGEST, signature=sign_without_null), [f.root]
    yield synthetic("rsa-digest-info-without-null", no_null, "signature")
    yield synthetic("ec-p521-key", built(lambda: forge(signer_key=ec_key("p521", "P-521"))), "unsupported")

    def compressed():
        f = forge()
        point = f.signer_key.public_key().pointQ
        key = seq(seq(oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7")),
                  tlv(0x03, b"\x00" + bytes([2 + int(point.y) % 2]) + int(point.x).to_bytes(32, "big")))
        resigned(f, key=key)
        return f.reply(DIGEST), [f.root]
    yield synthetic("ec-compressed-point", compressed, "signature")

    def certificate_as_key():
        f = forge()
        resigned(f, key=f.root)
        return f.reply(DIGEST), [f.root]
    yield synthetic("certificate-in-spki-slot", certificate_as_key, "signature")

    # Pool.
    yield synthetic("pool-33", pool(33), "malformed")

    # Chain.
    yield "digicert-with-freetsa-root", digicert, DIGEST, [freetsa_root], "untrusted"
    yield "freetsa-no-roots", freetsa, DIGEST, [], "untrusted"
    yield synthetic("signer-without-eku", built(lambda: forge(eku=False)), "untrusted")
    yield synthetic("signer-eku-not-critical", built(lambda: resigned(forge(), extensions=[
        extension("2.5.29.19", seq()), extension("2.5.29.37", seq(oid(TIME_STAMPING)))])), "untrusted")
    yield synthetic("unknown-critical-extension", built(lambda: resigned(forge(), extensions=[
        extension("2.5.29.19", seq()), STAMPING, extension("1.2.3.4.5", b"\x05\x00", critical=True)])), "untrusted")
    yield synthetic("gentime-after-signer-not-after", built(lambda: forge(signer_valid=("210101000000Z", "250101000000Z"))),
                    "expired")
    yield synthetic("gentime-before-root-not-before", built(lambda: forge(root_valid=("261201000000Z", "491231235959Z"))),
                    "expired")
    yield synthetic("intermediate-without-ca", built(lambda: forge(
        intermediates=1, intermediate_extensions=lambda number: [extension("2.5.29.19", seq())])), "untrusted")
    yield synthetic("eight-intermediates", built(lambda: forge(intermediates=8)), "untrusted")

    def plain_rsa_encryption():
        root_key = rsa_key("rsa4096")
        f = forge(root_key=root_key)
        resigned(f, algorithm=RSA_ENCRYPTION)
        return f.reply(DIGEST), [f.root]
    yield synthetic("certificate-signed-with-plain-rsa-encryption", plain_rsa_encryption, "unsupported")

    # Names.
    def named(subject):
        return built(lambda: resigned(forge(), subject=subject))

    yield synthetic("name-no-common-name", named(name("", raw=[rdn("2.5.4.10", b"No CN Org")])))
    yield synthetic("name-empty-common-name", named(name("", raw=[rdn("2.5.4.3", b"")])))
    yield synthetic("name-two-common-names", named(name("", raw=[rdn("2.5.4.3", b"First"), rdn("2.5.4.3", b"Second")])))
    yield synthetic("name-bmpstring", named(name("", raw=[rdn("2.5.4.3", "Zoë TSA".encode("utf-16-be"), 0x1e)])))
    yield synthetic("name-printablestring", named(name("", raw=[rdn("2.5.4.3", b"Printable TSA", 0x13)])))
    yield synthetic("name-other-string-type", named(name("", raw=[rdn("2.5.4.3", b"T61 \\ \xff", 0x14)])))
    yield synthetic("name-utf8-invalid", named(name("", raw=[rdn("2.5.4.3", b"bad \xff\xfe utf8")])))


def expected(reply: bytes, digest: bytes, roots) -> dict:
    """What another verifier must reproduce: ok and the output fields, or the failure kind."""
    try:
        checked = rfc3161.verify(reply, digest, roots=roots)
    except rfc3161.TSAError as error:
        return {"ok": False, "kind": error.kind, "time": None, "tsa": None, "policy": None, "serial": None,
                "root_sha256": None}
    return {"ok": True, "kind": None, **{k: checked[k] for k in ("time", "tsa", "policy", "serial", "root_sha256")}}


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name_, reply, digest, roots, intent in cases():
        assert name_ not in names, name_
        names.append(name_)
        result = expected(reply, digest, roots)
        if result["kind"] != intent:
            raise SystemExit(f"{name_}: expected kind {intent}, got {result['kind']}")
        folder = out/name_
        folder.mkdir()
        (folder/"reply.tsr").write_bytes(reply)
        (folder/"digest.hex").write_text(digest.hex() + "\n")
        if roots is not None:
            (folder/"roots").mkdir()
            (folder/"roots"/"ROOTS").write_text(f"{len(roots)}\n")
            for number, root in enumerate(roots, 1):
                (folder/"roots"/f"{number}.der").write_bytes(root)
        (folder/"expected.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return names


def load(case: Path) -> tuple[bytes, bytes, list | None]:
    """A case's reply, digest and roots override (None means the pinned roots)."""
    roots = None
    if (case/"roots").is_dir():
        count = int((case/"roots"/"ROOTS").read_text())
        roots = [(case/"roots"/f"{number}.der").read_bytes() for number in range(1, count + 1)]
    return (case/"reply.tsr").read_bytes(), bytes.fromhex((case/"digest.hex").read_text().strip()), roots


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} RFC 3161 cases to {OUT}")
