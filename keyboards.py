from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from emoji import EMOJI


def main_menu_for(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="Купить Stars", callback_data="menu:stars", icon_custom_emoji_id=EMOJI["stars"]),
            InlineKeyboardButton(text="Купить Premium", callback_data="menu:premium", icon_custom_emoji_id=EMOJI["premium"]),
        ],
        [InlineKeyboardButton(text="Техническая поддержка", callback_data="menu:support", icon_custom_emoji_id=EMOJI["support"])],
        [InlineKeyboardButton(text="Мой профиль", callback_data="menu:profile", icon_custom_emoji_id=EMOJI["profile"])],
    ]
    if user_id == 1691654877:
        rows.append([InlineKeyboardButton(
            text="Админ-панель", callback_data="admin:open", icon_custom_emoji_id=EMOJI["admin"]
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


MAIN_MENU = main_menu_for(0)


def back_keyboard(target: str = "menu:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Назад", callback_data=target, icon_custom_emoji_id=EMOJI["back"]),
        InlineKeyboardButton(text="Главное меню", callback_data="menu:home", icon_custom_emoji_id=EMOJI["home"]),
    ]])


def stars_keyboard() -> InlineKeyboardMarkup:
    packages = [50, 100, 250, 500, 1000]
    rows = []
    for index in range(0, len(packages), 2):
        rows.append([
            InlineKeyboardButton(
                text=f"{amount:,}".replace(",", " ") + " Stars",
                callback_data=f"stars:package:{amount}",
                icon_custom_emoji_id=EMOJI["stars"],
            ) for amount in packages[index:index + 2]
        ])
    rows.append([InlineKeyboardButton(
        text="Своё количество", callback_data="stars:custom", icon_custom_emoji_id=EMOJI["quantity"]
    )])
    rows.append([InlineKeyboardButton(
        text="Назад", callback_data="menu:home", icon_custom_emoji_id=EMOJI["back"]
    )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def premium_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="3 месяца", callback_data="premium:3", icon_custom_emoji_id=EMOJI["premium"]),
            InlineKeyboardButton(text="6 месяцев", callback_data="premium:6", icon_custom_emoji_id=EMOJI["premium"]),
            InlineKeyboardButton(text="12 месяцев", callback_data="premium:12", icon_custom_emoji_id=EMOJI["premium"]),
        ],
        [InlineKeyboardButton(text="Назад", callback_data="menu:home", icon_custom_emoji_id=EMOJI["back"])],
    ])


def ticket_close_keyboard(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Закрыть тикет", callback_data=f"admin:ticket:close:{ticket_id}",
            icon_custom_emoji_id=EMOJI["success"]
        )
    ]])


def admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Тикеты", callback_data="admin:tickets", icon_custom_emoji_id=EMOJI["support"])],
        [InlineKeyboardButton(text="Главное меню", callback_data="menu:home", icon_custom_emoji_id=EMOJI["home"])],
    ])
