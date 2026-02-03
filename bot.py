"""
Основной файл Discord-бота с системой социального рейтинга
"""
import asyncio
import discord
from discord.ext import commands, tasks
from database import Database
from economy import Economy
from roles import RoleManager
from top import TopManager
from shop import ShopManager
from commands import BotCommands
import config


class SocialRatingBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True
        intents.voice_states = True  # Для отслеживания голосовых каналов
        
        # Прокси (если задан в config)
        proxy = getattr(config, "PROXY_URL", None) or None
        proxy_auth = None
        if proxy and getattr(config, "PROXY_USER", None) and getattr(config, "PROXY_PASSWORD", None):
            import aiohttp
            proxy_auth = aiohttp.BasicAuth(config.PROXY_USER, config.PROXY_PASSWORD)
        if proxy:
            print(f"Используется прокси: {proxy.split('@')[-1] if '@' in proxy else proxy}")
        
        super().__init__(
            command_prefix="!",
            intents=intents,
            proxy=proxy,
            proxy_auth=proxy_auth
        )
        
        self.db = Database()
        self.economy = Economy(self.db)
        self.role_manager = RoleManager(self.db)
        self.top_manager = TopManager(self.db, self.role_manager)
        self.shop_manager = ShopManager(self.db)
        self.commands_manager = None

    async def setup_hook(self):
        """Инициализация при запуске бота"""
        await self.db.connect()
        self.commands_manager = BotCommands(
            self, self.db, self.economy, self.top_manager, self.role_manager
        )
        await self.commands_manager.setup_commands()
        
        # Синхронизация команд
        try:
            synced = await self.tree.sync()
            print(f"Синхронизировано {len(synced)} команд")
        except Exception as e:
            print(f"Ошибка синхронизации команд: {e}")
        
        # Запуск фоновых задач
        self.update_top_loop.start()
        self.check_hourly_activity.start()
        self.update_shop_loop.start()
        self.check_giveaways_loop.start()

    async def on_ready(self):
        """Обработчик события готовности бота"""
        print(f"Бот {self.user} готов к работе!")
        print(f"Бот подключен к {len(self.guilds)} серверам")
        
        # Инициализация каналов и ролей для каждого сервера
        for guild in self.guilds:
            await self.initialize_guild(guild)

    async def initialize_guild(self, guild: discord.Guild):
        """Инициализация сервера"""
        settings = await self.db.get_settings(guild.id)
        
        # Создать каналы, если их нет
        if not settings.get('top_channel_id'):
            try:
                top_channel = await guild.create_text_channel(
                    config.DEFAULT_TOP_CHANNEL,
                    reason="Канал для топа рейтинга"
                )
                await self.db.update_setting(guild.id, 'top_channel_id', top_channel.id)
            except discord.Forbidden:
                print(f"Нет прав для создания канала на сервере {guild.name}")
        
        if not settings.get('log_channel_id'):
            try:
                log_channel = await guild.create_text_channel(
                    config.DEFAULT_LOG_CHANNEL,
                    reason="Канал для логов рейтинга"
                )
                await self.db.update_setting(guild.id, 'log_channel_id', log_channel.id)
            except discord.Forbidden:
                print(f"Нет прав для создания канала на сервере {guild.name}")
        
        # Установить канал магазина (ID: 1464776881977954314)
        shop_channel_id = 1464776881977954314
        shop_channel = guild.get_channel(shop_channel_id)
        if shop_channel and not settings.get('shop_channel_id'):
            await self.db.update_setting(guild.id, 'shop_channel_id', shop_channel_id)
            print(f"Канал магазина установлен: {shop_channel.name} (ID: {shop_channel_id})")
        elif shop_channel and settings.get('shop_channel_id') != shop_channel_id:
            # Обновить канал магазина, если он изменился
            await self.db.update_setting(guild.id, 'shop_channel_id', shop_channel_id)
            print(f"Канал магазина обновлён: {shop_channel.name} (ID: {shop_channel_id})")
        
        # Создать роли, если их нет
        try:
            await self.role_manager.create_default_roles(guild)
        except Exception as e:
            print(f"Ошибка при создании ролей на сервере {guild.name}: {e}")

    async def on_message(self, message: discord.Message):
        """Обработчик сообщений"""
        if message.author.bot:
            return
        
        if not message.guild:
            return
        
        # Обработать сообщение для начисления рейтинга
        settings = await self.db.get_settings(message.guild.id)
        if settings.get('rating_enabled', 1):
            antispam_enabled = settings.get('antispam_enabled', 1)
            user_before = await self.db.get_user(message.author.id, message.guild.id)
            old_count = user_before['message_count'] if user_before else 0
            
            await self.economy.process_message(message, antispam_enabled)
            
            # Проверить, была ли начислена награда за сообщения
            user_after = await self.db.get_user(message.author.id, message.guild.id)
            if user_after:
                new_count = user_after['message_count']
                # Проверить, было ли это сообщение, за которое начисляется награда
                if new_count > old_count and new_count % config.MESSAGES_FOR_REWARD == 0:
                    # Логирование награды за сообщения
                    log_channel_id = settings.get('log_channel_id')
                    if log_channel_id:
                        log_channel = message.guild.get_channel(log_channel_id)
                        if isinstance(log_channel, discord.TextChannel):
                            try:
                                reward = settings.get('message_reward', config.MESSAGE_REWARD)
                                await log_channel.send(
                                    f"💬 {message.author.mention} получил **{reward} SR** "
                                    f"за {config.MESSAGES_FOR_REWARD} сообщений!"
                                )
                            except Exception as e:
                                print(f"Ошибка при отправке лога награды: {e}")
        
        await self.process_commands(message)

    async def on_member_join(self, member: discord.Member):
        """Обработчик присоединения участника"""
        # Определить и сохранить личную роль
        personal_role = await self.economy._get_personal_role(member)
        if personal_role:
            await self.db.create_user(member.id, member.guild.id, personal_role.id)
        else:
            await self.db.create_user(member.id, member.guild.id)
    
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        """Обработчик обновления участника (например, изменение ролей)"""
        # Если у пользователя изменились роли, обновить личную роль
        if before.roles != after.roles:
            user = await self.db.get_user(after.id, after.guild.id)
            if user:
                # Определить новую личную роль
                personal_role = await self.economy._get_personal_role(after)
                if personal_role:
                    # Обновить личную роль в базе, если она изменилась
                    if user.get('personal_role_id') != personal_role.id:
                        await self.db.update_personal_role(after.id, after.guild.id, personal_role.id)
    
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        """Обработчик изменения состояния голосового канала"""
        if member.bot:
            return
        
        settings = await self.db.get_settings(member.guild.id)
        if not settings.get('rating_enabled', 1):
            return
        
        # Если пользователь зашёл в голосовой канал
        if not before.channel and after.channel:
            # Начать отслеживание активности
            await self.economy.process_voice_activity(member)
        
        # Если пользователь перешёл из одного канала в другой
        elif before.channel and after.channel and before.channel != after.channel:
            # Продолжить отслеживание активности
            await self.economy.process_voice_activity(member)
        
        # Если пользователь вышел из голосового канала
        elif before.channel and not after.channel:
            # Не удаляем отслеживание сразу - пусть проверка почасовой активности сама очистит
            # Это нужно, чтобы пользователь мог получить награду, если был в канале почти час
            pass

    @tasks.loop(seconds=config.TOP_UPDATE_INTERVAL)
    async def update_top_loop(self):
        """Фоновая задача обновления топа"""
        await self.wait_until_ready()
        try:
            for guild in self.guilds:
                try:
                    await self.top_manager.update_top_message(guild)
                except Exception as e:
                    print(f"Ошибка при обновлении топа на сервере {guild.name}: {e}")
        except Exception as e:
            print(f"Ошибка в задаче обновления топа: {e}")

    @tasks.loop(seconds=config.TOP_UPDATE_INTERVAL)
    async def update_shop_loop(self):
        """Фоновая задача обновления магазина"""
        await self.wait_until_ready()
        try:
            for guild in self.guilds:
                try:
                    await self.shop_manager.update_shop_message(guild)
                except Exception as e:
                    print(f"Ошибка при обновлении магазина на сервере {guild.name}: {e}")
        except Exception as e:
            print(f"Ошибка в задаче обновления магазина: {e}")

    @tasks.loop(seconds=config.HOURLY_CHECK_INTERVAL)
    async def check_hourly_activity(self):
        """Фоновая задача проверки почасовой активности"""
        await self.wait_until_ready()
        try:
            for guild in self.guilds:
                try:
                    settings = await self.db.get_settings(guild.id)
                    if not settings.get('rating_enabled', 1):
                        continue
                    
                    log_channel_id = settings.get('log_channel_id')
                    log_channel = guild.get_channel(log_channel_id) if log_channel_id else None
                    
                    if isinstance(log_channel, discord.TextChannel):
                        await self.economy.check_hourly_activity(guild, log_channel)
                    else:
                        await self.economy.check_hourly_activity(guild)
                except Exception as e:
                    print(f"Ошибка при проверке активности на сервере {guild.name}: {e}")
        except Exception as e:
            print(f"Ошибка в задаче проверки активности: {e}")

    @tasks.loop(seconds=30)  # Проверяем каждые 30 секунд
    async def check_giveaways_loop(self):
        """Фоновая задача проверки и завершения розыгрышей"""
        await self.wait_until_ready()
        try:
            from datetime import datetime
            current_time = datetime.now().timestamp()
            
            for guild in self.guilds:
                try:
                    # Получить все активные розыгрыши
                    active_giveaways = await self.db.get_active_giveaways(guild.id)
                    
                    for giveaway in active_giveaways:
                        giveaway_id = giveaway.get('giveaway_id')
                        ends_at = giveaway.get('ends_at')
                        
                        if ends_at and current_time >= ends_at:
                            # Время истекло, завершить розыгрыш
                            print(f"⏰ Время розыгрыша giveaway_id={giveaway_id} истекло, завершаем...")
                            
                            # Вызвать функцию завершения через метод завершения розыгрыша
                            if self.commands_manager:
                                try:
                                    # Используем внутренний метод завершения
                                    # Сначала проверим, что розыгрыш ещё активен
                                    giveaway_check = await self.db.get_giveaway(giveaway_id)
                                    if giveaway_check and giveaway_check.get('status') == 'active':
                                        # Вызвать метод завершения
                                        await self.commands_manager._complete_giveaway_after_time(
                                            giveaway_id,
                                            giveaway['guild_id'],
                                            giveaway['channel_id'],
                                            giveaway['message_id'],
                                            ends_at,
                                            giveaway['winner_count']
                                        )
                                except Exception as e:
                                    print(f"❌ Ошибка при завершении розыгрыша giveaway_id={giveaway_id}: {e}")
                                    import traceback
                                    traceback.print_exc()
                except Exception as e:
                    print(f"Ошибка при проверке розыгрышей на сервере {guild.name}: {e}")
        except Exception as e:
            print(f"Ошибка в задаче проверки розыгрышей: {e}")

    async def on_error(self, event, *args, **kwargs):
        """Обработчик ошибок"""
        import traceback
        print(f"Ошибка в событии {event}:")
        traceback.print_exc()

    async def close(self):
        """Закрытие бота"""
        self.update_top_loop.cancel()
        self.check_hourly_activity.cancel()
        self.update_shop_loop.cancel()
        self.check_giveaways_loop.cancel()
        await self.db.close()
        await super().close()


async def main():
    """Главная функция запуска бота"""
    if not config.BOT_TOKEN:
        print("Ошибка: не установлен токен бота!")
        print("Установите переменную окружения DISCORD_BOT_TOKEN или измените config.py")
        return
    
    bot = SocialRatingBot()
    try:
        await bot.start(config.BOT_TOKEN)
    except KeyboardInterrupt:
        print("Остановка бота...")
    finally:
        await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
