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
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    PreCheckoutQueryHandler, MessageHandler, ContextTypes, filters,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7309983007"))
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@PrincessaRoyal")
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "payments.sqlite3"
USERNAME_RE = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")

# Цены в Telegram Stars. Скидка 30% применена к 11 позициям.
# ROYAL PANDA за 15 Stars отображается в каталоге, но оплата отключена,
# пока не настроена безопасная передача NFT из Getgems.
PRODUCTS = {
    "royal_princess": {"title": "ROYAL PRINCESS", "description": "Королевский подарок", "price": 1050, "emoji": "👑"},
    "royal_bouquet": {"title": "ROYAL BOUQUET", "description": "Королевский букет", "price": 1390, "emoji": "💐"},
    "royal_crystal": {"title": "ROYAL CRYSTAL", "description": "Кристалл Blue Flame", "price": 1250, "emoji": "💎"},
    "telegram_royal_heart": {"title": "TELEGRAM ROYAL HEART — BLUE FLAME", "description": "Сердце с логотипом Telegram", "price": 690, "emoji": "✈️"},
    "royal_heart": {"title": "ROYAL HEART — BLUE FLAME", "description": "Алмазное королевское сердце", "price": 1180, "emoji": "💙"},
    "royal_panda": {"title": "ROYAL PANDA — BLUE FLAME", "description": "Эксклюзив из коллекции ROYAL · Token ID 6 · Rare · 15 Stars", "price": 15, "emoji": "🐼", "enabled": False},
    "royal_princess_001": {"title": "ROYAL PRINCESS #001 — BLUE FLAME WOLF", "description": "Королевский образ Blue Flame Wolf", "price": 1180, "emoji": "👸"},
    "royal_teddy_001": {"title": "ROYAL TEDDY #001 — BLUE FLAME KING", "description": "Королевский мишка", "price": 1180, "emoji": "🧸"},
    "royal_roses_001": {"title": "ROYAL ROSES #001 — BLUE FLAME", "description": "Букет синих роз", "price": 1390, "emoji": "🌹"},
    "royal_cat_001": {"title": "ROYAL CAT #001", "description": "Королевская кошка", "price": 1320, "emoji": "🐱"},
    "royal_wolf_002": {"title": "ROYAL WOLF #002 — BLUE FLAME PRINCE", "description": "Blue Flame Prince", "price": 770, "emoji": "🐺"},
    "royal_wolf_001": {"title": "ROYAL WOLF #001", "description": "Blue Flame Wolf", "price": 1250, "emoji": "🐺"},
}

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("blue_flame_wolf")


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
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
        if "recipient_id" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN recipient_id INTEGER")
        if "claim_token" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN claim_token TEXT")


def catalog_keyboard():
    rows = []
    for pid, product in PRODUCTS.items():
        if product.get("enabled", True):
            callback = f"item:{pid}"
            suffix = ""
        else:
            callback = f"panda_info"
            suffix = " · NFT"
        rows.append([InlineKeyboardButton(
            f'{product["emoji"]} {product["title"]} — {product["price"]} ⭐{suffix}',
            callback_data=callback,
        )])
    rows += [
        [InlineKeyboardButton("📜 Условия покупки", callback_data="terms")],
        [InlineKeyboardButton("👑 Поддержка", callback_data="support")],
    ]
    return InlineKeyboardMarkup(rows)


def catalog_text():
    lines = [
        "👑 <b>BLUE FLAME WOLF × ROYAL</b>",
        "🔥 <b>NFT И ЦИФРОВЫЕ ПОДАРКИ</b>",
        "",
    ]
    for product in PRODUCTS.values():
        lines.extend([
            f'{product["emoji"]} <b>{html.escape(product["title"])}</b> — {product["price"]} ⭐',
            f'   {html.escape(product["description"])}',
        ])
    lines.extend([
        "",
        "Выберите товар ниже. Оплата доступных позиций — Telegram Stars ⭐",
        "После оплаты бот попросит @username получателя.",
        "Настоящий Telegram Gift отправляется отдельно после проверки доступности подарка и баланса Stars бота.",
        "🐼 ROYAL PANDA — NFT из Getgems. Цена 15 ⭐ указана в каталоге, но оформление оплаты временно отключено до настройки передачи NFT.",
    ])
    return "\n".join(lines)


async def show_catalog(message):
    await message.reply_text(catalog_text(), parse_mode="HTML", reply_markup=catalog_keyboard())


async def notify_admin(context: ContextTypes.DEFAULT_TYPE, order_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not row or row["status"] != "awaiting_transfer" or not row["recipient_id"]:
        return
    product = PRODUCTS[row["product_id"]]
    text = (
        f"👑 <b>ЗАКАЗ ГОТОВ К ОТПРАВКЕ #{row['id']}</b>\n\n"
        f'🎁 Товар магазина: <b>{html.escape(product["title"])}</b>\n'
        f'💳 Оплата покупателя: <b>{row["amount"]} ⭐</b>\n'
        f'👤 Покупатель: {html.escape(row["buyer_name"] or "не указано")}\n'
        f'🆔 ID покупателя: <code>{row["buyer_id"]}</code>\n'
        f'🎯 Получатель: <b>{html.escape(row["recipient"] or "не указан")}</b>\n'
        f'🆔 ID получателя: <code>{row["recipient_id"]}</code>\n'
        f'💌 Комментарий: {html.escape(row["comment"] or "нет")}\n'
        f'📌 Статус: {row["status"]}\n\n'
        "Оба шага выполнены: получатель подтвердил аккаунт, комментарий добавлен или пропущен.\n"
        "Проверь доступные подарки и баланс: /gifts и /balance.\n"
        f'Для отправки: <code>/sendgift {row["id"]} ID_ПОДАРКА</code>'
    )
    await context.bot.send_message(chat_id=ADMIN_ID, text=text, parse_mode="HTML")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("order_step", None)
    args = context.args
    if args and args[0].startswith("claim_"):
        parts = args[0].split("_", 2)
        if len(parts) == 3 and parts[1].isdigit():
            order_id, token = int(parts[1]), parts[2]
            with db() as conn:
                row = conn.execute(
                    "SELECT * FROM orders WHERE id=? AND claim_token=?",
                    (order_id, token),
                ).fetchone()
                if row and row["status"] not in ("sent", "cancelled"):
                    current_user = update.effective_user
                    expected = (row["recipient"] or "").lstrip("@").casefold()
                    actual = (current_user.username or "").casefold()
                    if not expected or not actual or actual != expected:
                        await update.effective_message.reply_text(
                            f"Эта ссылка предназначена для аккаунта @{expected}. "
                            "Открой её из нужного Telegram-аккаунта."
                        )
                        return
                    if row["recipient_id"] is not None:
                        if row["recipient_id"] == current_user.id:
                            await update.effective_message.reply_text("🎁 Ты уже подтверждён как получатель этого заказа. 💙")
                        else:
                            await update.effective_message.reply_text("Для этого заказа получатель уже подтверждён.")
                        return
                    cur = conn.execute(
                        """UPDATE orders
                        SET recipient_id=?,
                            status=CASE WHEN comment IS NOT NULL THEN 'awaiting_transfer' ELSE 'awaiting_comment' END
                        WHERE id=? AND claim_token=? AND recipient_id IS NULL""",
                        (current_user.id, order_id, token),
                    )
                    updated = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
                    if cur.rowcount == 1:
                        await update.effective_message.reply_text(
                            f"🎁 Получатель подтверждён для заказа #{order_id}!\n"
                            "Продавец получит уведомление, когда будут выполнены остальные шаги заказа. 💙"
                        )
                        if updated and updated["status"] == "awaiting_transfer":
                            await notify_admin(context, order_id)
                        return
        await update.effective_message.reply_text("Ссылка получателя недействительна или заказ уже закрыт.")
        return
    await show_catalog(update.effective_message)


async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_catalog(update.effective_message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "/start — каталог и подтверждение получателя\n/catalog — каталог\n"
        "/terms — условия\n/support — поддержка\n/cancel — отменить ввод\n\n"
        "Команды продавца: /balance, /gifts, /sendgift НОМЕР ID_ПОДАРКА"
    )


async def terms_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📜 УСЛОВИЯ ПОКУПКИ\n\n"
        "• Оплата доступных товаров принимается в Telegram Stars.\n"
        "• После оплаты покупатель вводит @username получателя (можно свой).\n"
        "• Получатель должен открыть специальную ссылку от бота именно из аккаунта с указанным @username.\n"
        "• Продавец получает уведомление только после подтверждения получателя и завершения шага с комментарием.\n"
        "• Доступность подарков и баланс Stars проверяются перед отправкой.\n"
        "• Названия товаров — авторский каталог; фактический Telegram Gift выбирается из доступного списка Telegram.\n"
        "• ROYAL PANDA — отдельная NFT из коллекции Getgems; цена 15 Stars пока информационная, оплата отключена до настройки передачи NFT."
    )


async def support_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(f"👑 Поддержка: {SUPPORT_USERNAME}")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("order_step", None)
    context.user_data.pop("order_id", None)
    await update.effective_message.reply_text("Ввод данных заказа отменён. Отправьте /catalog для возврата.")


async def balance_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        balance = await context.bot.get_my_star_balance()
        await update.effective_message.reply_text(f"⭐ Баланс Stars бота: {balance.amount}")
    except Exception:
        log.exception("Could not read bot Stars balance")
        await update.effective_message.reply_text("Не удалось получить баланс Stars. Проверь журнал Render.")


async def gifts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        available = await context.bot.get_available_gifts()
        if not available.gifts:
            await update.effective_message.reply_text("Сейчас Telegram не вернул доступных подарков для бота.")
            return
        lines = ["🎁 <b>ДОСТУПНЫЕ TELEGRAM GIFTS</b>", ""]
        for gift in available.gifts:
            line = f"⭐ Цена: {gift.star_count} Stars\nID: <code>{html.escape(gift.id)}</code>"
            if gift.remaining_count is not None:
                line += f"\nОсталось: {gift.remaining_count}"
            if gift.personal_remaining_count is not None:
                line += f"\nЛимит для бота: {gift.personal_remaining_count}"
            lines.extend([line, ""])
        result_text = "\n".join(lines)
        for start_at in range(0, len(result_text), 3900):
            await update.effective_message.reply_text(result_text[start_at:start_at + 3900], parse_mode="HTML")
    except Exception:
        log.exception("Could not get available gifts")
        await update.effective_message.reply_text("Не удалось получить список подарков Telegram.")


async def sendgift_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    raw = update.effective_message.text or ""
    parts = raw.split(maxsplit=2)
    if len(parts) != 3 or not parts[1].isdigit():
        await update.effective_message.reply_text(
            "Формат: /sendgift НОМЕР_ЗАКАЗА ID_ПОДАРКА\n"
            "ID возьми из команды /gifts. Отправка настоящая и после неё отменить подарок нельзя."
        )
        return

    order_id, gift_id = int(parts[1]), parts[2].strip()
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()

    if not row:
        await update.effective_message.reply_text("Заказ не найден.")
        return
    if row["status"] != "awaiting_transfer":
        await update.effective_message.reply_text(f"Заказ пока не готов к отправке. Статус: {row['status']}")
        return
    if not row["recipient_id"]:
        await update.effective_message.reply_text("Получатель ещё не подтвердил аккаунт. Не отправляю подарок.")
        return

    try:
        gifts = await context.bot.get_available_gifts()
        gift = next((g for g in gifts.gifts if g.id == gift_id), None)
        if gift is None:
            await update.effective_message.reply_text("Такого ID сейчас нет в доступном списке. Обнови /gifts.")
            return

        balance = await context.bot.get_my_star_balance()
        if balance.amount < gift.star_count:
            await update.effective_message.reply_text(
                f"Недостаточно Stars у бота: есть {balance.amount}, нужно {gift.star_count}. Подарок не отправлен."
            )
            return

        await context.bot.send_gift(
            gift_id=gift.id,
            user_id=row["recipient_id"],
            text=(row["comment"] or "")[:128] or None,
        )
        with db() as conn:
            conn.execute("UPDATE orders SET status='sent' WHERE id=? AND status='awaiting_transfer'", (order_id,))

        await update.effective_message.reply_text(
            f"✅ Telegram Gift отправлен получателю по заказу #{order_id}.\n"
            f"Подарок стоил {gift.star_count} Stars."
        )
        try:
            await context.bot.send_message(
                chat_id=row["buyer_id"],
                text=f'🎁 Подарок по заказу #{order_id} «{PRODUCTS[row["product_id"]]["title"]}» отправлен! 💙',
            )
        except Exception:
            log.exception("Could not notify buyer")
    except Exception:
        log.exception("Gift sending failed")
        await update.effective_message.reply_text(
            "Telegram не подтвердил отправку. Проверь журнал Render и историю Stars, прежде чем повторять команду."
        )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.data == "terms":
        await terms_command(update, context)
        return
    if q.data == "support":
        await support_command(update, context)
        return
    if q.data == "panda_info":
        await q.message.reply_text(
            "🐼 ROYAL PANDA — BLUE FLAME\n"
            "Цена в каталоге: 15 ⭐\n"
            "Коллекция: ROYAL · Token ID 6 · Rare.\n\n"
            "Это NFT на Getgems, а не обычный Telegram Gift. "
            "Оплата через бота пока отключена, пока не настроена передача NFT покупателю.\n"
            f"Поддержка: {SUPPORT_USERNAME}"
        )
        return

    if q.data.startswith("comment_skip:"):
        order_id = int(q.data.split(":", 1)[1])
        with db() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE id=? AND buyer_id=?",
                (order_id, q.from_user.id),
            ).fetchone()
            if not row or row["status"] not in ("awaiting_comment", "awaiting_recipient"):
                await q.message.reply_text("Этот заказ уже обработан или не найден.")
                return
            conn.execute(
                """UPDATE orders
                SET comment='',
                    status=CASE WHEN recipient_id IS NOT NULL THEN 'awaiting_transfer' ELSE 'awaiting_recipient' END
                WHERE id=?""",
                (order_id,),
            )
            updated = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        context.user_data.pop("order_step", None)
        context.user_data.pop("order_id", None)
        if updated and updated["status"] == "awaiting_transfer":
            await q.message.reply_text("Спасибо! Получатель подтверждён, заказ готов. Продавец получил уведомление. 💙")
            await notify_admin(context, order_id)
        else:
            await q.message.reply_text("Комментарий пропущен. Осталось дождаться подтверждения получателя по ссылке. 💙")
        return

    if not q.data.startswith("item:"):
        return
    pid = q.data.split(":", 1)[1]
    product = PRODUCTS.get(pid)
    if not product:
        await q.message.reply_text("Товар не найден. Откройте /catalog.")
        return
    if not product.get("enabled", True):
        await q.message.reply_text(
            "🐼 ROYAL PANDA указана в каталоге за 15 ⭐, но оплата временно отключена: "
            "это NFT Getgems, и сначала нужно настроить её передачу покупателю."
        )
        return

    invoice_link = await context.bot.create_invoice_link(
        title=product["title"][:32],
        description=product["description"][:255],
        payload=f"{pid}:{q.from_user.id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=product["title"][:32], amount=product["price"])],
    )
    await q.message.reply_text(
        f'{product["emoji"]} <b>{html.escape(product["title"])}</b>\n{html.escape(product["description"])}\n\n'
        f'Цена: <b>{product["price"]} ⭐</b>\n\nНажмите для оплаты:',
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(f'⭐ Оплатить {product["price"]} Stars', url=invoice_link)
        ]]),
    )


async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query
    try:
        pid, buyer_id = q.invoice_payload.split(":", 1)
        product = PRODUCTS.get(pid)
        valid = (
            product is not None and product.get("enabled", True)
            and int(buyer_id) == q.from_user.id
            and q.currency == "XTR" and q.total_amount == product["price"]
        )
    except (ValueError, TypeError):
        valid = False
    await q.answer(
        ok=valid,
        error_message=None if valid else "Не удалось проверить заказ. Вернитесь в каталог.",
    )


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    payment = msg.successful_payment
    user = update.effective_user
    try:
        pid, buyer_id = payment.invoice_payload.split(":", 1)
        product = PRODUCTS.get(pid)
        if not product or not product.get("enabled", True) or int(buyer_id) != user.id:
            raise ValueError("Invalid invoice payload")
        if payment.currency != "XTR" or payment.total_amount != product["price"]:
            raise ValueError("Payment amount/currency mismatch")

        with db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO payments VALUES (?, ?, ?, ?, ?)",
                (payment.telegram_payment_charge_id, user.id, pid, payment.total_amount, payment.currency),
            )
            cur = conn.execute(
                """INSERT OR IGNORE INTO orders
                (charge_id, buyer_id, buyer_name, product_id, amount, status)
                VALUES (?, ?, ?, ?, ?, 'awaiting_username')""",
                (payment.telegram_payment_charge_id, user.id, user.full_name, pid, payment.total_amount),
            )
            row = conn.execute(
                "SELECT id FROM orders WHERE charge_id=?",
                (payment.telegram_payment_charge_id,),
            ).fetchone()

        if cur.rowcount == 0:
            await msg.reply_text("Этот платёж уже зарегистрирован. Если нужна помощь, напишите в поддержку.")
            return

        context.user_data["order_step"] = "username"
        context.user_data["order_id"] = row["id"]
        await msg.reply_text(
            "✨ Спасибо за покупку! Оплата прошла успешно.\n\n"
            "🎁 Введите @username получателя.\n"
            "Если подарок предназначен вам, укажите свой собственный @username.\n\n"
            "Затем бот создаст персональную ссылку. Её нужно открыть из Telegram-аккаунта "
            "с указанным @username и нажать Start.\n"
            "Отменить ввод: /cancel"
        )
    except Exception:
        log.exception("Payment processing failed")
        await msg.reply_text(f"Платёж получен, но заказ требует проверки. Напишите продавцу: {SUPPORT_USERNAME}")


async def collect_order_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    step = context.user_data.get("order_step")
    order_id = context.user_data.get("order_id")
    if not step or not order_id:
        return
    value = (update.effective_message.text or "").strip()

    if step == "username":
        if not USERNAME_RE.fullmatch(value):
            await update.effective_message.reply_text("Введи корректный @username (5–32 символа: латинские буквы, цифры и _).")
            return
        username = value if value.startswith("@") else "@" + value
        token = secrets.token_urlsafe(18).replace("-", "").replace("_", "")
        with db() as conn:
            cur = conn.execute(
                """UPDATE orders SET recipient=?, claim_token=?, status='awaiting_comment'
                WHERE id=? AND buyer_id=? AND status='awaiting_username'""",
                (username, token, order_id, update.effective_user.id),
            )
        if cur.rowcount == 0:
            await update.effective_message.reply_text("Не удалось найти активный заказ. Напишите в поддержку.")
            context.user_data.pop("order_step", None)
            context.user_data.pop("order_id", None)
            return

        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start=claim_{order_id}_{token}"
        context.user_data["order_step"] = "comment"
        await update.effective_message.reply_text(
            f"🎯 Получатель указан: {html.escape(username)}\n\n"
            "Отправь ему эту ссылку. Её должен открыть именно Telegram-аккаунт с указанным @username и нажать Start:\n"
            f"{link}\n\n"
            "После подтверждения напиши комментарий к подарку или нажми «Пропустить».",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Пропустить", callback_data=f"comment_skip:{order_id}")
            ]]),
            disable_web_page_preview=True,
        )
        return

    if step == "comment":
        if len(value) > 500:
            await update.effective_message.reply_text("Комментарий слишком длинный. Максимум 500 символов.")
            return
        with db() as conn:
            cur = conn.execute(
                """UPDATE orders
                SET comment=?,
                    status=CASE WHEN recipient_id IS NOT NULL THEN 'awaiting_transfer' ELSE 'awaiting_recipient' END
                WHERE id=? AND buyer_id=? AND status IN ('awaiting_comment', 'awaiting_recipient')""",
                (value, order_id, update.effective_user.id),
            )
            updated = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        context.user_data.pop("order_step", None)
        context.user_data.pop("order_id", None)
        if cur.rowcount == 1 and updated and updated["status"] == "awaiting_transfer":
            await update.effective_message.reply_text(
                "✨ Спасибо! Получатель подтвердил аккаунт, заказ готов. Продавец получил уведомление. 💙"
            )
            await notify_admin(context, order_id)
        elif cur.rowcount == 1:
            await update.effective_message.reply_text(
                "✨ Комментарий сохранён. Осталось дождаться, пока получатель подтвердит аккаунт по ссылке. 💙"
            )
        else:
            await update.effective_message.reply_text("Не удалось обновить заказ. Напишите в поддержку.")


async def post_init(application: Application):
    log.info("Bot initialized")


async def main():
    init_db()
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("catalog", catalog))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("terms", terms_command))
    application.add_handler(CommandHandler("support", support_command))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CommandHandler("balance", balance_command))
    application.add_handler(CommandHandler("gifts", gifts_command))
    application.add_handler(CommandHandler("sendgift", sendgift_command))
    application.add_handler(CallbackQueryHandler(buttons))
    application.add_handler(PreCheckoutQueryHandler(precheckout))
    application.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, collect_order_details))

    webhook_secret = secrets.token_urlsafe(32)
    render_url = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
    port = int(os.environ.get("PORT", "10000"))
    await application.initialize()
    await post_init(application)
    await application.start()

    async def webhook_handler(request):
        received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(received, webhook_secret):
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
    log.info("BLUE FLAME WOLF × ROYAL webhook started on port %s", port)
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await application.stop()
        await application.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
