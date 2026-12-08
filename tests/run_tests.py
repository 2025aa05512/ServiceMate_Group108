"""
tests/run_tests.py
------------------
Simple test runner for ServiceMate.

How to use:
1. Make sure the database is seeded.
2. Run:  python -m tests.run_tests
3. The script prints each test case and waits for you to
   paste the actual agent reply (or you can later automate it).

You can also use it just to list / filter test cases.
"""

import json
import os
from typing import List, Dict


TEST_CASES_PATH = os.path.join(os.path.dirname(__file__), "test_cases.json")


def load_test_cases() -> List[Dict]:
    """Load all test cases from JSON."""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def filter_by_category(cases: List[Dict], category: str) -> List[Dict]:
    """Return only the cases that belong to a given category."""
    return [c for c in cases if c.get("category") == category]


def print_test_case(case: Dict):
    """Pretty-print one test case."""
    print("=" * 70)
    print(f"Test ID     : {case['id']}")
    print(f"Category    : {case['category']}")
    print(f"Input       : {case['input']}")
    print(f"Expected    : {case['expected']}")
    if case.get("notes"):
        print(f"Notes       : {case['notes']}")
    print("-" * 70)


def interactive_run(cases: List[Dict] = None):
    """
    Interactive mode:
    - Shows one test case at a time
    - You paste the real reply from ServiceMate
    - You mark it as PASS / FAIL
    """
    if cases is None:
        cases = load_test_cases()

    results = []
    print(f"\nLoaded {len(cases)} test cases.\n")

    for case in cases:
        print_test_case(case)
        actual = input("Paste the actual agent reply (or press Enter to skip):\n> ").strip()

        if not actual:
            print("→ Skipped\n")
            results.append({"id": case["id"], "status": "skipped"})
            continue

        verdict = input("Is this PASS or FAIL? (p/f): ").strip().lower()
        status = "pass" if verdict.startswith("p") else "fail"
        results.append({
            "id": case["id"],
            "category": case["category"],
            "status": status,
            "actual": actual[:200]
        })
        print(f"→ Marked as {status.upper()}\n")

    # Summary
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = sum(1 for r in results if r["status"] == "fail")
    skipped = sum(1 for r in results if r["status"] == "skipped")

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"Total   : {len(results)}")
    print(f"Passed  : {passed}")
    print(f"Failed  : {failed}")
    print(f"Skipped : {skipped}")
    if passed + failed > 0:
        print(f"Success rate (of attempted): {passed / (passed + failed) * 100:.1f}%")
    print("=" * 70)

    # Optionally save results
    out_path = os.path.join(os.path.dirname(__file__), "test_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {out_path}")


def list_categories():
    """Show how many test cases exist per category."""
    cases = load_test_cases()
    from collections import Counter
    counts = Counter(c["category"] for c in cases)
    print("\nTest cases by category:")
    for cat, cnt in sorted(counts.items()):
        print(f"  {cat:20s} : {cnt}")
    print(f"\nTotal: {len(cases)}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "list":
        list_categories()
    elif len(sys.argv) > 1 and sys.argv[1] == "category":
        # Example: python -m tests.run_tests category missing_details
        cat = sys.argv[2] if len(sys.argv) > 2 else None
        cases = load_test_cases()
        if cat:
            cases = filter_by_category(cases, cat)
        interactive_run(cases)
    else:
        # Default: run all interactively
        interactive_run()