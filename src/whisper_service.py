"""Сервіс для транскрипції аудіо та відео за допомогою Faster Whisper."""
from faster_whisper import WhisperModel
import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import logging
import threading

from config import WHISPER_MODEL_SIZE, COMPUTE_TYPE, HF_CACHE_DIR

logger = logging.getLogger(__name__)


class WhisperService:
    """Клас для роботи з Faster Whisper моделлю."""
    
    def __init__(self, model_size: str = None, compute_type: str = None):
        """
        Ініціалізація сервісу Whisper.
        
        Args:
            model_size: Розмір моделі Whisper (наприклад, Systran/faster-distil-whisper-large-v3)
            compute_type: Тип обчислень (int8 для CPU, float16 для GPU)
        """
        self.model_size = model_size or WHISPER_MODEL_SIZE
        self.compute_type = compute_type or COMPUTE_TYPE
        self.model = None
        self.executor = ThreadPoolExecutor(max_workers=1)
        self._loading = False
        self._lock = threading.Lock()
        self._async_lock = asyncio.Lock()
    
    async def _ensure_model_loaded(self):
        """Перевірка та завантаження моделі при потребі (lazy loading)."""
        if self.model is not None:
            return
        
        with self._lock:
            if self._loading:
                while True:
                    with self._lock:
                        if not self._loading or self.model is not None:
                            break
                    await asyncio.sleep(0.1)
                return
        
        async with self._async_lock:
            if self.model is not None:
                return
            
            with self._lock:
                if self._loading:
                    return
                self._loading = True
            
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    self.executor,
                    self._load_model_sync
                )
            finally:
                with self._lock:
                    self._loading = False
    
    def _load_model_sync(self):
        """Завантаження моделі Faster Whisper (синхронно, в окремому потоці)."""
        try:
            self.model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type=self.compute_type,
                download_root=HF_CACHE_DIR
            )
            logger.info(f"Модель Faster Whisper успішно завантажена: {self.model_size}")
        except Exception as e:
            logger.error(f"Помилка завантаження моделі Faster Whisper: {e}")
            raise
    
    async def transcribe(self, audio_path: str) -> dict:
        """
        Транскрипція аудіо файлу.
        
        Args:
            audio_path: Шлях до аудіо файлу
            
        Returns:
            Словник з текстом транскрипції та інформацією про мову
            {"text": str, "language": str}
        """
        await self._ensure_model_loaded()
        
        if not self.model:
            raise RuntimeError("Модель Whisper не завантажена")
        
        audio_file = Path(audio_path)
        if not audio_file.exists():
            raise FileNotFoundError(f"Файл не знайдено: {audio_path}")

        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor,
                self._transcribe_sync,
                str(audio_file)
            )
            
            logger.info(f"Транскрипція завершена. Мова: {result.get('language', 'unknown')}")
            return result
        except Exception as e:
            logger.error(f"Помилка в transcribe: {e}", exc_info=True)
            raise
    
    def _post_process_text(self, text: str) -> str:
        """
        Пост-обробка тексту для покращення якості.
        
        Args:
            text: Вихідний текст
            
        Returns:
            Оброблений текст
        """
        if not text:
            return text
        
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\s+([.,!?;:])', r'\1', text)
        text = re.sub(r'([.,!?;:])([^\s])', r'\1 \2', text)
        text = re.sub(r'([.,!?;:]){2,}', r'\1', text)
        text = re.sub(r'\.\s+([a-zа-яіїєґ])', lambda m: '. ' + m.group(1).upper(), text)
        text = re.sub(r'\.\s+([А-ЯІЇЄҐ])', lambda m: '. ' + m.group(1), text)
        
        if text and text[0].islower():
            text = text[0].upper() + text[1:]
        
        text = re.sub(r'-{2,}', '—', text)
        text = re.sub(r'\s*—\s*', ' — ', text)
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()
        
        return text
    
    def _transcribe_sync(self, audio_path: str) -> dict:
        """
        Синхронна транскрипція (виконується в окремому потоці).
        
        Args:
            audio_path: Шлях до аудіо файлу
            
        Returns:
            Словник з текстом транскрипції та інформацією про мову
            {"text": str, "language": str}
        """
        try:
            logger.info(f"Початок транскрипції файлу: {audio_path}")
            
            # Транскрипція з автовизначенням мови
            segments, info = self.model.transcribe(
                audio_path,
                language=None,
                task="transcribe",
                beam_size=1,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
                initial_prompt="Це транскрипція голосового повідомлення українською мовою. Текст може містити розмовну лексику, суржик та власні назви.",
            )
            
            detected_language = info.language
            
            # Збір тексту з сегментів
            logger.info("Збір тексту з сегментів...")
            text_parts = []
            segment_count = 0
            for segment in segments:
                text_parts.append(segment.text.strip())
                segment_count += 1
            
            logger.info(f"Оброблено сегментів: {segment_count}")
            raw_text = " ".join(text_parts).strip()
            processed_text = self._post_process_text(raw_text)
            
            logger.info(f"Транскрипція завершена. Довжина тексту: {len(processed_text)} символів")
            
            return {
                "text": processed_text,
                "language": detected_language
            }
        except Exception as e:
            logger.error(f"Помилка транскрипції: {e}", exc_info=True)
            raise
    
    def __del__(self):
        """Закриття executor при знищенні об'єкта."""
        if hasattr(self, 'executor'):
            self.executor.shutdown(wait=False)
