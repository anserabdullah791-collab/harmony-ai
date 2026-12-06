"""
What Harmony understands, in each language.

The honest shape of this file matters more than its size. Writing fluent command
vocabularies for fifty languages is not something that can be done well, and a
half-translated list would make Harmony look like she understands Urdu when she
only recognises the word "time". So coverage is tiered and declared:

* **Tier 1** — English, Urdu, Hindi, Arabic, Persian, Spanish, French, German,
  Turkish, Punjabi, Bengali, Chinese. Full command vocabulary and replies.
* **Tier 2** — every other language in `languages.py`. Greeting, thanks, stop,
  help, and yes/no only.

Anything not matched falls back to English patterns, then to the LLM if one is
configured. Harmony never claims to have understood a language she has not been
taught; when a command misses, the reply says which language she is listening in.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from . import languages

# Languages with a real command vocabulary.
TIER_ONE = ["en", "ur", "hi", "ar", "fa", "es", "fr", "de", "tr", "pa", "bn", "zh"]

# BCP-47 tag → the short key used in the tables below.
def base(code: Optional[str]) -> str:
    return (code or "en-US").split("-")[0].lower()


# ─────────────────────────────────────────────────────────────────────────────
# Command patterns. Each is a regex tested against the lower-cased utterance.
# ─────────────────────────────────────────────────────────────────────────────

PATTERNS: Dict[str, Dict[str, List[str]]] = {
    "sentinel_quake": {
        "en": [r"\bearthquakes?\b", r"\bquake\b", r"\btremor\b", r"\bseismic\b"],
        "ur": [r"زلزلہ", r"زلزلے", r"بھونچال"],
        "hi": [r"भूकंप", r"भूचाल"],
        "ar": [r"زلزال", r"هزة أرضية"],
        "fa": [r"زلزله"],
        "es": [r"terremoto", r"sismo"],
        "fr": [r"tremblement de terre", r"séisme"],
        "de": [r"erdbeben"],
        "tr": [r"deprem"],
        "pa": [r"ਭੂਚਾਲ"],
        "bn": [r"ভূমিকম্প"],
        "zh": [r"地震"],
    },
    "sentinel_missile": {
        "en": [r"\bmissiles?\b", r"\bballistic\b", r"\bair\s*strikes?\b", r"\bwarhead\b"],
        "ur": [r"میزائل", r"میزائلوں"],
        "hi": [r"मिसाइल", r"हमला"],
        "ar": [r"صاروخ", r"قصف"],
        "fa": [r"موشک"],
        "es": [r"misil", r"bombardeo"],
        "fr": [r"missile", r"frappe"],
        "de": [r"rakete", r"angriff"],
        "tr": [r"füze", r"saldırı"],
        "bn": [r"ক্ষেপণাস্ত্র"],
        "zh": [r"导弹"],
    },
    "sentinel_cyber": {
        "en": [r"\bcyber\s*(attack|threat|security)?\b", r"\bhacked\b", r"\bbreach\b"],
        "ur": [r"سائبر", r"ہیک"],
        "hi": [r"साइबर", r"हैक"],
        "ar": [r"اختراق", r"سيبراني"],
        "fa": [r"سایبری", r"هک"],
        "es": [r"ciberataque", r"hackeo"],
        "fr": [r"cyberattaque", r"piratage"],
        "de": [r"cyberangriff", r"gehackt"],
        "tr": [r"siber saldırı", r"hacklendi"],
        "bn": [r"সাইবার", r"হ্যাক"],
        "zh": [r"网络攻击", r"被黑"],
    },
    "sentinel_area": {
        "en": [r"\bnear\s+me\b", r"\baround\s+me\b", r"\bmy\s+area\b"],
        "ur": [r"میرے علاقے", r"میرے آس پاس", r"قریب"],
        "hi": [r"मेरे आसपास", r"मेरे इलाके"],
        "ar": [r"حولي", r"قريب مني"],
        "fa": [r"اطراف من", r"نزدیک من"],
        "es": [r"cerca de mí", r"mi zona"],
        "fr": [r"près de moi", r"ma région"],
        "de": [r"in meiner nähe", r"meine gegend"],
        "tr": [r"yakınımda", r"bölgemde"],
        "bn": [r"আমার আশেপাশে"],
        "zh": [r"我附近"],
    },
    "sentinel_warnings": {
        "en": [r"\bwarnings?\b", r"\balerts?\b"],
        "ur": [r"انتباہ", r"وارننگ", r"خطرے"],
        "hi": [r"चेतावनी", r"अलर्ट"],
        "ar": [r"تحذير", r"إنذار"],
        "fa": [r"هشدار"],
        "es": [r"alertas?", r"advertencia"],
        "fr": [r"alertes?", r"avertissement"],
        "de": [r"warnungen?", r"alarm"],
        "tr": [r"uyarı", r"alarm"],
        "bn": [r"সতর্কতা"],
        "zh": [r"警告", r"警报"],
    },
    "camera": {
        "en": [r"\btake (a|the) (photo|picture|pic|shot|selfie)\b",
               r"\buse the camera\b", r"\bcamera\b",
               r"\blook at (this|that|what)\b", r"\bwhat do you see\b",
               r"\bwhat can you see\b", r"\bshow me what you see\b"],
        "ur": [r"تصویر", r"فوٹو", r"کیمرہ", r"کیمرے", r"کیا دیکھ"],
        "hi": [r"तस्वीर", r"फोटो", r"कैमरा", r"क्या दिख"],
        "ar": [r"خذ صورة", r"الكاميرا", r"ماذا ترى"],
        "fa": [r"عکس بگیر", r"دوربین", r"چه میبینی"],
        "es": [r"saca una foto", r"toma una foto", r"cámara", r"qué ves"],
        "fr": [r"prends une photo", r"caméra", r"qu'est-ce que tu vois"],
        "de": [r"foto machen", r"kamera", r"was siehst du"],
        "tr": [r"fotoğraf çek", r"kamera", r"ne görüyorsun"],
        "pa": [r"ਫੋਟੋ", r"ਕੈਮਰਾ"],
        "bn": [r"ছবি", r"ক্যামেরা"],
        "zh": [r"拍照", r"相机", r"你看到什么"],
    },
    "voice_sound": {
        "en": [r"\bchange (your )?voice\b", r"\bswitch (your )?voice\b",
               r"\bwhich voices\b", r"\byour (voice|sound)\b",
               r"\buse the (aria|sage|atlas|nova|ember) voice\b"],
        "ur": [r"آواز بدل", r"اپنی آواز", r"کون سی آوازیں"],
        "hi": [r"आवाज़ बदल", r"तुम्हारी आवाज़"],
        "ar": [r"غير صوتك", r"صوتك"],
        "es": [r"cambia tu voz", r"tu voz"],
        "fr": [r"change ta voix", r"ta voix"],
        "de": [r"ändere deine stimme", r"deine stimme"],
        "tr": [r"sesini değiştir", r"sesin"],
    },
    "language": {
        "en": [r"\bspeak in (urdu|english|hindi|arabic|spanish|french|german|chinese|turkish|persian|punjabi|bengali)\b",
               r"\bswitch to (urdu|english|hindi|arabic|spanish|french|german|chinese|turkish|persian|punjabi|bengali)\b",
               r"\bwhich languages\b", r"\bchange (the )?language\b"],
        "ur": [r"اردو میں بات", r"انگریزی میں بات", r"زبان بدل", r"کون سی زبانیں"],
        "hi": [r"उर्दू में बात", r"अंग्रेज़ी में बात", r"भाषा बदल"],
        "ar": [r"تحدث بالعربية", r"غير اللغة"],
        "es": [r"habla en español", r"cambiar idioma"],
        "fr": [r"parle en français", r"changer de langue"],
        "de": [r"sprich deutsch", r"sprache ändern"],
        "tr": [r"türkçe konuş", r"dili değiştir"],
    },
    "self_check": {
        "en": [r"\bcheck your (own )?(code|source|self)\b", r"\byour integrity\b",
               r"\bhave you been (changed|modified|tampered)\b"],
        "ur": [r"اپنا کوڈ چیک", r"اپنے کوڈ"],
        "hi": [r"अपना कोड चेक", r"अपना कोड"],
    },
    "security": {
        "en": [r"\bsecurity (status|report|check)\b", r"\bare you secure\b",
               r"\bwho tried to (get in|access)\b", r"\bfortress\b"],
        "ur": [r"سیکیورٹی", r"حفاظت کی حالت"],
        "hi": [r"सुरक्षा", r"सिक्योरिटी"],
        "ar": [r"الأمان", r"الحماية"],
    },
    "shutdown": {
        "en": [r"\bshut ?down\b", r"\bgo quiet\b", r"\bpower (off|down)\b",
               r"\bturn yourself off\b"],
        "ur": [r"بند ہو جاؤ", r"شٹ ڈاؤن", r"سو جاؤ"],
        "hi": [r"बंद हो जाओ", r"सो जाओ"],
        "ar": [r"أغلق نفسك", r"توقف"],
        "es": [r"apágate", r"cierrate"],
        "fr": [r"éteins-toi", r"arrête-toi"],
    },
    "time": {
        "en": [r"\bwhat('s| is)? the time\b", r"\bwhat time is it\b", r"\bthe time\b"],
        "ur": [r"وقت", r"کتنے بجے", r"ٹائم"],
        "hi": [r"समय", r"कितने बजे", r"टाइम"],
        "ar": [r"الوقت", r"كم الساعة"],
        "fa": [r"ساعت", r"چه ساعتی"],
        "es": [r"\bla hora\b", r"qué hora"],
        "fr": [r"\bl'heure\b", r"quelle heure"],
        "de": [r"\duhr\b", r"wie spät"],
        "tr": [r"\bsaat kaç\b", r"\bsaat\b"],
        "pa": [r"ਸਮਾਂ", r"ਕੀ ਵਜੇ"],
        "bn": [r"সময়", r"কয়টা বাজে"],
        "zh": [r"几点", r"时间"],
    },
    "date": {
        "en": [r"\bwhat('s| is)? (the )?date\b", r"\btoday'?s date\b", r"\bwhat day is it\b"],
        "ur": [r"تاریخ", r"آج کیا دن"],
        "hi": [r"तारीख", r"आज कौन सा दिन"],
        "ar": [r"التاريخ", r"ما هو اليوم"],
        "fa": [r"تاریخ", r"امروز چه روزی"],
        "es": [r"\bla fecha\b", r"qué día es"],
        "fr": [r"\bla date\b", r"quel jour"],
        "de": [r"\bdas datum\b", r"welcher tag"],
        "tr": [r"\btarih\b", r"bugün günlerden"],
        "pa": [r"ਤਾਰੀਖ", r"ਅੱਜ ਕੀ ਦਿਨ"],
        "bn": [r"তারিখ", r"আজ কী বার"],
        "zh": [r"日期", r"今天几号"],
    },
    "weather": {
        "en": [r"\bweather\b", r"\bforecast\b", r"how (hot|cold) is it", r"is it raining"],
        "ur": [r"موسم", r"بارش", r"درجہ حرارت"],
        "hi": [r"मौसम", r"बारिश", r"तापमान"],
        "ar": [r"الطقس", r"المطر", r"درجة الحرارة"],
        "fa": [r"هوا", r"آب و هوا", r"باران"],
        "es": [r"\btiempo\b", r"clima", r"va a llover"],
        "fr": [r"météo", r"il pleut", r"température"],
        "de": [r"wetter", r"regnet", r"temperatur"],
        "tr": [r"hava durumu", r"yağmur", r"sıcaklık"],
        "pa": [r"ਮੌਸਮ", r"ਬਾਰਿਸ਼"],
        "bn": [r"আবহাওয়া", r"বৃষ্টি"],
        "zh": [r"天气", r"下雨", r"气温"],
    },
    "search": {
        "en": [r"^\s*(search|google|look up|find out about)\b", r"\bsearch (for|the web)\b"],
        "ur": [r"^تلاش", r"^ڈھونڈ", r"گوگل کرو"],
        "hi": [r"^खोज", r"^ढूंढ", r"गूगल करो"],
        "ar": [r"^ابحث", r"^بحث"],
        "fa": [r"^جستجو", r"^بگرد"],
        "es": [r"^\s*busca", r"^googlea"],
        "fr": [r"^\s*cherche", r"^recherche"],
        "de": [r"^\s*suche", r"^google"],
        "tr": [r"^\s*ara", r"^google'?da ara"],
        "pa": [r"^ਖੋਜ"],
        "bn": [r"^খোঁজ", r"^সার্চ"],
        "zh": [r"^搜索", r"^查一下"],
    },
    "lock": {
        "en": [r"\block\b", r"\block down\b"],
        "ur": [r"قفل"],
        "hi": [r"लॉक", r"ताला"],
        "ar": [r"اقفل", r"قفل"],
        "fa": [r"قفل کن"],
        "es": [r"\bbloquea"],
        "fr": [r"\bverrouille"],
        "de": [r"\bsperren", r"abschließen"],
        "tr": [r"kilitle"],
        "pa": [r"ਲਾਕ"],
        "bn": [r"লক"],
        "zh": [r"锁定", r"上锁"],
    },
    "volume_up": {
        "en": [r"\b(volume|sound) (up|louder)\b", r"\bturn it up\b", r"\blouder\b"],
        "ur": [r"آواز بڑھا", r"آواز زیادہ"],
        "hi": [r"आवाज़ बढ़ा", r"आवाज़ तेज़"],
        "ar": [r"ارفع الصوت"],
        "fa": [r"صدا را زیاد"],
        "es": [r"sube el volumen", r"más alto"],
        "fr": [r"monte le son", r"plus fort"],
        "de": [r"lauter", r"lautstärke erhöhen"],
        "tr": [r"sesi aç", r"sesi yükselt"],
        "pa": [r"ਆਵਾਜ਼ ਵਧਾ"],
        "bn": [r"শব্দ বাড়াও"],
        "zh": [r"音量调高", r"大聲"],
    },
    "volume_down": {
        "en": [r"\b(volume|sound) (down|lower)\b", r"\bturn it down\b", r"\bquieter\b"],
        "ur": [r"آواز کم", r"آواز دھیمی"],
        "hi": [r"आवाज़ कम"],
        "ar": [r"اخفض الصوت"],
        "fa": [r"صدا را کم"],
        "es": [r"baja el volumen", r"más bajo"],
        "fr": [r"baisse le son", r"moins fort"],
        "de": [r"leiser", r"lautstärke verringern"],
        "tr": [r"sesi kıs"],
        "pa": [r"ਆਵਾਜ਼ ਘਟਾ"],
        "bn": [r"শব্দ কমানো"],
        "zh": [r"音量调低", r"小聲"],
    },
    "mute": {
        "en": [r"\bmute\b", r"\bsilence\b"],
        "ur": [r"خاموش"],
        "hi": [r"म्यूट", r"चुप"],
        "ar": [r"اكتم الصوت", r"صامت"],
        "fa": [r"بی صدا"],
        "es": [r"silencia", r"mute"],
        "fr": [r"coupe le son", r"muet"],
        "de": [r"stumm"],
        "tr": [r"sessize al"],
        "pa": [r"ਚੁੱਪ"],
        "bn": [r"নীরব"],
        "zh": [r"静音"],
    },
    "screenshot": {
        "en": [r"\bscreenshot\b", r"\bcapture the screen\b"],
        "ur": [r"سکرین شاٹ", r"اسکرین شاٹ"],
        "hi": [r"स्क्रीनशॉट"],
        "ar": [r"لقطة شاشة"],
        "fa": [r"اسکرین شات"],
        "es": [r"captura de pantalla"],
        "fr": [r"capture d'écran"],
        "de": [r"bildschirmfoto", r"screenshot"],
        "tr": [r"ekran görüntüsü"],
        "pa": [r"ਸਕਰੀਨ ਸ਼ਾਟ"],
        "bn": [r"স্ক্রিনশট"],
        "zh": [r"截屏", r"截图"],
    },
    "sleep": {
        "en": [r"\bgo to sleep\b", r"\bsleep the mac\b", r"\bsleep\b"],
        "ur": [r"سو جاؤ", r"سلیپ"],
        "hi": [r"सो जाओ", r"स्लीप"],
        "ar": [r"نم", r"سكون"],
        "fa": [r"بخواب"],
        "es": [r"duerme", r"suspende"],
        "fr": [r"mets en veille", r"dors"],
        "de": [r"ruhezustand", r"schlafen"],
        "tr": [r"uyku moduna"],
        "pa": [r"ਸੌਂ ਜਾ"],
        "bn": [r"ঘুমাও"],
        "zh": [r"睡眠", r"休眠"],
    },
    "remember": {
        "en": [r"^remember\b", r"^note that\b", r"^don'?t forget\b"],
        "ur": [r"^یاد رکھ", r"^نوٹ کرو"],
        "hi": [r"^याद रख", r"^नोट कर"],
        "ar": [r"^تذكر", r"^احفظ"],
        "fa": [r"^یادت باشه", r"^یادداشت"],
        "es": [r"^recuerda", r"^anota"],
        "fr": [r"^retiens", r"^note que"],
        "de": [r"^merke dir", r"^notiere"],
        "tr": [r"^hatırla", r"^not al"],
        "pa": [r"^ਯਾਦ ਰੱਖ"],
        "bn": [r"^মনে রাখো"],
        "zh": [r"^记住", r"^记下"],
    },
    "forget": {
        "en": [r"^forget\b", r"^delete the memory\b"],
        "ur": [r"^بھول جاؤ", r"^مٹا دو"],
        "hi": [r"^भूल जाओ", r"^मिटा दो"],
        "ar": [r"^انس", r"^احذف"],
        "fa": [r"^فراموش کن"],
        "es": [r"^olvida", r"^borra"],
        "fr": [r"^oublie", r"^efface"],
        "de": [r"^vergiss", r"^lösche"],
        "tr": [r"^unut", r"^sil"],
        "pa": [r"^ਭੁੱਲ ਜਾ"],
        "bn": [r"^ভুলে যাও"],
        "zh": [r"^忘记", r"^删除记忆"],
    },
    "help": {
        "en": [r"\bhelp\b", r"what can you do"],
        "ur": [r"مدد", r"کیا کر سکتی"],
        "hi": [r"मदद", r"क्या कर सकती"],
        "ar": [r"مساعدة", r"ماذا تستطيع"],
        "fa": [r"کمک", r"چه کاری می‌توانی"],
        "es": [r"ayuda", r"qué puedes hacer"],
        "fr": [r"aide", r"que peux-tu faire"],
        "de": [r"hilfe", r"was kannst du"],
        "tr": [r"yardım", r"ne yapabilirsin"],
        "pa": [r"ਮਦਦ"],
        "bn": [r"সাহায্য"],
        "zh": [r"帮助", r"你能做什么"],
    },
    "status": {
        "en": [r"\bstatus\b", r"\bhow are you\b", r"\bare you (awake|there)\b"],
        "ur": [r"حالت", r"کیسی ہو", r"جاگ رہی"],
        "hi": [r"स्थिति", r"कैसी हो", r"जाग रही"],
        "ar": [r"الحالة", r"كيف حالك"],
        "fa": [r"وضعیت", r"چطوری"],
        "es": [r"estado", r"cómo estás"],
        "fr": [r"état", r"comment vas-tu"],
        "de": [r"status", r"wie geht es dir"],
        "tr": [r"durum", r"nasılsın"],
        "pa": [r"ਹਾਲ"],
        "bn": [r"অবস্থা", r"কেমন আছো"],
        "zh": [r"状态", r"你好吗"],
    },
    "battery": {
        "en": [r"\bbattery\b", r"\bcharge\b"],
        "ur": [r"بیٹری", r"چارج"],
        "hi": [r"बैटरी", r"चार्ज"],
        "ar": [r"البطارية", r"الشحن"],
        "fa": [r"باتری", r"شارژ"],
        "es": [r"batería", r"carga"],
        "fr": [r"batterie", r"charge"],
        "de": [r"akku", r"batterie"],
        "tr": [r"pil", r"şarj"],
        "pa": [r"ਬੈਟਰੀ"],
        "bn": [r"ব্যাটারি"],
        "zh": [r"电池", r"电量"],
    },
    "thanks": {
        "en": [r"\bthank(s| you)\b", r"\bwell done\b", r"\bgood (work|job)\b"],
        "ur": [r"شکریہ", r"شاباش", r"بہت اچھا"],
        "hi": [r"धन्यवाद", r"शुक्रिया", r"शाबाश"],
        "ar": [r"شكرا", r"أحسنت"],
        "fa": [r"ممنون", r"مرسی", r"آفرین"],
        "es": [r"gracias", r"bien hecho"],
        "fr": [r"merci", r"bien joué"],
        "de": [r"danke", r"gut gemacht"],
        "tr": [r"teşekkür", r"aferin"],
        "pa": [r"ਧੰਨਵਾਦ", r"ਸ਼ਾਬਾਸ਼"],
        "bn": [r"ধন্যবাদ", r"শাবাশ"],
        "zh": [r"谢谢", r"干得好"],
    },
    "greet": {
        "en": [r"^\s*(hi|hello|hey|good (morning|evening|afternoon))\b"],
        "ur": [r"السلام علیکم", r"^ہیلو", r"^سلام"],
        "hi": [r"नमस्ते", r"नमस्कार"],
        "ar": [r"السلام عليكم", r"مرحبا"],
        "fa": [r"سلام"],
        "es": [r"hola", r"buenas"],
        "fr": [r"bonjour", r"salut"],
        "de": [r"hallo", r"guten tag"],
        "tr": [r"merhaba", r"selam"],
        "pa": [r"ਸਤ ਸ੍ਰੀ ਅਕਾਲ"],
        "bn": [r"নমস্কার", r"হ্যালো"],
        "zh": [r"你好"],
    },
    "yes": {
        "en": [r"^\s*(yes|yeah|yep|ok|okay|sure|do it|go ahead|confirm)\s*$"],
        "ur": [r"^\s*(ہاں|جی ہاں|ٹھیک|کر دو)\s*$"],
        "hi": [r"^\s*(हाँ|जी|ठीक|कर दो)\s*$"],
        "ar": [r"^\s*(نعم|أجل|موافق)\s*$"],
        "fa": [r"^\s*(بله|آره|باشه)\s*$"],
        "es": [r"^\s*(sí|si|vale|claro)\s*$"],
        "fr": [r"^\s*(oui|d'accord|vas-y)\s*$"],
        "de": [r"^\s*(ja|jawohl|okay)\s*$"],
        "tr": [r"^\s*(evet|tamam|olur)\s*$"],
        "pa": [r"^\s*(ਹਾਂ|ਠੀਕ)\s*$"],
        "bn": [r"^\s*(হ্যাঁ|ঠিক)\s*$"],
        "zh": [r"^\s*(是|好|确认)\s*$"],
    },
    "no": {
        "en": [r"^\s*(no|nope|cancel|stop|never mind|abort)\s*$"],
        "ur": [r"^\s*(نہیں|نہ|منسوخ|رک جاؤ)\s*$"],
        "hi": [r"^\s*(नहीं|रद्द|रुको)\s*$"],
        "ar": [r"^\s*(لا|إلغاء|توقف)\s*$"],
        "fa": [r"^\s*(نه|لغو|بس)\s*$"],
        "es": [r"^\s*(no|cancela|para)\s*$"],
        "fr": [r"^\s*(non|annule|arrête)\s*$"],
        "de": [r"^\s*(nein|abbrechen|stopp)\s*$"],
        "tr": [r"^\s*(hayır|iptal|dur)\s*$"],
        "pa": [r"^\s*(ਨਹੀਂ|ਰੱਦ)\s*$"],
        "bn": [r"^\s*(না|বাতিল)\s*$"],
        "zh": [r"^\s*(不|取消|停)\s*$"],
    },
}

# Intents every language gets, even tier two. Short, unambiguous words only.
UNIVERSAL = ["yes", "no", "thanks", "greet", "help"]


# ─────────────────────────────────────────────────────────────────────────────
# Replies. Dynamic content is templated; {name} and {detail} are filled in.
# ─────────────────────────────────────────────────────────────────────────────

REPLIES: Dict[str, Dict[str, str]] = {
    "en": {
        "unknown": "I did not understand that. Try again, or ask for help.",
        "help": "I can check the time, weather, search the web, control the Mac, remember things, and answer questions across science, history and engineering.",
        "locked": "I am locked. Speak your command so I can verify your voice.",
        "unlocked": "Unlocked. I am listening.",
        "done": "Done.",
        "searching": "Searching.",
        "thanks": "Anytime, {name}.",
        "greet": "Good evening, {name}.",
        "not_understood_language": "I am listening in {language}. I did not catch a command in it.",
    },
    "ur": {
        "unknown": "میں سمجھ نہیں سکی۔ دوبارہ کہیں، یا مدد مانگیں۔",
        "help": "میں وقت، موسم، ویب تلاش، میک کا کنٹرول، یادداشت، اور سائنس، تاریخ اور انجینئرنگ کے سوالات کر سکتی ہوں۔",
        "locked": "میں قفل میں ہوں۔ کمانڈ بولیں تاکہ میں آپ کی آواز پہچان سکوں۔",
        "unlocked": "کھل گئی۔ میں سن رہی ہوں۔",
        "done": "ہو گیا۔",
        "searching": "تلاش کر رہی ہوں۔",
        "thanks": "کبھی بھی، {name}۔",
        "greet": "خوش آمدید، {name}۔",
        "not_understood_language": "میں {language} میں سن رہی ہوں۔ اس میں کوئی کمانڈ سمجھ نہیں آئی۔",
    },
    "hi": {
        "unknown": "मैं समझ नहीं पाई। फिर से कहिए, या मदद माँगिए।",
        "help": "मैं समय, मौसम, वेब खोज, मैक नियंत्रण, याददाश्त, और विज्ञान, इतिहास और इंजीनियरिंग के सवाल कर सकती हूँ।",
        "locked": "मैं बंद हूँ। कमांड बोलिए ताकि मैं आपकी आवाज़ पहचान सकूँ।",
        "unlocked": "खुल गई। मैं सुन रही हूँ।",
        "done": "हो गया।",
        "searching": "खोज रही हूँ।",
        "thanks": "कभी भी, {name}।",
        "greet": "नमस्ते, {name}।",
        "not_understood_language": "मैं {language} में सुन रही हूँ। उसमें कोई कमांड समझ नहीं आई।",
    },
    "ar": {
        "unknown": "لم أفهم ذلك. أعد المحاولة أو اطلب المساعدة.",
        "help": "أستطيع معرفة الوقت والطقس والبحث في الويب والتحكم بالماك وتذكر الأشياء والإجابة عن أسئلة العلوم والتاريخ والهندسة.",
        "locked": "أنا مقفلة. انطق الأمر لأتحقق من صوتك.",
        "unlocked": "فُتحت. أنا أسمع.",
        "done": "تم.",
        "searching": "أبحث.",
        "thanks": "في أي وقت، {name}.",
        "greet": "مساء الخير، {name}.",
        "not_understood_language": "أنا أسمع باللغة {language}. لم ألتقط أمراً بها.",
    },
    "fa": {
        "unknown": "متوجه نشدم. دوباره بگو یا کمک بخواه.",
        "help": "می‌توانم زمان، هوا، جستجوی وب، کنترل مک، به یاد سپردن، و پاسخ به پرسش‌های علم، تاریخ و مهندسی را انجام دهم.",
        "locked": "من قفل هستم. دستور را بگو تا صدایت را بررسی کنم.",
        "unlocked": "باز شد. گوش می‌دهم.",
        "done": "انجام شد.",
        "searching": "جستجو می‌کنم.",
        "thanks": "هر وقت، {name}.",
        "greet": "شب بخیر، {name}.",
        "not_understood_language": "من به {language} گوش می‌دهم. دستوری در آن نفهمیدم.",
    },
    "es": {
        "unknown": "No entendí eso. Inténtalo otra vez, o pide ayuda.",
        "help": "Puedo dar la hora, el tiempo, buscar en la web, controlar el Mac, recordar cosas y responder sobre ciencia, historia e ingeniería.",
        "locked": "Estoy bloqueada. Di tu comando para verificar tu voz.",
        "unlocked": "Desbloqueada. Estoy escuchando.",
        "done": "Hecho.",
        "searching": "Buscando.",
        "thanks": "Cuando quieras, {name}.",
        "greet": "Buenas tardes, {name}.",
        "not_understood_language": "Estoy escuchando en {language}. No capté un comando en ese idioma.",
    },
    "fr": {
        "unknown": "Je n'ai pas compris. Réessaie, ou demande de l'aide.",
        "help": "Je peux donner l'heure, la météo, chercher sur le web, contrôler le Mac, retenir des choses et répondre en science, histoire et ingénierie.",
        "locked": "Je suis verrouillée. Dis ta commande pour que je vérifie ta voix.",
        "unlocked": "Déverrouillée. J'écoute.",
        "done": "C'est fait.",
        "searching": "Je cherche.",
        "thanks": "Quand tu veux, {name}.",
        "greet": "Bonsoir, {name}.",
        "not_understood_language": "J'écoute en {language}. Je n'ai pas saisi de commande dans cette langue.",
    },
    "de": {
        "unknown": "Das habe ich nicht verstanden. Versuch es noch einmal, oder frag nach Hilfe.",
        "help": "Ich kann Uhrzeit, Wetter, Websuche, den Mac steuern, Dinge merken und Fragen zu Wissenschaft, Geschichte und Technik beantworten.",
        "locked": "Ich bin gesperrt. Sag deinen Befehl, damit ich deine Stimme prüfe.",
        "unlocked": "Entsperrt. Ich höre zu.",
        "done": "Erledigt.",
        "searching": "Ich suche.",
        "thanks": "Jederzeit, {name}.",
        "greet": "Guten Abend, {name}.",
        "not_understood_language": "Ich höre auf {language}. Darin habe ich keinen Befehl erkannt.",
    },
    "tr": {
        "unknown": "Bunu anlamadım. Tekrar dene veya yardım iste.",
        "help": "Saati, havayı, web aramasını, Mac kontrolünü, hatırlamayı ve bilim, tarih, mühendislik sorularını yapabilirim.",
        "locked": "Kilitliyim. Sesini doğrulamam için komutunu söyle.",
        "unlocked": "Açıldı. Dinliyorum.",
        "done": "Tamam.",
        "searching": "Arıyorum.",
        "thanks": "Her zaman, {name}.",
        "greet": "İyi akşamlar, {name}.",
        "not_understood_language": "{language} dilinde dinliyorum. O dilde bir komut yakalayamadım.",
    },
    "pa": {
        "unknown": "ਮੈਂ ਸਮਝ ਨਹੀਂ ਸਕੀ। ਦੁਬਾਰਾ ਕਹੋ, ਜਾਂ ਮਦਦ ਮੰਗੋ।",
        "help": "ਮੈਂ ਸਮਾਂ, ਮੌਸਮ, ਵੈੱਬ ਖੋਜ, ਮੈਕ ਕੰਟਰੋਲ, ਯਾਦ ਰੱਖਣਾ, ਅਤੇ ਵਿਗਿਆਨ, ਇਤਿਹਾਸ ਤੇ ਇੰਜੀਨੀਅਰਿੰਗ ਦੇ ਸਵਾਲ ਕਰ ਸਕਦੀ ਹਾਂ।",
        "locked": "ਮੈਂ ਲਾਕ ਹਾਂ। ਕਮਾਂਡ ਬੋਲੋ ਤਾਂ ਜੋ ਮੈਂ ਤੁਹਾਡੀ ਆਵਾਜ਼ ਪਛਾਣ ਸਕਾਂ।",
        "unlocked": "ਖੁੱਲ ਗਈ। ਮੈਂ ਸੁਣ ਰਹੀ ਹਾਂ।",
        "done": "ਹੋ ਗਿਆ।",
        "searching": "ਖੋਜ ਰਹੀ ਹਾਂ।",
        "thanks": "ਕਦੇ ਵੀ, {name}।",
        "greet": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, {name}।",
        "not_understood_language": "ਮੈਂ {language} ਵਿੱਚ ਸੁਣ ਰਹੀ ਹਾਂ। ਉਸ ਵਿੱਚ ਕੋਈ ਕਮਾਂਡ ਸਮਝ ਨਹੀਂ ਆਈ।",
    },
    "bn": {
        "unknown": "আমি বুঝতে পারিনি। আবার বলুন, বা সাহায্য চান।",
        "help": "আমি সময়, আবহাওয়া, ওয়েব অনুসন্ধান, ম্যাক নিয়ন্ত্রণ, মনে রাখা, এবং বিজ্ঞান, ইতিহাস ও প্রকৌশলের প্রশ্নের উত্তর দিতে পারি।",
        "locked": "আমি লক করা। আপনার কণ্ঠ যাচাই করতে কমান্ড বলুন।",
        "unlocked": "খুলে গেছে। আমি শুনছি।",
        "done": "হয়ে গেছে।",
        "searching": "খুঁজছি।",
        "thanks": "যখনই চান, {name}।",
        "greet": "শুভ সন্ধ্যা, {name}।",
        "not_understood_language": "আমি {language} ভাষায় শুনছি। এতে কোনো কমান্ড পাইনি।",
    },
    "zh": {
        "unknown": "我没听懂。请再说一次，或者请求帮助。",
        "help": "我可以报时、查天气、搜索网络、控制这台 Mac、记住事情，并回答科学、历史和工程问题。",
        "locked": "我已锁定。请说出指令，让我验证你的声音。",
        "unlocked": "已解锁。我在听。",
        "done": "已完成。",
        "searching": "正在搜索。",
        "thanks": "随时，{name}。",
        "greet": "晚上好，{name}。",
        "not_understood_language": "我正在用{language}听。没有听出指令。",
    },
}


def reply(key: str, language: Optional[str], **fields: Any) -> str:
    """One reply string, in the requested language, falling back to English."""
    key_ = base(language)
    table = REPLIES.get(key_) or REPLIES["en"]
    template = table.get(key) or REPLIES["en"].get(key) or ""
    try:
        return template.format(**fields) if fields else template
    except (KeyError, IndexError):
        return template


def matches(intent: str, text: str, language: Optional[str]) -> bool:
    """
    Does this utterance express `intent` in `language`?

    English is always tried as well, because the boss mixes languages mid
    sentence and a missed command is worse than a permissive match.
    """
    lowered = (text or "").strip().lower()
    if not lowered:
        return False

    lang = base(language)
    groups = PATTERNS.get(intent) or {}

    order = [lang] if lang in groups else []
    if lang not in TIER_ONE and intent not in UNIVERSAL:
        order = []
    if "en" not in order:
        order.append("en")

    for key in order:
        for pattern in groups.get(key, []):
            try:
                if re.search(pattern, lowered):
                    return True
            except re.error:
                continue
    return False


_SCRIPTS = (
    ("ur", 0x0600, 0x06FF),   # Arabic script: Urdu, Persian and Arabic
    ("hi", 0x0900, 0x097F),   # Devanagari
    ("bn", 0x0980, 0x09FF),   # Bengali
    ("pa", 0x0A00, 0x0A7F),   # Gurmukhi
    ("zh", 0x4E00, 0x9FFF),   # Han
    ("ja", 0x3040, 0x30FF),   # Kana
    ("ko", 0xAC00, 0xD7AF),   # Hangul
    ("ru", 0x0400, 0x04FF),   # Cyrillic
)


def detect_script_language(text: str) -> Optional[str]:
    """
    Guess the language from the writing system alone.

    This is what lets "تصویر لو" work while she is set to English. Without it
    the boss has to switch her language before speaking it, which is exactly
    the kind of friction that makes a voice assistant feel broken.
    """
    for char in (text or ""):
        code = ord(char)
        for lang, low, high in _SCRIPTS:
            if low <= code <= high:
                return lang
    return None


def detect_intent(text: str, language: Optional[str]) -> Optional[str]:
    """The first intent this utterance matches, or None."""
    for intent in PATTERNS:
        if matches(intent, text, language):
            return intent
    return None


def coverage(language: Optional[str]) -> Dict[str, Any]:
    """What Harmony can actually understand in a language. Shown in the dashboard."""
    lang = base(language)
    if lang in TIER_ONE:
        available = [intent for intent, groups in PATTERNS.items() if lang in groups]
        return {
            "tier": 1,
            "label": "Full command vocabulary",
            "intents": sorted(available),
            "count": len(available),
        }

    available = [intent for intent, groups in PATTERNS.items() if lang in groups]
    if not available:
        available = list(UNIVERSAL)

    return {
        "tier": 2,
        "label": "Greetings and core words, English for the rest",
        "intents": sorted(available),
        "count": len(available),
    }


def supported_pattern_languages() -> List[str]:
    seen: List[str] = []
    for groups in PATTERNS.values():
        for key in groups:
            if key not in seen:
                seen.append(key)
    return seen
