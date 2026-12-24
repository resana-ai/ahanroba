import json
import sys
from pathlib import Path

COLORS = ((90.0, "16A34A"), (85.0, "38BDF8"), (75.0, "FF9A4D"), (0.0, "FF5C47"))


def badge(report: Path) -> dict[str, object]:
    rate = float(json.loads(report.read_text(encoding="utf-8"))["totals"]["percent_covered"])
    color = next(c for floor, c in COLORS if rate >= floor)
    return {
        "schemaVersion": 1,
        "label": "coverage",
        "message": f"{rate:.0f}%",
        "color": color,
        "labelColor": "0B1020",
        "style": "flat-square",
    }


def main(argv: list[str]) -> int:
    source = Path(argv[1] if len(argv) > 1 else "coverage.json")
    sys.stdout.write(json.dumps(badge(source)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
