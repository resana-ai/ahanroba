import sys


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "worker"
    if command == "migrate":
        from ahanroba_agent.migrate import upgrade

        upgrade()
        return
    from ahanroba_agent.worker import main as worker_main

    worker_main()


if __name__ == "__main__":
    main()
