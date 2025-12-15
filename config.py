import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
REPORTS_DIR = BASE_DIR / "reports"
KNOWLEDGE_BASE_DIR = BASE_DIR / "knowledge_base"
DB_PATH = BASE_DIR / "vectors.db"

# Создаем директории, если их нет
for path in [UPLOAD_DIR, REPORTS_DIR, KNOWLEDGE_BASE_DIR]:
    path.mkdir(exist_ok=True, parents=True)

# Настройки Ollama
OLLAMA_HOST = "http://localhost:11434"
MODEL_NAME = "qwen3:8b"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # Локальная модель для векторизации

# Настройки генерации
TIMEOUT_PER_STAGE = 90  # секунд
MAX_RETRIES = 3