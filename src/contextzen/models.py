"""Small, explicit contracts shared by tools, adapters, and evaluations."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Principal(Model):
    id: str
    groups: list[str] = Field(min_length=1)
    collections: list[str] = Field(min_length=1)


class SearchFields(Model):
    id: str
    title: str
    content: str
    source_url: str
    groups: str
    collection: str
    subject: str
    published_at: str


class SearchConfig(Model):
    binding: Literal["operational-documents"]
    endpoint_env: str
    index_name: str
    fields: SearchFields
    top_k: int = Field(ge=1, le=10)


class WrenConfig(Model):
    binding: Literal["report-catalog"]
    endpoint: str
    api_key_env: str
    project_id_env: str
    database: str


class Limits(Model):
    max_tool_calls: int = Field(ge=1, le=50)
    request_timeout_seconds: int = Field(ge=1, le=300)


class ParallelConfig(Model):
    enabled: bool = False
    max_workers: int = Field(default=3, ge=2, le=3)
    max_total_tool_calls: int = Field(default=40, ge=1, le=100)
    worker_timeout_seconds: int = Field(default=60, ge=1, le=120)
    worker_max_tool_calls: int = Field(default=10, ge=1, le=20)


class Settings(Model):
    mode: Literal["fixture", "live"]
    fixture_file: str
    plugins: list[str] = Field(min_length=1)
    financial_fixture_file: str
    reference_date: date
    principal: Principal
    search: SearchConfig
    wren: WrenConfig
    limits: Limits
    parallel: ParallelConfig = Field(default_factory=ParallelConfig)


class Skill(Model):
    id: str
    description: str
    path: str


class Context(Model):
    id: str
    name: str
    summary: str
    when_to_use: str
    kind: Literal["document", "search", "analytics"]
    binding: Literal["operational-documents", "report-catalog", "company-financials"]
    document_id: str | None = None


class PluginManifest(Model):
    id: str
    name: str
    version: str
    description: str
    skills: list[Skill] = Field(min_length=1)
    context: str


class ContextCatalog(Model):
    contexts: list[Context]


class Report(Model):
    report_id: str
    title: str
    subject: str
    published_at: date
    publisher: str
    document_id: str
    collection: str
    access_group: str


class Document(Model):
    id: str
    title: str
    content: str
    source_url: str
    allowed_groups: list[str]
    collection: str
    subject: str
    published_at: date


class Fixture(Model):
    version: str
    as_of: date
    reports: list[Report]
    documents: list[Document]


class FinancialRow(Model):
    company: str
    period: str = Field(pattern=r"^\d{4}-Q[1-4]$")
    revenue: Decimal = Field(ge=0, allow_inf_nan=False)
    earnings: Decimal = Field(allow_inf_nan=False)
    currency: str
    unit: Literal["millions"]
    published_at: date
    collection: str
    access_group: str


class FinancialFixture(Model):
    version: str
    rows: list[FinancialRow]
    documents: list[Document]


class FinancialsInput(Model):
    context_id: Literal["company-financials"]
    company: str = Field(min_length=1, max_length=100)
    period: str = Field(pattern=r"^\d{4}-Q[1-4]$")
    comparison_period: str = Field(pattern=r"^\d{4}-Q[1-4]$")


class FinancialValues(Model):
    revenue: str
    earnings: str
    net_margin_percent: str | None


class FinancialComparison(Model):
    company: str
    period: str
    comparison_period: str
    currency: str
    unit: Literal["millions"]
    current: FinancialValues
    comparison: FinancialValues
    revenue_change: str
    revenue_change_percent: str | None
    earnings_change: str
    earnings_change_percent: str | None
    net_margin_change_pp: str | None


class LoadSkillInput(Model):
    skill_id: str


class ReadContextInput(Model):
    context_id: str


class SearchInput(Model):
    context_id: Literal["research-reports"]
    query: str = Field(min_length=1, max_length=1000)
    subject: str = Field(min_length=1, max_length=100)
    since: date | None = None


class ReportsInput(Model):
    context_id: Literal["report-catalog"]
    subject: str = Field(min_length=1, max_length=100)
    limit: int = Field(default=5, ge=1, le=5)


class ReadReportInput(Model):
    context_id: str
    report_document_id: str | None = None


class ResearchTask(Model):
    task_id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    profile: Literal["research", "financials", "counterevidence"]
    question: str = Field(min_length=1, max_length=2000)
    deliverable: str = Field(min_length=1, max_length=500)


class ParallelResearchInput(Model):
    tasks: list[ResearchTask] = Field(min_length=2, max_length=3)


class CitationClaim(Model):
    text: str
    evidence_refs: list[str] = Field(
        min_length=1,
        description="Exact doc:/query: evidence IDs returned by successful source tool calls.",
    )


class Answer(Model):
    """Public output; provenance validation does not establish semantic support."""

    as_of: date
    status: Literal["complete", "partial", "clarification", "unsupported"] = Field(
        description=(
            "complete: requested research delivered; partial: evidence-backed but incomplete "
            "or a source failed; clarification: scope is missing and no research claims can "
            "yet be made; unsupported: no applicable capability. Optional follow-up questions "
            "do not make an otherwise substantive answer a clarification."
        )
    )
    summary: str
    claims: list[CitationClaim] = Field(
        description=(
            "Source-supported research claims only. Tool failures belong in limitations, "
            "not claims. Use [] when no source evidence was retrieved."
        )
    )
    limitations: list[str]
    clarification_question: str | None
    report_ids: list[str] = Field(
        description=(
            "Exact report_id values, in order, from query_reports. "
            "Use [] for search-only assessments. Never put document IDs or evidence IDs here."
        )
    )
    assessment: Literal[
        "stabilizing", "deteriorating", "mixed", "insufficient_evidence", "not_applicable"
    ]
    financial_comparison: FinancialComparison | None = Field(
        description=(
            "Copy the exact comparison object from query_financials when used; "
            "otherwise null. Never calculate financial values yourself."
        )
    )


class AppError(Exception):
    """An expected, user-visible configuration, input, or source error."""


class SourceError(AppError):
    """A source operation failed, rather than returning an empty authorized result."""
