from ahanroba_api.domain.org_settings import (
    TOPICS,
    UserSettings,
    UserSettingsPatch,
    apply_user_patch,
    hidden_in_app,
    topic_of,
)

CORE = {
    "approval_requested",
    "mention",
    "offer_decision",
    "interview_assigned",
    "candidate_step",
    "application_received",
    "automation",
    "agent_run",
    "message",
    "job_match",
    "deadline",
    "learning",
}


def test_every_kind_a_person_sees_here_can_be_chosen_in_core() -> None:
    assert {topic_of(k) for k in UserSettings().notifications} <= CORE
    assert set(TOPICS.values()) <= CORE
    assert topic_of("view_anomaly") is None


def test_user_choices_change_the_in_app_list() -> None:
    assert hidden_in_app(UserSettings()) == ["saved_search_alert"]
    patched = apply_user_patch(
        UserSettings(),
        UserSettingsPatch.model_validate(
            {"notifications": {"task_due": ["email"], "import_finished": []}}
        ),
    )
    assert hidden_in_app(patched) == ["import_finished", "task_due"]
