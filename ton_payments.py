import asyncio
import base64
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

import aiohttp
import aiosqlite

from config import (
    DB_PATH, TONCENTER_API_KEY, TON_RECEIVE_ADDRESS,
    TON_NETWORK, TON_PAYMENT_TTL_MINUTES,
)

log = logging.getLogger(__name__)
TON_NANO = Decimal("1000000000")
TONCENTER_URLS = {
    "mainnet": "https://toncenter.com/api/v3/transactions",
    "testnet": "https://testnet.toncenter.com/api/v3/transactions",
}
BINANCE_TICKER_URL = "https://data-api.binance.vision/api/v3/ticker/24hr"
CBR_RATES_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).isoformat(timespec="seconds")


def ton_text(nano: int) -> str:
    value = Decimal(nano) / TON_NANO
    return format(value, "f").rstrip("0").rstrip(".") if "." in format(value, "f") else format(value, "f")


def _crc16(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def normalize_address(address: str | None) -> str:
    if not address:
        return ""
    value = address.strip()
    if ":" in value:
        workchain, account = value.split(":", 1)
        if len(account) == 64:
            try:
                return f"{int(workchain)}:{account.lower()}"
            except ValueError:
                return ""
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        if len(raw) != 36 or _crc16(raw[:34]) != int.from_bytes(raw[34:], "big"):
            return ""
        workchain = int.from_bytes(raw[1:2], "big", signed=True)
        return f"{workchain}:{raw[2:34].hex()}"
    except Exception:
        return ""


async def init_ton_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ton_orders (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                product_type TEXT NOT NULL,
                product_name TEXT NOT NULL,
                price_rub TEXT NOT NULL,
                ton_rate_rub TEXT NOT NULL,
                ton_nano INTEGER NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                paid_at TEXT,
                tx_hash TEXT UNIQUE,
                sender_address TEXT,
                paid_nano INTEGER
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_ton_orders_user
            ON ton_orders(user_id, created_at DESC)
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ton_incoming (
                tx_hash TEXT PRIMARY KEY,
                tx_lt TEXT NOT NULL,
                sender_address TEXT,
                destination_address TEXT NOT NULL,
                amount_nano INTEGER NOT NULL,
                order_id TEXT,
                seen_at TEXT NOT NULL,
                raw_json TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ton_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        await db.commit()


async def get_ton_rate_rub(session: aiohttp.ClientSession) -> Decimal:
    # The asset formerly known as Toncoin is now listed as GRAM; the TON
    # blockchain and existing wallet addresses remain unchanged.
    async with session.get(
        BINANCE_TICKER_URL, params={"symbol": "GRAMUSDT"}
    ) as response:
        if response.status != 200:
            raise RuntimeError(f"Рыночный курс GRAM недоступен (HTTP {response.status})")
        market = await response.json(content_type=None)

    gram_usdt = Decimal(str(market.get("lastPrice", "0")))
    close_time = int(market.get("closeTime") or 0)
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if gram_usdt <= 0 or close_time <= 0 or now_ms - close_time > 600_000:
        raise RuntimeError("Рыночные данные GRAM устарели или некорректны")

    async with session.get(CBR_RATES_URL) as response:
        if response.status != 200:
            raise RuntimeError(f"Официальный курс USD/RUB недоступен (HTTP {response.status})")
        xml_data = await response.text()

    try:
        root = ET.fromstring(xml_data)
        cbr_date = datetime.strptime(root.attrib["Date"], "%d.%m.%Y").date()
        usd_node = next(
            item for item in root.findall("Valute")
            if item.findtext("CharCode") == "USD"
        )
        nominal = Decimal((usd_node.findtext("Nominal") or "1").replace(",", "."))
        value = Decimal((usd_node.findtext("Value") or "0").replace(",", "."))
    except (ET.ParseError, KeyError, StopIteration, ArithmeticError, ValueError) as exc:
        raise RuntimeError("Не удалось разобрать официальный курс USD/RUB") from exc

    if (datetime.now(timezone.utc).date() - cbr_date).days > 4:
        raise RuntimeError("Официальный курс USD/RUB устарел")
    if nominal <= 0 or value <= 0:
        raise RuntimeError("Официальный курс USD/RUB некорректен")

    usd_rub = value / nominal
    rate = gram_usdt * usd_rub
    if rate <= 0:
        raise RuntimeError("Не удалось рассчитать курс GRAM/RUB")
    return rate

async def create_ton_order(
    user_id: int, product_type: str, product_name: str, price_rub: Decimal
) -> dict:
    if TON_NETWORK not in TONCENTER_URLS:
        raise RuntimeError("TON_NETWORK должен быть mainnet или testnet")
    if not normalize_address(TON_RECEIVE_ADDRESS):
        raise RuntimeError("TON_RECEIVE_ADDRESS не похож на корректный TON-адрес")
    if price_rub <= 0:
        raise RuntimeError("Цена товара должна быть больше нуля")
    timeout = aiohttp.ClientTimeout(total=12)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        rate = await get_ton_rate_rub(session)
        # Establish the chain cursor before showing an invoice, so a very
        # fast payment cannot be skipped during first-time monitor startup.
        await _baseline_cursor(session)

    # Round up to nanoTON so the buyer never underpays due to decimal rounding.
    nano = int(((price_rub / rate) * TON_NANO).to_integral_value(rounding=ROUND_CEILING))
    if nano <= 0:
        raise RuntimeError("Сумма заказа слишком мала")

    order_id = __import__("uuid").uuid4().hex[:16].upper()
    created = utc_now()
    expires = created + timedelta(minutes=TON_PAYMENT_TTL_MINUTES)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        # Keep every invoice amount unique, including expired and paid invoices.
        while True:
            cur = await db.execute("SELECT 1 FROM ton_orders WHERE ton_nano=?", (nano,))
            if not await cur.fetchone():
                break
            nano += 1
        await db.execute("""
            INSERT INTO ton_orders(
                id, user_id, product_type, product_name, price_rub, ton_rate_rub,
                ton_nano, status, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
        """, (
            order_id, user_id, product_type, product_name, str(price_rub),
            str(rate), nano, iso(created), iso(expires),
        ))
        await db.commit()
    return {
        "id": order_id, "user_id": user_id, "product_type": product_type,
        "product_name": product_name, "price_rub": str(price_rub),
        "ton_rate_rub": str(rate), "ton_nano": nano,
        "status": "pending", "created_at": iso(created), "expires_at": iso(expires),
    }


async def get_ton_order(order_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM ton_orders WHERE id=?", (order_id,))
        return await cur.fetchone()


async def list_ton_orders(limit: int = 20):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM ton_orders ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return await cur.fetchall()


async def check_ton_order(order_id: str, user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM ton_orders WHERE id=? AND user_id=?", (order_id, user_id)
        )
        return await cur.fetchone()


async def get_ton_profile_stats(user_id: int) -> tuple[int, int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*), COALESCE(SUM(paid_nano), 0) "
            "FROM ton_orders WHERE user_id=? AND status='paid'",
            (user_id,),
        )
        count, total_nano = await cur.fetchone()
        return int(count), int(total_nano)


async def _state_get(db, key: str) -> str | None:
    cur = await db.execute("SELECT value FROM ton_state WHERE key=?", (key,))
    row = await cur.fetchone()
    return row[0] if row else None


async def _state_set(db, key: str, value: str) -> None:
    await db.execute(
        "INSERT INTO ton_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


async def _api_transactions(session: aiohttp.ClientSession, **params) -> list:
    headers = {"X-API-Key": TONCENTER_API_KEY} if TONCENTER_API_KEY else {}
    url = TONCENTER_URLS[TON_NETWORK]
    async with session.get(url, params=params, headers=headers) as response:
        if response.status != 200:
            body = (await response.text())[:300]
            raise RuntimeError(f"TON Center HTTP {response.status}: {body}")
        payload = await response.json(content_type=None)
    txs = payload.get("transactions")
    if not isinstance(txs, list):
        raise RuntimeError("TON Center вернул неожиданный формат transactions")
    return txs


async def _baseline_cursor(session: aiohttp.ClientSession) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        current = await _state_get(db, "last_lt")
    if current is not None:
        return
    txs = await _api_transactions(
        session, account=TON_RECEIVE_ADDRESS, limit="1", sort="desc"
    )
    latest = str(txs[0].get("lt", "0")) if txs else "0"
    async with aiosqlite.connect(DB_PATH) as db:
        await _state_set(db, "last_lt", latest)
        await db.commit()
    log.info("TON monitor baseline logical time: %s", latest)


async def _expire_orders(bot) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, user_id FROM ton_orders "
            "WHERE status='pending' AND expires_at < ?",
            (iso(),),
        )
        expired_orders = await cur.fetchall()
        await db.execute(
            "UPDATE ton_orders SET status='expired' "
            "WHERE status='pending' AND expires_at < ?",
            (iso(),),
        )
        await db.commit()
    for order in expired_orders:
        try:
            await bot.send_message(
                order["user_id"],
                f"⌛ <b>Счёт по заказу #{order['id']} истёк.</b>\n\n"
                "Если ты уже отправил TON, не плати повторно — напиши в поддержку.",
            )
        except Exception:
            log.exception("Could not notify buyer about expired TON order %s", order["id"])


async def _process_transaction(tx: dict, bot) -> None:
    # Ignore speculative emulation records; only count transactions included in blocks.
    if tx.get("emulated") is True:
        return
    inbound = tx.get("in_msg") or {}
    if not inbound or inbound.get("bounced"):
        return
    description = tx.get("description") or {}
    if description.get("aborted") is True:
        return

    destination = inbound.get("destination") or tx.get("account") or ""
    if normalize_address(destination) != normalize_address(TON_RECEIVE_ADDRESS):
        return
    try:
        amount = int(inbound.get("value") or 0)
    except (TypeError, ValueError):
        return
    if amount <= 0:
        return

    tx_hash = str(tx.get("hash") or inbound.get("hash") or "")
    if not tx_hash:
        return
    sender = str(inbound.get("source") or "")
    lt = str(tx.get("lt") or "0")
    matched_order = None
    status_after = None

    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute("""
                INSERT INTO ton_incoming(
                    tx_hash, tx_lt, sender_address, destination_address,
                    amount_nano, seen_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (tx_hash, lt, sender, destination, amount, iso()))
        except aiosqlite.IntegrityError:
            return

        cur = await db.execute(
            "SELECT * FROM ton_orders WHERE ton_nano=? AND status IN ('pending','expired')",
            (amount,),
        )
        row = await cur.fetchone()
        if row:
            matched_order = {
                "id": row[0], "user_id": row[1], "product_name": row[3],
                "expires_at": row[9],
            }
            tx_timestamp = int(tx.get("now") or 0)
            tx_time = (
                datetime.fromtimestamp(tx_timestamp, tz=timezone.utc)
                if tx_timestamp > 0 else utc_now()
            )
            expires_at = datetime.fromisoformat(row[9])
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            expired = tx_time > expires_at
            status_after = "review" if expired else "paid"
            await db.execute("""
                UPDATE ton_orders SET status=?, paid_at=?, tx_hash=?,
                    sender_address=?, paid_nano=?
                WHERE id=? AND status IN ('pending','expired')
            """, (status_after, iso(), tx_hash, sender, amount, row[0]))
            await db.execute(
                "UPDATE ton_incoming SET order_id=? WHERE tx_hash=?",
                (row[0], tx_hash),
            )
        await db.commit()

    if matched_order:
        order_id = matched_order["id"]
        if status_after == "paid":
            user_text = (
                f"✅ <b>Оплата получена!</b>\n\n"
                f"Заказ: <code>#{order_id}</code>\n"
                f"Товар: <b>{matched_order['product_name']}</b>\n"
                f"Сумма: <b>{ton_text(amount)} TON</b>\n\n"
                "Заказ передан администратору на дальнейшую обработку."
            )
            admin_text = (
                f"💎 <b>Получена оплата TON</b>\n\n"
                f"Заказ: <code>#{order_id}</code>\n"
                f"Покупатель: <code>{matched_order['user_id']}</code>\n"
                f"Товар: <b>{matched_order['product_name']}</b>\n"
                f"Сумма: <b>{ton_text(amount)} TON</b>\n"
                f"Отправитель: <code>{sender or 'не определён'}</code>\n"
                f"TX: <code>{tx_hash}</code>\n\nСтатус: ОПЛАЧЕН"
            )
        else:
            user_text = (
                f"⚠️ <b>Платёж по заказу #{order_id} поступил после истечения счёта.</b>\n\n"
                "Заказ отправлен на ручную проверку. Не отправляй деньги повторно."
            )
            admin_text = (
                f"⚠️ <b>Платёж требует ручной проверки</b>\n\n"
                f"Заказ: <code>#{order_id}</code>\n"
                f"Покупатель: <code>{matched_order['user_id']}</code>\n"
                f"Сумма: <b>{ton_text(amount)} TON</b>\n"
                f"TX: <code>{tx_hash}</code>\nСтатус: ПРОВЕРКА"
            )
        try:
            await bot.send_message(matched_order["user_id"], user_text)
        except Exception:
            log.exception("Could not notify buyer about TON order %s", order_id)
        try:
            from config import ADMIN_ID
            if ADMIN_ID:
                await bot.send_message(ADMIN_ID, admin_text)
        except Exception:
            log.exception("Could not notify admin about TON order %s", order_id)
    else:
        try:
            from config import ADMIN_ID
            if ADMIN_ID:
                await bot.send_message(
                    ADMIN_ID,
                    f"⚠️ <b>Непривязанный входящий перевод TON</b>\n\n"
                    f"Сумма: <b>{ton_text(amount)} TON</b>\n"
                    f"Отправитель: <code>{sender or 'не определён'}</code>\n"
                    f"TX: <code>{tx_hash}</code>\n"
                    "Совпадения с ожидающим счётом нет. Проверь перевод вручную.",
                )
        except Exception:
            log.exception("Could not notify admin about unmatched TON transfer %s", tx_hash)


async def ton_payment_monitor(bot) -> None:
    if not TONCENTER_API_KEY:
        log.error("TON monitor disabled: TONCENTER_API_KEY is missing")
        return
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            await _baseline_cursor(session)
        except Exception:
            log.exception("Could not initialize TON transaction cursor")
            # Retry initialization in the regular loop.
        while True:
            try:
                if await _state_cursor_missing():
                    await _baseline_cursor(session)
                cursor = await _state_cursor()
                while True:
                    txs = await _api_transactions(
                        session,
                        account=TON_RECEIVE_ADDRESS,
                        start_lt=str(int(cursor) + 1),
                        limit="100",
                        sort="asc",
                    )
                    if not txs:
                        break
                    for tx in txs:
                        await _process_transaction(tx, bot)
                        try:
                            cursor = max(int(cursor), int(tx.get("lt") or 0))
                        except (TypeError, ValueError):
                            pass
                        async with aiosqlite.connect(DB_PATH) as db:
                            await _state_set(db, "last_lt", str(cursor))
                            await db.commit()
                    if len(txs) < 100:
                        break
                await _expire_orders(bot)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("TON payment monitor iteration failed")
            await asyncio.sleep(10)


async def _state_cursor() -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        return await _state_get(db, "last_lt") or "0"


async def _state_cursor_missing() -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        return await _state_get(db, "last_lt") is None
