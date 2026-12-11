"""Exercise the same fixture contract against Flask source or a live worker."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


FIXTURES = Path(__file__).resolve().parents[1] / "examples"


@dataclass(frozen=True)
class Case:
    name: str
    path: str
    status: int
    body: dict
    fixture: str | None = None

    @property
    def method(self):
        return "POST" if self.fixture else "GET"

    def payload(self):
        return (FIXTURES / self.fixture).read_bytes() if self.fixture else None


CASES = (
    Case("health", "/health", 200, {"status": "ok"}),
    Case("complete", "/cases/check", 200, {
        "case_id": "DEMO-001", "missing_fields": [],
        "reason": "All required fields are present.", "status": "ready_for_review",
    }, "complete.json"),
    Case("missing-channel", "/cases/check", 200, {
        "case_id": "DEMO-001", "missing_fields": ["transaction_channel"],
        "reason": "Required fields are missing.", "status": "missing_evidence",
    }, "missing-channel.json"),
    Case("malformed", "/cases/check", 400, {
        "error": "Send one JSON object with Content-Type application/json.",
    }, "malformed.json"),
)


def http_response(base_url, case, timeout=2):
    headers = {"Content-Type": "application/json"} if case.fixture else {}
    request = Request(base_url.rstrip("/") + case.path, method=case.method,
                      data=case.payload(), headers=headers)
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.loads(response.read())


def check(invoke, cases):
    failed = 0
    for case in cases:
        try:
            status, body = invoke(case)
        except (OSError, ValueError) as error:
            print(f"FAIL {case.name}: {type(error).__name__}: {error}", flush=True)
            failed += 1
            continue
        if (status, body) == (case.status, case.body):
            print(f"PASS {case.name}: HTTP {status} {json.dumps(body, sort_keys=True)}", flush=True)
        else:
            print(f"FAIL {case.name}: expected HTTP {case.status} {json.dumps(case.body, sort_keys=True)}",
                  flush=True)
            print(f"  observed HTTP {status} {json.dumps(body, sort_keys=True)}", flush=True)
            failed += 1
    print(f"Contract checks: {len(cases) - failed}/{len(cases)} passed", flush=True)
    return int(failed > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--source", type=Path)
    target.add_argument("--url")
    parser.add_argument("--only", choices=[case.name for case in CASES])
    args = parser.parse_args()
    cases = [case for case in CASES if args.only is None or args.only == case.name]
    if args.url:
        return check(lambda case: http_response(args.url, case), cases)

    sys.path.insert(0, str(args.source.resolve()))
    from app import app

    app.config["TESTING"] = True
    with app.test_client() as client:
        def flask_response(case):
            headers = {"Content-Type": "application/json"} if case.fixture else {}
            response = client.open(case.path, method=case.method, data=case.payload(), headers=headers)
            return response.status_code, response.get_json()

        return check(flask_response, cases)


if __name__ == "__main__":
    sys.exit(main())
