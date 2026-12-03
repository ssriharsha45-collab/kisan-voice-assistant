from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Literal, Optional

from google import genai
from pydantic import BaseModel, Field

from services.mandi import normalize_crop, normalize_market, search_mandi_prices
from services.weather import get_weather

LanguageCode = Literal["kn", "hi", "ta", "en"]
IntentType = Literal["weather", "mandi_price", "scheme_or_guide", "out_of_scope"]

SCHEMES_PATH = Path(__file__).resolve().parent.parent / "data" / "schemes_and_guides.json"
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-4-hydrogen")

LANGUAGE_NAMES: dict[LanguageCode, str] = {
    "kn": "Kannada (ಕನ್ನಡ)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "en": "English",
}

OUT_OF_SCOPE_REPLIES: dict[LanguageCode, str] = {
    "kn": (
        "ಕ್ಷಮಿಸಿ, ನಾನು ಹವಾಮಾನ, ಮಂಡಿ ಬೆಲೆಗಳು ಮತ್ತು ಪ್ರಮಾಣೀಕೃತ ಕೃಷಿ ಯೋಜನೆಗಳ ಬಗ್ಗೆ ಮಾತ್ರ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ. "
        "ಹೆಚ್ಚಿನ ಮಾಹಿತಿಗಾಗಿ ದಯವಿಟ್ಟು ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್ (1800-180-1551) ಗೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ಹತ್ತಿರದ ಕೃಷಿ ವಿಜ್ಞಾನ ಕೇಂದ್ರ (KVK) ವನ್ನು ಭೇಟಿ ಮಾಡಿ."
    ),
    "hi": (
        "माफ़ कीजिए, मैं केवल मौसम, मंडी भाव और सत्यापित कृषि योजनाओं के बारे में ही मदद कर सकता हूँ। "
        "अधिक जानकारी के लिए कृपया किसान कॉल सेंटर (1800-180-1551) पर कॉल करें या नजदीकी कृषि विज्ञान केंद्र (KVK) जाएं।"
    ),
    "ta": (
        "மன்னிக்கவும், வானிலை, மண்டி விலை மற்றும் அங்கீகரிக்கப்பட்ட விவசாயத் திட்டங்கள் குறித்து மட்டுமே என்னால் உதவ முடியும். "
        "மேலும் தகவலுக்கு தயவுசெய்து கிசான் கால் சென்டர் (1800-180-1551) ஐ அழைக்கவும் அல்லது அருகிலுள்ள வேளாண் அறிவியல் மையத்தை (KVK) அணுகவும்."
    ),
    "en": (
        "Sorry, I can only assist with weather updates, mandi prices, and verified farming schemes or crop guides. "
        "For other queries, please call the Kisan Call Centre at 1800-180-1551 or visit your nearest Krishi Vigyan Kendra (KVK)."
    ),
}

UNAVAILABLE_MANDI_REPLIES: dict[LanguageCode, str] = {
    "kn": (
        "ಕ್ಷಮಿಸಿ, ಈ ಬೆಳೆ ಅಥವಾ ಮಾರುಕಟ್ಟೆಯ ಬೆಲೆ ಮಾಹಿತಿ ನಮ್ಮ ಮಾದರಿ APMC ಪಟ್ಟಿಯಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ; ನಾವು ಟೊಮೆಟೊ, ಈರುಳ್ಳಿ, ಆಲೂಗಡ್ಡೆ, ಭತ್ತ, ರಾಗಿ ಮತ್ತು ಮೆಕ್ಕೆಜೋಳದ ದರಗಳನ್ನು ಮಾತ್ರ ಹೊಂದಿದ್ದೇವೆ. "
        "ಹೆಚ್ಚಿನ ಮಾರುಕಟ್ಟೆ ದರಗಳಿಗಾಗಿ ದಯವಿಟ್ಟು ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್ (1800-180-1551) ಗೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ಹತ್ತಿರದ KVK ವನ್ನು ಸಂಪರ್ಕಿಸಿ."
    ),
    "hi": (
        "माफ़ कीजिए, इस फसल या मंडी का भाव हमारे नमूना APMC डेटा में उपलब्ध नहीं है; हमारे पास केवल टमाटर, प्याज, आलू, धान, रागी और मक्का के भाव हैं। "
        "अन्य मंडी भाव के लिए कृपया किसान कॉल सेंटर (1800-180-1551) पर कॉल करें या नजदीकी KVK से संपर्क करें।"
    ),
    "ta": (
        "மன்னிக்கவும், இந்தப் பயிர் அல்லது சந்தையின் விலை எங்கள் மாதிரி APMC தரவில் இல்லை; தக்காளி, வெங்காயம், உருளைக்கிழங்கு, நெல், கேழ்வரகு மற்றும் மக்காச்சோள விலைகள் மட்டுமே உள்ளன. "
        "மேலும் விவரங்களுக்கு கிசான் கால் சென்டர் (1800-180-1551) ஐ அழைக்கவும் அல்லது அருகிலுள்ள KVK மையத்தை அணுகவும்."
    ),
    "en": (
        "Sorry, price data for that crop or market is not in our Karnataka APMC sample dataset, which covers Tomato, Onion, Potato, Paddy, Ragi, and Maize. "
        "Please call the Kisan Call Centre at 1800-180-1551 or check with your nearest Krishi Vigyan Kendra (KVK)."
    ),
}


class ReminderSuggestion(BaseModel):
    title: str
    window: str


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    language: LanguageCode = "en"
    location: Optional[str] = ""


class AskResponse(BaseModel):
    answer_text: str
    source: str
    intent: IntentType
    reminder_suggestion: Optional[ReminderSuggestion] = None


class _ClassificationSchema(BaseModel):
    intent: IntentType = Field(
        description=(
            "Classify into: 'weather' (rain, temperature, wind, spraying weather), "
            "'mandi_price' (crop market price/rate/bhav), "
            "'scheme_or_guide' (PM-KISAN, PMFBY, KCC, Krishi Bhagya, Raitha Vidya Nidhi, "
            "or tomato/paddy/ragi sowing/spraying guides), or "
            "'out_of_scope' (cricket, politics, cinema, medical advice, non-farming or unknown schemes)."
        )
    )
    crop: Optional[str] = Field(default=None, description="Normalized English crop name if mentioned.")
    market: Optional[str] = Field(default=None, description="Normalized English Karnataka market name if mentioned.")
    location_override: Optional[str] = Field(default=None, description="Location mentioned in the query if any.")


class _GroundedReplySchema(BaseModel):
    answer_text: str = Field(
        description="Natural, conversational 2-3 sentence reply in the requested regional language, easy to understand when spoken aloud."
    )
    include_reminder: bool = Field(
        default=False,
        description="True when the reply involves weather or spraying/sowing timing advice.",
    )
    reminder_title: Optional[str] = Field(
        default=None,
        description="Short actionable reminder title in the requested language (e.g., Spraying window).",
    )
    reminder_window: Optional[str] = Field(
        default=None,
        description="Recommended timing window in the requested language.",
    )


def _load_schemes() -> list[dict]:
    with SCHEMES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _get_gemini_client() -> Optional[genai.Client]:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    return genai.Client(
        api_key=api_key,
        http_options={
            "timeout": 10000,
            "retry_options": {"attempts": 1},
        },
    )


def _create_interaction(
    client: genai.Client,
    system_instruction: str,
    prompt: str,
    schema: dict,
):
    last_error: Optional[Exception] = None
    for model_name in GEMINI_MODELS:
        try:
            return client.interactions.create(
                model=model_name,
                system_instruction=system_instruction,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
            )
        except Exception as exc:
            last_error = exc
            continue
    if last_error is not None:
        raise last_error
    raise RuntimeError("No Gemini models configured")


def _keyword_classify(query: str, default_location: str) -> _ClassificationSchema:
    q = query.lower()

    out_of_scope_terms = [
        "cricket", "ipl", "virat", "kohli", "dhoni", "rohit", "world cup", "match", "score",
        "ಕ್ರಿಕೆಟ್", "क्रिकेट", "கிரிக்கெட்",
        "cinema", "movie", "actor", "song", "film", "ಸಿನಿಮಾ", "फिल्म", "सिनेमा", "சினிமா",
        "election", "politics", "minister", "vote", "ರಾಜಕೀಯ", "चुनाव", "राजनीति", "அரசியல்",
        "fever", "headache", "medicine", "tablet", "hospital", "doctor", "ಜ್ವರ", "बुखार", "காய்ச்சல்",
    ]
    if any(term in q for term in out_of_scope_terms):
        return _ClassificationSchema(intent="out_of_scope")

    weather_terms = [
        "weather", "rain", "temperature", "wind", "forecast", "climate", "humid",
        "ಹವಾಮಾನ", "ಮಳೆ", "ಬಿಸಿಲು", "ಗಾಳಿ", "ಸಿಂಪಡಿಸ", "ಸ್ಪ್ರೇ",
        "मौसम", "बारिश", "तापमान", "हवा", "वर्षा",
        "வானிலை", "மழை", "காற்று", "வெப்பம்",
    ]
    mandi_terms = [
        "price", "rate", "mandi", "apmc", "market", "quintal", "bhav", "cost",
        "ಬೆಲೆ", "ದರ", "ಮಂಡಿ", "ಮಾರುಕಟ್ಟೆ", "ಕ್ವಿಂಟಾಲ್",
        "भाव", "कीमत", "मंडी", "रेट", "दाम", "बाजार",
        "விலை", "மண்டி", "சந்தை", "குவிண்டால்",
    ]
    scheme_terms = [
        "pm-kisan", "pm kisan", "pmkisan", "kisan", "samman", "nidhi", "ekyc", "e-kyc",
        "pmfby", "fasal bima", "insurance", "bima", "kcc", "credit card", "loan", "interest",
        "krishi bhagya", "krishi honda", "farm pond", "raitha vidya", "vidya nidhi", "scholarship",
        "scheme", "yojana", "subsidy", "sow", "sowing", "transplant", "spray", "spraying",
        "ಪಿಎಂ ಕಿಸಾನ್", "ಪಿಎಂ-ಕಿಸಾನ್", "ಕಿಸಾನ್", "ಬೆಳೆ ವಿಮೆ", "ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್", "ಸಾಲ",
        "ಕೃಷಿ ಭಾಗ್ಯ", "ರೈತ ವಿದ್ಯಾನಿಧಿ", "ಯೋಜನೆ", "ಬಿತ್ತನೆ", "ಸಿಂಪಡಣೆ",
        "पीएम किसान", "पीएम-किसान", "किसान सम्मान", "फसल बीमा", "क्रेडिट कार्ड", "कर्ज",
        "योजना", "सब्सिडी", "बुवाई", "छिड़काव",
        "பிஎம் கிசான்", "கிசான்", "பயிர் காப்பீடு", "கடன் அட்டை", "திட்டம்", "விதைப்பு", "தெளிப்பு",
    ]

    crop = normalize_crop(query)
    market = normalize_market(query) or normalize_market(default_location)

    # Spraying + weather check
    if any(t in q for t in weather_terms) and not any(t in q for t in mandi_terms):
        # If specifically asking about a crop's sowing/spraying schedule guide without asking today's weather
        if any(t in q for t in ["sowing", "transplant", "ಬಿತ್ತನೆ", "बुवाई", "விதைப்பு", "guide"]):
            return _ClassificationSchema(intent="scheme_or_guide", crop=crop, market=market)
        return _ClassificationSchema(intent="weather", crop=crop, market=market)

    if any(t in q for t in mandi_terms):
        return _ClassificationSchema(intent="mandi_price", crop=crop, market=market)

    if any(t in q for t in scheme_terms):
        return _ClassificationSchema(intent="scheme_or_guide", crop=crop, market=market)

    if crop:
        # Default bare crop mentions without price/weather to mandi_price if market mentioned else scheme_or_guide
        return _ClassificationSchema(
            intent="mandi_price" if market else "scheme_or_guide",
            crop=crop,
            market=market,
        )

    return _ClassificationSchema(intent="out_of_scope")


def _classify_query(query: str, language: LanguageCode, location: str) -> _ClassificationSchema:
    client = _get_gemini_client()
    if client is None:
        return _keyword_classify(query, location)

    prompt = (
        f"User language: {LANGUAGE_NAMES[language]}\n"
        f"User default location: {location or 'Bangarapet / Kolar, Karnataka'}\n"
        f"User query: {query}\n\n"
        "Classify the query strictly into one of: weather, mandi_price, scheme_or_guide, out_of_scope.\n"
        "Rules:\n"
        "- 'weather': today's weather, rain, temperature, wind, or whether it is safe to spray today.\n"
        "- 'mandi_price': crop prices / market rates / APMC / mandi bhav.\n"
        "- 'scheme_or_guide': PM-KISAN, PMFBY crop insurance, Kisan Credit Card (KCC), Karnataka Krishi Bhagya, "
        "Raitha Vidya Nidhi, or crop sowing/spraying guides for Tomato, Paddy, or Ragi.\n"
        "- 'out_of_scope': cricket, sports, politics, movies, medical advice, general trivia, or unverified/unknown schemes."
    )
    try:
        interaction = _create_interaction(
            client=client,
            system_instruction="You are an intent classifier for an Indian farmer voice assistant. Output valid JSON only.",
            prompt=prompt,
            schema=_ClassificationSchema.model_json_schema(),
        )
        parsed = _ClassificationSchema.model_validate_json(interaction.output_text)
        # Ensure crop/market aliases also resolve cleanly
        if not parsed.crop:
            parsed.crop = normalize_crop(query)
        if not parsed.market:
            parsed.market = normalize_market(query) or normalize_market(location)
        return parsed
    except Exception:
        return _keyword_classify(query, location)


def _retrieve_scheme_docs(query: str, crop: Optional[str]) -> list[dict]:
    docs = _load_schemes()
    q = query.lower()

    doc_keywords: dict[str, list[str]] = {
        "pm_kisan": [
            "pm-kisan", "pm kisan", "pmkisan", "samman nidhi", "6000", "6,000", "2000",
            "instalment", "installment", "ekyc", "e-kyc", "ಪಿಎಂ ಕಿಸಾನ್", "ಪಿಎಂ-ಕಿಸಾನ್",
            "ಸಮ್ಮಾನ್", "ಇ-ಕೆವೈಸಿ", "पीएम किसान", "पीएम-किसान", "सम्मान निधि", "किस्त",
            "பிஎம் கிசான்", "சம்மான் நிதி", "தவணை",
        ],
        "pmfby": [
            "pmfby", "fasal bima", "crop insurance", "insurance", "bima", "premium", "hailstorm",
            "ಫಸಲ್ ಬಿಮಾ", "ಬೆಳೆ ವಿಮೆ", "ವಿಮೆ", "फसल बीमा", "बीमा", "प्रीमियम",
            "பயிர் காப்பீடு", "காப்பீடு",
        ],
        "kcc_loan": [
            "kcc", "kisan credit card", "credit card", "crop loan", "loan", "interest", "subvention",
            "ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್", "ಬೆಳೆ ಸಾಲ", "ಸಾಲ", "ಬಡ್ಡಿ", "किसान क्रेडिट कार्ड", "क्रेडिट कार्ड",
            "ऋण", "कर्ज", "ब्याज", "கிசான் கடன் அட்டை", "பயிர் கடன்", "வட்டி",
        ],
        "karnataka_krishi_bhagya": [
            "krishi bhagya", "krishi honda", "farm pond", "polythene", "drip", "sprinkler",
            "ಕೃಷಿ ಭಾಗ್ಯ", "ಕೃಷಿ ಹೊಂಡ", "कृषि भाग्य", "खेत तालाब", "கிருஷி பாக்யா",
        ],
        "karnataka_raitha_vidya_nidhi": [
            "raitha vidya", "vidya nidhi", "scholarship", "student", "education", "college",
            "ರೈತ ವಿದ್ಯಾನಿಧಿ", "ವಿದ್ಯಾನಿಧಿ", "ವಿದ್ಯಾರ್ಥಿವೇತನ", "रैत विद्या निधि", "छात्रवृत्ति", "रैता विद्या",
            "ரைதா வித்யா நிதி", "கல்வி உதவித்தொகை",
        ],
        "tomato_sowing_spraying": [
            "tomato", "blight", "staking", "nursery", "spray", "spraying", "sow", "sowing",
            "ಟೊಮೆಟೊ", "ಟೊಮ್ಯಾಟೊ", "टमाटर", "தக்காளி", "ಸಿಂಪಡಣೆ", "ಬಿತ್ತನೆ", "बुवाई", "छिड़काव", "விதைப்பு", "தெளிப்பு",
        ],
        "paddy_sowing_spraying": [
            "paddy", "rice", "dhan", "transplant", "tillering", "blast", "stem borer",
            "ಭತ್ತ", "धान", "நெல்", "ಸಸಿ ನೆಡುವ", "रोपाई", "நாற்று",
        ],
        "ragi_sowing_spraying": [
            "ragi", "finger millet", "millet", "dryland", "neck blast", "tur",
            "ರಾಗಿ", "रागी", "கேழ்வரகு",
        ],
    }

    scored: list[tuple[int, dict]] = []
    for doc in docs:
        score = 0
        doc_id = doc["id"]
        for kw in doc_keywords.get(doc_id, []):
            if kw in q:
                # Longer specific phrases get higher weight
                score += 3 if len(kw) > 5 else 2
        if crop and crop.lower() in doc["title"].lower():
            score += 4

        # Token overlap with title and content
        tokens = re.findall(r"[a-zA-Z0-9\u0900-\u097F\u0B80-\u0BFF\u0C80-\u0CFF]+", q)
        text_blob = f"{doc['title']} {doc['content']}".lower()
        for tok in tokens:
            if len(tok) >= 3 and tok in text_blob:
                score += 1

        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:2]]


def _generate_grounded_reply(
    query: str,
    language: LanguageCode,
    context_text: str,
    allow_reminder: bool,
    fallback_answer: str,
    fallback_reminder: Optional[ReminderSuggestion] = None,
) -> tuple[str, Optional[ReminderSuggestion]]:
    client = _get_gemini_client()
    if client is None:
        return fallback_answer, fallback_reminder

    system_instruction = (
        "You are Kisan Sahayak, a warm, trustworthy multilingual voice assistant for Indian farmers. "
        f"You MUST reply ONLY in {LANGUAGE_NAMES[language]} using natural, simple, everyday spoken language. "
        "Keep answer_text to 2 to 3 concise sentences so it sounds clear and natural when read aloud by text-to-speech. "
        "STRICT GROUNDING RULE: Use ONLY the facts provided in the Context below. "
        "Do NOT invent prices, dates, scheme amounts, phone numbers, or weather measurements not present in the Context."
    )
    prompt = (
        f"Farmer question: {query}\n\n"
        f"Verified Context:\n{context_text}\n\n"
        f"Reminder allowed: {allow_reminder}\n"
        "Generate the JSON response in the requested language."
    )
    try:
        interaction = _create_interaction(
            client=client,
            system_instruction=system_instruction,
            prompt=prompt,
            schema=_GroundedReplySchema.model_json_schema(),
        )
        parsed = _GroundedReplySchema.model_validate_json(interaction.output_text)
        reminder = None
        if allow_reminder and parsed.include_reminder and parsed.reminder_title and parsed.reminder_window:
            reminder = ReminderSuggestion(title=parsed.reminder_title, window=parsed.reminder_window)
        elif allow_reminder and fallback_reminder is not None:
            reminder = fallback_reminder
        return parsed.answer_text.strip(), reminder
    except Exception:
        return fallback_answer, fallback_reminder


def _weather_fallback_text(language: LanguageCode, location: str, temp_c: float, rain_prob: int, wind_kmh: float, spray_safe: bool) -> tuple[str, ReminderSuggestion]:
    high_rain = rain_prob >= 40
    if language == "kn":
        if spray_safe:
            advice = "ಈಗ ಸಿಂಪಡಣೆಗೆ ಉತ್ತಮ ಸಮಯವಿದೆ; ಬೆಳಿಗ್ಗೆ 6 ರಿಂದ 9 ಅಥವಾ ಸಂಜೆ 4 ರಿಂದ 6 ರ ನಡುವೆ ಸಿಂಪಡಿಸಿ."
        elif high_rain:
            advice = "ಮಳೆ ಸಾಧ್ಯತೆ ಹೆಚ್ಚಿರುವುದರಿಂದ ಈಗ ಔಷಧಿ ಸಿಂಪಡಿಸಬೇಡಿ; ಕನಿಷ್ಠ 4 ರಿಂದ 6 ಗಂಟೆ ಒಣ ಹವಾಮಾನ ಇರುವಾಗ ಸಿಂಪಡಿಸಿ."
        else:
            advice = "ಗಾಳಿಯ ವೇಗ ಹೆಚ್ಚಿರುವುದರಿಂದ ಈಗ ಔಷಧಿ ಸಿಂಪಡಿಸಬೇಡಿ; ಗಾಳಿ ಕಡಿಮೆ ಇರುವ ಬೆಳಿಗ್ಗೆ ಸಿಂಪಡಿಸಿ."
        text = f"{location} ನಲ್ಲಿ ಪ್ರಸ್ತುತ ತಾಪಮಾನ {temp_c}°C ಇದ್ದು, ಮಳೆ ಸಾಧ್ಯತೆ {rain_prob}% ಮತ್ತು ಗಾಳಿಯ ವೇಗ ಗಂಟೆಗೆ {wind_kmh} ಕಿ.ಮೀ ಇದೆ. {advice}"
        rem = ReminderSuggestion(
            title="ಬೆಳೆ ಸಿಂಪಡಣೆ ಸಮಯ" if spray_safe else ("ಒಣ ಹವಾಮಾನದಲ್ಲಿ ಸಿಂಪಡಣೆ" if high_rain else "ಕಡಿಮೆ ಗಾಳಿಯಲ್ಲಿ ಸಿಂಪಡಣೆ"),
            window="ಇಂದು ಸಂಜೆ 4:00 - 6:00" if spray_safe else "ನಾಳೆ ಬೆಳಿಗ್ಗೆ 6:00 - 9:00",
        )
        return text, rem

    if language == "hi":
        if spray_safe:
            advice = "अभी छिड़काव के लिए मौसम अनुकूल है; सुबह 6 से 9 बजे या शाम 4 से 6 बजे के बीच छिड़काव करें।"
        elif high_rain:
            advice = "बारिश की संभावना अधिक होने के कारण अभी छिड़काव न करें; कम से कम 4 से 6 घंटे सूखा मौसम होने पर छिड़काव करें।"
        else:
            advice = "तेज हवा के कारण अभी छिड़काव न करें; सुबह शांत हवा में छिड़काव करना बेहतर रहेगा।"
        text = f"{location} में अभी तापमान {temp_c}°C है, बारिश की संभावना {rain_prob}% और हवा की गति {wind_kmh} किमी/घंटा है। {advice}"
        rem = ReminderSuggestion(
            title="फसल छिड़काव समय" if spray_safe else ("साफ मौसम में छिड़काव" if high_rain else "शांत हवा में छिड़काव"),
            window="आज शाम 4:00 - 6:00" if spray_safe else "कल सुबह 6:00 - 9:00",
        )
        return text, rem

    if language == "ta":
        if spray_safe:
            advice = "இப்போது மருந்து தெளிக்க வானிலை உகந்ததாக உள்ளது; காலை 6-9 மணி அல்லது மாலை 4-6 மணிக்குள் தெளிக்கவும்."
        elif high_rain:
            advice = "மழை வாய்ப்பு அதிகம் உள்ளதால் இப்போது மருந்து தெளிக்க வேண்டாம்; 4 முதல் 6 மணி நேரம் மழை இல்லாத நேரத்தில் தெளிக்கவும்."
        else:
            advice = "காற்றின் வேகம் அதிகமாக உள்ளதால் இப்போது மருந்து தெளிக்க வேண்டாம்; காற்று குறைந்த காலை நேரத்தில் தெளிக்கவும்."
        text = f"{location} பகுதியில் தற்போது வெப்பநிலை {temp_c}°C, மழை வாய்ப்பு {rain_prob}% மற்றும் காற்றின் வேகம் மணிக்கு {wind_kmh} கி.மீ ஆக உள்ளது. {advice}"
        rem = ReminderSuggestion(
            title="பயிர் தெளிப்பு நேரம்" if spray_safe else ("மழை இல்லாத நேரத்தில் தெளிக்கவும்" if high_rain else "குறைந்த காற்றில் தெளிக்கவும்"),
            window="இன்று மாலை 4:00 - 6:00" if spray_safe else "நாளை காலை 6:00 - 9:00",
        )
        return text, rem

    if spray_safe:
        advice = "Conditions are calm and dry enough for spraying between 6-9 AM or 4-6 PM."
    elif high_rain:
        advice = "Avoid spraying right now due to high rain risk; wait for a dry 4-to-6 hour window."
    else:
        advice = "Avoid spraying right now because wind speed is above 15 km/h; spray during calm early morning hours."
    text = f"In {location}, the current temperature is {temp_c}°C with {rain_prob}% rain probability and {wind_kmh} km/h wind speed. {advice}"
    rem = ReminderSuggestion(
        title="Safe Spraying Window" if spray_safe else ("Check Dry Window for Spraying" if high_rain else "Spray During Calm Morning Wind"),
        window="Today 4:00 PM - 6:00 PM" if spray_safe else "Tomorrow 6:00 AM - 9:00 AM",
    )
    return text, rem


def _mandi_fallback_text(language: LanguageCode, records: list[dict]) -> str:
    top = records[0]
    crop = top["crop"]
    market = top["market"]
    min_p = top["min_price"]
    max_p = top["max_price"]
    modal_p = top["modal_price"]
    date = top["date"]

    if language == "kn":
        return (
            f"{date} ರ ಮಾದರಿ ದರದಂತೆ {market} ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ {crop} ಬೆಳೆಗೆ ಕ್ವಿಂಟಾಲ್‌ಗೆ ₹{min_p} ರಿಂದ ₹{max_p} ರವರೆಗೆ ಬೆಲೆ ಇದ್ದು, "
            f"ಸರಾಸರಿ (Modal) ದರ ₹{modal_p} ಇದೆ. ಮಾರಾಟಕ್ಕೆ ಮುನ್ನ ಸ್ಥಳೀಯ APMC ದರವನ್ನು ಒಮ್ಮೆ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ."
        )
    if language == "hi":
        return (
            f"{date} के नमूना भाव के अनुसार {market} मंडी में {crop} का भाव ₹{min_p} से ₹{max_p} प्रति क्विंटल है, "
            f"और औसत (मॉडल) भाव ₹{modal_p} प्रति क्विंटल है। बेचने से पहले स्थानीय APMC मंडी से ताजा भाव की पुष्टि जरूर करें।"
        )
    if language == "ta":
        return (
            f"{date} மாதிரி விலையின்படி {market} சந்தையில் {crop} குவிண்டாலுக்கு ₹{min_p} முதல் ₹{max_p} வரை விற்கப்படுகிறது; "
            f"சராசரி விலை ₹{modal_p} ஆகும். விற்பனைக்கு முன் உள்ளூர் APMC விலையை உறுதிப்படுத்திக் கொள்ளுங்கள்."
        )
    return (
        f"As per sample APMC data for {date}, {crop} in {market} market is trading between ₹{min_p} and ₹{max_p} per quintal, "
        f"with a modal price of ₹{modal_p}. Please confirm live lot rates at the APMC yard before transport."
    )


def _scheme_fallback_text(language: LanguageCode, docs: list[dict]) -> tuple[str, Optional[ReminderSuggestion]]:
    doc = docs[0]
    doc_id = doc["id"]
    is_guide = doc["category"] == "crop_guide"

    reminder = None
    if is_guide:
        if language == "kn":
            reminder = ReminderSuggestion(title="ಬೆಳೆ ಸಿಂಪಡಣೆ / ಬಿತ್ತನೆ ನಿಯಮ", window="ಬೆಳಿಗ್ಗೆ 6:00 - 9:00 (ಒಣ ಹವಾಮಾನ)")
        elif language == "hi":
            reminder = ReminderSuggestion(title="फसल बुवाई / छिड़काव समय", window="सुबह 6:00 - 9:00 (साफ मौसम)")
        elif language == "ta":
            reminder = ReminderSuggestion(title="பயிர் விதைப்பு / தெளிப்பு நேரம்", window="காலை 6:00 - 9:00 (வறண்ட வானிலை)")
        else:
            reminder = ReminderSuggestion(title=f"{doc['title']} Window", window="6:00 AM - 9:00 AM (dry weather)")

    if doc_id == "pm_kisan":
        texts = {
            "kn": "ಪಿಎಂ-ಕಿಸಾನ್ ಸಮ್ಮಾನ್ ನಿಧಿ ಯೋಜನೆಯಡಿ ಅರ್ಹ ರೈತ ಕುಟುಂಬಗಳಿಗೆ ಪ್ರತಿ ವರ್ಷ ₹6,000 ಸಹಾಯಧನವನ್ನು 3 ಕಂತುಗಳಲ್ಲಿ ತಲಾ ₹2,000 ರಂತೆ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ DBT ಮೂಲಕ ಜಮಾ ಮಾಡಲಾಗುತ್ತದೆ. ಹಣ ಪಡೆಯಲು pmkisan.gov.in ಅಥವಾ CSC ಕೇಂದ್ರದಲ್ಲಿ e-KYC, ಭೂ ದಾಖಲೆ ಪರಿಶೀಲನೆ ಮತ್ತು ಆಧಾರ್-ಬ್ಯಾಂಕ್ ಲಿಂಕ್ ಕಡ್ಡಾಯವಾಗಿದೆ.",
            "hi": "पीएम-किसान सम्मान निधि योजना के तहत पात्र किसान परिवारों को हर साल ₹6,000 की सहायता 3 बराबर किस्तों में ₹2,000 करके सीधे बैंक खाते में भेजी जाती है। लाभ पाने के लिए e-KYC, जमीन के कागजात का सत्यापन और बैंक खाते से आधार लिंक होना अनिवार्य है।",
            "ta": "பிஎம்-கிசான் சம்மான் நிதி திட்டத்தின் கீழ் தகுதியான விவசாயக் குடும்பங்களுக்கு ஆண்டுக்கு ₹6,000 மூன்று தவணைகளில் தலா ₹2,000 வீதம் நேரடியாக வங்கிக் கணக்கில் செலுத்தப்படுகிறது. இந்த உதவியைப் பெற e-KYC மற்றும் ஆதார்-வங்கி இணைப்பு கட்டாயமாகும்.",
            "en": "Under PM-KISAN Samman Nidhi, eligible landholding farmer families receive ₹6,000 per year in 3 equal instalments of ₹2,000 directly into their bank accounts via DBT. Completing e-KYC, land seeding, and Aadhaar-bank account linking is mandatory to receive instalments.",
        }
        return texts[language], reminder

    if language == "en":
        sentences = [s.strip() for s in doc["content"].split(".") if s.strip()]
        return ". ".join(sentences[:2]) + ".", reminder

    # Generic concise fallback if Gemini key is missing for other schemes in regional languages
    prefix = {
        "kn": f"{doc['title']} ಮಾಹಿತಿ: ",
        "hi": f"{doc['title']} जानकारी: ",
        "ta": f"{doc['title']} தகவல்: ",
    }[language]
    sentences = [s.strip() for s in doc["content"].split(".") if s.strip()]
    return prefix + ". ".join(sentences[:2]) + ".", reminder


async def handle_ask(request: AskRequest) -> AskResponse:
    """Classify query, retrieve grounded weather/mandi/scheme facts, and reply in target language."""
    query = request.query.strip()
    language: LanguageCode = request.language
    location = (request.location or "").strip()

    classification = _classify_query(query, language, location)
    intent = classification.intent

    if intent == "out_of_scope":
        return AskResponse(
            answer_text=OUT_OF_SCOPE_REPLIES[language],
            source="Kisan Assistant Safety Policy (KCC 1800-180-1551 / KVK)",
            intent="out_of_scope",
            reminder_suggestion=None,
        )

    if intent == "weather":
        target_location = classification.location_override or classification.market or location or "Bangarapet / Kolar"
        try:
            report = await get_weather(target_location)
        except Exception:
            # Graceful fallback if Open-Meteo is temporarily unreachable
            fallback_msg = {
                "kn": "ಕ್ಷಮಿಸಿ, ಈಗ ಲೈವ್ ಹವಾಮಾನ ಮಾಹಿತಿ ಪಡೆಯಲು ಸಾಧ್ಯವಾಗುತ್ತಿಲ್ಲ. ದಯವಿಟ್ಟು ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ ಅಥವಾ ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್ (1800-180-1551) ಗೆ ಕರೆ ಮಾಡಿ.",
                "hi": "माफ़ कीजिए, अभी लाइव मौसम की जानकारी नहीं मिल पा रही है। कृपया थोड़ी देर बाद फिर कोशिश करें या किसान कॉल सेंटर (1800-180-1551) पर संपर्क करें।",
                "ta": "மன்னிக்கவும், தற்போது நேரடி வானிலை தகவலைப் பெற முடியவில்லை. சிறிது நேரம் கழித்து முயற்சிக்கவும் அல்லது கிசான் கால் சென்டர் (1800-180-1551) ஐ அழைக்கவும்.",
                "en": "Sorry, live weather data is temporarily unavailable right now. Please try again shortly or call the Kisan Call Centre at 1800-180-1551.",
            }[language]
            return AskResponse(
                answer_text=fallback_msg,
                source="Open-Meteo Live Weather",
                intent="weather",
                reminder_suggestion=None,
            )

        context_text = (
            f"Location: {report.location_name}\n"
            f"Temperature: {report.temperature_c} °C\n"
            f"Rain probability (next 6 hours): {report.rain_probability}%\n"
            f"Wind speed: {report.wind_speed_kmh} km/h\n"
            f"Farming & spraying advisory: {report.advisory}\n"
            f"Suggested window: {report.suggested_window}"
        )
        fallback_answer, fallback_rem = _weather_fallback_text(
            language,
            report.location_name,
            report.temperature_c,
            report.rain_probability,
            report.wind_speed_kmh,
            report.spray_safe,
        )
        answer_text, reminder = _generate_grounded_reply(
            query=query,
            language=language,
            context_text=context_text,
            allow_reminder=True,
            fallback_answer=fallback_answer,
            fallback_reminder=fallback_rem,
        )
        return AskResponse(
            answer_text=answer_text,
            source=report.source,
            intent="weather",
            reminder_suggestion=reminder,
        )

    if intent == "mandi_price":
        crop = classification.crop or normalize_crop(query)
        market = classification.market or normalize_market(query) or normalize_market(location)
        mandi_result = search_mandi_prices(crop=crop, market=market)
        records = mandi_result["records"]

        if not records:
            return AskResponse(
                answer_text=UNAVAILABLE_MANDI_REPLIES[language],
                source="Karnataka APMC Sample Data",
                intent="mandi_price",
                reminder_suggestion=None,
            )

        # Keep concise top records (prefer Kolar/Bangarapet first if no market specified)
        records_summary = "\n".join(
            f"- Crop: {r['crop']}, Market: {r['market']} APMC, Min: ₹{r['min_price']}/quintal, "
            f"Max: ₹{r['max_price']}/quintal, Modal: ₹{r['modal_price']}/quintal, Date: {r['date']}"
            for r in records[:5]
        )
        fallback_answer = _mandi_fallback_text(language, records)
        answer_text, _ = _generate_grounded_reply(
            query=query,
            language=language,
            context_text=records_summary,
            allow_reminder=False,
            fallback_answer=fallback_answer,
        )
        return AskResponse(
            answer_text=answer_text,
            source=mandi_result["source"],
            intent="mandi_price",
            reminder_suggestion=None,
        )

    # scheme_or_guide
    docs = _retrieve_scheme_docs(query, classification.crop)
    if not docs:
        return AskResponse(
            answer_text=OUT_OF_SCOPE_REPLIES[language],
            source="Kisan Assistant Safety Policy (KCC 1800-180-1551 / KVK)",
            intent="out_of_scope",
            reminder_suggestion=None,
        )

    top_doc = docs[0]
    context_text = "\n\n".join(
        f"Title: {d['title']}\nSource: {d['source_name']}\nDetails: {d['content']}"
        for d in docs
    )
    allow_reminder = any(d["category"] == "crop_guide" for d in docs) or any(
        kw in query.lower() for kw in ["spray", "sow", "ಸಿಂಪಡ", "ಬಿತ್ತ", "छिड़काव", "बुवाई", "தெளி", "விதை"]
    )
    fallback_answer, fallback_rem = _scheme_fallback_text(language, docs)
    answer_text, reminder = _generate_grounded_reply(
        query=query,
        language=language,
        context_text=context_text,
        allow_reminder=allow_reminder,
        fallback_answer=fallback_answer,
        fallback_reminder=fallback_rem,
    )
    return AskResponse(
        answer_text=answer_text,
        source=top_doc["source_name"],
        intent="scheme_or_guide",
        reminder_suggestion=reminder,
    )
