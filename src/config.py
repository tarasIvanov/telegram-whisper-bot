"""Модуль конфігурації для завантаження змінних оточення."""
import os
from dotenv import load_dotenv

# Завантаження змінних оточення з .env файлу
load_dotenv()

# Telegram Bot Token
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не встановлено в .env файлі!")

# Whisper Model Size (deepdml/faster-whisper-large-v3-turbo-ct2)
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "deepdml/faster-whisper-large-v3-turbo-ct2")

# Compute type for faster-whisper (int8 for CPU, float16 for GPU)
COMPUTE_TYPE = os.getenv("COMPUTE_TYPE", "int8")

# Шлях до папки для завантажених файлів
DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "downloads")
os.makedirs(DOWNLOADS_DIR, exist_ok=True)

# Шлях до кешу моделей HuggingFace
HF_CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
os.makedirs(HF_CACHE_DIR, exist_ok=True)

