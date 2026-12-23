#!/usr/bin/env bash
# Records every file of this folder: bash run.sh DEEPEVAL_VENV, in an empty folder that holds these scripts.
set -eu
export DEEPEVAL_TELEMETRY_OPT_OUT=YES DEEPEVAL_UPDATE_WARNING_OPT_OUT=YES PYTHONDONTWRITEBYTECODE=1
mkdir -p out
cp groups.py test_groups.py
"$1/bin/deepeval" test run test_groups.py > groups.log 2>&1 || echo "groups: exit $?"
cp .deepeval/.latest_run_full.json out/groups.json
"$1/bin/deepeval" test run test_groups.py -i -s > groups-i-s.log 2>&1 || echo "groups -i -s: exit $?"
cp .deepeval/.latest_run_full.json out/groups-i-s.json
for how in "batch" "classes" "classes metric" "expects" "expects metric" "trace" "trace metric"; do
  "$1/bin/python" run_eval.py $how > run.log 2>&1 || echo "$how: exit $?"
done
