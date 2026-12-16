from dataclasses import dataclass

from ahanroba_api.jobs import (
    anomalies,
    campaign_recheck,
    kadr_status_sync,
    mission_resume,
    network_request_expiry,
    not_now_reminders,
    purge,
    re_permission_suggest,
    recompute_contactability,
    retention,
    sender_health,
    sender_warmup,
    task_due_reminders,
    usage_report,
)
from ahanroba_api.jobs.runner import Job


@dataclass(frozen=True, slots=True)
class Schedule:
    job: Job
    cron: str
    interval_s: int


JOBS: dict[str, Schedule] = {
    "recompute_contactability": Schedule(recompute_contactability.run, "15 1 * * *", 86400),
    "not_now_reminders": Schedule(not_now_reminders.run, "30 9 * * *", 86400),
    "re_permission_suggest": Schedule(re_permission_suggest.run, "0 10 * * 6", 604800),
    "retention": Schedule(retention.run, "0 3 * * *", 86400),
    "purge": Schedule(purge.run, "45 3 * * *", 86400),
    "sender_health": Schedule(sender_health.run, "5 * * * *", 3600),
    "sender_warmup": Schedule(sender_warmup.run, "0 6 * * *", 86400),
    "network_request_expiry": Schedule(network_request_expiry.run, "20 4 * * *", 86400),
    "anomalies": Schedule(anomalies.run, "10 * * * *", 3600),
    "usage_report": Schedule(usage_report.run, "2 * * * *", 3600),
    "campaign_recheck": Schedule(campaign_recheck.run, "35 * * * *", 3600),
    "task_due_reminders": Schedule(task_due_reminders.run, "*/15 * * * *", 900),
    "kadr_status_sync": Schedule(kadr_status_sync.run, "25 * * * *", 3600),
    "mission_resume": Schedule(mission_resume.run, "*/10 * * * *", 600),
}
