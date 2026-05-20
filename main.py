import os
import queue
import threading
import time

import numpy as np
import sounddevice as sd
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog

from assistant_core import AssistantCore
from audio_service import AudioService
from config import VU_MAX, DEFAULT_TRIM_THRESHOLD, load_settings, save_settings
from text_processing import ai_postprocess, detect_lang_from_text


class AssistantApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Local Voice Assistant - TaskBot')
        self.geometry('1180x860')
        self.minsize(980, 720)

        self.settings = load_settings()
        self.audio = AudioService(language=self.settings.get('asr_language', 'ru'))
        self.assistant = AssistantCore(
            model_name=self.settings.get('ollama_model', 'llama3.2:1b'),
            ollama_host=self.settings.get('ollama_host', 'http://127.0.0.1:11434'),
            mode=self.settings.get('assistant_mode', 'hybrid'),
        )

        self.recording = False
        self.chunks = []
        self.level_q = queue.Queue()
        self.device_map = {}

        self._build_ui()
        self._populate_devices()
        self._refresh_info()
        self._tick_vu()
        self._tick_reminders()
        self.protocol('WM_DELETE_WINDOW', self.on_close)

    def _build_ui(self):
        pad = {'padx': 8, 'pady': 6}
        top = ttk.Frame(self); top.pack(fill='x', **pad)
        ttk.Label(top, text='Device:').pack(side='left')
        self.device_var = tk.StringVar()
        self.device_cb = ttk.Combobox(top, textvariable=self.device_var, state='readonly', width=45)
        self.device_cb.pack(side='left', padx=6)
        ttk.Button(top, text='Refresh devices', command=self._populate_devices).pack(side='left', padx=4)

        ttk.Label(top, text='ASR language:').pack(side='left', padx=(12, 4))
        self.lang_var = tk.StringVar(value=self.settings.get('asr_language', 'ru'))
        self.lang_cb = ttk.Combobox(top, textvariable=self.lang_var, state='readonly', width=10, values=['ru', 'en'])
        self.lang_cb.pack(side='left')
        self.lang_cb.bind('<<ComboboxSelected>>', lambda e: self._apply_runtime_settings())

        ttk.Label(top, text='Mode:').pack(side='left', padx=(12, 4))
        self.mode_var = tk.StringVar(value=self.settings.get('assistant_mode', 'hybrid'))
        self.mode_cb = ttk.Combobox(top, textvariable=self.mode_var, state='readonly', width=10, values=['chat', 'tasks', 'hybrid'])
        self.mode_cb.pack(side='left')
        self.mode_cb.bind('<<ComboboxSelected>>', lambda e: self._apply_runtime_settings())

        ttk.Button(top, text='Reload settings', command=self._reload_settings).pack(side='left', padx=4)
        self.status_var = tk.StringVar(value='Ready')
        ttk.Label(top, textvariable=self.status_var).pack(side='right')

        thr = ttk.Frame(self); thr.pack(fill='x', **pad)
        ttk.Label(thr, text='Silence threshold:').pack(side='left')
        self.thr_var = tk.IntVar(value=DEFAULT_TRIM_THRESHOLD)
        ttk.Scale(thr, from_=100, to=1500, orient='horizontal', variable=self.thr_var).pack(side='left', fill='x', expand=True, padx=8)
        self.thr_label = ttk.Label(thr, textvariable=self.thr_var)
        self.thr_label.pack(side='right')

        vu = ttk.Frame(self); vu.pack(fill='x', **pad)
        ttk.Label(vu, text='Mic level:').pack(side='left')
        self.vu = ttk.Progressbar(vu, maximum=VU_MAX)
        self.vu.pack(side='left', fill='x', expand=True, padx=8)

        btns = ttk.Frame(self); btns.pack(fill='x', **pad)
        ttk.Button(btns, text='Start (S)', command=self.start_recording).pack(side='left')
        self.stop_btn = ttk.Button(btns, text='Stop (E)', command=self.stop_recording, state='disabled'); self.stop_btn.pack(side='left', padx=6)
        ttk.Button(btns, text='Open audio file…', command=self.open_file_and_process).pack(side='left', padx=6)
        ttk.Button(btns, text='Recognize Audio', command=self.handle_typed_text).pack(side='left', padx=6)
        ttk.Button(btns, text='Clear dialog', command=self.clear_dialog).pack(side='left', padx=6)

        out = ttk.Frame(self); out.pack(fill='both', expand=True, **pad)
        left = ttk.Frame(out); left.pack(side='left', fill='both', expand=True)
        right = ttk.Frame(out); right.pack(side='left', fill='both', expand=True)

        self.asr_box = self._add_box(left, 'Recognized text')
        self.cleaned_box = self._add_box(left, 'Processed user text')
        self.answer_box = self._add_box(left, 'Assistant answer')
        self.input_box = self._add_box(left, 'Recognize Audio')

        self.history_box = self._add_box(right, 'Dialog history')
        self.info_box = self._add_box(right, 'System info')

        self.bind_all('<Key>', self._hotkeys)

    def _add_box(self, parent, title):
        frame = ttk.LabelFrame(parent, text=title); frame.pack(fill='both', expand=True, pady=6)
        box = scrolledtext.ScrolledText(frame, height=6, wrap='word'); box.pack(fill='both', expand=True)
        box.configure(font=('Consolas', 11))
        return box

    def _refresh_info(self):
        models = self.assistant.llm.list_models()
        text = (
            'Modes:\n'
            '- chat: prefer chatbot replies\n'
            '- tasks: prefer local actions\n'
            '- hybrid: actions first, then chat\n\n'
            'Examples:\n'
            '- open calculator\n'
            '- открой калькулятор\n'
            '- search for python lists\n'
            '- найди файл report\n'
            '- remind me in 10 minutes to drink water\n'
            '- send email to test@example.com subject Hello body Hi there\n\n'
            f'Ollama models: {", ".join(models) if models else "not detected"}\n'
            f'Current model: {self.settings.get("ollama_model")}'
        )
        self.info_box.delete('1.0', 'end')
        self.info_box.insert('end', text)

    def _apply_runtime_settings(self):
        self.settings['asr_language'] = self.lang_var.get()
        self.settings['assistant_mode'] = self.mode_var.get()
        save_settings(self.settings)
        self.audio.set_language(self.lang_var.get())
        self.assistant.set_mode(self.mode_var.get())
        self.status_var.set(f"Language={self.lang_var.get()} Mode={self.mode_var.get()}")

    def _reload_settings(self):
        self.settings = load_settings()
        self.lang_var.set(self.settings.get('asr_language', 'ru'))
        self.mode_var.set(self.settings.get('assistant_mode', 'hybrid'))
        self.audio = AudioService(language=self.lang_var.get())
        self.assistant = AssistantCore(
            model_name=self.settings.get('ollama_model', 'llama3.2:1b'),
            ollama_host=self.settings.get('ollama_host', 'http://127.0.0.1:11434'),
            mode=self.mode_var.get(),
        )
        self._refresh_info()
        self.status_var.set('Settings reloaded')

    def _populate_devices(self):
        self.device_map.clear()
        labels = []
        for d in self.audio.list_input_devices():
            label = f"[{d['index']}] {d['name']} — {d['samplerate']} Hz"
            labels.append(label); self.device_map[label] = d['index']
        self.device_cb['values'] = labels
        if labels:
            self.device_var.set(labels[0])

    def start_recording(self):
        if self.recording:
            return
        label = self.device_var.get()
        if label not in self.device_map:
            messagebox.showerror('Device', 'Choose an input device first.')
            return
        self.device_idx = self.device_map[label]
        dev_info = sd.query_devices(self.device_idx)
        self.sr_hz = int(dev_info.get('default_samplerate', 16000) or 16000)
        self.chunks = []
        self.recording = True
        self.stop_btn.configure(state='normal')
        self.status_var.set('Recording...')

        def callback(indata, frames, time_info, status):
            if self.recording:
                self.chunks.append(indata.copy())
                rms = float(np.sqrt(np.mean(indata.astype(np.float32) ** 2))) * 32768.0
                try: self.level_q.put_nowait(min(rms, VU_MAX))
                except queue.Full: pass

        def run_stream():
            try:
                with sd.InputStream(samplerate=self.sr_hz, channels=1, dtype='int16', device=self.device_idx, callback=callback, blocksize=0, latency='low'):
                    while self.recording: time.sleep(0.05)
            except Exception as e:
                self.after(0, lambda: messagebox.showerror('Audio error', str(e)))
                self.recording = False
        threading.Thread(target=run_stream, daemon=True).start()

    def stop_recording(self):
        if not self.recording:
            return
        self.recording = False
        self.stop_btn.configure(state='disabled')
        self.status_var.set('Processing audio...')
        threading.Thread(target=self._process_captured_audio, daemon=True).start()

    def _process_captured_audio(self):
        if not self.chunks:
            self._set_text(self.asr_box, 'No audio captured.')
            self.status_var.set('Ready')
            return
        samples = np.concatenate(self.chunks, axis=0).flatten()
        try:
            result = self.audio.recognize_int16_samples(samples, self.sr_hz, threshold=int(self.thr_var.get()), language=self.lang_var.get())
            self._handle_recognition_result(result)
        except Exception as e:
            self._set_text(self.answer_box, f'ASR error: {e}')
        self.status_var.set('Ready')

    def open_file_and_process(self):
        path = filedialog.askopenfilename(title='Select audio file', filetypes=(("Audio files", "*.wav *.flac *.aiff *.aif *.mp3 *.m4a *.ogg *.wma"), ("All files", "*.*")))
        if not path: return
        threading.Thread(target=self._process_audio_file, args=(path,), daemon=True).start()

    def _process_audio_file(self, path: str):
        self.status_var.set('Processing file...')
        self._set_text(self.asr_box, f'[Processing file] {os.path.basename(path)}')
        try:
            result = self.audio.recognize_file(path, language=self.lang_var.get())
            self._handle_recognition_result(result)
        except Exception as e:
            self._set_text(self.answer_box, f'File/ASR error: {e}')
        self.status_var.set('Ready')

    def handle_typed_text(self):
        text = self.input_box.get('1.0', 'end').strip()
        if text: self._handle_user_text(text)

    def _handle_recognition_result(self, result):
        text = result.get('text', '').strip(); pauses = result.get('pauses', [])
        if not text:
            self._set_text(self.asr_box, '🙈 Didn’t catch that.')
            return
        self._set_text(self.asr_box, text)
        lang_hint = self.lang_var.get() if self.lang_var.get() in ('ru', 'en') else detect_lang_from_text(text)
        fixed = ai_postprocess(text, language=lang_hint, pauses=pauses).get('corrected_text', text)
        self._set_text(self.cleaned_box, fixed)
        self._handle_user_text(fixed)

    def _handle_user_text(self, text: str):
        answer = self.assistant.process_text(text)
        self._set_text(self.answer_box, answer)
        self._append_history('User', text)
        self._append_history('Assistant', answer)
        if self.settings.get('speak_answers'):
            threading.Thread(target=self.audio.speak_text, args=(answer,), daemon=True).start()

    def _append_history(self, role: str, text: str):
        self.history_box.insert('end', f'{role}: {text}\n\n'); self.history_box.see('end')

    def clear_dialog(self):
        for box in [self.history_box, self.answer_box, self.cleaned_box, self.input_box, self.asr_box]:
            box.delete('1.0', 'end')
        self.status_var.set('Dialog cleared')

    def _set_text(self, widget, text):
        widget.delete('1.0', 'end'); widget.insert('end', text)

    def _tick_vu(self):
        try:
            while True: self.vu['value'] = self.level_q.get_nowait()
        except queue.Empty:
            pass
        self.after(50, self._tick_vu)

    def _tick_reminders(self):
        try: self.assistant.check_due_reminders(self._on_reminder_due)
        except Exception: pass
        self.after(15000, self._tick_reminders)

    def _on_reminder_due(self, text):
        self._append_history('Reminder', text)
        messagebox.showinfo('Reminder', text)
        if self.settings.get('speak_answers'):
            threading.Thread(target=self.audio.speak_text, args=(text,), daemon=True).start()

    def _hotkeys(self, event):
        k = event.keysym.lower()
        if k == 's': self.start_recording()
        elif k == 'e': self.stop_recording()
        elif k == 'q': self.on_close()

    def on_close(self):
        self.recording = False
        self.destroy()


if __name__ == '__main__':
    app = AssistantApp()
    app.mainloop()
