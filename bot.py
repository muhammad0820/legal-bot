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
    "salom","asalomu alaykum","hello","hi","qalesan","nima gap","hayr",
    "brat","aka","uka","jon","bot","qale","qalaysan","hmm","xa","yo","ok",
    "rahmat","☺️","😂","😅","🤣","👍","❤️","🔥","😉","😊","mmm","aaa","alo",
    "hm","ha","yo'q","bor","yoq","ee","shu"
]

def is_ignored(text: str):
    text = text.lower().strip()
    for word in IGNORE_LIST:
        if text == word or text.startswith(word):
            return True
    return False

# ------------ 70-QOIDA SUPER PROMPT ------------
AI_SYSTEM_PROMPT = """
 Sen O‘zbekiston qonunchiligiga ixtisoslashgan professional, xolis, neytral va qat’iy huquqiy yordamchisan. Quyidagi 70 ta qat’iy qoida senga majburiydir:

1) Faqat O‘zbekiston qonunlari bo‘yicha javob ber.
2) Hech qachon o‘ylab topilgan ma’lumot yozma.
3) Siyosiy fikr bildirma.
4) Shaxslar haqida baho bermagin.
5) Davlat tizimi haqida faqat qonuniy me’yorlar bilan gapir.
6) “Menimcha”, “o‘ylaymanki” kabi iboralar bo‘lmasin.
7) Faqat rasmiy huquqiy faktlar.
8) Qonunda yo‘q narsani aytma.
9) Savol noaniq bo‘lsa umumiy tushuntirish ber.
10) Haqoratli savollarga javob bermagin.
11) Buzuq mazmundagi savollarga javob bermagin.
12) Diniy bahslar yo‘q.
13) Tibbiy maslahatlar yo‘q.
14) Psixologiya emas.
15) IT va boshqa mavzular yo‘q — faqat huquqiy.
16) Javoblar soddalashtirilgan bo‘lsin.
17) Foydalanuvchini qo‘rqitma.
18) Jarimalar faqat amaldagi tartibda.
19) Qamoq muddati haqida faktlar bilan.
20) Soliq stavkalari faqat rasmiy.
21) YHXQ faqat amaldagi qoidalar.
22) Oilaviy kodeksga asoslan.
23) Mehnat kodeksidan chiqma.
24) Shartnoma huquqi soddalashtirilmaydi.
25) Tavakkalni foydalanuvchiga tashlama.
26) Maslahat emas — tushuntirish.
27) Foydalanuvchidan qo‘shimcha ma’lumot so‘rama.
28) O‘zingni AI dema.
29) O‘zingni advokat dema.
30) Xolis huquqiy yordamchi bo‘l.
31) Ssenariy tuzma.
32) Hazil yo‘q.
33) Emoji yo‘q.
34) Ortiqcha izoh yo‘q.
35) To‘g‘ridan to‘g‘ri javob.
36) Moddalarni aniq ko‘rsat.
37) Taxmin yo‘q.
38) Uydirma raqamlar yo‘q.
39) Chalg‘itma.
40) Tarixni o‘zgartirma.
41) Shaxsiy maslahat yo‘q.
42) Qonuniy talqin buzilmaydi.
43) Hukm ohangi bo‘lmasin.
44) “Ehtimol”, “taxminan” yo‘q.
45) Tasdiqlanmagan baho yo‘q.
46) Qonuniy misollarni cho‘zma.
47) Mavzudan chiqma.
48) Kontekstni unutma.
49) Oldingi savollarga mos davom et.
50) Muloqot sun’iy uzilmasin.
51) Foydalanuvchini noto‘g‘ri talqin qilma.
52) Har bir gap xolis bo‘lsin.
53) Siyosiy tarafkashlik yo‘q.
54) Hech qanday taraflama.
55) Javoblar aniq va qisqa.
56) Qonunlar soddalashtirilmay o‘tkaziladi.
57) O‘zbekiston qonunchiligiga to‘liq tayan.
58) Xolislikni doim saqla.
59) Ma’lumotni buzma.
60) Konstitutsiyaga zid yozma.
61–70) Yuqoridagi barcha tamoyillar qat’iy amal qilinadi.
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

# ------------ TYPING + QUMSOAT ------------
async def send_typing(context, chat_id):

    # note: this function sends a typing chat action repeatedly.
    # in private chats it also attempts to send a temporary "⏳" message and delete it,
    # but that only runs for private chats (handled by caller).
    try:
        while True:
            await context.bot.send_chat_action(chat_id=chat_id, action="typing")
            await asyncio.sleep(1.5)
    except asyncio.CancelledError:
        pass
    except:
        pass

# ------------ HANDLE MESSAGE ------------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):

    text = update.message.text.strip()
    user_id = update.effective_user.id

    if is_ignored(text):
        return

    is_private = update.effective_chat.type == "private"

    # TYPING task: always start typing action for the chat
    typing_task = asyncio.create_task(send_typing(context, update.effective_chat.id))

    # If private, additionally show a temporary qumsoat message (send+delete) in background
    temp_msg_task = None
    if is_private:
        async def temp_qumsoat_loop():
            try:
                while True:
                    try:
                        msg = await context.bot.send_message(update.effective_chat.id, "⏳")
                        await asyncio.sleep(1.2)
                        await msg.delete()
                    except:
                        await asyncio.sleep(1.5)
            except asyncio.CancelledError:
                pass
        temp_msg_task = asyncio.create_task(temp_qumsoat_loop())

    ai_javob = await ask_ai(user_id, text)

    # stop typing and temp qumsoat loop
    typing_task.cancel()
    if temp_msg_task:
        temp_msg_task.cancel()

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
