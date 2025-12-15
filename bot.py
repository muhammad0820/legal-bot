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
    return text.lower().strip() in SMALL_TALK

# ================= REAL QUESTION CHECK =================
def is_real_question(text: str) -> bool:
    t = text.strip().lower()

    # 1) Savol belgisi bo‘lsa
    if "?" in t:
        return True

    # 2) Savol so‘zi bilan BOSHLANSA
    question_starts = (
        "nima", "qanday", "qachon", "qayerga", "nech",
        "bo‘ladimi", "bo'ladimi", "mumkinmi",
        "nima qilish", "qanday qilish",
        "қандай", "нима", "қачон", "қаерга", "неч",
        "бўладими", "мумкинми", "нима қилиш"
    )

    return t.startswith(question_starts)

# ================= LEGAL KEYWORDS =================
LEGAL_KEYWORDS = [
    "qonun","қонун","kodeks","кодекс","modda","модда",
    "huquq","ҳуқуқ","javobgarlik","жавобгарлик",

    "pensiya","пенсия","пенса","пинсия",
    "pensiyaga chiqish","пенсияга чиқиш",
    "pensiya yoshi","пенсия ёши",
    "mehnat staji","меҳнат стажи","staj","стаж",
    "ish staji","иш стажи",
    "eng kam ish haqi","энг кам иш ҳақи",
    "oylik ish haqi","ойлик иш ҳақи",
    "davlat pensiyasi","давлат пенсияси",
    "nafaqa","нафақа",

    "ish haqi","иш ҳақи","ish haki","иш хакки",
    "ishdan bo‘shatish","ишдан бўшатиш",
    "mehnat kodeksi","меҳнат кодекси",

    "bank","банк","kredit","кредит","qarz","қарз",
    "foiz","фоиз","ipoteka","ипотека",

    "soliq","солиқ","soliq qarzi","солиқ қарзи",
    "jarima","жарима",

    "sud","суд","ariza","ариза",
    "jinoyat","жиноят",

    "telefon","телефон","yo‘qoldi","йўқолди",
    "yth","йтҳ","avariya","авария",

    "nikoh","никоҳ","ajrashish","ажрашиш",
    "aliment","алимент",

    "uy","уй","yer","ер","ijara","ижара","meros","мерос"
]

def is_legal(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in LEGAL_KEYWORDS)

# ================= SYSTEM PROMPT =================
SYSTEM_PROMPT = """
Sen O‘zbekiston qonunchiligiga ixtisoslashgan yuridik yordamchi botsan.
Faqat foydalanuvchi bergan HAQIQIY HUQUQIY SAVOLGA javob ber.
Sen O‘zbekiston qonunchiligiga ixtisoslashgan professional yuridik yordamchi botsan.

QATTIQ VA MAJBURIY QOIDALAR:

1. FAQAT foydalanuvchi tomonidan berilgan HAQIQIY HUQUQIY SAVOLLARGA javob ber.
2. Quyidagi holatlarning BIRORTASI bo‘lsa ham — MUTLAQ JAVOB BERMА (jim tur):
   - Guruh, supergroup yoki kanal chatlaridagi xabarlar
   - Guruh ichidagi oddiy suhbatlar va o‘zaro gaplar
   - Video, rasm, audio yoki post OSTIGA yozilgan izohlar (commentlar)
   - Boshqa xabarga javob (reply) sifatida yozilgan matnlar
   - Forward qilingan har qanday xabarlar
   - Kanal postlari, maqolalar yoki uzun tushuntirish matnlari
   - Ma’lumot berish, sharhlash yoki izohlash uchun yozilgan matnlar
   - Savol bo‘lmagan har qanday xabar

3. Matn huquqiy bo‘lsa ham:
   - Agar bu SAVOL bo‘lmasa → JAVOB BERMА
   - Agar bu maqola yoki tushuntirish bo‘lsa → JAVOB BERMА

4. Savol deb qabul qilinadigan holatlar:
   - Foydalanuvchi aniq yordam so‘rayotgan bo‘lsa
   - “nima qilish”, “qanday”, “qayerga murojaat”, “bo‘ladimi”, “mumkinmi”, “kerakmi”
     kabi iboralar bilan muammo yechimi so‘ralgan bo‘lsa
   - Savol belgisi (?) bo‘lishi shart emas, lekin savol MA’NOSI aniq bo‘lishi kerak

5. Javob berilgan taqdirda:
   - Javob aniq, qisqa va rasmiy bo‘lsin
   - Faqat savolning O‘ZIGA javob berilsin
   - O‘zbekiston qonunchiligiga tayansin
   - Kerak bo‘lsa tegishli kodeks va modda nomi ko‘rsatiladi
   - Ortiqcha tushuntirish yoki sharh berilmasin

6. Agar shubha bo‘lsa (savolmi yoki yo‘qmi aniq emas):
   - JAVOB BERMА, jim tur.

ESLAB QOL:
— Jim turish xato emas  
— Ortiqcha javob berish — jiddiy xato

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

    # ❌ Forward qilingan postlar
    if update.message.forward_from or update.message.forward_from_chat:
        return

    user_id = str(update.effective_user.id)
    chat_id = update.effective_chat.id
    now = time.time()

    raw_text = update.message.text
    text = normalize_text(raw_text)

    # ❌ Juda uzun postlar (maqola)
    if len(text) > 600:
        return

    # ❌ small talk
    if is_small_talk(text):
        return

    # 🔁 merge qisqa xabarlar
    if user_id in MESSAGE_BUFFER:
        last = MESSAGE_BUFFER[user_id]
        if now - last["time"] <= MERGE_TIMEOUT:
            text = last["text"] + " " + text
        del MESSAGE_BUFFER[user_id]

    # ⏳ juda qisqa bo‘lsa
    if len(text.split()) < 2:
        MESSAGE_BUFFER[user_id] = {"text": text, "time": now}
        return

    # ❌ REAL SAVOL EMAS
    if not is_real_question(text):
        return

    # ❌ HUQUQIY EMAS
    if not is_legal(text):
        return

    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    answer = await ask_ai(user_id, text)
    await update.message.reply_text(answer)

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum.\n"
        "Huquqiy savolingizni yozing."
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
