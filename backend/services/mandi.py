from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "mandi_prices.json"

CROP_ALIASES: dict[str, list[str]] = {
    "Tomato": ["tomato", "tomatoes", "ಟೊಮೆಟೊ", "ಟೊಮ್ಯಾಟೊ", "टमाटर", "தக்காளி", "tamatar", "thakkali"],
    "Onion": ["onion", "onions", "ಈರುಳ್ಳಿ", "ಉಳ್ಳಾಗಡ್ಡಿ", "प्याज", "प्याज़", "வெங்காயம்", "pyaz", "eerulli", "vengayam"],
    "Potato": ["potato", "potatoes", "ಆಲೂಗಡ್ಡೆ", "आलू", "உருளைக்கிழங்கு", "aloo", "alugadde", "urulaikizhangu"],
    "Paddy": ["paddy", "rice", "dhan", "ಭತ್ತ", "ಅಕ್ಕಿ", "धान", "நெல்", "bhatta", "nel"],
    "Ragi": ["ragi", "finger millet", "ರಾಗಿ", "रागी", "கேழ்வரகு", "kezhvaragu"],
    "Maize": ["maize", "corn", "ಮೆಕ್ಕೆಜೋಳ", "ಜೋಳ", "मक्का", "மக்காச்சோளம்", "makka", "mekkejola"],
}

MARKET_ALIASES: dict[str, list[str]] = {
    "Bangarapet": ["bangarapet", "ಬಂಗಾರಪೇಟೆ", "बंगारपेट", "பங்காரப்பேட்டை"],
    "Kolar": ["kolar", "ಕೋಲಾರ", "कोलार", "கோலார்"],
    "Bengaluru": ["bengaluru", "bangalore", "ಬೆಂಗಳೂರು", "बेंगलुरु", "बंगलौर", "பெங்களூர்"],
    "Mysuru": ["mysuru", "mysore", "ಮೈಸೂರು", "मैसूर", "மைசூர்"],
    "Hubballi": ["hubballi", "hubli", "ಹುಬ್ಬಳ್ಳಿ", "हुबली", "ஹூப்ளி"],
}


def _load_prices() -> list[dict]:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def normalize_crop(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    lower = text.strip().lower()
    for canonical, aliases in CROP_ALIASES.items():
        if any(alias.lower() in lower for alias in aliases):
            return canonical
    return None


def normalize_market(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    lower = text.strip().lower()
    for canonical, aliases in MARKET_ALIASES.items():
        if any(alias.lower() in lower for alias in aliases):
            return canonical
    return None


def search_mandi_prices(
    crop: Optional[str] = None,
    market: Optional[str] = None,
) -> dict:
    """Search mandi_prices.json by crop and optional market name."""
    records = _load_prices()
    canonical_crop = normalize_crop(crop) if crop else None
    canonical_market = normalize_market(market) if market else None

    filtered = records
    if canonical_crop:
        filtered = [r for r in filtered if r["crop"].lower() == canonical_crop.lower()]
    if canonical_market:
        filtered = [r for r in filtered if r["market"].lower() == canonical_market.lower()]

    if canonical_market and filtered:
        source = f"{canonical_market} APMC Sample Data"
    elif filtered:
        markets = sorted({r["market"] for r in filtered})
        source = f"{markets[0]} APMC Sample Data" if len(markets) == 1 else "Karnataka APMC Sample Data"
    else:
        source = "Karnataka APMC Sample Data"

    return {
        "crop": canonical_crop or crop,
        "market": canonical_market or market,
        "records": filtered,
        "source": source,
    }
