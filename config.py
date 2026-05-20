from pathlib import Path
import json

APP_DIR = Path(__file__).resolve().parent
MODELS_DIR = APP_DIR / 'models'
SETTINGS_PATH = APP_DIR / 'settings.json'
REMINDERS_PATH = APP_DIR / 'reminders.json'
LEARN_DB_PATH = APP_DIR / 'learned_punct.json'
LEARN_LOG_PATH = APP_DIR / 'learning_log.jsonl'
DICT_PATH = APP_DIR / 'words.txt'

FUZZY_CUTOFF = 85
DEFAULT_TRIM_THRESHOLD = 400
DEFAULT_TRIM_PAD_MS = 100
VU_MAX = 3000

DEFAULT_SETTINGS = {
    'ollama_enabled': True,
    'ollama_host': 'http://127.0.0.1:11434',
    'ollama_model': 'llama3.2:1b',
    'speak_answers': False,
    'assistant_mode': 'hybrid',
    'asr_language': 'ru',
    'vosk_models': {
        'ru': 'models/vosk-model-small-ru-0.22',
        'en': 'models/vosk-model-small-en-us-0.15'
    },
    'smtp': {
        'enabled': False,
        'server': 'smtp.gmail.com',
        'port': 587,
        'use_tls': True,
        'username': '',
        'password': '',
        'from_email': ''
    },
    'paths': {
        'desktop': str(Path.home() / 'Desktop'),
        'downloads': str(Path.home() / 'Downloads'),
        'documents': str(Path.home() / 'Documents')
    }
}


def load_settings():
    merged = json.loads(json.dumps(DEFAULT_SETTINGS, ensure_ascii=False))
    if SETTINGS_PATH.exists():
        try:
            user = json.loads(SETTINGS_PATH.read_text(encoding='utf-8'))
        except Exception:
            user = {}
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k].update(v)
            else:
                merged[k] = v
    else:
        save_settings(merged)
    return merged


def save_settings(settings: dict):
    SETTINGS_PATH.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding='utf-8')
