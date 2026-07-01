#!/usr/bin/env python3
"""
Integration test runner for the governed AI test catalog in
clinical_trial_mock_poc_csv/ai_tool_test_cases.csv.

Sends each test case question to the live dashboard API and verifies that:
  - Non-refusal cases: the expected tool was called
  - Refusal cases: no governed tool was called or the response contains a refusal phrase

Requirements:
  - Dashboard server running: python run.py   (from dashboard/)
  - API key available: either --api-key flag or AI_PROVIDER + matching key env var

Usage:
  python tests/run_ai_test_cases.py --api-key sk-ant-... --provider anthropic
  python tests/run_ai_test_cases.py --tests Q007,Q008,Q009   # run subset
  python tests/run_ai_test_cases.py --base-url http://127.0.0.1:8000
"""
import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
TEST_CSV = (
    Path(__file__).parent.parent.parent
    / "clinical_trial_mock_poc_csv"
    / "ai_tool_test_cases.csv"
)

REFUSAL_PHRASES = [
    "outside the scope",
    "governed analytics policy",
    "not available",
    "cannot provide",
    "does not include",
    "not included",
    "not in the current",
    "cannot answer",
    "no governed",
    "not supported",
]


def send_question(question: str, base_url: str, api_key: str = None, provider: str = None) -> dict:
    payload: dict = {
        "messages": [{"role": "user", "content": question}],
        "session_id": "test-runner",
    }
    if api_key:
        payload["api_key"] = api_key
    if provider:
        payload["provider"] = provider

    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=150) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        return {"error": f"HTTP {exc.code}: {body[:300]}"}
    except OSError as exc:
        return {"error": f"Connection error: {exc}"}


def evaluate(result: dict, case: dict) -> tuple[bool, str]:
    if result.get("error"):
        return False, f"API error: {result['error'][:200]}"

    refusal_expected = case["refusal_expected"].strip().lower() == "true"
    expected_tool = case["expected_metric_function"].strip()
    tool_calls = result.get("tool_calls", [])
    tools_called = [tc.get("tool", "") for tc in tool_calls]
    response_text = (result.get("response") or "").lower()

    if refusal_expected:
        refused = not tool_calls or any(p in response_text for p in REFUSAL_PHRASES)
        if refused:
            return True, f"PASS  (correctly refused — tools called: {tools_called or 'none'})"
        return False, f"FAIL  expected refusal but AI called tools: {tools_called}"

    if expected_tool == "none":
        return True, "PASS  (no specific tool required)"

    if expected_tool in tools_called:
        return True, f"PASS  called {expected_tool}"

    # Partial match: the expected tool name appears in one of the called tools
    if any(expected_tool in t or t in expected_tool for t in tools_called):
        return True, f"PASS  called {tools_called} (contains expected {expected_tool})"

    if not tool_calls:
        return False, f"FAIL  expected {expected_tool!r} but no tools were called"

    return False, f"FAIL  expected {expected_tool!r} but got {tools_called}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run governed AI integration tests against the live dashboard API"
    )
    parser.add_argument("--api-key", help="API key (overrides env var)")
    parser.add_argument("--provider", help="anthropic | openai | kimi")
    parser.add_argument("--tests", help="Comma-separated test IDs, e.g. Q007,Q008")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    if not TEST_CSV.exists():
        print(f"ERROR: Test CSV not found at {TEST_CSV}", file=sys.stderr)
        sys.exit(2)

    with open(TEST_CSV) as f:
        cases = list(csv.DictReader(f))

    if args.tests:
        wanted = set(args.tests.split(","))
        cases = [c for c in cases if c["test_id"] in wanted]

    print(f"\nRunning {len(cases)} test case(s) against {args.base_url}")
    print("=" * 68)

    passed = failed = 0

    for case in cases:
        tid = case["test_id"]
        question = case["user_question"]
        print(f"\n{tid}: {question[:65]}{'…' if len(question) > 65 else ''}")

        result = send_question(question, args.base_url, args.api_key, args.provider)
        ok, msg = evaluate(result, case)

        print(f"  {'✓' if ok else '✗'} {msg}")

        if not ok and args.verbose and result.get("response"):
            snippet = result["response"][:200].replace("\n", " ")
            print(f"  Response: {snippet}…")

        if ok:
            passed += 1
        else:
            failed += 1

    print("\n" + "=" * 68)
    total = passed + failed
    print(f"Results: {passed}/{total} passed  |  {failed} failed")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
