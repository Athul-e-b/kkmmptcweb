"""Time-based one-time passwords (RFC 6238) using the standard library."""
import base64
import hashlib
import hmac
import secrets
import struct
import time

PERIOD = 30
DIGITS = 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    padded = (secret or "").strip().upper().replace(" ", "")
    padded += "=" * ((8 - len(padded) % 8) % 8)
    return base64.b32decode(padded, casefold=True)


def current_code(secret: str, when: float = None) -> str:
    counter = int((time.time() if when is None else when) // PERIOD)
    digest = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % (10 ** DIGITS):0{DIGITS}d}"


def verify_code(secret: str, code: str, window: int = 1) -> bool:
    submitted = (code or "").strip().replace(" ", "")
    if len(submitted) != DIGITS or not submitted.isdigit() or not secret:
        return False
    now = time.time()
    for step in range(-window, window + 1):
        if hmac.compare_digest(current_code(secret, now + step * PERIOD), submitted):
            return True
    return False


def provisioning_uri(secret: str) -> str:
    return (
        "otpauth://totp/KKMMPTC:Staff"
        f"?secret={secret}&issuer=KKMMPTC&algorithm=SHA1&digits={DIGITS}&period={PERIOD}"
    )
