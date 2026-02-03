"""
Скрипт для включения/выключения системы рейтинга напрямую в базе данных
"""
import asyncio
import sys
import aiosqlite
from database import Database

# Установка кодировки для Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

async def toggle_rating(guild_id: int, enabled: bool):
    """Включить или выключить систему рейтинга"""
    db = Database()
    await db.connect()
    
    try:
        await db.update_setting(guild_id, 'rating_enabled', 1 if enabled else 0)
        status = "включена" if enabled else "выключена"
        print(f"[OK] Система рейтинга {status} для сервера {guild_id}")
    except Exception as e:
        print(f"[ERROR] Ошибка: {e}")
    finally:
        await db.close()

async def main():
    # ID сервера
    GUILD_ID = 1322329576516485182
    
    # Включить (True) или выключить (False) систему рейтинга
    # Измените на False, чтобы выключить
    ENABLED = False
    
    print(f"Изменение статуса системы рейтинга...")
    print(f"Сервер ID: {GUILD_ID}")
    print(f"Статус: {'ВКЛЮЧЕНО' if ENABLED else 'ВЫКЛЮЧЕНО'}")
    
    await toggle_rating(GUILD_ID, ENABLED)
    
    print("\n[OK] Готово! Система рейтинга изменена.")
    print("Перезапустите бота, чтобы изменения вступили в силу.")

if __name__ == "__main__":
    asyncio.run(main())
