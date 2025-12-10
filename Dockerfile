FROM python:3.11-slim

# Встановлення системних залежностей
RUN apt-get update && apt-get install -y \
    ffmpeg \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Створення робочої директорії
WORKDIR /app

# Копіювання файлу залежностей
COPY requirements.txt .

# Встановлення Python залежностей
RUN pip install --no-cache-dir -r requirements.txt

# Копіювання коду додатку
COPY src/ ./src/

# Створення директорій для кешу моделей
RUN mkdir -p /root/.cache/huggingface && \
    mkdir -p downloads

# Запуск бота
CMD ["python", "src/main.py"]

