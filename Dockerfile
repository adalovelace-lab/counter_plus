# --- СТАДИЯ 1: СБОРКА И УСТАНОВКА ЗАВИСИМОСТЕЙ ---
FROM python:3.12

# Устанавливаем системные зависимости для сборки (если требуются для некоторых пакетов)
# Также нужен git для клонирования моделей (если не использовать кеширование)
RUN apt-get update && apt-get install -y \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем только файлы зависимостей
COPY requirements.txt .

# Установка Python-зависимостей
# Внимание: для passlib/bcrypt требуется компиляция, но мы используем sha256_crypt, 
# который обычно не требует специфичных системных пакетов, кроме тех, что есть в build-essential.
RUN pip install --no-cache-dir -r requirements.txt

# --- СТАДИЯ 2: ФИНАЛЬНЫЙ ОБРАЗ ---
FROM python:3.12

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем установленные зависимости из 'builder' стадии
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages

# Копируем код приложения и статические файлы
COPY . .

# Проверяем, что необходимые папки существуют
RUN mkdir -p /app/uploads /app/reports

# *** КОНФИГУРАЦИЯ LLM/OLLAMA ***
# Приложение ожидает, что Ollama (LLM) будет доступен на указанном хосте (по умолчанию http://localhost:11434).
# Если вы запускаете Ollama в отдельном контейнере в той же сети,
# замените 'localhost' на имя сервиса Ollama в Docker Compose.
# Здесь мы просто прокидываем порт Uvicorn.

# Порт, который слушает Uvicorn
EXPOSE 8000

# Запуск приложения
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]