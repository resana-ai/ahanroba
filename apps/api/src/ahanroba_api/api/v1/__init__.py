from fastapi import APIRouter

from ahanroba_api.api.deps import Limited
from ahanroba_api.api.v1 import (
    admin,
    assist,
    discovery,
    live,
    outreach,
    public,
    talent,
    webhooks,
)
from ahanroba_common.errors import PROBLEM_RESPONSES

router = APIRouter(responses=PROBLEM_RESPONSES)
router.include_router(talent.router, dependencies=[Limited])
router.include_router(discovery.router, dependencies=[Limited])
router.include_router(outreach.router, dependencies=[Limited])
router.include_router(admin.router, dependencies=[Limited])
router.include_router(webhooks.router, dependencies=[Limited])
router.include_router(assist.router, dependencies=[Limited])
router.include_router(live.router)
router.include_router(public.router)
