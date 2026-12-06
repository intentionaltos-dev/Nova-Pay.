import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

import aiosqlite
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.constants import ParseMode
from telegram.error import (
    TelegramError, RetryAfter, Forbidden, BadRequest, NetworkError,
)
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
DB_PATH = "./novapay.db"
REGISTRATION_URL = "https://novakki.in/register?invite=cf4oov"

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("novapay")

if not TOKEN:
    logger.critical("TELEGRAM_BOT_TOKEN is not set. Set it in Railway Variables.")
    raise SystemExit(1)

# Timings (seconds)
DELAY_WELCOME_INFO = 10
DELAY_REGISTER_BUTTON = 30
DELAY_FIRST_REMINDER = 240       # 4 minutes before first reminder
REMINDER_INTERVAL = 1800         # 30 minutes between reminders
TICKER_INTERVAL = 30             # checks every 30 seconds

# ---------------------------------------------------------------------------
# Translations
# ---------------------------------------------------------------------------
T = {
    "en": {
        "choose_language": "Choose your Language",
        "welcome": (
            "Nice to have you here! Would you like to explore an earning "
            "opportunity of up to ₹50,000?"
        ),
        "btn_yes": "Yes, I want",
        "btn_no": "No, I have enough",
        "goodbye": (
            "Thank you for your time. If you change your mind, send /start "
            "any time to begin again."
        ),
        "welcome_info": (
            "<b>Welcome to NovaPay!</b>\n\n"
            "Our platform provides transactions in Indian Rupees (INR) and "
            "USDT, with a <b>4% transaction fee</b>.\n\n"
            "Our currently specified platform conversion quote is "
            "<b>1 USDT = ₹108.50</b>. This is NovaPay's quoted conversion "
            "rate at the time of writing; confirm the live rate on the "
            "registration page before transacting.\n\n"
            "We aim to provide fast transactions and 24/7 customer support.\n\n"
            "To access the service, please complete registration."
        ),
        "btn_register": "Click to Register",
        "register_note": (
            "The button below opens NovaPay's registration page. The link "
            "includes an invite code, which attributes your registration to "
            "this bot."
        ),
        # New Chatting Reminders
        "rem_1": "Hey..",
        "rem_2": "Hello, are you online?",
        "rem_3": "You forget something again",
        "rem_4": "Message admin now to get access and claim free ₹91,245 Indian Rupees (INR)",
        
        "help": (
            "<b>Commands</b>\n"
            "/start — Begin onboarding\n"
            "/help — This message\n"
            "/about — About NovaPay\n"
            "/language — Change language"
        ),
        "about": (
            "<b>About NovaPay</b>\n\n"
            "NovaPay provides information about the NovaPay digital payments "
            "platform and helps users reach its registration page. NovaPay is "
            "not a bank, payment processor, or investment platform."
        ),
        "language_changed": "Language updated.",
        "error": "Something went wrong. Please try again later.",
    },
    "hi": {
        "choose_language": "अपनी भाषा चुनें",
        "welcome": (
            "आपका स्वागत है! क्या आप ₹50,000 तक की कमाई के अवसर के बारे "
            "में जानना चाहेंगे?"
        ),
        "btn_yes": "हाँ, मुझे चाहिए",
        "btn_no": "नहीं, मेरे पास पर्याप्त है",
        "goodbye": (
            "आपके समय के लिए धन्यवाद। यदि आप अपना मन बदलें, तो दोबारा "
            "शुरू करने के लिए /start भेजें।"
        ),
        "welcome_info": (
            "<b>NovaPay में आपका स्वागत है!</b>\n\n"
            "हमारा प्लेटफ़ॉर्म भारतीय रुपये (INR) और USDT में लेनदेन प्रदान "
            "करता है, जिसमें <b>4% ट्रांजैक्शन फीस</b> है।\n\n"
            "हमारा वर्तमान में निर्दिष्ट प्लेटफ़ॉर्म रूपांतरण कोट है "
            "<b>1 USDT = ₹108.50</b>। यह लिखे जाने के समय NovaPay का कोट "
            "किया गया रूपांतरण दर है; लेनदेन से पहले रजिस्ट्रेशन पेज पर "
            "लाइव दर की पुष्टि करें।\n\n"
            "हमारा लक्ष्य तेज़ लेनदेन और 24/7 ग्राहक सहायता प्रदान करना है।\n\n"
            "सेवा का उपयोग करने के लिए, कृपया रजिस्ट्रेशन पूरा करें।"
        ),
        "btn_register": "रजिस्टर करने के लिए क्लिक करें",
        "register_note": (
            "नीचे दिया गया बटन NovaPay के रजिस्ट्रेशन पेज को खोलता है। "
            "लिंक में एक इनवाइट कोड शामिल है, जो आपके रजिस्ट्रेशन को इस "
            "बॉट से जोड़ता है।"
        ),
        # New Chatting Reminders (Hindi)
        "rem_1": "अरे..",
        "rem_2": "हैलो, क्या आप ऑनलाइन हैं?",
        "rem_3": "आप कुछ भूल गए हैं",
        "rem_4": "अभी एडमिन को मैसेज करें और मुफ्त ₹91,245 भारतीय रुपये (INR) का दावा करें",
        
        "help": (
            "<b>कमांड</b>\n"
            "/start — शुरू करें\n"
            "/help — यह संदेश\n"
            "/about — NovaPay के बारे में\n"
            "/language — भाषा बदलें"
        ),
        "about": (
            "<b>NovaPay के बारे में</b>\n\n"
            "NovaPay डिजिटल पेमेंट प्लेटफ़ॉर्म के बारे में जानकारी "
            "देता है और उपयोगकर्ताओं को उसके रजिस्ट्रेशन पेज तक पहुँचने "
            "में मदद करता है। NovaPay कोई बैंक, पेमेंट प्रोसेसर या निवेश "
            "प्लेटफ़ॉर्म नहीं है।"
        ),
        "language_changed": "भाषा अपडेट हो गई।",
        "error": "कुछ गलत हो गया। कृपया बाद में पुनः प्रयास करें।",
    },
}

def tr(lang: str, key: str) -> str:
    return T.get(lang, T["en"]).get(key, T["en"].get(key, key))

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
CREATE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    lang TEXT DEFAULT 'en',
    stage TEXT DEFAULT 'new',
    interested INTEGER DEFAULT 0,
    blocked INTEGER DEFAULT 0,
    reminders_active INTEGER DEFAULT 0,
    next_reminder_at TEXT,
    created_at TEXT
);
"""

async def db_init() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(CREATE_SQL)
        await db.commit()
    logger.info("DB ready at %s", DB_PATH)

async def db_upsert_user(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, created_at) VALUES (?, ?)",
            (user_id, datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()

async def db_set(user_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {cols} WHERE user_id=?", vals)
        await db.commit()

async def db_get(user_id: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

# ---------------------------------------------------------------------------
# Keyboards
# ---------------------------------------------------------------------------
def lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("English", callback_data="lang_en"),
        InlineKeyboardButton("हिंदी", callback_data="lang_hi"),
    ]])

def yes_no_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(tr(lang, "btn_yes"), callback_data="choice_yes"),
        InlineKeyboardButton(tr(lang, "btn_no"), callback_data="choice_no"),
    ]])

def register_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(tr(lang, "btn_register"), url=REGISTRATION_URL),
    ]])

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await db_upsert_user(update.effective_user.id)
    await update.message.reply_text(
        tr("en", "choose_language"), reply_markup=lang_keyboard()
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rec = await db_get(update.effective_user.id) or {}
    await update.message.reply_text(
        tr(rec.get("lang", "en"), "help"), parse_mode=ParseMode.HTML
    )

async def about_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rec = await db_get(update.effective_user.id) or {}
    await update.message.reply_text(
        tr(rec.get("lang", "en"), "about"), parse_mode=ParseMode.HTML
    )

async def language_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        tr("en", "choose_language"), reply_markup=lang_keyboard()
    )

# ---------------------------------------------------------------------------
# Callback router
# ---------------------------------------------------------------------------
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    user_id = q.from_user.id

    if data.startswith("lang_"):
        lang = "en" if data == "lang_en" else "hi"
        await db_upsert_user(user_id)
        await db_set(user_id, lang=lang, stage="lang_chosen")
        await q.edit_message_text(
            tr(lang, "welcome"), reply_markup=yes_no_keyboard(lang)
        )
        return

    rec = await db_get(user_id) or {"lang": "en", "stage": "new"}
    lang = rec.get("lang", "en")

    if data == "choice_no":
        if rec.get("stage") == "declined":
            return
        await db_set(user_id, interested=0, stage="declined", reminders_active=0)
        await q.edit_message_text(tr(lang, "goodbye"))
        return

    if data == "choice_yes":
        if rec.get("stage") in ("interested", "awaiting_register"):
            return
        await db_set(user_id, interested=1, stage="interested")
        await q.edit_message_text("⏳")
        context.application.create_task(_onboarding_flow(context, user_id, lang))
        return

async def _onboarding_flow(context, user_id: int, lang: str) -> None:
    await asyncio.sleep(DELAY_WELCOME_INFO)
    await context.bot.send_message(
        chat_id=user_id, text=tr(lang, "welcome_info"), parse_mode=ParseMode.HTML
    )
    await asyncio.sleep(DELAY_REGISTER_BUTTON)
    await context.bot.send_message(
        chat_id=user_id,
        text=tr(lang, "register_note"),
        reply_markup=register_keyboard(lang),
    )
    next_at = datetime.now(timezone.utc).timestamp() + DELAY_FIRST_REMINDER
    await db_set(
        user_id,
        stage="awaiting_register",
        reminders_active=1,
        next_reminder_at=datetime.fromtimestamp(next_at, timezone.utc).isoformat(),
    )

# ---------------------------------------------------------------------------
# Reminder ticker
# ---------------------------------------------------------------------------
async def ticker(context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.now(timezone.utc)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, lang, next_reminder_at "
            "FROM users WHERE reminders_active=1 AND blocked=0 "
            "AND next_reminder_at IS NOT NULL"
        ) as cur:
            rows = await cur.fetchall()

    for row in rows:
        try:
            due = datetime.fromisoformat(row["next_reminder_at"])
        except (ValueError, TypeError):
            continue
        if due > now:
            continue

        user_id = row["user_id"]
        lang = row["lang"]

        try:
            # Message 1: "Hey.."
            await context.bot.send_message(chat_id=user_id, text=tr(lang, "rem_1"))
            await asyncio.sleep(3)
            
            # Message 2: "Hello, are you online?"
            await context.bot.send_message(chat_id=user_id, text=tr(lang, "rem_2"))
            await asyncio.sleep(3)
            
            # Message 3: "You forget something again"
            await context.bot.send_message(chat_id=user_id, text=tr(lang, "rem_3"))
            await asyncio.sleep(3)
            
            # Message 4: "Message admin now..." (with register button)
            await context.bot.send_message(
                chat_id=user_id,
                text=tr(lang, "rem_4"),
                reply_markup=register_keyboard(lang),
            )

        except Forbidden:
            # User blocked the bot
            await db_set(user_id, blocked=1, reminders_active=0)
            continue
        except RetryAfter as e:
            await asyncio.sleep(int(e.retry_after) + 1)
            continue
        except (BadRequest, NetworkError, TelegramError) as e:
            logger.warning("Reminder to %s failed: %s", user_id, e)
            continue

        # Schedule next reminder in 30 minutes
        next_at = now.timestamp() + REMINDER_INTERVAL
        await db_set(
            user_id,
            next_reminder_at=datetime.fromtimestamp(next_at, timezone.utc).isoformat(),
        )

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled exception:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(tr("en", "error"))
        except TelegramError:
            pass

# ---------------------------------------------------------------------------
# Post-init + main
# ---------------------------------------------------------------------------
async def post_init(app: Application) -> None:
    await db_init()
    app.job_queue.run_repeating(
        ticker, interval=TICKER_INTERVAL, first=TICKER_INTERVAL, name="ticker"
    )
    logger.info("Reminder ticker registered (%ss).", TICKER_INTERVAL)

def build_app() -> Application:
    app = (
        ApplicationBuilder()
        .token(TOKEN)
        .post_init(post_init)
        .concurrent_updates(False)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("about", about_cmd))
    app.add_handler(CommandHandler("language", language_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_error_handler(error_handler)
    return app

def main() -> None:
    app = build_app()
    logger.info("NovaPay starting | db=%s | register=%s", DB_PATH, REGISTRATION_URL)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

if __name__ == "__main__":
    main()
