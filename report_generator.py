import os
import json
import httpx
import asyncio
from config import REPORTS_DIR, OLLAMA_HOST, MODEL_NAME
from rag_system import rag  # Используем RAG систему
from pdf_converter import convert_md_to_pdf

class ReportGenerator:
    def __init__(self, session_id: str, candidate_text: str):
        self.session_id = session_id
        self.candidate_text = candidate_text
        self.session_dir = REPORTS_DIR / f"session_{session_id}"
        self.report_file = self.session_dir / "report_draft.md"
        self.status_file = self.session_dir / "status.json"
        
        self.session_dir.mkdir(exist_ok=True, parents=True)
        self._update_status("initialized", 0)

    def _update_status(self, stage: str, progress: int, error: str = None):
        status = {
            "stage": stage,
            "progress": progress,
            "error": error,
            "done": progress == 100
        }
        with open(self.status_file, 'w', encoding='utf-8') as f:
            json.dump(status, f, ensure_ascii=False)

    async def _query_ollama(self, prompt: str, temp: float = 0.7):
        # Увеличиваем таймаут, так как qwen2.5:14b тяжелая модель
        async with httpx.AsyncClient(timeout=180.0) as client:
            payload = {
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temp,
                    "num_ctx": 4096,
                    "num_predict": 1000 # Ограничиваем вывод, чтобы не ждать вечность
                }
            }
            try:
                response = await client.post(f"{OLLAMA_HOST}/api/generate", json=payload)
                response.raise_for_status()
                return response.json()['response']
            except httpx.ReadTimeout:
                print("Ollama Timeout!")
                return "ERR: Timeout (Модель генерировала слишком долго)"
            except Exception as e:
                print(f"Ollama Error: {e}")
                return f"ERR: {str(e)}"

    def _append_to_report(self, text: str):
        # ВАЖНО: encoding='utf-8'
        with open(self.report_file, 'a', encoding='utf-8') as f:
            f.write(text + "\n\n")

    async def run_pipeline(self):
        try:
            # 1. Получаем контекст через RAG
            knowledge_context = rag.get_context(self.candidate_text[:500])
            
            stages = [
                ("Общие выводы", self.stage_general, 0.7),
                ("Компетенции", self.stage_competencies, 0.3),
                ("Профессиональные навыки", self.stage_professional, 0.4),
                ("Ценности и Мотивация", self.stage_values, 0.5),
                ("Заключение", self.stage_conclusion, 0.7)
            ]

            # Инициализация файла
            with open(self.report_file, 'w', encoding='utf-8') as f:
                f.write(f"# Отчет по кандидату\nID сессии: {self.session_id}\n\n---\n\n")

            total_stages = len(stages)
            
            for i, (name, func, temp) in enumerate(stages):
                self._update_status(f"Generating: {name}", int((i / total_stages) * 90))
                
                # Небольшая пауза, чтобы дать GPU остыть/освободить память
                await asyncio.sleep(1)
                
                result = await func(knowledge_context, temp)
                
                if result and not result.startswith("ERR:"):
                    self._append_to_report(result)
                else:
                    self._append_to_report(f"**Ошибка генерации раздела '{name}':** {result}")

            # Финализация
            self._update_status("Converting to PDF", 95)
            convert_md_to_pdf(self.session_id)
            
            self._update_status("completed", 100)
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._update_status("failed", 0, str(e))

    # --- ЭТАПЫ ГЕНЕРАЦИИ ---

    async def stage_general(self, kb_context, temp):
        prompt = f"""
        Роль: Senior HR Expert.
        Задача: Написать раздел "Общие выводы" на основе резюме.
        
        Резюме:
        {self.candidate_text[:3000]}
        
        Требование:
        1. Оцени опыт кандидата.
        2. Выдели 3 ключевые сильные стороны.
        3. Напиши саммари (1 абзац).
        Используй Markdown.
        """
        return await self._query_ollama(prompt, temp)

    async def stage_competencies(self, kb_context, temp):
        prompt = f"""
        Задача: Оценить компетенции.
        Резюме: {self.candidate_text[:3000]}
        
        Выведи таблицу Markdown:
        | Компетенция | Оценка (1-5) | Обоснование |
        
        Оцени: Лидерство, Коммуникация, Ориентация на результат, Адаптивность.
        """
        return await self._query_ollama(prompt, temp)

    async def stage_professional(self, kb_context, temp):
        prompt = f"""
        Задача: Hard Skills анализ.
        Резюме: {self.candidate_text[:2000]}
        
        Перечисли ТОП-3 профессиональных навыка с кратким описанием опыта по каждому.
        """
        return await self._query_ollama(prompt, temp)

    async def stage_values(self, kb_context, temp):
        prompt = f"""
        Задача: Анализ мотивации.
        Резюме: {self.candidate_text[:2000]}
        
        Что мотивирует этого человека? (Деньги, Карьера, Стабильность, Вызовы?).
        Дай краткий ответ списком.
        """
        return await self._query_ollama(prompt, temp)
        
    async def stage_conclusion(self, kb_context, temp):
        # ИСПРАВЛЕНИЕ: Чтение файла с явным указанием UTF-8
        try:
            with open(self.report_file, 'r', encoding='utf-8') as f:
                prev_context = f.read(1500)
        except Exception:
            prev_context = "Нет данных."
            
        prompt = f"""
        Задача: Финальное заключение.
        На основе начала отчета: {prev_context}
        
        Напиши: "Рекомендован к найму" или "Требует дополнительного интервью".
        Обоснуй одним предложением.
        """
        return await self._query_ollama(prompt, temp)