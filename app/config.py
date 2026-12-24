from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "schemes.json"
STATIC_DIR = BASE_DIR / "static"

SUPPORTED_LANGUAGES = [
    {"code": "auto", "name": "Auto-detect", "native_name": "Auto-detect", "speech_code": "en-IN"},
    {"code": "en", "name": "English", "native_name": "English", "speech_code": "en-IN"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "speech_code": "hi-IN"},
    {"code": "bn", "name": "Bengali", "native_name": "বাংলা", "speech_code": "bn-IN"},
    {"code": "mr", "name": "Marathi", "native_name": "मराठी", "speech_code": "mr-IN"},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "speech_code": "ta-IN"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "speech_code": "te-IN"},
    {"code": "gu", "name": "Gujarati", "native_name": "ગુજરાતી", "speech_code": "gu-IN"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "speech_code": "kn-IN"},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "speech_code": "ml-IN"},
    {"code": "pa", "name": "Punjabi", "native_name": "ਪੰਜਾਬੀ", "speech_code": "pa-IN"},
    {"code": "or", "name": "Odia", "native_name": "ଓଡ଼ିଆ", "speech_code": "or-IN"},
    {"code": "ur", "name": "Urdu", "native_name": "اردو", "speech_code": "ur-IN"},
]

LANGUAGE_MAP = {lang["code"]: lang for lang in SUPPORTED_LANGUAGES}


@dataclass(frozen=True)
class Settings:
    ai_provider: str
    gemini_api_key: str
    gemini_model: str
    openai_api_key: str
    openai_model: str
    openrouter_api_key: str
    openrouter_model: str
    database_url: str = ""

    @property
    def active_provider(self) -> str | None:
        pref = self.ai_provider.lower().strip()
        if pref == "gemini" and self.gemini_api_key:
            return "gemini"
        if pref == "openai" and self.openai_api_key:
            return "openai"
        if pref == "openrouter" and self.openrouter_api_key:
            return "openrouter"
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        if self.openrouter_api_key:
            return "openrouter"
        return None


def get_settings() -> Settings:
    """Reload .env and return current AI configuration."""
    load_dotenv(BASE_DIR / ".env", override=True)
    return Settings(
        ai_provider=os.getenv("AI_PROVIDER", "gemini"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash").strip() or "google/gemini-2.5-flash",
        database_url=os.getenv("DATABASE_URL", "").strip(),
    )
