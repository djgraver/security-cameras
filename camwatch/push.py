"""Browser push notifications (Web Push with VAPID). Needs the app served over HTTPS
(or opened as http://localhost)."""
from __future__ import annotations

import base64
import json
import logging

from .settings import Settings

log = logging.getLogger("camwatch.push")


def ensure_keys(settings: Settings):
    if settings.get("push", "vapid_private"):
        return
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid

    v = Vapid()
    v.generate_keys()
    priv = v.private_pem().decode()
    pub = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    settings.update("push", {"vapid_private": priv,
                             "vapid_public": base64.urlsafe_b64encode(pub).decode().rstrip("=")})


def add_subscription(settings: Settings, sub: dict, label: str = ""):
    subs = [s for s in settings.get("push", "subscriptions") if s["sub"]["endpoint"] != sub["endpoint"]]
    subs.append({"sub": sub, "label": label[:80]})
    settings.update("push", {"subscriptions": subs})


def remove_subscription(settings: Settings, endpoint: str):
    subs = [s for s in settings.get("push", "subscriptions") if s["sub"]["endpoint"] != endpoint]
    settings.update("push", {"subscriptions": subs})


def send_all(settings: Settings, payload: dict) -> int:
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    priv = Vapid.from_pem(settings.get("push", "vapid_private").encode())
    sent, dead = 0, []
    for s in settings.get("push", "subscriptions"):
        try:
            webpush(s["sub"], json.dumps(payload), vapid_private_key=priv,
                    vapid_claims={"sub": "mailto:camwatch@localhost"}, ttl=600, timeout=10)
            sent += 1
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410):
                dead.append(s["sub"]["endpoint"])
            log.warning("push failed (%s): %s", code, e)
        except Exception as e:  # noqa: BLE001
            log.warning("push failed: %s", e)
    for ep in dead:
        remove_subscription(settings, ep)
    return sent
