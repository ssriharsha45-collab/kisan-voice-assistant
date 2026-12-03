"""Demo verification script testing 4 core scenarios against POST /api/ask."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient

# Ensure backend directory is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

from main import app  # noqa: E402


TEST_CASES = [
    {
        "name": "1. Weather in Kannada (Bangarapet/Kolar)",
        "payload": {
            "query": "ಇಂದು ಬಂಗಾರಪೇಟೆಯಲ್ಲಿ ಮಳೆ ಬರುತ್ತದೆಯೇ? ಔಷಧಿ ಸಿಂಪಡಿಸಬಹುದೇ?",
            "language": "kn",
            "location": "Bangarapet",
        },
        "expected_intent": "weather",
        "expect_reminder": True,
    },
    {
        "name": "2. PM-KISAN Scheme in Hindi",
        "payload": {
            "query": "पीएम किसान सम्मान निधि योजना में कितने पैसे मिलते हैं और e-KYC कैसे करें?",
            "language": "hi",
            "location": "Kolar",
        },
        "expected_intent": "scheme_or_guide",
        "expect_reminder": False,
    },
    {
        "name": "3. Tomato Price in Tamil",
        "payload": {
            "query": "கோலார் மண்டியில் இன்று தக்காளி விலை என்ன?",
            "language": "ta",
            "location": "Kolar",
        },
        "expected_intent": "mandi_price",
        "expect_reminder": False,
    },
    {
        "name": "4. Out-of-scope Cricket question (Strict Fallback)",
        "payload": {
            "query": "Who won yesterday's IPL cricket match and what was Virat Kohli's score?",
            "language": "en",
            "location": "Bengaluru",
        },
        "expected_intent": "out_of_scope",
        "expect_reminder": False,
    },
]


def run_tests() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200, f"Health check failed: {health.text}"
    print(f"[PASS] /health -> {health.json()}\n")

    for case in TEST_CASES:
        print(f"=== {case['name']} ===")
        resp = client.post("/api/ask", json=case["payload"])
        assert resp.status_code == 200, f"Request failed: {resp.status_code} {resp.text}"
        data = resp.json()

        print(json.dumps(data, ensure_ascii=False, indent=2))

        assert data["intent"] == case["expected_intent"], (
            f"Expected intent {case['expected_intent']}, got {data['intent']}"
        )
        assert data["answer_text"], "answer_text must be non-empty"
        assert data["source"], "source must be non-empty"

        if case["expected_intent"] == "out_of_scope":
            assert "1800-180-1551" in data["answer_text"], "Fallback must cite KCC helpline"
            assert "KVK" in data["answer_text"] or "Krishi Vigyan Kendra" in data["answer_text"]

        if case["expect_reminder"]:
            assert data.get("reminder_suggestion") is not None, "Expected reminder_suggestion for weather query"

        print("[PASS]\n")

    print("All 4 demo test cases passed!")


if __name__ == "__main__":
    run_tests()
