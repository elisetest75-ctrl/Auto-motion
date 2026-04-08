# Viral Video Pipeline

CLI-проект для сборки артефактов вертикальных коротких видео по job-папкам.

## Быстрый старт

1. Установить зависимости:

```bash
pip install -e .
```

2. Установить переменные окружения:

```bash
set GEMINI_API_KEY=...
set GEMINI_MODEL=gemini-2.5-pro
```

3. Создать job:

```bash
python -m app create-job --post input/post.txt
```

4. Запустить первый шаг:

```bash
python -m app run-step script
```

5. После ручной озвучки положить `voice.mp3` в job-папку и продолжить:

```bash
python -m app run-all-until-wait
```

