"""LLM Wiki — the Domain Knowledge wiki as a first-class, typed knowledge base.

Docs live as Markdown under `simulation/knowledge_wiki/` (the simulation layer,
swappable for a real Confluence/SharePoint export later); this package is the
engine that reads them: frontmatter contract, `[[wikilink]]` graph, index
rendering and lint. Retrieval on top of it lives in `backend/app/rag/`.
"""
