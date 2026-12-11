# COM7333 Lloyds fraud-evidence checker — Steps 4 and 5

## Verified retest — 10 December 2026

Commands ran in the VS Code terminal. Docker Engine 29.0.1 rebuilt the worker with `docker compose up --build -d --wait`. `docker compose ps` showed `fraud-evidence-checker-worker-1` as `Up 24 seconds (healthy)` on `127.0.0.1:18080`. `curl -i http://127.0.0.1:18080/health` returned `HTTP/1.1 200 OK` and `{"status":"ok"}`. A repeated health check with curl’s `%{time_total}` took 0.005521 s. All timings below are single local observations.

[Deployment screenshot](deployment.jpg) · [Fixture and recovery screenshot](test-and-recovery.jpg) · [Full fixture and recovery terminal output](terminal-output.txt)

### Step 4 — Request monitoring

After adding request logging, `docker compose logs --tail=30 worker` showed the following completion lines. Each gives the HTTP status, outcome and server elapsed time, including the time spent reading the request. The log lines contain no case identifiers or transaction details.

```text
worker-1  | [2026-12-10 22:17:51,962] INFO in app: case_check finished http_status=200 outcome=ready_for_review duration_ms=3.206
worker-1  | [2026-12-10 22:17:51,975] INFO in app: case_check finished http_status=200 outcome=missing_evidence duration_ms=0.506
worker-1  | [2026-12-10 22:17:51,986] INFO in app: case_check finished http_status=400 outcome=request_error duration_ms=0.560
```

### Step 5 — Fixture retest

The three fixtures were submitted again with the curl loop in the original run below.

| Fixture | Expected | Observed | Local client time |
| --- | --- | --- | ---: |
| `complete.json` | HTTP 200, `ready_for_review` | HTTP 200, `ready_for_review`, empty `missing_fields` | 0.008513 s |
| `missing-channel.json` | HTTP 200, `missing_evidence`, `transaction_channel` missing | HTTP 200, `missing_evidence`, `missing_fields: ["transaction_channel"]` | 0.004057 s |
| `malformed.json` | HTTP 400 with an explanatory error | HTTP 400, “Send one JSON object with Content-Type application/json.” | 0.003087 s |

### Step 5 — Stop during a request and retry

```sh
curl -sS --limit-rate 1 --max-time 25 -w '\nHTTP %{http_code} | %{time_total}s\n' \
  -H 'Content-Type: application/json' --data-binary @examples/complete.json \
  http://127.0.0.1:18080/cases/check > .lab-in-flight.txt 2>&1 &
caller=$!
# Wait for a new “case_check started” line in docker compose logs worker.
# Confirm the same curl process is still active with kill -0 "$caller".
docker compose stop worker
wait "$caller"
printf 'In-flight curl exit code: %s\n' "$?"
cat .lab-in-flight.txt
curl -sS -i --max-time 3 -w '\nHTTP %{http_code} | %{time_total}s\n' http://127.0.0.1:18080/health
printf 'Stopped-worker health curl exit code: %s\n' "$?"
docker compose up -d --wait
docker compose ps
curl -sS -i -w '\nHTTP %{http_code} | %{time_total}s\n' http://127.0.0.1:18080/health
curl -sS -w '\nHTTP %{http_code} | %{time_total}s\n' \
  -H 'Content-Type: application/json' --data-binary @examples/complete.json \
  http://127.0.0.1:18080/cases/check
```

- The new `case_check started` line confirmed the handler had begun while curl was still sending the body. After the stop, curl reported `Send failure: Broken pipe`, exit `55`, after 3.004942 s. Curl displayed `HTTP 000` because it received no HTTP response. Docker reported the container as `exited`, process exit `137`, `OOMKilled=false`.
- A separate health probe while the worker was stopped failed to connect, with curl exit `7` after 0.000138 s.
- Compose restarted the worker and reported it healthy. Health returned HTTP 200 and `{"status":"ok"}` in 0.002606 s. A fresh submission of `complete.json` returned HTTP 200, `ready_for_review` and an empty `missing_fields` in 0.003333 s. The worker was left running.

**Reflection.** A specialist can use the checker to identify missing fields before assessing the evidence. In this run, the interrupted upload gave the caller no result. Restart restored service and the caller obtained a result on resubmission. The test interrupted the body upload. Behaviour after the entire body arrives or during a state-changing operation remains untested.

## Original run and port-conflict fix

Project: `fraud-evidence-checker`. Confirmed `app.py`, `compose.yaml` and `examples/` exist. Docker Engine reported 29.0.1. All curl timings below are single local observations of client-side total time, not performance benchmarks.

### Step 4 — Deploy and monitor

- `docker compose up --build -d --wait`: image built, but deployment exited 1 with `listen tcp4 127.0.0.1:8080: bind: address already in use`. `docker compose ps -a` showed the worker as `Created`. `lsof -nP -iTCP:8080 -sTCP:LISTEN` identified a Java listener. No health request was sent to that unrelated listener.
- Added `compose.override.yaml` to publish `127.0.0.1:18080` to the unchanged container port 8080. Repeating the deploy command succeeded. `docker compose ps` showed `fraud-evidence-checker-worker-1` as `Up 12 seconds (healthy)`, with `127.0.0.1:18080->8080/tcp`.
- `curl -i -w '\nTotal %{time_total}s\n' http://127.0.0.1:18080/health`: expected HTTP 200 and an OK body; observed `HTTP/1.1 200 OK`, `{"status":"ok"}`, in 0.003057 s.
- `docker compose logs --tail=30 worker`: Gunicorn 23.0.0 startup, listening address, sync worker and worker boot. The same startup lines remained after the fixture requests: these logs did not show individual requests or durations.

### Step 5 — Fixture behaviour

```sh
for fixture in complete.json missing-channel.json malformed.json; do
  curl -sS -w '\nHTTP %{http_code} | %{time_total}s\n' \
    -H 'Content-Type: application/json' \
    --data-binary "@examples/$fixture" \
    http://127.0.0.1:18080/cases/check
done
```

| Fixture | Expected | Observed | Local time |
| --- | --- | --- | ---: |
| complete.json | 200, ready_for_review | 200, ready_for_review; missing_fields: []; “All required fields are present.” | 0.027490 s |
| missing-channel.json | 200, missing_evidence; transaction_channel missing | 200, missing_evidence; missing_fields: ["transaction_channel"]; “Required fields are missing.” | 0.002824 s |
| malformed.json | 400, explanatory error | 400; “Send one JSON object with Content-Type application/json.” | 0.009251 s |

### Step 5 — Recovery

```sh
docker compose stop worker
curl -sS -i --max-time 3 -w '\nHTTP %{http_code} | %{time_total}s\n' http://127.0.0.1:18080/health
printf 'Stopped-worker curl exit code: %s\n' "$?"
docker compose up -d --wait
docker compose ps
curl -sS -i -w '\nTotal %{time_total}s\n' http://127.0.0.1:18080/health
curl -sS -w '\nHTTP %{http_code} | %{time_total}s\n' \
  -H 'Content-Type: application/json' --data-binary @examples/complete.json \
  http://127.0.0.1:18080/cases/check
```

- Stopped: curl could not connect, exit 7 after 0.000203 s. The write-out displayed HTTP 000 because no HTTP response was received; this was not HTTP 500 or a three-second timeout.
- Restarted: Compose reported healthy; `ps` showed `Up 10 seconds (healthy)`. Health returned HTTP 200 and `{"status":"ok"}` in 0.003156 s. A fresh complete request returned HTTP 200, `ready_for_review`, and no missing fields in 0.003391 s. The worker was left running.

**Reflection:** These fixtures show that the checker can flag missing evidence and reject malformed input before specialist review. “Ready for review” means the required fields are present, not that the evidence is accurate or that fraud is established. Manual restart restored service for new requests; the test did not stop the worker during an active request, so it says nothing about whether that request would finish, be lost, or be safe to retry.
