set -u
cd ~/tl-step2
rm -rf out/deepeval deepeval-home && mkdir -p out/deepeval deepeval-home
cd deepeval-home
export DEEPEVAL_TELEMETRY_OPT_OUT=1 DEEPEVAL_UPDATE_WARNING_OPT_OUT=1 DEEPEVAL_GRPC_LOGGING=0
nice -n 10 ../venv-deepeval/bin/python ../record_deepeval.py ../out/deepeval; echo "record exit $?"
find ../out/deepeval -type f; ls -la .deepeval 2>/dev/null
