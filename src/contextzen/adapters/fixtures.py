"""Reproducible source adapters; these do not simulate the agent or its reasoning."""

import re
from datetime import date
from typing import Protocol

from contextzen.models import (
    AppError,
    Document,
    Fixture,
    Principal,
    Report,
    ReportsInput,
    SearchInput,
    SourceError,
)


class Documents(Protocol):
    def scoped(self, principal: Principal) -> "Documents": ...

    async def read(self, document_id: str) -> list[Document]: ...

    async def search(self, request: SearchInput) -> list[Document]: ...


class Analytics(Protocol):
    def scoped(self, principal: Principal) -> "Analytics": ...

    async def query(self, request: ReportsInput) -> tuple[list[Report], str]: ...


def visible_report(report: Report, principal: Principal, as_of: date) -> bool:
    return (
        report.access_group in principal.groups
        and report.collection in principal.collections
        and report.published_at <= as_of
    )


class FixtureDocuments:
    def __init__(
        self, fixture: Fixture, principal: Principal, top_k: int, as_of: date, *, fail: bool = False
    ) -> None:
        self.fixture = fixture
        self.principal = principal
        self.top_k = top_k
        self.as_of = as_of
        self.fail = fail

    def scoped(self, principal: Principal) -> "FixtureDocuments":
        return FixtureDocuments(
            self.fixture, principal, self.top_k, self.as_of, fail=self.fail
        )

    def _visible(self, document: Document) -> bool:
        return (
            bool(set(document.allowed_groups) & set(self.principal.groups))
            and document.collection in self.principal.collections
            and document.published_at <= self.as_of
        )

    async def read(self, document_id: str) -> list[Document]:
        if self.fail:
            raise SourceError("Document source unavailable (injected fixture failure).")
        found = [d for d in self.fixture.documents if d.id == document_id and self._visible(d)]
        if not found:
            raise AppError("Document unavailable or access denied.")
        return found

    async def search(self, request: SearchInput) -> list[Document]:
        if self.fail:
            raise SourceError("Document source unavailable (injected fixture failure).")
        if request.since and request.since > self.as_of:
            raise AppError("Search start date is later than the configured as-of date.")
        documents = [
            d
            for d in self.fixture.documents
            if self._visible(d)
            and d.subject.casefold() == request.subject.casefold()
            and (request.since is None or d.published_at >= request.since)
        ]
        words = set(re.findall(r"\w+", request.query.lower()))
        documents.sort(
            key=lambda d: (
                -d.published_at.toordinal(),
                -len(words & set(re.findall(r"\w+", d.content.lower()))),
                d.id,
            )
        )
        return documents[: self.top_k]


class FixtureAnalytics:
    def __init__(
        self, fixture: Fixture, principal: Principal, as_of: date, *, fail: bool = False
    ) -> None:
        self.fixture = fixture
        self.principal = principal
        self.as_of = as_of
        self.fail = fail

    def scoped(self, principal: Principal) -> "FixtureAnalytics":
        return FixtureAnalytics(self.fixture, principal, self.as_of, fail=self.fail)

    async def query(self, request: ReportsInput) -> tuple[list[Report], str]:
        if self.fail:
            raise SourceError("Report catalog unavailable (injected fixture failure).")
        rows = [
            row
            for row in self.fixture.reports
            if visible_report(row, self.principal, self.as_of)
            and row.subject.casefold() == request.subject.casefold()
        ]
        rows.sort(key=lambda row: (-row.published_at.toordinal(), row.report_id))
        return (
            rows[: request.limit],
            "Fixture filter, date DESC / report_id ASC; no Wren or SQL call.",
        )
