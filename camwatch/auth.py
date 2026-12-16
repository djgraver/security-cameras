from __future__ import annotations

import hashlib
import hmac
import secrets
import time


def hash_password(pw: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return h, salt


def check_password(pw: str, h: str, salt: str) -> bool:
    return bool(h) and hmac.compare_digest(hash_password(pw, salt)[0], h)


def make_token(secret: str, days: int = 60) -> str:
    exp = str(int(time.time() + days * 86400))
    sig = hmac.new(secret.encode(), exp.encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def check_token(secret: str, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp, sig = token.split(".", 1)
    good = hmac.new(secret.encode(), exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good) and exp.isdigit() and int(exp) > time.time()


def sign_path(secret: str, path: str, ttl: int = 86400) -> str:
    """Short-lived link for a single file, used for snapshot images in push notifications."""
    exp = str(int(time.time() + ttl))
    sig = hmac.new(secret.encode(), f"{path}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{exp}.{sig}"


def check_path_sig(secret: str, path: str, k: str | None) -> bool:
    if not k or "." not in k:
        return False
    exp, sig = k.split(".", 1)
    good = hmac.new(secret.encode(), f"{path}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(sig, good) and exp.isdigit() and int(exp) > time.time()
