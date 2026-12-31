"""Check a second, unfiltered Bandit report against existing reviewed exceptions."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# No new suppressions are allowed. Removing an existing one is fine.
REVIEWED = {
    ("app/config.py", "B104"): "Container bind address",
    ("app/demo_dunder_mifflin.py", "B105"): "Documented demo-only login",
    ("app/emailer.py", "B310"): "Fixed SendGrid HTTPS endpoint",
    ("app/routers/ui.py", "B704"): "Individually escaped link fragments",
}


def check(report: dict) -> None:
    if report["errors"] or not report["metrics"]["_totals"]["loc"]:
        raise ValueError("Incomplete Bandit scan")
    seen = set()
    for result in report["results"]:
        path = Path(result["filename"])
        rule = result["test_id"]
        line = result["line_number"]
        key = (path.as_posix(), rule)
        if key not in REVIEWED or key in seen:
            raise ValueError(f"Unreviewed finding {rule} in {path} at {line}")
        source = path.read_text(encoding="utf-8").splitlines()[line - 1]
        if f"# nosec {rule}" not in source:
            raise ValueError(f"Missing reviewed annotation for {rule} in {path} at {line}")
        seen.add(key)
        print(f"{path} {rule} ({REVIEWED[key]})")
    print(f"Verified {len(seen)} existing exceptions. No new ones.")


if __name__ == "__main__":
    check(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
