"""Stage 9: compare evaluation metrics.json files from separate provider/model runs.

Example:
  python scripts/compare_evaluations.py reports/run-a/metrics.json reports/run-b/metrics.json --out reports/comparison.md
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.report_comparison import compare_reports, render_comparison_markdown  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", help="paths to metrics.json files (at least two)")
    parser.add_argument("--out", default="reports/evaluation-comparison.md")
    args = parser.parse_args(argv)
    try:
        rows = compare_reports(args.reports)
        markdown = render_comparison_markdown(rows)
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown, encoding="utf-8")
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 2
    print(f"Compared {len(rows)} runs. Wrote {output}")
    for row in rows:
        marker = "MOCK - NOT AI" if row["is_mock"] else ("OFFICIAL" if row["official"] else "exploratory")
        print(f"  {row['provider']}/{row['model']}: {marker}; analysed={row['analysed']}; "
              f"category F1={row['category_macro_f1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
