"""
Модуль команд бота
"""
from typing import Optional, Dict, List
import discord
from discord import app_commands
from discord.ext import commands
from database import Database
from economy import Economy
from top import TopManager
from roles import RoleManager
import config
import random
import asyncio
from datetime import datetime, timedelta


class BotCommands:
    def __init__(self, bot: commands.Bot, db: Database, economy: Economy, 
                 top_manager: TopManager, role_manager: RoleManager):
        self.bot = bot
        self.db = db
        self.economy = economy
        self.top_manager = top_manager
        self.role_manager = role_manager
        self.active_duels: Dict[str, dict] = {}  # Хранилище активных дуэлей
        self.active_trades: Dict[str, dict] = {}  # Хранилище активных торгов

    async def _complete_giveaway_after_time(self, giveaway_id: int, guild_id: int, 
                                            channel_id: int, message_id: int, ends_at: float, winner_count: int):
        """Завершить розыгрыш после истечения времени"""
        from datetime import datetime
        import random
        
        try:
            # Подождать до окончания розыгрыша
            wait_time = ends_at - datetime.now().timestamp()
            print(f"🔄 Задача завершения розыгрыша giveaway_id={giveaway_id}: ждём {wait_time:.1f} секунд")
            if wait_time > 0:
                await asyncio.sleep(wait_time)
            else:
                print(f"⚠️ Розыгрыш giveaway_id={giveaway_id} уже должен был завершиться (ends_at={ends_at}, now={datetime.now().timestamp()})")
            
            # Получить розыгрыш
            giveaway = await self.db.get_giveaway(giveaway_id)
            if not giveaway or giveaway['status'] != 'active':
                return  # Уже завершён
            
            # Отладочная информация
            print(f"🔍 Завершение розыгрыша giveaway_id={giveaway_id}, type={giveaway.get('giveaway_type')}, sr_amount={giveaway.get('sr_amount')}")
            
            # Получить участников
            participants = await self.db.get_giveaway_participants(giveaway_id)
            
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return
            
            channel = guild.get_channel(channel_id)
            if not channel:
                return
            
            try:
                old_message = await channel.fetch_message(message_id)
            except:
                return
            
            if not participants:
                # Нет участников - вернуть призы создателю (если не админ)
                creator_is_admin = False
                try:
                    creator = guild.get_member(giveaway['creator_id'])
                    if creator:
                        creator_is_admin = creator.id == guild.owner_id or creator.guild_permissions.administrator
                except:
                    pass
                
                if not creator_is_admin:
                    if giveaway['giveaway_type'] == 'item':
                        await self.db.add_item_to_inventory(
                            giveaway['creator_id'], guild_id, giveaway['item_id'], giveaway['quantity']
                        )
                    else:
                        sr_amount = giveaway.get('sr_amount')
                        if sr_amount is not None:
                            await self.db.update_user_rating(giveaway['creator_id'], guild_id, sr_amount)
                        else:
                            print(f"⚠️ Не удалось вернуть SR создателю: sr_amount is None для giveaway_id={giveaway_id}")
                
                # Удалить старое сообщение и создать новое
                try:
                    await old_message.delete()
                except:
                    pass
                
                embed = discord.Embed(
                    title="🎉 Розыгрыш завершён",
                    description=f"❌ Не было участников\n\n{'Призы возвращены организатору.' if not creator_is_admin else ''}",
                    color=discord.Color.red(),
                    timestamp=discord.utils.utcnow()
                )
                
                await channel.send(embed=embed)
                
                await self.db.conn.execute("""
                    UPDATE giveaways SET status = 'completed' WHERE giveaway_id = ?
                """, (giveaway_id,))
                await self.db.conn.commit()
                return
            
            # Выбрать победителей
            participant_ids = [p['user_id'] for p in participants]
            winner_ids = random.sample(
                participant_ids,
                min(winner_count, len(participant_ids))
            )
            
            # Выдать призы
            if giveaway['giveaway_type'] == 'item':
                item_id = giveaway.get('item_id')
                if item_id is None or item_id == -1:
                    print(f"❌ Ошибка: розыгрыш типа 'item' не имеет валидного item_id! giveaway_id={giveaway_id}, item_id={item_id}")
                    try:
                        await old_message.delete()
                    except:
                        pass
                    embed = discord.Embed(
                        title="❌ Ошибка розыгрыша",
                        description="Произошла ошибка при завершении розыгрыша: отсутствует информация о предмете.",
                        color=discord.Color.red()
                    )
                    await channel.send(embed=embed)
                    return
                
                print(f"✅ Обработка розыгрыша предметов: item_id={item_id}, quantity={giveaway.get('quantity')}, winners={len(winner_ids) if winner_ids else 0}")
                
                if winner_ids:
                    quantity_per_winner = giveaway['quantity'] // len(winner_ids)
                    remainder = giveaway['quantity'] % len(winner_ids)
                    
                    print(f"✅ Распределение предметов: {quantity_per_winner} на каждого, остаток {remainder}")
                    
                    for i, winner_id in enumerate(winner_ids):
                        qty = quantity_per_winner + (1 if i < remainder else 0)
                        print(f"✅ Выдача {qty} предметов (item_id={item_id}) пользователю {winner_id}")
                        try:
                            await self.db.add_item_to_inventory(
                                winner_id, guild_id, item_id, qty
                            )
                            print(f"✅ Предмет успешно добавлен в инвентарь пользователя {winner_id}")
                        except Exception as e:
                            print(f"❌ Ошибка при добавлении предмета пользователю {winner_id}: {e}")
                            import traceback
                            traceback.print_exc()
                
                # Вычислить количество призов для отображения
                quantity_per_winner = giveaway['quantity'] // len(winner_ids) if winner_ids else 0
                remainder = giveaway['quantity'] % len(winner_ids) if winner_ids else 0
                
                item_name = giveaway.get('item_name', f'Предмет ID:{item_id}')
                prize_text = f"**{item_name}** x{quantity_per_winner}"
                if remainder > 0:
                    prize_text += f" (первые {remainder} победителей получили x{quantity_per_winner + 1})"
            else:  # sr
                # Проверить, что sr_amount существует и не None
                sr_amount = giveaway.get('sr_amount')
                if sr_amount is None:
                    print(f"❌ Ошибка: розыгрыш типа 'sr' не имеет sr_amount! giveaway_id={giveaway_id}")
                    try:
                        await old_message.delete()
                    except:
                        pass
                    embed = discord.Embed(
                        title="❌ Ошибка розыгрыша",
                        description="Произошла ошибка при завершении розыгрыша: отсутствует информация о количестве SR.",
                        color=discord.Color.red()
                    )
                    await channel.send(embed=embed)
                    return
                
                print(f"✅ Обработка SR розыгрыша: sr_amount={sr_amount}, winners={len(winner_ids) if winner_ids else 0}")
                
                if winner_ids:
                    sr_per_winner = sr_amount // len(winner_ids)
                    remainder = sr_amount % len(winner_ids)
                    
                    print(f"✅ Распределение SR: {sr_per_winner} на каждого, остаток {remainder}")
                    
                    for i, winner_id in enumerate(winner_ids):
                        sr = sr_per_winner + (1 if i < remainder else 0)
                        print(f"✅ Выдача {sr} SR пользователю {winner_id}")
                        await self.db.update_user_rating(winner_id, guild_id, sr)
                
                sr_per_winner = sr_amount // len(winner_ids) if winner_ids else 0
                remainder = sr_amount % len(winner_ids) if winner_ids else 0
                
                prize_text = f"**{sr_per_winner} SR**"
                if remainder > 0:
                    prize_text += f" (первые {remainder} победителей получили {sr_per_winner + 1} SR)"
            
            # Удалить старое сообщение
            try:
                await old_message.delete()
            except Exception as e:
                print(f"⚠️ Не удалось удалить старое сообщение: {e}")
            
            # Создать новое сообщение с победителями
            winners_text = ""
            for winner_id in winner_ids:
                winner = guild.get_member(winner_id)
                if winner:
                    winners_text += f"🎊 {winner.mention}\n"
                else:
                    winners_text += f"🎊 <@{winner_id}>\n"
            
            embed = discord.Embed(
                title="🎉 Розыгрыш завершён!",
                description=f"**Победители:**\n{winners_text}\n\n**Приз:** {prize_text}",
                color=discord.Color.green(),
                timestamp=discord.utils.utcnow()
            )
            
            embed.add_field(name="🎁 Приз", value=prize_text, inline=True)
            embed.add_field(name="👥 Участников было", value=f"**{len(participants)}**", inline=True)
            embed.set_footer(text=f"Организатор: {guild.get_member(giveaway['creator_id']).display_name if guild.get_member(giveaway['creator_id']) else 'Неизвестно'}")
            
            await channel.send(embed=embed)
            
            # Логирование
            settings = await self.db.get_settings(guild_id)
            log_channel_id = settings.get('log_channel_id')
            if log_channel_id:
                log_channel = guild.get_channel(log_channel_id)
                if isinstance(log_channel, discord.TextChannel):
                    try:
                        await log_channel.send(
                            f"🎉 Розыгрыш завершён! Победители: {', '.join([f'<@{w}>' for w in winner_ids])} "
                            f"получили {prize_text}"
                        )
                    except:
                        pass
            
            # Завершить розыгрыш в БД
            await self.db.conn.execute("""
                UPDATE giveaways SET status = 'completed' WHERE giveaway_id = ?
            """, (giveaway_id,))
            await self.db.conn.commit()
            print(f"✅ Розыгрыш giveaway_id={giveaway_id} успешно завершён")
            
        except Exception as e:
            print(f"❌ Ошибка при завершении розыгрыша giveaway_id={giveaway_id}: {e}")
            import traceback
            traceback.print_exc()
            # Попробуем хотя бы обновить статус в БД
            try:
                await self.db.conn.execute("""
                    UPDATE giveaways SET status = 'completed' WHERE giveaway_id = ?
                """, (giveaway_id,))
                await self.db.conn.commit()
            except:
                pass

    async def setup_commands(self):
        """Настроить команды"""
        # Пользовательские команды
        @self.bot.tree.command(name="rating", description="Просмотреть свой социальный рейтинг")
        async def rating(interaction: discord.Interaction):
            user = await self.db.get_user(interaction.user.id, interaction.guild.id)
            if not user:
                await self.db.create_user(interaction.user.id, interaction.guild.id)
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)
            
            rank = await self.db.get_user_rank(interaction.user.id, interaction.guild.id)
            
            embed = discord.Embed(
                title="📊 Ваш социальный рейтинг",
                color=discord.Color.blue()
            )
            embed.add_field(name="Рейтинг", value=f"**{user['social_rating']} SR**", inline=True)
            embed.add_field(name="Место в топе", value=f"#{rank}" if rank else "Не в топе", inline=True)
            embed.add_field(name="Сообщений", value=user['message_count'], inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @self.bot.tree.command(name="top", description="Просмотреть топ пользователей")
        async def top(interaction: discord.Interaction):
            try:
                text = await self.top_manager.get_top_text(interaction.guild, limit=10)
                await interaction.response.send_message(text, ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(f"Ошибка: {e}", ephemeral=True)

        @self.bot.tree.command(name="profile", description="Просмотреть профиль пользователя")
        @app_commands.describe(user="Пользователь для просмотра профиля")
        async def profile(interaction: discord.Interaction, user: discord.Member):
            target_user = await self.db.get_user(user.id, interaction.guild.id)
            if not target_user:
                await interaction.response.send_message(
                    "Пользователь не найден в базе данных", ephemeral=True
                )
                return
            
            rank = await self.db.get_user_rank(user.id, interaction.guild.id)
            
            embed = discord.Embed(
                title=f"📊 Профиль {user.display_name}",
                color=user.color if user.color != discord.Color.default() else discord.Color.blue()
            )
            embed.set_thumbnail(url=user.display_avatar.url)
            embed.add_field(name="Рейтинг", value=f"**{target_user['social_rating']} SR**", inline=True)
            embed.add_field(name="Место в топе", value=f"#{rank}" if rank else "Не в топе", inline=True)
            embed.add_field(name="Сообщений", value=target_user['message_count'], inline=True)
            
            await interaction.response.send_message(embed=embed)

        @self.bot.tree.command(name="dodep", description="Ежедневная награда: случайные очки от 1 до 10")
        async def dodep(interaction: discord.Interaction):
            import random
            from datetime import datetime
            
            # Проверить, может ли пользователь использовать команду
            can_use = await self.db.can_use_depchik(interaction.user.id, interaction.guild.id)
            
            if not can_use:
                # Получить время последнего использования
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                if user and user.get('last_depchik_use'):
                    last_use = user.get('last_depchik_use')
                    last_use_dt = datetime.fromtimestamp((last_use - 2440587.5) * 86400.0)
                    now = datetime.now()
                    time_diff = (now - last_use_dt).total_seconds()
                    hours_left = int((86400 - time_diff) / 3600)
                    minutes_left = int(((86400 - time_diff) % 3600) / 60)
                    
                    await interaction.response.send_message(
                        f"⏰ Вы уже использовали команду сегодня! "
                        f"Следующее использование через {hours_left}ч {minutes_left}м",
                        ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        "⏰ Вы уже использовали команду сегодня! Попробуйте завтра.",
                        ephemeral=True
                    )
                return
            
            # Получить или создать пользователя
            user = await self.db.get_user(interaction.user.id, interaction.guild.id)
            if not user:
                await self.db.create_user(interaction.user.id, interaction.guild.id)
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)

            # Если для пользователя отключена система рейтинга — запретить ежедневную награду
            if user.get('excluded_from_top', 0):
                await interaction.response.send_message(
                    "❌ Для вас отключена система рейтинга, ежедневная награда недоступна.",
                    ephemeral=True
                )
                return

            # Случайная награда от 1 до 10
            reward = random.randint(1, 10)
            
            # Начислить награду
            await self.db.update_user_rating(interaction.user.id, interaction.guild.id, reward)
            await self.db.update_depchik_use(interaction.user.id, interaction.guild.id)
            await self.db.log_activity(
                interaction.user.id, interaction.guild.id, 
                "depchik_reward", reward, "Ежедневная награда /dodep"
            )
            
            # Отправить сообщение
            embed = discord.Embed(
                title="🎁 Ежедневная награда!",
                description=f"Вы получили **{reward} SR**!",
                color=discord.Color.gold()
            )
            embed.set_footer(text="Используйте команду снова завтра!")
            
            await interaction.response.send_message(embed=embed)
            
            # Логирование в канал логов
            settings = await self.db.get_settings(interaction.guild.id)
            log_channel_id = settings.get('log_channel_id')
            if log_channel_id:
                log_channel = interaction.guild.get_channel(log_channel_id)
                if isinstance(log_channel, discord.TextChannel):
                    try:
                        await log_channel.send(
                            f"🎁 {interaction.user.mention} получил **{reward} SR** "
                            f"за ежедневную награду /dodep!"
                        )
                    except:
                        pass

        # Класс для кнопок дуэли
        class DuelView(discord.ui.View):
            def __init__(self, bot_commands, duel_id: str, challenger_id: int, target_id: Optional[int], amount: int, expires_at: datetime):
                super().__init__(timeout=600)  # 10 минут таймаут
                self.bot_commands = bot_commands
                self.duel_id = duel_id
                self.challenger_id = challenger_id
                self.target_id = target_id
                self.amount = amount
                self.expires_at = expires_at
                self.accepted = False

            async def on_timeout(self):
                # Удалить дуэль при истечении времени
                if self.duel_id in self.bot_commands.active_duels:
                    del self.bot_commands.active_duels[self.duel_id]
                # Обновить сообщение
                for item in self.children:
                    item.disabled = True
                try:
                    await self.message.edit(view=self)
                except:
                    pass

            @discord.ui.button(label="Принять", style=discord.ButtonStyle.success, emoji="⚔️")
            async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
                # Проверка, что дуэль ещё активна
                if self.duel_id not in self.bot_commands.active_duels:
                    await interaction.response.send_message("❌ Эта дуэль уже завершена или истекла!", ephemeral=True)
                    return

                # Проверка, что это не сам инициатор
                if interaction.user.id == self.challenger_id:
                    await interaction.response.send_message("❌ Вы не можете принять свою собственную дуэль!", ephemeral=True)
                    return

                # Если указан конкретный пользователь, проверить что это он
                if self.target_id and interaction.user.id != self.target_id:
                    await interaction.response.send_message("❌ Эта дуэль предназначена для другого пользователя!", ephemeral=True)
                    return

                # Проверка баланса у обоих
                challenger_user = await self.bot_commands.db.get_user(self.challenger_id, interaction.guild.id)
                accepter_user = await self.bot_commands.db.get_user(interaction.user.id, interaction.guild.id)

                if not challenger_user or challenger_user['social_rating'] < self.amount:
                    await interaction.response.send_message("❌ У инициатора дуэли недостаточно SR!", ephemeral=True)
                    if self.duel_id in self.bot_commands.active_duels:
                        del self.bot_commands.active_duels[self.duel_id]
                    return

                if not accepter_user or accepter_user['social_rating'] < self.amount:
                    await interaction.response.send_message("❌ У вас недостаточно SR для дуэли!", ephemeral=True)
                    return

                # Проверка, что пользователи не исключены из рейтинга
                if challenger_user.get('excluded_from_top', 0) or accepter_user.get('excluded_from_top', 0):
                    await interaction.response.send_message("❌ Один из участников исключён из системы рейтинга!", ephemeral=True)
                    if self.duel_id in self.bot_commands.active_duels:
                        del self.bot_commands.active_duels[self.duel_id]
                    return

                # Проверка, что дуэль не была уже принята
                if self.accepted:
                    await interaction.response.send_message("❌ Эта дуэль уже была принята!", ephemeral=True)
                    return

                self.accepted = True

                # Провести дуэль
                challenger_distance = random.randint(1, 100)
                accepter_distance = random.randint(1, 100)

                # Определить победителя
                if challenger_distance > accepter_distance:
                    winner_id = self.challenger_id
                    loser_id = interaction.user.id
                    winner_distance = challenger_distance
                    loser_distance = accepter_distance
                elif accepter_distance > challenger_distance:
                    winner_id = interaction.user.id
                    loser_id = self.challenger_id
                    winner_distance = accepter_distance
                    loser_distance = challenger_distance
                else:
                    # Ничья - никто не теряет
                    await interaction.response.send_message(
                        f"⚔️ **ДУЭЛЬ ЗАВЕРШЕНА - НИЧЬЯ!**\n\n"
                        f"🎯 {interaction.guild.get_member(self.challenger_id).mention} плюнул: **{challenger_distance}м**\n"
                        f"🎯 {interaction.user.mention} плюнул: **{accepter_distance}м**\n\n"
                        f"Ставка возвращена обоим участникам!"
                    )
                    if self.duel_id in self.bot_commands.active_duels:
                        del self.bot_commands.active_duels[self.duel_id]
                    for item in self.children:
                        item.disabled = True
                    try:
                        await self.message.edit(view=self)
                    except:
                        pass
                    return

                # Передать SR победителю
                await self.bot_commands.db.update_user_rating(loser_id, interaction.guild.id, -self.amount)
                await self.bot_commands.db.update_user_rating(winner_id, interaction.guild.id, self.amount)

                # Логирование
                await self.bot_commands.db.log_activity(
                    loser_id, interaction.guild.id, "duel_lost", -self.amount,
                    f"Проиграл дуэль пользователю {winner_id}"
                )
                await self.bot_commands.db.log_activity(
                    winner_id, interaction.guild.id, "duel_won", self.amount,
                    f"Выиграл дуэль у пользователя {loser_id}"
                )

                winner = interaction.guild.get_member(winner_id)
                loser = interaction.guild.get_member(loser_id)

                # Отправить результат
                embed = discord.Embed(
                    title="⚔️ ДУЭЛЬ ЗАВЕРШЕНА!",
                    color=discord.Color.gold()
                )
                embed.add_field(
                    name="🏆 Победитель",
                    value=f"{winner.mention if winner else f'<@{winner_id}>'} плюнул **{winner_distance}м**",
                    inline=False
                )
                embed.add_field(
                    name="💀 Проигравший",
                    value=f"{loser.mention if loser else f'<@{loser_id}>'} плюнул **{loser_distance}м**",
                    inline=False
                )
                embed.add_field(
                    name="💰 Выигрыш",
                    value=f"**{self.amount} SR**",
                    inline=False
                )

                await interaction.response.send_message(embed=embed)

                # Логирование в канал логов
                settings = await self.bot_commands.db.get_settings(interaction.guild.id)
                log_channel_id = settings.get('log_channel_id')
                if log_channel_id:
                    log_channel = interaction.guild.get_channel(log_channel_id)
                    if isinstance(log_channel, discord.TextChannel):
                        try:
                            await log_channel.send(
                                f"⚔️ {winner.mention if winner else f'<@{winner_id}>'} выиграл дуэль у "
                                f"{loser.mention if loser else f'<@{loser_id}>'} и получил **{self.amount} SR**!"
                            )
                        except:
                            pass

                # Удалить дуэль и отключить кнопки
                if self.duel_id in self.bot_commands.active_duels:
                    del self.bot_commands.active_duels[self.duel_id]
                for item in self.children:
                    item.disabled = True
                try:
                    await self.message.edit(view=self)
                except:
                    pass

            @discord.ui.button(label="Отклонить", style=discord.ButtonStyle.danger, emoji="❌")
            async def decline_button(self, interaction: discord.Interaction, button: discord.ui.Button):
                # Проверка, что это тот пользователь, которому предназначена дуэль
                if self.target_id and interaction.user.id != self.target_id:
                    await interaction.response.send_message("❌ Эта дуэль предназначена для другого пользователя!", ephemeral=True)
                    return

                # Проверка, что это не инициатор
                if interaction.user.id == self.challenger_id:
                    await interaction.response.send_message("❌ Вы не можете отклонить свою собственную дуэль!", ephemeral=True)
                    return

                await interaction.response.send_message("❌ Дуэль отклонена!", ephemeral=True)

                # Удалить дуэль
                if self.duel_id in self.bot_commands.active_duels:
                    del self.bot_commands.active_duels[self.duel_id]

                # Обновить сообщение
                for item in self.children:
                    item.disabled = True
                try:
                    await self.message.edit(
                        content=f"❌ {interaction.user.mention} отклонил дуэль.",
                        view=self
                    )
                except:
                    pass

        @self.bot.tree.command(name="duel", description="Вызвать на дуэль: кто дальше плюнет (1-100м)")
        @app_commands.describe(amount="Ставка в SR", user="Конкретный пользователь (опционально)")
        async def duel(interaction: discord.Interaction, amount: int, user: Optional[discord.Member] = None):
            if amount <= 0:
                await interaction.response.send_message(
                    "❌ Ставка должна быть положительным числом!", ephemeral=True
                )
                return

            # Проверить баланс
            challenger = await self.db.get_user(interaction.user.id, interaction.guild.id)
            if not challenger or challenger['social_rating'] < amount:
                await interaction.response.send_message(
                    "❌ У вас недостаточно SR для дуэли!", ephemeral=True
                )
                return

            # Проверить, что пользователь не исключён из рейтинга
            if challenger.get('excluded_from_top', 0):
                await interaction.response.send_message(
                    "❌ Вы исключены из системы рейтинга и не можете участвовать в дуэлях!", ephemeral=True
                )
                return

            # Если указан конкретный пользователь, проверить его
            if user:
                if user.id == interaction.user.id:
                    await interaction.response.send_message(
                        "❌ Вы не можете вызвать на дуэль самого себя!", ephemeral=True
                    )
                    return

                target_user = await self.db.get_user(user.id, interaction.guild.id)
                if not target_user or target_user['social_rating'] < amount:
                    await interaction.response.send_message(
                        f"❌ У {user.mention} недостаточно SR для дуэли!", ephemeral=True
                    )
                    return

                if target_user.get('excluded_from_top', 0):
                    await interaction.response.send_message(
                        f"❌ {user.mention} исключён из системы рейтинга!", ephemeral=True
                    )
                    return

            # Создать ID дуэли
            duel_id = f"{interaction.guild.id}_{interaction.user.id}_{datetime.now().timestamp()}"

            # Создать View с кнопками
            expires_at = datetime.now() + timedelta(minutes=10)
            view = DuelView(self, duel_id, interaction.user.id, user.id if user else None, amount, expires_at)

            # Сохранить дуэль
            self.active_duels[duel_id] = {
                'challenger_id': interaction.user.id,
                'target_id': user.id if user else None,
                'amount': amount,
                'expires_at': expires_at,
                'guild_id': interaction.guild.id
            }

            # Создать embed с заявкой
            embed = discord.Embed(
                title="⚔️ Вызов на дуэль!",
                description=f"{interaction.user.mention} вызывает {'на дуэль ' + user.mention if user else 'любого желающего'}!",
                color=discord.Color.red()
            )
            embed.add_field(name="💰 Ставка", value=f"**{amount} SR**", inline=True)
            embed.add_field(name="🎯 Правила", value="Кто дальше плюнет метров! Рандомное число от 1 до 100м. Кто больше - забирает ставку!", inline=False)
            embed.add_field(name="⏰ Истекает", value=f"<t:{int(expires_at.timestamp())}:R>", inline=False)

            if user:
                embed.set_footer(text="Только указанный пользователь может принять или отклонить")
            else:
                embed.set_footer(text="Любой может принять дуэль")

            await interaction.response.send_message(embed=embed, view=view)
            view.message = await interaction.original_response()

            # Запустить задачу для автоматического удаления истёкших дуэлей
            asyncio.create_task(self._cleanup_expired_duel(duel_id, expires_at))

        async def _cleanup_expired_duel(self, duel_id: str, expires_at: datetime):
            """Очистить истёкшую дуэль"""
            wait_time = (expires_at - datetime.now()).total_seconds()
            if wait_time > 0:
                await asyncio.sleep(wait_time)
            if duel_id in self.active_duels:
                del self.active_duels[duel_id]

        @self.bot.tree.command(name="inventory", description="Просмотреть свой инвентарь")
        async def inventory(interaction: discord.Interaction):
            user_id = interaction.user.id
            guild_id = interaction.guild.id
            
            inventory = await self.db.get_user_inventory(user_id, guild_id)
            
            if not inventory:
                embed = discord.Embed(
                    title="🎒 Ваш инвентарь",
                    description="Ваш инвентарь пуст",
                    color=discord.Color.blue()
                )
            else:
                embed = discord.Embed(
                    title="🎒 Ваш инвентарь",
                    color=discord.Color.blue()
                )
                items_text = ""
                for item in inventory:
                    desc = f" - {item.get('description', '')}" if item.get('description') else ""
                    items_text += f"• **{item['item_name']}** (ID: {item['item_id']}) x{item['quantity']}{desc}\n"
                embed.description = items_text
                embed.set_footer(text="Используйте /use для использования предметов")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @self.bot.tree.command(name="give_item", description="Передать предмет другому пользователю бесплатно")
        @app_commands.describe(
            user="Пользователь, которому передаёте предмет",
            item_id="ID предмета для передачи",
            quantity="Количество (по умолчанию 1)"
        )
        async def give_item(interaction: discord.Interaction, user: discord.Member, item_id: int, quantity: Optional[int] = 1):
            if user.id == interaction.user.id:
                await interaction.response.send_message(
                    "❌ Вы не можете передать предмет самому себе!", ephemeral=True
                )
                return
            
            if quantity <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            # Получить предмет по ID
            item = await self.db.get_item_by_id(item_id)
            if not item or item['guild_id'] != interaction.guild.id:
                await interaction.response.send_message(
                    f"❌ Предмет с ID **{item_id}** не существует на этом сервере!",
                    ephemeral=True
                )
                return
            
            # Проверить наличие у отправителя
            sender_quantity = await self.db.get_user_item_quantity(
                interaction.user.id, interaction.guild.id, item_id
            )
            if sender_quantity < quantity:
                await interaction.response.send_message(
                    f"❌ У вас недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {sender_quantity}, нужно: {quantity})",
                    ephemeral=True
                )
                return
            
            # Убедиться, что получатель существует
            target_user = await self.db.get_user(user.id, interaction.guild.id)
            if not target_user:
                await self.db.create_user(user.id, interaction.guild.id)
            
            # Передать предмет
            await self.db.remove_item_from_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
            await self.db.add_item_to_inventory(user.id, interaction.guild.id, item_id, quantity)
            
            # Логирование
            settings = await self.db.get_settings(interaction.guild.id)
            log_channel_id = settings.get('log_channel_id')
            if log_channel_id:
                log_channel = interaction.guild.get_channel(log_channel_id)
                if isinstance(log_channel, discord.TextChannel):
                    try:
                        await log_channel.send(
                            f"📦 {interaction.user.mention} передал {user.mention} "
                            f"**{item['item_name']}** (ID: {item_id}) x{quantity}"
                        )
                    except:
                        pass
            
            await interaction.response.send_message(
                f"✅ Вы передали {user.mention} **{item['item_name']}** (ID: {item_id}) x{quantity}!",
                ephemeral=True
            )

        @self.bot.tree.command(name="use", description="Использовать предмет из инвентаря")
        @app_commands.describe(
            item_id="ID предмета для использования",
            quantity="Количество (по умолчанию 1)"
        )
        async def use(interaction: discord.Interaction, item_id: int, quantity: Optional[int] = 1):
            if quantity <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            # Получить предмет по ID
            item = await self.db.get_item_by_id(item_id)
            if not item or item['guild_id'] != interaction.guild.id:
                await interaction.response.send_message(
                    f"❌ Предмет с ID **{item_id}** не существует на этом сервере!",
                    ephemeral=True
                )
                return
            
            # Проверить наличие у пользователя
            user_quantity = await self.db.get_user_item_quantity(
                interaction.user.id, interaction.guild.id, item_id
            )
            if user_quantity < quantity:
                await interaction.response.send_message(
                    f"❌ У вас недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {user_quantity}, нужно: {quantity})",
                    ephemeral=True
                )
                return
            
            # Использовать предмет (удалить из инвентаря)
            await self.db.remove_item_from_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
            
            # Начислить SR если есть награда
            sr_reward = item.get('sr_reward', 0) or 0
            total_sr_reward = sr_reward * quantity
            if total_sr_reward > 0:
                await self.db.update_user_rating(interaction.user.id, interaction.guild.id, total_sr_reward)
            
            # Создать embed с уведомлением
            embed = discord.Embed(
                title="✨ Предмет использован",
                description=f"Вы использовали **{item['item_name']}** x{quantity}",
                color=discord.Color.green()
            )
            
            if item.get('description'):
                embed.add_field(
                    name="📝 Описание",
                    value=item['description'],
                    inline=False
                )
            
            if total_sr_reward > 0:
                embed.add_field(
                    name="💰 Начислено SR",
                    value=f"+{total_sr_reward} SR",
                    inline=True
                )
            
            # Показать оставшееся количество
            remaining = user_quantity - quantity
            if remaining > 0:
                embed.set_footer(text=f"Осталось: {remaining}")
            else:
                embed.set_footer(text="Предмет закончился")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Логирование в канал
            settings = await self.db.get_settings(interaction.guild.id)
            log_channel_id = settings.get('log_channel_id')
            if log_channel_id:
                log_channel = interaction.guild.get_channel(log_channel_id)
                if isinstance(log_channel, discord.TextChannel):
                    try:
                        sr_text = f" и получил +{total_sr_reward} SR" if total_sr_reward > 0 else ""
                        await log_channel.send(
                            f"✨ {interaction.user.mention} использовал **{item['item_name']}** (ID: {item_id}) x{quantity}{sr_text}"
                        )
                    except:
                        pass

        @self.bot.tree.command(name="shop", description="Просмотреть магазин предметов")
        async def shop(interaction: discord.Interaction):
            shop_items = await self.db.get_shop_items(interaction.guild.id)
            
            if not shop_items:
                embed = discord.Embed(
                    title="🛒 Магазин",
                    description="В магазине пока нет предметов",
                    color=discord.Color.blue()
                )
            else:
                embed = discord.Embed(
                    title="🛒 Магазин",
                    color=discord.Color.blue()
                )
                items_text = ""
                for shop_item in shop_items:
                    desc = f" - {shop_item.get('description', '')}" if shop_item.get('description') else ""
                    sr_text = f" | +{shop_item.get('sr_reward', 0)} SR при использовании" if shop_item.get('sr_reward', 0) > 0 else ""
                    qty = shop_item.get('quantity')
                    qty_text = f" | В наличии: {qty}" if qty is not None else ""
                    items_text += f"• **{shop_item['item_name']}** (ID: {shop_item['item_id']}) | 💰 {shop_item['price']} SR{qty_text}{desc}{sr_text}\n"
                embed.description = items_text
                embed.set_footer(text="Используйте /buy для покупки")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @self.bot.tree.command(name="sell", description="Добавить предмет в магазин")
        @app_commands.describe(
            item_id="ID предмета для добавления в магазин",
            price="Цена в SR",
            quantity="Количество предметов (обязательно)"
        )
        async def sell(interaction: discord.Interaction, item_id: int, price: int, quantity: int):
            # Проверка прав
            is_admin = interaction.user.id == interaction.guild.owner_id or interaction.user.guild_permissions.administrator
            
            if price <= 0:
                await interaction.response.send_message(
                    "❌ Цена должна быть положительной!", ephemeral=True
                )
                return
            
            if quantity <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            # Проверить существование предмета
            item = await self.db.get_item_by_id(item_id)
            if not item or item['guild_id'] != interaction.guild.id:
                await interaction.response.send_message(
                    f"❌ Предмет с ID **{item_id}** не существует на этом сервере!",
                    ephemeral=True
                )
                return
            
            # Если не админ - проверить наличие предмета и убрать из инвентаря
            if not is_admin:
                user_quantity = await self.db.get_user_item_quantity(
                    interaction.user.id, interaction.guild.id, item_id
                )
                if user_quantity < quantity:
                    await interaction.response.send_message(
                        f"❌ У вас недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {user_quantity}, нужно: {quantity})",
                        ephemeral=True
                    )
                    return
                
                # Убрать предметы из инвентаря
                await self.db.remove_item_from_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
            
            # Добавить в магазин
            await self.db.add_item_to_shop(interaction.guild.id, item_id, price, quantity)
            
            # Обновить сообщение магазина
            try:
                from shop import ShopManager
                shop_manager = ShopManager(self.db)
                await shop_manager.update_shop_message(interaction.guild)
            except Exception as e:
                print(f"Ошибка при обновлении сообщения магазина: {e}")
            
            admin_text = " (админ)" if is_admin else ""
            await interaction.response.send_message(
                f"✅ Предмет **{item['item_name']}** (ID: {item_id}) добавлен в магазин за {price} SR (количество: {quantity}){admin_text}!",
                ephemeral=True
            )

        @self.bot.tree.command(name="shop_remove", description="Удалить предмет из магазина (только для админов)")
        @app_commands.describe(item_id="ID предмета для удаления из магазина")
        async def shop_remove(interaction: discord.Interaction, item_id: int):
            # Проверка прав
            if interaction.user.id != interaction.guild.owner_id and not interaction.user.guild_permissions.administrator:
                await interaction.response.send_message(
                    "❌ У вас нет прав для использования этой команды", ephemeral=True
                )
                return
            
            # Проверить существование предмета в магазине
            shop_item = await self.db.get_shop_item(interaction.guild.id, item_id)
            if not shop_item:
                await interaction.response.send_message(
                    f"❌ Предмет с ID **{item_id}** не найден в магазине!",
                    ephemeral=True
                )
                return
            
            # Удалить из магазина
            await self.db.remove_item_from_shop(interaction.guild.id, item_id)
            
            # Обновить сообщение магазина
            try:
                from shop import ShopManager
                shop_manager = ShopManager(self.db)
                await shop_manager.update_shop_message(interaction.guild)
            except Exception as e:
                print(f"Ошибка при обновлении сообщения магазина: {e}")
            
            await interaction.response.send_message(
                f"✅ Предмет **{shop_item['item_name']}** (ID: {item_id}) удалён из магазина!",
                ephemeral=True
            )

        @self.bot.tree.command(name="buy", description="Купить предмет из магазина")
        @app_commands.describe(
            item_id="ID предмета для покупки",
            quantity="Количество (по умолчанию 1)"
        )
        async def buy(interaction: discord.Interaction, item_id: int, quantity: Optional[int] = 1):
            if quantity <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            # Получить предмет из магазина
            shop_item = await self.db.get_shop_item(interaction.guild.id, item_id)
            if not shop_item:
                await interaction.response.send_message(
                    f"❌ Предмет с ID **{item_id}** не найден в магазине!",
                    ephemeral=True
                )
                return
            
            # Проверить количество в магазине (теперь всегда должно быть указано)
            available_quantity = shop_item.get('quantity')
            if available_quantity is None or available_quantity < quantity:
                if available_quantity is None or available_quantity <= 0:
                    await interaction.response.send_message(
                        f"❌ Предмет **{shop_item['item_name']}** закончился в магазине!",
                        ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        f"❌ В магазине недостаточно предметов! В наличии: {available_quantity}, запрошено: {quantity}",
                        ephemeral=True
                    )
                return
            
            # Проверить баланс пользователя
            user = await self.db.get_user(interaction.user.id, interaction.guild.id)
            if not user:
                await self.db.create_user(interaction.user.id, interaction.guild.id)
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)
            
            total_price = shop_item['price'] * quantity
            if user['social_rating'] < total_price:
                await interaction.response.send_message(
                    f"❌ У вас недостаточно SR! Нужно: {total_price}, у вас: {user['social_rating']}",
                    ephemeral=True
                )
                return
            
            # Снять SR и выдать предмет
            await self.db.update_user_rating(interaction.user.id, interaction.guild.id, -total_price)
            await self.db.add_item_to_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
            
            # Уменьшить количество в магазине (теперь всегда ограничено)
            await self.db.update_shop_item_quantity(interaction.guild.id, item_id, quantity)
            # Если количество закончилось, удалить предмет из магазина
            new_quantity = available_quantity - quantity
            if new_quantity <= 0:
                await self.db.remove_item_from_shop(interaction.guild.id, item_id)
            
            # Обновить сообщение магазина
            try:
                from shop import ShopManager
                shop_manager = ShopManager(self.db)
                await shop_manager.update_shop_message(interaction.guild)
            except Exception as e:
                print(f"Ошибка при обновлении сообщения магазина: {e}")
            
            # Логирование
            settings = await self.db.get_settings(interaction.guild.id)
            log_channel_id = settings.get('log_channel_id')
            if log_channel_id:
                log_channel = interaction.guild.get_channel(log_channel_id)
                if isinstance(log_channel, discord.TextChannel):
                    try:
                        await log_channel.send(
                            f"🛒 {interaction.user.mention} купил **{shop_item['item_name']}** (ID: {item_id}) x{quantity} за {total_price} SR"
                        )
                    except:
                        pass
            
            await interaction.response.send_message(
                f"✅ Вы купили **{shop_item['item_name']}** (ID: {item_id}) x{quantity} за {total_price} SR!",
                ephemeral=True
            )

        @self.bot.tree.command(name="giveaway", description="Создать розыгрыш предмета или SR")
        @app_commands.describe(
            duration_minutes="Длительность розыгрыша в минутах",
            item_id="ID предмета для розыгрыша (опционально)",
            quantity="Количество предметов (по умолчанию 1, если указан item_id)",
            sr_amount="Количество SR для розыгрыша (опционально)",
            winner_count="Количество победителей (по умолчанию 1)"
        )
        async def giveaway(interaction: discord.Interaction, duration_minutes: int,
                          item_id: Optional[int] = None, quantity: Optional[int] = 1,
                          sr_amount: Optional[int] = None, winner_count: Optional[int] = 1):
            # Проверка прав для админов (могут делать розыгрыши даже если исключены из топа)
            is_admin = interaction.user.id == interaction.guild.owner_id or interaction.user.guild_permissions.administrator
            
            if not is_admin:
                # Проверить, не исключён ли пользователь из топа
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                if user and user.get('excluded_from_top', 0):
                    await interaction.response.send_message(
                        "❌ Вы исключены из системы рейтинга и не можете создавать розыгрыши!",
                        ephemeral=True
                    )
                    return
            
            if duration_minutes <= 0:
                await interaction.response.send_message(
                    "❌ Длительность должна быть положительной!", ephemeral=True
                )
                return
            
            if winner_count <= 0:
                await interaction.response.send_message(
                    "❌ Количество победителей должно быть положительным!", ephemeral=True
                )
                return
            
            # Проверить, что указан либо item_id, либо sr_amount
            if not item_id and not sr_amount:
                await interaction.response.send_message(
                    "❌ Укажите либо item_id, либо sr_amount!",
                    ephemeral=True
                )
                return
            
            if item_id and sr_amount:
                await interaction.response.send_message(
                    "❌ Укажите либо item_id, либо sr_amount, но не оба одновременно!",
                    ephemeral=True
                )
                return
            
            giveaway_type = "item" if item_id else "sr"
            giveaway_amount = quantity if item_id else sr_amount
            
            if giveaway_amount <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            if giveaway_amount < winner_count:
                await interaction.response.send_message(
                    "❌ Количество не может быть меньше количества победителей!",
                    ephemeral=True
                )
                return
            
            if giveaway_type == "item":
                # Получить предмет
                item = await self.db.get_item_by_id(item_id)
                if not item or item['guild_id'] != interaction.guild.id:
                    await interaction.response.send_message(
                        f"❌ Предмет с ID **{item_id}** не существует на этом сервере!",
                        ephemeral=True
                    )
                    return
                
                # Проверить наличие предмета у создателя (если не админ)
                if not is_admin:
                    user_quantity = await self.db.get_user_item_quantity(
                        interaction.user.id, interaction.guild.id, item_id
                    )
                    if user_quantity < quantity:
                        await interaction.response.send_message(
                            f"❌ У вас недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {user_quantity}, нужно: {quantity})",
                            ephemeral=True
                        )
                        return
                    
                    # Снять предметы у создателя
                    await self.db.remove_item_from_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
            else:
                # Проверить баланс SR у создателя (если не админ)
                if not is_admin:
                    user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                    if not user:
                        await self.db.create_user(interaction.user.id, interaction.guild.id)
                        user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                    
                    if user['social_rating'] < sr_amount:
                        await interaction.response.send_message(
                            f"❌ У вас недостаточно SR! (есть: {user['social_rating']}, нужно: {sr_amount})",
                            ephemeral=True
                        )
                        return
                    
                    # Снять SR у создателя
                    await self.db.update_user_rating(interaction.user.id, interaction.guild.id, -sr_amount)
            
            # Вычислить время окончания
            ends_at = datetime.now() + timedelta(minutes=duration_minutes)
            ends_at_timestamp = ends_at.timestamp()
            
            # Создать embed
            if giveaway_type == "item":
                prize_text = f"**{item['item_name']}** x{quantity}"
                prize_description = prize_text
                if item.get('description'):
                    prize_description += f"\n📝 {item['description']}"
            else:
                prize_text = f"**{sr_amount} SR**"
                prize_description = prize_text
            
            embed = discord.Embed(
                title="🎉 Розыгрыш!",
                description=prize_description,
                color=discord.Color.gold(),
                timestamp=ends_at
            )
            
            embed.add_field(
                name="🎁 Приз",
                value=prize_text,
                inline=True
            )
            
            embed.add_field(
                name="👥 Победителей",
                value=f"**{winner_count}**",
                inline=True
            )
            
            embed.add_field(
                name="👥 Участников",
                value="**0**",
                inline=True
            )
            
            embed.add_field(
                name="⏰ Завершится",
                value=f"<t:{int(ends_at_timestamp)}:R>",
                inline=False
            )
            
            embed.set_footer(text=f"Организатор: {interaction.user.display_name}")
            
            # Создать View с кнопкой
            view = GiveawayView(self, giveaway_type, item_id if giveaway_type == "item" else None, 
                              quantity if giveaway_type == "item" else sr_amount, 
                              winner_count, ends_at_timestamp)
            
            # Сначала отправить ответ, чтобы получить message_id
            await interaction.response.send_message(embed=embed, view=view)
            message = await interaction.original_response()
            
            # Создать розыгрыш в БД сразу после получения message.id
            print(f"🔄 Вызов create_giveaway: guild_id={interaction.guild.id}, channel_id={interaction.channel.id}, message_id={message.id}, type={giveaway_type}")
            print(f"🔄 Параметры: quantity={quantity if giveaway_type == 'item' else 1}, sr_amount={sr_amount if giveaway_type == 'sr' else None}, item_id={item_id if giveaway_type == 'item' else None}")
            giveaway_id = await self.db.create_giveaway(
                interaction.guild.id, interaction.channel.id, message.id,
                interaction.user.id, giveaway_type, 
                quantity if giveaway_type == "item" else 1,  # Для SR розыгрышей quantity всегда 1
                winner_count, ends_at_timestamp, 
                item_id if giveaway_type == "item" else None,
                sr_amount if giveaway_type == "sr" else None
            )
            print(f"🔄 create_giveaway вернул: giveaway_id={giveaway_id}")
            
            # Установить giveaway_id в view
            if giveaway_id:
                view.giveaway_id = giveaway_id
                print(f"✅ giveaway_id {giveaway_id} установлен в view для message_id {message.id}")
                
                # Дополнительная проверка - убедимся, что запись есть в БД
                verify_giveaway = await self.db.get_giveaway_by_message(message.id)
                if verify_giveaway:
                    print(f"✅ Проверка: розыгрыш найден в БД - giveaway_id={verify_giveaway.get('giveaway_id')}, type={verify_giveaway.get('giveaway_type')}")
                else:
                    print(f"⚠️ ВНИМАНИЕ: giveaway_id установлен, но розыгрыш не найден в БД по message_id {message.id}")
            else:
                # Если create_giveaway вернул None, попробуем получить по message_id
                print(f"⚠️ create_giveaway вернул None, пытаемся получить по message_id {message.id}")
                import asyncio
                # Увеличиваем задержку и количество попыток
                for attempt in range(5):
                    await asyncio.sleep(0.2 * (attempt + 1))  # 0.2, 0.4, 0.6, 0.8, 1.0 секунд
                    giveaway = await self.db.get_giveaway_by_message(message.id)
                    if giveaway and giveaway.get('giveaway_id'):
                        view.giveaway_id = giveaway['giveaway_id']
                        giveaway_id = giveaway['giveaway_id']
                        print(f"✅ giveaway_id {giveaway_id} получен из БД по message_id после {attempt + 1} попытки")
                        break
                
                if not giveaway_id:
                    print(f"❌ КРИТИЧЕСКАЯ ОШИБКА: Не удалось создать или получить giveaway_id для message_id {message.id}")
                    # Попробуем проверить, есть ли вообще записи в таблице giveaways
                    try:
                        async with self.db.conn.execute("SELECT COUNT(*) as count FROM giveaways") as cursor:
                            row = await cursor.fetchone()
                            if row:
                                print(f"🔍 Всего розыгрышей в БД: {row['count']}")
                    except Exception as e:
                        print(f"⚠️ Ошибка при проверке количества розыгрышей: {e}")
            
            # Запустить задачу для завершения розыгрыша (только если giveaway_id получен)
            if giveaway_id:
                asyncio.create_task(self._complete_giveaway_after_time(
                    giveaway_id, interaction.guild.id, interaction.channel.id, 
                    message.id, ends_at_timestamp, winner_count
                ))
                print(f"✅ Задача завершения розыгрыша запущена для giveaway_id {giveaway_id}")
            else:
                print(f"⚠️ Задача завершения розыгрыша не запущена - giveaway_id не получен")
                # Попробуем запустить задачу позже, когда giveaway_id будет получен
                # (кнопка получит его при первом нажатии)

        # Класс для кнопки участия в розыгрыше
        class GiveawayView(discord.ui.View):
            def __init__(self, bot_commands, giveaway_type: str, item_id: Optional[int], 
                        amount: int, winner_count: int, ends_at: float):
                super().__init__(timeout=None)  # Без таймаута, так как завершится автоматически
                self.bot_commands = bot_commands
                self.giveaway_type = giveaway_type
                self.item_id = item_id
                self.amount = amount
                self.winner_count = winner_count
                self.ends_at = ends_at
                self.giveaway_id = None
            
            @discord.ui.button(label="🎉 Участвовать", style=discord.ButtonStyle.primary)
            async def participate_button(self, interaction: discord.Interaction, button: discord.ui.Button):
                # Всегда пытаемся получить giveaway_id из БД по message_id
                # (на случай, если view был пересоздан или giveaway_id не был установлен)
                import asyncio
                
                # Попробуем получить giveaway_id
                giveaway = None
                for attempt in range(10):  # 10 попыток с увеличивающейся задержкой
                    giveaway = await self.bot_commands.db.get_giveaway_by_message(interaction.message.id)
                    if giveaway and giveaway.get('giveaway_id'):
                        self.giveaway_id = giveaway['giveaway_id']
                        if attempt > 0:
                            print(f"✅ giveaway_id {self.giveaway_id} получен после {attempt + 1} попытки для message_id {interaction.message.id}")
                        break
                    
                    if attempt < 9:  # Не ждём после последней попытки
                        await asyncio.sleep(0.2 * (attempt + 1))  # 0.2, 0.4, 0.6, ... секунд
                
                if not self.giveaway_id:
                    print(f"❌ Не удалось найти giveaway для message_id {interaction.message.id} после всех попыток")
                    # Попробуем получить все розыгрыши для отладки
                    try:
                        all_giveaways = await self.bot_commands.db.get_active_giveaways(interaction.guild.id)
                        print(f"🔍 Всего активных розыгрышей на сервере: {len(all_giveaways)}")
                        for g in all_giveaways:
                            print(f"  - giveaway_id={g.get('giveaway_id')}, message_id={g.get('message_id')}, type={g.get('giveaway_type')}")
                    except:
                        pass
                    
                    await interaction.response.send_message(
                        "❌ Розыгрыш ещё не готов, попробуйте через секунду", ephemeral=True
                    )
                    return
                
                # Проверить, не закончился ли розыгрыш
                from datetime import datetime
                if datetime.now().timestamp() >= self.ends_at:
                    await interaction.response.send_message(
                        "❌ Розыгрыш уже завершён!", ephemeral=True
                    )
                    return
                
                # Проверить статус розыгрыша
                giveaway = await self.bot_commands.db.get_giveaway(self.giveaway_id)
                if not giveaway or giveaway['status'] != 'active':
                    await interaction.response.send_message(
                        "❌ Розыгрыш уже завершён!", ephemeral=True
                    )
                    return
                
                # Добавить участника
                added = await self.bot_commands.db.add_giveaway_participant(self.giveaway_id, interaction.user.id)
                
                if added:
                    # Обновить embed с количеством участников
                    participants = await self.bot_commands.db.get_giveaway_participants(self.giveaway_id)
                    participant_count = len(participants)
                    
                    # Обновить сообщение
                    try:
                        message = await interaction.channel.fetch_message(interaction.message.id)
                        if message.embeds:
                            embed = message.embeds[0]
                            # Обновить поле с количеством участников или добавить новое
                            participant_field_exists = False
                            for i, field in enumerate(embed.fields):
                                if field.name == "👥 Участников":
                                    embed.set_field_at(i, name="👥 Участников", value=f"**{participant_count}**", inline=True)
                                    participant_field_exists = True
                                    break
                            
                            if not participant_field_exists:
                                # Найти поле "👥 Победителей" и добавить после него
                                for i, field in enumerate(embed.fields):
                                    if field.name == "👥 Победителей":
                                        embed.insert_field_at(i + 1, name="👥 Участников", value=f"**{participant_count}**", inline=True)
                                        break
                            
                            await message.edit(embed=embed)
                    except:
                        pass
                    
                    await interaction.response.send_message(
                        "✅ Вы участвуете в розыгрыше! Удачи! 🍀", ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        "ℹ️ Вы уже участвуете в этом розыгрыше!", ephemeral=True
                    )

        @self.bot.tree.command(name="create", description="Создать новый предмет и добавить в свой инвентарь (только для админов)")
        @app_commands.describe(
            item_name="Название предмета", 
            quantity="Количество (по умолчанию 1)",
            description="Описание предмета (опционально)",
            sr_reward="SR начисляемые при использовании (по умолчанию 0)"
        )
        async def create(interaction: discord.Interaction, item_name: str, quantity: Optional[int] = 1, description: Optional[str] = None, sr_reward: Optional[int] = 0):
            # Проверка прав
            if interaction.user.id != interaction.guild.owner_id and not interaction.user.guild_permissions.administrator:
                await interaction.response.send_message(
                    "❌ У вас нет прав для использования этой команды", ephemeral=True
                )
                return
            
            if quantity <= 0:
                await interaction.response.send_message(
                    "❌ Количество должно быть положительным!", ephemeral=True
                )
                return
            
            if sr_reward < 0:
                await interaction.response.send_message(
                    "❌ Награда SR не может быть отрицательной!", ephemeral=True
                )
                return
            
            # Создать предмет
            item_id = await self.db.create_item(interaction.guild.id, item_name, description, sr_reward)
            
            if item_id:
                # Убедиться, что пользователь существует
                user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                if not user:
                    await self.db.create_user(interaction.user.id, interaction.guild.id)
                
                # Добавить предмет в инвентарь создателя
                await self.db.add_item_to_inventory(interaction.user.id, interaction.guild.id, item_id, quantity)
                
                desc_text = f"\n📝 Описание: {description}" if description else ""
                sr_text = f"\n💰 SR при использовании: {sr_reward}" if sr_reward > 0 else ""
                await interaction.response.send_message(
                    f"✅ Предмет **{item_name}** (ID: {item_id}) создан и добавлен в ваш инвентарь x{quantity}!{desc_text}{sr_text}",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    f"❌ Предмет **{item_name}** уже существует! Используйте /admin give_item для выдачи.",
                    ephemeral=True
                )

        # Класс для кнопок торговли
        class TradeView(discord.ui.View):
            def __init__(self, bot_commands, trade_id: str, initiator_id: int, target_id: int, 
                        initiator_items: List[Dict], target_items: List[Dict], 
                        initiator_sr: int, target_sr: int, expires_at: datetime):
                super().__init__(timeout=600)  # 10 минут таймаут
                self.bot_commands = bot_commands
                self.trade_id = trade_id
                self.initiator_id = initiator_id
                self.target_id = target_id
                self.initiator_items = initiator_items
                self.target_items = target_items
                self.initiator_sr = initiator_sr
                self.target_sr = target_sr
                self.initiator_accepted = False
                self.target_accepted = False
                self.expires_at = expires_at

            async def on_timeout(self):
                if self.trade_id in self.bot_commands.active_trades:
                    del self.bot_commands.active_trades[self.trade_id]
                for item in self.children:
                    item.disabled = True
                try:
                    await self.message.edit(content="⏰ Торговля истекла.", view=self)
                except:
                    pass

            @discord.ui.button(label="Принять", style=discord.ButtonStyle.success, emoji="✅")
            async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
                if self.trade_id not in self.bot_commands.active_trades:
                    await interaction.response.send_message("❌ Эта торговля уже завершена или истекла!", ephemeral=True)
                    return

                if interaction.user.id == self.initiator_id:
                    self.initiator_accepted = True
                elif interaction.user.id == self.target_id:
                    self.target_accepted = True
                else:
                    await interaction.response.send_message("❌ Эта торговля не для вас!", ephemeral=True)
                    return

                # Проверить, приняли ли оба
                if self.initiator_accepted and self.target_accepted:
                    # Выполнить обмен
                    guild = interaction.guild
                    
                    # Проверить балансы и предметы перед обменом
                    initiator_user = await self.bot_commands.db.get_user(self.initiator_id, guild.id)
                    target_user = await self.bot_commands.db.get_user(self.target_id, guild.id)
                    
                    if not initiator_user or initiator_user['social_rating'] < self.initiator_sr:
                        await interaction.response.send_message("❌ У инициатора недостаточно SR!", ephemeral=True)
                        return
                    
                    if not target_user or target_user['social_rating'] < self.target_sr:
                        await interaction.response.send_message("❌ У вас недостаточно SR!", ephemeral=True)
                        return

                    # Проверить наличие предметов
                    for item in self.initiator_items:
                        quantity = await self.bot_commands.db.get_user_item_quantity(
                            self.initiator_id, guild.id, item['item_id']
                        )
                        if quantity < item['quantity']:
                            await interaction.response.send_message(
                                f"❌ У инициатора недостаточно предмета {item['item_name']}!", ephemeral=True
                            )
                            return

                    for item in self.target_items:
                        quantity = await self.bot_commands.db.get_user_item_quantity(
                            self.target_id, guild.id, item['item_id']
                        )
                        if quantity < item['quantity']:
                            await interaction.response.send_message(
                                f"❌ У вас недостаточно предмета {item['item_name']}!", ephemeral=True
                            )
                            return

                    # Выполнить обмен SR
                    if self.initiator_sr > 0:
                        await self.bot_commands.db.update_user_rating(self.initiator_id, guild.id, -self.initiator_sr)
                        await self.bot_commands.db.update_user_rating(self.target_id, guild.id, self.initiator_sr)
                    
                    if self.target_sr > 0:
                        await self.bot_commands.db.update_user_rating(self.target_id, guild.id, -self.target_sr)
                        await self.bot_commands.db.update_user_rating(self.initiator_id, guild.id, self.target_sr)

                    # Выполнить обмен предметами
                    for item in self.initiator_items:
                        await self.bot_commands.db.remove_item_from_inventory(
                            self.initiator_id, guild.id, item['item_id'], item['quantity']
                        )
                        await self.bot_commands.db.add_item_to_inventory(
                            self.target_id, guild.id, item['item_id'], item['quantity']
                        )

                    for item in self.target_items:
                        await self.bot_commands.db.remove_item_from_inventory(
                            self.target_id, guild.id, item['item_id'], item['quantity']
                        )
                        await self.bot_commands.db.add_item_to_inventory(
                            self.initiator_id, guild.id, item['item_id'], item['quantity']
                        )

                    # Логирование
                    initiator = guild.get_member(self.initiator_id)
                    target = guild.get_member(self.target_id)

                    embed = discord.Embed(
                        title="✅ Торговля завершена!",
                        color=discord.Color.green()
                    )
                    
                    initiator_offer = ""
                    if self.initiator_items:
                        initiator_offer += "\n".join([f"• {i['item_name']} x{i['quantity']}" for i in self.initiator_items])
                    if self.initiator_sr > 0:
                        initiator_offer += f"\n💰 {self.initiator_sr} SR" if initiator_offer else f"💰 {self.initiator_sr} SR"

                    target_offer = ""
                    if self.target_items:
                        target_offer += "\n".join([f"• {i['item_name']} x{i['quantity']}" for i in self.target_items])
                    if self.target_sr > 0:
                        target_offer += f"\n💰 {self.target_sr} SR" if target_offer else f"💰 {self.target_sr} SR"

                    embed.add_field(
                        name=f"📦 {initiator.display_name if initiator else 'Инициатор'} отдаёт:",
                        value=initiator_offer or "Ничего",
                        inline=True
                    )
                    embed.add_field(
                        name=f"📦 {target.display_name if target else 'Участник'} отдаёт:",
                        value=target_offer or "Ничего",
                        inline=True
                    )

                    await interaction.response.send_message(embed=embed)

                    # Логирование в канал
                    settings = await self.bot_commands.db.get_settings(guild.id)
                    log_channel_id = settings.get('log_channel_id')
                    if log_channel_id:
                        log_channel = guild.get_channel(log_channel_id)
                        if isinstance(log_channel, discord.TextChannel):
                            try:
                                await log_channel.send(
                                    f"✅ Торговля завершена между {initiator.mention if initiator else 'инициатором'} "
                                    f"и {target.mention if target else 'участником'}!"
                                )
                            except:
                                pass

                    # Удалить торговлю
                    if self.trade_id in self.bot_commands.active_trades:
                        del self.bot_commands.active_trades[self.trade_id]
                    for item in self.children:
                        item.disabled = True
                    try:
                        await self.message.edit(view=self)
                    except:
                        pass
                else:
                    status = "Инициатор принял" if self.initiator_accepted else "Участник принял"
                    await interaction.response.send_message(f"✅ {status}. Ожидание второго участника...", ephemeral=True)

            @discord.ui.button(label="Отклонить", style=discord.ButtonStyle.danger, emoji="❌")
            async def decline_button(self, interaction: discord.Interaction, button: discord.ui.Button):
                if interaction.user.id not in [self.initiator_id, self.target_id]:
                    await interaction.response.send_message("❌ Эта торговля не для вас!", ephemeral=True)
                    return

                await interaction.response.send_message("❌ Торговля отклонена!", ephemeral=True)

                if self.trade_id in self.bot_commands.active_trades:
                    del self.bot_commands.active_trades[self.trade_id]

                for item in self.children:
                    item.disabled = True
                try:
                    await self.message.edit(
                        content=f"❌ {interaction.user.mention} отклонил торговлю.",
                        view=self
                    )
                except:
                    pass

        @self.bot.tree.command(name="items", description="Просмотреть все предметы сервера с их ID")
        async def items(interaction: discord.Interaction):
            all_items = await self.db.get_all_items(interaction.guild.id)
            
            if not all_items:
                embed = discord.Embed(
                    title="📋 Предметы сервера",
                    description="На сервере пока нет предметов",
                    color=discord.Color.blue()
                )
            else:
                embed = discord.Embed(
                    title="📋 Предметы сервера",
                    color=discord.Color.blue()
                )
                items_text = ""
                for item in all_items:
                    desc = f"\n  📝 {item.get('description', '')}" if item.get('description') else ""
                    items_text += f"• **{item['item_name']}** (ID: {item['item_id']}){desc}\n"
                embed.description = items_text
                embed.set_footer(text="Используйте ID для торговли и выдачи")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @self.bot.tree.command(name="trade", description="Начать торговлю с другим пользователем")
        @app_commands.describe(
            user="Пользователь для торговли",
            your_items="Ваши предметы (через запятую, формат: ID:количество)",
            their_items="Их предметы (через запятую, формат: ID:количество)",
            your_sr="Ваш SR в сделке (опционально)",
            their_sr="Их SR в сделке (опционально)"
        )
        async def trade(interaction: discord.Interaction, user: discord.Member, 
                       your_items: Optional[str] = None, their_items: Optional[str] = None,
                       your_sr: Optional[int] = None, their_sr: Optional[int] = None):
            if user.id == interaction.user.id:
                await interaction.response.send_message(
                    "❌ Вы не можете торговать с самим собой!", ephemeral=True
                )
                return

            your_sr = your_sr or 0
            their_sr = their_sr or 0

            # Парсинг предметов
            initiator_items = []
            target_items = []

            if your_items:
                for item_str in your_items.split(','):
                    item_str = item_str.strip()
                    if ':' in item_str:
                        item_id_str, quantity = item_str.split(':', 1)
                        try:
                            item_id = int(item_id_str.strip())
                            quantity = int(quantity.strip())
                            # Получить предмет по ID
                            item = await self.db.get_item_by_id(item_id)
                            if item and item['guild_id'] == interaction.guild.id:
                                # Проверить наличие
                                user_quantity = await self.db.get_user_item_quantity(
                                    interaction.user.id, interaction.guild.id, item_id
                                )
                                if user_quantity < quantity:
                                    await interaction.response.send_message(
                                        f"❌ У вас недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {user_quantity}, нужно: {quantity})",
                                        ephemeral=True
                                    )
                                    return
                                initiator_items.append({'item_id': item_id, 'item_name': item['item_name'], 'quantity': quantity})
                            else:
                                await interaction.response.send_message(
                                    f"❌ Предмет с ID **{item_id}** не существует на этом сервере!", ephemeral=True
                                )
                                return
                        except ValueError:
                            await interaction.response.send_message(
                                f"❌ Неверный формат! Используйте: ID:количество (например: 1:5)", ephemeral=True
                            )
                            return

            if their_items:
                for item_str in their_items.split(','):
                    item_str = item_str.strip()
                    if ':' in item_str:
                        item_id_str, quantity = item_str.split(':', 1)
                        try:
                            item_id = int(item_id_str.strip())
                            quantity = int(quantity.strip())
                            # Получить предмет по ID
                            item = await self.db.get_item_by_id(item_id)
                            if item and item['guild_id'] == interaction.guild.id:
                                # Проверить наличие у целевого пользователя
                                user_quantity = await self.db.get_user_item_quantity(
                                    user.id, interaction.guild.id, item_id
                                )
                                if user_quantity < quantity:
                                    await interaction.response.send_message(
                                        f"❌ У {user.mention} недостаточно предмета **{item['item_name']}** (ID: {item_id})! (есть: {user_quantity}, нужно: {quantity})",
                                        ephemeral=True
                                    )
                                    return
                                target_items.append({'item_id': item_id, 'item_name': item['item_name'], 'quantity': quantity})
                            else:
                                await interaction.response.send_message(
                                    f"❌ Предмет с ID **{item_id}** не существует на этом сервере!", ephemeral=True
                                )
                                return
                        except ValueError:
                            await interaction.response.send_message(
                                f"❌ Неверный формат! Используйте: ID:количество (например: 1:5)", ephemeral=True
                            )
                            return

            # Проверка балансов SR
            if your_sr > 0:
                initiator_user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                if not initiator_user or initiator_user['social_rating'] < your_sr:
                    await interaction.response.send_message(
                        "❌ У вас недостаточно SR для торговли!", ephemeral=True
                    )
                    return

            if their_sr > 0:
                target_user = await self.db.get_user(user.id, interaction.guild.id)
                if not target_user or target_user['social_rating'] < their_sr:
                    await interaction.response.send_message(
                        f"❌ У {user.mention} недостаточно SR для торговли!", ephemeral=True
                    )
                    return

            # Проверка, что есть что-то для обмена
            if not initiator_items and not target_items and your_sr == 0 and their_sr == 0:
                await interaction.response.send_message(
                    "❌ Нужно указать хотя бы один предмет или SR для обмена!", ephemeral=True
                )
                return

            # Создать торговлю
            trade_id = f"{interaction.guild.id}_{interaction.user.id}_{user.id}_{datetime.now().timestamp()}"
            expires_at = datetime.now() + timedelta(minutes=10)

            self.active_trades[trade_id] = {
                'initiator_id': interaction.user.id,
                'target_id': user.id,
                'initiator_items': initiator_items,
                'target_items': target_items,
                'initiator_sr': your_sr,
                'target_sr': their_sr,
                'expires_at': expires_at,
                'guild_id': interaction.guild.id
            }

            # Создать View
            view = TradeView(self, trade_id, interaction.user.id, user.id, 
                           initiator_items, target_items, your_sr, their_sr, expires_at)

            # Создать embed
            embed = discord.Embed(
                title="🤝 Предложение торговли",
                description=f"{interaction.user.mention} предлагает торговлю {user.mention}",
                color=discord.Color.blue()
            )

            initiator_offer = ""
            if initiator_items:
                initiator_offer += "\n".join([f"• {i['item_name']} x{i['quantity']}" for i in initiator_items])
            if your_sr > 0:
                initiator_offer += f"\n💰 {your_sr} SR" if initiator_offer else f"💰 {your_sr} SR"

            target_offer = ""
            if target_items:
                target_offer += "\n".join([f"• {i['item_name']} x{i['quantity']}" for i in target_items])
            if their_sr > 0:
                target_offer += f"\n💰 {their_sr} SR" if target_offer else f"💰 {their_sr} SR"

            embed.add_field(
                name=f"📦 {interaction.user.display_name} отдаёт:",
                value=initiator_offer or "Ничего",
                inline=True
            )
            embed.add_field(
                name=f"📦 {user.display_name} отдаёт:",
                value=target_offer or "Ничего",
                inline=True
            )
            embed.add_field(name="⏰ Истекает", value=f"<t:{int(expires_at.timestamp())}:R>", inline=False)
            embed.set_footer(text="Оба участника должны нажать 'Принять' для завершения сделки")

            await interaction.response.send_message(embed=embed, view=view)
            view.message = await interaction.original_response()

        @self.bot.tree.command(name="give", description="Передать рейтинг другому пользователю")
        @app_commands.describe(user="Пользователь, которому передать рейтинг", amount="Количество рейтинга")
        async def give(interaction: discord.Interaction, user: discord.Member, amount: int):
            if amount <= 0:
                await interaction.response.send_message(
                    "Количество должно быть положительным числом", ephemeral=True
                )
                return
            
            if user.id == interaction.user.id:
                await interaction.response.send_message(
                    "Нельзя передать рейтинг самому себе", ephemeral=True
                )
                return
            
            # Проверка прав
            is_owner = interaction.user.id == interaction.guild.owner_id
            is_admin = interaction.user.guild_permissions.administrator
            
            if not (is_owner or is_admin):
                # Обычный пользователь может передавать только свой рейтинг
                from_user = await self.db.get_user(interaction.user.id, interaction.guild.id)
                if not from_user or from_user['social_rating'] < amount:
                    await interaction.response.send_message(
                        "У вас недостаточно рейтинга", ephemeral=True
                    )
                    return
                
                settings = await self.db.get_settings(interaction.guild.id)
                tax = settings.get('transfer_tax', 0)
                
                success = await self.economy.transfer_rating(
                    interaction.user.id, user.id, interaction.guild.id, amount, tax
                )
                
                if success:
                    tax_amount = int(amount * tax / 100)
                    final_amount = amount - tax_amount
                    
                    # Логирование
                    log_channel_id = settings.get('log_channel_id')
                    if log_channel_id:
                        log_channel = interaction.guild.get_channel(log_channel_id)
                        if isinstance(log_channel, discord.TextChannel):
                            tax_text = f" (налог: {tax_amount} SR)" if tax_amount > 0 else ""
                            await log_channel.send(
                                f"💸 {interaction.user.mention} передал **{final_amount} SR** "
                                f"{user.mention}{tax_text}"
                            )
                    
                    await interaction.response.send_message(
                        f"✅ Вы передали **{final_amount} SR** пользователю {user.mention}"
                    )
                else:
                    await interaction.response.send_message(
                        "Ошибка при передаче рейтинга", ephemeral=True
                    )
            else:
                # Владелец/админ может выдавать любой рейтинг
                to_user = await self.db.get_user(user.id, interaction.guild.id)
                if not to_user:
                    await self.db.create_user(user.id, interaction.guild.id)
                
                await self.db.update_user_rating(user.id, interaction.guild.id, amount)
                await self.db.log_activity(
                    user.id, interaction.guild.id, "admin_give", amount,
                    f"Выдано администратором {interaction.user.id}"
                )
                
                # Логирование
                settings = await self.db.get_settings(interaction.guild.id)
                log_channel_id = settings.get('log_channel_id')
                if log_channel_id:
                    log_channel = interaction.guild.get_channel(log_channel_id)
                    if isinstance(log_channel, discord.TextChannel):
                        await log_channel.send(
                            f"👑 Администратор {interaction.user.mention} выдал **{amount} SR** "
                            f"пользователю {user.mention}"
                        )
                
                await interaction.response.send_message(
                    f"✅ Выдано **{amount} SR** пользователю {user.mention}"
                )

        # Административные команды
        @self.bot.tree.command(name="admin", description="Административные команды")
        @app_commands.describe(action="Действие", value="Значение (если требуется)", channel="Канал", channel_id="ID канала (число)")
        @app_commands.choices(action=[
            app_commands.Choice(name="enable_rating", value="enable_rating"),
            app_commands.Choice(name="disable_rating", value="disable_rating"),
            app_commands.Choice(name="set_hourly_reward", value="set_hourly_reward"),
            app_commands.Choice(name="set_message_reward", value="set_message_reward"),
            app_commands.Choice(name="set_messages_for_reward", value="set_messages_for_reward"),
            app_commands.Choice(name="set_rating", value="set_rating"),
            app_commands.Choice(name="add_rating", value="add_rating"),
            app_commands.Choice(name="remove_rating", value="remove_rating"),
            app_commands.Choice(name="reset_rating", value="reset_rating"),
            app_commands.Choice(name="set_role_1st", value="set_role_1st"),
            app_commands.Choice(name="set_role_2nd", value="set_role_2nd"),
            app_commands.Choice(name="set_role_3rd", value="set_role_3rd"),
            app_commands.Choice(name="set_top_channel", value="set_top_channel"),
            app_commands.Choice(name="set_log_channel", value="set_log_channel"),
            app_commands.Choice(name="enable_antispam", value="enable_antispam"),
            app_commands.Choice(name="disable_antispam", value="disable_antispam"),
            app_commands.Choice(name="set_transfer_tax", value="set_transfer_tax"),
            app_commands.Choice(name="exclude_user", value="exclude_user"),
            app_commands.Choice(name="include_user", value="include_user"),
            app_commands.Choice(name="give_item", value="give_item"),
            app_commands.Choice(name="set_item_description", value="set_item_description"),
            app_commands.Choice(name="backup", value="backup"),
            app_commands.Choice(name="restore", value="restore"),
        ])
        async def admin(interaction: discord.Interaction, action: str, 
                       user: Optional[discord.Member] = None, 
                       value: Optional[str] = None,
                       channel: Optional[discord.TextChannel] = None,
                       channel_id: Optional[str] = None,
                       role: Optional[discord.Role] = None):
            # Проверка прав
            if interaction.user.id != interaction.guild.owner_id and not interaction.user.guild_permissions.administrator:
                await interaction.response.send_message(
                    "❌ У вас нет прав для использования этой команды", ephemeral=True
                )
                return
            
            settings = await self.db.get_settings(interaction.guild.id)
            
            try:
                if action == "enable_rating":
                    await self.db.update_setting(interaction.guild.id, 'rating_enabled', 1)
                    await interaction.response.send_message("✅ Система рейтинга включена")
                
                elif action == "disable_rating":
                    await self.db.update_setting(interaction.guild.id, 'rating_enabled', 0)
                    await interaction.response.send_message("❌ Система рейтинга выключена")
                
                elif action == "set_hourly_reward":
                    if not value:
                        await interaction.response.send_message("Укажите значение", ephemeral=True)
                        return
                    reward = int(value)
                    await self.db.update_setting(interaction.guild.id, 'hourly_reward', reward)
                    await interaction.response.send_message(f"✅ Почасовая награда установлена: {reward} SR")
                
                elif action == "set_message_reward":
                    if not value:
                        await interaction.response.send_message("Укажите значение", ephemeral=True)
                        return
                    reward = int(value)
                    await self.db.update_setting(interaction.guild.id, 'message_reward', reward)
                    await interaction.response.send_message(f"✅ Награда за сообщения установлена: {reward} SR")
                
                elif action == "set_messages_for_reward":
                    if not value:
                        await interaction.response.send_message("Укажите значение", ephemeral=True)
                        return
                    count = int(value)
                    await self.db.update_setting(interaction.guild.id, 'messages_for_reward', count)
                    await interaction.response.send_message(f"✅ Количество сообщений для награды: {count}")
                
                elif action == "set_rating":
                    if not user or not value:
                        await interaction.response.send_message("Укажите пользователя и значение", ephemeral=True)
                        return
                    rating = int(value)
                    await self.db.set_user_rating(user.id, interaction.guild.id, rating)
                    await interaction.response.send_message(f"✅ Рейтинг {user.mention} установлен: {rating} SR")
                
                elif action == "add_rating":
                    if not user or not value:
                        await interaction.response.send_message("Укажите пользователя и значение", ephemeral=True)
                        return
                    amount = int(value)
                    await self.db.update_user_rating(user.id, interaction.guild.id, amount)
                    await interaction.response.send_message(f"✅ Добавлено {amount} SR пользователю {user.mention}")
                
                elif action == "remove_rating":
                    if not user or not value:
                        await interaction.response.send_message("Укажите пользователя и значение", ephemeral=True)
                        return
                    amount = int(value)
                    await self.db.update_user_rating(user.id, interaction.guild.id, -amount)
                    await interaction.response.send_message(f"✅ Убрано {amount} SR у пользователя {user.mention}")
                
                elif action == "reset_rating":
                    if not user:
                        await interaction.response.send_message("Укажите пользователя", ephemeral=True)
                        return
                    await self.db.set_user_rating(user.id, interaction.guild.id, 0)
                    await interaction.response.send_message(f"✅ Рейтинг {user.mention} сброшен")
                
                elif action == "set_role_1st":
                    if not role:
                        await interaction.response.send_message("Укажите роль", ephemeral=True)
                        return
                    await self.db.update_setting(interaction.guild.id, 'role_1st_id', role.id)
                    await interaction.response.send_message(f"✅ Роль для 1 места: {role.mention}")
                
                elif action == "set_role_2nd":
                    if not role:
                        await interaction.response.send_message("Укажите роль", ephemeral=True)
                        return
                    await self.db.update_setting(interaction.guild.id, 'role_2nd_id', role.id)
                    await interaction.response.send_message(f"✅ Роль для 2 места: {role.mention}")
                
                elif action == "set_role_3rd":
                    if not role:
                        await interaction.response.send_message("Укажите роль", ephemeral=True)
                        return
                    await self.db.update_setting(interaction.guild.id, 'role_3rd_id', role.id)
                    await interaction.response.send_message(f"✅ Роль для 3 места: {role.mention}")
                
                elif action == "set_top_channel":
                    channel_id_to_set = None
                    if channel:
                        channel_id_to_set = channel.id
                    elif channel_id:
                        try:
                            channel_id_to_set = int(channel_id)
                        except ValueError:
                            await interaction.response.send_message("❌ Неверный формат ID канала", ephemeral=True)
                            return
                    else:
                        await interaction.response.send_message("❌ Укажите канал или ID канала", ephemeral=True)
                        return
                    
                    await self.db.update_setting(interaction.guild.id, 'top_channel_id', channel_id_to_set)
                    channel_obj = interaction.guild.get_channel(channel_id_to_set)
                    if channel_obj:
                        await interaction.response.send_message(f"✅ Канал для топа установлен: {channel_obj.mention}")
                    else:
                        await interaction.response.send_message(f"✅ Канал для топа установлен (ID: {channel_id_to_set})")
                
                elif action == "set_log_channel":
                    channel_id_to_set = None
                    if channel:
                        channel_id_to_set = channel.id
                    elif channel_id:
                        try:
                            channel_id_to_set = int(channel_id)
                        except ValueError:
                            await interaction.response.send_message("❌ Неверный формат ID канала", ephemeral=True)
                            return
                    else:
                        await interaction.response.send_message("❌ Укажите канал или ID канала", ephemeral=True)
                        return
                    
                    await self.db.update_setting(interaction.guild.id, 'log_channel_id', channel_id_to_set)
                    channel_obj = interaction.guild.get_channel(channel_id_to_set)
                    if channel_obj:
                        await interaction.response.send_message(f"✅ Канал для логов установлен: {channel_obj.mention}")
                    else:
                        await interaction.response.send_message(f"✅ Канал для логов установлен (ID: {channel_id_to_set})")
                
                elif action == "enable_antispam":
                    await self.db.update_setting(interaction.guild.id, 'antispam_enabled', 1)
                    await interaction.response.send_message("✅ Антиспам включен")
                
                elif action == "disable_antispam":
                    await self.db.update_setting(interaction.guild.id, 'antispam_enabled', 0)
                    await interaction.response.send_message("❌ Антиспам выключен")
                
                elif action == "set_transfer_tax":
                    if not value:
                        await interaction.response.send_message("Укажите процент налога (0-100)", ephemeral=True)
                        return
                    tax = int(value)
                    if tax < 0 or tax > 100:
                        await interaction.response.send_message("Налог должен быть от 0 до 100%", ephemeral=True)
                        return
                    await self.db.update_setting(interaction.guild.id, 'transfer_tax', tax)
                    await interaction.response.send_message(f"✅ Налог на передачи установлен: {tax}%")
                
                elif action == "exclude_user":
                    if not user:
                        await interaction.response.send_message("❌ Укажите пользователя для исключения из топа", ephemeral=True)
                        return
                    await self.db.set_excluded_from_top(user.id, interaction.guild.id, excluded=True)
                    await interaction.response.send_message(f"✅ Пользователь {user.mention} исключён из топа")
                
                elif action == "include_user":
                    if not user:
                        await interaction.response.send_message("❌ Укажите пользователя для включения в топ", ephemeral=True)
                        return
                    await self.db.set_excluded_from_top(user.id, interaction.guild.id, excluded=False)
                    await interaction.response.send_message(f"✅ Пользователь {user.mention} включён в топ")
                
                elif action == "give_item":
                    if not user:
                        await interaction.response.send_message("❌ Укажите пользователя для выдачи предмета", ephemeral=True)
                        return
                    if not value:
                        await interaction.response.send_message("❌ Укажите предмет в формате: ID:количество", ephemeral=True)
                        return
                    
                    # Парсинг предмета (теперь по ID)
                    if ':' in value:
                        item_id_str, quantity_str = value.split(':', 1)
                        try:
                            item_id = int(item_id_str.strip())
                            quantity = int(quantity_str.strip())
                            if quantity <= 0:
                                await interaction.response.send_message("❌ Количество должно быть положительным!", ephemeral=True)
                                return
                            
                            # Получить предмет по ID
                            item = await self.db.get_item_by_id(item_id)
                            if not item or item['guild_id'] != interaction.guild.id:
                                await interaction.response.send_message(f"❌ Предмет с ID **{item_id}** не существует на этом сервере!", ephemeral=True)
                                return
                            
                            # Убедиться, что пользователь существует
                            target_user = await self.db.get_user(user.id, interaction.guild.id)
                            if not target_user:
                                await self.db.create_user(user.id, interaction.guild.id)
                            
                            # Выдать предмет (админы могут выдавать бесконечно)
                            await self.db.add_item_to_inventory(user.id, interaction.guild.id, item_id, quantity)
                            
                            # Логирование
                            settings = await self.db.get_settings(interaction.guild.id)
                            log_channel_id = settings.get('log_channel_id')
                            if log_channel_id:
                                log_channel = interaction.guild.get_channel(log_channel_id)
                                if isinstance(log_channel, discord.TextChannel):
                                    try:
                                        await log_channel.send(
                                            f"📦 {interaction.user.mention} выдал {user.mention} "
                                            f"**{item['item_name']} (ID: {item_id}) x{quantity}**"
                                        )
                                    except:
                                        pass
                            
                            await interaction.response.send_message(
                                f"✅ Пользователю {user.mention} выдано **{item['item_name']} (ID: {item_id}) x{quantity}**"
                            )
                        except ValueError:
                            await interaction.response.send_message("❌ Неверный формат! Используйте: ID:количество (например: 1:5)", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ Формат: ID:количество (например: 1:5)", ephemeral=True)
                
                elif action == "set_item_description":
                    if not value:
                        await interaction.response.send_message("❌ Укажите предмет в формате: ID:описание", ephemeral=True)
                        return
                    
                    # Парсинг предмета и описания
                    if ':' in value:
                        parts = value.split(':', 1)
                        try:
                            item_id = int(parts[0].strip())
                            description = parts[1].strip() if len(parts) > 1 else None
                            
                            # Получить предмет по ID
                            item = await self.db.get_item_by_id(item_id)
                            if not item or item['guild_id'] != interaction.guild.id:
                                await interaction.response.send_message(f"❌ Предмет с ID **{item_id}** не существует на этом сервере!", ephemeral=True)
                                return
                            
                            # Обновить описание
                            await self.db.update_item_description(item_id, description)
                            
                            desc_text = f"Описание установлено: {description}" if description else "Описание удалено"
                            await interaction.response.send_message(
                                f"✅ Предмет **{item['item_name']}** (ID: {item_id}): {desc_text}"
                            )
                        except ValueError:
                            await interaction.response.send_message("❌ Неверный формат! Используйте: ID:описание (например: 1:Мощный меч)", ephemeral=True)
                    else:
                        await interaction.response.send_message("❌ Формат: ID:описание (например: 1:Мощный меч)", ephemeral=True)
                
                elif action == "backup":
                    backup_data = await self.db.backup_database()
                    file = discord.File(
                        filename="backup.json",
                        fp=backup_data
                    )
                    await interaction.response.send_message("✅ Резервная копия создана", file=file, ephemeral=True)
                
                elif action == "restore":
                    # Для восстановления нужно использовать отдельную команду с файлом
                    # Здесь просто сообщение
                    await interaction.response.send_message(
                        "Для восстановления используйте команду с прикреплённым файлом backup.json. "
                        "Или используйте прямой доступ к базе данных.", 
                        ephemeral=True
                    )
                
            except ValueError:
                await interaction.response.send_message("Неверное значение", ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(f"Ошибка: {e}", ephemeral=True)
                print(f"Ошибка в команде admin: {e}")
