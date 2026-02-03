"""
Скрипт для установки каналов и настроек напрямую в базу данных
"""
import asyncio
import sys
import aiosqlite
from database import Database

# Установка кодировки для Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

async def set_top_channel(guild_id: int, channel_id: int):
    """Установить канал для топа"""
    db = Database()
    await db.connect()
    
    try:
        await db.update_setting(guild_id, 'top_channel_id', channel_id)
        print(f"[OK] Канал для топа установлен: {channel_id}")
    except Exception as e:
        print(f"[ERROR] Ошибка: {e}")
    finally:
        await db.close()

async def set_log_channel(guild_id: int, channel_id: int):
    """Установить канал для логов"""
    db = Database()
    await db.connect()
    
    try:
        await db.update_setting(guild_id, 'log_channel_id', channel_id)
        print(f"[OK] Канал для логов установлен: {channel_id}")
    except Exception as e:
        print(f"[ERROR] Ошибка: {e}")
    finally:
        await db.close()

async def main():
    # ID сервера
    GUILD_ID = 1322329576516485182
    
    # ID канала для топа
    TOP_CHANNEL_ID = 1463998913345228994
    
    print(f"Установка канала для топа...")
    print(f"Сервер ID: {GUILD_ID}")
    print(f"Канал ID: {TOP_CHANNEL_ID}")
    
    await set_top_channel(GUILD_ID, TOP_CHANNEL_ID)
    
    print("\n[OK] Готово! Канал для топа установлен.")
    print("Перезапустите бота, чтобы изменения вступили в силу.")

if __name__ == "__main__":
    asyncio.run(main())
