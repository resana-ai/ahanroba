from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

ACTIVE = "active"


@dataclass(frozen=True, slots=True)
class Filters:
    roles: tuple[str, ...] = ()
    seniority: str | None = None
    skills: tuple[str, ...] = ()
    locations: tuple[str, ...] = ()
    remote_ok: bool | None = None
    min_years: int | None = None
    industries: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    contactable_only: bool = False
    include_archived: bool = False
    fresh_within_months: int | None = None
    created_after: datetime | None = None
    restrict_ids: frozenset[str] | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], restrict: list[str] | None = None) -> Filters:
        def strings(key: str) -> tuple[str, ...]:
            value = data.get(key) or []
            if isinstance(value, str):
                value = [value]
            return tuple(str(v) for v in value if v)

        created = data.get("created_after")
        return cls(
            roles=strings("roles"),
            seniority=data.get("seniority"),
            skills=strings("skills"),
            locations=strings("locations"),
            remote_ok=data.get("remote_ok"),
            min_years=data.get("min_years"),
            industries=strings("industries"),
            sources=strings("sources"),
            contactable_only=bool(data.get("contactable_only")),
            include_archived=bool(data.get("include_archived")),
            fresh_within_months=data.get("fresh_within_months"),
            created_after=datetime.fromisoformat(created) if isinstance(created, str) else created,
            restrict_ids=frozenset(restrict) if restrict is not None else None,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "roles": list(self.roles),
            "seniority": self.seniority,
            "skills": list(self.skills),
            "locations": list(self.locations),
            "remote_ok": self.remote_ok,
            "min_years": self.min_years,
            "industries": list(self.industries),
        }

    def fresh_cutoff(self, today: date | None = None) -> date | None:
        if not self.fresh_within_months:
            return None
        return (today or datetime.now(UTC).date()) - timedelta(
            days=round(self.fresh_within_months * 30.44)
        )

    def to_opensearch(self, tenant_id: str) -> list[dict[str, Any]]:
        clauses: list[dict[str, Any]] = [{"term": {"tenant_id": tenant_id}}]
        if self.restrict_ids is not None:
            clauses.append({"ids": {"values": sorted(self.restrict_ids)}})
        if not self.include_archived:
            clauses.append({"term": {"status": ACTIVE}})
        if self.locations:
            location: dict[str, Any] = {"terms": {"city": list(self.locations)}}
            if self.remote_ok:
                clauses.append(
                    {
                        "bool": {
                            "should": [location, {"term": {"remote_ok": True}}],
                            "minimum_should_match": 1,
                        }
                    }
                )
            else:
                clauses.append(location)
        elif self.remote_ok:
            clauses.append({"term": {"remote_ok": True}})
        if self.min_years is not None:
            clauses.append({"range": {"experience_years": {"gte": self.min_years}}})
        if self.sources:
            clauses.append({"terms": {"sources": list(self.sources)}})
        if self.contactable_only:
            clauses.append({"term": {"contactable": True}})
        cutoff = self.fresh_cutoff()
        if cutoff is not None:
            clauses.append({"range": {"resume_date": {"gte": cutoff.isoformat()}}})
        if self.created_after is not None:
            clauses.append({"range": {"created_at": {"gte": self.created_after.isoformat()}}})
        if self.skills or self.roles:
            topical: list[dict[str, Any]] = []
            if self.skills:
                topical.append({"terms": {"skills": list(self.skills)}})
            if self.roles:
                topical.append({"terms": {"roles": list(self.roles)}})
            clauses.append({"bool": {"should": topical, "minimum_should_match": 1}})
        return clauses
