# Быстрый старт

## 1. Установка зависимостей
```bash
pip install -r requirements.txt
```

## 2. Настройка токена

Создайте файл `.env` или установите переменную окружения:
```bash
# Windows PowerShell
$env:DISCORD_BOT_TOKEN="ваш_токен"

# Linux/Mac
export DISCORD_BOT_TOKEN="ваш_токен"
```

Или отредактируйте `config.py`:
```python
BOT_TOKEN = "ваш_токен"
```

## 3. Запуск
```bash
python bot.py
```

## Первая настройка

После запуска бот автоматически:
- Создаст каналы `social-top` и `social-log`
- Создаст роли для топ-3 пользователей

Если каналы/роли не создались автоматически, используйте команды:
- `/admin set_top_channel channel:#канал` - установить канал для топа
- `/admin set_log_channel channel:#канал` - установить канал для логов
- `/admin set_role_1st role:@роль` - установить роль для 1 места
- `/admin set_role_2nd role:@роль` - установить роль для 2 места
- `/admin set_role_3rd role:@роль` - установить роль для 3 места

## Основные команды

- `/rating` - ваш рейтинг
- `/top` - топ пользователей
- `/profile @user` - профиль пользователя
- `/give @user amount` - передать рейтинг

## Важно

1. Убедитесь, что бот имеет права:
   - Управление ролями
   - Управление каналами
   - Чтение и отправка сообщений
   - Просмотр участников

2. В Discord Developer Portal включите:
   - MESSAGE CONTENT INTENT
   - SERVER MEMBERS INTENT

3. Роль бота должна быть выше ролей, которые он выдаёт
