FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Установка системных зависимостей (для сборки C-расширений при необходимости)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Установка uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Копирование спецификации проекта и установка зависимостей
COPY pyproject.toml .
RUN uv pip install --system -e .

# Копирование исходного кода
COPY src/ /app/src/
COPY wsgi.py /app/wsgi.py

EXPOSE 5000

# По умолчанию запуск веб-сервера Gunicorn
CMD ["gunicorn", "wsgi:application", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "120"]
