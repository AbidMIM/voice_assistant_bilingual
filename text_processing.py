import json
import re
from pathlib import Path

import numpy as np
from rapidfuzz import process, fuzz

from config import DICT_PATH, LEARN_DB_PATH, LEARN_LOG_PATH, FUZZY_CUTOFF


def load_learn_db():
    if LEARN_DB_PATH.exists():
        try:
            return json.loads(LEARN_DB_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {"ru": {}, "en": {}}
    return {"ru": {}, "en": {}}


LEARN_DB = load_learn_db()


def save_learn_db():
    try:
        LEARN_DB_PATH.write_text(
            json.dumps(LEARN_DB, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def word_punct_pairs(text: str):
    tokens = text.split()
    pairs = []
    for tok in tokens:
        m = re.match(r"(.+?)([.,!?…]+)?$", tok)
        if m:
            word = m.group(1)
            punct = m.group(2) or ""
        else:
            word, punct = tok, ""
        pairs.append((word, punct))
    return pairs


def update_learn_db(lang: str, ai_text: str, ref_text: str):
    ai_pairs = word_punct_pairs(ai_text)
    ref_pairs = word_punct_pairs(ref_text)
    n = min(len(ai_pairs), len(ref_pairs))
    db_lang = LEARN_DB.setdefault(lang, {})

    for i in range(n):
        _, p_ai = ai_pairs[i]
        w_ref, p_ref = ref_pairs[i]
        if not w_ref:
            continue

        key = w_ref.lower()
        entry = db_lang.setdefault(key, {"comma": 0, "period": 0, "ellipsis": 0})

        if ("," in p_ai) and ("," not in p_ref):
            entry["comma"] -= 1
        elif ("," not in p_ai) and ("," in p_ref):
            entry["comma"] += 1

        if any(c in p_ai for c in ".!?") and not any(c in p_ref for c in ".!?"):
            entry["period"] -= 1
        elif not any(c in p_ai for c in ".!?") and any(c in p_ref for c in ".!?"):
            entry["period"] += 1

        if "..." in p_ai and "..." not in p_ref:
            entry["ellipsis"] -= 1
        elif "..." not in p_ai and "..." in p_ref:
            entry["ellipsis"] += 1


def get_punct_prefs(lang: str, word: str):
    db_lang = LEARN_DB.get(lang, {})
    return db_lang.get(word.lower(), {"comma": 0, "period": 0, "ellipsis": 0})


def load_dictionary(path: Path = DICT_PATH):
    if path.exists():
        words = [
            w.strip().lower()
            for w in path.read_text(encoding="utf-8").splitlines()
            if w.strip()
        ]
    else:
        words = [
            "hello", "world", "computer", "program", "dictionary",
            "banana", "apple", "test", "python", "assistant",
            "алгоритм", "программа", "язык", "данные",
        ]
    return words, set(words)


DICT_LIST, DICT_SET = load_dictionary(DICT_PATH)


def dict_match(token: str, cutoff: int = FUZZY_CUTOFF):
    t = token.lower()
    if t in DICT_SET:
        return t
    match = process.extractOne(t, DICT_LIST, scorer=fuzz.WRatio)
    return match[0] if match and match[1] >= cutoff else t


def trim_silence(samples: np.ndarray, threshold: int = 400, pad_samples: int = 1600) -> np.ndarray:
    if samples.size == 0:
        return samples
    abs_sig = np.abs(samples.astype(np.int32))
    voiced = np.where(abs_sig > threshold)[0]
    if voiced.size == 0:
        return samples
    start = max(0, voiced[0] - pad_samples)
    end = min(samples.size, voiced[-1] + pad_samples + 1)
    return samples[start:end]


def normalize_int16(samples: np.ndarray, peak: int = 30000) -> np.ndarray:
    if samples.size == 0:
        return samples
    m = int(np.max(np.abs(samples.astype(np.int32))))
    if m <= 0:
        return samples
    scale = float(peak) / float(m)
    return np.clip(samples.astype(np.float32) * scale, -32768, 32767).astype(np.int16)


def resample_to_16k(samples: np.ndarray, src_sr: int) -> np.ndarray:
    dst_sr = 16000
    if src_sr == dst_sr or samples.size == 0:
        return samples.astype(np.int16, copy=False)
    src_len = samples.shape[0]
    t_src = np.linspace(0.0, 1.0, num=src_len, endpoint=False, dtype=np.float32)
    dst_len = int(np.round(src_len * (dst_sr / float(src_sr))))
    t_dst = np.linspace(0.0, 1.0, num=dst_len, endpoint=False, dtype=np.float32)
    interp = np.interp(t_dst, t_src, samples.astype(np.float32))
    return np.clip(interp, -32768, 32767).astype(np.int16)


def detect_lang_from_text(text: str) -> str:
    for ch in text:
        if "\u0400" <= ch <= "\u04FF":
            return "ru"
    return "en"


def detect_pauses(samples: np.ndarray, sr: int, silence_threshold: int = 400, min_pause_ms: int = 200):
    if samples.size == 0:
        return []
    abs_sig = np.abs(samples)
    silence = abs_sig < silence_threshold

    pauses = []
    in_silence = False
    start_idx = 0
    n = len(silence)

    for i, s in enumerate(silence):
        if s and not in_silence:
            in_silence = True
            start_idx = i
        elif not s and in_silence:
            in_silence = False
            dur_ms = (i - start_idx) / float(sr) * 1000.0
            if dur_ms >= min_pause_ms:
                center = (start_idx + i) / 2.0
                pos = center / n
                pauses.append((pos, dur_ms))

    if in_silence:
        end = n
        dur_ms = (end - start_idx) / float(sr) * 1000.0
        if dur_ms >= min_pause_ms:
            center = (start_idx + end) / 2.0
            pos = center / n
            pauses.append((pos, dur_ms))

    return pauses


def capitalize_sentences(text: str) -> str:
    result = []
    new_sentence = True
    for ch in text:
        if new_sentence and ch.isalpha():
            result.append(ch.upper())
            new_sentence = False
        else:
            result.append(ch)
        if ch in ".!?":
            new_sentence = True
    return "".join(result)


def apply_pause_punctuation(tokens, pauses, lang: str, comma_ms: int = 350, ellipsis_ms: int = 900, period_ms: int = 1500):
    if not pauses or not tokens:
        return tokens

    n = len(tokens)
    used = set()

    for pos, dur in pauses:
        idx = int(round(pos * (n - 1)))
        if idx < 0 or idx >= n or idx in used:
            continue
        used.add(idx)

        word = tokens[idx]
        if word.endswith((".", "!", "?", ",", ";", ":", "...")):
            continue

        if dur >= period_ms:
            punct = "."
        elif dur >= ellipsis_ms:
            punct = "..."
        elif dur >= comma_ms:
            punct = ","
        else:
            continue

        base = re.sub(r"[^\w\u0400-\u04FF]", "", word, flags=re.UNICODE)
        prefs = get_punct_prefs(lang, base) if base else {"comma": 0, "period": 0, "ellipsis": 0}

        if punct == "," and prefs["comma"] < 0:
            continue
        if punct == "." and prefs["period"] < 0:
            continue
        if punct == "..." and prefs["ellipsis"] < 0:
            continue

        tokens[idx] = word + punct

    return tokens


def fix_english_paragraph(text: str, pauses=None) -> str:
    text = text.strip()
    if not text:
        return text

    text = re.sub(r"\s+", " ", text)
    tokens = text.split(" ")

    corrections = {
        "im": "I'm", "i'm": "I'm", "dont": "don't", "cant": "can't",
        "wont": "won't", "lets": "let's", "ive": "I've", "id": "I'd",
        "youre": "you're", "theres": "there's", "isnt": "isn't",
        "arent": "aren't", "shouldnt": "shouldn't", "couldnt": "couldn't",
        "wouldnt": "wouldn't", "didnt": "didn't",
    }
    conj_for_commas = {"but", "however", "although", "though", "because", "so"}
    fillers_en = {"uh", "um", "er", "eh", "hmm", "mm", "uhm", "uhhh", "mmm"}

    new_tokens = []
    for i, tok in enumerate(tokens):
        m = re.match(r"([A-Za-z']+)([^A-Za-z']*)", tok)
        if m:
            word, punct = m.group(1), m.group(2)
        else:
            word, punct = tok, ""

        low = word.lower()

        if low in fillers_en:
            if new_tokens and not new_tokens[-1].endswith((".", "!", "?", "...", ",")):
                new_tokens[-1] = new_tokens[-1] + "..."
            continue

        if low == "i":
            word = "I"
        elif low in corrections:
            word = corrections[low]

        if i > 0 and low in conj_for_commas and new_tokens:
            prev = new_tokens[-1]
            if not prev.endswith((",", ".", "!", "?", ";", ":")):
                new_tokens[-1] = prev + ","

        new_tokens.append(word + punct)

    if pauses:
        new_tokens = apply_pause_punctuation(new_tokens, pauses, "en")

    text = " ".join(new_tokens)
    text = capitalize_sentences(text)
    text = text.rstrip()
    if text and text[-1] not in ".!?…":
        text += "."
    return text


def fix_russian_paragraph(text: str, pauses=None) -> str:
    text = text.strip()
    if not text:
        return text

    text = re.sub(r"\s+", " ", text)
    tokens = text.split(" ")

    conj_ru = {"но", "а", "однако", "зато", "поэтому"}
    fillers_ru = {"э", "ээ", "эээ", "мм", "м-м", "ну", "типо", "типа"}

    new_tokens = []
    for i, tok in enumerate(tokens):
        base = tok.strip(",.?!:;…").lower()

        if base in fillers_ru:
            if new_tokens and not new_tokens[-1].endswith((".", "!", "?", "...", ",")):
                new_tokens[-1] = new_tokens[-1] + "..."
            continue

        if i > 0 and base in conj_ru and new_tokens:
            prev = new_tokens[-1]
            if not prev.endswith((",", ".", "!", "?", ";", ":")):
                new_tokens[-1] = prev + ","

        new_tokens.append(tok)

    if pauses:
        new_tokens = apply_pause_punctuation(new_tokens, pauses, "ru")

    text = " ".join(new_tokens)
    text = capitalize_sentences(text)
    text = text.rstrip()
    if text and text[-1] not in ".!?…":
        text += "."
    return text


def _looks_like_command(text: str) -> bool:
    t = text.lower().strip().replace('ё', 'е')
    prefixes = (
        'open ', 'open the ', 'run ', 'launch ', 'start ', 'open file ', 'open folder ', 'open website ', 'open site ',
        'search ', 'search for ', 'find ', 'find file ', 'find on web ', 'remind me ', 'send email ', 'send an email ', 'email ',
        'открой ', 'запусти ', 'открой файл ', 'открой папку ', 'открой сайт ', 'найди ', 'найди файл ', 'поищи ', 'поиск ', 'напомни ',
        'отправь письмо ', 'отправить письмо ', 'отправь email '
    )
    return any(t.startswith(prefix) for prefix in prefixes)


def ai_postprocess(asr_text: str, language: str | None = None, pauses=None) -> dict:
    corrected = asr_text.strip()
    if not corrected:
        return {"corrected_text": ""}

    if _looks_like_command(corrected):
        corrected = re.sub(r'\s+', ' ', corrected).strip().rstrip('.,!?;:')
        return {"corrected_text": corrected}

    lang = language or detect_lang_from_text(corrected)
    if lang == "ru":
        corrected = fix_russian_paragraph(corrected, pauses)
    else:
        corrected = fix_english_paragraph(corrected, pauses)

    return {"corrected_text": corrected}
