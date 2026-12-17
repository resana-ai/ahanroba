from typing import Any

from fastapi import APIRouter

from ahanroba_api.api.deps import Member
from ahanroba_api.domain.assist import ASSIST, CLASSIFY
from ahanroba_api.http import AhanrobaRoute
from ahanroba_api.schemas.assist import AssistIn, AssistOut, SortIn, SortOut
from ahanroba_api.services import assist as assist_svc
from ahanroba_common.errors import PROBLEM_RESPONSES

router = APIRouter(route_class=AhanrobaRoute)
TOO_LARGE: dict[int | str, dict[str, Any]] = {413: PROBLEM_RESPONSES[422]}


@router.post("/ai/assist", tags=["ai"], responses=TOO_LARGE)
async def assist_page(body: AssistIn, ctx: Member) -> AssistOut:
    return AssistOut(**await assist_svc.respond(ctx, ASSIST, body.model_dump()))


@router.post("/ai/classify", tags=["ai"])
async def classify_items(body: SortIn, ctx: Member) -> SortOut:
    return SortOut(**await assist_svc.respond(ctx, CLASSIFY, body.model_dump()))
