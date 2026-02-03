"""
Конфигурационный файл бота
"""
import os
from typing import Optional

# Токен бота (установить через переменную окружения или напрямую)
# Вариант 1: Через переменную окружения (рекомендуется)
# BOT_TOKEN: Optional[str] = os.getenv("DISCORD_BOT_TOKEN")

# Вариант 2: Напрямую (менее безопасно, но проще для тестирования)
BOT_TOKEN: Optional[str] = "Token Here"

# Прокси (если хостинг блокирует Discord)
# Формат: "http://адрес:порт" или "http://user:password@адрес:порт"
# Оставить пустым/None, если прокси не нужен
PROXY_URL: Optional[str] = os.getenv("http://45.13.187.200:8000") or None  # например: "http://45.13.187.200:8000"
PROXY_USER: Optional[str] = os.getenv("o831ss") or None  # логин (если прокси с авторизацией)
PROXY_PASSWORD: Optional[str] = os.getenv("amMJMw") or None  # пароль (если прокси с авторизацией)

# Настройки базы данных    export DISCORD_PROXY="http://45.13.187.200:8000"
DATABASE_PATH = "social_rating.db"

# Настройки системы рейтинга
DEFAULT_SR = 0  # Начальный рейтинг
HOURLY_REWARD = 2  # Награда за 10 минут активности в голосовом канале
MESSAGE_REWARD = 1  # Награда за N сообщений
MESSAGES_FOR_REWARD = 10  # Количество сообщений для награды
MIN_MESSAGE_LENGTH = 5  # Минимальная длина сообщения
ANTISPAM_COOLDOWN = 10  # Защита от спама (секунды)

# Настройки каналов (будут настроены через /admin)
DEFAULT_TOP_CHANNEL = "social-top"
DEFAULT_LOG_CHANNEL = "social-log"

# Настройки ролей (будут настроены через /admin)
DEFAULT_ROLE_1ST = "Social King"
DEFAULT_ROLE_2ND = "Elite"
DEFAULT_ROLE_3RD = "Moderator"

# Настройки обновления
TOP_UPDATE_INTERVAL = 60  # Интервал обновления топа (секунды)
HOURLY_CHECK_INTERVAL = 600  # Интервал проверки активности (10 минут в секундах)

# Налог на передачи (в процентах, 0-100)
TRANSFER_TAX = 0  # По умолчанию без налога
