"""python.run — LOCAL. Deliberately NOT a free-form exec() of arbitrary code
(that would be an obvious command-injection / RCE hole for an LLM-driven
tool). Instead it runs one of a small allowlisted pandas "recipes" against an
artifact DataFrame — this still demonstrates the Tool from the catalog
without the security risk of executing model-authored code."""

from __future__ import annotations

import pandas as pd

from backend.app.tools.base import ToolContext, ToolResult, tool

RECIPES = {"describe", "value_counts", "corr", "mean_std"}


@tool("python.run", location="LOCAL", approval="auto",
      description="Python 스크립트 실행 (허용된 pandas recipe만 실행 — 임의 코드 실행 금지)")
def run(ctx: ToolContext, df: pd.DataFrame, recipe: str, column: str | None = None) -> ToolResult:
    if recipe not in RECIPES:
        raise ValueError(f"Unknown recipe '{recipe}'. Allowed: {sorted(RECIPES)}")

    if recipe == "describe":
        out = df.describe(include="all")
    elif recipe == "value_counts":
        if not column:
            raise ValueError("column is required for value_counts")
        out = df[column].value_counts().to_frame("count")
    elif recipe == "corr":
        out = df.select_dtypes("number").corr()
    elif recipe == "mean_std":
        out = df.select_dtypes("number").agg(["mean", "std"])

    return ToolResult(summary=f"python.run recipe='{recipe}' executed on {len(df)} rows", data=out)
