import os
import re
import shlex
import smtplib
import string
import subprocess
import webbrowser
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path
from urllib.parse import quote_plus

from config import load_settings
from reminder_service import ReminderService


class ActionService:
    def __init__(self, reminder_service: ReminderService):
        self.reminders = reminder_service
        self.program_aliases = {
            'calculator': 'calc.exe',
            'calc': 'calc.exe',
            'the calculator': 'calc.exe',
            'calculated': 'calc.exe',
            'калькулятор': 'calc.exe',

            'notepad': 'notepad.exe',
            'the notepad': 'notepad.exe',
            'note pad': 'notepad.exe',
            'блокнот': 'notepad.exe',

            'paint': 'mspaint.exe',
            'паинт': 'mspaint.exe',

            'terminal': 'cmd.exe',
            'cmd': 'cmd.exe',
            'command prompt': 'cmd.exe',
            'console': 'cmd.exe',
            'терминал': 'cmd.exe',
            'командная строка': 'cmd.exe',

            'explorer': 'explorer.exe',
            'file explorer': 'explorer.exe',
            'проводник': 'explorer.exe',

            'browser': 'msedge.exe',
            'edge': 'msedge.exe',
            'браузер': 'msedge.exe',
        }
        self.extension_words = {
            'txt': 'txt', 'text': 'txt', 'text file': 'txt', 'текстовый': 'txt', 'текстовый файл': 'txt',
            'png': 'png', 'ping': 'png', 'пнг': 'png',
            'jpg': 'jpg', 'jpeg': 'jpg', 'джипег': 'jpg', 'джпг': 'jpg',
            'pdf': 'pdf', 'пдф': 'pdf',
            'doc': 'doc', 'docx': 'docx', 'word': 'docx', 'ворд': 'docx',
            'xls': 'xls', 'xlsx': 'xlsx', 'excel': 'xlsx', 'эксель': 'xlsx',
            'ppt': 'ppt', 'pptx': 'pptx', 'powerpoint': 'pptx',
            'json': 'json', 'csv': 'csv', 'zip': 'zip', 'rar': 'rar',
            'mp3': 'mp3', 'wav': 'wav', 'ogg': 'ogg', 'm4a': 'm4a',
            'py': 'py', 'python': 'py', 'cpp': 'cpp', 'c plus plus': 'cpp',
        }
        self.english_number_words = {
            'zero': 0, 'oh': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'for': 4,
            'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15,
            'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19,
            'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60,
        }
        self.russian_number_words = {
            'ноль': 0, 'один': 1, 'одна': 1, 'два': 2, 'две': 2, 'три': 3, 'четыре': 4,
            'пять': 5, 'шесть': 6, 'семь': 7, 'восемь': 8, 'девять': 9, 'десять': 10,
            'одиннадцать': 11, 'двенадцать': 12, 'тринадцать': 13, 'четырнадцать': 14,
            'пятнадцать': 15, 'шестнадцать': 16, 'семнадцать': 17, 'восемнадцать': 18,
            'девятнадцать': 19, 'двадцать': 20, 'тридцать': 30, 'сорок': 40,
            'пятьдесят': 50, 'шестьдесят': 60,
        }

    def try_handle(self, raw_text: str) -> tuple[bool, str]:
        text = raw_text.strip()
        norm = self._normalize(text)

        for handler in [
            self._handle_open_folder,
            self._handle_open_file,
            self._handle_open_website,
            self._handle_find_file,
            self._handle_search_web,
            self._handle_reminder,
            self._handle_email,
            self._handle_open_program,
        ]:
            done, msg = handler(text, norm)
            if done:
                return True, msg

        return False, ''

    def looks_like_task_command(self, raw_text: str) -> bool:
        norm = self._normalize(raw_text)
        patterns = (
            'open ', 'open the ', 'run ', 'launch ', 'start ', 'find ', 'find file ', 'search ',
            'search for ', 'search file ', 'open folder ', 'open file ', 'open website ', 'open site ',
            'remind ', 'remind me ', 'send email ', 'send an email ', 'email ',
            'открой ', 'запусти ', 'найди ', 'поищи ', 'поиск ', 'напомни ',
            'отправь письмо ', 'отправить письмо ', 'отправь email ', 'открой сайт ', 'открой файл ', 'открой папку ',
        )
        return any(norm.startswith(p) for p in patterns)

    def _normalize(self, text: str) -> str:
        text = text.lower().strip().replace('ё', 'е')
        text = self._normalize_spoken_punctuation(text)
        text = re.sub(r"[\"'`“”]+", ' ', text)
        text = re.sub(r'[^\w\sа-яa-z0-9:@./\\-]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def _normalize_spoken_punctuation(self, text: str) -> str:
        replacements = [
            (r'\bat sign\b', ' @ '), (r'\bat\b', ' @ '), (r'\balt\b', ' @ '), (r'\bсобака\b', ' @ '),
            (r'\bdot com\b', ' .com '), (r'\bdot ru\b', ' .ru '), (r'\bdot net\b', ' .net '),
            (r'\bdot org\b', ' .org '), (r'\bdot io\b', ' .io '), (r'\bdot ai\b', ' .ai '),
            (r'\bdot\b', ' . '), (r'\bpoint\b', ' . '), (r'\bperiod\b', ' . '), (r'\bточка\b', ' . '),
            (r'\bslash\b', ' / '), (r'\bслэш\b', ' / '),
            (r'\bunderscore\b', ' _ '), (r'\bhyphen\b', ' - '), (r'\bdash\b', ' - '),
            (r'\bg mail\b', ' gmail '), (r'\bout look\b', ' outlook '), (r'\bya hoo\b', ' yahoo '),
            (r'\bopen ai\b', ' openai '),
        ]
        out = text.lower().replace('ё', 'е')
        for pattern, repl in replacements:
            out = re.sub(pattern, repl, out)
        return out

    def _squash(self, text: str) -> str:
        return re.sub(r'[^a-zа-я0-9]+', '', self._normalize(text))

    def _strip_leading_fillers(self, target: str) -> str:
        target = self._normalize(target)
        target = re.sub(r'^(?:the|a|an|please|app|program|application)\s+', '', target)
        target = re.sub(r'^(?:пожалуйста|приложение|программу|программа)\s+', '', target)
        return target.strip()

    def _canonical_program(self, target: str) -> str:
        cleaned = self._strip_leading_fillers(target)
        squashed = self._squash(cleaned)
        alias_squash = {self._squash(k): v for k, v in self.program_aliases.items()}

        if squashed in alias_squash:
            return alias_squash[squashed]

        synonym_starts = {
            'calculator': 'calc.exe', 'calculated': 'calc.exe', 'calc': 'calc.exe',
            'notepad': 'notepad.exe', 'paint': 'mspaint.exe', 'terminal': 'cmd.exe',
            'commandprompt': 'cmd.exe', 'console': 'cmd.exe', 'browser': 'msedge.exe',
            'edge': 'msedge.exe', 'калькулятор': 'calc.exe', 'блокнот': 'notepad.exe',
            'проводник': 'explorer.exe', 'терминал': 'cmd.exe',
        }
        for prefix, cmd in synonym_starts.items():
            if squashed.startswith(prefix):
                return cmd

        return cleaned if cleaned else ''

    def _extract_after_prefix(self, norm: str, prefixes: list[str]) -> str | None:
        for prefix in prefixes:
            if norm.startswith(prefix):
                return norm[len(prefix):].strip()
        return None

    def _extract_after_regex(self, norm: str, patterns: list[str]) -> str | None:
        for pattern in patterns:
            m = re.search(pattern, norm, flags=re.IGNORECASE)
            if m:
                return m.group(1).strip()
        return None

    def _handle_open_program(self, text, norm):
        target = self._extract_after_prefix(
            norm,
            ['open ', 'open the ', 'run ', 'launch ', 'start ', 'открой ', 'запусти '],
        )
        if not target:
            return False, ''

        blocked_prefixes = [
            'website ', 'site ', 'folder ', 'file ', 'web site ', 'сайт ', 'папку ', 'папка ', 'файл ',
            'найди ', 'search ', 'find ', 'remind ', 'напомни ', 'send email ', 'send an email ',
            'отправь письмо ', 'отправь email ', 'отправить письмо ',
        ]
        if any(target.startswith(x) for x in blocked_prefixes):
            return False, ''

        cmd = self._canonical_program(target)
        if cmd:
            try:
                self._launch_program(cmd)
                return True, f'Opened program: {self._strip_leading_fillers(target)}'
            except Exception as e:
                return True, f'Could not open program: {e}'

        return False, ''

    def _launch_program(self, cmd: str):
        command = cmd.strip().strip('"')
        last_error = None

        launchers = []
        if os.name == 'nt':
            launchers.extend([
                lambda: os.startfile(command),
                lambda: subprocess.Popen(command, shell=True),
                lambda: subprocess.Popen(['cmd', '/c', 'start', '', command]),
            ])
        else:
            launchers.append(lambda: subprocess.Popen(shlex.split(command)))

        for launcher in launchers:
            try:
                launcher()
                return
            except Exception as exc:
                last_error = exc

        raise last_error or RuntimeError('Unknown program launch error')

    def _handle_open_folder(self, text, norm):
        target = self._extract_after_prefix(
            norm,
            ['open folder ', 'open the folder ', 'открой папку ', 'открой папка '],
        )
        if not target:
            return False, ''

        path = self._resolve_known_path(target.strip('" '))
        if not path.exists() or not path.is_dir():
            matches = self._search_paths(target, only_dirs=True)
            if matches:
                path = matches[0]
        if not path.exists() or not path.is_dir():
            return True, f'Folder not found: {target}'

        os.startfile(str(path))
        return True, f'Opened folder: {path}'

    def _handle_open_file(self, text, norm):
        target = self._extract_after_prefix(norm, ['open file ', 'open the file ', 'открой файл '])
        if not target:
            return False, ''

        target = self._normalize_search_target(target.strip('" '))
        path = Path(target)

        if not path.exists():
            matches = self._search_paths(target, only_files=True)
            if matches:
                path = matches[0]

        if not path.exists() or not path.is_file():
            return True, f'File not found: {target}'

        os.startfile(str(path))
        return True, f'Opened file: {path}'

    def _handle_find_file(self, text, norm):
        target = self._extract_after_prefix(norm, ['find file ', 'search file ', 'find the file ', 'найди файл '])
        if not target:
            return False, ''

        target = self._normalize_search_target(target.strip('" '))
        matches = self._search_paths(target, only_files=True)
        if not matches:
            return True, f'No files found for: {target}'

        shown = '\n'.join(str(p) for p in matches[:10])
        return True, f'Found files:\n{shown}'

    def _search_paths(self, target: str, only_files: bool = False, only_dirs: bool = False):
        normalized_target = self._normalize_search_target(target)
        query_text, wanted_ext = self._split_name_and_extension(normalized_target)
        query_squash = self._squash(query_text)
        roots = self._search_roots()
        results = []
        seen = set()

        for root in roots:
            if not root.exists():
                continue
            try:
                for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=lambda e: None):
                    dirnames[:] = [d for d in dirnames if not d.startswith('$') and d.lower() not in {'windows', 'programdata'}]
                    if only_dirs:
                        candidates = [Path(dirpath) / d for d in dirnames]
                    elif only_files:
                        candidates = [Path(dirpath) / f for f in filenames]
                    else:
                        candidates = [Path(dirpath) / d for d in dirnames] + [Path(dirpath) / f for f in filenames]

                    for path in candidates:
                        try:
                            name = path.name.lower()
                            stem = path.stem.lower() if path.is_file() else path.name.lower()
                            if wanted_ext and path.is_file() and path.suffix.lower().lstrip('.') != wanted_ext:
                                continue
                            name_match = query_squash in self._squash(name) or query_squash in self._squash(stem)
                            ext_match = wanted_ext and path.is_file() and path.suffix.lower().lstrip('.') == wanted_ext
                            if query_squash and not name_match and not ext_match:
                                continue
                            key = str(path).lower()
                            if key in seen:
                                continue
                            seen.add(key)
                            results.append(path)
                            if len(results) >= 20:
                                return results
                        except Exception:
                            continue
            except Exception:
                continue
        return results

    def _search_roots(self):
        settings = load_settings()
        paths = settings.get('paths', {})
        roots = []
        for value in paths.values():
            try:
                roots.append(Path(value))
            except Exception:
                pass
        roots.append(Path.home())
        if os.name == 'nt':
            for letter in string.ascii_uppercase:
                drive = Path(f'{letter}:/')
                if drive.exists():
                    roots.append(drive)
        unique = []
        seen = set()
        for root in roots:
            key = str(root).lower()
            if key not in seen:
                seen.add(key)
                unique.append(root)
        return unique

    def _normalize_search_target(self, target: str) -> str:
        t = self._normalize(target)
        t = self._apply_spoken_extensions(t)
        t = re.sub(r'\s+', ' ', t).strip()
        return t

    def _apply_spoken_extensions(self, text: str) -> str:
        out = text
        for spoken, ext in sorted(self.extension_words.items(), key=lambda x: len(x[0]), reverse=True):
            out = re.sub(rf'\b{re.escape(spoken)}\b', f'.{ext}', out)
        out = re.sub(r'\.(\w+)\s+file\b', r'.\1', out)
        out = re.sub(r'\s+', ' ', out)
        return out.strip()

    def _split_name_and_extension(self, target: str) -> tuple[str, str | None]:
        m = re.search(r'(.+?)\.(\w+)$', target)
        if m:
            return m.group(1).strip(), m.group(2).lower()
        return target.strip(), None

    def _handle_open_website(self, text, norm):
        target = self._extract_after_prefix(
            norm,
            ['open website ', 'open the website ', 'open site ', 'open the site ', 'открой сайт '],
        )
        if not target:
            return False, ''

        url = self._to_url(target)
        webbrowser.open(url)
        return True, f'Opened website: {url}'

    def _handle_search_web(self, text, norm):
        target = self._extract_after_prefix(
            norm,
            ['search for ', 'search ', 'find on web ', 'найди ', 'поищи ', 'поиск '],
        )
        if not target:
            return False, ''

        query = self._normalize_search_query(target)
        url = 'https://www.google.com/search?q=' + quote_plus(query)
        webbrowser.open(url)
        return True, f'Started web search for: {query}'

    def _normalize_search_query(self, query: str) -> str:
        q = self._normalize_spoken_punctuation(query)
        q = re.sub(r'\s+', ' ', q)
        return q.strip(' .')

    def _to_url(self, target: str) -> str:
        t = self._normalize_spoken_domain(target)
        t = t.strip().strip('.')
        if t.startswith(('http://', 'https://')):
            return t
        if '.' in t and ' ' not in t:
            return 'https://' + t
        return 'https://www.google.com/search?q=' + quote_plus(t)

    def _normalize_spoken_domain(self, target: str) -> str:
        t = self._normalize_spoken_punctuation(target)
        t = t.lower().replace('ё', 'е')
        t = re.sub(r'\bwww\b', 'www', t)
        t = re.sub(r'\s*\.\s*', '.', t)
        parts = [p.strip() for p in t.split('.') if p.strip()]
        if len(parts) >= 2:
            parts[0] = ''.join(parts[0].split())
            normalized = '.'.join(parts)
        else:
            normalized = ''.join(t.split())
        normalized = normalized.replace('https//', 'https://').replace('http//', 'http://')
        return normalized

    def _resolve_known_path(self, target: str) -> Path:
        settings = load_settings()
        paths = settings.get('paths', {})
        target = self._strip_leading_fillers(target)

        key_map = {
            'desktop': 'desktop', 'рабочий стол': 'desktop',
            'downloads': 'downloads', 'загрузки': 'downloads',
            'documents': 'documents', 'документы': 'documents',
        }

        if target in key_map:
            return Path(paths.get(key_map[target], str(Path.home())))

        return Path(target)

    def _handle_reminder(self, text, norm):
        if 'напомни' not in norm and 'remind me' not in norm and 'reminder' not in norm:
            return False, ''

        parsed = self._parse_simple_reminder(norm)
        if not parsed:
            return True, (
                'Could not parse reminder time. '
                'Examples: remind me in 10 minutes to call John / '
                'напомни через 10 минут выпить воду'
            )

        rem_text, due = parsed
        self.reminders.add(rem_text, due)
        return True, f'Reminder created for {due.strftime("%d.%m.%Y %H:%M")}: {rem_text}'

    def _parse_simple_reminder(self, norm):
        def parse_number_tokens(tokens):
            if not tokens:
                return None
            if len(tokens) == 1:
                tok = tokens[0]
                if tok.isdigit():
                    return int(tok)
                if tok in self.english_number_words:
                    return self.english_number_words[tok]
                if tok in self.russian_number_words:
                    return self.russian_number_words[tok]
                return None

            if len(tokens) == 2 and tokens[0] in self.english_number_words and tokens[1] in self.english_number_words:
                a = self.english_number_words[tokens[0]]
                b = self.english_number_words[tokens[1]]
                if a >= 20 and b < 10:
                    return a + b

            if len(tokens) == 2 and tokens[0] in self.russian_number_words and tokens[1] in self.russian_number_words:
                a = self.russian_number_words[tokens[0]]
                b = self.russian_number_words[tokens[1]]
                if a >= 20 and b < 10:
                    return a + b
            return None

        def build_due(n: int, unit: str):
            unit = unit.lower()
            if unit.startswith('min') or 'мин' in unit:
                return datetime.now() + timedelta(minutes=n)
            if unit.startswith('hour') or 'час' in unit:
                return datetime.now() + timedelta(hours=n)
            return datetime.now() + timedelta(days=n)

        n = self._normalize(norm)

        patterns = [
            r'remind me in\s+([a-z0-9]+(?:\s+[a-z0-9]+)?)\s+(minute|minutes|hour|hours|day|days)\s+to\s+(.+)$',
            r'remind me in\s+([a-z0-9]+(?:\s+[a-z0-9]+)?)\s+(minute|minutes|hour|hours|day|days)\s+(.+)$',
            r'in\s+([a-z0-9]+(?:\s+[a-z0-9]+)?)\s+(minute|minutes|hour|hours|day|days)\s+remind me(?:\s+to)?\s+(.+)$',
            r'напомни(?: мне)?\s+через\s+([а-яa-z0-9]+(?:\s+[а-яa-z0-9]+)?)\s+(минут|минута|минуты|час|часа|часов|день|дня|дней)\s+(.+)$',
            r'через\s+([а-яa-z0-9]+(?:\s+[а-яa-z0-9]+)?)\s+(минут|минута|минуты|час|часа|часов|день|дня|дней)\s+напомни(?: мне)?\s+(.+)$',
        ]
        for pattern in patterns:
            m = re.search(pattern, n)
            if not m:
                continue
            number = parse_number_tokens(m.group(1).split())
            if number is None:
                continue
            message = re.sub(r'^(что\s+)?(нужно\s+)?', '', m.group(3).strip(' .')).strip()
            return message, build_due(number, m.group(2))
        return None

    def _handle_email(self, text, norm):
        if not (
            norm.startswith('send email')
            or norm.startswith('send an email')
            or norm.startswith('email ')
            or norm.startswith('отправь письмо')
            or norm.startswith('отправь email')
            or norm.startswith('отправить письмо')
        ):
            return False, ''

        parsed = self._parse_email(text)
        if not parsed:
            return True, 'Could not parse email. Example: send email to test@gmail.com subject Hello body Hi there'

        to_email, subject, body = parsed
        to_email = self._normalize_spoken_email(to_email)

        if not self._is_valid_email(to_email):
            return True, f'Enter a valid email address. Parsed: {to_email}'

        settings = load_settings()
        smtp_cfg = settings.get('smtp', {})
        if not smtp_cfg.get('enabled'):
            return True, f'SMTP is disabled. Parsed email: {to_email}'

        try:
            self._send_email_smtp(to_email, subject, body, smtp_cfg)
            return True, f'Email sent to {to_email}'
        except Exception as e:
            return True, f'Email sending failed: {e}'

    def _normalize_spoken_email(self, text: str) -> str:
        t = self._normalize_spoken_punctuation(text)
        t = t.lower().strip().replace('ё', 'е')
        t = re.sub(r'[.,!?;:]+$', '', t)
        t = re.sub(r'\s+', ' ', t)

        replacements = [
            (r'\bg mail\b', 'gmail'), (r'\bgee mail\b', 'gmail'), (r'\bgmale\b', 'gmail'),
            (r'\bmail ru\b', 'mail.ru'), (r'\bout look\b', 'outlook'), (r'\byahoo mail\b', 'yahoo'),
            (r'\bat\b', '@'), (r'\balt\b', '@'), (r'\band\b', '@'), (r'\bet\b', '@'),
            (r'\barroba\b', '@'), (r'\bсобака\b', '@'),
            (r'\bdot com\b', '.com'), (r'\bdot ru\b', '.ru'), (r'\bdot net\b', '.net'), (r'\bdot org\b', '.org'),
            (r'\bdot\b', '.'), (r'\bdet\b', '.'), (r'\bpoint\b', '.'), (r'\bточка\b', '.'),
            (r'\bcon\b', 'com'), (r'\bcome\b', 'com'), (r'\bcomm\b', 'com'),
            (r'\bunderscore\b', '_'), (r'\bhyphen\b', '-'), (r'\bdash\b', '-'),
        ]
        for pattern, repl in replacements:
            t = re.sub(pattern, repl, t)

        tokens = t.split()
        converted = []
        i = 0
        tens_en = {'twenty', 'thirty', 'forty', 'fifty', 'sixty'}
        tens_ru = {'двадцать', 'тридцать', 'сорок', 'пятьдесят', 'шестьдесят'}
        while i < len(tokens):
            tok = tokens[i]
            if tok in tens_en and i + 1 < len(tokens) and tokens[i + 1] in self.english_number_words and self.english_number_words[tokens[i + 1]] < 10:
                converted.append(str(self.english_number_words[tok] + self.english_number_words[tokens[i + 1]]))
                i += 2
                continue
            if tok in tens_ru and i + 1 < len(tokens) and tokens[i + 1] in self.russian_number_words and self.russian_number_words[tokens[i + 1]] < 10:
                converted.append(str(self.russian_number_words[tok] + self.russian_number_words[tokens[i + 1]]))
                i += 2
                continue
            if tok in self.english_number_words:
                converted.append(str(self.english_number_words[tok]))
            elif tok in self.russian_number_words:
                converted.append(str(self.russian_number_words[tok]))
            else:
                converted.append(tok)
            i += 1

        t = ' '.join(converted)
        t = re.sub(r'\s*@\s*', '@', t)
        t = re.sub(r'\s*\.\s*', '.', t)
        t = t.replace(' ', '')
        t = t.replace('..', '.')
        t = t.replace('@.', '@')
        t = t.replace('.@', '@')
        return t

    def _is_valid_email(self, email: str) -> bool:
        return re.fullmatch(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', email) is not None

    def _parse_email(self, text):
        text = text.strip()
        patterns = [
            r'send an email to\s+(.+?)\s+subject\s+(.+?)\s+body\s+(.+)$',
            r'send email to\s+(.+?)\s+subject\s+(.+?)\s+body\s+(.+)$',
            r'email to\s+(.+?)\s+subject\s+(.+?)\s+body\s+(.+)$',
            r'send an email to\s+(.+?)\s+subject\s+(.+)$',
            r'send email to\s+(.+?)\s+subject\s+(.+)$',
            r'email to\s+(.+?)\s+subject\s+(.+)$',
            r'отправь письмо на\s+(.+?)\s+тема\s+(.+?)\s+текст\s+(.+)$',
            r'отправь email на\s+(.+?)\s+тема\s+(.+?)\s+текст\s+(.+)$',
            r'отправить письмо на\s+(.+?)\s+тема\s+(.+?)\s+текст\s+(.+)$',
            r'отправь письмо на\s+(.+?)\s+тема\s+(.+)$',
            r'отправь email на\s+(.+?)\s+тема\s+(.+)$',
            r'отправить письмо на\s+(.+?)\s+тема\s+(.+)$',
        ]
        for pattern in patterns:
            m = re.search(pattern, text, flags=re.IGNORECASE)
            if m:
                if len(m.groups()) == 3:
                    return m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
                if len(m.groups()) == 2:
                    return m.group(1).strip(), m.group(2).strip(), ''
        return None

    def _send_email_smtp(self, to_email, subject, body, smtp_cfg):
        msg = MIMEText(body, 'plain', 'utf-8')
        msg['Subject'] = subject
        msg['From'] = smtp_cfg.get('from_email') or smtp_cfg.get('username')
        msg['To'] = to_email

        with smtplib.SMTP(smtp_cfg.get('server'), int(smtp_cfg.get('port', 587)), timeout=30) as smtp:
            if smtp_cfg.get('use_tls', True):
                smtp.starttls()
            if smtp_cfg.get('username'):
                smtp.login(smtp_cfg.get('username'), smtp_cfg.get('password'))
            smtp.send_message(msg)
