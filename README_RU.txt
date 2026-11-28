# BLUE FLAME WOLF — Telegram Stars bot

## Что делает бот
1. `/start` показывает исходную картинку подарка (без редактирования).
2. Под картинкой есть кнопка оплаты за 500 Telegram Stars (XTR).
3. После подтверждённой оплаты бот отправляет видео `assets/blue_flame_wolf_gift.mp4`.
4. Поддерживаются команды `/start`, `/gift`, `/buy`, `/help`, `/terms`, `/support`.

## Файлы
- `bot.py` — код бота.
- `assets/preview_blue_flame_wolf.jpg` — главная картинка до оплаты.
- `assets/blue_flame_wolf_gift.mp4` — видео, которое отправляется после оплаты.
- `assets/alternate_wolf_image.jpg` и `assets/alternate_wolf_video.mp4` — дополнительные исходные материалы, сохранённые в архиве.

## Важно
Этот проект отправляет цифровое видео после оплаты Telegram Stars. Он сам по себе не выпускает официальный Telegram collectible gift или NFT.

## Запуск локально
Требуется Python 3.10+.
```bash
pip install -r requirements.txt
```
Задайте переменную окружения `BOT_TOKEN` (токен вводится только в настройках хостинга или в локальном окружении, не публикуйте его в GitHub), затем:
```bash
python bot.py
```

## Размещение на Render
Создайте Background Worker из этого GitHub-репозитория. Render может прочитать `render.yaml`.
Добавьте секретную переменную окружения:
- `BOT_TOKEN` = новый токен от @BotFather
Параметр `SUPPORT_USERNAME` уже задан как `@Princesaagent`.

Не вставляйте токен в переписку и не загружайте его в репозиторий. Перед запуском проверьте актуальные тарифы Render.
Сначала протестируйте покупку и доставку подарка.
