import asyncio
import base64
import logging
import os
from io import BytesIO

from openai import APIError, AsyncOpenAI
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
)
logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")

openai_client = (
    AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
)
history: dict[int, list[dict]] = {}

GENERATION_WORDS = (
    "صمملي",
    "صمم لي",
    "أنشئ صورة",
    "انشئ صورة",
    "ارسملي",
    "ارسم لي",
    "ولد صورة",
    "صورة مولدة",
)

EDIT_WORDS = (
    "عدّل",
    "عدل",
    "حوّل",
    "حول",
    "حسّن",
    "حسن",
    "غيّر",
    "غير",
)


def _require_openai() -> AsyncOpenAI:
    if openai_client is None:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return openai_client


def _detect_mime(image: bytes) -> str:
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image.startswith(b"GIF87a") or image.startswith(b"GIF89a"):
        return "image/gif"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


async def ask_ai(chat_id: int, text: str, image: bytes | None = None) -> str:
    messages = history.get(chat_id, [])
    content = [
        {
            "type": "input_text",
            "text": text or "اشرح لي هذه الصورة.",
        }
    ]

    if image:
        mime = _detect_mime(image)
        if mime == "application/octet-stream":
            raise ValueError("صيغة الصورة غير مدعومة.")
        encoded = base64.b64encode(image).decode("ascii")
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:{mime};base64,{encoded}",
            }
        )

    response = await _require_openai().responses.create(
        model=OPENAI_MODEL,
        instructions=(
            "أنت AZOE AI، مساعد ذكي يتحدث العربية باللهجة العراقية "
            "بشكل طبيعي، يفهم الصور ويجيب بوضوح."
        ),
        input=messages
        + [
            {
                "role": "user",
                "content": content,
            }
        ],
    )

    answer = getattr(response, "output_text", "").strip()
    if not answer:
        raise RuntimeError("OpenAI returned an empty response")

    history[chat_id] = (
        messages
        + [
            {"role": "user", "content": text or "حلل الصورة"},
            {"role": "assistant", "content": answer},
        ]
    )[-12:]
    return answer


async def reply_in_chunks(message, text: str) -> None:
    for start in range(0, len(text), 4096):
        await message.reply_text(text[start : start + 4096])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "هلا بيك، أني AZOE AI 🤖\n"
        "أفهم الصور وأجاوبك وأساعدك بالتصميم.\n"
        "دزلي رسالتك أو صورتك."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat:
        history.pop(chat.id, None)
    await update.message.reply_text("تم بدء محادثة جديدة.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if message is None or not message.text:
        return

    text = message.text.strip()
    chat_id = message.chat_id
    normalized = text.lower()

    if any(word in normalized for word in GENERATION_WORDS):
        await message.reply_text("جاري تصميم الصورة 🎨")
        try:
            result = await _require_openai().images.generate(
                model=IMAGE_MODEL,
                prompt=text,
                size="1024x1024",
            )
            item = result.data[0]
            if item.b64_json:
                photo = base64.b64decode(item.b64_json)
            elif item.url:
                photo = None
            else:
                raise RuntimeError("Image generation returned no image")

            if photo is None:
                await message.reply_photo(item.url)
            else:
                await message.reply_photo(photo=BytesIO(photo), filename="generated.png")
        except (APIError, RuntimeError, ValueError, IndexError) as exc:
            logger.exception("Image generation failed")
            await message.reply_text(f"تعذر تصميم الصورة: {exc}")
        return

    await message.reply_text("خليني أفكر... 🤔")
    try:
        answer = await ask_ai(chat_id, text)
        await reply_in_chunks(message, answer)
    except (APIError, RuntimeError, ValueError) as exc:
        logger.exception("OpenAI text request failed")
        await message.reply_text(f"صار خطأ في الاتصال: {exc}")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if message is None or not message.photo:
        return

    await message.reply_text("وصلت الصورة، أفحصها هسه 🧐")
    try:
        telegram_file = await message.photo[-1].get_file()
        data = BytesIO()
        await telegram_file.download_to_memory(data)
        image = data.getvalue()
    except Exception as exc:
        logger.exception("Telegram image download failed")
        await message.reply_text(f"تعذر تحميل الصورة: {exc}")
        return

    caption = (message.caption or "حلل الصورة واشرح محتواها.").strip()

    if any(word in caption.lower() for word in EDIT_WORDS):
        try:
            mime = _detect_mime(image)
            if mime not in ("image/png", "image/jpeg"):
                raise ValueError("عدّل تدعم JPG أو PNG فقط.")

            image_file = BytesIO(image)
            image_file.name = "photo.png" if mime == "image/png" else "photo.jpg"
            result = await _require_openai().images.edit(
                model=IMAGE_MODEL,
                image=image_file,
                prompt=caption,
                size="1024x1024",
            )
            item = result.data[0]
            if item.b64_json:
                output = base64.b64decode(item.b64_json)
                await message.reply_photo(
                    photo=BytesIO(output),
                    filename="edited.png",
                )
            elif item.url:
                await message.reply_photo(item.url)
            else:
                raise RuntimeError("Image editing returned no image")
        except (APIError, RuntimeError, ValueError, IndexError) as exc:
            logger.exception("Image editing failed")
            await message.reply_text(f"تعذر تعديل الصورة: {exc}")
    else:
        try:
            answer = await ask_ai(message.chat_id, caption, image)
            await reply_in_chunks(message, answer)
        except (APIError, RuntimeError, ValueError) as exc:
            logger.exception("OpenAI image request failed")
            await message.reply_text(f"تعذر تحليل الصورة: {exc}")


def build_application() -> Application:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not configured")

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("reset", reset))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )
    return application


def main() -> None:
    try:
        build_application().run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
