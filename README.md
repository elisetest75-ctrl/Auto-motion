# Viral Video Pipeline

Python CLI-проект для сборки артефактов вертикальных коротких видео по job-папкам.

Pipeline сейчас покрывает:
- генерацию текста озвучки через Gemini
- разметку word-level таймингов по `voice.mp3`
- генерацию `scene_plan.json` и HTML-сцен
- сборку standalone preview для любой сцены

## Структура

- `app/` — код CLI и pipeline
- `prompts/` — исходные `prompt_1.txt` и `prompt_2.txt`
- `design_kit/` — исходный дизайн-кит из CSS/HTML
- `Fonts/` — шрифты проекта
- `templates/` — текстуры и изображения из дизайн-кита
- `jobs/<job_id>/` — все артефакты конкретной задачи

## Быстрый старт

1. Установить зависимости:

```bash
pip install -e .[dev]
```

2. Заполнить `.env`:

```env
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-2.5-pro
GEMINI_TIMINGS_MODEL=gemini-2.5-flash
GEMINI_SCENES_MODEL=gemini-2.5-flash
```

Если нужен прокси:

```env
HTTP_PROXY=http://user:pass@host:port
HTTPS_PROXY=http://user:pass@host:port
```

3. Создать job из Telegram-поста:

```bash
python -m app create-job --post input/post.txt
```

4. Запустить первый шаг:

```bash
python -m app run-step script --job <job_id>
```

5. После ручной озвучки положить `voice.mp3` в `jobs/<job_id>/voice.mp3` и продолжить:

```bash
python -m app run-all-until-wait --job <job_id>
```

## Полезные команды

Запуск отдельного шага:

```bash
python -m app run-step script --job <job_id>
python -m app run-step timings --job <job_id>
python -m app run-step scenes --job <job_id>
```

Продолжение job:

```bash
python -m app resume --job <job_id>
```

Сборка standalone preview одной сцены:

```bash
python -m app render-scene-preview scene-19 --job <job_id>
```

## Что лежит в job-папке

Основные артефакты:
- `post.txt`
- `voiceover_script.txt`
- `voiceover_script_numbered.txt`
- `scene_mapping_draft.json`
- `voice.mp3`
- `word_timings.json`
- `scene_catalog.json`
- `scene_plan.json`
- `scenes/*.html`
- `scenes/index.json`
- `logs/gemini_step_*.json`

Дополнительно могут лежать отдельные review/preview-файлы вида:
- `scene-19_preview.html`
- `scene-04_by_order_preview.html`

## Текущее состояние

Проект уже умеет:
- работать по job-папкам без потери истории
- сохранять сырые ответы Gemini по шагам
- строить каталог сцен из исходного дизайн-кита
- генерировать HTML-сцены по `scene_plan`
- собирать preview-файлы для ручной проверки сцен по порядку

Из известных ограничений:
- ElevenLabs пока вне pipeline, `voice.mp3` добавляется вручную
- в текущем `scene_plan` одной из job есть дубли `scene_id`, поэтому для ручной проверки создавались `*_by_order_preview.html`
- некоторые шаблоны дизайн-кита ожидают реальные картинки вместо placeholder-блоков

## Тесты

```bash
python -m pytest -q
```
