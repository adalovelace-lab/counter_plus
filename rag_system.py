from vectorization_utils import search_relevant_context, save_document_vector, init_db

class RAGSystem:
    def __init__(self):
        # Убедимся, что база существует при инициализации
        init_db()

    def add_document(self, filename: str, content: str):
        """Добавление документа в базу знаний (или базу кандидата)"""
        # Разбиваем длинный текст на чанки для лучшего поиска
        # Упрощенная логика: чанки по 1000 символов с перекрытием
        chunk_size = 1000
        overlap = 100
        
        start = 0
        while start < len(content):
            end = start + chunk_size
            chunk = content[start:end]
            
            # Сохраняем чанк с именем файла
            save_document_vector(f"{filename}_part_{start}", chunk)
            
            start += (chunk_size - overlap)

    def get_context(self, query: str) -> str:
        """Получение релевантного контекста для запроса"""
        return search_relevant_context(query, limit=4)

# Глобальный инстанс (можно использовать Dependency Injection в FastAPI)
rag = RAGSystem()