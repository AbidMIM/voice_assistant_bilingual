import json
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd
from vosk import Model, KaldiRecognizer

try:
    from pydub import AudioSegment
    from pydub.utils import which as pydub_which
    HAVE_PYDUB = True
except ImportError:
    HAVE_PYDUB = False
    def pydub_which(name: str):
        return None

from config import DEFAULT_TRIM_THRESHOLD, DEFAULT_TRIM_PAD_MS, load_settings
from text_processing import trim_silence, normalize_int16, resample_to_16k, detect_pauses

if HAVE_PYDUB:
    AudioSegment.converter = pydub_which('ffmpeg') or r'C:\ffmpeg\bin\ffmpeg.exe'
    AudioSegment.ffprobe = pydub_which('ffprobe') or r'C:\ffmpeg\bin\ffprobe.exe'


class AudioService:
    def __init__(self, language: str = 'ru'):
        self.language = language
        self._vosk_models = {}

    def set_language(self, language: str):
        self.language = language

    def _model_path_for(self, language: str):
        settings = load_settings()
        rel = settings.get('vosk_models', {}).get(language)
        if rel:
            p = Path(rel)
            if not p.is_absolute():
                p = Path(__file__).resolve().parent / p
            return p
        return Path(__file__).resolve().parent / 'models'

    def _load_model(self, language: str):
        if language not in self._vosk_models:
            model_path = self._model_path_for(language)
            if not model_path.exists():
                raise FileNotFoundError(f'Vosk model not found for {language}: {model_path}')
            self._vosk_models[language] = Model(str(model_path))
        return self._vosk_models[language]

    def list_input_devices(self):
        devices = sd.query_devices()
        result = []
        for i, d in enumerate(devices):
            if d.get('max_input_channels', 0) > 0:
                result.append({'index': i, 'name': d['name'], 'samplerate': int(d.get('default_samplerate', 16000) or 16000)})
        return result

    def recognize_int16_samples(self, samples: np.ndarray, sample_rate: int, threshold: int = DEFAULT_TRIM_THRESHOLD, language: str | None = None):
        lang = language or self.language
        if samples.size == 0:
            return {'text': '', 'pauses': []}
        pad_samples = int(sample_rate * (DEFAULT_TRIM_PAD_MS / 1000.0))
        samples = trim_silence(samples, threshold=threshold, pad_samples=pad_samples)
        pauses = detect_pauses(samples, sample_rate, silence_threshold=threshold)
        samples = normalize_int16(samples)
        samples_16k = resample_to_16k(samples, sample_rate)
        rec = KaldiRecognizer(self._load_model(lang), 16000)
        rec.SetWords(True)
        for i in range(0, len(samples_16k), 4000):
            rec.AcceptWaveform(samples_16k[i:i+4000].tobytes())
        final = json.loads(rec.FinalResult())
        return {'text': final.get('text', '').strip(), 'pauses': pauses}

    def recognize_file(self, path: str, language: str | None = None):
        ext = Path(path).suffix.lower()
        if ext == '.wav':
            with wave.open(path, 'rb') as wf:
                channels = wf.getnchannels(); sample_width = wf.getsampwidth(); framerate = wf.getframerate(); frames = wf.readframes(wf.getnframes())
            if sample_width != 2:
                raise ValueError('Only 16-bit WAV is directly supported. Convert file or use ffmpeg/pydub.')
            samples = np.frombuffer(frames, dtype=np.int16)
            if channels > 1:
                samples = samples[::channels]
            return self.recognize_int16_samples(samples, framerate, language=language)
        if not HAVE_PYDUB:
            raise RuntimeError('This file format requires pydub + ffmpeg.')
        sound = AudioSegment.from_file(path).set_channels(1).set_frame_rate(16000).set_sample_width(2)
        samples = np.frombuffer(sound.raw_data, dtype=np.int16)
        return self.recognize_int16_samples(samples, 16000, language=language)

    def speak_text(self, text: str):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
        except Exception:
            pass
