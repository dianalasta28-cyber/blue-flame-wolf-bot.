import logging
import os
import sqlite3
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    PreCheckoutQueryHandler, MessageHandler, ContextTypes, filters
)

# Токен задаётся только в переменных окружения хостинга.
BOT_TOKEN = os.environ["BOT_TOKEN"]
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@Princesaagent")

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
DB_PATH = BASE_DIR / "payments.sqlite3"

# Рублёвая цена показывается в каталоге.
# По согласованной схеме количество Stars равно числу рублей (1:1).
PRODUCTS = {
    "telegram_royal_heart": {
        "title": "Telegram Royal Heart",
        "description": "Сердце с логотипом Telegram",
        "price_rub": 990,
        "stars": 990,
        "file": "telegram_royal_heart.mp4",
        "emoji": "✈️",
    },
    "royal_panda": {
        "title": "Royal Panda",
        "description": "Милая панда в короне",
        "price_rub": 1590,
        "stars": 1590,
        "file": "royal_panda.mp4",
        "emoji": "🐼",
    },
    "royal_princess_001": {
        "title": "Royal Princess #001",
        "description": "Маска + королевский образ",
        "price_rub": 1690,
        "stars": 1690,
        "file": "royal_princess_001.mp4",
        "emoji": "👑",
    },
    "royal_teddy": {
        "title": "Royal Teddy",
        "description": "Чёрный мишка с сердцем",
        "price_rub": 1690,
        "stars": 1690,
        "file": "royal_teddy.mp4",
        "emoji": "🧸",
    },
    "royal_heart": {
        "title": "Royal Heart",
        "description": "Большое алмазное сердце",
        "price_rub": 1690,
        "stars": 1690,
        "file": "royal_heart.mp4",
        "emoji": "💎",
    },
    "royal_wolf_001": {
        "title": "Royal Wolf #001",
        "description": "Кибер-маска Blue Flame + фон на выбор",
        "price_rub": 1790,
        "stars": 1790,
        "file": "royal_wolf_001.mp4",
        "emoji": "🐺",
    },
    "royal_cat": {
        "title": "Royal Cat",
        "description": "Чёрная кошка с алмазным сердцем",
        "price_rub": 1890,
        "stars": 1890,
        "file": "royal_cat.mp4",
        "emoji": "🐱",
    },
    "royal_roses": {
        "title": "Royal Roses",
        "description": "Букет синих роз",
        "price_rub": 1990,
        "stars": 1990,
        "file": "royal_roses.mp4",
        "emoji": "🌹",
    },
}

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("blue_flame_wolf")


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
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
    for product_id, product in PRODUCTS.items():
        rows.append([
            InlineKeyboardButton(
                f'{product["emoji"]} {product["title"]} — {product["price_rub"]} ₽',
                callback_data=f"item:{product_id}",
            )
        ])
    rows.extend([
        [InlineKeyboardButton("📜 Условия покупки", callback_data="terms")],
        [InlineKeyboardButton("👑 Поддержка", callback_data="support")],
    ])
    return InlineKeyboardMarkup(rows)


def catalog_text():
    lines = [
        "👑 <b>BLUE FLAME WOLF × ROYAL</b>",
        "",
        "🔥 <b>NFT И ЦИФРОВЫЕ ПОДАРКИ | АВТОВЫДАЧА</b>",
        "",
    ]
    for p in PRODUCTS.values():
        lines.append(
            f'{p["emoji"]} <b>{p["title"]}</b> — {p["price_rub"]} ₽'
        )
        lines.append(f'   {p["description"]}')
    lines.extend([
        "",
        "Выберите товар ниже.",
        "Оплата внутри Telegram — Stars ⭐",
        "После подтверждения оплаты бот автоматически отправит подарок 🎁",
    ])
    return "\n".join(lines)


async def show_catalog(message):
    await message.reply_text(
        catalog_text(),
        parse_mode="HTML",
        reply_markup=catalog_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_catalog(update.effective_message)


async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_catalog(update.effective_message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Команды бота:\n"
        "/start — открыть каталог\n"
        "/catalog — показать товары\n"
        "/terms — условия покупки\n"
        "/support — поддержка"
    )


async def terms_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📜 УСЛОВИЯ ПОКУПКИ\n\n"
        "• Цены в каталоге указаны в рублях как ориентир.\n"
        "• Оплата цифровых товаров внутри Telegram принимается в Stars.\n"
        "• По согласованной схеме число Stars равно числу рублей в прайсе.\n"
        "• После успешного подтверждения платежа бот автоматически отправляет файл подарка.\n"
        "• Если файл не пришёл, напишите в поддержку."
    )


async def support_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"👑 Поддержка по заказам: {SUPPORT_USERNAME}"
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "terms":
        await terms_command(update, context)
        return
    if query.data == "support":
        await support_command(update, context)
        return

    if not query.data.startswith("item:"):
        return

    product_id = query.data.split(":", 1)[1]
    product = PRODUCTS.get(product_id)
    if not product:
        await query.message.reply_text("Товар не найден. Откройте /catalog.")
        return

    payload = f"{product_id}:{query.from_user.id}"
    invoice_link = await context.bot.create_invoice_link(
        title=product["title"],
        description=product["description"],
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=product["title"], amount=product["stars"])],
    )
    await query.message.reply_text(
        f'{product["emoji"]} <b>{product["title"]}</b>\n'
        f'{product["description"]}\n\n'
        f'Цена в каталоге: <b>{product["price_rub"]} ₽</b>\n'
        f'К оплате: <b>{product["stars"]} ⭐</b>\n\n'
        "Нажмите кнопку для оплаты:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                f'⭐ Оплатить {product["stars"]} Stars',
                url=invoice_link,
            )
        ]]),
    )


async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    try:
        product_id, buyer_id = query.invoice_payload.split(":", 1)
        product = PRODUCTS.get(product_id)
        valid = (
            product is not None
            and int(buyer_id) == query.from_user.id
            and query.currency == "XTR"
            and query.total_amount == product["stars"]
        )
    except (ValueError, TypeError):
        valid = False

    if not valid:
        await query.answer(
            ok=False,
            error_message="Не удалось проверить заказ. Вернитесь в каталог и попробуйте снова.",
        )
        return

    await query.answer(ok=True)


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payment = update.effective_message.successful_payment
    user_id = update.effective_user.id

    try:
        product_id, buyer_id = payment.invoice_payload.split(":", 1)
        product = PRODUCTS.get(product_id)
        if not product or int(buyer_id) != user_id:
            raise ValueError("Некорректная полезная нагрузка платежа")
        if payment.currency != "XTR" or payment.total_amount != product["stars"]:
            raise ValueError("Сумма или валюта платежа не совпадает")

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO payments
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    payment.telegram_payment_charge_id,
                    user_id,
                    product_id,
                    payment.total_amount,
                    payment.currency,
                ),
            )
            if cursor.rowcount == 0:
                await update.effective_message.reply_text(
                    "Этот платёж уже был обработан. Если подарок не пришёл, обратитесь в поддержку."
                )
                return

        await update.effective_message.reply_text(
            f'💙 Оплата за «{product["title"]}» прошла успешно! '
            "Сейчас отправлю ваш подарок."
        )

        gift_path = ASSETS_DIR / product["file"]
        if not gift_path.is_file():
            log.error("Не найден файл подарка: %s", gift_path)
            await update.effective_message.reply_text(
                "Оплата получена, но файл этого подарка ещё не добавлен. "
                f"Напишите в поддержку: {SUPPORT_USERNAME}"
            )
            return

        with gift_path.open("rb") as gift_file:
            if gift_path.suffix.lower() in {".mp4", ".mov"}:
                await update.effective_message.reply_video(
                    video=gift_file,
                    caption=f'🎁 {product["emoji"]} {product["title"]}\n'
                            "Спасибо за покупку! 💙",
                    supports_streaming=True,
                )
            elif gift_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                await update.effective_message.reply_photo(
                    photo=gift_file,
                    caption=f'🎁 {product["emoji"]} {product["title"]}\n'
                            "Спасибо за покупку! 💙",
                )
            else:
                await update.effective_message.reply_document(
                    document=gift_file,
                    caption=f'🎁 {product["title"]} — ваш подарок. Спасибо! 💙',
                )

    except Exception:
        log.exception("Ошибка обработки успешной оплаты")
        await update.effective_message.reply_text(
            f"Платёж получен. Если подарок не пришёл, обратитесь в поддержку: {SUPPORT_USERNAME}"
        )


def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("catalog", catalog))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("terms", terms_command))
    app.add_handler(CommandHandler("support", support_command))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))

    log.info("BLUE FLAME WOLF bot is starting")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
