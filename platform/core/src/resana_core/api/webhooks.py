from typing import Any

from fastapi import APIRouter, Request

from resana_core.errors import ApiError
from resana_core.security import constant_equals
from resana_core.services import inbound
from resana_core.web.common import Svc

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


async def _params(request: Request) -> dict[str, Any]:
    values: dict[str, Any] = dict(request.query_params)
    if request.headers.get("content-type", "").startswith(
        ("application/x-www-form-urlencoded", "multipart/form-data")
    ):
        values.update({k: v for k, v in (await request.form()).items() if isinstance(v, str)})
    elif request.headers.get("content-type", "").startswith("application/json"):
        body = await request.json()
        if isinstance(body, dict):
            values.update(body)
    return values


@router.post("/sms/kavenegar")
async def kavenegar(request: Request, svc: Svc) -> dict[str, Any]:
    secret = svc.settings.sms_webhook_secret
    provided = request.query_params.get("secret", "")
    if secret is None or not constant_equals(secret.get_secret_value(), provided):
        raise ApiError(403, "forbidden")
    params = await _params(request)
    if params.get("messageid") and params.get("status") and not params.get("message"):
        await inbound.sms_delivery(svc, str(params["messageid"]), int(str(params["status"])))
        return {"ok": True}
    sender, text = str(params.get("from") or ""), str(params.get("message") or "")
    if not sender or not text:
        raise ApiError(422, "validation-error")
    message_id = await inbound.handle_sms(svc, inbound.normalize_sender(sender), text)
    return {"ok": True, "message_id": message_id}
