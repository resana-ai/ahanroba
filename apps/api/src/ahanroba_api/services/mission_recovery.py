from sqlalchemy import ColumnElement, and_, func, or_

from ahanroba_api.domain.enums import MissionStatus
from ahanroba_api.models import SourcingMission
from ahanroba_api.services.core import now
from ahanroba_common.mission_retry import RETRY_AFTER, RETRY_REASONS


def ready_for_retry() -> ColumnElement[bool]:
    preview = SourcingMission.brief_preview
    return and_(
        SourcingMission.status == MissionStatus.PAUSED,
        SourcingMission.status_reason.in_(RETRY_REASONS),
        SourcingMission.updated_at <= now() - RETRY_AFTER,
        or_(
            preview.is_(None),
            func.jsonb_typeof(preview) == "null",
            and_(
                func.jsonb_typeof(preview["confirmed_at"]) == "string",
                func.btrim(preview["confirmed_at"].astext) != "",
                func.jsonb_typeof(preview["confirmed_by"]) == "string",
                func.btrim(preview["confirmed_by"].astext) != "",
            ),
        ),
    )
