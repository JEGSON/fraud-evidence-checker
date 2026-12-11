"""Sample staging health and the missing-channel contract through replacement."""

import argparse
from collections import Counter
from pathlib import Path
from time import monotonic, sleep

from check_api import CASES, http_response


def probe(url, case):
    try:
        status, body = http_response(url, case, timeout=0.35)
    except OSError:
        return "connection-error-or-timeout"
    except ValueError:
        return "invalid-JSON"
    if (status, body) == (case.status, case.body):
        return "pass"
    return f"HTTP-{status}-body-or-status-mismatch"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("done_file", type=Path)
    args = parser.parse_args()
    health, _, missing, _ = CASES
    started = monotonic()
    counts = Counter()
    previous = None
    print(f"Monitor: {args.url}; 0.20 s sleep between samples; per-request timeout 0.35 s", flush=True)
    while not args.done_file.exists() and monotonic() - started < 100:
        health_state = probe(args.url, health)
        case_state = probe(args.url, missing) if health_state == "pass" else "not-checked"
        state = (health_state, case_state)
        counts[state] += 1
        if state != previous:
            print(f"+{monotonic() - started:7.3f} s | health={health_state} missing-channel={case_state}", flush=True)
            previous = state
        sleep(0.20)
    print(f"Monitor summary: {sum(counts.values())} samples in {monotonic() - started:.3f} s", flush=True)
    for (h, c), n in counts.items():
        print(f"  {n} samples | health={h} missing-channel={c}", flush=True)


if __name__ == "__main__":
    main()
