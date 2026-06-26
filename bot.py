import os
import asyncio
import json
import logging
import base64
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandObject
from aiogram.enums import ParseMode, ChatAction
from aiogram.types import BufferedInputFile
from openai import AsyncOpenAI

# --- Настройка логирования ---
logging.basicConfig(level=logging.INFO)

# --- Чтение переменных окружения (настройте их в Render) ---
TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not TG_BOT_TOKEN or not PROXYAPI_KEY:
    raise ValueError("Не заданы TG_BOT_TOKEN или PROXYAPI_KEY в переменных окружения")

# --- Конфигурация ---
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "google/gemini-2.5-flash"
IMAGE_MODEL = "stabilityai/stable-diffusion-xl"  # если используете изображения
MAX_HISTORY_CHARS = 50000
MAX_MESSAGE_LENGTH = 4096

# --- Инициализация бота и клиента ---
bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()
client = AsyncOpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY"),   # новый ключ
    base_url="https://openrouter.ai/api/v1",  # новый эндпоинт
    default_headers={
        "HTTP-Referer": "https://t.me/itsnewpola_bot",  # можно указать ваш домен
        "X-Title": "Удобный ИИ бот",               # название бота
    }
)

# --- Хранилище истории (в памяти) ---
user_data = {}  # user_id -> {"model": str, "history": list}

def load_user_data(user_id: int) -> dict:
    if user_id not in user_data:
        user_data[user_id] = {"model": DEFAULT_MODEL, "history": []}
    return user_data[user_id]

def save_user_data(user_id: int, data: dict):
    user_data[user_id] = data

def history_chars(history):
    return sum(len(msg.get("content", "")) for msg in history)

# --- Вспомогательные функции ---
async def keep_typing(chat_id: int):
    while True:
        await bot.send_chat_action(chat_id, ChatAction.TYPING)
        await asyncio.sleep(4)

async def send_long_message(message: types.Message, text: str):
    for i in range(0, len(text), MAX_MESSAGE_LENGTH):
        chunk = text[i:i + MAX_MESSAGE_LENGTH]
        try:
            await message.answer(chunk, parse_mode=ParseMode.MARKDOWN)
        except Exception:
            await message.answer(chunk)

# --- Список моделей для кнопок ---
MODEL_SHORTCUTS = [
    ("Claude Sonnet 4.5", "anthropic/claude-sonnet-4-5"),
    ("GPT-5.2", "openai/gpt-5.2"),
    ("Gemini 2.5 Flash", "gemini/gemini-2.5-flash"),
    ("DeepSeek V3.2", "openrouter/deepseek/deepseek-v3.2"),
]

# --- Команды ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    help_text = (
        "👋 Привет! Я бот с AI.\n\n"
        "Команды:\n"
        "/start - показать это сообщение\n"
        "/new - очистить историю чата\n"
        "/model - показать текущую модель\n"
        "/setmodel - выбрать модель\n"
        "/image <описание> - сгенерировать картинку\n\n"
        "Просто отправьте текст или фото с вопросом."
    )
    await message.answer(help_text, parse_mode=ParseMode.HTML)

@dp.message(Command("new"))
async def cmd_new(message: types.Message):
    data = load_user_data(message.from_user.id)
    data["history"] = []
    save_user_data(message.from_user.id, data)
    await message.answer("История чата очищена.")

@dp.message(Command("model"))
async def cmd_model(message: types.Message):
    data = load_user_data(message.from_user.id)
    model = data.get("model", DEFAULT_MODEL)
    await message.answer(f"Текущая модель: <code>{model}</code>", parse_mode=ParseMode.HTML)

@dp.message(Command("setmodel"))
async def cmd_setmodel(message: types.Message, command: CommandObject):
    if command.args:
        data = load_user_data(message.from_user.id)
        data["model"] = command.args.strip()
        save_user_data(message.from_user.id, data)
        await message.answer(f"Модель изменена на: <code>{command.args.strip()}</code>", parse_mode=ParseMode.HTML)
        return

    keyboard = []
    for name, model_id in MODEL_SHORTCUTS:
        keyboard.append([types.InlineKeyboardButton(text=name, callback_data=f"setmodel:{model_id}")])
    markup = types.InlineKeyboardMarkup(inline_keyboard=keyboard)
    await message.answer("Выберите модель или отправьте /setmodel <id>:", reply_markup=markup, parse_mode=ParseMode.HTML)

@dp.callback_query(F.data.startswith("setmodel:"))
async def callback_setmodel(callback: types.CallbackQuery):
    model_id = callback.data.split(":", 1)[1]
    data = load_user_data(callback.from_user.id)
    data["model"] = model_id
    save_user_data(callback.from_user.id, data)
    await callback.message.edit_text(f"Модель изменена на: <code>{model_id}</code>", parse_mode=ParseMode.HTML)
    await callback.answer()

# --- Генерация изображений ---
@dp.message(Command("image"))
async def cmd_image(message: types.Message, command: CommandObject):
    prompt = command.args
    if not prompt:
        await message.answer("Укажите промпт: /image <описание>", parse_mode=ParseMode.HTML)
        return

    typing_task = asyncio.create_task(keep_typing(message.chat.id))
    try:
        response = await client.images.generate(
            model=IMAGE_MODEL,
            prompt=prompt,
            n=1,
            size="1024x1024",
        )
        image_url = response.data[0].url
        if image_url:
            async with aiohttp.ClientSession() as session:
                async with session.get(image_url) as resp:
                    image_bytes = await resp.read()
            photo = BufferedInputFile(image_bytes, filename="generated.png")
            await message.answer_photo(photo)
        elif response.data[0].b64_json:
            image_bytes = base64.b64decode(response.data[0].b64_json)
            photo = BufferedInputFile(image_bytes, filename="generated.png")
            await message.answer_photo(photo)
        else:
            await message.answer("Не удалось получить изображение.")
    except Exception as e:
        await message.answer(f"Ошибка генерации: {e}")
    finally:
        typing_task.cancel()

# --- Основной обработчик AI (текст и фото) ---
async def send_to_ai(user_id: int, content, message: types.Message):
    data = load_user_data(user_id)
    model = data.get("model", DEFAULT_MODEL)
    history = data.get("history", [])

    if history_chars(history) > MAX_HISTORY_CHARS:
        await message.answer("История чата слишком длинная. Отправьте /new чтобы очистить и начать заново.")
        return

    history.append({"role": "user", "content": content})
    typing_task = asyncio.create_task(keep_typing(message.chat.id))

    try:
        response = await client.responses.create(
            model=model,
            input=history,
            tools=[{"type": "web_search"}],
        )
        ai_text = response.output_text
        history.append({"role": "assistant", "content": ai_text})
    except Exception as e:
        ai_text = f"Ошибка: {e}"
        history.pop()
    finally:
        typing_task.cancel()

    data["history"] = history
    save_user_data(user_id, data)
    await send_long_message(message, ai_text)

# --- Обработка фото ---
@dp.message(F.photo)
async def handle_photo(message: types.Message):
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    file_bytes = await bot.download_file(file.file_path)
    image_b64 = base64.b64encode(file_bytes.read()).decode("utf-8")
    caption = message.caption or "Что изображено на этой картинке?"
    content = [
        {"type": "input_text", "text": caption},
        {"type": "input_image", "image_url": f"data:image/jpeg;base64,{image_b64}"},
    ]
    await send_to_ai(message.from_user.id, content, message)

# --- Обработка текста ---
@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: types.Message):
    await send_to_ai(message.from_user.id, message.text, message)

# --- Запуск бота ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
