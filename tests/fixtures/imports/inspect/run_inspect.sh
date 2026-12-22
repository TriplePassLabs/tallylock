# Record the Inspect AI fixture: bash run_inspect.sh PYTHON OUT, from an empty working folder.
# PYTHON is a virtual environment's python with inspect-ai==0.3.298. No key, no network, no paid call.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
python=$1; out=$2
mkdir -p "$out"
export INSPECT_LOG_LEVEL=error  # Inspect sends no telemetry unless a hook is set (INSPECT_TELEMETRY), and none is
"$python" "$here/record.py" "$out"
"$(dirname "$python")/inspect" log convert --to json --output-dir "$out/converted" "$out/run-1.eval"
python3 "$here/../scrub.py" "$out" "$out/scrubbed"
