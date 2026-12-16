import sys

import uvicorn

from ahanroba_api.settings import get_settings


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if command == "worker":
        from ahanroba_api.worker import main as worker_main

        worker_main()
        return
    if command == "migrate":
        from ahanroba_api.migrate import upgrade

        upgrade()
        return
    if command == "openapi":
        from ahanroba_api.openapi import main as openapi_main

        openapi_main(sys.argv[2:])
        return
    if command == "job":
        from ahanroba_api.jobs import JOBS
        from ahanroba_api.jobs.runner import main as run_job

        name = sys.argv[2] if len(sys.argv) > 2 else ""
        if name not in JOBS:
            raise SystemExit(f"unknown job {name!r}; expected one of {', '.join(sorted(JOBS))}")
        run_job(name, JOBS[name].job)
        return
    if command == "events":
        from ahanroba_api.openapi import events_main

        events_main(sys.argv[2:])
        return
    settings = get_settings()
    uvicorn.run(
        "ahanroba_api.main:create_app",
        factory=True,
        host="0.0.0.0",
        port=settings.port,
        proxy_headers=True,
        forwarded_allow_ips="*",
        root_path=settings.root_path,
        access_log=False,
    )


if __name__ == "__main__":
    main()
