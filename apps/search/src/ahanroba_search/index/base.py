from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ahanroba_search.filters import Filters


@dataclass(frozen=True, slots=True)
class Hit:
    talent_id: str
    score: float


class TalentIndex(Protocol):
    async def put_documents(self, tenant_id: str, docs: Sequence[dict[str, Any]]) -> None: ...

    async def put_vectors(
        self, tenant_id: str, docs: Sequence[dict[str, Any]], vectors: Sequence[list[float] | None]
    ) -> None: ...

    async def delete(self, tenant_id: str, ids: Sequence[str]) -> None: ...

    async def delete_tenant(self, tenant_id: str) -> None: ...

    async def lexical(
        self, tenant_id: str, terms: Sequence[str], filters: Filters, k: int
    ) -> list[Hit]: ...

    async def semantic(
        self, tenant_id: str, vector: list[float], filters: Filters, k: int
    ) -> list[Hit]: ...

    async def browse(self, tenant_id: str, filters: Filters, k: int) -> list[Hit]: ...

    async def docs(self, tenant_id: str, ids: Sequence[str]) -> dict[str, dict[str, Any]]: ...

    async def count(self, tenant_id: str) -> int: ...

    async def tenants(self) -> list[str]: ...

    async def ping(self) -> None: ...

    async def close(self) -> None: ...


def facet_counts(docs: Sequence[dict[str, Any]]) -> dict[str, Counter[str]]:
    facets: dict[str, Counter[str]] = {
        "skills": Counter(),
        "city": Counter(),
        "sources": Counter(),
        "contactable": Counter(),
        "experience": Counter(),
    }
    for doc in docs:
        facets["skills"].update(doc.get("skills") or [])
        if doc.get("city"):
            facets["city"][doc["city"]] += 1
        facets["sources"].update(doc.get("sources") or [])
        facets["contactable"]["yes" if doc.get("contactable") else "no"] += 1
        years = doc.get("experience_years")
        if years is not None:
            bucket = "0-2" if years < 3 else "3-5" if years < 6 else "6-9" if years < 10 else "10+"
            facets["experience"][bucket] += 1
    return facets
