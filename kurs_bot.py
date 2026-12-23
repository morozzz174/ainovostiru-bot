# -*- coding: utf-8 -*-
"""Бот курса «Нейросети с нуля» — один пост в день в канал t.me/kurs_ai74.

Контент: kurs_posts.py (пул постов, тема — обучение ИИ с нуля).
Состояние (какой пост по счёту, была ли публикация сегодня): kurs_state.json.

Запуск:
    python kurs_bot.py            # работать в фоне (long polling + расписание)
    python kurs_bot.py --test     # отправить один тестовый пост и выйти

Настройки в .env:
    KURS_BOT_TOKEN      — токен @AIGID74_bot
    KURS_CHANNEL_ID     — канал (по умолчанию @kurs_ai74)
    KURS_POST_TIME      — время публикации, ЧЧ:ММ (по умолчанию 10:00)
    KURS_TZ             — часовой пояс (по умолчанию Europe/Moscow)
    KURS_ADMIN_IDS      — id телеграм-пользователей для /post (пусто = все)
"""
import json
import asyncio
import logging
import os
import sys
import time
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.error import NetworkError, TelegramError, TimedOut
from telegram.ext import Application, CommandHandler, ContextTypes

import config
from kurs_posts import POSTS

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
    stream=sys.stdout,
)
logger = logging.getLogger("kurs_bot")

TOKEN = os.getenv("KURS_BOT_TOKEN", "").strip()
CHANNEL = os.getenv("KURS_CHANNEL_ID", "@kurs_ai74").strip()
POST_TIME = os.getenv("KURS_POST_TIME", "10:00").strip()
TZ_NAME = os.getenv("KURS_TZ", "Europe/Moscow").strip()
ADMIN_IDS = {
    int(x) for x in os.getenv("KURS_ADMIN_IDS", "").split(",") if x.strip().lstrip("-").isdigit()
}
STATE_FILE = os.path.join(config.BASE_DIR, "kurs_state.json")


def get_tz():
    try:
        return ZoneInfo(TZ_NAME)
    except Exception:
        logger.warning("Неверный часовой пояс %r, используем локальное время", TZ_NAME)
        return None


def post_time_now():
    """Текущее время в часовом поясе публикации."""
    tz = get_tz()
    return datetime.now(tz) if tz else datetime.now()


def parse_post_time():
    try:
        h, m = POST_TIME.split(":")
        return int(h), int(m)
    except Exception:
        logger.warning("Неверный KURS_POST_TIME %r, используем 10:00", POST_TIME)
        return 10, 0


# ---------------------------------------------------------------- состояние
def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"index": 0, "last_date": None, "total_sent": 0}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def next_post_text(state):
    return POSTS[state["index"] % len(POSTS)]


# ------------------------------------------------------------- публикация
async def send_next(app, force=False) -> bool:
    """Отправляет следующий пост в канал. False — уже отправлен сегодня."""
    state = load_state()
    today = post_time_now().date().isoformat()
    if not force and state.get("last_date") == today:
        logger.info("Сегодня пост уже был (%s), пропускаем", today)
        return False
    text = next_post_text(state)
    try:
        from telegram import LinkPreviewOptions

        msg = await app.bot.send_message(
            chat_id=CHANNEL,
            text=text,
            parse_mode="HTML",
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
    except TelegramError as e:
        logger.error("Не удалось отправить пост в %s: %s", CHANNEL, e)
        return False
    state["index"] = (state["index"] + 1) % len(POSTS)
    state["last_date"] = today
    state["total_sent"] = state.get("total_sent", 0) + 1
    save_state(state)
    logger.info(
        "Пост #%d отправлен в %s (message_id=%s, всего=%d)",
        state["index"], CHANNEL, msg.message_id, state["total_sent"],
    )
    return True


async def daily_job(context: ContextTypes.DEFAULT_TYPE):
    ok = await send_next(context.application)
    # Сеть недоступна и пост не ушёл — пробуем ещё раз через 10 минут.
    if not ok:
        state = load_state()
        if state.get("last_date") != post_time_now().date().isoformat():
            from datetime import timedelta

            context.job_queue.run_once(
                daily_job, when=timedelta(minutes=10), name="kurs_daily_retry"
            )
            logger.info("Повтор попытки публикации через 10 минут")


# ---------------------------------------------------------------- команды
def _admin_ok(update: Update) -> bool:
    if not ADMIN_IDS:
        return True
    return update.effective_user is not None and update.effective_user.id in ADMIN_IDS


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Бот курса «Нейросети с нуля».\n\n"
        f"Каждый день в {POST_TIME} ({TZ_NAME}) в канал {CHANNEL} "
        "уходит один урок-совет по теме обучения ИИ с нуля.\n\n"
        "Команды:\n"
        "/post — опубликовать следующий пост сейчас\n"
        "/next — показать, какой пост будет следующим\n"
        "/status — состояние пула и расписания\n"
        "/help — эта подсказка"
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)


async def cmd_next(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    n = state["index"] % len(POSTS) + 1
    await update.message.reply_text(
        f"📝 Следующий: пост {n} из {len(POSTS)} (по счёту {state['index'] + 1}):\n\n"
        + next_post_text(state)[:900],
        parse_mode="HTML",
    )


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    tz = get_tz()
    now = datetime.now(tz) if tz else datetime.now()
    await update.message.reply_text(
        f"📊 Статус бота курса\n"
        f"Канал: {CHANNEL}\n"
        f"Постов в пуле: {len(POSTS)}\n"
        f"Отправлено всего: {state.get('total_sent', 0)}\n"
        f"Последняя публикация: {state.get('last_date') or '—'}\n"
        f"Расписание: ежедневно в {POST_TIME} ({TZ_NAME})\n"
        f"Сейчас: {now.strftime('%d.%m.%Y %H:%M')}"
    )


async def cmd_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_ok(update):
        await update.message.reply_text("⛔ Команда доступна только администратору.")
        return
    ok = await send_next(context.application, force=True)
    if ok:
        await update.message.reply_text("✅ Пост опубликован в канале.")
    else:
        await update.message.reply_text("⚠️ Не удалось отправить (см. лог).")


# ---------------------------------------------------------------- сборка
def build_app() -> Application:
    from telegram.ext import ApplicationBuilder

    builder = ApplicationBuilder().token(TOKEN)
    if config.TELEGRAM_PROXY:
        from telegram.request import HTTPXRequest

        builder.request(
            HTTPXRequest(
                proxy=config.TELEGRAM_PROXY,
                connect_timeout=config.TG_CONNECT_TIMEOUT,
                read_timeout=config.TG_READ_TIMEOUT,
                write_timeout=config.TG_READ_TIMEOUT,
                pool_timeout=config.TG_CONNECT_TIMEOUT,
            )
        )
        logger.info("Telegram proxy: %s", config.TELEGRAM_PROXY)
    app = builder.build()
    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler("next", cmd_next))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("post", cmd_post))
    return app


def schedule_daily(app: Application):
    h, m = parse_post_time()
    tz = get_tz()
    when = dtime(hour=h, minute=m, tzinfo=tz) if tz else dtime(hour=h, minute=m)
    app.job_queue.run_daily(daily_job, time=when, name="kurs_daily")
    logger.info("Расписание: ежедневно в %02d:%02d (%s)", h, m, TZ_NAME)


async def catch_up(app: Application):
    """Если бот запустили после времени публикации и сегодня поста не было."""
    state = load_state()
    today = post_time_now().date().isoformat()
    h, m = parse_post_time()
    now = post_time_now()
    if state.get("last_date") == today:
        return
    if (now.hour, now.minute) >= (h, m):
        logger.info("Catch-up: сегодня поста ещё не было, публикуем")
        await send_next(app)


def main():
    if not TOKEN:
        logger.error("KURS_BOT_TOKEN не задан — заполните .env")
        return 1

    if "--test" in sys.argv:
        app = build_app()

        async def _test():
            await app.initialize()
            me = await app.bot.get_me()
            logger.info("Токен OK: @%s", me.username)
            ok = await send_next(app, force=True)
            await app.shutdown()
            return 0 if ok else 1

        return asyncio.run(_test())

    if "--once" in sys.argv:
        # Одноразовая публикация для GitHub Actions: без long polling.
        # Уже опубликовано сегодня — тихий выход 0 (без дубля).
        state = load_state()
        today = post_time_now().date().isoformat()
        if state.get("last_date") == today:
            logger.info("Сегодня пост уже опубликован (%s) — пропуск", today)
            return 0
        # Ночь: запуск мог прийти с большой задержкой от GitHub — не публикуем,
        # пост уйдёт в ближайший дневной запуск (state не трогаем).
        if not config.posting_window_open():
            logger.info(
                "Вне окна публикации %02d:00-%02d:00 %s — пропуск",
                config.QUIET_HOURS_START,
                config.QUIET_HOURS_END,
                config.QUIET_HOURS_TZ,
            )
            return 0

        async def _once():
            app = build_app()
            await app.initialize()
            try:
                me = await app.bot.get_me()
                logger.info("Токен OK: @%s", me.username)
                return 0 if await send_next(app, force=True) else 1
            finally:
                await app.shutdown()

        return asyncio.run(_once())

    async def welcome_job(context: ContextTypes.DEFAULT_TYPE):
        me = await context.bot.get_me()
        logger.info("Бот авторизован: @%s", me.username)
        await catch_up(context.application)

    # Telegram может быть недоступен в момент запуска (блокировка/обрыв сети):
    # при ошибке соединения пересобираем приложение и повторяем через 5 минут.
    while True:
        app = build_app()
        schedule_daily(app)
        # запускается сразу после старта polling'а: проверка токена + catch-up
        app.job_queue.run_once(welcome_job, when=0, name="kurs_welcome")
        logger.info(
            "Запуск long polling, канал: %s, постов в пуле: %d", CHANNEL, len(POSTS)
        )
        try:
            # PTB закрывает event loop при падении — заводим новый на каждую попытку
            asyncio.set_event_loop(asyncio.new_event_loop())
            app.run_polling(allowed_updates=Update.ALL_TYPES)
            return 0
        except (TimedOut, NetworkError) as e:
            logger.error("Telegram недоступен (%s) — повтор через 5 минут", e)
            time.sleep(300)
        except RuntimeError as e:
            logger.error("Сбой event loop (%s) — повтор через 5 минут", e)
            time.sleep(300)


if __name__ == "__main__":
    sys.exit(main())
