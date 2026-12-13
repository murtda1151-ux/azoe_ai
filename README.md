# AZOE AI Telegram Bot

An Arabic Telegram bot powered by the OpenAI Responses API. It supports:

- Text conversations
- Image understanding
- Image generation
- Image editing
- `/reset` conversation history

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export OPENAI_API_KEY="your-openai-api-key"
export TELEGRAM_BOT_TOKEN="your-telegram-bot-token"
.venv/bin/python bot.py
```

Optional environment variables:

- `OPENAI_MODEL` (default: `gpt-4.1-mini`)
- `OPENAI_IMAGE_MODEL` (default: `gpt-image-1`)
- `LOG_LEVEL` (default: `INFO`)
