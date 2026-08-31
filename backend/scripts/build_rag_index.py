"""Entry point: `python -m backend.scripts.build_rag_index`"""

import backend.app.core.bootstrap  # noqa: F401  (must run before numpy/pandas import)
from backend.app.rag.ingest import build_index


def main() -> None:
    n = build_index()
    print(f"Indexed {n} knowledge chunks into {'.'.join(['simulation', 'rag_index'])}")


if __name__ == "__main__":
    main()
