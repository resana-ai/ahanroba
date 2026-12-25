from pathlib import Path

import yaml

from ahanroba_api.jobs import JOBS

VALUES = Path(__file__).resolve().parents[4] / "deploy" / "helm" / "ahanroba" / "values.yaml"


def test_chart_schedules_every_job_with_the_code_schedule() -> None:
    values = yaml.safe_load(VALUES.read_text(encoding="utf-8"))
    schedules = values["jobs"]["schedules"]
    assert schedules == {name: schedule.cron for name, schedule in JOBS.items()}
    assert values["jobs"]["timeZone"] == "Asia/Tehran"
