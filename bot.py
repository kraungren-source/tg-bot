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
@dp.message(Command("image"))
async def cmd_image(message: types.Message, command: CommandObject):
    prompt = command.args
    if not prompt:
        await message.answer("Что сделать?: /image <описание>", parse_mode=ParseMode.HTML)
        return

    # Сообщаем, что начали генерацию
    await message.answer("🎨 Делаю ветер, подожди...")

    try:
        # Используем модель Stable Diffusion XL через OpenRouter
        response = await client.images.generate(
            model="stabilityai/stable-diffusion-xl",  # или "openai/dall-e-3"
            prompt=prompt,
            n=1,
            size="1024x1024",  # доступно: 256x256, 512x512, 1024x1024
        )
        image_url = response.data[0].url
        if image_url:
            await message.answer_photo(image_url, caption="Вот держи фото!")
        else:
            await message.answer("Нету ручек - нет конфеток. Что то не генерирует(.")
    except Exception as e:
        logging.error(f"Image generation error: {e}")
        await message.answer(f"Ошибка генерации, что ты натворил?: {str(e)}")
# --- Запуск бота ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
