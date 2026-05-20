import re
from action_service import ActionService
from llm_service import LocalLLM
from reminder_service import ReminderService


class AssistantCore:
    def __init__(self, model_name: str, ollama_host: str, mode: str = 'hybrid'):
        self.mode = mode
        self.reminders = ReminderService()
        self.actions = ActionService(self.reminders)
        self.llm = LocalLLM(model=model_name, host=ollama_host)
        self.last_answer = ''

    def set_mode(self, mode: str):
        self.mode = mode

    def process_text(self, text: str) -> str:
        user_text = text.strip()
        if not user_text:
            return 'I did not catch that.'
        normalized = self._normalize_text(user_text)

        if any(x in normalized for x in ['clear dialog', 'очисти диалог', 'сбрось диалог']):
            self.llm.clear_history()
            self.last_answer = 'Dialog cleared.'
            return self.last_answer
        if normalized in ['repeat', 'повтори', 'repeat answer', 'повтори ответ']:
            return self.last_answer or 'There is no previous answer to repeat.'
        if normalized in ['hello', 'hi', 'привет', 'здравствуйте']:
            self.last_answer = 'Hello! How can I help?'
            return self.last_answer

        if self.mode in ('tasks', 'hybrid'):
            handled, action_answer = self.actions.try_handle(user_text)
            if handled:
                self.last_answer = action_answer
                return action_answer

        local_answer = self._simple_local_answer(normalized)
        if local_answer:
            self.last_answer = local_answer
            return local_answer

        if self.mode in ('chat', 'hybrid'):
            llm_answer = self.llm.chat(user_text)
            if llm_answer:
                self.last_answer = llm_answer
                return llm_answer

        if self.actions.looks_like_task_command(user_text):
            self.last_answer = (
                'I understood this as a task request, but I could not execute it. '
                'Please repeat the command more clearly or use a shorter form.'
            )
            return self.last_answer

        self.last_answer = self._offline_fallback_answer(user_text)
        return self.last_answer

    def check_due_reminders(self, callback):
        self.reminders.check_due(callback)

    def _normalize_text(self, text: str) -> str:
        text = text.lower().strip().replace('ё', 'е')
        text = re.sub(r'[^\w\sа-яa-z0-9:@./\\-]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def _simple_local_answer(self, text: str):
        text = text.replace('объяснил', 'объясни').replace('обьясни', 'объясни').replace('обясни', 'объясни')
        known = {
            'что такое язык программирования': 'Язык программирования — это формальный способ записи инструкций для компьютера.',
            'что такое алгоритм': 'Алгоритм — это последовательность шагов для решения задачи.',
            'what is a programming language': 'A programming language is a formal way to write instructions for a computer.',
            'what is an algorithm': 'An algorithm is a sequence of steps used to solve a problem.',
        }
        for k, v in known.items():
            if k in text:
                return v
        if 'объясни' in text and 'язык программирования' in text:
            return 'Язык программирования нужен, чтобы человек мог задавать компьютеру команды и описывать алгоритмы.'
        if 'explain' in text and 'programming language' in text:
            return 'A programming language lets humans describe commands and algorithms in a way a computer can process.'
        return None

    def _offline_fallback_answer(self, user_text: str) -> str:
        if self._contains_cyrillic(user_text):
            return 'Локальный помощник не смог дать точный ответ. Попробуйте сформулировать вопрос короче или повторить его без лишних пауз.'
        return 'The local assistant could not give a precise answer. Try saying the request again in a shorter and clearer form.'

    def _contains_cyrillic(self, text: str) -> bool:
        return any('\u0400' <= ch <= '\u04FF' for ch in text)
