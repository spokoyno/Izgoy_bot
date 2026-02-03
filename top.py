"""
Модуль управления топом пользователей
"""
from typing import Optional, List, Dict
import discord
from database import Database
from roles import RoleManager


class TopManager:
    def __init__(self, db: Database, role_manager: RoleManager):
        self.db = db
        self.role_manager = role_manager

    async def update_top_message(self, guild: discord.Guild):
        """Обновить сообщение с топом"""
        print(f"\n📊 Начало обновления топа для сервера {guild.name} (ID: {guild.id})")
        settings = await self.db.get_settings(guild.id)
        top_channel_id = settings.get('top_channel_id')
        top_message_id = settings.get('top_message_id')
        
        if not top_channel_id:
            print(f"⚠️ Канал для топа не установлен для сервера {guild.name}")
            return
        
        top_channel = guild.get_channel(top_channel_id)
        if not top_channel or not isinstance(top_channel, discord.TextChannel):
            print(f"⚠️ Канал с ID {top_channel_id} не найден или не является текстовым каналом")
            return
        
        # Получить топ пользователей
        top_users = await self.db.get_top_users(guild.id, limit=10)
        print(f"   Получено пользователей из БД: {len(top_users)}")
        
        if len(top_users) > 0:
            print(f"   Первый пользователь: user_id={top_users[0].get('user_id')}, рейтинг={top_users[0].get('social_rating', 0)}")
        
        # СНАЧАЛА обновить роли (это важнее, чем обновление сообщения)
        print(f"📊 Обновление ролей для сервера {guild.name}: найдено {len(top_users)} пользователей")
        log_channel_id = settings.get('log_channel_id')
        log_channel = guild.get_channel(log_channel_id) if log_channel_id else None
        print(f"   Канал логов: {log_channel.name if log_channel else 'не установлен'}")
        
        try:
            if isinstance(log_channel, discord.TextChannel):
                await self.role_manager.update_rank_roles(guild, top_users, log_channel)
            else:
                await self.role_manager.update_rank_roles(guild, top_users)
        except Exception as e:
            print(f"❌ КРИТИЧЕСКАЯ ОШИБКА при обновлении ролей: {e}")
            import traceback
            traceback.print_exc()
        
        # ПОТОМ обновить сообщение с топом
        embed = await self._create_top_embed(guild, top_users)
        
        try:
            if top_message_id:
                try:
                    message = await top_channel.fetch_message(top_message_id)
                    await message.edit(embed=embed)
                except discord.NotFound:
                    # Сообщение удалено, создать новое
                    message = await top_channel.send(embed=embed)
                    await self.db.update_setting(guild.id, 'top_message_id', message.id)
            else:
                # Создать новое сообщение
                message = await top_channel.send(embed=embed)
                await self.db.update_setting(guild.id, 'top_message_id', message.id)
        except discord.Forbidden:
            print(f"Нет прав для отправки сообщений в канал {top_channel.name}")
        except Exception as e:
            print(f"Ошибка при обновлении топа: {e}")

    async def _create_top_embed(self, guild: discord.Guild, top_users: List[Dict]) -> discord.Embed:
        """Создать embed с топом пользователей"""
        embed = discord.Embed(
            title="🏆 Топ изгоев на сервере",
            color=discord.Color.gold(),
            timestamp=discord.utils.utcnow()
        )
        
        if not top_users:
            embed.description = "Пока нет пользователей в рейтинге"
            return embed
        
        description = ""
        medals = ["🥇", "🥈", "🥉"]
        
        for i, user_data in enumerate(top_users, 1):
            user_id = user_data['user_id']
            rating = user_data['social_rating']
            member = guild.get_member(user_id)
            
            if member:
                name = member.display_name
                mention = member.mention
            else:
                name = f"Пользователь {user_id}"
                mention = f"<@{user_id}>"
            
            medal = medals[i - 1] if i <= 3 else f"**{i}.**"
            description += f"{medal} {mention} — **{rating} SR**\n"
        
        embed.description = description
        embed.set_footer(text="Обновляется каждую минуту")
        
        return embed

    async def get_top_text(self, guild: discord.Guild, limit: int = 10) -> str:
        """Получить текст топа для отправки в ЛС"""
        top_users = await self.db.get_top_users(guild.id, limit=limit)
        
        if not top_users:
            return "Пока нет пользователей в рейтинге"
        
        text = "🏆 **Топ изгоев на сервере:**\n\n"
        medals = ["🥇", "🥈", "🥉"]
        
        for i, user_data in enumerate(top_users, 1):
            user_id = user_data['user_id']
            rating = user_data['social_rating']
            member = guild.get_member(user_id)
            
            if member:
                name = member.display_name
            else:
                name = f"Пользователь {user_id}"
            
            medal = medals[i - 1] if i <= 3 else f"{i}."
            text += f"{medal} {name} — **{rating} SR**\n"
        
        return text
