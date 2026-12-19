"""D-8: compare the bundled Sigstore trust root with the one Sigstore's TUF repository serves today.

Run weekly by .github/workflows/sigstore-root.yml with sigstore 4.6.0 installed. Exit 1 names the logs and
authorities that differ: that means "release TallyLock with the new root" (D-9), never "edit the file by hand".
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

from sigstore._internal.tuf import DEFAULT_TUF_URL, TrustUpdater

BUNDLED = Path(__file__).resolve().parent.parent/"src"/"tallylock"/"data"/"sigstore"/"trusted_root.json"


def ids(root: dict) -> set[str]:
    """Every log ID and authority in a trusted root, as printable names."""
    out = {f"tlog {item['baseUrl']} {item['logId']['keyId']}" for item in root.get("tlogs", [])}
    out |= {f"ctlog {item['baseUrl']} {item['logId']['keyId']}" for item in root.get("ctlogs", [])}
    out |= {f"fulcio {item.get('uri')} from {item['validFor'].get('start')}"
            for item in root.get("certificateAuthorities", [])}
    out |= {f"tsa {item.get('uri')} from {item['validFor'].get('start')}"
            for item in root.get("timestampAuthorities", [])}
    return out


def main() -> int:
    live = Path(TrustUpdater(DEFAULT_TUF_URL, False).get_trusted_root_path()).read_bytes()
    bundled = BUNDLED.read_bytes()
    if live == bundled:
        print(f"The bundled root is current: SHA-256 {hashlib.sha256(bundled).hexdigest()}.")
        return 0
    old, new = ids(json.loads(bundled)), ids(json.loads(live))
    print(f"The bundled root differs from the TUF root (bundled {hashlib.sha256(bundled).hexdigest()}, "
          f"TUF {hashlib.sha256(live).hexdigest()}). Release TallyLock with the new root (spec D-9).")
    for name in sorted(new - old):
        print(f"Only in the TUF root: {name}")
    for name in sorted(old - new):
        print(f"Only in the bundled root: {name}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
