
import os
import base64
import logging
from io import BytesIO
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, ContextTypes, filters
from openai import OpenAI

logging.basicConfig(level=logging.INFO)
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

history = {}

async def ask_ai(chat_id, text, image=None):
    messages = history.get(chat_id, [])
    content = [{"type": "input_text", "text": text or "اشرح لي هذه الصورة."}]

    if image:
        encoded = base64.b64encode(image).decode()
        content.append({
            "type": "input_image",
            "image_url": f"data:image/jpeg;base64,{encoded}"
        })

    response = client.responses.create(
        model="gpt-4.1-mini",
        instructions="أنت AZOE AI، مساعد ذكي يتحدث العربية باللهجة العراقية بشكل طبيعي، يفهم الصور ويجيب بوضوح.",
        input=messages + [{"role": "user", "content": content}]
    )

    answer = response.output_text
    history[chat_id] = (
        messages + [
            {"role": "user", "content": text or "حلل الصورة"},
            {"role": "assistant", "content": answer}
        ]
    )[-12:]
    return answer

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "هلا بيك، أني AZOE AI 🤖\n"
        "أفهم الصور وأجاوبك وأساعدك بالتصميم.\n"
        "دزلي رسالتك أو صورتك."
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    text = msg.text
    chat_id = msg.chat_id

    if any(word in text.lower() for word in ["صمملي", "صمم لي", "أنشئ صورة", "انشئ صورة", "ارسملي", "ولد صورة"]):
        await msg.reply_text("جاري تصميم الصورة 🎨")
        result = client.images.generate(
            model="gpt-image-1",
            prompt=text,
            size="1024x1024"
        )
        photo = base64.b64decode(result.data[0].b64_json)
        await msg.reply_photo(photo=BytesIO(photo))
        return

    await msg.reply_text("خليني أفكر... 🤔")
    answer = await ask_ai(chat_id, text)
    await msg.reply_text(answer)

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    photo = await msg.photo[-1].get_file()
    data = BytesIO()
    await photo.download_to_memory(data)
    image = data.getvalue()

    caption = msg.caption or "حلل الصورة واشرح محتواها."
    await msg.reply_text("وصلت الصورة، أفحصها هسه 🧐")

    if any(word in caption for word in ["عدّل", "عدل", "حوّل", "حول", "حسّن", "حسن", "غيّر", "غير"]):
        image_file = BytesIO(image)
        image_file.name = "photo.jpg"
        result = client.images.edit(
            model="gpt-image-1",
            image=image_file,
            prompt=caption
        )
        output = base64.b64decode(result.data[0].b64_json)
        await msg.reply_photo(photo=BytesIO(output))
    else:
        answer = await ask_ai(msg.chat_id, caption, image)
        await msg.reply_text(answer)

async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    history.pop(update.effective_chat.id, None)
    await update.message.reply_text("تم بدء محادثة جديدة.")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.run_polling()

if __name__ == "__main__":
    main()
