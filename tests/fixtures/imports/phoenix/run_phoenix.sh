set -u
cd ~/tl-step2
rm -rf phoenix-home && mkdir -p phoenix-home out/phoenix
export PHOENIX_WORKING_DIR=$HOME/tl-step2/phoenix-home PHOENIX_PORT=6106 PHOENIX_GRPC_PORT=4327 PHOENIX_HOST=127.0.0.1 PHOENIX_TELEMETRY_ENABLED=false DO_NOT_TRACK=1
nice -n 10 venv-phoenix/bin/phoenix serve > phoenix-server.log 2>&1 &
SERVER=$!
echo "server pid $SERVER"
for i in $(seq 1 90); do curl -sf http://127.0.0.1:6106/healthz >/dev/null && break; sleep 2; done
nice -n 10 venv-phoenix/bin/python record_phoenix.py out/phoenix; status=$?
kill $SERVER; wait $SERVER 2>/dev/null
echo "record exit $status"
