
import logging
import os
import sqlite3
from pathlib import Path

from telegram import LabeledPrice, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, PreCheckoutQueryHandler,
    MessageHandler, ContextTypes, filters,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@Princesaagent")
PRICE_STARS = 500
TITLE = "Royal Princess #001 — BLUE FLAME WOLF"
DESCRIPTION = "Цифровой подарок BLUE FLAME WOLF. После успешной оплаты вы получите видео с маской."
BASE_DIR = Path(__file__).resolve().parent
PREVIEW = BASE_DIR / "assets" / "preview_blue_flame_wolf.jpg"
GIFT_VIDEO = BASE_DIR / "assets" / "blue_flame_wolf_gift.mp4"
DB_PATH = BASE_DIR / "payments.sqlite3"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger(__name__)


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                telegram_payment_charge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                total_amount INTEGER NOT NULL,
                currency TEXT NOT NULL
            )
        """)


def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⭐ Купить за 500 Stars", callback_data="buy_gift")],
        [InlineKeyboardButton("📜 Условия покупки", callback_data="terms")],
        [InlineKeyboardButton("👑 Поддержка", callback_data="support")],
    ])


async def send_catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    caption = (
        "👑 <b>Royal Princess #001</b>\n"
        "💙 <b>BLUE FLAME WOLF</b>\n\n"
        "Эксклюзивный цифровой подарок.\n"
        "Нажмите кнопку ниже, чтобы приобрести его за 500 Telegram Stars ⭐\n"
        "После успешной оплаты бот автоматически отправит видео с маской 🎁"
    )
    with PREVIEW.open("rb") as photo:
        await update.effective_message.reply_photo(
            photo=photo, caption=caption, parse_mode="HTML",
            reply_markup=main_keyboard()
        )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_catalog(update, context)


async def gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_catalog(update, context)


async def buy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_catalog(update, context)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Команды:\n/start — открыть подарок\n/gift — посмотреть подарок\n"
        "/buy — купить подарок\n/terms — условия покупки\n/support — поддержка"
    )


async def terms(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Условия покупки:\n"
        "• Стоимость: 500 Telegram Stars.\n"
        "• После подтверждения оплаты бот отправляет видео BLUE FLAME WOLF.\n"
        "• Пожалуйста, не закрывайте чат до получения подарка.\n"
        "• Цифровой контент предоставляется в электронном виде."
    )


async def support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(f"По вопросам покупки: {SUPPORT_USERNAME}")


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "terms":
        await query.message.reply_text(
            "Стоимость — 500 Telegram Stars. Видео с маской отправляется "
            "автоматически после успешной оплаты."
        )
    elif query.data == "support":
        await query.message.reply_text(f"Поддержка: {SUPPORT_USERNAME}")
    elif query.data == "buy_gift":
        prices = [LabeledPrice(label="BLUE FLAME WOLF", amount=PRICE_STARS)]
        link = await context.bot.create_invoice_link(
            title=TITLE,
            description=DESCRIPTION,
            payload=f"blue_flame_wolf:{query.from_user.id}",
            provider_token="",
            currency="XTR",
            prices=prices,
        )
        await query.message.reply_text(
            "🎁 Ваш подарок ждёт вас!\nНажмите ниже, чтобы оплатить 500 ⭐.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Оплатить 500 ⭐", url=link)]
            ])
        )


async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    await query.answer(ok=True)


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payment = update.effective_message.successful_payment
    charge_id = payment.telegram_payment_charge_id
    user_id = update.effective_user.id

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO payments VALUES (?, ?, ?, ?)",
            (charge_id, user_id, payment.total_amount, payment.currency),
        )

    await update.effective_message.reply_text(
        "💙 Оплата прошла успешно! Ваш BLUE FLAME WOLF уже здесь."
    )
    try:
        with GIFT_VIDEO.open("rb") as video:
            await update.effective_message.reply_video(
                video=video,
                caption="👑 Royal Princess #001\n💙 BLUE FLAME WOLF\n\nВаш подарок. Спасибо за покупку! 🎁",
                supports_streaming=True,
            )
    except Exception:
        log.exception("Не удалось отправить видео после оплаты")
        await update.effective_message.reply_text(
            "Оплата получена, но видео не удалось отправить автоматически. "
            f"Напишите в поддержку: {SUPPORT_USERNAME}"
        )


async def unknown_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Чтобы открыть подарок, используйте /start или /gift."
    )


def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("gift", gift))
    app.add_handler(CommandHandler("buy", buy_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("terms", terms))
    app.add_handler(CommandHandler("support", support))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_text))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
