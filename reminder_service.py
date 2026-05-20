import json
from datetime import datetime
from pathlib import Path
from config import REMINDERS_PATH


class ReminderService:
    def __init__(self):
        self.path = Path(REMINDERS_PATH)
        self.items = self._load()

    def _load(self):
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
            result = []
            for item in raw:
                result.append({
                    'text': item['text'],
                    'due': datetime.fromisoformat(item['due']),
                    'done': bool(item.get('done', False))
                })
            return result
        except Exception:
            return []

    def _save(self):
        raw = [{**item, 'due': item['due'].isoformat()} for item in self.items]
        self.path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding='utf-8')

    def add(self, text: str, due: datetime):
        self.items.append({'text': text, 'due': due, 'done': False})
        self._save()

    def check_due(self, callback):
        now = datetime.now()
        changed = False
        for item in self.items:
            if not item['done'] and item['due'] <= now:
                callback(item['text'])
                item['done'] = True
                changed = True
        if changed:
            self._save()
