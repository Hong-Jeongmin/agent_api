import backend.app.core.bootstrap  # noqa: F401,E402  (must run before numpy/pandas import)

import os
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("ANTHROPIC_API_KEY", "")  # force FakeLLMClient in tests

from backend.app.core import db as db_module
from backend.app.core.config import get_settings
from backend.app.core.db import Thread
from backend.app.orchestrator import graph as graph_module


@pytest.fixture()
def session(tmp_path, monkeypatch):
    """Fresh isolated hub.sqlite (and LangGraph checkpoint db) per test —
    never touches the real hub_db/."""
    settings = get_settings()
    monkeypatch.setattr(settings, "hub_db_path", tmp_path / "hub_test.sqlite")
    db_module._engine = None
    db_module._SessionLocal = None
    db_module.init_db()
    graph_module._graph = None  # rebuild so the SqliteSaver lands in tmp_path too
    s = db_module.get_session()
    yield s
    s.close()
    # a test that rebuilt the RAG index under a monkeypatched dir must not leak
    # that index (held in a module singleton) into the next test
    from backend.app.rag import vector_store as vs_module
    vs_module._store = None


@pytest.fixture()
def thread(session):
    t = Thread(title="Test Thread")
    session.add(t)
    session.commit()
    return t
