"""
Every language Harmony will speak.

The list is deliberately wide rather than deep. A language entry says what the
language is called, how it is written, and what it needs to be heard and spoken.
Command coverage per language lives in `lexicon.py` and is honest about its own
limits: English and the major languages have real command vocabularies, the rest
have greetings and the core set, and Harmony falls back to English rather than
pretending to understand something she does not.

Two things are separated on purpose:

* `stt` is the tag handed to the browser's speech recognition. If the browser
  has no model for it, recognition fails loudly and Harmony says so.
* `tts` is the list of macOS voices that can speak it. If none is installed,
  Harmony still replies in text and says which voice to download.

Nothing here is aspirational. Every field is used by something.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# code, English name, native name, right-to-left, script, speech tags, mac voices
_LANGUAGES: List[Dict[str, Any]] = [
    # ── South Asia first: these are the ones the boss actually speaks ──
    {"code": "ur-PK", "name": "Urdu", "native": "اردو", "rtl": True, "script": "Arabic",
     "mac_voices": ["Lekha", "Rishi", "Veena"], "greeting": "السلام علیکم"},
    {"code": "en-US", "name": "English", "native": "English", "rtl": False, "script": "Latin",
     "mac_voices": ["Samantha", "Alex", "Ava"], "greeting": "Good evening"},
    {"code": "en-GB", "name": "English (British)", "native": "English", "rtl": False, "script": "Latin",
     "mac_voices": ["Daniel", "Kate", "Serena"], "greeting": "Good evening"},
    {"code": "hi-IN", "name": "Hindi", "native": "हिन्दी", "rtl": False, "script": "Devanagari",
     "mac_voices": ["Lekha", "Rishi", "Veena"], "greeting": "नमस्ते"},
    {"code": "pa-IN", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "rtl": False, "script": "Gurmukhi",
     "mac_voices": ["Lekha"], "greeting": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ"},
    {"code": "bn-BD", "name": "Bengali", "native": "বাংলা", "rtl": False, "script": "Bengali",
     "mac_voices": [], "greeting": "নমস্কার"},
    {"code": "sd-PK", "name": "Sindhi", "native": "سنڌي", "rtl": True, "script": "Arabic",
     "mac_voices": [], "greeting": "السلام عليڪم"},
    {"code": "ps-AF", "name": "Pashto", "native": "پښتو", "rtl": True, "script": "Arabic",
     "mac_voices": [], "greeting": "السلام عليکم"},

    # ── Middle East and North Africa ──
    {"code": "ar-SA", "name": "Arabic", "native": "العربية", "rtl": True, "script": "Arabic",
     "mac_voices": ["Majed", "Maged"], "greeting": "السلام عليكم"},
    {"code": "fa-IR", "name": "Persian", "native": "فارسی", "rtl": True, "script": "Arabic",
     "mac_voices": [], "greeting": "سلام"},
    {"code": "tr-TR", "name": "Turkish", "native": "Türkçe", "rtl": False, "script": "Latin",
     "mac_voices": ["Yelda", "Cem"], "greeting": "Merhaba"},
    {"code": "he-IL", "name": "Hebrew", "native": "עברית", "rtl": True, "script": "Hebrew",
     "mac_voices": ["Carmit"], "greeting": "שלום"},

    # ── Europe ──
    {"code": "es-ES", "name": "Spanish", "native": "Español", "rtl": False, "script": "Latin",
     "mac_voices": ["Monica", "Paulina", "Jorge", "Diego"], "greeting": "Buenas tardes"},
    {"code": "fr-FR", "name": "French", "native": "Français", "rtl": False, "script": "Latin",
     "mac_voices": ["Thomas", "Amélie", "Audrey"], "greeting": "Bonsoir"},
    {"code": "de-DE", "name": "German", "native": "Deutsch", "rtl": False, "script": "Latin",
     "mac_voices": ["Anna", "Markus"], "greeting": "Guten Abend"},
    {"code": "it-IT", "name": "Italian", "native": "Italiano", "rtl": False, "script": "Latin",
     "mac_voices": ["Alice", "Luca"], "greeting": "Buonasera"},
    {"code": "pt-BR", "name": "Portuguese", "native": "Português", "rtl": False, "script": "Latin",
     "mac_voices": ["Luciana", "Joana", "Felipe"], "greeting": "Boa noite"},
    {"code": "nl-NL", "name": "Dutch", "native": "Nederlands", "rtl": False, "script": "Latin",
     "mac_voices": ["Xander"], "greeting": "Goedenavond"},
    {"code": "pl-PL", "name": "Polish", "native": "Polski", "rtl": False, "script": "Latin",
     "mac_voices": ["Zosia"], "greeting": "Dobry wieczór"},
    {"code": "ru-RU", "name": "Russian", "native": "Русский", "rtl": False, "script": "Cyrillic",
     "mac_voices": ["Milena", "Yuri"], "greeting": "Добрый вечер"},
    {"code": "uk-UA", "name": "Ukrainian", "native": "Українська", "rtl": False, "script": "Cyrillic",
     "mac_voices": [], "greeting": "Добрий вечір"},
    {"code": "el-GR", "name": "Greek", "native": "Ελληνικά", "rtl": False, "script": "Greek",
     "mac_voices": ["Melina"], "greeting": "Καλησπέρα"},
    {"code": "sv-SE", "name": "Swedish", "native": "Svenska", "rtl": False, "script": "Latin",
     "mac_voices": ["Alva", "Oskar"], "greeting": "God kväll"},
    {"code": "da-DK", "name": "Danish", "native": "Dansk", "rtl": False, "script": "Latin",
     "mac_voices": ["Sara", "Magnus"], "greeting": "God aften"},
    {"code": "no-NO", "name": "Norwegian", "native": "Norsk", "rtl": False, "script": "Latin",
     "mac_voices": ["Nora", "Henrik"], "greeting": "God kveld"},
    {"code": "fi-FI", "name": "Finnish", "native": "Suomi", "rtl": False, "script": "Latin",
     "mac_voices": ["Satu"], "greeting": "Hyvää iltaa"},
    {"code": "cs-CZ", "name": "Czech", "native": "Čeština", "rtl": False, "script": "Latin",
     "mac_voices": ["Zuzana"], "greeting": "Dobrý večer"},
    {"code": "ro-RO", "name": "Romanian", "native": "Română", "rtl": False, "script": "Latin",
     "mac_voices": ["Ioana"], "greeting": "Bună seara"},
    {"code": "hu-HU", "name": "Hungarian", "native": "Magyar", "rtl": False, "script": "Latin",
     "mac_voices": ["Tünde"], "greeting": "Jó estét"},
    {"code": "ca-ES", "name": "Catalan", "native": "Català", "rtl": False, "script": "Latin",
     "mac_voices": ["Montse"], "greeting": "Bona tarda"},

    # ── Asia Pacific ──
    {"code": "zh-CN", "name": "Chinese (Simplified)", "native": "简体中文", "rtl": False, "script": "Han",
     "mac_voices": ["Ting-Ting", "Mei-Jia"], "greeting": "晚上好"},
    {"code": "zh-TW", "name": "Chinese (Traditional)", "native": "繁體中文", "rtl": False, "script": "Han",
     "mac_voices": ["Mei-Jia", "Sin-ji"], "greeting": "晚上好"},
    {"code": "ja-JP", "name": "Japanese", "native": "日本語", "rtl": False, "script": "Japanese",
     "mac_voices": ["Kyoko", "Otoya"], "greeting": "こんばんは"},
    {"code": "ko-KR", "name": "Korean", "native": "한국어", "rtl": False, "script": "Hangul",
     "mac_voices": ["Yuna"], "greeting": "안녕하세요"},
    {"code": "th-TH", "name": "Thai", "native": "ไทย", "rtl": False, "script": "Thai",
     "mac_voices": ["Kanya"], "greeting": "สวัสดี"},
    {"code": "vi-VN", "name": "Vietnamese", "native": "Tiếng Việt", "rtl": False, "script": "Latin",
     "mac_voices": ["Linh"], "greeting": "Chào buổi tối"},
    {"code": "id-ID", "name": "Indonesian", "native": "Bahasa Indonesia", "rtl": False, "script": "Latin",
     "mac_voices": ["Damayanti"], "greeting": "Selamat malam"},
    {"code": "ms-MY", "name": "Malay", "native": "Bahasa Melayu", "rtl": False, "script": "Latin",
     "mac_voices": ["Damayanti"], "greeting": "Selamat malam"},
    {"code": "tl-PH", "name": "Filipino", "native": "Filipino", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Magandang gabi"},

    # ── Africa ──
    {"code": "sw-KE", "name": "Swahili", "native": "Kiswahili", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Habari za jioni"},
    {"code": "am-ET", "name": "Amharic", "native": "አማርኛ", "rtl": False, "script": "Ethiopic",
     "mac_voices": [], "greeting": "እንደምን አለህ"},
    {"code": "ha-NG", "name": "Hausa", "native": "Hausa", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Barka da yamma"},
    {"code": "yo-NG", "name": "Yoruba", "native": "Yorùbá", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Ẹ ku irọlẹ"},

    # ── Others ──
    {"code": "az-AZ", "name": "Azerbaijani", "native": "Azərbaycan", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Axşamınız xeyir"},
    {"code": "kk-KZ", "name": "Kazakh", "native": "Қазақ", "rtl": False, "script": "Cyrillic",
     "mac_voices": [], "greeting": "Қайырлы кеш"},
    {"code": "uz-UZ", "name": "Uzbek", "native": "Oʻzbek", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Xayrli kech"},
    {"code": "sq-AL", "name": "Albanian", "native": "Shqip", "rtl": False, "script": "Latin",
     "mac_voices": [], "greeting": "Mirëmbrëma"},
    {"code": "hy-AM", "name": "Armenian", "native": "Հայերեն", "rtl": False, "script": "Armenian",
     "mac_voices": [], "greeting": "Բարի երեկո"},
    {"code": "ka-GE", "name": "Georgian", "native": "ქართული", "rtl": False, "script": "Georgian",
     "mac_voices": [], "greeting": "საღამო მშვიდობისა"},
]

DEFAULT_LANGUAGE = "en-US"

_BY_CODE = {lang["code"]: lang for lang in _LANGUAGES}


def all_languages() -> List[Dict[str, Any]]:
    return [dict(lang) for lang in _LANGUAGES]


def get(code: Optional[str]) -> Dict[str, Any]:
    """The requested language, falling back to English rather than failing."""
    if not code:
        return dict(_BY_CODE[DEFAULT_LANGUAGE])

    wanted = code.strip()
    if wanted in _BY_CODE:
        return dict(_BY_CODE[wanted])

    # Accept a bare language ("ur") and match the first regional variant.
    base = wanted.split("-")[0].lower()
    for tag, lang in _BY_CODE.items():
        if tag.split("-")[0].lower() == base:
            return dict(lang)

    return dict(_BY_CODE[DEFAULT_LANGUAGE])


def exists(code: str) -> bool:
    if not code:
        return False
    if code in _BY_CODE:
        return True
    base = code.split("-")[0].lower()
    return any(tag.split("-")[0].lower() == base for tag in _BY_CODE)


def count() -> int:
    return len(_LANGUAGES)


def rtl(code: Optional[str]) -> bool:
    return bool(get(code).get("rtl"))


def greeting(code: Optional[str]) -> str:
    return str(get(code).get("greeting") or "Hello")


def describe(code: Optional[str], installed_voices: Optional[List[str]] = None) -> Dict[str, Any]:
    """A language plus whether it can actually be spoken on this Mac."""
    lang = get(code)
    installed = {name.lower() for name in (installed_voices or [])}

    voice = None
    for candidate in lang.get("mac_voices") or []:
        if candidate.lower() in installed:
            voice = candidate
            break

    out = dict(lang)
    out["speech_voice"] = voice
    out["can_speak"] = bool(voice)
    if not voice:
        wanted = (lang.get("mac_voices") or ["a matching voice"])[0]
        out["speech_hint"] = (
            f"No {lang['name']} voice is installed. Download {wanted} in System "
            f"Settings, Accessibility, Spoken Content, System Voice, Manage Voices."
        )
    else:
        out["speech_hint"] = None
    return out
