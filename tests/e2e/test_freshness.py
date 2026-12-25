import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from actors import eventually, join
from stack import Stack
from test_campaigns import person, pool_of, team
from test_mcp import ok


def by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    return {str(row[key]): int(row["records"]) for row in rows}


def names(items: list[dict[str, Any]]) -> set[str]:
    return {str(item["name"]) for item in items}


def test_freshness_report_counts_cv_age_last_interaction_and_quiet_people(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    mina = recruiter.post(
        "/v1/talent", person("Mina Rad", f"mina.{tag}@candidate.test", days_ago=10)
    )["id"]
    babak = recruiter.post(
        "/v1/talent", person("Babak Azar", f"babak.{tag}@candidate.test", days_ago=200)
    )["id"]
    sara = recruiter.post(
        "/v1/talent",
        {
            "name_en": "Sara Nouri",
            "provenance": {
                "source_type": "referral",
                "lawful_basis": "referral_with_consent",
                "collected_at": (datetime.now(UTC) - timedelta(days=400)).isoformat(),
                "evidence_ref": "referral-form",
            },
        },
    )["id"]
    gone = recruiter.post(
        "/v1/talent", person("Gone Away", f"gone.{tag}@candidate.test", days_ago=500)
    )["id"]
    today = datetime.now(UTC).date()
    stack.sql(
        "update talent_records set resume_date = $2 where id = $1",
        mina,
        today - timedelta(days=30),
    )
    stack.sql(
        "update talent_records set resume_date = $2 where id = $1",
        babak,
        today - timedelta(days=900),
    )
    stack.sql("update talent_records set status = 'archived' where id = $1", gone)
    shared = pool_of(recruiter, [mina, babak], name="Backend")
    private = pool_of(recruiter, [sara], name="Referrals")
    recruiter.api.patch(
        f"/v1/pools/{shared}",
        json={"visibility": "team", "shared_with_hiring_managers": True},
        headers={"If-Match": recruiter.api.get(f"/v1/pools/{shared}").headers["etag"]},
    )
    recruiter.api.patch(
        f"/v1/pools/{private}",
        json={"visibility": "team"},
        headers={"If-Match": recruiter.api.get(f"/v1/pools/{private}").headers["etag"]},
    )

    report = recruiter.get("/v1/reports/freshness")
    assert report["kind"] == "freshness"
    assert report["quiet_days"] == 180
    assert report["total"] == 3
    assert report["quiet"] == {"records": 2, "share": 0.6667}
    assert by(report["resume_age"], "bucket") == {
        "fresh": 1,
        "recent": 0,
        "aging": 0,
        "stale": 1,
        "none": 1,
    }
    assert by(report["last_contact"], "bucket") == {
        "d30": 1,
        "d90": 0,
        "d180": 0,
        "d365": 1,
        "older": 1,
        "never": 0,
    }
    complete = {row["field"]: (row["records"], row["share"]) for row in report["completeness"]}
    assert complete["headline"] == (2, 0.6667)
    assert complete["skills"] == (2, 0.6667)
    assert complete["contact"] == (2, 0.6667)
    assert complete["resume"] == (0, 0.0)
    pools = {row["name"]: (row["members"], row["quiet"], row["share"]) for row in report["pools"]}
    assert pools == {"Backend": (2, 1, 0.5), "Referrals": (1, 1, 1.0)}
    assert [row["name"] for row in report["pools"]] == ["Backend", "Referrals"]
    sources = {row["source"]: (row["records"], row["quiet"]) for row in report["sources"]}
    assert sources == {"cv_upload": (2, 1), "referral": (1, 1)}

    quiet = recruiter.get("/v1/talent", activity="quiet", limit=50)["items"]
    assert {item["id"] for item in quiet} == {babak, sara}
    active = recruiter.get("/v1/talent", activity="active", limit=50)["items"]
    assert {item["id"] for item in active} == {mina}
    assert recruiter.api.get("/v1/talent", params={"activity": "asleep"}).status_code == 422

    recruiter.post(
        f"/v1/talent/{babak}/interactions",
        {
            "kind": "call",
            "occurred_at": datetime.now(UTC).isoformat(),
            "summary": "Caught up by phone, open to new roles",
        },
    )
    again = recruiter.get("/v1/reports/freshness")
    assert again["quiet"] == {"records": 1, "share": 0.3333}
    assert by(again["last_contact"], "bucket")["d30"] == 2

    through_mcp = ok(stack, owner, "get_sourcing_report", kind="freshness")
    assert through_mcp["total"] == 3
    assert through_mcp["quiet"]["records"] == 1
    everything = str(through_mcp)
    assert tag not in everything
    assert "Mina" not in everything
    assert "Babak" not in everything

    viewer = join(stack, owner, name="Reza Hosseini", role="viewer")
    eventually(lambda: viewer.api.get("/v1/me").json().get("role") == "viewer", 30)
    seen = viewer.get("/v1/reports/freshness")
    assert seen["total"] == 3
    assert names(seen["pools"]) == {"Backend"}
    assert names(viewer.get("/v1/reports/pools")["items"]) == {"Backend"}
    assert names(recruiter.get("/v1/reports/pools")["items"]) == {"Backend", "Referrals"}
