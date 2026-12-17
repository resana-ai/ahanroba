from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from ahanroba_api.api.deps import Idem, SettingsWrite
from ahanroba_api.http import AhanrobaRoute, IfMatch, etag_for
from ahanroba_api.schemas.webhooks import (
    DeliveryStatus,
    WebhookCreated,
    WebhookDeliveryOut,
    WebhookIn,
    WebhookOut,
    WebhookPatch,
    WebhookSecretOut,
)
from ahanroba_api.services import webhooks as webhooks_svc
from ahanroba_common.pagination import Page

router = APIRouter(route_class=AhanrobaRoute, tags=["webhooks"])


@router.get("/webhooks")
async def list_webhooks(ctx: SettingsWrite) -> list[WebhookOut]:
    return await webhooks_svc.list_endpoints(ctx)


@router.post("/webhooks", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def create_webhook(body: WebhookIn, ctx: SettingsWrite, response: Response) -> WebhookCreated:
    out = await webhooks_svc.create(ctx, body)
    response.headers["Location"] = f"/v1/webhooks/{out.id}"
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.get("/webhooks/{webhook_id}")
async def get_webhook(webhook_id: str, ctx: SettingsWrite, response: Response) -> WebhookOut:
    out = await webhooks_svc.get(ctx, webhook_id)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.patch("/webhooks/{webhook_id}")
async def patch_webhook(
    webhook_id: str, body: WebhookPatch, ctx: SettingsWrite, response: Response, if_match: IfMatch
) -> WebhookOut:
    out = await webhooks_svc.update_endpoint(ctx, webhook_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.delete("/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(webhook_id: str, ctx: SettingsWrite) -> None:
    await webhooks_svc.remove(ctx, webhook_id)


@router.post("/webhooks/{webhook_id}/rotate-secret", dependencies=[Idem])
async def rotate_secret(webhook_id: str, ctx: SettingsWrite) -> WebhookSecretOut:
    return await webhooks_svc.rotate_secret(ctx, webhook_id)


@router.post(
    "/webhooks/{webhook_id}/test", status_code=status.HTTP_202_ACCEPTED, dependencies=[Idem]
)
async def test_webhook(webhook_id: str, ctx: SettingsWrite) -> WebhookDeliveryOut:
    return await webhooks_svc.send_test(ctx, webhook_id)


@router.get("/webhooks/{webhook_id}/deliveries")
async def deliveries(
    webhook_id: str,
    ctx: SettingsWrite,
    status_: Annotated[DeliveryStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> Page[WebhookDeliveryOut]:
    return await webhooks_svc.deliveries(ctx, webhook_id, status_, limit, cursor)


@router.post(
    "/webhooks/{webhook_id}/deliveries/{delivery_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Idem],
)
async def retry_delivery(
    webhook_id: str, delivery_id: str, ctx: SettingsWrite
) -> WebhookDeliveryOut:
    return await webhooks_svc.retry(ctx, webhook_id, delivery_id)
