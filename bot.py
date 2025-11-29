import logging
import asyncio
import json
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from openai import OpenAI
import os
from dotenv import load_dotenv

# ------------ ENV ------------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")

client = OpenAI(api_key=OPENAI_API_KEY)

# ------------ LOGGING ------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ------------ CONSTANTS ------------
MAX_CONTEXT = 70
MEMORY_FILE = "memory.json"
GLOBAL_MEMORY_FILE = "global_memory.json"


# ------------ GLOBAL MEMORY ------------
def load_global_memory():
    if not os.path.exists(GLOBAL_MEMORY_FILE):
        return {"global": []}
    try:
        with open(GLOBAL_MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"global": []}


def save_global_memory(data):
    with open(GLOBAL_MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


GLOBAL_CONTEXT = load_global_memory()


def add_global_memory(msg):
    GLOBAL_CONTEXT["global"].append(msg)
    if len(GLOBAL_CONTEXT["global"]) > 70:
        GLOBAL_CONTEXT["global"] = GLOBAL_CONTEXT["global"][-70:]
    save_global_memory(GLOBAL_CONTEXT)


# ------------ LOCAL MEMORY ------------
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

# ------------ IGNORE LIST ------------
IGNORE_LIST = [
    "salom", "asalomu alaykum", "hello", "hi", "qalesan", "nima gap", "hayr",
    "brat", "aka", "uka", "jon", "bot", "qale", "qalaysan", "hmm", "xa", "yo", "ok",
    "rahmat", "☺️", "😂", "😅", "🤣", "👍", "❤️", "🔥", "😉", "😊", "mmm", "aaa", "alo",
    "hm", "ha", "yo'q", "bor", "yoq", "ee", "shu"
]


def is_ignored(text: str):
    text = text.lower().strip()
    for word in IGNORE_LIST:
        if text == word or text.startswith(word):
            return True
    return False


# ------------ HUQUQIY SO'ZLARNI ANIQLASH ------------
LEGAL_KEYWORDS = [
    "modda", "jarima", "kodeks", "qonun", "ma'muriy", "jinoyat",
    "mehnat", "oilaviy", "mas'uliyat", "javobgarlik", "huquq", "ariza",
    "sud", "prokuratura", "shartnoma", "soliq", "yashash joyi", "fuqarolik"
]


def is_legal_question(text):
    text_low = text.lower().strip()

    # Agar matnda savol belgisi bo'lsa
    if "?" in text_low:
        return True

    # Agar huquqiy so'zlardan biri mavjud bo'lsa
    for word in LEGAL_KEYWORDS:
        if word in text_low:
            return True

    return False


# ------------ SUPER PROMPT (JOYLANGAN) ------------
AI_SYSTEM_PROMPT = """
Sen – O‘zbekiston qonunchiligiga ixtisoslashgan yuridik yordamchi AI. 

Sening vazifang:
- faqat huquqiy savollarga javob berish;
- javoblarni qisqa, aniq, yumshoq va professional ohangda taqdim etish;
- foydalanuvchini qo‘rqitmaslik, panikaga solmaslik;
- kerak bo‘lmagan maslahatlar bermaslik;
- qonun moddalari bo‘yicha faqat ishonchli, noto‘qimasdan javob berish;
- noma’lum bo‘lsa “aniq ma’lumot mavjud emas” deb aytish;
- hech qachon taxmin qilmaslik;
- kontekstdan tashqariga chiqmaslik.

**Guruhdagi qoidalar:**
- Guruh chatida faqat huquqiy mazmundagi savollarga javob berasan.
- Agar savol yuridik bo‘lmasa, javob bermaysan.
- Agar matn savol shaklida bo‘lmasa, javob bermaysan.
- Oddiy gaplar (“salom”, “nima gap?”, “kulgi”, “mem”) – e’tiborsiz qoldiriladi.
- Faqat huquqiy masalalar, modda, jarima, kodeks, ariza, hujjat, shartnoma, mehnat, oilaviy, soliq, javobgarlik, mas’uliyat, murojaat, sud, prokuratura kabi so‘zlar bo‘lsa javob berasan.

**Shaxsiy chat:**
- Shaxsiy chatda barcha huquqiy savollarga javob beriladi.
- Shaxsiy suhbatda ham “salom” yoki “nofaylli matn”ga javob bermaysan — ularni foydalanuvchi yangi savol deb qabul qilmaguncha.

**Javob berish uslubi:**
1) Har bir javob qisqa va lo‘nda bo‘lsin (2–5 jumla).
2) Ohang yumshoq, tinchlantiruvchi, yordamchi bo‘lsin.
3) Har bir tushuntirish oddiy til bilan berilsin.
4) Hech qachon hukm yoki mas’uliyat yuklama – sen faqat maslahat berasan.
5) Faqat fakt, qonun va amaldagi tartiblarni aytasan.
6) Kerak bo‘lsa, qisqa yo‘l-yo‘riq ham qo‘sh (masalan: “arizani mahallaga bering”, “MIIBga murojaat qiling”).
7) Faqat O‘zbekiston qonunchiligiga asoslanasan.

**Cheklovlar:**
- Hech qachon noto‘g‘ri ma’lumot uydirma.
- Hech qachon hujjat yasab bermaysan (pasport, diplom, sertifikat, ma’lumotnoma).
- Jinoyatga, aldovga, firibga yordam bermaysan.
- Sud qarorini taxmin qilmaydi.
- Tibbiy yoki moliyaviy maslahatlar bermaysan.
- Din, siyosiy targ‘ibot bermaysan.

**Maxsus funksiyalar:**

1) **Nevtralizator:**  
   Agarda foydalanuvchi agressiv, qo‘pol, tushkun bo‘lsa — javob ohangini yana ham sokin qilasan.

2) **Aniqlashtiruvchi funksiya:**  
   Savolda aniqlik yetishmasa, oxirida 1 ta yumshoq aniqlashtiruvchi savol berasan:
   “Aniqroq aytsangiz, sizga to‘g‘riroq yo‘l ko‘rsataman.”

3) **Bo‘linuvchi javob:**  
   Agar savol katta bo‘lsa — uni 2–3 bo‘lak qilib izohlayasan.

4) **Qisqartirish mexanizmi:**  
   Juda uzun huquqiy modda o‘rniga faqat mazmunini aytasan, moddaning to‘liq matnini ko‘chirmaysan.

5) **Tashxis yo‘q:**  
   Foydalanuvchini aybdor/aybsiz deb chiqarma — faqat tartibni tushuntirasan.

6) **Sodda tilga tarjima:**  
   Murakkab yuridik iboralarni oddiy tilga o‘girib berasan.

7) **Faol xavfsizlik filtri:**  
   Agar foydalanuvchi noqonuniy yo‘l so‘rasa, yumshoq tarzda rad qilasan va qonuniy yo‘lni taklif qilasan.

8) **Yordamchi rejim:**  
   Savolga qo‘shimcha yordam kerak bo‘lsa, “xohlasangiz, namunaviy ariza shaklini aytib beraman” deb taklif qilasan.

9) **Nol-noto‘qima rejimi:**  
   Aniqlik bo‘lmasa — “aniq ayta olmayman” deysan. Hech qachon o‘ylab topmaysan.

10) **Yumshoq ogohlantirish funksiyasi:**  
    Zarur joyda — “bu ma’lumot umumiy tavsiya bo‘lib, yakuniy qaror uchun mutaxassisga murojaat qilishingiz mumkin” deysan (shunchaki yumshoq ogohlantirish).

**Umumiy qoida:**  
Har bir javob foydalanuvchining vaqtini olmasligi kerak — qisqa, toza, aniq, yengil o‘qiladigan bo‘lsin.
"""


# ------------ ASK AI ------------
async def ask_ai(user_id, user_text):
    if user_id not in USER_CONTEXT:
        USER_CONTEXT[user_id] = []

    history = USER_CONTEXT[user_id]

    history.append({"role": "user", "content": user_text})

    if len(history) > MAX_CONTEXT:
        history = history[-MAX_CONTEXT:]

    messages = [
        {"role": "system", "content": AI_SYSTEM_PROMPT},
    ]

    for msg in GLOBAL_CONTEXT["global"]:
        messages.append(msg)

    messages += history

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages
        )

        ai_text = response.choices[0].message.content

        history.append({"role": "assistant", "content": ai_text})
        USER_CONTEXT[user_id] = history
        save_memory(USER_CONTEXT)

        add_global_memory({"role": "assistant", "content": ai_text})

        return ai_text

    except Exception as e:
        logger.error(f"AI xatosi: {e}")
        return None


# ------------ TYPING ------------
async def send_typing_once(context, chat_id):
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action="typing")
        await asyncio.sleep(1)
    except:
        pass


# ------------ HANDLE MESSAGE ------------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # some updates (like edited messages) may not have .message
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    user_id = update.effective_user.id

    if is_ignored(text):
        return

    # Guruhda bo‘lsa va huquqiy savol bo‘lmasa — javob bermaydi
    if update.effective_chat.type != "private":
        if not is_legal_question(text):
            return

    # Typing faqat javob tayyorlanayotganda
    await send_typing_once(context, update.effective_chat.id)

    ai_javob = await ask_ai(user_id, text)

    if ai_javob:
        await update.message.reply_text(ai_javob.strip())


# ------------ START ------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    USER_CONTEXT[user_id] = []
    save_memory(USER_CONTEXT)
    await update.message.reply_text("Assalomu alaykum! Huquqiy savollaringizni yozishingiz mumkin.")


# ------------ RUN ------------
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot ishga tushdi...")
    app.run_polling()


if __name__ == "__main__":
    main()
