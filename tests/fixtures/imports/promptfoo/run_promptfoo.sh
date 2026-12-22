# Record the promptfoo fixture: bash run_promptfoo.sh PROMPTFOO OUT, from an empty working folder.
# PROMPTFOO is the promptfoo 0.128.0 command (npx promptfoo@0.128.0). No key, no paid call; servers listen on
# 127.0.0.1 only.
set -u
here=$(cd "$(dirname "$0")" && pwd)
promptfoo=$1; out=$2
mkdir -p "$out" home cache
export PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_UPDATE=1 PROMPTFOO_DISABLE_SHARING=1
export PROMPTFOO_DISABLE_REMOTE_GENERATION=1 PROMPTFOO_CONFIG_DIR=$PWD/home PROMPTFOO_CACHE_PATH=$PWD/cache
evaluate() { "$promptfoo" eval --no-table --no-progress-bar --no-share "$@"; echo "exit $?"; }  # 100 when a test fails
evaluate --no-cache -c "$here/one.yaml" -o "$out/one-run-1.json"
ARITH_RUN=2 evaluate --no-cache -c "$here/one.yaml" -o "$out/one-run-2.json"
evaluate --no-cache -c "$here/one.yaml" --filter-first-n 5 -o "$out/first-five.json"
evaluate --no-cache -c "$here/one.yaml" --filter-first-n 2 --repeat 2 -o "$out/repeat-2.json"
evaluate --no-cache -c "$here/grid.yaml" -o "$out/grid.json"
node "$here/server.js" & answers=$!
"$promptfoo" view --no --port 18778 > view.log 2>&1 & viewer=$!
sleep 5
evaluate -c "$here/cached.yaml" -o "$out/uncached.json"
evaluate -c "$here/cached.yaml" -o "$out/cached.json"
# A person marks the wrong answer of run 2 as right in the web viewer, then the eval is exported again.
node "$here/rate.js" "$out/one-run-2.json" 1
"$promptfoo" export eval "$(node -p "require('$out/one-run-2.json').evalId")" -o "$out/rated.json"
kill $answers $viewer
wait
python3 "$here/../scrub.py" "$out" "$out/scrubbed"
