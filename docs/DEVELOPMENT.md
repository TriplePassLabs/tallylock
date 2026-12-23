# Development checks

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install 'setuptools>=77' wheel '.[dev]'
python -m pytest
python -m build --no-isolation
python tools/check_distribution.py --dist dist --source-root .
```

To check what users will install, make a new virtual environment for the wheel and another for the source archive, install each with its dependencies, and run this from the source tree:

```sh
python tools/check_install.py --python /absolute/path/to/venv/bin/python --expected-version VERSION
```

It runs the command flow outside the checkout and refuses network sockets in those commands. CI runs the full test suite and both install checks on every supported Python version. See `.github/workflows/ci.yml`.

The browser verifier in `web/verify/` is a second, separately written implementation. Its tests need Node 22 or later: `node --test tests/js/*.test.mjs`. Each file runs in a process of its own. The shared test vectors in `tests/vectors/` decide who is right.

A release is a tag `v*` on `main`. A beta can be a tag on its build branch, so that `main` always describes the release that `pip` installs. The release workflow builds the files and publishes them to PyPI with trusted publishing and signed provenance.
