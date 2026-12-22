"""RFC 3161 instant timestamps: hand-built DER requests and offline token checks."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
from importlib.resources import files
import re
import secrets
import time

from Cryptodome.Hash import SHA256, SHA384, SHA512
from Cryptodome.PublicKey import ECC, RSA
from Cryptodome.Signature import DSS

from . import _http, transport
from .errors import TallyLockError


DEFAULT_TSAS = ("https://freetsa.org/tsr", "http://timestamp.digicert.com")
TOKEN_LIMIT = 128 * 1024
_SHA256 = "2.16.840.1.101.3.4.2.1"
_HASHES = {_SHA256: ("sha256", SHA256), "2.16.840.1.101.3.4.2.2": ("sha384", SHA384),
           "2.16.840.1.101.3.4.2.3": ("sha512", SHA512)}
_RSA = {"1.2.840.113549.1.1.11": SHA256, "1.2.840.113549.1.1.12": SHA384, "1.2.840.113549.1.1.13": SHA512}
_ECDSA = {"1.2.840.10045.4.3.2": SHA256, "1.2.840.10045.4.3.3": SHA384, "1.2.840.10045.4.3.4": SHA512}
_RSA_KEY = "1.2.840.113549.1.1.1"
_SIGNED_DATA = "1.2.840.113549.1.7.2"
_TSTINFO = "1.2.840.113549.1.9.16.1.4"
_CONTENT_TYPE = "1.2.840.113549.1.9.3"
_MESSAGE_DIGEST = "1.2.840.113549.1.9.4"
_SIGNING_CERT = "1.2.840.113549.1.9.16.2.12"
_SIGNING_CERT_V2 = "1.2.840.113549.1.9.16.2.47"
_TIME_STAMPING = "1.3.6.1.5.5.7.3.8"
_BASIC, _KEY_USAGE, _EXTENDED, _SUBJECT_KEY = "2.5.29.19", "2.5.29.15", "2.5.29.37", "2.5.29.14"
_HANDLED = {_BASIC, _KEY_USAGE, _EXTENDED}
_COMMON_NAME = "2.5.4.3"
_PEM = re.compile(rb"-----BEGIN CERTIFICATE-----\r?\n([A-Za-z0-9+/=\r\n]+)-----END CERTIFICATE-----")
_MAX_CHAIN = 8
MAX_CERTIFICATES = 32
UNNAMED = "an unnamed signer"


class TSAError(TallyLockError):
    """A timestamp reply or token failure; kind names what was wrong."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message, code=2)
        self.kind = kind


def _fail(kind, message):
    raise TSAError(kind, message)


def _tlv(tag: int, body: bytes) -> bytes:
    if len(body) < 128:
        return bytes([tag, len(body)]) + body
    size = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def _integer(value: int) -> bytes:
    return _tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def build_request(digest: bytes, nonce: int) -> bytes:
    """DER TimeStampReq: v1, SHA-256 imprint, nonce, and a request for the signer certificate."""
    if not isinstance(digest, bytes) or len(digest) != 32:
        raise TallyLockError("the timestamp digest must be 32 SHA-256 bytes")
    if type(nonce) is not int or not 0 < nonce < 1 << 160:
        raise TallyLockError("the timestamp nonce must be a positive integer below 2^160")
    algorithm = _tlv(0x30, bytes.fromhex("0609608648016503040201") + b"\x05\x00")
    imprint = _tlv(0x30, algorithm + _tlv(0x04, digest))
    return _tlv(0x30, _integer(1) + imprint + _integer(nonce) + b"\x01\x01\xff")


def _read(data: bytes, offset: int = 0) -> tuple[int, bytes, bytes, int]:
    """Read one strict DER element: tag, content, the whole element and the next offset."""
    if offset + 2 > len(data):
        _fail("malformed", "the timestamp data ends early")
    tag, first = data[offset], data[offset + 1]
    if tag & 0x1f == 0x1f:
        _fail("malformed", "the timestamp data uses an unsupported tag")
    start = offset + 2
    if first < 0x80:
        size = first
    else:
        count = first & 0x7f
        if not 1 <= count <= 4 or start + count > len(data) or data[start] == 0:
            _fail("malformed", "the timestamp data has an invalid length")
        size = int.from_bytes(data[start:start + count], "big")
        start += count
        if size < 128 or size < 1 << (8 * (count - 1)):
            _fail("malformed", "the timestamp data has a non-minimal length")
    end = start + size
    if end > len(data):
        _fail("malformed", "the timestamp data ends early")
    return tag, data[start:end], data[offset:end], end


def _one(data: bytes, tag: int) -> bytes:
    found, content, _, end = _read(data)
    if found != tag or end != len(data):
        _fail("malformed", "the timestamp data has an unexpected structure")
    return content


def _items(content: bytes) -> list[tuple[int, bytes, bytes]]:
    items, offset = [], 0
    while offset < len(content):
        tag, body, whole, offset = _read(content, offset)
        items.append((tag, body, whole))
    return items


def _expect(item, tag):
    if item[0] != tag:
        _fail("malformed", "the timestamp data has an unexpected structure")
    return item[1]


def _int(content: bytes) -> int:
    if not content or len(content) > 1 and (content[0] == 0 and content[1] < 0x80 or content[0] == 0xff and content[1] >= 0x80):
        _fail("malformed", "the timestamp data has an invalid integer")
    return int.from_bytes(content, "big", signed=True)


def _oid(content: bytes) -> str:
    if not content or content[-1] & 0x80:
        _fail("malformed", "the timestamp data has an invalid identifier")
    parts, value = [], 0
    for byte in content:
        if value == 0 and byte == 0x80:
            _fail("malformed", "the timestamp data has an invalid identifier")
        value = value << 7 | byte & 0x7f
        if not byte & 0x80:
            parts.append(value)
            value = 0
    first = min(parts[0] // 40, 2)
    return ".".join(str(p) for p in [first, parts[0] - 40 * first, *parts[1:]])


def _algorithm(content: bytes) -> str:
    items = _items(content)
    if not items or len(items) > 2 or len(items) == 2 and items[1][2] != b"\x05\x00":
        _fail("unsupported", "the timestamp uses unsupported algorithm parameters")
    return _oid(_expect(items[0], 0x06))


def _time(tag: int, content: bytes, *, certificate: bool = False) -> datetime:
    """A DER time. Fractions never end in 0. Certificate times follow RFC 5280: UTCTime through 2049,
    GeneralizedTime without a fraction from 2050."""
    try:
        text = content.decode("ascii")
        if tag == 0x17 and re.fullmatch(r"[0-9]{12}Z", text):
            year = int(text[:2])
            text = ("19" if year >= 50 else "20") + text
        elif tag != 0x18 or not re.fullmatch(r"[0-9]{14}(\.[0-9]{0,5}[1-9])?Z", text):
            raise ValueError(text)
        elif certificate and (int(text[:4]) < 2050 or len(text) != 15):
            raise ValueError(text)
        moment = datetime.strptime(text[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        fraction = text[15:-1]
        return moment.replace(microsecond=int(fraction.ljust(6, "0"))) if fraction else moment
    except (UnicodeDecodeError, ValueError):
        _fail("malformed", "the timestamp data has an invalid time")


def _string(tag: int, content: bytes) -> str:
    """A name string by its type; any other type is shown with every byte outside printable ASCII escaped."""
    if tag == 0x0c:
        return content.decode("utf-8", "replace")
    if tag in (0x13, 0x16):
        return "".join(chr(byte) if byte < 0x80 else "\ufffd" for byte in content)
    if tag == 0x1e:
        return content.decode("utf-16-be", "replace")
    return "".join(chr(byte) if 0x20 <= byte <= 0x7e and byte != 0x5c else f"\\x{byte:02x}" for byte in content)


class _Certificate:
    def __init__(self, whole: bytes) -> None:
        tbs, algorithm, signature = _items(_one(whole, 0x30))
        _expect(tbs, 0x30)
        self.raw, self.tbs = whole, tbs[2]
        self.algorithm = _expect(algorithm, 0x30)
        bits = _expect(signature, 0x03)
        if not bits or bits[0] != 0:
            _fail("malformed", "a certificate signature is not whole bytes")
        self.signature = bits[1:]
        fields = _items(tbs[1])
        # Version 3 only, written as [0] EXPLICIT INTEGER 2.
        if not fields or fields[0][0] != 0xa0 or _int(_one(fields[0][1], 0x02)) != 2:
            _fail("malformed", "a certificate is not version 3")
        fields = fields[1:]
        if len(fields) < 6:
            _fail("malformed", "a certificate is incomplete")
        self.serial = _int(_expect(fields[0], 0x02))
        if fields[1][0] != 0x30 or fields[1][2] != algorithm[2]:
            _fail("malformed", "a certificate names two different signature algorithms")
        for item in (fields[2], fields[4], fields[5]):
            _expect(item, 0x30)
        self.issuer, self.subject, self.public = fields[2][2], fields[4][2], fields[5][2]
        validity = _items(_expect(fields[3], 0x30))
        if len(validity) != 2:
            _fail("malformed", "a certificate validity is invalid")
        self.not_before, self.not_after = (_time(tag, body, certificate=True) for tag, body, _ in validity)
        self.extensions = {}
        for tag, body, _ in fields[6:]:
            if tag != 0xa3:
                continue
            for item in _items(_one(body, 0x30)):
                parts = _items(_expect(item, 0x30))
                # A critical flag is present only as DER TRUE; FALSE is the default and is never written.
                if len(parts) not in (2, 3) or len(parts) == 3 and (parts[1][0] != 0x01 or parts[1][1] != b"\xff"):
                    _fail("malformed", "a certificate extension is not DER")
                critical = len(parts) == 3
                name = _oid(_expect(parts[0], 0x06))
                if name in self.extensions:
                    _fail("malformed", "a certificate repeats an extension")
                self.extensions[name] = (critical, _expect(parts[-1], 0x04))

    def name(self) -> str:
        """The first common name decoded by its string type, or UNNAMED when it is missing or empty."""
        found = None
        for rdn in _items(_one(self.subject, 0x30)):
            for attribute in _items(_expect(rdn, 0x31)):
                kind, value = _items(_expect(attribute, 0x30))
                if _oid(_expect(kind, 0x06)) == _COMMON_NAME and found is None:
                    found = _string(value[0], value[1])
        return found or UNNAMED

    def is_ca(self) -> bool:
        if _BASIC not in self.extensions:
            return False
        parts = _items(_one(self.extensions[_BASIC][1], 0x30))
        if not parts or parts[0][0] != 0x01 or parts[0][1] != b"\xff":
            return False
        if _KEY_USAGE in self.extensions:
            bits = _one(self.extensions[_KEY_USAGE][1], 0x03)
            return len(bits) > 1 and bool(bits[1] & 0x04)
        return True

    def can_stamp(self) -> bool:
        if _EXTENDED not in self.extensions:
            return False
        critical, value = self.extensions[_EXTENDED]
        usages = {_oid(_expect(item, 0x06)) for item in _items(_one(value, 0x30))}
        return critical and _TIME_STAMPING in usages

    def unknown_critical(self) -> bool:
        return any(critical and name not in _HANDLED for name, (critical, _) in self.extensions.items())


_EC_KEY = "1.2.840.10045.2.1"
# namedCurve OID: (pycryptodome name, coordinate bytes, group order)
_CURVES = {
    "1.2.840.10045.3.1.7": ("NIST P-256", 32, 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551),
    "1.3.132.0.34": ("NIST P-384", 48, int("FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFC7634D81F4372DDF"
                                           "581A0DB248B0A77AECEC196ACCC52973", 16)),
}
# DigestInfo prefixes with NULL parameters, the only RSA PKCS#1 v1.5 encoding accepted.
_DIGEST_INFO = {SHA256: bytes.fromhex("3031300d060960864801650304020105000420"),
                SHA384: bytes.fromhex("3041300d060960864801650304020205000430"),
                SHA512: bytes.fromhex("3051300d060960864801650304020305000440")}
MAX_RSA_EXPONENT = (1 << 17) - 1


def _spki(public: bytes) -> tuple[bytes, bytes] | None:
    """SubjectPublicKeyInfo: the AlgorithmIdentifier content and the key bits; None for any other encoding."""
    try:
        algorithm, bits = _items(_one(public, 0x30))
        content, key = _expect(algorithm, 0x30), _expect(bits, 0x03)
    except (TSAError, ValueError):
        return None
    return (content, key[1:]) if key and key[0] == 0 else None


def _rsa(public: bytes, hasher, message: bytes, signature: bytes) -> bool:
    parsed = _spki(public)
    try:
        if parsed is None:
            return False
        algorithm = _items(parsed[0])
        if not algorithm or _oid(_expect(algorithm[0], 0x06)) != _RSA_KEY:
            return False
        modulus, exponent = _items(_one(parsed[1], 0x30))
        n, e = _int(_expect(modulus, 0x02)), _int(_expect(exponent, 0x02))
    except (TSAError, ValueError):
        return False
    if n <= 0 or e <= 0:
        return False
    if len(algorithm) != 2 or algorithm[1][2] != b"\x05\x00":
        _fail("unsupported", "the timestamp uses an RSA key without NULL algorithm parameters")
    if not 2048 <= n.bit_length() <= 4096 or e % 2 == 0 or not 3 <= e <= MAX_RSA_EXPONENT:
        _fail("unsupported", "the timestamp uses an RSA key outside 2048 to 4096 bits or an unsupported exponent")
    try:
        RSA.construct((n, e))
    except ValueError:
        return False
    size = (n.bit_length() + 7) // 8
    value = int.from_bytes(signature, "big")
    if len(signature) != size or value >= n:
        return False
    expected = _DIGEST_INFO[hasher] + hasher.new(message).digest()
    if size < len(expected) + 11:
        return False
    return pow(value, e, n).to_bytes(size, "big") == b"\x00\x01" + b"\xff" * (size - len(expected) - 3) + b"\x00" + expected


def _ecdsa(public: bytes, hasher, message: bytes, signature: bytes) -> bool:
    parsed = _spki(public)
    try:
        if parsed is None:
            return False
        kind, curve = _items(parsed[0])
        if _oid(_expect(kind, 0x06)) != _EC_KEY:
            return False
        curve = _oid(_expect(curve, 0x06))
    except (TSAError, ValueError):
        return False
    if curve not in _CURVES:
        _fail("unsupported", "the timestamp uses an unsupported elliptic curve")
    label, width, order = _CURVES[curve]
    point = parsed[1]
    if len(point) != 1 + 2 * width or point[0] != 4:
        return False
    try:
        key = ECC.construct(curve=label, point_x=int.from_bytes(point[1:1 + width], "big"),
                            point_y=int.from_bytes(point[1 + width:], "big"))
        r, s = (_int(_expect(item, 0x02)) for item in _items(_one(signature, 0x30)))
    except (TSAError, ValueError):
        return False
    if not (0 < r < order and 0 < s < order):
        return False
    try:
        DSS.new(key, "fips-186-3", encoding="binary").verify(hasher.new(message),
                                                             r.to_bytes(width, "big") + s.to_bytes(width, "big"))
    except ValueError:
        return False
    return True


def _check_signature(public: bytes, algorithm: str, message: bytes, signature: bytes, digest=None) -> bool:
    """One signature check: the family and hash from algorithm, the key only as SubjectPublicKeyInfo."""
    if algorithm == _RSA_KEY and digest is not None:
        return _rsa(public, digest, message, signature)
    if algorithm in _RSA:
        return _rsa(public, _RSA[algorithm], message, signature)
    if algorithm in _ECDSA:
        return _ecdsa(public, _ECDSA[algorithm], message, signature)
    _fail("unsupported", "the timestamp uses an unsupported signature algorithm")


MAX_SIGNATURE_CHECKS = 4000


class SignatureBudgetExceeded(Exception):
    """One file needs more counted signature checks than MAX_SIGNATURE_CHECKS."""


class SignatureBudget:
    """Counted signature checks across one file. A call equal to an earlier one reuses its outcome uncounted."""

    def __init__(self, limit: int | None = None) -> None:
        self.limit = MAX_SIGNATURE_CHECKS if limit is None else limit
        self.used, self.memo = 0, {}

    def check(self, public: bytes, algorithm: str, message: bytes, signature: bytes, digest=None) -> bool:
        key = (public, algorithm, message, signature, None if digest is None else digest.__name__)
        if key not in self.memo:
            if self.used >= self.limit:
                raise SignatureBudgetExceeded()
            self.used += 1
            try:
                self.memo[key] = _check_signature(public, algorithm, message, signature, digest)
            except TSAError as error:
                self.memo[key] = error
        if isinstance(self.memo[key], TSAError):
            raise self.memo[key]
        return self.memo[key]


def _signed_by(child: _Certificate, issuer: _Certificate, budget: SignatureBudget) -> bool:
    if child.issuer != issuer.subject:
        return False
    algorithm = _algorithm(child.algorithm)
    return budget.check(issuer.public, algorithm, child.tbs, child.signature)


def _within(certificate: _Certificate, moment: datetime) -> None:
    if not certificate.not_before <= moment <= certificate.not_after:
        _fail("expired", "a certificate in the timestamp chain was not valid at the stamped time")


def _chain(signer: _Certificate, pool: list[_Certificate], anchors: list[_Certificate], moment: datetime,
           budget: SignatureBudget):
    if not signer.can_stamp():
        _fail("untrusted", "the signing certificate is not allowed to make timestamps")
    current, seen = signer, {signer.raw}
    for _ in range(_MAX_CHAIN):
        if current.unknown_critical():
            _fail("untrusted", "a certificate in the timestamp chain has an unknown critical extension")
        _within(current, moment)
        for anchor in anchors:
            if _signed_by(current, anchor, budget):
                _within(anchor, moment)
                return anchor
        step = next((c for c in pool if c.raw not in seen and c.is_ca() and _signed_by(current, c, budget)), None)
        if step is None:
            _fail("untrusted", "the timestamp does not chain to a trusted root")
        current = step
        seen.add(current.raw)
    _fail("untrusted", "the timestamp chain is too long")


def trusted_roots() -> tuple[bytes, ...]:
    """DER certificates bundled in tallylock/data/tsa, in file-name order."""
    roots = []
    folder = files("tallylock").joinpath("data/tsa")
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        if entry.name.endswith(".pem"):
            roots.extend(base64.b64decode(block) for block in _PEM.findall(entry.read_bytes()))
        elif entry.name.endswith(".crt"):
            roots.append(entry.read_bytes())
    return tuple(roots)


def _attributes(content: bytes) -> dict[str, list[tuple[int, bytes, bytes]]]:
    found = {}
    for item in _items(content):
        kind, values = _items(_expect(item, 0x30))
        name = _oid(_expect(kind, 0x06))
        if name in found:
            _fail("malformed", "the timestamp repeats a signed attribute")
        found[name] = _items(_expect(values, 0x31))
    return found


def _bound(attributes, signer: _Certificate) -> None:
    """The signing-certificate attribute (v2 wins over v1): one value, its first ESSCertID names the signer."""
    if _SIGNING_CERT_V2 in attributes:
        values, hasher = attributes[_SIGNING_CERT_V2], hashlib.sha256
    elif _SIGNING_CERT in attributes:
        values, hasher = attributes[_SIGNING_CERT], hashlib.sha1
    else:
        _fail("binding", "the timestamp does not name its signing certificate")
    if len(values) != 1:
        _fail("malformed", "the timestamp signing-certificate attribute must hold one value")
    certs = _items(_expect(values[0], 0x30))
    parts = _items(_expect(_items(_expect(certs[0], 0x30))[0], 0x30))
    if _SIGNING_CERT_V2 in attributes and parts[0][0] == 0x30:
        name = _algorithm(parts[0][1])
        if name not in _HASHES:
            _fail("unsupported", "the timestamp binds its certificate with an unsupported hash")
        hasher = getattr(hashlib, _HASHES[name][0])
        parts = parts[1:]
    if _expect(parts[0], 0x04) != hasher(signer.raw).digest():
        _fail("binding", "the timestamp names a different signing certificate")
    if len(parts) > 2:
        _fail("malformed", "the timestamp signing-certificate ID has unexpected fields")
    if len(parts) == 2:
        # IssuerSerial: exactly one directoryName equal to the signer's issuer, and the signer's serial.
        names, number = _items(_expect(parts[1], 0x30))
        general = _items(_expect(names, 0x30))
        if len(general) != 1:
            _fail("malformed", "the timestamp issuerSerial must name one issuer")
        issuer = _items(_expect(general[0], 0xa4))
        if len(issuer) != 1:
            _fail("malformed", "the timestamp issuerSerial issuer is not one name")
        if issuer[0][2] != signer.issuer or _int(_expect(number, 0x02)) != signer.serial:
            _fail("binding", "the timestamp issuerSerial names a different signing certificate")


def verify(data: bytes, digest: bytes, *, nonce: int | None = None, roots=None,
           budget: SignatureBudget | None = None) -> dict:
    """Check one TimeStampResp offline: status, imprint, nonce, signature and chain to a trusted root.

    budget counts signature checks across every token of one file; SignatureBudgetExceeded ends the file's checks.
    """
    if not isinstance(data, bytes) or len(data) > TOKEN_LIMIT:
        _fail("malformed", "the timestamp reply is missing or too large")
    try:
        return _verify(data, digest, nonce, trusted_roots() if roots is None else roots,
                       SignatureBudget() if budget is None else budget)
    except (ValueError, IndexError, TypeError, UnicodeDecodeError):
        _fail("malformed", "the timestamp reply is not valid")


def _verify(data, digest, nonce, roots, budget):
    response = _items(_one(data, 0x30))
    status = _items(_expect(response[0], 0x30))
    if _int(_expect(status[0], 0x02)) not in (0, 1):
        _fail("rejected", "the timestamp service refused the request")
    if len(response) != 2:
        _fail("malformed", "the timestamp reply has no token")
    info, content = _items(_expect(response[1], 0x30))
    if _oid(_expect(info, 0x06)) != _SIGNED_DATA:
        _fail("malformed", "the timestamp token is not signed data")
    signed = _items(_one(_expect(content, 0xa0), 0x30))
    encapsulated = _items(_expect(signed[2], 0x30))
    if _oid(_expect(encapsulated[0], 0x06)) != _TSTINFO:
        _fail("malformed", "the timestamp token does not hold timestamp information")
    tst = _one(_expect(encapsulated[1], 0xa0), 0x04)
    fields = _items(_one(tst, 0x30))
    if _int(_expect(fields[0], 0x02)) != 1:
        _fail("unsupported", "the timestamp information version is not 1")
    policy = _oid(_expect(fields[1], 0x06))
    imprint = _items(_expect(fields[2], 0x30))
    if _algorithm(_expect(imprint[0], 0x30)) != _SHA256 or _expect(imprint[1], 0x04) != digest:
        _fail("imprint", "the timestamp is for different data")
    serial = _int(_expect(fields[3], 0x02))
    if fields[4][0] != 0x18:
        _fail("malformed", "the timestamp time is not a GeneralizedTime")
    moment = _time(fields[4][0], fields[4][1])
    stamped_nonce = next((_int(body) for tag, body, _ in fields[5:] if tag == 0x02), None)
    if nonce is not None and stamped_nonce != nonce:
        _fail("nonce", "the timestamp reply does not answer this request")
    pool, rest = [], signed[3:]
    if rest and rest[0][0] == 0xa0:
        certificates = _items(rest[0][1])
        if len(certificates) > MAX_CERTIFICATES:
            _fail("malformed", f"the timestamp token holds more than {MAX_CERTIFICATES} certificates")
        pool = [_Certificate(whole) for _, _, whole in certificates]
        rest = rest[1:]
    if rest and rest[0][0] == 0xa1:
        rest = rest[1:]
    if len(rest) != 1:
        _fail("malformed", "the timestamp token has an unexpected structure")
    signers = _items(_expect(rest[0], 0x31))
    if len(signers) != 1:
        _fail("unsupported", "the timestamp token must have exactly one signer")
    parts = _items(_expect(signers[0], 0x30))
    version, sid, digest_algorithm, attributes_item, signature_algorithm, signature = parts[:6]
    digest_name = _algorithm(_expect(digest_algorithm, 0x30))
    if digest_name not in _HASHES:
        _fail("unsupported", "the timestamp uses an unsupported digest")
    hasher = _HASHES[digest_name][1]
    # SignedData version 1 or 3, and its digestAlgorithms list the SignerInfo digest.
    if _int(_expect(signed[0], 0x02)) not in (1, 3):
        _fail("unsupported", "the timestamp signed data version is not 1 or 3")
    listed = {_oid(_expect(_items(_expect(item, 0x30))[0], 0x06)) for item in _items(_expect(signed[1], 0x31))}
    if digest_name not in listed:
        _fail("malformed", "the timestamp signed data does not list its signer's digest")
    attributes = _attributes(_expect(attributes_item, 0xa0))
    kinds = attributes.get(_CONTENT_TYPE, [])
    digests = attributes.get(_MESSAGE_DIGEST, [])
    if len(kinds) != 1 or _oid(_expect(kinds[0], 0x06)) != _TSTINFO or len(digests) != 1:
        _fail("malformed", "the timestamp token lacks its signed content type or digest")
    if _expect(digests[0], 0x04) != hasher.new(tst).digest():
        _fail("digest", "the timestamp information was changed after signing")
    if _int(_expect(version, 0x02)) == 3 and sid[0] == 0x80:
        signer = next((c for c in pool if c.extensions.get(_SUBJECT_KEY, (0, b""))[1] == _tlv(0x04, sid[1])), None)
    else:
        # Step 24: the sid shape, its serial included, is read before any certificate is compared.
        issuer, number = _items(_expect(sid, 0x30))
        serial_number = _int(_expect(number, 0x02))
        signer = next((c for c in pool if c.issuer == issuer[2] and c.serial == serial_number), None)
    if signer is None:
        _fail("untrusted", "the timestamp token does not include its signing certificate")
    _bound(attributes, signer)
    message = b"\x31" + attributes_item[2][1:]
    algorithm = _algorithm(_expect(signature_algorithm, 0x30))
    value = _expect(signature, 0x04)
    # The signature must hash with the SignerInfo digest, the one the message digest used.
    if (_RSA.get(algorithm) or _ECDSA.get(algorithm) or hasher) is not hasher:
        _fail("unsupported", "the timestamp signature hash differs from its digest")
    if not budget.check(signer.public, algorithm, message, value, hasher):
        _fail("signature", "the timestamp signature is not valid")
    anchors = [_Certificate(root) for root in roots]
    anchor = _chain(signer, pool, anchors, moment, budget)
    stamp = moment.strftime("%Y-%m-%dT%H:%M:%S") + (f".{moment.microsecond:06d}".rstrip("0") if moment.microsecond else "") + "Z"
    return {"time": stamp, "tsa": signer.name(), "hash": "sha256", "policy": policy,
            "serial": format(serial, "x"),
            "root_sha256": hashlib.sha256(anchor.raw).hexdigest()}


def _post(url: str, body: bytes, *, deadline: float, cancel=None) -> bytes:
    headers = {"Content-Type": "application/timestamp-query", "Accept": "application/timestamp-reply",
               "User-Agent": "tallylock"}
    for attempt in range(3):
        if time.monotonic() >= deadline:
            raise TallyLockError("timestamp request deadline exceeded", code=5)
        try:
            response = _http.request("POST", url, body=body, headers=headers, response_limit=TOKEN_LIMIT,
                                     deadline=deadline, **({} if cancel is None else {"cancel": cancel}))
        except _http.NetworkError:
            response = None
        delay = 2 ** attempt
        if response is not None:
            if response.status == 200:
                return response.body
            if response.status not in {403, 429} and not 500 <= response.status <= 599:
                raise TallyLockError("timestamp service returned an unsuccessful status", code=5)
            due = transport._retry_at(response.retry_after)
            if due is not None:
                delay = max(delay, due - int(time.time()))
        if attempt == 2:
            raise TallyLockError("timestamp request failed after bounded retries", code=5)
        if time.monotonic() + delay >= deadline:
            raise TallyLockError("timestamp retry exceeds the request deadline", code=5)
        _http.pause(delay, cancel)


def request(url: str, digest: bytes, *, post=None, nonce: int | None = None,
            deadline: float | None = None) -> tuple[bytes, dict]:
    """Ask one service to stamp digest and return its reply bytes after a full offline check."""
    post = _post if post is None else post
    nonce = secrets.randbits(64) | 1 << 63 if nonce is None else nonce
    body = build_request(digest, nonce)
    deadline = time.monotonic() + 30 if deadline is None else deadline
    data = post(url, body, deadline=deadline)
    return data, verify(data, digest, nonce=nonce)
