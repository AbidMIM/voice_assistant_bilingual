import requests


class LocalLLM:
    def __init__(self, model: str, host: str):
        self.model = model
        self.host = host.rstrip('/')
        self.history = []
        self.system_prompt = (
            'You are a local desktop voice assistant. '
            'Answer naturally and helpfully. '
            'Use the same language as the user when possible. '
            'Keep answers concise unless the user asks for more detail.'
        )

    def is_available(self) -> bool:
        try:
            r = requests.get(f'{self.host}/api/tags', timeout=2)
            return r.status_code == 200
        except Exception:
            return False

    def list_models(self):
        try:
            r = requests.get(f'{self.host}/api/tags', timeout=5)
            r.raise_for_status()
            data = r.json()
            return [m.get('name', '') for m in data.get('models', [])]
        except Exception:
            return []

    def chat(self, user_text: str) -> str | None:
        if not self.is_available():
            return None
        messages = [{'role': 'system', 'content': self.system_prompt}] + self.history + [{'role': 'user', 'content': user_text}]
        payload = {'model': self.model, 'messages': messages, 'stream': False}
        try:
            r = requests.post(f'{self.host}/api/chat', json=payload, timeout=180)
            r.raise_for_status()
            data = r.json()
            answer = data.get('message', {}).get('content', '').strip()
            if answer:
                self.history.extend([
                    {'role': 'user', 'content': user_text},
                    {'role': 'assistant', 'content': answer}
                ])
                if len(self.history) > 12:
                    self.history = self.history[-12:]
                return answer
        except Exception:
            return None
        return None

    def clear_history(self):
        self.history = []
