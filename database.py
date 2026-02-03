"""
Модуль для работы с базой данных
"""
import aiosqlite
import json
from datetime import datetime
from typing import Optional, List, Dict, Tuple
import config


class Database:
    def __init__(self, db_path: str = config.DATABASE_PATH):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None

    async def connect(self):
        """Подключение к базе данных"""
        import asyncio
        import os
        
        print(f"🔄 Подключение к базе данных: {self.db_path}")
        
        # Проверить, существует ли файл базы данных
        if os.path.exists(self.db_path):
            print(f"✅ Файл базы данных найден: {self.db_path}")
        else:
            print(f"ℹ️ Файл базы данных не найден, будет создан: {self.db_path}")
        
        # Retry логика для подключения, если база заблокирована
        max_retries = 10
        for attempt in range(max_retries):
            try:
                print(f"🔄 Попытка подключения {attempt + 1}/{max_retries}...")
                self.conn = await aiosqlite.connect(self.db_path, timeout=10.0)
                self.conn.row_factory = aiosqlite.Row
                print(f"✅ Соединение с БД установлено")
                
                # Включить WAL режим для лучшей поддержки параллельных операций
                # Если база заблокирована, попробуем без WAL режима
                try:
                    await self.conn.execute("PRAGMA journal_mode=WAL")
                    await self.conn.commit()
                    print("✅ WAL режим включен")
                except Exception as e:
                    error_str = str(e)
                    if "locked" in error_str.lower():
                        print(f"⚠️ База заблокирована при включении WAL, продолжаем без WAL")
                    else:
                        print(f"⚠️ Не удалось включить WAL режим: {e}. Продолжаем без WAL.")
                
                try:
                    await self.conn.execute("PRAGMA busy_timeout=30000")  # 30 секунд таймаут
                    await self.conn.commit()
                except Exception as e:
                    if "locked" not in str(e).lower():
                        print(f"⚠️ Не удалось установить busy_timeout: {e}")
                
                # Инициализация БД
                print(f"🔄 Инициализация базы данных...")
                await self.init_db()
                print("✅ Подключение к базе данных установлено и инициализировано")
                return  # Успешно подключились
                
            except Exception as e:
                error_str = str(e)
                if "locked" in error_str.lower() or "database is locked" in error_str.lower():
                    if attempt < max_retries - 1:
                        wait_time = 0.3 * (attempt + 1)
                        print(f"⚠️ База данных заблокирована, попытка {attempt + 1}/{max_retries}, ждём {wait_time:.1f}с...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        print(f"❌ База данных заблокирована после {max_retries} попыток подключения")
                        print(f"💡 Совет:")
                        print(f"   1. Закройте все предыдущие экземпляры бота (проверьте диспетчер задач)")
                        print(f"   2. Удалите файлы {self.db_path}-wal и {self.db_path}-shm если они есть")
                        print(f"   3. Перезапустите бота")
                        raise
                else:
                    print(f"❌ Ошибка при подключении к базе данных: {e}")
                    import traceback
                    traceback.print_exc()
                    raise

    async def close(self):
        """Закрытие соединения с базой данных"""
        if self.conn:
            await self.conn.close()

    async def init_db(self):
        """Инициализация таблиц базы данных"""
        try:
            print(f"🔄 Создание таблицы users...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER NOT NULL,
                guild_id INTEGER NOT NULL,
                social_rating INTEGER DEFAULT 0,
                message_count INTEGER DEFAULT 0,
                last_message_time REAL,
                last_activity_check REAL,
                personal_role_id INTEGER,
                created_at REAL DEFAULT (julianday('now')),
                PRIMARY KEY (user_id, guild_id)
            )
            """):
                pass
            print(f"✅ Таблица users создана/проверена")

            print(f"🔄 Создание таблицы settings...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    guild_id INTEGER PRIMARY KEY,
                    rating_enabled INTEGER DEFAULT 1,
                    hourly_reward INTEGER DEFAULT 2,
                    message_reward INTEGER DEFAULT 1,
                    messages_for_reward INTEGER DEFAULT 10,
                    top_channel_id INTEGER,
                    log_channel_id INTEGER,
                    rank_1_role_id INTEGER,
                    rank_2_role_id INTEGER,
                    rank_3_role_id INTEGER,
                    anti_flood_enabled INTEGER DEFAULT 1,
                    transfer_tax REAL DEFAULT 0.0,
                    shop_channel_id INTEGER,
                    shop_message_id INTEGER
                )
            """):
                pass
            print(f"✅ Таблица settings создана/проверена")

            # Добавить поле excluded_from_top, если его нет
            try:
                await self.conn.execute("""
                    ALTER TABLE users ADD COLUMN excluded_from_top INTEGER DEFAULT 0
                """)
                print(f"✅ Колонка excluded_from_top добавлена")
            except aiosqlite.OperationalError:
                # Колонка уже существует
                pass

            # Добавить поле last_depchik_use, если его нет
            try:
                await self.conn.execute("""
                    ALTER TABLE users ADD COLUMN last_depchik_use REAL
                """)
                print(f"✅ Колонка last_depchik_use добавлена")
            except aiosqlite.OperationalError:
                # Колонка уже существует
                pass

            # Таблица предметов
            print(f"🔄 Создание таблицы items...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS items (
                    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    item_name TEXT NOT NULL,
                    description TEXT,
                    sr_reward INTEGER DEFAULT 0,
                    created_at REAL DEFAULT (julianday('now')),
                    UNIQUE(guild_id, item_name)
                )
            """):
                pass
            print(f"✅ Таблица items создана/проверена")

            # Добавить колонку description, если её нет
            try:
                await self.conn.execute("""
                    ALTER TABLE items ADD COLUMN description TEXT
                """)
                print(f"✅ Колонка description добавлена в items")
            except aiosqlite.OperationalError:
                # Колонка уже существует
                pass

            # Добавить колонку sr_reward, если её нет
            try:
                await self.conn.execute("""
                    ALTER TABLE items ADD COLUMN sr_reward INTEGER DEFAULT 0
                """)
                print(f"✅ Колонка sr_reward добавлена в items")
            except aiosqlite.OperationalError:
                # Колонка уже существует
                pass

            # Таблица инвентаря пользователей
            print(f"🔄 Создание таблицы user_inventory...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS user_inventory (
                    user_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    quantity INTEGER DEFAULT 1,
                    PRIMARY KEY (user_id, guild_id, item_id),
                    FOREIGN KEY (item_id) REFERENCES items(item_id)
                )
            """):
                pass
            print(f"✅ Таблица user_inventory создана/проверена")
            
            # Таблица магазина
            print(f"🔄 Создание таблицы shop_items...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS shop_items (
                    shop_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    price INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    created_at REAL DEFAULT (julianday('now')),
                    UNIQUE(guild_id, item_id),
                    FOREIGN KEY (item_id) REFERENCES items(item_id)
                )
            """):
                pass
            print(f"✅ Таблица shop_items создана/проверена")
            
            # Таблица розыгрышей
            print(f"🔄 Создание таблицы giveaways...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS giveaways (
                    giveaway_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    creator_id INTEGER NOT NULL,
                    giveaway_type TEXT NOT NULL DEFAULT 'item',
                    item_id INTEGER,
                    quantity INTEGER NOT NULL DEFAULT 1,
                    sr_amount INTEGER,
                    winner_count INTEGER NOT NULL DEFAULT 1,
                    ends_at REAL NOT NULL,
                    status TEXT DEFAULT 'active',
                    created_at REAL DEFAULT (julianday('now'))
                )
            """):
                pass
            print(f"✅ Таблица giveaways создана/проверена")
            
            # Миграция: добавить колонки giveaway_type и sr_amount, если их нет
            try:
                # Проверить существование колонок
                async with self.conn.execute("PRAGMA table_info(giveaways)") as cursor:
                    columns_info = await cursor.fetchall()
                    columns = {row[1]: row for row in columns_info}
                
                if 'giveaway_type' not in columns:
                    print("🔄 Добавление колонки giveaway_type в таблицу giveaways...")
                    # SQLite не поддерживает NOT NULL при добавлении колонки, если есть данные
                    await self.conn.execute("""
                        ALTER TABLE giveaways ADD COLUMN giveaway_type TEXT DEFAULT 'item'
                    """)
                    # Обновить существующие записи
                    await self.conn.execute("""
                        UPDATE giveaways SET giveaway_type = 'item' WHERE giveaway_type IS NULL
                    """)
                    await self.conn.commit()
                    print("✅ Колонка giveaway_type добавлена")
                
                if 'sr_amount' not in columns:
                    print("🔄 Добавление колонки sr_amount в таблицу giveaways...")
                    await self.conn.execute("""
                        ALTER TABLE giveaways ADD COLUMN sr_amount INTEGER
                    """)
                    await self.conn.commit()
                    print("✅ Колонка sr_amount добавлена")
            except Exception as e:
                print(f"⚠️ Ошибка при миграции таблицы giveaways: {e}")
                import traceback
                traceback.print_exc()
                # Продолжить работу, даже если миграция не удалась
            
            # Таблица участников розыгрышей
            print(f"🔄 Создание таблицы giveaway_participants...")
            async with self.conn.execute("""
                CREATE TABLE IF NOT EXISTS giveaway_participants (
                    giveaway_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    joined_at REAL DEFAULT (julianday('now')),
                    PRIMARY KEY (giveaway_id, user_id),
                    FOREIGN KEY (giveaway_id) REFERENCES giveaways(giveaway_id)
                )
            """):
                pass
            print(f"✅ Таблица giveaway_participants создана/проверена")
            
            # Добавить поле quantity, если его нет
            try:
                await self.conn.execute("""
                    ALTER TABLE shop_items ADD COLUMN quantity INTEGER DEFAULT NULL
                """)
                print(f"✅ Колонка quantity добавлена в shop_items")
            except aiosqlite.OperationalError:
                # Колонка уже существует
                pass

            await self.conn.commit()
            print(f"✅ Инициализация базы данных завершена")
        
        except Exception as e:
            error_str = str(e)
            if "locked" in error_str.lower() or "database is locked" in error_str.lower():
                print(f"❌ База данных заблокирована при инициализации: {e}")
                raise
            else:
                print(f"❌ Ошибка при инициализации базы данных: {e}")
                import traceback
                traceback.print_exc()
                raise

    # Методы для работы с пользователями
    async def get_user(self, user_id: int, guild_id: int) -> Optional[Dict]:
        """Получить данные пользователя"""
        async with self.conn.execute("""
            SELECT * FROM users WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def create_user(self, user_id: int, guild_id: int, personal_role_id: Optional[int] = None):
        """Создать нового пользователя"""
        try:
            await self.conn.execute("""
                INSERT INTO users (user_id, guild_id, personal_role_id)
                VALUES (?, ?, ?)
            """, (user_id, guild_id, personal_role_id))
            await self.conn.commit()
        except Exception:
            # Пользователь уже существует (race condition)
            await self.conn.rollback()

    async def update_user_rating(self, user_id: int, guild_id: int, amount: int):
        """Обновить рейтинг пользователя"""
        await self.conn.execute("""
            UPDATE users SET social_rating = social_rating + ? 
            WHERE user_id = ? AND guild_id = ?
        """, (amount, user_id, guild_id))
        await self.conn.commit()

    async def set_user_rating(self, user_id: int, guild_id: int, rating: int):
        """Установить рейтинг пользователя"""
        await self.conn.execute("""
            UPDATE users SET social_rating = ? 
            WHERE user_id = ? AND guild_id = ?
        """, (rating, user_id, guild_id))
        await self.conn.commit()

    async def increment_message_count(self, user_id: int, guild_id: int):
        """Увеличить счётчик сообщений"""
        await self.conn.execute("""
            UPDATE users SET message_count = message_count + 1,
            last_message_time = julianday('now')
            WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id))
        await self.conn.commit()

    async def update_activity_check(self, user_id: int, guild_id: int):
        """Обновить время последней проверки активности"""
        await self.conn.execute("""
            UPDATE users SET last_activity_check = julianday('now')
            WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id))
        await self.conn.commit()

    async def set_excluded_from_top(self, user_id: int, guild_id: int, excluded: bool):
        """Исключить/включить пользователя из топа"""
        await self.conn.execute("""
            UPDATE users SET excluded_from_top = ? WHERE user_id = ? AND guild_id = ?
        """, (1 if excluded else 0, user_id, guild_id))
        await self.conn.commit()

    async def can_use_depchik(self, user_id: int, guild_id: int) -> bool:
        """Проверить, может ли пользователь использовать дэпчик"""
        user = await self.get_user(user_id, guild_id)
        if not user:
            return True
        
        last_use = user.get('last_depchik_use')
        if not last_use:
            return True
        
        from datetime import datetime, timedelta
        last_use_dt = datetime.fromtimestamp(last_use)
        now = datetime.now()
        return (now - last_use_dt) >= timedelta(days=1)

    async def update_depchik_use(self, user_id: int, guild_id: int):
        """Обновить время последнего использования дэпчика"""
        from datetime import datetime
        await self.conn.execute("""
            UPDATE users SET last_depchik_use = ? WHERE user_id = ? AND guild_id = ?
        """, (datetime.now().timestamp(), user_id, guild_id))
        await self.conn.commit()

    # Методы для работы с настройками
    async def get_settings(self, guild_id: int) -> Dict:
        """Получить настройки сервера"""
        # Сначала попробовать получить существующие настройки
        async with self.conn.execute("""
            SELECT * FROM settings WHERE guild_id = ?
        """, (guild_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
        
        # Настроек нет, создать их (с защитой от race condition)
        try:
            await self.conn.execute("""
                INSERT INTO settings (guild_id) VALUES (?)
            """, (guild_id,))
            await self.conn.commit()
        except Exception as e:
            # Если настройки уже созданы (race condition), просто получить их
            await self.conn.rollback()
            async with self.conn.execute("""
                SELECT * FROM settings WHERE guild_id = ?
            """, (guild_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    return dict(row)
        
        # Получить только что созданные настройки
        async with self.conn.execute("""
            SELECT * FROM settings WHERE guild_id = ?
        """, (guild_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else {}

    async def update_setting(self, guild_id: int, setting_name: str, value):
        """Обновить настройку сервера"""
        await self.conn.execute(f"""
            UPDATE settings SET {setting_name} = ? WHERE guild_id = ?
        """, (value, guild_id))
        await self.conn.commit()

    # Методы для работы с предметами
    async def create_item(self, guild_id: int, item_name: str, description: Optional[str] = None, sr_reward: int = 0) -> Optional[int]:
        """Создать новый предмет"""
        try:
            cursor = await self.conn.execute("""
                INSERT INTO items (guild_id, item_name, description, sr_reward)
                VALUES (?, ?, ?, ?)
            """, (guild_id, item_name, description, sr_reward))
            await self.conn.commit()
            return cursor.lastrowid
        except aiosqlite.IntegrityError:
            # Предмет уже существует
            await self.conn.rollback()
            return None

    async def update_item_description(self, item_id: int, description: str):
        """Обновить описание предмета"""
        await self.conn.execute("""
            UPDATE items SET description = ? WHERE item_id = ?
        """, (description, item_id))
        await self.conn.commit()

    async def get_item(self, guild_id: int, item_name: str) -> Optional[Dict]:
        """Получить предмет по названию"""
        async with self.conn.execute("""
            SELECT * FROM items WHERE guild_id = ? AND item_name = ?
        """, (guild_id, item_name)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_item_by_id(self, item_id: int) -> Optional[Dict]:
        """Получить предмет по ID"""
        async with self.conn.execute("""
            SELECT * FROM items WHERE item_id = ?
        """, (item_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_all_items(self, guild_id: int) -> List[Dict]:
        """Получить все предметы сервера"""
        async with self.conn.execute("""
            SELECT * FROM items WHERE guild_id = ? ORDER BY item_name
        """, (guild_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def add_item_to_inventory(self, user_id: int, guild_id: int, item_id: int, quantity: int):
        """Добавить предмет в инвентарь пользователя"""
        try:
            # Убедиться, что пользователь существует
            user = await self.get_user(user_id, guild_id)
            if not user:
                await self.create_user(user_id, guild_id)
            
            await self.conn.execute("""
                INSERT INTO user_inventory (user_id, guild_id, item_id, quantity)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, guild_id, item_id) DO UPDATE SET quantity = quantity + ?
            """, (user_id, guild_id, item_id, quantity, quantity))
            await self.conn.commit()
            print(f"✅ Предмет item_id={item_id}, quantity={quantity} добавлен в инвентарь user_id={user_id}, guild_id={guild_id}")
        except Exception as e:
            print(f"❌ Ошибка при добавлении предмета в инвентарь: user_id={user_id}, guild_id={guild_id}, item_id={item_id}, quantity={quantity}, error={e}")
            import traceback
            traceback.print_exc()
            raise

    async def remove_item_from_inventory(self, user_id: int, guild_id: int, item_id: int, quantity: int):
        """Убрать предмет из инвентаря пользователя"""
        await self.conn.execute("""
            UPDATE user_inventory SET quantity = quantity - ?
            WHERE user_id = ? AND guild_id = ? AND item_id = ?
        """, (quantity, user_id, guild_id, item_id))
        await self.conn.execute("""
            DELETE FROM user_inventory WHERE quantity <= 0
        """)
        await self.conn.commit()

    async def get_user_inventory(self, user_id: int, guild_id: int) -> List[Dict]:
        """Получить инвентарь пользователя"""
        async with self.conn.execute("""
            SELECT ui.item_id, ui.quantity, i.item_name, i.description
            FROM user_inventory ui
            JOIN items i ON ui.item_id = i.item_id
            WHERE ui.user_id = ? AND ui.guild_id = ?
            ORDER BY i.item_name
        """, (user_id, guild_id)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_user_item_quantity(self, user_id: int, guild_id: int, item_id: int) -> int:
        """Получить количество конкретного предмета у пользователя"""
        async with self.conn.execute("""
            SELECT quantity FROM user_inventory 
            WHERE user_id = ? AND guild_id = ? AND item_id = ?
        """, (user_id, guild_id, item_id)) as cursor:
            row = await cursor.fetchone()
            return row['quantity'] if row else 0
    
    # Методы для работы с магазином
    async def add_item_to_shop(self, guild_id: int, item_id: int, price: int, quantity: int) -> bool:
        """Добавить предмет в магазин"""
        try:
            await self.conn.execute("""
                INSERT INTO shop_items (guild_id, item_id, price, quantity) VALUES (?, ?, ?, ?)
            """, (guild_id, item_id, price, quantity))
            await self.conn.commit()
            return True
        except aiosqlite.IntegrityError:
            # Предмет уже в магазине, обновить цену и добавить к количеству
            await self.conn.execute("""
                UPDATE shop_items SET price = ?, quantity = quantity + ? WHERE guild_id = ? AND item_id = ?
            """, (price, quantity, guild_id, item_id))
            await self.conn.commit()
            return True
    
    async def update_shop_item_quantity(self, guild_id: int, item_id: int, quantity: int):
        """Обновить количество предмета в магазине"""
        await self.conn.execute("""
            UPDATE shop_items SET quantity = quantity - ? WHERE guild_id = ? AND item_id = ?
        """, (quantity, guild_id, item_id))
        await self.conn.commit()
    
    async def remove_item_from_shop(self, guild_id: int, item_id: int):
        """Удалить предмет из магазина"""
        await self.conn.execute("""
            DELETE FROM shop_items WHERE guild_id = ? AND item_id = ?
        """, (guild_id, item_id))
        await self.conn.commit()
    
    async def get_shop_items(self, guild_id: int) -> List[Dict]:
        """Получить все предметы в магазине"""
        async with self.conn.execute("""
            SELECT si.shop_id, si.item_id, si.price, si.quantity, i.item_name, i.description, i.sr_reward
            FROM shop_items si
            JOIN items i ON si.item_id = i.item_id
            WHERE si.guild_id = ?
            ORDER BY i.item_name
        """, (guild_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def get_shop_item(self, guild_id: int, item_id: int) -> Optional[Dict]:
        """Получить предмет из магазина"""
        async with self.conn.execute("""
            SELECT si.shop_id, si.item_id, si.price, si.quantity, i.item_name, i.description, i.sr_reward
            FROM shop_items si
            JOIN items i ON si.item_id = i.item_id
            WHERE si.guild_id = ? AND si.item_id = ?
        """, (guild_id, item_id)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None
    
    # Методы для работы с розыгрышами
    async def create_giveaway(self, guild_id: int, channel_id: int, message_id: int, 
                              creator_id: int, giveaway_type: str, quantity: int, 
                              winner_count: int, ends_at: float, item_id: Optional[int] = None,
                              sr_amount: Optional[int] = None) -> Optional[int]:
        """Создать розыгрыш - упрощённая и надёжная версия"""
        import asyncio
        
        # Для розыгрышей SR item_id должен быть NULL, для item - обязателен
        if giveaway_type == 'sr':
            actual_item_id = None
        else:
            if item_id is None:
                raise ValueError("item_id обязателен для розыгрышей типа 'item'")
            actual_item_id = item_id
        
        print(f"🔄 Создание розыгрыша: message_id={message_id}, type={giveaway_type}, item_id={actual_item_id}, quantity={quantity}, sr_amount={sr_amount}")
        
        # Retry логика для обработки блокировок БД
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Выполнить INSERT
                await self.conn.execute("""
                    INSERT INTO giveaways (guild_id, channel_id, message_id, creator_id, giveaway_type, item_id, quantity, sr_amount, winner_count, ends_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (guild_id, channel_id, message_id, creator_id, giveaway_type, actual_item_id, quantity, sr_amount, winner_count, ends_at))
                print(f"✅ INSERT выполнен: sr_amount={sr_amount}")
                
                # Commit транзакции
                await self.conn.commit()
                
                # Получить giveaway_id по message_id (более надёжный способ)
                await asyncio.sleep(0.05)  # Небольшая задержка для завершения транзакции
                
                async with self.conn.execute("""
                    SELECT giveaway_id FROM giveaways WHERE message_id = ?
                """, (message_id,)) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        giveaway_id = row['giveaway_id']
                        print(f"✅ Розыгрыш создан: giveaway_id={giveaway_id}, message_id={message_id}")
                        return giveaway_id
                    else:
                        # Если не нашли сразу, подождём ещё немного
                        if attempt < max_retries - 1:
                            await asyncio.sleep(0.2 * (attempt + 1))
                            continue
                        else:
                            print(f"❌ Розыгрыш создан, но не найден в БД для message_id {message_id}")
                            return None
                
            except Exception as e:
                error_str = str(e)
                
                # Обработка ошибки NOT NULL для item_id
                if "NOT NULL" in error_str and giveaway_type == 'sr' and actual_item_id is None:
                    print(f"⚠️ item_id имеет ограничение NOT NULL, используем -1 для SR розыгрыша")
                    actual_item_id = -1
                    try:
                        await self.conn.execute("""
                            INSERT INTO giveaways (guild_id, channel_id, message_id, creator_id, giveaway_type, item_id, quantity, sr_amount, winner_count, ends_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (guild_id, channel_id, message_id, creator_id, giveaway_type, actual_item_id, quantity, sr_amount, winner_count, ends_at))
                        await self.conn.commit()
                        
                        await asyncio.sleep(0.05)
                        async with self.conn.execute("""
                            SELECT giveaway_id FROM giveaways WHERE message_id = ?
                        """, (message_id,)) as cursor:
                            row = await cursor.fetchone()
                            if row:
                                giveaway_id = row['giveaway_id']
                                print(f"✅ Розыгрыш создан с item_id=-1: giveaway_id={giveaway_id}")
                                return giveaway_id
                    except Exception as e2:
                        print(f"❌ Ошибка при повторной попытке с item_id=-1: {e2}")
                
                # Обработка блокировки БД
                if "locked" in error_str.lower() or "database is locked" in error_str.lower():
                    if attempt < max_retries - 1:
                        wait_time = 0.2 * (attempt + 1)
                        print(f"⚠️ База данных заблокирована, попытка {attempt + 1}/{max_retries}, ждём {wait_time}с...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        print(f"❌ База данных заблокирована после {max_retries} попыток")
                        return None
                
                # Другие ошибки
                print(f"❌ Ошибка при создании розыгрыша: {e}")
                import traceback
                traceback.print_exc()
                await self.conn.rollback()
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.1)
                    continue
                else:
                    return None
        
        return None
    
    async def add_giveaway_participant(self, giveaway_id: int, user_id: int):
        """Добавить участника в розыгрыш"""
        try:
            await self.conn.execute("""
                INSERT INTO giveaway_participants (giveaway_id, user_id) VALUES (?, ?)
            """, (giveaway_id, user_id))
            await self.conn.commit()
            return True
        except aiosqlite.IntegrityError:
            # Уже участвует
            return False
    
    async def get_giveaway_participants(self, giveaway_id: int) -> List[Dict]:
        """Получить список участников розыгрыша"""
        async with self.conn.execute("""
            SELECT user_id FROM giveaway_participants WHERE giveaway_id = ?
        """, (giveaway_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def get_giveaway(self, giveaway_id: int) -> Optional[Dict]:
        """Получить розыгрыш по ID"""
        async with self.conn.execute("""
            SELECT g.*, i.item_name, i.description
            FROM giveaways g
            LEFT JOIN items i ON g.item_id = i.item_id AND g.item_id != -1 AND g.item_id IS NOT NULL
            WHERE g.giveaway_id = ?
        """, (giveaway_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                result = dict(row)
                # Если item_id = -1, это SR розыгрыш, установим item_id в None
                if result.get('item_id') == -1:
                    result['item_id'] = None
                # Отладочная информация
                print(f"🔍 get_giveaway: giveaway_id={giveaway_id}, type={result.get('giveaway_type')}, sr_amount={result.get('sr_amount')}, item_id={result.get('item_id')}")
                return result
            return None
    
    async def get_giveaway_by_message(self, message_id: int) -> Optional[Dict]:
        """Получить розыгрыш по ID сообщения"""
        try:
            async with self.conn.execute("""
                SELECT g.*, i.item_name, i.description
                FROM giveaways g
                LEFT JOIN items i ON g.item_id = i.item_id AND g.item_id != -1 AND g.item_id IS NOT NULL
                WHERE g.message_id = ?
            """, (message_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    result = dict(row)
                    # Если item_id = -1, это SR розыгрыш, установим item_id в None
                    if result.get('item_id') == -1:
                        result['item_id'] = None
                    print(f"✅ Розыгрыш найден по message_id {message_id}: giveaway_id={result.get('giveaway_id')}, type={result.get('giveaway_type')}")
                    return result
                else:
                    print(f"⚠️ Розыгрыш не найден по message_id {message_id}")
                    return None
        except Exception as e:
            print(f"❌ Ошибка при получении розыгрыша по message_id {message_id}: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    async def get_active_giveaways(self, guild_id: int) -> List[Dict]:
        """Получить все активные розыгрыши"""
        async with self.conn.execute("""
            SELECT g.*, i.item_name, i.description
            FROM giveaways g
            LEFT JOIN items i ON g.item_id = i.item_id AND g.item_id != -1 AND g.item_id IS NOT NULL
            WHERE g.guild_id = ? AND g.status = 'active'
        """, (guild_id,)) as cursor:
            rows = await cursor.fetchall()
            results = []
            for row in rows:
                result = dict(row)
                # Если item_id = -1, это SR розыгрыш, установим item_id в None
                if result.get('item_id') == -1:
                    result['item_id'] = None
                results.append(result)
            return results
    
    async def complete_giveaway(self, giveaway_id: int, winner_ids: List[int]):
        """Завершить розыгрыш и выдать призы победителям"""
        # Обновить статус
        await self.conn.execute("""
            UPDATE giveaways SET status = 'completed' WHERE giveaway_id = ?
        """, (giveaway_id,))
        await self.conn.commit()
        
        # Выдать призы победителям
        giveaway = await self.get_giveaway(giveaway_id)
        if giveaway:
            if giveaway['giveaway_type'] == 'item':
                # Проверить, что item_id не равен -1 (маркер для SR розыгрышей)
                if giveaway.get('item_id') is None or giveaway.get('item_id') == -1:
                    print(f"⚠️ Ошибка: розыгрыш типа 'item' не имеет валидного item_id")
                    return
                quantity_per_winner = giveaway['quantity'] // len(winner_ids) if winner_ids else 0
                remainder = giveaway['quantity'] % len(winner_ids) if winner_ids else 0
                for i, winner_id in enumerate(winner_ids):
                    qty = quantity_per_winner + (1 if i < remainder else 0)
                    await self.add_item_to_inventory(
                        winner_id, giveaway['guild_id'], 
                        giveaway['item_id'], qty
                    )
            else:  # sr
                sr_amount = giveaway.get('sr_amount')
                if sr_amount is None:
                    print(f"❌ Ошибка: розыгрыш типа 'sr' не имеет sr_amount! giveaway_id={giveaway_id}")
                    return
                
                sr_per_winner = sr_amount // len(winner_ids) if winner_ids else 0
                remainder = sr_amount % len(winner_ids) if winner_ids else 0
                for i, winner_id in enumerate(winner_ids):
                    sr = sr_per_winner + (1 if i < remainder else 0)
                    await self.update_user_rating(winner_id, giveaway['guild_id'], sr)

    async def get_top_users(self, guild_id: int, limit: int = 10) -> List[Dict]:
        """Получить топ пользователей (исключая пользователей с excluded_from_top = 1)"""
        async with self.conn.execute("""
            SELECT * FROM users 
            WHERE guild_id = ? AND (excluded_from_top IS NULL OR excluded_from_top = 0)
            ORDER BY social_rating DESC
            LIMIT ?
        """, (guild_id, limit)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_user_rank(self, user_id: int, guild_id: int) -> Optional[int]:
        """Получить позицию пользователя в топе"""
        user = await self.get_user(user_id, guild_id)
        if not user:
            return None
        
        # Если пользователь исключен из топа, вернуть None
        if user.get('excluded_from_top', 0):
            return None
        
        async with self.conn.execute("""
            SELECT COUNT(*) + 1 as rank FROM users
            WHERE guild_id = ? AND social_rating > ? 
            AND (excluded_from_top IS NULL OR excluded_from_top = 0)
        """, (guild_id, user['social_rating'])) as cursor:
            row = await cursor.fetchone()
            return row['rank'] if row else None

    async def update_personal_role(self, user_id: int, guild_id: int, role_id: Optional[int]):
        """Обновить личную роль пользователя"""
        await self.conn.execute("""
            UPDATE users SET personal_role_id = ? WHERE user_id = ? AND guild_id = ?
        """, (role_id, user_id, guild_id))
        await self.conn.commit()

    async def log_activity(self, user_id: int, guild_id: int, activity_type: str, amount: int, description: str):
        """Логировать активность пользователя (для совместимости, реальное логирование в commands.py)"""
        # Этот метод оставлен для совместимости, но реальное логирование происходит в commands.py
        pass
