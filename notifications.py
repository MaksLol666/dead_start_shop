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
        "Стоимость будет рассчитана в TON по актуальному курсу при создании счёта.\n\n"
        f"{custom_emoji('warning', '⚠️')} Оплата доступна только в TON."
    )


def premium_catalog_text() -> str:
    return (
        f"{custom_emoji('premium', '💎')} <b>Telegram Premium</b>\n\n"
        "Оформи Premium на удобный срок:\n"
        "• 3 месяца\n"
        "• 6 месяцев\n"
        "• 12 месяцев\n\n"
        "Стоимость будет рассчитана в TON по актуальному курсу при создании счёта.\n"
        f"{custom_emoji('warning', '⚠️')} Оплата доступна только в TON."
    )


def stars_preview_text(amount: int, rubles: Decimal) -> str:
    amount_label = f"{amount:,}".replace(",", " ")
    return (
        f"{custom_emoji('receipt', '🧾')} <b>Предварительный расчёт заказа</b>\n\n"
        f"Товар: {custom_emoji('stars', '⭐')} <b>{amount_label} Stars</b>\n"
        "Нажми кнопку ниже, чтобы создать счёт и узнать точную сумму в TON."
    )


def premium_preview_text(months: int, rubles: int) -> str:
    return (
        f"{custom_emoji('receipt', '🧾')} <b>Предварительный расчёт заказа</b>\n\n"
        f"Товар: {custom_emoji('premium', '💎')} <b>Telegram Premium на {months} мес.</b>\n"
        "Нажми кнопку ниже, чтобы создать счёт и узнать точную сумму в TON."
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



def payment_invoice_text(
    order_id: str, ton_amount: str, address: str, expires_at: str, network: str = "mainnet"
) -> str:
    return (
        f"{custom_emoji('payment', '💳')} <b>Счёт на оплату · заказ #{escape(order_id)}</b>\\n\\n"
        f"Сеть: <b>{escape(network.upper())}</b>\\n"
        f"К оплате: {custom_emoji('ton', '💎')} <b>{escape(ton_amount)} TON</b>\\n"
        f"Адрес: <code>{escape(address)}</code>\\n"
        f"Срок действия: <b>до {escape(expires_at)}</b>\\n\\n"
        "Отправь точную сумму одним переводом. После поступления бот автоматически проверит оплату."
    )


def payment_received_text(order_id: str) -> str:
    return (
        f"{custom_emoji('success', '✅')} <b>Оплата заказа #{escape(order_id)} получена.</b>\\n\\n"
        "Заказ передан администратору на дальнейшую обработку."
    )


def order_processing_text(order_id: str) -> str:
    return (
        f"{custom_emoji('processing', '🔄')} <b>Заказ #{escape(order_id)} обрабатывается администрацией.</b>\\n"
        "Мы сообщим, когда обработка завершится."
    )


def payment_expired_text(order_id: str) -> str:
    return (
        f"{custom_emoji('warning', '⚠️')} <b>Счёт по заказу #{escape(order_id)} истёк.</b>\\n\\n"
        "Если ты уже отправил TON, не оплачивай повторно — свяжись с поддержкой."
    )


def order_manual_review_text(order_id: str) -> str:
    return (
        f"{custom_emoji('warning', '⚠️')} <b>Заказ #{escape(order_id)} отправлен на проверку.</b>\\n\\n"
        "Платёж требует дополнительной проверки. Не оплачивай повторно — мы проверим ситуацию."
    )


def order_failed_text(order_id: str) -> str:
    return (
        f"{custom_emoji('error', '❌')} <b>Не удалось обработать заказ #{escape(order_id)}.</b>\\n\\n"
        "Обращение передано администратору. Не создавай повторную оплату, пока мы проверяем заказ."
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
