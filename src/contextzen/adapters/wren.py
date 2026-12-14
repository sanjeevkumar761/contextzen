"""Wren Cloud SQL generation plus narrowly validated, read-only demo SQLite queries."""

import asyncio
import json
import os
import sqlite3
import time
from copy import copy
from datetime import date
from pathlib import Path

import httpx
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from contextzen.models import AppError, Principal, Report, ReportsInput, SourceError, WrenConfig

COLUMNS = (
    "report_id",
    "title",
    "subject",
    "published_at",
    "publisher",
    "document_id",
    "collection",
    "access_group",
)


def literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def approved_sql(request: ReportsInput, principal: Principal, as_of: date) -> str:
    groups = ", ".join(literal(value) for value in principal.groups)
    collections = ", ".join(literal(value) for value in principal.collections)
    return (
        f"SELECT {', '.join(COLUMNS)} FROM approved_reports "
        f"WHERE subject = {literal(request.subject)} "
        f"AND published_at <= {literal(as_of.isoformat())} "
        f"AND collection IN ({collections}) AND access_group IN ({groups}) "
        f"ORDER BY published_at DESC, report_id ASC LIMIT {request.limit}"
    )


def canonical(sql: str) -> str:
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except ParseError as error:
        raise AppError("Wren generated invalid SQLite SQL.") from error
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise AppError("Only one approved SELECT statement is allowed.")
    statement = statements[0]
    for identifier in statement.find_all(exp.Identifier):
        identifier.set("quoted", False)
    return statement.sql(dialect="sqlite", normalize=True)


def validate_sql(sql: str, request: ReportsInput, principal: Principal, as_of: date) -> str:
    # Intentionally reject alternative query shapes rather than guess equivalence.
    expected = approved_sql(request, principal, as_of)
    if canonical(sql) != canonical(expected):
        raise AppError("Generated SQL does not match the approved scoped report-list query.")
    return expected


def execute_readonly(database: Path, sql: str) -> list[Report]:
    deadline = time.monotonic() + 5
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)

    def authorize(
        action: int, arg1: str | None, arg2: str | None, db: str | None, source: str | None
    ) -> int:
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ and (
            arg1 == "approved_reports" or (arg1 == "reports" and source == "approved_reports")
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    try:
        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(authorize)
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        connection.row_factory = sqlite3.Row
        rows = connection.execute(sql).fetchmany(6)
        if len(rows) > 5:
            raise AppError("Query exceeded the five-report MVP limit.")
        return [Report.model_validate(dict(row)) for row in rows]
    finally:
        connection.close()


class WrenAnalytics:
    def __init__(
        self, config: WrenConfig, principal: Principal, database: Path, as_of: date
    ) -> None:
        self.config = config
        self.principal = principal
        self.database = database
        self.as_of = as_of
        self.key = os.environ.get(config.api_key_env)
        project = os.environ.get(config.project_id_env)
        if not self.key or not project or not project.isdecimal() or int(project) < 1:
            raise AppError("Set WREN_API_KEY and WREN_PROJECT_ID (positive integer) for live mode.")
        self.project_id = int(project)
        if not config.endpoint.startswith("https://"):
            raise AppError("Wren endpoint must use HTTPS.")
        if not database.is_file():
            raise AppError("Missing SQLite demo database. Run contextzen seed first.")

    def scoped(self, principal: Principal) -> "WrenAnalytics":
        scoped = copy(self)
        scoped.principal = principal
        return scoped

    async def query(self, request: ReportsInput) -> tuple[list[Report], str]:
        expected = approved_sql(request, self.principal, self.as_of)
        question = (
            "Generate SQLite SQL for this report metadata request. "
            "Return this exact query shape, including column order, predicates, "
            "sort order, and limit. Do not alter string literal values. "
            "Do not execute the query. Required query: "
            + expected
            + "\nRequest metadata: "
            + json.dumps(request.model_dump())
        )
        async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
            response = await client.post(
                self.config.endpoint,
                headers={"Authorization": f"Bearer {self.key}"},
                json={"projectId": self.project_id, "question": question},
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as error:
                raise SourceError("Wren returned invalid JSON.") from error
        if not isinstance(payload, dict) or not isinstance(payload.get("sql"), str):
            raise SourceError(
                "Wren returned no SQL; generation was refused or its contract changed."
            )
        try:
            sql = validate_sql(payload["sql"], request, self.principal, self.as_of)
        except AppError as error:
            raise SourceError("Wren returned SQL outside the approved query contract.") from error
        return await asyncio.to_thread(execute_readonly, self.database, sql), sql
