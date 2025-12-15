import logging
import asyncio
import json
import os
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from telegram.constants import ChatAction
from openai import OpenAI
from dotenv import load_dotenv

# ================= ENV =================
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")

client = OpenAI(api_key=OPENAI_API_KEY)

# ================= LOGGING =================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ================= CONSTANTS =================
MAX_CONTEXT = 50
MEMORY_FILE = "memory.json"

# ================= MEMORY =================
def load_memory():
    if not os.path.exists(MEMORY_FILE):
        return {}
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_memory(data):
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

USER_CONTEXT = load_memory()

# ================= IGNORE (FAQAT EMOJI) =================
IGNORE_LIST = ["😂", "😅", "🤣", "👍", "❤️", "🔥"]

def is_ignored(text: str) -> bool:
    text = text.strip()
    return len(text) <= 3 and text in IGNORE_LIST

# ================= LEGAL KEYWORDS =================
LEGAL_KEYWORDS_LATIN = [
    "ichki ishlar", "militsiya", "politsiya",
    "odam urib yubor", "urib yubord",
    "yo‘l hodisasi", "yo‘l-transport hodisasi", "yth",
    "avariya", "baxtsiz hodisa",
    "ehtiyotsizlik", "jarohat", "tan jarohati",
    "o‘lim", "jinoyat", "javobgarlik",
    "jarima", "sud", "ariza", "kodeks",
    "mehnat", "ish haqi", "shartnoma"
]

LEGAL_KEYWORDS_CYRILLIC = [
    "ички ишлар", "милиция", "полиция", "мвд", "миб",
    "одам уриб юбор", "уриб юборд",
    "йўл ҳодисаси", "йўл-транспорт ҳодисаси", "йтҳ",
    "авария", "бахтсиз ҳодиса",
    "эҳтиётсизлик", "жароҳат", "тан жароҳати",
    "ўлим", "жиноят", "жавобгарлик",
    "жарима", "суд", "ариза", "кодекс",
    "меҳнат", "иш ҳақи", "шартнома"
]

LEGAL_KEYWORDS = LEGAL_KEYWORDS_LATIN + LEGAL_KEYWORDS_CYRILLIC

def is_legal_question(text: str) -> bool:
    text = text.lower()
    return any(word in text for word in LEGAL_KEYWORDS)

# ================= SYSTEM PROMPT =================
AI_SYSTEM_PROMPT = """
Sen O‘zbekiston qonunchiligiga ixtisoslashgan professional yuridik yordamchi botsan.

Qoidalar:
- FAQAT huquqiy savollarga javob ber.
- Javob aniq, rasmiy va qonunga asoslangan bo‘lsin.
- Tegishli kodeks va modda ko‘rsatilishi shart.
- Takror savol bo‘lsa ham javob ber.
"""

# ================= ASK AI =================
async def ask_ai(user_id: int, user_text: str):
    if user_id not in USER_CONTEXT:
        USER_CONTEXT[user_id] = []

    history = USER_CONTEXT[user_id]

    # ❗ takror bo‘lsa ham qo‘shamiz
    history.append({"role": "user", "content": user_text})

    if len(history) > MAX_CONTEXT:
        history = history[-MAX_CONTEXT:]

    messages = [{"role": "system", "content": AI_SYSTEM_PROMPT}]
    messages += history

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages
        )

        ai_text = response.choices[0].message.content.strip()

        # ❗ agar AI jim bo‘lsa – majburiy javob
        if not ai_text:
            ai_text = (
                "Savolingiz huquqiy masalaga taalluqli. "
                "Iltimos, holatni biroz batafsilroq bayon qiling."
            )

        history.append({"role": "assistant", "content": ai_text})
        USER_CONTEXT[user_id] = history
        save_memory(USER_CONTEXT)

        return ai_text

    except Exception as e:
        logger.error(f"AI error: {e}")
        return None

# ================= TYPING =================
async def send_typing(context, chat_id):
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await asyncio.sleep(1)
    except:
        pass

# ================= MESSAGE HANDLER =================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    user_id = update.effective_user.id

    # emoji
    if is_ignored(text):
        return

    # faqat huquqiy savollar
    if not is_legal_question(text):
        return

    await send_typing(context, update.effective_chat.id)

    answer = await ask_ai(user_id, text)
    if answer:
        await update.message.reply_text(answer)

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum.\n"
        "Men faqat O‘zbekiston qonunchiligiga oid huquqiy savollarga javob beraman."
    )

# ================= RUN =================
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("✅ Yuridik bot ishga tushdi")
    app.run_polling()

if __name__ == "__main__":
    main()
