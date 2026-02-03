"""
Модуль управления ролями
"""
from typing import List, Optional, Dict
import discord
import asyncio
import sys
from database import Database

# Функция для принудительного вывода логов
def log_print(*args, **kwargs):
    print(*args, **kwargs)
    sys.stdout.flush()


class RoleManager:
    def __init__(self, db: Database):
        self.db = db

    async def update_rank_roles(self, guild: discord.Guild, top_users: List[Dict], 
                               log_channel: Optional[discord.TextChannel] = None):
        """Обновить роли для топ-3 пользователей"""
        log_print(f"\n🔄 Начало обновления ролей для сервера {guild.name} (ID: {guild.id})")
        log_print(f"   Получено пользователей в топе: {len(top_users)}")
        
        if len(top_users) == 0:
            log_print("⚠️ Топ пользователей пуст! Роли не будут выданы.")
            return
        
        # Вывести информацию о топ-3
        for i, user_data in enumerate(top_users[:3], 1):
            user_id = user_data.get('user_id')
            rating = user_data.get('social_rating', 0)
            log_print(f"   Топ-{i}: user_id={user_id}, рейтинг={rating}")
        
        # Фиксированные ID ролей для топ-3
        ROLE_1ST_ID = 1464004965537288234
        ROLE_2ND_ID = 1464004966824935538
        ROLE_3RD_ID = 1464004969228271767
        
        # Получить роли
        log_print("   Получение ролей...")
        role_1st = guild.get_role(ROLE_1ST_ID)
        log_print(f"   Роль 1: {role_1st.name if role_1st else 'НЕ НАЙДЕНА'}")
        role_2nd = guild.get_role(ROLE_2ND_ID)
        log_print(f"   Роль 2: {role_2nd.name if role_2nd else 'НЕ НАЙДЕНА'}")
        role_3rd = guild.get_role(ROLE_3RD_ID)
        log_print(f"   Роль 3: {role_3rd.name if role_3rd else 'НЕ НАЙДЕНА'}")
        
        # Проверка наличия ролей
        if not role_1st:
            log_print(f"⚠️ Роль для топ-1 (ID: {ROLE_1ST_ID}) не найдена на сервере {guild.name}")
        if not role_2nd:
            log_print(f"⚠️ Роль для топ-2 (ID: {ROLE_2ND_ID}) не найдена на сервере {guild.name}")
        if not role_3rd:
            log_print(f"⚠️ Роль для топ-3 (ID: {ROLE_3RD_ID}) не найдена на сервере {guild.name}")
        
        # Сохранить ID в настройках для использования в других методах
        settings = await self.db.get_settings(guild.id)
        if settings.get('role_1st_id') != ROLE_1ST_ID:
            await self.db.update_setting(guild.id, 'role_1st_id', ROLE_1ST_ID)
        if settings.get('role_2nd_id') != ROLE_2ND_ID:
            await self.db.update_setting(guild.id, 'role_2nd_id', ROLE_2ND_ID)
        if settings.get('role_3rd_id') != ROLE_3RD_ID:
            await self.db.update_setting(guild.id, 'role_3rd_id', ROLE_3RD_ID)
        
        # Определить, кто должен иметь роли
        top_1_user_id = top_users[0]['user_id'] if len(top_users) > 0 else None
        top_2_user_id = top_users[1]['user_id'] if len(top_users) > 1 else None
        top_3_user_id = top_users[2]['user_id'] if len(top_users) > 2 else None
        
        log_print(f"🔍 Топ-3 пользователей: 1={top_1_user_id}, 2={top_2_user_id}, 3={top_3_user_id}")
        
        # Удалить роли у пользователей, которые выпали из топ-3
        log_print("   Удаление ролей у выбывших из топ-3...")
        try:
            if role_1st:
                for m in role_1st.members:
                    if m.id != top_1_user_id:
                        log_print(f"   Снятие роли 1 у {m} (ID: {m.id})")
                        await self._remove_rank_role(m, role_1st, log_channel)
            if role_2nd:
                for m in role_2nd.members:
                    if m.id != top_2_user_id:
                        log_print(f"   Снятие роли 2 у {m} (ID: {m.id})")
                        await self._remove_rank_role(m, role_2nd, log_channel)
            if role_3rd:
                for m in role_3rd.members:
                    if m.id != top_3_user_id:
                        log_print(f"   Снятие роли 3 у {m} (ID: {m.id})")
                        await self._remove_rank_role(m, role_3rd, log_channel)
        except Exception as e:
            log_print(f"   ⚠️ Ошибка при снятии ролей: {e}")
            import traceback
            traceback.print_exc()
        
        log_print("   Начало выдачи ролей топ-3...")
        
        # Выдать роли топ-3
        log_print(f"   Начало цикла выдачи ролей для {min(3, len(top_users))} пользователей...")
        for i, user_data in enumerate(top_users[:3], 1):
            log_print(f"\n{'='*60}")
            log_print(f"   [ЦИКЛ {i}] Обработка места {i}...")
            log_print(f"{'='*60}")
            
            try:
                log_print(f"   [ЦИКЛ {i}] Шаг 1: Извлечение данных пользователя...")
                user_id = user_data['user_id']
                rating = user_data.get('social_rating', 0)
                log_print(f"   [ЦИКЛ {i}] Шаг 1 ✓: user_id={user_id}, рейтинг={rating}")
                
                # Попробовать получить участника из кэша
                log_print(f"   [ЦИКЛ {i}] Шаг 2: Получение участника из кэша (guild.get_member)...")
                member = guild.get_member(user_id)
                log_print(f"   [ЦИКЛ {i}] Шаг 2 ✓: member={member}")
                
                # Если не найден в кэше, попробовать загрузить
                if not member:
                    log_print(f"   [ЦИКЛ {i}] Шаг 3: Участник не найден в кэше, загрузка через fetch_member...")
                    try:
                        member = await guild.fetch_member(user_id)
                        log_print(f"   [ЦИКЛ {i}] Шаг 3 ✓: Пользователь загружен через fetch_member")
                    except discord.NotFound:
                        log_print(f"   [ЦИКЛ {i}] ⚠️ Пользователь с ID {user_id} не найден на сервере")
                        continue
                    except discord.HTTPException as e:
                        log_print(f"   [ЦИКЛ {i}] ⚠️ Ошибка при загрузке пользователя: {e}")
                        continue
                else:
                    log_print(f"   [ЦИКЛ {i}] Шаг 3 пропущен: Участник найден в кэше")
                
                log_print(f"   [ЦИКЛ {i}] Шаг 4: Определение роли для места {i}...")
                role = None
                if i == 1 and role_1st:
                    role = role_1st
                    log_print(f"   [ЦИКЛ {i}] Шаг 4 ✓: Роль 1 выбрана")
                elif i == 2 and role_2nd:
                    role = role_2nd
                    log_print(f"   [ЦИКЛ {i}] Шаг 4 ✓: Роль 2 выбрана")
                elif i == 3 and role_3rd:
                    role = role_3rd
                    log_print(f"   [ЦИКЛ {i}] Шаг 4 ✓: Роль 3 выбрана")
                else:
                    log_print(f"   [ЦИКЛ {i}] Шаг 4 ✗: Роль не определена")
                
                if not role:
                    log_print(f"   [ЦИКЛ {i}] ⚠️ Роль для места {i} не найдена, пропуск")
                    continue
                
                log_print(f"   [ЦИКЛ {i}] Шаг 5: Проверка наличия целевой роли...")
                try:
                    # Используем прямое сравнение без преобразования в список
                    role_exists = role in member.roles
                    log_print(f"   [ЦИКЛ {i}] Шаг 5 ✓: Роль {'уже есть' if role_exists else 'отсутствует'}")
                except Exception as e:
                    log_print(f"   [ЦИКЛ {i}] ⚠️ Ошибка при проверке роли: {e}")
                    continue
                
                if role_exists:
                    log_print(f"   [ЦИКЛ {i}] ℹ️ Пользователь уже имеет роль {role.name}, пропуск")
                else:
                    log_print(f"   [ЦИКЛ {i}] Шаг 6: Проверка позиций ролей...")
                    bot_member = guild.me
                    if bot_member and bot_member.top_role:
                        log_print(f"   [ЦИКЛ {i}] Позиция роли бота: {bot_member.top_role.position}, позиция целевой роли: {role.position}")
                        if bot_member.top_role.position <= role.position:
                            log_print(f"   [ЦИКЛ {i}] ⚠️ ВНИМАНИЕ: Роль бота не выше целевой роли!")
                    log_print(f"   [ЦИКЛ {i}] Шаг 6 ✓")
                    
                    log_print(f"   [ЦИКЛ {i}] Шаг 7: Проверка прав бота (manage_roles)...")
                    has_permission = guild.me.guild_permissions.manage_roles
                    log_print(f"   [ЦИКЛ {i}] Шаг 7 ✓: Право manage_roles = {has_permission}")
                    
                    if not has_permission:
                        log_print(f"   [ЦИКЛ {i}] ❌ У бота нет права 'Управление ролями'!")
                        continue
                    
                    log_print(f"   [ЦИКЛ {i}] Шаг 8: Вызов _add_rank_role с таймаутом 10 сек...")
                    try:
                        await asyncio.wait_for(
                            self._add_rank_role(member, role, log_channel),
                            timeout=10.0
                        )
                        log_print(f"   [ЦИКЛ {i}] Шаг 8 ✓: _add_rank_role завершён успешно")
                    except asyncio.TimeoutError:
                        log_print(f"   [ЦИКЛ {i}] ❌ ТАЙМАУТ: Выдача роли заняла более 10 секунд!")
                    except Exception as e:
                        log_print(f"   [ЦИКЛ {i}] ❌ ИСКЛЮЧЕНИЕ в _add_rank_role: {e}")
                        import traceback
                        traceback.print_exc()
                
                log_print(f"   [ЦИКЛ {i}] ✅ Обработка места {i} ЗАВЕРШЕНА!")
                
            except Exception as e:
                log_print(f"   [ЦИКЛ {i}] ❌ КРИТИЧЕСКАЯ ОШИБКА в цикле: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        log_print("   Выдача ролей завершена!")
        # ВРЕМЕННО отключено обновление позиций личных ролей для диагностики
        # await self._ensure_personal_roles(guild, top_users)
        log_print("   Обновление ролей полностью завершено!")

    async def _add_rank_role(self, member: discord.Member, role: discord.Role, 
                            log_channel: Optional[discord.TextChannel] = None):
        """Выдать ранговую роль"""
        log_print(f"      [_add_rank_role] Начало выдачи роли {role.name} пользователю {member}")
        log_print(f"      [_add_rank_role] Роль ID: {role.id}, Пользователь ID: {member.id}")
        
        try:
            log_print(f"      [_add_rank_role] Вызов member.add_roles()...")
            await member.add_roles(role, reason="Топ рейтинга")
            log_print(f"      [_add_rank_role] ✅ member.add_roles() завершён успешно")
            log_print(f"✅ Роль {role.name} успешно выдана пользователю {member} (ID: {member.id})")
            
            if log_channel:
                try:
                    log_print(f"      [_add_rank_role] Отправка сообщения в канал логов...")
                    await log_channel.send(f"👑 {member.mention} получил роль {role.mention}!")
                    log_print(f"      [_add_rank_role] Сообщение отправлено")
                except Exception as e:
                    log_print(f"⚠️ Не удалось отправить сообщение в канал логов: {e}")
        except discord.Forbidden as e:
            log_print(f"❌ Недостаточно прав для выдачи роли {role.name} пользователю {member}: {e}")
            log_print(f"   Проверьте, что роль бота выше роли {role.name} и у бота есть право 'Управление ролями'")
            raise
        except discord.HTTPException as e:
            log_print(f"❌ HTTP ошибка при выдаче роли {role.name} пользователю {member}: {e}")
            raise
        except Exception as e:
            log_print(f"❌ Неожиданная ошибка при выдаче роли {role.name} пользователю {member}: {e}")
            import traceback
            traceback.print_exc()
            raise

    async def _remove_rank_role(self, member: discord.Member, role: discord.Role, 
                               log_channel: Optional[discord.TextChannel] = None):
        """Снять ранговую роль"""
        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Выбыл из топ-3")
                if log_channel:
                    await log_channel.send(f"📉 {member.mention} потерял роль {role.mention}")
                log_print(f"   Роль {role.name} снята у пользователя {member} (ID: {member.id})")
        except discord.Forbidden:
            log_print(f"   Недостаточно прав для снятия роли {role.name} у пользователя {member}")
        except Exception as e:
            log_print(f"   Ошибка при снятии роли: {e}")

    async def _ensure_personal_roles(self, guild: discord.Guild, top_users: List[Dict]):
        """Убедиться, что личные роли пользователей сохранены и правильно позиционированы"""
        print("   Начало обновления личных ролей...")
        # Обновить позиции личных ролей в зависимости от рейтинга
        print("   Вызов _update_personal_role_positions...")
        try:
            await self._update_personal_role_positions(guild, top_users)
            print("   _update_personal_role_positions завершён")
        except Exception as e:
            print(f"   ❌ ОШИБКА в _update_personal_role_positions: {e}")
            import traceback
            traceback.print_exc()
            # Продолжить выполнение, даже если обновление позиций не удалось
        
        # Убедиться, что личные роли выданы
        for user_data in top_users:
            user_id = user_data['user_id']
            personal_role_id = user_data.get('personal_role_id')
            
            if not personal_role_id:
                # Попробовать определить личную роль
                member = guild.get_member(user_id)
                if member:
                    personal_role = await self._detect_personal_role(member)
                    if personal_role:
                        await self.db.update_personal_role(user_id, guild.id, personal_role.id)
                        personal_role_id = personal_role.id
            
            if not personal_role_id:
                continue
            
            member = guild.get_member(user_id)
            if not member:
                continue
            
            personal_role = guild.get_role(personal_role_id)
            if personal_role and personal_role not in member.roles:
                try:
                    await member.add_roles(personal_role, reason="Восстановление личной роли")
                except:
                    pass

    async def _detect_personal_role(self, member: discord.Member) -> Optional[discord.Role]:
        """Определить личную роль пользователя (самая высокая неслужебная роль)"""
        if not member.roles:
            return None
        
        # Исключить @everyone и роли бота
        roles = [r for r in member.roles if r != member.guild.default_role]
        
        # Исключить служебные роли
        bot_roles = [r for r in roles if r.managed or r.name.startswith("Bot")]
        user_roles = [r for r in roles if r not in bot_roles]
        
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

    async def _update_personal_role_positions(self, guild: discord.Guild, top_users: List[Dict]):
        """Обновить позиции личных ролей пользователей в зависимости от рейтинга"""
        print("      Получение настроек...")
        # Получить настройки для исключения ранговых ролей
        settings = await self.db.get_settings(guild.id)
        rank_role_ids = [
            settings.get('role_1st_id'),
            settings.get('role_2nd_id'),
            settings.get('role_3rd_id')
        ]
        rank_role_ids = [rid for rid in rank_role_ids if rid]
        print(f"      Ранговые роли для исключения: {rank_role_ids}")
        
        # Найти позицию роли бота (личные роли должны быть ниже роли бота)
        bot_member = guild.me
        if not bot_member:
            print("      Бот не найден на сервере, пропуск обновления позиций")
            return
        
        bot_role_position = bot_member.top_role.position if bot_member.top_role else 0
        print(f"      Позиция роли бота: {bot_role_position}")
        
        # Получить ВСЕХ пользователей с рейтингом, отсортированных по рейтингу
        print("      Запрос к БД для получения всех пользователей...")
        try:
            async with self.db.conn.execute("""
                SELECT * FROM users 
                WHERE guild_id = ? AND personal_role_id IS NOT NULL
                ORDER BY social_rating DESC
            """, (guild.id,)) as cursor:
                all_users_data = await cursor.fetchall()
                all_users_list = [dict(row) for row in all_users_data]
            print(f"      Получено пользователей с личными ролями: {len(all_users_list)}")
        except Exception as e:
            print(f"      ❌ Ошибка при запросе к БД: {e}")
            import traceback
            traceback.print_exc()
            return
        
        # Собрать личные роли всех пользователей
        print("      Сбор личных ролей пользователей...")
        personal_roles_to_update = []
        for user_data in all_users_list:
            user_id = user_data['user_id']
            personal_role_id = user_data.get('personal_role_id')
            
            if not personal_role_id:
                continue
            
            member = guild.get_member(user_id)
            if not member:
                continue
            
            personal_role = guild.get_role(personal_role_id)
            if not personal_role:
                continue
            
            # Пропустить ранговые роли
            if personal_role.id in rank_role_ids:
                continue
            
            # Пропустить роль, если она выше роли бота (не можем её переместить)
            if personal_role.position >= bot_role_position:
                continue
            
            personal_roles_to_update.append({
                'role': personal_role,
                'rating': user_data['social_rating'],
                'user_id': user_id
            })
        
        print(f"      Найдено личных ролей для обновления: {len(personal_roles_to_update)}")
        if not personal_roles_to_update:
            print("      Нет ролей для обновления, выход")
            return
        
        # Отсортировать по рейтингу (от большего к меньшему)
        print("      Сортировка ролей по рейтингу...")
        personal_roles_to_update.sort(key=lambda x: x['rating'], reverse=True)
        
        # Получить все роли сервера, отсортированные по позиции
        print("      Получение всех ролей сервера...")
        all_roles = sorted(guild.roles, key=lambda r: r.position, reverse=True)
        print(f"      Всего ролей на сервере: {len(all_roles)}")
        
        # Найти позицию для начала (чуть ниже роли бота)
        start_position = max(1, bot_role_position - 1)
        print(f"      Начальная позиция для размещения: {start_position}")
        
        # Создать словарь для отслеживания занятых позиций
        # Исключаем ранговые роли и личные роли, которые мы обновляем
        print("      Создание словаря занятых позиций...")
        personal_role_ids = {r['role'].id for r in personal_roles_to_update}
        occupied_by_other_roles = {
            r.position: r.id 
            for r in all_roles 
            if r.id not in rank_role_ids and r.id not in personal_role_ids
        }
        print(f"      Занятых позиций другими ролями: {len(occupied_by_other_roles)}")
        
        # Обновить позиции ролей
        print(f"      Начало обновления позиций {len(personal_roles_to_update)} ролей...")
        for i, role_data in enumerate(personal_roles_to_update):
            role = role_data['role']
            print(f"      Обновление роли {i+1}/{len(personal_roles_to_update)}: {role.name} (пользователь {role_data['user_id']}, рейтинг {role_data['rating']})")
            # Вычисляем желаемую позицию: чем выше рейтинг, тем выше позиция
            desired_position = start_position - i
            
            # Убедиться, что позиция не отрицательная
            if desired_position < 1:
                desired_position = 1
            
            # Найти свободную позицию, если желаемая занята
            new_position = desired_position
            while new_position in occupied_by_other_roles and new_position > 1:
                new_position -= 1
            
            # Если позиция изменилась, обновить
            if role.position != new_position:
                print(f"         Перемещение роли с позиции {role.position} на {new_position}...")
                try:
                    await role.edit(position=new_position, reason=f"Обновление позиции по рейтингу (SR: {role_data['rating']})")
                    print(f"         ✅ Роль {role.name} перемещена на позицию {new_position}")
                except discord.Forbidden:
                    print(f"         ❌ Недостаточно прав для изменения позиции роли {role.name}")
                except discord.HTTPException as e:
                    print(f"         ❌ HTTP ошибка при изменении позиции роли {role.name}: {e}")
                except Exception as e:
                    print(f"         ❌ Неожиданная ошибка при изменении позиции роли {role.name}: {e}")
            else:
                print(f"         ℹ️ Роль {role.name} уже на правильной позиции {role.position}")
        
        print("      Обновление позиций ролей завершено")

    async def create_default_roles(self, guild: discord.Guild) -> Dict[str, discord.Role]:
        """Создать роли по умолчанию, если их нет"""
        settings = await self.db.get_settings(guild.id)
        roles = {}
        
        # Роль для 1 места (администратор)
        if not settings.get('role_1st_id'):
            role_1st = await guild.create_role(
                name="Social King",
                permissions=discord.Permissions(administrator=True),
                reason="Роль для лидера рейтинга"
            )
            await self.db.update_setting(guild.id, 'role_1st_id', role_1st.id)
            roles['1st'] = role_1st
        else:
            roles['1st'] = guild.get_role(settings['role_1st_id'])
        
        # Роль для 2 места (расширенные права)
        if not settings.get('role_2nd_id'):
            role_2nd = await guild.create_role(
                name="Elite",
                permissions=discord.Permissions(
                    manage_messages=True,
                    manage_channels=True,
                    kick_members=True,
                    ban_members=True,
                    moderate_members=True
                ),
                reason="Роль для второго места"
            )
            await self.db.update_setting(guild.id, 'role_2nd_id', role_2nd.id)
            roles['2nd'] = role_2nd
        else:
            roles['2nd'] = guild.get_role(settings['role_2nd_id'])
        
        # Роль для 3 места (модератор)
        if not settings.get('role_3rd_id'):
            role_3rd = await guild.create_role(
                name="Moderator",
                permissions=discord.Permissions(
                    manage_messages=True,
                    moderate_members=True
                ),
                reason="Роль для третьего места"
            )
            await self.db.update_setting(guild.id, 'role_3rd_id', role_3rd.id)
            roles['3rd'] = role_3rd
        else:
            roles['3rd'] = guild.get_role(settings['role_3rd_id'])
        
        return roles
