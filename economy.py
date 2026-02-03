"""
Модуль экономики и начисления рейтинга
"""
from datetime import datetime, timedelta
from typing import Dict, Optional
import discord
from database import Database
import config


class Economy:
    def __init__(self, db: Database):
        self.db = db
        self.user_activity_start: Dict[int, datetime] = {}
        self.user_message_counts: Dict[int, int] = {}

    async def process_message(self, message: discord.Message, antispam_enabled: bool = True):
        """Обработать сообщение пользователя"""
        if message.author.bot:
            return
        
        guild_id = message.guild.id
        user_id = message.author.id
        
        # Получить или создать пользователя
        user = await self.db.get_user(user_id, guild_id)
        if not user:
            # Определить личную роль пользователя
            personal_role = await self._get_personal_role(message.author)
            await self.db.create_user(user_id, guild_id, personal_role.id if personal_role else None)
            user = await self.db.get_user(user_id, guild_id)

        # Если для пользователя отключена система рейтинга (исключен из топа) — не начислять очки
        if user.get('excluded_from_top', 0):
            return
        
        # Проверка антиспама
        if antispam_enabled:
            from antispam import AntiSpam
            antispam = AntiSpam()
            if not antispam.can_send_message(user_id):
                return
            if not antispam.is_valid_message(message.content):
                return
        
        # Увеличить счётчик сообщений
        await self.db.increment_message_count(user_id, guild_id)
        
        # Проверить награду за сообщения
        new_count = user['message_count'] + 1
        if new_count % config.MESSAGES_FOR_REWARD == 0:
            settings = await self.db.get_settings(guild_id)
            reward = settings.get('message_reward', config.MESSAGE_REWARD)
            await self._reward_messages(user_id, guild_id, reward)
        
        # Обновить активность
        if user_id not in self.user_activity_start:
            self.user_activity_start[user_id] = datetime.now()
        
        # Обновить счётчик сообщений для почасовой награды
        if user_id not in self.user_message_counts:
            self.user_message_counts[user_id] = 0
        self.user_message_counts[user_id] += 1

    async def process_voice_activity(self, member: discord.Member):
        """Обработать активность пользователя в голосовом канале"""
        if member.bot:
            return
        
        user_id = member.id
        guild_id = member.guild.id
        
        # Получить или создать пользователя
        user = await self.db.get_user(user_id, guild_id)
        if not user:
            personal_role = await self._get_personal_role(member)
            await self.db.create_user(user_id, guild_id, personal_role.id if personal_role else None)
            user = await self.db.get_user(user_id, guild_id)

        # Если для пользователя отключена система рейтинга — не учитывать голосовую активность
        if user.get('excluded_from_top', 0):
            return

        # Начать отслеживание активности, если пользователь в голосовом канале
        if member.voice and member.voice.channel:
            if user_id not in self.user_activity_start:
                self.user_activity_start[user_id] = datetime.now()
            # Увеличить счётчик активности (можно считать как "сообщение" для упрощения логики)
            if user_id not in self.user_message_counts:
                self.user_message_counts[user_id] = 0
            self.user_message_counts[user_id] += 1

    async def check_hourly_activity(self, guild: discord.Guild, log_channel: Optional[discord.TextChannel] = None):
        """Проверить почасовую активность всех пользователей в голосовых каналах"""
        settings = await self.db.get_settings(guild.id)
        if not settings.get('rating_enabled', 1):
            return
        
        now = datetime.now()
        users_to_reward = []
        
        # Проверить всех пользователей, которые находятся в голосовых каналах
        for channel in guild.voice_channels:
            for member in channel.members:
                if member.bot:
                    continue
                
                user_id = member.id

                # Пропустить пользователей, для которых отключена система рейтинга
                user = await self.db.get_user(user_id, guild.id)
                if user and user.get('excluded_from_top', 0):
                    continue
                
                # Если пользователь уже отслеживается, проверить время
                if user_id in self.user_activity_start:
                    start_time = self.user_activity_start[user_id]
                    time_diff = (now - start_time).total_seconds()
                    
                    # Если прошло 10 минут и пользователь активен
                    if time_diff >= 600:
                        users_to_reward.append((user_id, member))
                        # Сбросить счётчики
                        self.user_activity_start[user_id] = now
                        self.user_message_counts[user_id] = 0
                else:
                    # Начать отслеживание нового пользователя
                    self.user_activity_start[user_id] = now
                    self.user_message_counts[user_id] = 1
        
        # Начислить награды
        for user_id, member in users_to_reward:
            # Используем значение из config (2 очка за 10 минут)
            # Если нужно изменить, используйте /admin set_hourly_reward
            reward = config.HOURLY_REWARD
            await self.db.update_user_rating(user_id, guild.id, reward)
            await self.db.update_activity_check(user_id, guild.id)
            await self.db.log_activity(user_id, guild.id, "hourly_reward", reward, "Активность в голосовом канале (10 минут)")
            
            if log_channel:
                try:
                    await log_channel.send(
                        f"🎉 {member.mention} получил **{reward} SR** за активность в голосовом канале!"
                    )
                except:
                    pass
        
        # Очистить счётчики для пользователей, которые больше не в голосовых каналах
        active_user_ids = set()
        for channel in guild.voice_channels:
            for member in channel.members:
                if not member.bot:
                    active_user_ids.add(member.id)
        
        # Удалить из отслеживания тех, кто вышел из голосовых каналов
        for user_id in list(self.user_activity_start.keys()):
            if user_id not in active_user_ids:
                # Если пользователь был в голосовом канале менее часа, просто сбросить счётчики
                del self.user_activity_start[user_id]
                if user_id in self.user_message_counts:
                    del self.user_message_counts[user_id]

    async def _reward_messages(self, user_id: int, guild_id: int, amount: int):
        """Начислить награду за сообщения"""
        await self.db.update_user_rating(user_id, guild_id, amount)
        await self.db.log_activity(user_id, guild_id, "message_reward", amount, 
                                  f"Награда за {config.MESSAGES_FOR_REWARD} сообщений")

    async def _get_personal_role(self, member: discord.Member) -> Optional[discord.Role]:
        """Определить личную роль пользователя (самая высокая неслужебная роль)"""
        if not member.roles:
            return None
        
        # Исключить @everyone и роли бота
        roles = [r for r in member.roles if r != member.guild.default_role]
        
        # Исключить служебные роли
        bot_roles = [r for r in roles if r.managed or r.name.startswith("Bot")]
        user_roles = [r for r in roles if r not in bot_roles]
        
        if not user_roles:
            return None
        
        # Исключить ранговые роли (Social King, Elite, Moderator)
        settings = await self.db.get_settings(member.guild.id)
        rank_role_ids = [
            settings.get('role_1st_id'),
            settings.get('role_2nd_id'),
            settings.get('role_3rd_id')
        ]
        rank_role_ids = [rid for rid in rank_role_ids if rid]
        
        personal_roles = [r for r in user_roles if r.id not in rank_role_ids]
        
        if not personal_roles:
            return None
        
        # Вернуть роль с наивысшей позицией
        return max(personal_roles, key=lambda r: r.position)

    async def transfer_rating(self, from_user_id: int, to_user_id: int, 
                            guild_id: int, amount: int, tax: int = 0) -> bool:
        """Передать рейтинг между пользователями"""
        from_user = await self.db.get_user(from_user_id, guild_id)
        to_user = await self.db.get_user(to_user_id, guild_id)
        
        if not from_user or not to_user:
            return False
        
        if from_user['social_rating'] < amount:
            return False
        
        # Применить налог
        tax_amount = int(amount * tax / 100)
        final_amount = amount - tax_amount
        
        # Передать рейтинг
        await self.db.update_user_rating(from_user_id, guild_id, -amount)
        await self.db.update_user_rating(to_user_id, guild_id, final_amount)
        
        # Записать в лог
        await self.db.log_activity(from_user_id, guild_id, "transfer_out", -amount, 
                                  f"Передача пользователю {to_user_id}")
        await self.db.log_activity(to_user_id, guild_id, "transfer_in", final_amount, 
                                  f"Получено от пользователя {from_user_id}")
        
        return True
