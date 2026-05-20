# Local Voice Assistant - Bilingual TaskBot

## What is new
- Russian and English Vosk selection from the UI.
- Assistant mode switch: `chat`, `tasks`, `hybrid`.
- Better task execution: `open calculator`, `открой калькулятор`, websites, folders, files, reminders, basic SMTP email.
- Ollama model list appears in the info panel.

## Required model folders
Place your Vosk models here:
- `models/vosk-model-small-ru-0.22`
- `models/vosk-model-small-en-us-0.15`

If you only have one language now, keep using that language in the dropdown until you download the second model.

## Ollama
Set `ollama_model` in `settings.json` to the exact model from `ollama list`.
Examples:
- `llama3.2:1b`
- `gemma3:1b`
- `qwen2.5:1.5b`

## Example commands
- `open calculator`
- `открой калькулятор`
- `open website youtube.com`
- `search for python lists`
- `найди файл report`
- `remind me in 10 minutes to drink water`
- `send email to test@example.com subject Hello body Hi`

## Email
Fill SMTP fields in `settings.json` before using email.

## Note
MP3/M4A still require FFmpeg for file input.
