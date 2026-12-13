import base64
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import bot


class BotTests(unittest.TestCase):
    def test_detect_mime(self):
        self.assertEqual(bot._detect_mime(b"\x89PNG\r\n\x1a\nrest"), "image/png")
        self.assertEqual(bot._detect_mime(b"\xff\xd8\xffrest"), "image/jpeg")
        self.assertEqual(bot._detect_mime(b"GIF89arest"), "image/gif")

    def test_build_application_requires_tokens(self):
        with patch.object(bot, "TELEGRAM_BOT_TOKEN", None):
            with self.assertRaisesRegex(RuntimeError, "TELEGRAM_BOT_TOKEN"):
                bot.build_application()

    def test_ask_ai_sends_image_and_updates_history(self):
        response = SimpleNamespace(output_text="الناتج")
        create = AsyncMock(return_value=response)
        fake_client = SimpleNamespace(
            responses=SimpleNamespace(create=create)
        )

        async def run():
            bot.history.clear()
            with patch.object(bot, "openai_client", fake_client):
                result = await bot.ask_ai(
                    123,
                    "حلل",
                    b"\xff\xd8\xfftest",
                )
            return result

        import asyncio
        result = asyncio.run(run())
        self.assertEqual(result, "الناتج")
        request = create.await_args.kwargs
        content = request["input"][-1]["content"]
        self.assertEqual(content[0]["type"], "input_text")
        self.assertTrue(content[1]["image_url"].startswith("data:image/jpeg;base64"))
        self.assertEqual(bot.history[123][-1]["content"], "الناتج")

    def test_handle_text_generation(self):
        message = SimpleNamespace(
            text="ارسملي قطة",
            chat_id=42,
            reply_text=AsyncMock(),
            reply_photo=AsyncMock(),
        )
        update = SimpleNamespace(message=message)
        result = SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(b"image").decode(), url=None)]
        )
        fake_client = SimpleNamespace(
            images=SimpleNamespace(generate=AsyncMock(return_value=result))
        )

        import asyncio
        with patch.object(bot, "openai_client", fake_client):
            asyncio.run(
                bot.handle_text(
                    update,
                    SimpleNamespace(),
                )
            )

        message.reply_photo.assert_awaited_once()

    def test_handle_photo_understanding(self):
        telegram_file = SimpleNamespace(
            download_to_memory=AsyncMock(
                side_effect=lambda buffer: buffer.write(b"\xff\xd8\xffphoto")
            )
        )
        photo = SimpleNamespace(get_file=AsyncMock(return_value=telegram_file))
        message = SimpleNamespace(
            photo=[photo],
            caption="ما هي الاشياء بالصورة؟",
            chat_id=77,
            reply_text=AsyncMock(),
        )
        update = SimpleNamespace(message=message)

        create = AsyncMock(
            return_value=SimpleNamespace(output_text="الصورة تحتوي على قطة.")
        )
        fake_client = SimpleNamespace(
            responses=SimpleNamespace(create=create)
        )

        import asyncio
        with patch.object(bot, "openai_client", fake_client):
            asyncio.run(bot.handle_photo(update, SimpleNamespace()))

        create.assert_awaited_once()
        self.assertTrue(
            create.await_args.kwargs["input"][-1]["content"][1]["image_url"].startswith(
                "data:image/jpeg;base64,"
            )
        )

    def test_handle_photo_editing(self):
        telegram_file = SimpleNamespace(
            download_to_memory=AsyncMock(
                side_effect=lambda buffer: buffer.write(b"\xff\xd8\xffphoto")
            )
        )
        photo = SimpleNamespace(get_file=AsyncMock(return_value=telegram_file))
        message = SimpleNamespace(
            photo=[photo],
            caption="عدّل لون الخلفية",
            chat_id=77,
            reply_text=AsyncMock(),
            reply_photo=AsyncMock(),
        )
        update = SimpleNamespace(message=message)
        result = SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(b"edited").decode(), url=None)]
        )
        fake_client = SimpleNamespace(
            images=SimpleNamespace(edit=AsyncMock(return_value=result))
        )

        import asyncio
        with patch.object(bot, "openai_client", fake_client):
            asyncio.run(bot.handle_photo(update, SimpleNamespace()))

        message.reply_photo.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
