"""Обробники команд та медіа для Telegram бота."""
import os
import logging
from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command

from config import DOWNLOADS_DIR
from whisper_service import WhisperService

logger = logging.getLogger(__name__)

# Створення роутера для обробників
router = Router()

# Ініціалізація Whisper сервісу
whisper_service = WhisperService()


@router.message(Command("start"))
async def cmd_start(message: Message):
    """Обробник команди /start."""
    welcome_text = (
        "👋 Вітаю! Я бот для транскрипції аудіо та відео.\n\n"
        "📝 Просто надішліть мені:\n"
        "• 🎤 Голосове повідомлення\n"
        "• 🎵 Аудіо файл\n"
        "• 🎬 Відео файл\n"
        "• ⭕ Відео-кружечок\n\n"
    )
    await message.answer(welcome_text)


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Обробник команди /help."""
    help_text = (
        "📖 Довідка:\n\n"
        "Надішліть мені будь-який аудіо або відео файл, і я перетворю його в текст.\n\n"
        "Підтримувані формати:\n"
        "• Голосові повідомлення (.ogg)\n"
        "• Аудіо файли (mp3, wav, m4a та інші)\n"
        "• Відео файли (mp4, avi, mov та інші)\n"
        "• Відео-кружечки\n\n"
        "Команди:\n"
        "/start - Початок роботи\n"
        "/help - Ця довідка"
    )
    await message.answer(help_text)


def get_language_name(lang_code: str) -> str:
    """Отримати назву мови за кодом."""
    language_names = {
        "uk": "🇺🇦 Українська",
        "en": "🇬🇧 Англійська",
        "ru": "російська",
        "pl": "🇵🇱 Польська",
        "de": "🇩🇪 Німецька",
        "fr": "🇫🇷 Французька",
        "es": "🇪🇸 Іспанська",
        "it": "🇮🇹 Італійська",
        "pt": "🇵🇹 Португальська",
        "tr": "🇹🇷 Турецька",
    }
    return language_names.get(lang_code, f"🌐 {lang_code.upper()}")


async def safe_delete_message(message_to_delete):
    """Безпечно видалити повідомлення, ігноруючи помилки."""
    if message_to_delete:
        try:
            await message_to_delete.delete()
        except Exception:
            pass


def safe_remove_file(file_path: str) -> None:
    """Безпечно видалити файл, ігноруючи помилки."""
    try:
        os.remove(file_path)
        logger.info(f"Файл видалено: {file_path}")
    except Exception as e:
        logger.warning(f"Не вдалося видалити файл {file_path}: {e}")


async def download_media_file(bot, file_id: str, file_name: str, media_type: str) -> str:
    """
    Завантажити медіа файл з Telegram.
    
    Args:
        bot: Об'єкт бота
        file_id: ID файлу в Telegram
        file_name: Ім'я файлу для збереження
        media_type: Тип медіа (для логування)
        
    Returns:
        Шлях до завантаженого файлу
    """
    file_info = await bot.get_file(file_id)
    file_path = os.path.join(DOWNLOADS_DIR, file_name)
    await bot.download_file(file_info.file_path, file_path)
    logger.info(f"{media_type} завантажено: {file_path}")
    return file_path


async def _send_transcription_result(message: Message, transcription: str, detected_language: str):
    """
    Відправити результат транскрипції користувачу.
    
    Args:
        message: Об'єкт повідомлення
        transcription: Текст транскрипції
        detected_language: Код виявленої мови
    """
    if not transcription:
        await message.answer(
            "❌ Не вдалося отримати транскрипцію.\n\n"
            "Можливі причини:\n"
            "• Файл не містить розбірливий аудіо\n"
            "• Файл пошкоджений\n"
            "• Спробуйте інший файл"
        )
        return
    
    language_name = get_language_name(detected_language)
    header = (
        f"✅ Транскрипція успішна!\n"
        f"🌐 Розпізнана мова: {language_name}\n\n"
        f"📝 Текст:\n"
    )
    
    full_text = header + transcription
    
    if len(full_text) > 4000:
        await message.answer(header)
        chunks = [transcription[i:i+4000] 
                 for i in range(0, len(transcription), 4000)]
        for chunk in chunks:
            await message.answer(f"📝 {chunk}")
    else:
        await message.answer(full_text)


async def process_media_file(message: Message, file_path: str, file_id: str):
    """
    Загальна функція для обробки медіа файлів.
    
    Args:
        message: Об'єкт повідомлення
        file_path: Шлях до завантаженого файлу
        file_id: ID файлу в Telegram
    """
    status_msg = None
    
    try:
        status_msg = await message.answer("🔄 Обробка файлу... Це може зайняти деякий час.")
        logger.info(f"Початок транскрипції для файлу: {file_path}")
        
        result = await whisper_service.transcribe(file_path)
        logger.info(f"Транскрипція завершена, отримано результат")
        
        detected_language = result.get("language", "unknown")
        
        transcription = result.get("text", "").strip()
        
        safe_remove_file(file_path)
        await safe_delete_message(status_msg)
        
        await _send_transcription_result(message, transcription, detected_language)
            
    except Exception as e:
        logger.error(f"Помилка обробки файлу {file_id}: {e}", exc_info=True)
        await safe_delete_message(status_msg)
        await message.answer(
            f"❌ Помилка обробки файлу: {str(e)}\n\n"
            "Переконайтеся, що файл містить аудіо та спробуйте ще раз."
        )


@router.message(F.voice)
async def handle_voice(message: Message):
    """Обробник голосових повідомлень."""
    try:
        file_id = message.voice.file_id
        file_path = await download_media_file(
            message.bot, file_id, f"{file_id}.ogg", "Голосове повідомлення"
        )
        await process_media_file(message, file_path, file_id)
    except Exception as e:
        logger.error(f"Помилка обробки голосового повідомлення: {e}", exc_info=True)
        await message.answer("❌ Помилка обробки голосового повідомлення.")


@router.message(F.audio)
async def handle_audio(message: Message):
    """Обробник аудіо файлів."""
    try:
        file_id = message.audio.file_id
        file_name = message.audio.file_name or f"{file_id}.mp3"
        file_path = await download_media_file(
            message.bot, file_id, file_name, "Аудіо файл"
        )
        await process_media_file(message, file_path, file_id)
    except Exception as e:
        logger.error(f"Помилка обробки аудіо файлу: {e}", exc_info=True)
        await message.answer("❌ Помилка обробки аудіо файлу.")


@router.message(F.video)
async def handle_video(message: Message):
    """Обробник відео файлів."""
    try:
        file_id = message.video.file_id
        file_name = message.video.file_name or f"{file_id}.mp4"
        file_path = await download_media_file(
            message.bot, file_id, file_name, "Відео файл"
        )
        await process_media_file(message, file_path, file_id)
    except Exception as e:
        logger.error(f"Помилка обробки відео файлу: {e}", exc_info=True)
        await message.answer("❌ Помилка обробки відео файлу.")


@router.message(F.video_note)
async def handle_video_note(message: Message):
    """Обробник відео-кружечків."""
    try:
        file_id = message.video_note.file_id
        file_path = await download_media_file(
            message.bot, file_id, f"{file_id}.mp4", "Відео-кружечок"
        )
        await process_media_file(message, file_path, file_id)
    except Exception as e:
        logger.error(f"Помилка обробки відео-кружечка: {e}", exc_info=True)
        await message.answer("❌ Помилка обробки відео-кружечка.")


@router.message()
async def handle_other(message: Message):
    """Обробник інших типів повідомлень."""
    await message.answer(
        "❓ Я не розумію це повідомлення.\n\n"
        "Будь ласка, надішліть мені:\n"
        "• 🎤 Голосове повідомлення\n"
        "• 🎵 Аудіо файл\n"
        "• 🎬 Відео файл\n"
        "• ⭕ Відео-кружечок\n\n"
        "Або використайте /help для довідки."
    )

