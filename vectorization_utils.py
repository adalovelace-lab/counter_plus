import sqlite3
import struct
import numpy as np
import sqlite_vec
from sentence_transformers import SentenceTransformer
from config import DB_PATH

# Модель эмбеддингов (384 размерность для all-MiniLM-L6-v2)
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

def get_db_connection():
    """Создает соединение с загрузкой расширения sqlite-vec"""
    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    # Загружаем расширение через официальную обертку
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    return conn

def init_db():
    """Инициализация таблиц: одна для текста, вторая (виртуальная) для векторов"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Таблица метаданных и контента
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            content TEXT
        )
    """)
    
    # 2. Виртуальная таблица для векторов (размерность 384)
    cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS vec_items USING vec0(
            embedding float[384]
        )
    """)
    
    conn.commit()
    conn.close()

def vectorize_text(text: str) -> list[float]:
    """Возвращает список float, который sqlite-vec понимает"""
    embedding = embedding_model.encode(text)
    return embedding.tolist()

def save_document_vector(filename: str, content: str):
    """Сохраняет документ и его вектор"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Вставляем текст
    cursor.execute(
        "INSERT INTO documents (filename, content) VALUES (?, ?)",
        (filename, content)
    )
    doc_id = cursor.lastrowid
    
    # 2. Векторизуем
    vector = vectorize_text(content)
    
    # 3. Вставляем вектор, связывая его через rowid
    # sqlite-vec использует rowid для связи
    cursor.execute(
        "INSERT INTO vec_items(rowid, embedding) VALUES (?, ?)",
        (doc_id, str(vector)) # sqlite-vec принимает JSON-строку массива или raw bytes
    )
    
    conn.commit()
    conn.close()

def search_relevant_context(query: str, limit: int = 3) -> str:
    """Поиск через sqlite-vec"""
    query_vector = vectorize_text(query)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # SQL запрос для KNN поиска
    # Ищем k ближайших соседей и джойним с таблицей текстов
    query_sql = """
        SELECT d.content, distance
        FROM vec_items v
        JOIN documents d ON d.id = v.rowid
        WHERE v.embedding MATCH ?
        AND k = ?
        ORDER BY distance
    """
    
    # Передаем вектор как строку JSON массива (стандарт sqlite-vec для python)
    cursor.execute(query_sql, (str(query_vector), limit))
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        return ""
        
    # Собираем контекст
    context_parts = [row[0] for row in rows]
    return "\n\n... [Context Split] ...\n\n".join(context_parts)