import aiosqlite
from datetime import datetime, timezone
from pathlib import Path
from config import DB_PATH


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def init_db() -> None:
    db_file = Path(DB_PATH)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(db_file)) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT NOT NULL,
                created_at TEXT NOT NULL, is_banned INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, closed_at TEXT
            )
        """)
        await db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_one_open_ticket_per_user
            ON tickets(user_id) WHERE status='open'
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ticket_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL,
                sender_role TEXT NOT NULL, message_text TEXT NOT NULL, created_at TEXT NOT NULL,
                FOREIGN KEY(ticket_id) REFERENCES tickets(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ticket_admin_messages (
                admin_message_id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(ticket_id) REFERENCES tickets(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ticket_chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(chat_id, message_id),
                FOREIGN KEY(ticket_id) REFERENCES tickets(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admin_active_tickets (
                admin_id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(ticket_id) REFERENCES tickets(id)
            )
        """)
        await db.commit()


async def register_user(user_id: int, username: str | None, full_name: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users(user_id, username, full_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name
        """, (user_id, username, full_name, now_iso()))
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        return await cur.fetchone()


async def is_banned(user_id: int) -> bool:
    user = await get_user(user_id)
    return bool(user and user["is_banned"])


async def set_banned(user_id: int, banned: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users(user_id, username, full_name, created_at, is_banned)
            VALUES (?, NULL, 'Unknown', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET is_banned=excluded.is_banned
        """, (user_id, now_iso(), int(banned)))
        await db.commit()


async def get_open_ticket(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM tickets WHERE user_id=? AND status='open' ORDER BY id DESC LIMIT 1", (user_id,)
        )
        return await cur.fetchone()


async def create_ticket(user_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            cur = await db.execute(
                "INSERT INTO tickets(user_id, status, created_at) VALUES (?, 'open', ?)", (user_id, now_iso())
            )
        except aiosqlite.IntegrityError:
            await db.rollback()
            return None
        await db.commit()
        return int(cur.lastrowid)


async def add_ticket_message(ticket_id: int, sender_role: str, message_text: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO ticket_messages(ticket_id, sender_role, message_text, created_at)
            VALUES (?, ?, ?, ?)
        """, (ticket_id, sender_role, message_text, now_iso()))
        await db.commit()


async def map_admin_message(admin_message_id: int, ticket_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO ticket_admin_messages(admin_message_id, ticket_id, created_at) VALUES (?, ?, ?)",
            (admin_message_id, ticket_id, now_iso()),
        )
        await db.commit()


async def ticket_for_admin_message(admin_message_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("""
            SELECT t.* FROM tickets t
            JOIN ticket_admin_messages m ON m.ticket_id=t.id
            WHERE m.admin_message_id=?
        """, (admin_message_id,))
        return await cur.fetchone()


async def close_ticket(ticket_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE tickets SET status='closed', closed_at=? WHERE id=? AND status='open'",
            (now_iso(), ticket_id),
        )
        await db.commit()
        return cur.rowcount > 0


async def get_ticket(ticket_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,))
        return await cur.fetchone()


async def list_tickets(limit: int = 20):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM tickets ORDER BY id DESC LIMIT ?", (limit,))
        return await cur.fetchall()


async def get_ticket_messages(ticket_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM ticket_messages WHERE ticket_id=? ORDER BY id", (ticket_id,))
        return await cur.fetchall()


async def get_profile_stats(user_id: int) -> tuple[int, int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM tickets WHERE user_id=?", (user_id,))
        ticket_count = (await cur.fetchone())[0]
        cur = await db.execute(
            "SELECT COUNT(*) FROM tickets WHERE user_id=? AND status='open'", (user_id,)
        )
        open_count = (await cur.fetchone())[0]
        return int(ticket_count), int(open_count)


async def list_users(limit: int = 8, offset: int = 0):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users ORDER BY created_at DESC, user_id DESC LIMIT ? OFFSET ?", (limit, offset))
        return await cur.fetchall()

async def count_users() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        return int((await cur.fetchone())[0])


async def record_ticket_chat_message(ticket_id: int, chat_id: int, message_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO ticket_chat_messages(ticket_id, chat_id, message_id, created_at) VALUES (?, ?, ?, ?)",
            (ticket_id, chat_id, message_id, now_iso()),
        )
        await db.commit()


async def get_ticket_chat_messages(ticket_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT chat_id, message_id FROM ticket_chat_messages WHERE ticket_id=? ORDER BY id",
            (ticket_id,),
        )
        return await cur.fetchall()


async def set_active_admin_ticket(admin_id: int, ticket_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO admin_active_tickets(admin_id, ticket_id, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(admin_id) DO UPDATE SET ticket_id=excluded.ticket_id, updated_at=excluded.updated_at",
            (admin_id, ticket_id, now_iso()),
        )
        await db.commit()


async def get_active_admin_ticket(admin_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT t.* FROM tickets t JOIN admin_active_tickets a ON a.ticket_id=t.id "
            "WHERE a.admin_id=? AND t.status='open'",
            (admin_id,),
        )
        return await cur.fetchone()


async def clear_active_admin_ticket(admin_id: int, ticket_id: int | None = None) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        if ticket_id is None:
            await db.execute("DELETE FROM admin_active_tickets WHERE admin_id=?", (admin_id,))
        else:
            await db.execute(
                "DELETE FROM admin_active_tickets WHERE admin_id=? AND ticket_id=?",
                (admin_id, ticket_id),
            )
        await db.commit()
