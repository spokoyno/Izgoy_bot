"""
Модуль управления магазином
"""
from typing import List, Dict
import discord
from database import Database


class ShopManager:
    def __init__(self, db: Database):
        self.db = db

    async def update_shop_message(self, guild: discord.Guild):
        """Обновить сообщение с магазином"""
        settings = await self.db.get_settings(guild.id)
        shop_channel_id = settings.get('shop_channel_id')
        shop_message_id = settings.get('shop_message_id')
        
        if not shop_channel_id:
            return
        
        shop_channel = guild.get_channel(shop_channel_id)
        if not shop_channel or not isinstance(shop_channel, discord.TextChannel):
            return
        
        # Получить предметы из магазина
        shop_items = await self.db.get_shop_items(guild.id)
        
        embed = await self._create_shop_embed(shop_items)
        
        try:
            if shop_message_id:
                try:
                    message = await shop_channel.fetch_message(shop_message_id)
                    await message.edit(embed=embed)
                except discord.NotFound:
                    # Сообщение удалено, создать новое
                    message = await shop_channel.send(embed=embed)
                    await self.db.update_setting(guild.id, 'shop_message_id', message.id)
            else:
                # Создать новое сообщение
                message = await shop_channel.send(embed=embed)
                await self.db.update_setting(guild.id, 'shop_message_id', message.id)
        except discord.Forbidden:
            print(f"Нет прав для отправки сообщений в канал магазина {shop_channel.name}")
        except Exception as e:
            print(f"Ошибка при обновлении магазина: {e}")

    async def _create_shop_embed(self, shop_items: List[Dict]) -> discord.Embed:
        """Создать embed с магазином"""
        embed = discord.Embed(
            title="🛒 Магазин",
            color=discord.Color.blue(),
            timestamp=discord.utils.utcnow()
        )
        
        if not shop_items:
            embed.description = "В магазине пока нет предметов"
            return embed
        
        items_text = ""
        for shop_item in shop_items:
            desc = f" - {shop_item.get('description', '')}" if shop_item.get('description') else ""
            sr_text = f" | +{shop_item.get('sr_reward', 0)} SR при использовании" if shop_item.get('sr_reward', 0) > 0 else ""
            qty = shop_item.get('quantity')
            qty_text = f" | В наличии: {qty}" if qty is not None and qty > 0 else " | Нет в наличии"
            items_text += f"• **{shop_item['item_name']}** (ID: {shop_item['item_id']}) | 💰 {shop_item['price']} SR{qty_text}{desc}{sr_text}\n"
        
        embed.description = items_text
        embed.set_footer(text="Используйте /buy для покупки")
        
        return embed
