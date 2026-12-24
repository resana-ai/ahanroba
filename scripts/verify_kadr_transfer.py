"""A real Ahanroba partner handoff against a disposable loopback Core and Kadr."""

import asyncio
import json
import os
import secrets
from pathlib import Path

from ahanroba_api.services.kadr import KadrClient, KadrLink


def require(condition: object) -> None:
    if not condition:
        raise RuntimeError("Kadr transfer did not match its partner contract")


async def main(fixture: dict[str, str]) -> None:
    issuer = "http://localhost:8899"
    client = KadrClient(
        KadrLink(
            api_url="http://localhost:8801",
            token_url=f"{issuer}/oauth/token",
            client_id="ahanroba-api",
            client_secret=os.environ["CORE_CLIENT_SECRET_AHANROBA_API"],
            org_id=fixture["org_id"],
        )
    )
    jobs = await client.open_jobs()
    require(any(job["id"] == fixture["job_id"] for job in jobs))
    print("Kadr opened the matching job for the Ahanroba partner")
    ref = "tal_" + secrets.token_hex(8)
    candidate = {
        "name": "مهتاب رضایی",
        "email": ref + "@example.org",
        "city": "Tehran",
        "headline": "Python developer",
        "links": [],
    }
    first = await client.transfer(
        job_id=fixture["job_id"], candidate=candidate, ref=ref, consent_basis="consent"
    )
    require(first["job_id"] == fixture["job_id"])
    require(first["application_id"] and first["candidate_id"] and first["duplicate"] is False)
    print("Kadr created a candidate and application from Ahanroba")
    replay = await client.transfer(
        job_id=fixture["job_id"], candidate=candidate, ref=ref, consent_basis="consent"
    )
    require(replay["application_id"] == first["application_id"])
    require(replay["candidate_id"] == first["candidate_id"])
    require(replay["duplicate"] is True)
    print("A second submission reused the application and reported a duplicate")


if __name__ == "__main__":
    asyncio.run(main(json.loads(Path(os.environ["KADR_TEST_JOB"]).read_text())))
