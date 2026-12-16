import sys

import uvicorn

from ahanroba_search.settings import get_settings


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if command == "worker":
        from ahanroba_search.worker import main as worker_main

        worker_main()
        return
    settings = get_settings()
    uvicorn.run(
        "ahanroba_search.main:create_app",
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
