import os

# Токен бота из переменной окружения BOT_TOKEN либо строкой ниже.
# Получить токен можно у @BotFather в Telegram.
BOT_TOKEN = os.getenv("BOT_TOKEN", "PUT-YOUR-TOKEN-HERE")

# Имя файла базы данных
DB_PATH = os.getenv("DB_PATH", "finance.db")
