
import asyncio
import html
import hmac
import logging
import os
import re
import secrets
import sqlite3
from pathlib import Path

from aiohttp import web

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7309983007"))
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@PrincessaRoyal")

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "payments.sqlite3"

PRODUCTS = {
    "royal_princess": {
        "title": "ROYAL PRINCESS",
        "description": "Королевский подарок",
        "price": 1500,
        "emoji": "👑",
    },
    "royal_bouquet": {
        "title": "ROYAL BOUQUET",
        "description": "Королевский букет",
        "price": 1990,
        "emoji": "💐",
    },
    "royal_crystal": {
        "title": "ROYAL CRYSTAL",
        "description": "Кристалл Blue Flame",
        "price": 1790,
        "emoji": "💎",
    },
    "telegram_royal_heart": {
        "title": "TELEGRAM ROYAL HEART — BLUE FLAME",
        "description": "Сердце с логотипом Telegram",
        "price": 990,
        "emoji": "✈️",
    },
    "royal_heart": {
        "title": "ROYAL HEART — BLUE FLAME",
        "description": "Алмазное королевское сердце",
        "price": 1690,
        "emoji": "💙",
    },
    "royal_panda": {
        "title": "ROYAL PANDA",
        "description": "Панда в короне",
        "price": 1590,
        "emoji": "🐼",
    },
    "royal_princess_001": {
        "title": "ROYAL PRINCESS #001 — BLUE FLAME WOLF",
        "description": "Королевский образ Blue Flame Wolf",
        "price": 1690,
        "emoji": "👸",
    },
    "royal_teddy_001": {
        "title": "ROYAL TEDDY #001 — BLUE FLAME KING",
        "description": "Королевский мишка",
        "price": 1690,
        "emoji": "🧸",
    },
    "royal_roses_001": {
        "title": "ROYAL ROSES #001 — BLUE FLAME",
        "description": "Букет синих роз",
        "price": 1990,
        "emoji": "🌹",
    },
    "royal_cat_001": {
        "title": "ROYAL CAT #001",
        "description": "Королевская кошка",
        "price": 1890,
        "emoji": "🐱",
    },
    "royal_wolf_002": {
        "title": "ROYAL WOLF #002 — BLUE FLAME PRINCE",
        "description": "Blue Flame Prince",
        "price": 1100,
        "emoji": "🐺",
    },
    "royal_wolf_001": {
        "title": "ROYAL WOLF #001",
        "description": "Blue Flame Wolf",
        "price": 1790,
        "emoji": "🐺",
    },
}

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

log = logging.getLogger("blue_flame_wolf")
USERNAME_RE = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                charge_id TEXT NOT NULL UNIQUE,
                buyer_id INTEGER NOT NULL,
                buyer_name TEXT,
                product_id TEXT NOT NULL,
                amount INTEGER NOT NULL,
                recipient TEXT,
                comment TEXT,
                status TEXT NOT NULL DEFAULT 'awaiting_username',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                telegram_payment_charge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                product_id TEXT NOT NULL,
                total_amount INTEGER NOT NULL,
                currency TEXT NOT NULL
            )
        """)


def catalog_keyboard():
    rows = []

    for pid, product in PRODUCTS.items():
        rows.append([
            InlineKeyboardButton(
                f'{product["emoji"]} {product["title"]} — {product["price"]} ₽',
                callback_data=f"item:{pid}",
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "📜 Условия покупки",
            callback_data="terms",
        )
    ])
    rows.append([
        InlineKeyboardButton(
            "👑 Поддержка",
            callback_data="support",
        )
    ])

    return InlineKeyboardMarkup(rows)


def catalog_text():
    lines = [
        "👑 <b>BLUE FLAME WOLF × ROYAL</b>",
        "🔥 <b>NFT И ЦИФРОВЫЕ ПОДАРКИ</b>",
        "",
    ]

    for product in PRODUCTS.values():
        lines.append(
            f'{product["emoji"]} <b>{product["title"]}</b> — {product["price"]} ₽'
        )
        lines.append(f'   {product["description"]}')

    lines.extend([
        "",
        "Выберите подарок ниже. Оплата — Telegram Stars ⭐",
        "После оплаты бот запросит @username получателя и комментарий.",
        "Передача NFT выполняется продавцом через Getgems.",
    ])

    return "\n".join(lines)


async def show_catalog(message):
    await message.reply_text(
        catalog_text(),
        parse_mode="HTML",
        reply_markup=catalog_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("order_step", None)
    await show_catalog(update.effective_message)


async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_catalog(update.effective_message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "/start — каталог\n"
        "/catalog — каталог\n"
        "/terms — условия\n"
        "/support — поддержка\n"
        "/cancel — отменить ввод данных заказа"
    )


async def terms_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📜 УСЛОВИЯ ПОКУПКИ\n\n"
        "• Оплата цифрового товара принимается в Telegram Stars.\n"
        "• После оплаты укажите @username получателя.\n"
        "• Комментарий можно добавить или пропустить.\n"
        "• После этого заказ поступит продавцу.\n"
        "• NFT передаётся вручную через Getgems."
    )


async def support_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"👑 Поддержка: {SUPPORT_USERNAME}"
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("order_step", None)
    context.user_data.pop("order_id", None)

    await update.effective_message.reply_text(
        "Ввод данных заказа отменён. Чтобы вернуться в каталог, отправьте /catalog."
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query

    if q.data.startswith("admin_done:"):
        if q.from_user.id != ADMIN_ID:
            await q.answer(
                "Эта кнопка доступна только продавцу.",
                show_alert=True,
            )
            return
    else:
        await q.answer()

    if q.data == "terms":
        await terms_command(update, context)
        return

    if q.data == "support":
        await support_command(update, context)
        return

    if q.data.startswith("comment_skip:"):
        order_id = int(q.data.split(":", 1)[1])

        with db() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE id=? AND buyer_id=?",
                (order_id, q.from_user.id),
            ).fetchone()

            if not row or row["status"] != "awaiting_comment":
                await q.message.reply_text(
                    "Этот заказ уже обработан или не найден."
                )
                return

            conn.execute(
                "UPDATE orders SET comment='', status='awaiting_transfer' WHERE id=?",
                (order_id,),
            )

        context.user_data.pop("order_step", None)
        context.user_data.pop("order_id", None)

        await q.message.reply_text(
            "Спасибо! Данные заказа приняты. Продавец получил уведомление. 💙"
        )

        await notify_admin(context, order_id)
        return

    if q.data.startswith("admin_done:"):
        order_id = int(q.data.split(":", 1)[1])

        with db() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE id=?",
                (order_id,),
            ).fetchone()

            if not row:
                await q.answer("Заказ не найден.", show_alert=True)
                return

            conn.execute(
                "UPDATE orders SET status='transferred' WHERE id=?",
                (order_id,),
            )

        await q.edit_message_reply_markup(reply_markup=None)

        await q.message.reply_text(
            f"✅ Заказ #{order_id} отмечен как переданный. "
            "Убедись, что NFT действительно отправлен через Getgems."
        )

        try:
            await context.bot.send_message(
                chat_id=row["buyer_id"],
                text=(
                    f'🎁 Продавец отметил заказ #{order_id} '
                    f'«{PRODUCTS[row["product_id"]]["title"]}» '
                    "как переданный. Спасибо за покупку! 💙"
                ),
            )
        except Exception:
            log.exception("Не удалось уведомить покупателя")

        return

    if not q.data.startswith("item:"):
        return

    pid = q.data.split(":", 1)[1]
    product = PRODUCTS.get(pid)

    if not product:
        await q.message.reply_text(
            "Товар не найден. Откройте /catalog."
        )
        return

    invoice_link = await context.bot.create_invoice_link(
        title=product["title"][:32],
        description=product["description"][:255],
        payload=f"{pid}:{q.from_user.id}",
        provider_token="",
        currency="XTR",
        prices=[
            LabeledPrice(
                label=product["title"][:32],
                amount=product["price"],
            )
        ],
    )

    await q.message.reply_text(
        f'{product["emoji"]} <b>{product["title"]}</b>\n'
        f'{product["description"]}\n\n'
        f'Цена: <b>{product["price"]} ⭐</b>\n\n'
        "Нажмите для оплаты:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                f'⭐ Оплатить {product["price"]} Stars',
                url=invoice_link,
            )
        ]]),
    )


async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query

    try:
        pid, buyer_id = q.invoice_payload.split(":", 1)
        product = PRODUCTS.get(pid)

        valid = (
            product is not None
            and int(buyer_id) == q.from_user.id
            and q.currency == "XTR"
            and q.total_amount == product["price"]
        )
    except (ValueError, TypeError):
        valid = False

    if not valid:
        await q.answer(
            ok=False,
            error_message="Не удалось проверить заказ. Вернитесь в каталог.",
        )
    else:
        await q.answer(ok=True)


async def successful_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    msg = update.effective_message
    payment = msg.successful_payment
    user = update.effective_user

    try:
        pid, buyer_id = payment.invoice_payload.split(":", 1)
        product = PRODUCTS.get(pid)

        if not product or int(buyer_id) != user.id:
            raise ValueError("Invalid invoice payload")

        if (
            payment.currency != "XTR"
            or payment.total_amount != product["price"]
        ):
            raise ValueError("Payment amount/currency mismatch")

        with db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO payments VALUES (?, ?, ?, ?, ?)",
                (
                    payment.telegram_payment_charge_id,
                    user.id,
                    pid,
                    payment.total_amount,
                    payment.currency,
                ),
            )

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO orders
                (charge_id, buyer_id, buyer_name, product_id, amount, status)
                VALUES (?, ?, ?, ?, ?, 'awaiting_username')
                """,
                (
                    payment.telegram_payment_charge_id,
                    user.id,
                    user.full_name,
                    pid,
                    payment.total_amount,
                ),
            )

            row = conn.execute(
                "SELECT id FROM orders WHERE charge_id=?",
                (payment.telegram_payment_charge_id,),
            ).fetchone()

        if cur.rowcount == 0:
            await msg.reply_text(
                "Этот платёж уже зарегистрирован. Если нужна помощь, напишите в поддержку."
            )
            return

        context.user_data["order_step"] = "username"
        context.user_data["order_id"] = row["id"]

        await msg.reply_text(
            "✨ Спасибо за покупку! Оплата прошла успешно.\n\n"
            "🎁 Укажите Telegram @username получателя подарка.\n"
            "Например: @username\n\n"
            "Если у получателя нет username, напишите в поддержку. "
            "Отменить ввод: /cancel"
        )

    except Exception:
        log.exception("Payment processing failed")

        await msg.reply_text(
            "Платёж получен, но заказ требует проверки. "
            f"Напишите продавцу: {SUPPORT_USERNAME}"
        )


async def collect_order_details(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    step = context.user_data.get("order_step")
    order_id = context.user_data.get("order_id")

    if not step or not order_id:
        return

    value = (update.effective_message.text or "").strip()

    if step == "username":
        if not USERNAME_RE.fullmatch(value):
            await update.effective_message.reply_text(
                "Пожалуйста, введи корректный @username "
                "(5–32 символа: латинские буквы, цифры и _)."
            )
            return

        username = value if value.startswith("@") else "@" + value

        with db() as conn:
            cur = conn.execute(
                """
                UPDATE orders
                SET recipient=?, status='awaiting_comment'
                WHERE id=? AND buyer_id=? AND status='awaiting_username'
                """,
                (
                    username,
                    order_id,
                    update.effective_user.id,
                ),
            )

            if cur.rowcount == 0:
                await update.effective_message.reply_text(
                    "Не удалось найти активный заказ. Напишите в поддержку."
                )
                context.user_data.clear()
                return

        context.user_data["order_step"] = "comment"

        await update.effective_message.reply_text(
            "💌 Напиши комментарий к подарку или нажми «Пропустить».",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "Пропустить",
                    callback_data=f"comment_skip:{order_id}",
                )
            ]]),
        )
        return

    if step == "comment":
        if len(value) > 500:
            await update.effective_message.reply_text(
                "Комментарий слишком длинный. Максимум 500 символов."
            )
            return

        with db() as conn:
            conn.execute(
                """
                UPDATE orders
                SET comment=?, status='awaiting_transfer'
                WHERE id=? AND buyer_id=? AND status='awaiting_comment'
                """,
                (
                    value,
                    order_id,
                    update.effective_user.id,
                ),
            )

        context.user_data.pop("order_step", None)
        context.user_data.pop("order_id", None)

        await update.effective_message.reply_text(
            "✨ Спасибо за покупку! ✨\n\n"
            "🕒 Пожалуйста, ожидайте ответа продавца в течение 15 минут.\n"
            "Если продавец не ответил сразу, не переживайте — возможно, "
            "он сейчас занят и обязательно свяжется с вами чуть позже. 🙌\n"
            "💎 Благодарим за терпение и доверие! ❤️"
        )

        await notify_admin(context, order_id)


async def notify_admin(
    context: ContextTypes.DEFAULT_TYPE,
    order_id: int,
):
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id=?",
            (order_id,),
        ).fetchone()

    if not row:
        return

    product = PRODUCTS[row["product_id"]]

    text = (
        f"👑 <b>НОВЫЙ ОПЛАЧЕННЫЙ ЗАКАЗ #{row['id']}</b>\n\n"
        f'🎁 Товар: <b>{product["title"]}</b>\n'
        f'💳 Оплата: <b>{row["amount"]} ⭐</b>\n'
        f'👤 Покупатель: {html.escape(row["buyer_name"] or "не указано")}\n'
        f'🆔 ID покупателя: <code>{row["buyer_id"]}</code>\n'
        f'🎯 Получатель: <b>{html.escape(row["recipient"] or "не указан")}</b>\n'
        f'💌 Комментарий: {html.escape(row["comment"] or "нет")}\n'
        f'📌 Статус: {row["status"]}\n\n'
        "Передай NFT через Getgems вручную. "
        "После фактической передачи нажми кнопку ниже."
    )

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "✅ NFT действительно передан",
            callback_data=f"admin_done:{order_id}",
        )
    ]])

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=text,
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def post_init(application: Application):
    log.info("Bot initialized")


async def main():
    init_db()

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("catalog", catalog))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("terms", terms_command))
    application.add_handler(CommandHandler("support", support_command))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CallbackQueryHandler(buttons))
    application.add_handler(PreCheckoutQueryHandler(precheckout))
    application.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment)
    )
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            collect_order_details,
        )
    )

    webhook_secret = secrets.token_urlsafe(32)
    render_url = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
    port = int(os.environ.get("PORT", "10000"))

    await application.initialize()
    await post_init(application)
    await application.start()

    async def webhook_handler(request):
        received_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token",
            "",
        )

        if not hmac.compare_digest(received_secret, webhook_secret):
            return web.Response(status=403, text="Forbidden")

        try:
            data = await request.json()
            update = Update.de_json(data, application.bot)
            await application.process_update(update)
            return web.Response(text="OK")

        except Exception:
            log.exception("Webhook update processing failed")
            return web.Response(status=400, text="Bad Request")

    server = web.Application()
    server.router.add_post("/webhook", webhook_handler)

    runner = web.AppRunner(server)
    await runner.setup()

    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await application.bot.set_webhook(
        url=f"{render_url}/webhook",
        secret_token=webhook_secret,
        allowed_updates=Update.ALL_TYPES,
    )

    log.info(
        "BLUE FLAME WOLF × ROYAL webhook started on port %s",
        port,
    )

    try:
        await asyncio.Event().wait()

    finally:
        await runner.cleanup()
        await application.stop()
        await application.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
