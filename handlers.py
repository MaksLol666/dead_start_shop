import asyncio
import logging
import re
from decimal import Decimal
from html import escape

import aiohttp
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import ADMIN_ID, TONCENTER_API_KEY, TON_RECEIVE_ADDRESS, TON_NETWORK
from db import (
    register_user, is_banned, get_user, get_open_ticket, create_ticket,
    add_ticket_message, close_ticket, get_ticket, get_profile_stats, set_banned,
    list_tickets, get_ticket_messages, map_admin_message, ticket_for_admin_message,
    list_users, count_users, record_ticket_chat_message, get_ticket_chat_messages,
    set_active_admin_ticket, get_active_admin_ticket, clear_active_admin_ticket,
)
from ton_payments import create_ton_order, check_ton_order, list_ton_orders, ton_text, get_ton_profile_stats
from emoji import custom_emoji
from keyboards import (
    MAIN_MENU, main_menu_for, stars_keyboard, premium_keyboard, back_keyboard,
    ticket_close_keyboard, admin_keyboard, users_keyboard, user_manage_keyboard,
)
from notifications import (
    welcome_text, stars_catalog_text, premium_catalog_text,
    stars_preview_text, premium_preview_text, blocked_text,
    ticket_created_text, ticket_archived_text,
)

router = Router()
PREMIUM_PRICES = {3: 1111, 6: 1444, 12: 2555}


class CustomStars(StatesGroup):
    waiting_for_amount = State()


async def safe_delete(message: Message) -> None:
    try:
        await message.delete()
    except (TelegramBadRequest, AttributeError):
        pass


async def replace_screen(call: CallbackQuery, text: str, markup=None) -> Message:
    new_message = await call.message.answer(text, reply_markup=markup)
    try:
        await call.message.delete()
    except TelegramBadRequest:
        pass
    return new_message


async def user_blocked(user_id: int) -> bool:
    return await is_banned(user_id)


async def clear_ticket_chat(bot, ticket_id: int) -> None:
    messages = await get_ticket_chat_messages(ticket_id)
    for item in messages:
        try:
            await bot.delete_message(
                chat_id=item["chat_id"], message_id=item["message_id"]
            )
        except TelegramBadRequest:
            pass


def admin_only(user_id: int) -> bool:
    return bool(ADMIN_ID and user_id == ADMIN_ID)


def message_archive_text(message: Message) -> str:
    if message.text:
        return message.text
    if message.caption:
        return message.caption
    return f"[{message.content_type}]"


@router.message(Command("toncheck"))
async def toncenter_connection_check(message: Message):
    """Check API-key access to TON Center v3 on both networks; no funds are moved."""
    await safe_delete(message)
    if not admin_only(message.from_user.id):
        return

    if not TONCENTER_API_KEY:
        await message.answer(
            "⚠️ <b>TON Center API key не найден.</b>\n"
            "Добавь TONCENTER_API_KEY в переменные окружения Bothost и перезапусти бота."
        )
        return

    headers = {"X-API-Key": TONCENTER_API_KEY}
    params = {"account": TON_RECEIVE_ADDRESS, "limit": "1", "sort": "desc"}
    endpoints = (
        ("Mainnet", "https://toncenter.com/api/v3/transactions"),
        ("Testnet", "https://testnet.toncenter.com/api/v3/transactions"),
    )
    timeout = aiohttp.ClientTimeout(total=15)
    results = []
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for network, url in endpoints:
                try:
                    async with session.get(
                        url, params=params, headers=headers
                    ) as response:
                        if response.status == 200:
                            try:
                                payload = await response.json(content_type=None)
                            except (ValueError, aiohttp.ContentTypeError):
                                results.append(f"✅ <b>{network}:</b> API ответил HTTP 200.")
                                continue
                            if isinstance(payload, dict) and isinstance(payload.get("transactions"), list):
                                count = len(payload["transactions"])
                                results.append(
                                    f"✅ <b>{network}:</b> подключение успешно, API вернул {count} транзакций."
                                )
                            else:
                                results.append(f"✅ <b>{network}:</b> API ответил HTTP 200.")
                        elif response.status == 401 or response.status == 403:
                            results.append(
                                f"❌ <b>{network}:</b> API отклонил ключ (HTTP {response.status})."
                            )
                        elif response.status == 429:
                            results.append(
                                f"⚠️ <b>{network}:</b> превышен лимит запросов (HTTP 429)."
                            )
                        else:
                            results.append(
                                f"⚠️ <b>{network}:</b> ответ HTTP {response.status}."
                            )
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    results.append(f"⚠️ <b>{network}:</b> не удалось связаться с API.")
    except Exception:
        results.append("⚠️ Не удалось выполнить проверку TON Center.")

    await message.answer(
        "🔎 <b>Проверка TON Center API v3</b>\n\n"
        + "\n".join(results)
        + "\n\nПроверка только читает данные блокчейна и не отправляет TON."
    )


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    await register_user(user.id, user.username, user.full_name)
    if await user_blocked(user.id):
        await message.answer(blocked_text())
        return
    await message.answer(welcome_text(user.first_name), reply_markup=main_menu_for(user.id))


@router.message(Command("admin"))
async def admin_panel(message: Message):
    await safe_delete(message)
    if not admin_only(message.from_user.id):
        return
    await message.answer(
        f"{custom_emoji('admin', '⚙️')} <b>Панель администратора</b>\n\nВыбери нужный раздел.",
        reply_markup=admin_keyboard(),
    )


@router.callback_query(F.data == "admin:open")
async def admin_panel_button(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    await call.answer()
    await replace_screen(
        call,
        f"{custom_emoji('admin', '⚙️')} <b>Панель администратора</b>\n\nВыбери нужный раздел.",
        admin_keyboard(),
    )


@router.callback_query(F.data == "menu:home")
async def menu_home(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    await replace_screen(
        call, welcome_text(call.from_user.first_name), main_menu_for(call.from_user.id)
    )


@router.callback_query(F.data == "menu:stars")
async def menu_stars(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    await replace_screen(call, stars_catalog_text(), stars_keyboard())


@router.callback_query(F.data == "menu:premium")
async def menu_premium(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    await replace_screen(call, premium_catalog_text(), premium_keyboard())


@router.callback_query(F.data == "menu:profile")
async def menu_profile(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    user = await get_user(call.from_user.id)
    tickets_total, tickets_open = await get_profile_stats(call.from_user.id)
    purchases_total, spent_nano = await get_ton_profile_stats(call.from_user.id)
    username = f"@{user['username']}" if user and user["username"] else "не указан"
    created = user["created_at"][:10] if user else "—"
    profile_text = (
        f"{custom_emoji('profile', '👤')} <b>Мой профиль</b>\n\n"
        f"Имя: <b>{escape(call.from_user.full_name)}</b>\n"
        f"Username: <b>{escape(username)}</b>\n"
        f"Telegram ID: <code>{call.from_user.id}</code>\n"
        f"Дата регистрации: <b>{created}</b>\n\n"
        f"Успешных покупок: <b>{purchases_total}</b>\nПотрачено: <b>{ton_text(spent_nano)} TON</b>\n"
        f"Тикетов создано: <b>{tickets_total}</b> (открыто: {tickets_open})\n\n"
        "В статистике учитываются только подтверждённые TON-платежи."
    )
    await replace_screen(call, profile_text, back_keyboard())


@router.callback_query(F.data == "stars:custom")
async def stars_custom(call: CallbackQuery, state: FSMContext):
    await call.answer()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    await state.set_state(CustomStars.waiting_for_amount)
    prompt = await replace_screen(
        call,
        f"{custom_emoji('quantity', '🔢')} <b>Введи количество Stars.</b> Минимум — 50.",
        back_keyboard("menu:stars"),
    )
    await state.update_data(prompt_message_id=prompt.message_id)


@router.callback_query(F.data.startswith("stars:package:"))
async def stars_package(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    amount = int(call.data.rsplit(":", 1)[1])
    if amount not in {50, 100, 250, 500, 1000}:
        await replace_screen(call, "Неизвестный набор.", back_keyboard("menu:stars"))
        return
    await replace_screen(
        call,
        stars_preview_text(amount, Decimal("1.35") * amount),
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Оплатить в TON", callback_data=f"pay:create:stars:{amount}")],
            [InlineKeyboardButton(text="Назад", callback_data="menu:stars")],
        ]),
    )


@router.message(CustomStars.waiting_for_amount)
async def custom_stars_amount(message: Message, state: FSMContext):
    data = await state.get_data()
    prompt_id = data.get("prompt_message_id")
    if prompt_id:
        try:
            await message.bot.delete_message(message.chat.id, prompt_id)
        except TelegramBadRequest:
            pass
    await safe_delete(message)
    if await user_blocked(message.from_user.id):
        await state.clear()
        await message.answer(blocked_text())
        return
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit():
        await message.answer("Введи целое число, например 250.", reply_markup=back_keyboard("menu:stars"))
        return
    amount = int(raw)
    if amount < 50:
        await message.answer("Минимальный заказ — 50 Stars. Попробуй ещё раз.", reply_markup=back_keyboard("menu:stars"))
        return
    if amount > 1_000_000:
        await message.answer("Максимум для пробного расчёта — 1 000 000 Stars.", reply_markup=back_keyboard("menu:stars"))
        return
    await state.clear()
    await message.answer(
        stars_preview_text(amount, Decimal("1.35") * amount),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Оплатить в TON", callback_data=f"pay:create:stars:{amount}")],
            [InlineKeyboardButton(text="Назад", callback_data="menu:stars")],
        ]),
    )


@router.callback_query(F.data.startswith("premium:"))
async def premium_choice(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    try:
        months = int(call.data.split(":")[1])
    except (ValueError, IndexError):
        return
    if months not in PREMIUM_PRICES:
        return
    await replace_screen(
        call,
        premium_preview_text(months, PREMIUM_PRICES[months]),
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Оплатить в TON", callback_data=f"pay:create:premium:{months}")],
            [InlineKeyboardButton(text="Назад", callback_data="menu:premium")],
        ]),
    )


@router.callback_query(F.data.startswith("pay:create:"))
async def create_ton_payment(call: CallbackQuery):
    await call.answer()
    if await user_blocked(call.from_user.id):
        await replace_screen(call, blocked_text())
        return
    parts = call.data.split(":")
    if len(parts) != 4:
        return
    product_type, raw_value = parts[2], parts[3]
    if not raw_value.isdigit():
        await call.message.answer("Некорректный заказ.")
        return
    value = int(raw_value)
    if product_type == "stars":
        if value < 50 or value > 1_000_000:
            await call.message.answer("Недопустимое количество Stars.")
            return
        product_name = f"{value:,}".replace(",", " ") + " Telegram Stars"
        price_rub = Decimal("1.35") * value
    elif product_type == "premium":
        if value not in PREMIUM_PRICES:
            await call.message.answer("Недопустимый срок Premium.")
            return
        product_name = f"Telegram Premium · {value} мес."
        price_rub = Decimal(PREMIUM_PRICES[value])
    else:
        await call.message.answer("Неизвестный товар.")
        return

    if not TONCENTER_API_KEY:
        await replace_screen(
            call,
            "⚠️ <b>Оплата TON временно недоступна.</b> Администратор не настроил TON Center API key.",
            back_keyboard(),
        )
        return
    try:
        order = await create_ton_order(
            call.from_user.id, product_type, product_name, price_rub
        )
    except Exception as exc:
        logging.exception("Could not create TON invoice")
        await replace_screen(
            call,
            "⚠️ <b>Не удалось создать счёт.</b> Курс TON временно недоступен или сервис оплаты ответил ошибкой. Попробуй немного позже.",
            back_keyboard("menu:home"),
        )
        return

    nano = int(order["ton_nano"])
    amount = ton_text(nano)
    expires = order["expires_at"].replace("T", " ")[:19] + " UTC"
    invoice = (
        f"💎 <b>Счёт на оплату TON</b>\n\n"
        f"Заказ: <code>#{order['id']}</code>\n"
        f"Товар: <b>{escape(product_name)}</b>\n"
        f"К оплате (GRAM):\n<code>{amount}</code>\n"
        "Нажми на сумму, чтобы скопировать её. Переведи ровно это количество.\n\n"
        f"Сеть: <b>{TON_NETWORK.upper()}</b>\n\n"
        "Кошелёк для получения средств:\n"
        f"<code>{escape(TON_RECEIVE_ADDRESS)}</code>\n"
        "Нажми на адрес, чтобы скопировать кошелёк.\n\n"
        f"Комментарий к переводу: <code>{order['id']}</code> (необязательно — сумма уже уникальна)\n"
        f"Счёт действует до: <b>{escape(expires)}</b>\n\n"
        "Важно: отправь <b>точную сумму</b> одним переводом в указанной сети. "
        "Не округляй сумму и не разбивай платёж на части.\n"
        "После перевода нажми «Проверить оплату». Бот автоматически проверит поступление. "
        "Не отправляй деньги повторно, если платёж ещё обрабатывается."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Проверить оплату", callback_data=f"pay:check:{order['id']}")],
        [InlineKeyboardButton(text="В главное меню", callback_data="menu:home")],
    ])
    await replace_screen(call, invoice, markup)


@router.callback_query(F.data.startswith("pay:check:"))
async def check_ton_payment(call: CallbackQuery):
    order_id = call.data.split(":", 2)[2]
    order = await check_ton_order(order_id, call.from_user.id)
    if not order:
        await call.answer("Заказ не найден.", show_alert=True)
        return
    statuses = {
        "pending": "⏳ Платёж пока не найден. Если ты уже отправил TON, подожди немного — блокчейн индексируется не мгновенно.",
        "paid": "✅ Оплата подтверждена. Заказ передан администратору на обработку.",
        "expired": "⌛ Срок счёта истёк. Если ты отправил TON, напиши в поддержку и укажи номер заказа.",
        "review": "⚠️ Платёж поступил и отправлен на ручную проверку. Не отправляй деньги повторно.",
    }
    await call.answer(statuses.get(order["status"], "Статус заказа неизвестен."), show_alert=True)


@router.callback_query(F.data == "admin:ton_orders")
async def admin_ton_orders_button(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    await call.answer()
    orders = await list_ton_orders(20)
    if not orders:
        await replace_screen(call, "TON-заказов пока нет.", admin_keyboard())
        return
    labels = {"pending": "ожидает", "paid": "оплачен", "expired": "истёк", "review": "проверка"}
    lines = ["💎 <b>Последние TON-заказы</b>", ""]
    for order in orders:
        lines.append(
            f"#{order['id']} · <code>{order['user_id']}</code> · "
            f"{escape(order['product_name'])} · {ton_text(order['ton_nano'])} TON · "
            f"<b>{labels.get(order['status'], order['status'])}</b>"
        )
    await replace_screen(call, "\n".join(lines), admin_keyboard())



@router.message(Command("orders"))
async def admin_ton_orders(message: Message):
    await safe_delete(message)
    if not admin_only(message.from_user.id):
        return
    orders = await list_ton_orders(20)
    if not orders:
        await message.answer("TON-заказов пока нет.", reply_markup=admin_keyboard())
        return
    labels = {"pending": "ожидает", "paid": "оплачен", "expired": "истёк", "review": "проверка"}
    lines = ["💎 <b>Последние TON-заказы</b>", ""]
    for order in orders:
        lines.append(
            f"#{order['id']} · <code>{order['user_id']}</code> · "
            f"{escape(order['product_name'])} · {ton_text(order['ton_nano'])} TON · "
            f"<b>{labels.get(order['status'], order['status'])}</b>"
        )
    await message.answer("\n".join(lines), reply_markup=admin_keyboard())


@router.callback_query(F.data == "menu:support")
async def support_start(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.clear()
    user_id = call.from_user.id
    if await user_blocked(user_id):
        await replace_screen(call, blocked_text())
        return
    existing = await get_open_ticket(user_id)
    if existing:
        intro = await replace_screen(
            call,
            f"{custom_emoji('support', '💬')} <b>Поддержка · тикет #{existing['id']}</b>\n\n"
            "Напиши сюда сообщение или отправь фото/файл. Ответ администратора придёт в этот чат.",
            back_keyboard(),
        )
        await record_ticket_chat_message(existing["id"], user_id, intro.message_id)
        return
    ticket_id = await create_ticket(user_id)
    if ticket_id is None:
        existing = await get_open_ticket(user_id)
        await replace_screen(
            call, f"У тебя уже есть открытый тикет #{existing['id']}. Напиши сообщение сюда.",
            back_keyboard(),
        )
        return
    await add_ticket_message(ticket_id, "bot", "Чат создан")
    intro = await replace_screen(
        call,
        f"{ticket_created_text(ticket_id)}\n\nОтправь сообщение следующим сообщением.",
        back_keyboard(),
    )
    await record_ticket_chat_message(ticket_id, user_id, intro.message_id)
    if ADMIN_ID:
        user = call.from_user
        admin_notice = await call.bot.send_message(
            ADMIN_ID,
            f"{custom_emoji('support', '💬')} <b>Новый тикет #{ticket_id}</b>\n"
            f"Пользователь: {escape(user.full_name)}\n"
            f"Username: @{escape(user.username or 'не указан')}\n"
            f"Telegram ID: <code>{user_id}</code>\n\n"
            "Нажми «Отвечать в этом тикете», затем просто отправляй сообщения в этот чат.",
            reply_markup=ticket_close_keyboard(ticket_id),
        )
        await record_ticket_chat_message(ticket_id, ADMIN_ID, admin_notice.message_id)


@router.callback_query(F.data == "admin:tickets")
async def admin_tickets_button(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    await call.answer()
    tickets = await list_tickets(20)
    if not tickets:
        await replace_screen(call, "Архив тикетов пока пуст.", admin_keyboard())
        return
    lines = ["<b>Последние тикеты</b>"]
    for ticket in tickets:
        status = "открыт" if ticket["status"] == "open" else "закрыт"
        lines.append(f"#{ticket['id']} · пользователь <code>{ticket['user_id']}</code> · {status}")
    lines.append("\nИстория: /ticket НОМЕР")
    await replace_screen(call, "\n".join(lines), admin_keyboard())


@router.callback_query(F.data == "admin:users")
@router.callback_query(F.data.startswith("admin:users:page:"))
async def admin_users(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    await call.answer()
    page = 0
    if call.data.startswith("admin:users:page:"):
        try:
            page = max(0, int(call.data.rsplit(":", 1)[1]))
        except ValueError:
            page = 0
    page_size = 8
    total = await count_users()
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, total_pages - 1)
    users = await list_users(page_size, page * page_size)
    lines = [f"<b>Пользователи</b> · всего: {total}", ""]
    lines.append("Выбери пользователя для управления:" if users else "Пока никто не запускал бота.")
    await replace_screen(call, "\n".join(lines), users_keyboard(users, page, total_pages))

@router.callback_query(F.data.startswith("admin:user:view:"))
async def admin_user_view(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    await call.answer()
    try:
        target_id = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return
    user = await get_user(target_id)
    if not user:
        await replace_screen(call, "Пользователь не найден.", admin_keyboard())
        return
    username = "@" + user["username"] if user["username"] else "не указан"
    status = "🚫 Заблокирован" if user["is_banned"] else "✅ Активен"
    info = (f"<b>Пользователь</b>\n\nИмя: <b>{escape(user['full_name'])}</b>\n"
            f"Username: <b>{escape(username)}</b>\nTelegram ID: <code>{target_id}</code>\n"
            f"Регистрация: <b>{escape(user['created_at'][:10])}</b>\nСтатус: <b>{status}</b>")
    await replace_screen(call, info, user_manage_keyboard(target_id, bool(user["is_banned"])))

@router.callback_query(F.data.startswith("admin:user:ban:"))
@router.callback_query(F.data.startswith("admin:user:unban:"))
async def admin_user_toggle_ban(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    parts = call.data.split(":")
    if len(parts) != 4 or not parts[3].isdigit():
        await call.answer("Некорректный ID.", show_alert=True)
        return
    action, target_id = parts[2], int(parts[3])
    if target_id == ADMIN_ID:
        await call.answer("Нельзя заблокировать главного администратора.", show_alert=True)
        return
    await set_banned(target_id, action == "ban")
    await call.answer("Пользователь заблокирован." if action == "ban" else "Пользователь разблокирован.")
    user = await get_user(target_id)
    if not user:
        await replace_screen(call, "Пользователь не найден.", admin_keyboard())
        return
    username = "@" + user["username"] if user["username"] else "не указан"
    status = "🚫 Заблокирован" if user["is_banned"] else "✅ Активен"
    info = (f"<b>Пользователь</b>\n\nИмя: <b>{escape(user['full_name'])}</b>\n"
            f"Username: <b>{escape(username)}</b>\nTelegram ID: <code>{target_id}</code>\n"
            f"Регистрация: <b>{escape(user['created_at'][:10])}</b>\nСтатус: <b>{status}</b>")
    await replace_screen(call, info, user_manage_keyboard(target_id, bool(user["is_banned"])))

@router.message(Command("tickets"))
async def admin_tickets_command(message: Message):
    await safe_delete(message)
    if not admin_only(message.from_user.id):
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
    await message.answer("\n".join(lines), reply_markup=admin_keyboard())


@router.message(Command("ticket"))
async def admin_ticket_history(message: Message):
    await safe_delete(message)
    if not admin_only(message.from_user.id):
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
    labels = {"bot": "Бот", "admin": "Администратор", "user": "Покупатель"}
    lines = [
        f"<b>Архив тикета #{ticket_id}</b>",
        f"Пользователь: <code>{ticket['user_id']}</code>",
        f"Статус: {'открыт' if ticket['status'] == 'open' else 'закрыт'}", "",
    ]
    for entry in entries:
        stamp = escape(entry["created_at"].replace("T", " ")[:19])
        lines.append(f"<b>{labels.get(entry['sender_role'], 'Участник')} · {stamp}</b>\n{escape(entry['message_text'])}")
    transcript = "\n\n".join(lines)
    for offset in range(0, len(transcript), 3800):
        await message.answer(transcript[offset:offset + 3800])


@router.message(Command("ban"))
async def admin_ban(message: Message):
    await safe_delete(message)
    if not admin_only(message.from_user.id):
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
    await safe_delete(message)
    if not admin_only(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /unban TELEGRAM_ID")
        return
    target = int(parts[1])
    await set_banned(target, False)
    await message.answer(f"{custom_emoji('success', '✅')} Пользователь <code>{target}</code> разблокирован.")


@router.callback_query(F.data.startswith("admin:ticket:select:"))
async def admin_select_ticket(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    ticket_id = int(call.data.rsplit(":", 1)[1])
    ticket = await get_ticket(ticket_id)
    if not ticket or ticket["status"] != "open":
        await call.answer("Тикет уже закрыт или не найден.", show_alert=True)
        return
    await set_active_admin_ticket(call.from_user.id, ticket_id)
    await call.answer(f"Выбран тикет #{ticket_id}")
    notice = await call.bot.send_message(
        call.from_user.id,
        f"💬 <b>Активный диалог: тикет #{ticket_id}</b>\n"
        "Теперь просто отправляй сюда сообщения — они будут доставлены этому пользователю.\n"
        "Чтобы переключиться, выбери другой тикет в его уведомлении или используй /reply НОМЕР.",
    )
    await record_ticket_chat_message(ticket_id, call.from_user.id, notice.message_id)

@router.callback_query(F.data.startswith("admin:ticket:close:"))
async def admin_close_ticket(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("Недостаточно прав.", show_alert=True)
        return
    ticket_id = int(call.data.rsplit(":", 1)[1])
    ticket = await get_ticket(ticket_id)
    if not ticket or not await close_ticket(ticket_id):
        await call.answer("Тикет уже закрыт или не найден.", show_alert=True)
        return
    await add_ticket_message(ticket_id, "bot", "Тикет закрыт")
    await clear_active_admin_ticket(call.from_user.id, ticket_id)
    await clear_ticket_chat(call.bot, ticket_id)
    await call.answer("Тикет закрыт.")
    await call.bot.send_message(
        ticket["user_id"], ticket_archived_text(ticket_id),
        reply_markup=main_menu_for(ticket["user_id"]),
    )
    await call.bot.send_message(
        call.from_user.id,
        f"✅ <b>Тикет #{ticket_id} закрыт.</b> Активный диалог завершён.",
        reply_markup=main_menu_for(call.from_user.id),
    )

@router.message(Command("reply"))
async def admin_select_ticket_command(message: Message):
    if not admin_only(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /reply НОМЕР_ТИКЕТА")
        return
    ticket_id = int(parts[1])
    ticket = await get_ticket(ticket_id)
    if not ticket or ticket["status"] != "open":
        await message.answer("Открытый тикет с таким номером не найден.")
        return
    await set_active_admin_ticket(message.from_user.id, ticket_id)
    notice = await message.answer(
        f"💬 <b>Активный диалог: тикет #{ticket_id}</b>\n"
        "Теперь просто отправляй сообщения в этот чат — они уйдут пользователю.",
    )
    await record_ticket_chat_message(ticket_id, message.chat.id, message.message_id)
    await record_ticket_chat_message(ticket_id, message.chat.id, notice.message_id)

@router.message()
async def support_messages(message: Message, state: FSMContext):
    if not message.from_user:
        return
    user_id = message.from_user.id

    if admin_only(user_id):
        ticket = await get_active_admin_ticket(user_id)
        if not ticket:
            return
        body = message_archive_text(message)
        await add_ticket_message(ticket["id"], "admin", body)
        await record_ticket_chat_message(ticket["id"], message.chat.id, message.message_id)
        copied = await message.bot.copy_message(
            chat_id=ticket["user_id"], from_chat_id=message.chat.id, message_id=message.message_id
        )
        await record_ticket_chat_message(ticket["id"], ticket["user_id"], copied.message_id)
        return

    if await user_blocked(user_id):
        await message.answer(blocked_text())
        return

    ticket = await get_open_ticket(user_id)
    if not ticket:
        return
    body = message_archive_text(message)
    await add_ticket_message(ticket["id"], "user", body)
    await record_ticket_chat_message(ticket["id"], message.chat.id, message.message_id)
    if ADMIN_ID:
        copied = await message.bot.copy_message(
            chat_id=ADMIN_ID, from_chat_id=message.chat.id, message_id=message.message_id
        )
        await record_ticket_chat_message(ticket["id"], ADMIN_ID, copied.message_id)
