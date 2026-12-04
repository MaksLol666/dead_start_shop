import re
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from html import escape
from decimal import Decimal

from config import ADMIN_ID
from db import (
    register_user, is_banned, get_user, get_open_ticket, create_ticket,
    add_ticket_message, close_ticket, get_ticket, get_profile_stats, set_banned,
    list_tickets, get_ticket_messages,
)
from emoji import custom_emoji, EMOJI
from keyboards import MAIN_MENU, stars_keyboard, premium_keyboard, back_keyboard, ticket_close_keyboard
from notifications import (
    welcome_text, stars_catalog_text, premium_catalog_text,
    stars_preview_text, premium_preview_text, blocked_text,
    ticket_created_text, ticket_archived_text,
)

router = Router()
PREMIUM_PRICES = {3: 1111, 6: 1444, 12: 2555}


class CustomStars(StatesGroup):
    waiting_for_amount = State()


async def user_blocked(user_id: int) -> bool:
    return await is_banned(user_id)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    await register_user(user.id, user.username, user.full_name)
    if await user_blocked(user.id):
        await message.answer(blocked_text())
        return
    await message.answer(welcome_text(user.first_name), reply_markup=MAIN_MENU)


@router.callback_query(F.data == "menu:home")
async def menu_home(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    await call.message.answer(welcome_text(call.from_user.first_name), reply_markup=MAIN_MENU)


@router.callback_query(F.data == "menu:stars")
async def menu_stars(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    await call.message.answer(stars_catalog_text(), reply_markup=stars_keyboard())


@router.callback_query(F.data == "menu:premium")
async def menu_premium(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    await call.message.answer(premium_catalog_text(), reply_markup=premium_keyboard())


@router.callback_query(F.data == "menu:profile")
async def menu_profile(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    user = await get_user(call.from_user.id)
    tickets_total, tickets_open = await get_profile_stats(call.from_user.id)
    username = f"@{user['username']}" if user and user["username"] else "не указан"
    created = user["created_at"][:10] if user else "—"
    text = (
        f"{custom_emoji('profile', '👤')} <b>Мой профиль</b>\n\n"
        f"Имя: <b>{escape(call.from_user.full_name)}</b>\n"
        f"Username: <b>{escape(username)}</b>\n"
        f"Telegram ID: <code>{call.from_user.id}</code>\n"
        f"Дата регистрации: <b>{created}</b>\n\n"
        f"Успешных покупок: <b>0</b>\n"
        f"Потрачено: <b>0 ₽</b>\n"
        f"Тикетов создано: <b>{tickets_total}</b> (открыто: {tickets_open})\n\n"
        "Статистика покупок появится после подключения оформления и оплаты."
    )
    await call.message.answer(text, reply_markup=back_keyboard())


@router.callback_query(F.data == "stars:custom")
async def stars_custom(call: CallbackQuery, state: FSMContext):
    await call.answer()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    await state.set_state(CustomStars.waiting_for_amount)
    await call.message.answer(
        f"{custom_emoji('quantity', '🔢')} <b>Введи количество Stars.</b> Минимум — 50.",
        reply_markup=back_keyboard("menu:stars"),
    )


@router.callback_query(F.data.startswith("stars:package:"))
async def stars_package(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    amount = int(call.data.rsplit(":", 1)[1])
    if amount not in {50, 100, 250, 500, 1000}:
        await call.message.answer("Неизвестный набор.")
        return
    await call.message.answer(stars_preview_text(amount, Decimal("1.35") * amount), reply_markup=back_keyboard("menu:stars"))


@router.message(CustomStars.waiting_for_amount)
async def custom_stars_amount(message: Message, state: FSMContext):
    if await user_blocked(message.from_user.id):
        await state.clear()
        await message.answer(blocked_text())
        return
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit():
        await message.answer("Введи целое число, например 250.")
        return
    amount = int(raw)
    if amount < 50:
        await message.answer("Минимальный заказ — 50 Stars. Попробуй ещё раз.")
        return
    if amount > 1_000_000:
        await message.answer("Максимум для пробного расчёта — 1 000 000 Stars.")
        return
    await state.clear()
    await message.answer(stars_preview_text(amount, Decimal("1.35") * amount), reply_markup=back_keyboard("menu:stars"))


@router.callback_query(F.data.startswith("premium:"))
async def premium_choice(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await call.message.answer(blocked_text())
        return
    try:
        months = int(call.data.split(":")[1])
    except (ValueError, IndexError):
        return
    if months not in PREMIUM_PRICES:
        return
    await call.message.answer(
        premium_preview_text(months, PREMIUM_PRICES[months]),
        reply_markup=back_keyboard("menu:premium"),
    )


@router.callback_query(F.data == "menu:support")
async def support_start(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    user_id = call.from_user.id
    if await user_blocked(user_id):
        await call.message.answer(blocked_text())
        return
    existing = await get_open_ticket(user_id)
    if existing:
        await call.message.answer(
            f"{custom_emoji('support', '💬')} У тебя уже есть открытый тикет <b>#{existing['id']}</b>. "
            "Напиши сообщение сюда, и оно попадёт главному администратору."
        )
        return
    ticket_id = await create_ticket(user_id)
    if ticket_id is None:
        existing = await get_open_ticket(user_id)
        await call.message.answer(
            f"У тебя уже есть открытый тикет <b>#{existing['id']}</b>. Напиши сообщение в этот чат."
        )
        return
    await add_ticket_message(ticket_id, "bot", "Чат создан")
    await call.message.answer(ticket_created_text(ticket_id), reply_markup=back_keyboard())
    if ADMIN_ID:
        user = call.from_user
        admin_text = (
            f"{custom_emoji('support', '💬')} <b>Новый тикет #{ticket_id}</b>\n"
            f"Пользователь: {escape(user.full_name)}\n"
            f"Username: @{escape(user.username or 'не указан')}\n"
            f"Telegram ID: <code>{user_id}</code>\n\n"
            f"Ответь на это сообщение, чтобы написать пользователю.\n"
            f"Для закрытия используй кнопку ниже."
        )
        await call.bot.send_message(ADMIN_ID, admin_text, reply_markup=ticket_close_keyboard(ticket_id))



@router.message(Command("tickets"))
async def admin_tickets(message: Message):
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        return
    tickets = await list_tickets(20)
    if not tickets:
        await message.answer("Архив тикетов пока пуст.")
        return
    lines = ["<b>Последние тикеты</b>"]
    for ticket in tickets:
        status = "открыт" if ticket["status"] == "open" else "закрыт"
        lines.append(f"#{ticket['id']} · пользователь <code>{ticket['user_id']}</code> · {status}")
    lines.append("\nЧтобы открыть историю: /ticket НОМЕР")
    await message.answer("\n".join(lines))


@router.message(Command("ticket"))
async def admin_ticket_history(message: Message):
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /ticket НОМЕР")
        return
    ticket_id = int(parts[1])
    ticket = await get_ticket(ticket_id)
    if not ticket:
        await message.answer("Тикет не найден.")
        return
    entries = await get_ticket_messages(ticket_id)
    labels = {"bot": "Бот", "admin": "Админ", "user": "Покупатель"}
    lines = [
        f"<b>Архив тикета #{ticket_id}</b>",
        f"Пользователь: <code>{ticket['user_id']}</code>",
        f"Статус: {'открыт' if ticket['status'] == 'open' else 'закрыт'}",
        "",
    ]
    for entry in entries:
        stamp = escape(entry["created_at"].replace("T", " ")[:19])
        body = escape(entry["message_text"])
        lines.append(f"<b>{labels.get(entry['sender_role'], 'Участник')} · {stamp}</b>\n{body}")
    transcript = "\n\n".join(lines)
    # Telegram message text is limited; split long archives into safe chunks.
    for offset in range(0, len(transcript), 3800):
        await message.answer(transcript[offset:offset + 3800])


@router.message(Command("ban"))
async def admin_ban(message: Message):
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /ban TELEGRAM_ID")
        return
    target = int(parts[1])
    await set_banned(target, True)
    await message.answer(f"{custom_emoji('success', '✅')} Пользователь <code>{target}</code> заблокирован.")


@router.message(Command("unban"))
async def admin_unban(message: Message):
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /unban TELEGRAM_ID")
        return
    target = int(parts[1])
    await set_banned(target, False)
    await message.answer(f"{custom_emoji('success', '✅')} Пользователь <code>{target}</code> разблокирован.")


@router.callback_query(F.data.startswith("admin:ticket:close:"))
async def admin_close_ticket(call: CallbackQuery):
    if not ADMIN_ID or call.from_user.id != ADMIN_ID:
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    ticket_id = int(call.data.rsplit(":", 1)[1])
    ticket = await get_ticket(ticket_id)
    if not ticket or not await close_ticket(ticket_id):
        await call.answer("Тикет уже закрыт или не найден.", show_alert=True)
        return
    await add_ticket_message(ticket_id, "bot", "Тикет закрыт")
    await call.bot.send_message(ticket["user_id"], ticket_archived_text(ticket_id))
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Тикет закрыт.")


@router.message()
async def support_messages(message: Message):
    if not message.from_user or not message.text:
        return
    user_id = message.from_user.id

    # Admin replies to a ticket by replying to the original ticket notification.
    if ADMIN_ID and user_id == ADMIN_ID and message.reply_to_message:
        match = re.search(r"тикет #([0-9]+)", message.reply_to_message.text or "", re.IGNORECASE)
        if match:
            ticket_id = int(match.group(1))
            ticket = await get_ticket(ticket_id)
            if ticket and ticket["status"] == "open":
                await add_ticket_message(ticket_id, "admin", message.text)
                await message.bot.send_message(
                    ticket["user_id"],
                    f"{custom_emoji('support', '💬')} <b>Ответ поддержки по тикету #{ticket_id}</b>\n\n{escape(message.text)}",
                )
                await message.answer(f"{custom_emoji('success', '✅')} Ответ отправлен.")
                return

    if await user_blocked(user_id):
        await message.answer(blocked_text())
        return
    ticket = await get_open_ticket(user_id)
    if not ticket:
        return
    await add_ticket_message(ticket["id"], "user", message.text)
    if ADMIN_ID:
        user = message.from_user
        await message.bot.send_message(
            ADMIN_ID,
            f"<b>Тикет #{ticket['id']} · сообщение покупателя</b>\n"
            f"От: {escape(user.full_name)} (<code>{user_id}</code>)\n\n"
            f"{escape(message.text)}",
            reply_markup=ticket_close_keyboard(ticket["id"]),
        )
    await message.answer(f"{custom_emoji('success', '✅')} Сообщение передано главному администратору.")
