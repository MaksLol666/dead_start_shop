import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import BOT_TOKEN, ADMIN_ID
from db import init_db
from handlers import router
from ton_payments import init_ton_db, ton_payment_monitor


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    if not ADMIN_ID:
        logging.warning("ADMIN_ID is not set: support tickets will not be forwarded to an administrator.")
    await init_db()
    await init_ton_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("Dead Star Shop bot is starting")
    monitor_task = asyncio.create_task(ton_payment_monitor(bot), name="ton-payment-monitor")
    try:
        await dp.start_polling(bot)
    finally:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
