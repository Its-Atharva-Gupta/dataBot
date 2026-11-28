"""Tests never read the project's .env: it may hold a real API key, and a test must never spend it."""

import os

from app.config import Settings, get_settings

Settings.model_config["env_file"] = None
for key in ("DEEPSEEK_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_COMPATIBLE_API_KEY"):
    os.environ.pop(key, None)
get_settings.cache_clear()
