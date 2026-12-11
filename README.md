# Lloyds fraud evidence checker

I built this prototype to check whether a fraud case has the evidence a specialist needs to start a review. It checks four fields in a JSON record: case ID, amount in pounds, transaction channel and review status. The project also includes a separate experiment in ranking transactions for review and a local release and rollback demo.

## Run the checker (Section 3)

Start Docker Desktop, then run these commands from the project root.

```sh
docker compose up --build -d --wait
curl -sS -i http://127.0.0.1:18080/health

for fixture in complete.json missing-channel.json malformed.json; do
  curl -sS -w '\nHTTP %{http_code}\n' \
    -H 'Content-Type: application/json' \
    --data-binary "@examples/$fixture" \
    http://127.0.0.1:18080/cases/check
done

docker compose logs --tail=30 worker
```

The health check should return HTTP 200 with `{"status":"ok"}`. If port 18080 is busy, set `FRAUD_CHECKER_HOST_PORT` before starting Compose and use that port in the curl commands.

| Example | Expected response |
| --- | --- |
| `complete.json` | HTTP 200, `ready_for_review`, with no missing fields |
| `missing-channel.json` | HTTP 200, `missing_evidence`, with `transaction_channel` listed |
| `malformed.json` | HTTP 400 with an error message |

The requests use synthetic examples from [`examples/`](examples/). Blank text counts as missing. A supplied amount must be positive and finite. The worker logs the HTTP status, outcome and elapsed time for each completed check. The logs omit case IDs and transaction details.

In Step 5, all three examples returned the expected results. I also stopped the worker during an upload. The client received a broken pipe. After restarting the worker, the health check returned HTTP 200 and submitting the same case again returned `ready_for_review`. [Test notes](evidence/steps-4-5.md#step-5--fixture-retest) · [Terminal output](evidence/terminal-output.txt) · [Checker diagram](evidence/fraud-evidence-workflow.png)

## Reproduce the scoring experiment (Section 4)

I used version 3 of the ULB and Worldline credit card fraud dataset. It contains 284,807 transactions, including 492 labelled as fraud. The model uses the 28 anonymised components and `Amount`. I used `Time` to split the data in chronological order and `Class` as the outcome. The dataset lacks cardholder and case IDs, and the original fields behind the components are undocumented. The raw CSV and held-out feature values are downloaded or generated locally. [Dataset](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud) · [Database licence](https://opendatacommons.org/licenses/odbl/1-0/) · [Contents licence](https://opendatacommons.org/licenses/dbcl/1-0/)

From the project root, run the following with Python 3.12.

```sh
cd section4_ml
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p data evidence
curl --fail --location --output data/creditcard-benchmark.zip \
  'https://www.kaggle.com/api/v1/datasets/download/mlg-ulb/creditcardfraud?datasetVersionNumber=3'
unzip -p data/creditcard-benchmark.zip creditcard.csv > data/creditcard.csv
.venv/bin/python dataset.py
.venv/bin/python train.py | tee evidence/train-output.txt
XDG_CACHE_HOME="$PWD/.venv/cache" MPLCONFIGDIR="$PWD/.venv/matplotlib-cache" .venv/bin/python plot_results.py
XDG_CACHE_HOME="$PWD/.venv/cache" MPLCONFIGDIR="$PWD/.venv/matplotlib-cache" .venv/bin/python make_workflow.py
.venv/bin/python score.py --input data/held_out_features.json --benchmark 1000
```

I kept the earliest row for each repeated set of predictor values and split the remaining rows roughly 60/20/20 by time. The run used seed 7333. I fitted the logistic regression on the training set and chose the threshold with the best validation F1. On the test set, the model flagged 69 transactions for priority review, including 51 of the 74 frauds. The other 23 frauds stayed in ordinary review. The scorer can use the saved JSON model with Python’s standard library once an input file is available. [Data audit and CSV checksum](section4_ml/evidence/data-audit.json) · [Full results](section4_ml/evidence/results.md)

## Run the staging demo (Section 5)

From the project root, with Docker Desktop running and Python 3.12 installed:

```sh
python3.12 -m venv devops/.work/venv
devops/.work/venv/bin/python -m pip install -r requirements.txt
PYTHON_BIN="$PWD/devops/.work/venv/bin/python" bash devops/run_demo.sh 18081
```

Use another free local port if 18081 is busy. The script creates a separate Compose project and leaves the restored release running.

GitHub Actions runs the same checks on pull requests and pushes to `main`. On `main`, it also deploys the tested image to temporary staging on the runner. The first faulty release failed the missing-channel test before an image was built. The second passed CI and the staging health check, then gave the wrong answer for the missing-channel case. The deploy script restored the tested image and all four checks passed. [Release workflow](.github/workflows/release-checks.yml) · [Hosted run](https://github.com/JEGSON/fraud-evidence-checker/actions/runs/48804162961) · [Staging results and local screenshots](evidence/section5/release-results.md)
