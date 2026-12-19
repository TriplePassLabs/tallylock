# Runtime dependency inventory

This inventory records the packages installed with TallyLock's runtime dependencies in a Python 3.12 environment on 2026-11-06. Exact transitive versions can change on a fresh install because TallyLock pins its four direct dependencies but their dependencies may use version ranges. Optional development and `jsonschema` format-extra packages are outside this runtime inventory.

“Metadata license” is the installed distribution's `License-Expression` or `License` field. “Bundled file” records a license file observed in that distribution. A bundled file does not fill in a missing metadata field. Each dependency retains its own license; TallyLock's Apache-2.0 license applies to TallyLock.

| Distribution observed | Scope and requirement | Metadata license | Bundled license file and text observed | Project URL in metadata |
| --- | --- | --- | --- | --- |
| `rfc8785 0.1.4` | Direct, `rfc8785==0.1.4` | No `License` or `License-Expression` field | `rfc8785-0.1.4.dist-info/LICENSE`, Apache License 2.0 text | [Source](https://github.com/trailofbits/rfc8785.py) |
| `opentimestamps 0.5.0` | Direct, `opentimestamps==0.5.0` | `LGPL-3.0-or-later` | `opentimestamps-0.5.0.dist-info/licenses/LICENSE`, LGPL version 3 or later text | [Homepage](https://github.com/opentimestamps/python-opentimestamps) |
| `python-bitcoinlib 0.12.2` | Direct, `python-bitcoinlib==0.12.2`; also required by `opentimestamps` | `UNKNOWN` | `python_bitcoinlib-0.12.2.dist-info/LICENSE`, LGPL version 3 or later text | [Homepage](https://github.com/petertodd/python-bitcoinlib) |
| `jsonschema 4.26.0` | Direct, `jsonschema==4.26.0` | `MIT` | `jsonschema-4.26.0.dist-info/licenses/COPYING`, MIT text | [Source](https://github.com/python-jsonschema/jsonschema) |
| `pycryptodomex 3.24.2` | Direct, `pycryptodomex==3.24.2` (RFC 3161 and proofbundle signature checks); also required by `opentimestamps` | `BSD, Public Domain` | `pycryptodomex-3.24.2.dist-info/LICENSE.rst`, partial public domain and BSD 2-Clause text | [Source](https://github.com/Legrandin/pycryptodome/) |
| `attrs 26.1.0` | Transitive, `jsonschema` and `referencing` require `attrs>=22.2.0` | `MIT` | `attrs-26.1.0.dist-info/licenses/LICENSE`, MIT text | [GitHub](https://github.com/python-attrs/attrs) |
| `jsonschema-specifications 2025.9.1` | Transitive, `jsonschema` requires `jsonschema-specifications>=2023.03.6` | `MIT` | `jsonschema_specifications-2025.9.1.dist-info/licenses/COPYING`, MIT text | [Source](https://github.com/python-jsonschema/jsonschema-specifications) |
| `referencing 0.37.0` | Transitive, `jsonschema` requires `referencing>=0.28.4`; `jsonschema-specifications` requires `referencing>=0.31.0` | `MIT` | `referencing-0.37.0.dist-info/licenses/COPYING`, MIT text | [Source](https://github.com/python-jsonschema/referencing) |
| `rpds-py 2026.9.1` | Transitive, `jsonschema` requires `rpds-py>=0.25.0`; `referencing` requires `rpds-py>=0.7.0` | `MIT` | `rpds_py-2026.9.1.dist-info/licenses/LICENSE`, MIT text | [Source](https://github.com/crate-py/rpds) |
| `typing-extensions 4.16.0` | Transitive on Python <3.13: `referencing` requires `typing-extensions>=4.4.0` under that marker | `PSF-2.0` | `typing_extensions-4.16.0.dist-info/licenses/LICENSE`, beginning “A. HISTORY OF THE SOFTWARE” | [Repository](https://github.com/python/typing_extensions) |

The Python 3.12 environment satisfies the `typing-extensions` marker. Python 3.13 may resolve a different dependency set. `rfc8785` has only extra-qualified requirements in its installed metadata; `python-bitcoinlib` has no `Requires-Dist` fields there. `opentimestamps` and `jsonschema` explicitly declare their bundled license files in metadata. This inventory records the installed evidence and does not make a legal compatibility or compliance determination.

## The `sign` extra

`pipx install 'tallylock[sign]'` adds `sigstore==4.6.0` and its dependencies, for `tallylock label sign` and `tallylock label verify` (0.2.0b3, step 5). The base install does not change, and no other command imports these packages. This table records the packages the extra added in a Python 3.12 environment on 2026-12-19, in the same format as the table above. `rfc8785 0.1.4` and `typing-extensions 4.16.0` are already in the table above (`sigstore` requires `rfc8785~=0.1.2`; `pydantic-core` requires `typing-extensions>=4.16.0`). A release's hash-pinned install file, `requirements/sign/tallylock-<version>.txt`, fixes every version and hash.

| Distribution observed | Scope and requirement | Metadata license | Bundled license file and text observed | Project URL in metadata |
| --- | --- | --- | --- | --- |
| `sigstore 4.6.0` | Direct, extra `sign`: `sigstore==4.6.0` | `Apache-2.0` | `sigstore-4.6.0.dist-info/licenses/LICENSE`, Apache License 2.0 text | [Homepage](https://pypi.org/project/sigstore/) |
| `cryptography 51.0.1` | Transitive, `sigstore` requires `cryptography>=47` | `Apache-2.0 OR BSD-3-Clause` | `cryptography-51.0.1.dist-info/licenses/LICENSE`, a choice of `LICENSE.APACHE` and `LICENSE.BSD`, both bundled | [Changelog](https://cryptography.io/en/latest/changelog/) |
| `cffi 2.1.1` | Transitive, `cryptography` requires `cffi>=2.0.0` on CPython | `MIT-0` | `cffi-2.1.1.dist-info/licenses/LICENSE`, MIT No Attribution text | [Documentation](https://cffi.readthedocs.io/) |
| `pycparser 3.12` | Transitive, `cffi` requires `pycparser` on CPython | `BSD-3-Clause` | `pycparser-3.12.dist-info/licenses/LICENSE`, BSD-style text | [Homepage](https://github.com/eliben/pycparser) |
| `id 1.6.1` | Transitive, `sigstore` requires `id>=1.1.0` | No `License` or `License-Expression` field (classifier: Apache Software License) | `id-1.6.1.dist-info/licenses/LICENSE`, Apache License 2.0 text | [Homepage](https://pypi.org/project/id/) |
| `urllib3 2.8.1` | Transitive, `id` requires `urllib3<3,>=2` | `MIT` | `urllib3-2.8.1.dist-info/licenses/LICENSE.txt`, MIT text | [Changelog](https://github.com/urllib3/urllib3/blob/main/CHANGES.rst) |
| `pydantic 2.14.4` | Transitive, `sigstore` requires `pydantic<3,>=2` | `MIT` | `pydantic-2.14.4.dist-info/licenses/LICENSE`, MIT text | [Homepage](https://github.com/pydantic/pydantic) |
| `annotated-types 0.8.0` | Transitive, `pydantic` requires `annotated-types>=0.6.0` | `MIT` | `annotated_types-0.8.0.dist-info/licenses/LICENSE`, MIT text | [Homepage](https://github.com/annotated-types/annotated-types) |
| `pydantic-core 2.50.5` | Transitive, `pydantic` requires `pydantic-core==2.50.5` | `MIT` | `pydantic_core-2.50.5.dist-info/licenses/LICENSE`, MIT text | [Funding](https://github.com/sponsors/samuelcolvin) |
| `typing-inspection 0.4.5` | Transitive, `pydantic` requires `typing-inspection>=0.4.4` | `MIT` | `typing_inspection-0.4.5.dist-info/licenses/LICENSE`, MIT text | [Homepage](https://github.com/pydantic/typing-inspection) |
| `PyJWT 2.15.1` | Transitive, `sigstore` requires `pyjwt>=2.1` | `MIT` | `pyjwt-2.15.1.dist-info/licenses/LICENSE`, MIT text | [Homepage](https://github.com/jpadilla/pyjwt) |
| `rich 15.0.0` | Transitive, `sigstore` requires `rich<16,>=13` | `MIT` (`License` field) | `rich-15.0.0.dist-info/licenses/LICENSE`, MIT text | [Documentation](https://rich.readthedocs.io/en/latest/) |
| `markdown-it-py 4.4.0` | Transitive, `rich` requires `markdown-it-py>=2.2.0` | No `License` or `License-Expression` field (classifier: MIT License) | `markdown_it_py-4.4.0.dist-info/licenses/LICENSE`, MIT text | [Documentation](https://markdown-it-py.readthedocs.io) |
| `mdurl 0.1.2` | Transitive, `markdown-it-py` requires `mdurl~=0.1` | No `License` or `License-Expression` field (classifier: MIT License) | `mdurl-0.1.2.dist-info/LICENSE`, MIT text | [Homepage](https://github.com/executablebooks/mdurl) |
| `Pygments 2.21.0` | Transitive, `rich` requires `pygments<3.0.0,>=2.13.0` | `BSD-2-Clause` | `pygments-2.21.0.dist-info/licenses/LICENSE`, BSD-style text | [Homepage](https://pygments.org) |
| `rfc3161-client 1.0.9` | Transitive, `sigstore` requires `rfc3161-client<1.1.0,>=1.0.3` | No `License` or `License-Expression` field (classifier: Apache Software License) | `rfc3161_client-1.0.9.dist-info/licenses/LICENSE`, Apache License 2.0 text | [Documentation](https://trailofbits.github.io/rfc3161-client/) |
| `sigstore-models 0.0.6` | Transitive, `sigstore` requires `sigstore-models==0.0.6` | No `License` or `License-Expression` field and no license classifier | `sigstore_models-0.0.6.dist-info/licenses/LICENSE`, MIT text | [Repository](https://github.com/astral-sh/sigstore-models) |
| `sigstore-rekor-types 0.0.18` | Transitive, `sigstore` requires `sigstore-rekor-types==0.0.18` | Apache License 2.0 text in the `License` field | `sigstore_rekor_types-0.0.18.dist-info/LICENSE`, Apache License 2.0 text | [Homepage](https://pypi.org/project/sigstore-rekor-types) |
| `email-validator 2.4.0` | Transitive, `sigstore-rekor-types` requires `pydantic[email]<3,>=2`, whose `email` extra requires `email-validator>=2.0.0` | `Unlicense` (`License` field) | `email_validator-2.4.0.dist-info/licenses/LICENSE`, Unlicense text | [Homepage](https://github.com/JoshData/python-email-validator) |
| `dnspython 2.9.2` | Transitive, `email-validator` requires `dnspython>=2.0.0` | `ISC` | `dnspython-2.9.2.dist-info/licenses/LICENSE`, ISC text | [Homepage](https://www.dnspython.org) |
| `idna 3.22` | Transitive, `email-validator` requires `idna>=2.0.0` | `BSD-3-Clause` | `idna-3.22.dist-info/licenses/LICENSE.md`, BSD 3-Clause text | [Source](https://github.com/kjd/idna) |
| `tuf 7.0.1` | Transitive, `sigstore` requires `tuf<8,>=6` | `Apache-2.0 OR MIT` | `tuf-7.0.1.dist-info/licenses/LICENSE`, Apache License 2.0 text, and `LICENSE-MIT` | [Documentation](https://theupdateframework.readthedocs.io/en/stable/) |
| `securesystemslib 1.6.0` | Transitive, `tuf` requires `securesystemslib~=1.0`; `sigstore` requires `securesystemslib[crypto]` | `MIT` | `securesystemslib-1.6.0.dist-info/licenses/LICENSE`, MIT text | [Homepage](https://github.com/secure-systems-lab/securesystemslib) |
| `platformdirs 4.16.0` | Transitive, `sigstore` requires `platformdirs~=4.2` | `MIT` | `platformdirs-4.16.0.dist-info/licenses/LICENSE`, MIT text | [Changelog](https://platformdirs.readthedocs.io/en/latest/changelog.html) |

Versions of the transitive packages can change on a fresh install, except through the hash-pinned requirements file. This inventory records the installed evidence and does not make a legal compatibility or compliance determination.
