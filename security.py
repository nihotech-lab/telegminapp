import hashlib, hmac, json, time
from urllib.parse import parse_qsl
from jose import jwt, JWTError
from fastapi import HTTPException
from app.config import settings

ALGORITHM = "HS256"

def validate_telegram_init_data(init_data: str) -> dict:
    if not settings.bot_token:
        raise HTTPException(503, "Telegram bot token is not configured")
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash", None)
        if not received_hash:
            raise ValueError("Missing hash")
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret_key = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
        calculated = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calculated, received_hash):
            raise ValueError("Invalid Telegram signature")
        auth_date = int(pairs.get("auth_date", "0"))
        now = int(time.time())
        if auth_date > now + 60 or now - auth_date > settings.telegram_auth_max_age_seconds:
            raise ValueError("Telegram login data expired")
        user = json.loads(pairs.get("user", "{}"))
        if not user.get("id"):
            raise ValueError("Telegram user is missing")
        return user
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(401, f"Telegram authentication failed: {exc}")

def create_access_token(user_id: int) -> str:
    now = int(time.time())
    payload = {"sub": str(user_id), "iat": now, "exp": now + settings.jwt_expire_minutes * 60}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)

def decode_access_token(token: str) -> int:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
        return int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired session")

def verify_admin(token: str | None):
    if not token or not settings.admin_token or not hmac.compare_digest(token, settings.admin_token):
        raise HTTPException(401, "Admin authentication required")
