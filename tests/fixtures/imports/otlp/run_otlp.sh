set -u
cd ~/tl-step2
V=0.167.0
if [ ! -x otelcol/otelcol-contrib ]; then
  mkdir -p otelcol && cd otelcol
  nice -n 10 curl -sSLO "https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v$V/otelcol-contrib_${V}_darwin_arm64.tar.gz"
  nice -n 10 curl -sSLO "https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v$V/otelcol-contrib_${V}_darwin_arm64.tar.gz.sha256"
  echo "expected $(cat otelcol-contrib_${V}_darwin_arm64.tar.gz.sha256)"; echo "actual   $(shasum -a 256 otelcol-contrib_${V}_darwin_arm64.tar.gz)"
  tar xzf otelcol-contrib_${V}_darwin_arm64.tar.gz otelcol-contrib
  cd ..
fi
otelcol/otelcol-contrib --version
rm -rf out/otlp && mkdir -p out/otlp
nice -n 10 otelcol/otelcol-contrib --config otelcol.yaml > otelcol.log 2>&1 &
SERVER=$!
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:4328/ && break; sleep 1; done
OTEL_SDK_DISABLED=false nice -n 10 venv-otel/bin/python record_otlp.py; status=$?
sleep 3
kill $SERVER; wait $SERVER 2>/dev/null
echo "record exit $status"; ls -la out/otlp
