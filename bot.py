
import logging
import asyncio
import json
import os
import time
import re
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

BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not BOT_TOKEN or not OPENAI_API_KEY:
    raise RuntimeError("ENV xato: TELEGRAM_TOKEN yoki OPENAI_API_KEY yo‘q")

client = OpenAI(api_key=OPENAI_API_KEY)

# ================= LOGGING =================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger(__name__)

# ================= CONSTANTS =================
MEMORY_FILE = "memory.json"
MAX_CONTEXT = 30
MERGE_TIMEOUT = 10  # soniya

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

# ================= MESSAGE BUFFER =================
MESSAGE_BUFFER = {}  # user_id -> {"text": str, "time": float}

# ================= TEXT NORMALIZATION =================
SALOM_RE = re.compile(
    r"^(salom|assalom|assalomu alaykum|"
    r"салом|ассалом|ассалому алайкум|"
    r"aka|opa|ака|опа|iltimos|илтимос)[,\s]+",
    re.IGNORECASE
)

def normalize_text(text: str) -> str:
    text = text.strip()
    text = SALOM_RE.sub("", text)
    return text.strip()

# ================= SMALL TALK =================
SMALL_TALK = {
    "salom","assalom","assalomu alaykum",
    "салом","ассалом","ассалому алайкум",
    "rahmat","raxmat","рахмат",
    "ok","xo'p","ha","yo'q",
    "qalesan","qandaysan",
    "нима гап","нима хабар"
}

def is_small_talk(text: str) -> bool:
    t = text.lower().strip()
    return t in SMALL_TALK

# ================= LEGAL KEYWORDS =================
# (qisqartirilgan ko‘rinish, lekin keng qamrovli va ishonchli)

LEGAL_KEYWORDS_LATIN = [
    "qonun","kodeks","modda","huquq","javobgarlik",
    "jinoyat","o‘g‘ir","talonchilik","firibgarlik",
    "sud","ariza","jarima","jazosi",
    "mehnat","ish haqi","ishdan bo‘shatish",
    "bank","kredit","qarz","foiz","ipoteka",
    "soliq","qqs","soliq qarzi",
    "yth","avariya","yo‘l hodisasi",
    "telefon","yo‘qoldi", "pensiya",
    "pensiyaga chiqish",
    "pensiya yoshi",
    "mehnat staji",
    "staj",
    "ish staji",
    "eng kam ish haqi",
    "oylik ish haqi",
    "davlat pensiyasi",
    "nafaqa","pasport","hujjat",
    "nikoh","ajrashish","aliment",
    "uy","yer","ijara","meros",
    "nima qilishim kerak","qayerga murojaat"
]

LEGAL_KEYWORDS_CYRILLIC = [
    "қонун","кодекс","модда","ҳуқуқ","жавобгарлик",
    "жиноят","ўғир","пенсия",
    "пенса",
    "пенсияга чиқиш",
    "пенсия ёши",
    "меҳнат стажи",
    "стаж",
    "иш стажи",
    "энг кам иш ҳақи",
    "кам иш ҳақи",
    "ойлик иш ҳақи",
    "пенсия тайинлаш",
    "давлат пенсияси",
    "ёшга доир пенсия",
    "нафақа","талончилик","фирибгарлик",
    "суд","ариза","жарима","жазоси",
    "меҳнат","иш ҳақи","ишдан бўшатиш",
    "банк","кредит","қарз","фоиз","ипотека",
    "солиқ","ққс","солиқ қарзи",
    "йтҳ","авария","йўл ҳодисаси",
    "телефон","йўқолди","паспорт","ҳужжат",
    "никоҳ","ажрашиш","алимент",
    "уй","ер","ижара","мерос",
    "нима қилишим керак","қаерга мурожаат" ,"pensiya","penсия","пенсия","пенса","пинсия","pensaga","pensiyaga chiqish",
    "пенсияга чиқиш","пенсия ёши","pensiya yoshi","ёшга доир пенсия",
    "mehnat staji","меҳнат стажи","staj","стаж","ish staji","иш стажи",
    "umumiy staj","умумий стаж","stajim","стажим","staj yetadimi","стаж етарлими",
    "nech yil staj","неч йил стаж","qancha yil","қанча йил",

    "ish haqi","иш ҳақи","ish haki","иш хакки","oylik","ойлик",
    "oylik ish haqi","ойлик иш ҳақи","eng kam ish haqi","энг кам иш ҳақи",
    "kam ish haqi","кам иш ҳақи","maosh","маош",
    "ish haqi berilmadi","иш ҳақи берилмади",
    "ish haqi kechikdi","иш ҳақи кечикди",

    "nafaqa","нафақа","ijtimoiy nafaqa","ижтимоий нафақа",
    "davlat pensiyasi","давлат пенсияси",
    "pensiya tayinlash","пенсия тайинлаш",
    "pensiya hisoblash","пенсия ҳисоблаш",
    "pensiya summasi","пенсия суммаси",
    "pensiya chiqadimi","пенсия чиқадими",
    "pensiya boladimi","пенса бўладими",

    "qonun","қонун","kodeks","кодекс","modda","модда",
    "mehnat kodeksi","меҳнат кодекси",
    "pensiya to‘g‘risida qonun","пенсия тўғрисидаги қонун",

    "ariza","ариза","hujjat","ҳужжат","ma'lumotnoma","маълумотнома",
    "qayerga murojaat","қаерга мурожаат",
    "nima qilishim kerak","нима қилишим керак",

    "bank","банк","kredit","кредит","qarz","қарз",
    "foiz","фоиз","ipoteka","ипотека",

    "soliq","солиқ","soliq qarzi","солиқ қарзи",
    "jarima","жарима","javobgarlik","жавобгарлик",

    "sud","суд","ariza berish","ариза бериш",
    "da'vo","даъво",

    "yth","йтҳ","yo‘l hodisasi","йўл ҳодисаси","avariya","авария",

    "nikoh","никоҳ","ajrashish","ажрашиш","aliment","алимент",

    "uy","уй","yer","ер","ijara","ижара","meros","мерос"
]

LEGAL_KEYWORDS = LEGAL_KEYWORDS_LATIN + LEGAL_KEYWORDS_CYRILLIC

def is_legal(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in LEGAL_KEYWORDS)

# ================= SYSTEM PROMPT =================
SYSTEM_PROMPT = """
Sen O‘zbekiston qonunchiligiga ixtisoslashgan yuridik yordamchi botsan.
Foydalanuvchi savolini va oldingi kontekstni hisobga olib javob ber.
Faqat huquqiy savollarga javob qaytar.
"""

# ================= ASK AI =================
async def ask_ai(user_id: str, text: str) -> str:
    USER_CONTEXT.setdefault(user_id, [])
    history = USER_CONTEXT[user_id]

    history.append({"role": "user", "content": text})
    history = history[-MAX_CONTEXT:]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history

    def call_openai():
        return client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages
        )

    response = await asyncio.to_thread(call_openai)
    answer = response.choices[0].message.content.strip()

    history.append({"role": "assistant", "content": answer})
    USER_CONTEXT[user_id] = history
    save_memory(USER_CONTEXT)

    return answer

# ================= HANDLER =================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user_id = str(update.effective_user.id)
    chat_id = update.effective_chat.id
    now = time.time()

    raw_text = update.message.text
    text = normalize_text(raw_text)

    # 1️⃣ small talk → jim
    if is_small_talk(text):
        return

    # 2️⃣ merge previous short messages
    if user_id in MESSAGE_BUFFER:
        last = MESSAGE_BUFFER[user_id]
        if now - last["time"] <= MERGE_TIMEOUT:
            text = last["text"] + " " + text
        del MESSAGE_BUFFER[user_id]

    # 3️⃣ agar 2 so‘zdan kam bo‘lsa → buffer
    if len(text.split()) < 2:
        MESSAGE_BUFFER[user_id] = {"text": text, "time": now}
        return

    # 4️⃣ HUQUQIY EMAS → MUTLAQ JIM
    if not is_legal(text):
        return

    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    answer = await ask_ai(user_id, text)
    await update.message.reply_text(answer)

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum.\n"
        "Savolingizni yozing. Faqat huquqiy masalalarda javob beraman."
    )

# ================= RUN =================
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("✅ YURIDIK BOT ISHGA TUSHDI ")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
