"""Entry point: `python -m backend.scripts.wiki_lint` (exit 1 on errors)."""

import sys

from backend.app.wiki.lint import format_report, lint_wiki


def main() -> int:
    issues = lint_wiki()
    print(format_report(issues))
    return 1 if any(i.severity == "error" for i in issues) else 0


if __name__ == "__main__":
    sys.exit(main())
