# Примеры использования команд

## Пользовательские команды

### Просмотр своего рейтинга
```
/rating
```
Показывает ваш текущий рейтинг, место в топе и количество сообщений.

### Просмотр топа
```
/top
```
Отправляет топ-10 пользователей в личные сообщения.

### Просмотр профиля
```
/profile @username
```
Показывает рейтинг, место в топе и статистику указанного пользователя.

### Передача рейтинга
```
/give @username 50
```
Передаёт 50 SR указанному пользователю (если у вас достаточно рейтинга).

**Для администраторов:** можно передавать любой рейтинг без ограничений.

## Административные команды

### Включение/выключение системы
```
/admin enable_rating
/admin disable_rating
```

### Настройка наград
```
/admin set_hourly_reward value:15
/admin set_message_reward value:2
/admin set_messages_for_reward value:5
```

### Управление рейтингом пользователей
```
/admin set_rating user:@username value:1000
/admin add_rating user:@username value:500
/admin remove_rating user:@username value:200
/admin reset_rating user:@username
```

### Настройка ролей
```
/admin set_role_1st role:@SocialKing
/admin set_role_2nd role:@Elite
/admin set_role_3rd role:@Moderator
```

### Настройка каналов
```
/admin set_top_channel channel:#social-top
/admin set_log_channel channel:#social-log
```

### Антиспам
```
/admin enable_antispam
/admin disable_antispam
```

### Налог на передачи
```
/admin set_transfer_tax value:5
```
Устанавливает налог 5% на все передачи рейтинга.

### Резервное копирование
```
/admin backup
```
Создаёт резервную копию базы данных и отправляет файл в личные сообщения.

## Примеры сценариев

### Настройка нового сервера

1. Пригласите бота на сервер с правами администратора
2. Бот автоматически создаст каналы и роли
3. Настройте каналы и роли при необходимости:
   ```
   /admin set_top_channel channel:#ваш-канал-топа
   /admin set_log_channel channel:#ваш-канал-логов
   ```
4. Система готова к работе!

### Настройка кастомных ролей

1. Создайте роли вручную на сервере
2. Настройте их через команды:
   ```
   /admin set_role_1st role:@ВашаРоль1
   /admin set_role_2nd role:@ВашаРоль2
   /admin set_role_3rd role:@ВашаРоль3
   ```
3. Убедитесь, что роль бота выше этих ролей

### Настройка экономики

Для более активного сервера:
```
/admin set_hourly_reward value:20
/admin set_message_reward value:2
/admin set_messages_for_reward value:5
```

Для более спокойного сервера:
```
/admin set_hourly_reward value:5
/admin set_message_reward value:1
/admin set_messages_for_reward value:20
```

### Включение налога на передачи

Для создания экономики с налогом:
```
/admin set_transfer_tax value:10
```
Теперь при передаче 100 SR получатель получит только 90 SR, 10 SR "сгорит".
