"""Importing this package registers every tool into TOOL_REGISTRY."""

from backend.app.tools import (  # noqa: F401
    case_history_tools,
    chart_tools,
    data_export_tools,
    data_import_tools,
    db_write_tools,
    file_tools,
    knowledge_tools,
    lot_history_tools,
    ontology_tools,
    pattern_tools,
    python_tools,
    report_tools,
    stdf_tools,
    tester_tools,
    wafermap_tools,
    yield_db_tools,
)
from backend.app.tools.base import TOOL_REGISTRY  # noqa: F401
