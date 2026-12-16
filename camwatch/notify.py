"""Optional extra alert channel: ntfy (https://ntfy.sh), for people who also want a phone-app push."""
from __future__ import annotations

import logging

import requests

log = logging.getLogger("camwatch.notify")


def ntfy(url: str, title: str, message: str, jpeg: bytes | None = None, link: str | None = None):
    headers = {"Title": title, "Message": message.replace("\n", " "), "Tags": "rotating_light"}
    if link:
        headers["Click"] = link
    try:
        if jpeg:
            headers["Filename"] = "snapshot.jpg"
            requests.put(url, data=jpeg, headers=headers, timeout=15).raise_for_status()
        else:
            requests.post(url, data=message.encode(), headers=headers, timeout=15).raise_for_status()
    except Exception as e:  # noqa: BLE001
        log.warning("ntfy failed: %s", e)
