"""Direct Search APIs with mandatory group, collection, and as-of filtering."""

import asyncio
import os
import re
from collections.abc import Mapping
from copy import copy
from datetime import date, timedelta

from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient

from contextzen.models import AppError, Document, Principal, SearchConfig, SearchInput


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def security_filter(config: SearchConfig, principal: Principal, as_of: date) -> str:
    fields = config.fields
    for field in fields.model_dump().values():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field):
            raise AppError("Search field mapping must contain simple index field names.")
    if not principal.groups or not principal.collections:
        raise AppError("Search access requires trusted groups and collection grants.")
    groups = " or ".join(f"g eq {quote(group)}" for group in principal.groups)
    collections = " or ".join(
        f"{fields.collection} eq {quote(collection)}" for collection in principal.collections
    )
    return (
        f"({fields.groups}/any(g: {groups})) and ({collections}) "
        f"and {fields.published_at} lt {(as_of + timedelta(days=1)).isoformat()}T00:00:00Z"
    )


class AzureSearchDocuments:
    def __init__(self, config: SearchConfig, principal: Principal, as_of: date) -> None:
        endpoint = os.environ.get(config.endpoint_env)
        if not endpoint or not endpoint.startswith("https://"):
            raise AppError(f"Set {config.endpoint_env} to an HTTPS Azure AI Search endpoint.")
        self.config = config
        self.principal = principal
        self.as_of = as_of
        self.access_filter = security_filter(config, principal, as_of)
        self.credential = DefaultAzureCredential()
        self.client = SearchClient(
            endpoint=endpoint,
            index_name=config.index_name,
            credential=self.credential,
            connection_timeout=10,
            read_timeout=20,
            retry_total=0,
        )

    def close(self) -> None:
        self.client.close()
        self.credential.close()

    def scoped(self, principal: Principal) -> "AzureSearchDocuments":
        scoped = copy(self)
        scoped.principal = principal
        scoped.access_filter = security_filter(self.config, principal, self.as_of)
        return scoped

    def _query(self, text: str, extra: str, top: int) -> list[Document]:
        f = self.config.fields
        results = self.client.search(
            search_text=text,
            search_fields=[f.title, f.content],
            filter=f"({self.access_filter}) and ({extra})",
            select=[
                f.id,
                f.title,
                f.content,
                f.source_url,
                f.collection,
                f.subject,
                f.published_at,
            ],
            order_by=[f"{f.published_at} desc", f"{f.id} asc"],
            top=top,
        )
        return [self._document(row) for row in results]

    def _document(self, row: Mapping[str, object]) -> Document:
        f = self.config.fields
        published = str(row[f.published_at])[:10]
        return Document.model_validate(
            {
                "id": row[f.id],
                "title": row[f.title],
                "content": row[f.content],
                "source_url": row[f.source_url],
                "allowed_groups": [],
                "collection": row[f.collection],
                "subject": row[f.subject],
                "published_at": published,
            }
        )

    async def read(self, document_id: str) -> list[Document]:
        documents = await asyncio.to_thread(
            self._query, "*", f"{self.config.fields.id} eq {quote(document_id)}", 1
        )
        if not documents:
            raise AppError("Document unavailable or access denied.")
        return documents

    async def search(self, request: SearchInput) -> list[Document]:
        if request.since and request.since > self.as_of:
            raise AppError("Search start date is later than the configured as-of date.")
        f = self.config.fields
        filters = [f"{f.subject} eq {quote(request.subject)}"]
        if request.since:
            filters.append(f"{f.published_at} ge {request.since.isoformat()}T00:00:00Z")
        return await asyncio.to_thread(
            self._query, request.query, " and ".join(filters), self.config.top_k
        )
