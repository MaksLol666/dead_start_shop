from html import escape
from decimal import Decimal
from emoji import custom_emoji


def format_rubles(value: Decimal | int | float) -> str:
    number = Decimal(str(value))
    if number == number.to_integral_value():
        return f"{number:,.0f}".replace(",", " ")
    rendered = f"{number:,.2f}"
    return rendered.replace(",", "_").replace(".", ",").replace("_", " ")


def welcome_text(first_name: str) -> str:
    return (
        f"{custom_emoji('success', '✅')} <b>Добро пожаловать в Dead Star Shop, {escape(first_name)}!</b>\n\n"
        "Здесь ты можешь приобрести Telegram Stars и Telegram Premium.\n"
        "Выбери нужный раздел в меню ниже."
    )


def stars_catalog_text() -> str:
    return (
        f"{custom_emoji('stars', '⭐')} <b>Покупка Telegram Stars</b>\n\n"
        "Выбери готовый набор или укажи собственное количество.\n"
        "Минимальный заказ — <b>50 Stars</b>.\n"
        "Стоимость одной звезды — <b>1,35 ₽</b>.\n\n"
        f"{custom_emoji('warning', '⚠️')} На этом пробном этапе оплата ещё не подключена."
    )


def premium_catalog_text() -> str:
    return (
        f"{custom_emoji('premium', '💎')} <b>Telegram Premium</b>\n\n"
        "Оформи Premium на удобный срок:\n"
        "• 3 месяца — <b>1 111 ₽</b>\n"
        "• 6 месяцев — <b>1 444 ₽</b>\n"
        "• 12 месяцев — <b>2 555 ₽</b>\n\n"
        "Выбери период подписки ниже.\n"
        f"{custom_emoji('warning', '⚠️')} На этом пробном этапе оплата ещё не подключена."
    )


def stars_preview_text(amount: int, rubles: Decimal) -> str:
    amount_label = f"{amount:,}".replace(",", " ")
    return (
        f"{custom_emoji('receipt', '🧾')} <b>Предварительный расчёт заказа</b>\n\n"
        f"Товар: {custom_emoji('stars', '⭐')} <b>{amount_label} Stars</b>\n"
        f"Стоимость: {custom_emoji('money', '💰')} <b>{format_rubles(rubles)} ₽</b>\n\n"
        "Это пробный расчёт. Счёт в TON и оплата появятся после подключения платёжного модуля."
    )


def premium_preview_text(months: int, rubles: int) -> str:
    return (
        f"{custom_emoji('receipt', '🧾')} <b>Предварительный расчёт заказа</b>\n\n"
        f"Товар: {custom_emoji('premium', '💎')} <b>Telegram Premium на {months} мес.</b>\n"
        f"Стоимость: {custom_emoji('money', '💰')} <b>{format_rubles(rubles)} ₽</b>\n\n"
        "Это пробный расчёт. Счёт в TON и оплата появятся после подключения платёжного модуля."
    )


def blocked_text() -> str:
    return f"{custom_emoji('error', '❌')} <b>Доступ к магазину ограничен.</b> Если считаешь это ошибкой, свяжись с администрацией."


def ticket_created_text(ticket_id: int) -> str:
    return (
        f"{custom_emoji('support', '💬')} <b>Тикет #{ticket_id} создан.</b>\n\n"
        "Опиши вопрос одним или несколькими сообщениями. Главный администратор ответит здесь.\n"
        "Одновременно можно иметь только один открытый тикет."
    )


def ticket_archived_text(ticket_id: int) -> str:
    return (
        f"{custom_emoji('success', '✅')} Тикет <b>#{ticket_id}</b> закрыт. "
        "Переписка сохранена в архиве."
    )



def payment_invoice_text(order_id: str, rubles: int | Decimal, ton_amount: str, expires_at: str) -> str:
    return (
        f"{custom_emoji('payment', '💳')} <b>Счёт на оплату · заказ #{escape(order_id)}</b>\\n\\n"
        f"К оплате: <b>{format_rubles(rubles)} ₽</b>\\n"
        f"Сумма в TON: {custom_emoji('ton', '💎')} <b>{escape(ton_amount)}</b>\\n"
        f"Срок действия: <b>15 минут</b> (до {escape(expires_at)})\\n\\n"
        "После перевода бот автоматически проверит поступление средств. Не отправляй оплату повторно."
    )


def payment_received_text(order_id: str) -> str:
    return (
        f"{custom_emoji('success', '✅')} <b>Оплата заказа #{escape(order_id)} получена.</b>\\n\\n"
        f"{custom_emoji('processing', '🔄')} Передаём заказ на выдачу."
    )


def order_processing_text(order_id: str) -> str:
    return (
        f"{custom_emoji('processing', '🔄')} <b>Заказ #{escape(order_id)} обрабатывается.</b>\\n"
        "Поставщик получил запрос. Мы сообщим, когда выдача завершится."
    )


def order_completed_text(order_id: str, product_name: str) -> str:
    return (
        f"{custom_emoji('success', '✅')} <b>Заказ #{escape(order_id)} выполнен!</b>\\n\\n"
        f"Товар: <b>{escape(product_name)}</b>\\n"
        "Спасибо за покупку в Dead Star Shop!"
    )


def payment_expired_text(order_id: str) -> str:
    return (
        f"{custom_emoji('warning', '⚠️')} <b>Счёт по заказу #{escape(order_id)} истёк.</b>\\n\\n"
        "Создай новый заказ, чтобы получить актуальную сумму в TON."
    )


def order_manual_review_text(order_id: str) -> str:
    return (
        f"{custom_emoji('warning', '⚠️')} <b>Заказ #{escape(order_id)} отправлен на проверку.</b>\\n\\n"
        "Оплата или выдача требуют дополнительной проверки. Не оплачивай повторно — мы проверим ситуацию."
    )


def order_failed_text(order_id: str) -> str:
    return (
        f"{custom_emoji('error', '❌')} <b>Не удалось автоматически выполнить заказ #{escape(order_id)}.</b>\\n\\n"
        "Обращение передано администратору. Не создавай повторную оплату, пока мы проверяем заказ."
    )
