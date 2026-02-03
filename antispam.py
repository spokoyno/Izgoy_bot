"""
Модуль защиты от спама
"""
from typing import Dict, Optional
from datetime import datetime, timedelta
import config


class AntiSpam:
    def __init__(self):
        self.user_last_message: Dict[int, datetime] = {}
        self.cooldown = config.ANTISPAM_COOLDOWN

    def can_send_message(self, user_id: int) -> bool:
        """Проверить, может ли пользователь отправить сообщение"""
        now = datetime.now()
        
        if user_id not in self.user_last_message:
            self.user_last_message[user_id] = now
            return True
        
        last_message = self.user_last_message[user_id]
        time_diff = (now - last_message).total_seconds()
        
        if time_diff >= self.cooldown:
            self.user_last_message[user_id] = now
            return True
        
        return False

    def is_valid_message(self, content: str) -> bool:
        """Проверить, является ли сообщение валидным"""
        if len(content.strip()) < config.MIN_MESSAGE_LENGTH:
            return False
        return True
