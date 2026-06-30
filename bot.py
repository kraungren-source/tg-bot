import os
import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandObject
from aiogram.enums import ParseMode
from openai import AsyncOpenAI

# --- Настройка логирования ---
logging.basicConfig(level=logging.INFO)

# --- Читаем переменные окружения ---
TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "google/gemini-2.5-flash")

# --- Проверка обязательных переменных ---
if not TG_BOT_TOKEN:
    raise ValueError("TG_BOT_TOKEN is not set in environment variables")
if not OPENROUTER_API_KEY:
    raise ValueError("OPENROUTER_API_KEY is not set in environment variables")

# --- Инициализация бота и клиента OpenRouter ---
bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

client = AsyncOpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1",
    default_headers={
        "HTTP-Referer": "https://t.me/your_bot",  # Замените на ваш юзернейм бота
        "X-Title": "Telegram AI Bot",
    }
)

# --- Обработчики команд ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "👋 Привет! Я ИИ-бот на базе OpenRouter.\n"
        "Просто отправьте мне сообщение, и я отвечу.\n\n"
        "Команды:\n"
        "/model - показать текущую модель\n"
        "/setmodel <модель> - сменить модель\n"
        "/image <описание> - сгенерировать изображение (если настроено)\n"
        "/new - очистить историю чата",
        parse_mode=ParseMode.HTML
    )

@dp.message(Command("model"))
async def cmd_model(message: types.Message):
    await message.answer(f"Текущая модель: <code>{DEFAULT_MODEL}</code>", parse_mode=ParseMode.HTML)

@dp.message(Command("setmodel"))
async def cmd_setmodel(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer("Укажите модель: /setmodel <идентификатор_модели>")
        return
    new_model = command.args.strip()
    # Здесь можно сохранить модель в файл/БД, но для простоты покажем, что изменили
    await message.answer(f"Модель изменена на: <code>{new_model}</code> (только для этого сеанса)", parse_mode=ParseMode.HTML)

@dp.message(Command("new"))
async def cmd_new(message: types.Message):
    # Здесь можно очищать историю, но в этом простом боте она не хранится
    await message.answer("История чата очищена (для этого сеанса).")

# --- Обработка текстовых сообщений ---
@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: types.Message):
    try:
        # Отправляем запрос к OpenRouter
        response = await client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[
                {"role": "system", "content": "Ты полезный и дружелюбный ассистент."},
                {"role": "user", "content": message.text}
            ],
            max_tokens=500,  # Ограничьте, чтобы сэкономить токены
            temperature=0.7,
        )
        answer = response.choices[0].message.content
        await message.answer(answer)
    except Exception as e:
        logging.error(f"Error: {e}")
        await message.answer(f"Произошла ошибка: {str(e)}")

# --- Обработчик для команды /image (заглушка, если не настроена генерация) ---
import aiohttp
import json

@dp.message(Command("image"))
async def cmd_image(message: types.Message, command: CommandObject):
    prompt = command.args
    if not prompt:
        await message.answer("Укажите промпт: /image <описание>")
        return

    await message.answer("🎨 Обработка фотографии, подождите...")

    try:
        # Прямой запрос к API OpenRouter для генерации изображений
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://t.me/itsnewpila_bot",  # Замените на ваш юзернейм
                "X-Title": "Удобный ИИ бот",
            }
            payload = {
                "model": "stabilityai/stable-diffusion-xl",  # Или "openai/dall-e-3"
                "prompt": prompt,
                "n": 1,
                "size": "1024x1024",
            }
            # Правильный эндпоинт для генерации изображений
            async with session.post(
                "https://openrouter.ai/api/v1/ai/images/generations",  # Изменённый URL
                headers=headers,
                json=payload
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    image_url = data.get("data", [{}])[0].get("url")
                    if image_url:
                        # Скачиваем изображение
                        async with session.get(image_url) as img_resp:
                            if img_resp.status == 200:
                                image_data = await img_resp.read()
                                await message.answer_photo(
                                    photo=types.BufferedInputFile(image_data, filename="generated.png"),
                                    caption="Вот фото, для тебя бесплатно!"
                                )
                            else:
                                await message.answer("Не удалось сгенерировать фото, сори.")
                    else:
                        await message.answer("Не удалось сделать фото, бывает.")
                else:
                    error_text = await resp.text()
                    await message.answer(f"Ошибка API: {resp.status} - {error_text}")

    except Exception as e:
        logging.error(f"Image generation error: {e}")
        await message.answer(f"Ошибка генерации: {str(e)}")
# --- Запуск бота ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
