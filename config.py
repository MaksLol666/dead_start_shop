import os
from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = _int_env("ADMIN_ID", 1691654877)
DB_PATH = os.getenv("DB_PATH", "db/dead_star_shop.db").strip() or "db/dead_star_shop.db"

# TON Center API v3 credentials and the shop's public receiving wallet.
# Keep the API key in Bothost environment variables; never commit the real key.
TONCENTER_API_KEY = os.getenv("TONCENTER_API_KEY", "").strip()
TON_RECEIVE_ADDRESS = os.getenv(
    "TON_RECEIVE_ADDRESS",
    "UQA7lJIfaBUHu-jFAR_blAK6N26pf8bUWHdYqvWhCtGnpdsr",
).strip()
TON_NETWORK = os.getenv("TON_NETWORK", "mainnet").strip().lower()
TON_PAYMENT_TTL_MINUTES = _int_env("TON_PAYMENT_TTL_MINUTES", 20)

if not BOT_TOKEN or BOT_TOKEN == "PASTE_BOT_TOKEN_HERE":
    raise RuntimeError("BOT_TOKEN is missing. Add it to the Bothost environment variables.")
