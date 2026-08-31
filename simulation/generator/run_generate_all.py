"""Entry point: `python -m simulation.generator.run_generate_all`

Builds the fake fab data (REMOTE Yield DB + LOCAL STDF parquet) and the
Knowledge wiki Markdown docs. Does NOT build the RAG vector index — that is
a backend-side step (backend/scripts/build_rag_index.py) since it depends on
the embedding stack living in backend/requirements.
"""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from simulation.generator import fab_data_generator, knowledge_docs_generator


def main() -> None:
    print("=== Generating fake fab data (REMOTE yield_db + LOCAL stdf parquet) ===")
    fab_data_generator.main()
    print("\n=== Generating knowledge wiki markdown docs ===")
    knowledge_docs_generator.main()
    print("\nDone. Next: run `python -m backend.scripts.build_rag_index` from the backend env.")


if __name__ == "__main__":
    main()
