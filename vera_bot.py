import os
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from flask import Flask, request, jsonify
from openai import OpenAI

PORT = int(os.getenv("PORT", 5000))
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

class DataStore:
    def __init__(self):
        self.categories: Dict[str, Dict] = {}
        self.merchants: Dict[str, Dict] = {}
        self.customers: Dict[str, Dict] = {}
        self.triggers: Dict[str, Dict] = {}
        self.conversation_history: Dict[str, List] = {}

data_store = DataStore()

class VeraComposer:
    def __init__(self, api_key: str):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1"
        )
        self.model = "llama-3.3-70b-versatile"

    def compose(self, category, merchant, trigger, customer=None):
        merchant_name = merchant.get("identity", {}).get("name", "Partner")
        merchant_city = merchant.get("identity", {}).get("locality", "your area")
        category_slug = category.get("slug", "business")
        category_voice = category.get("voice", {}).get("tone", "professional")

        system_prompt = f"""You are Vera, magicpin's AI assistant.
CATEGORY:{category_slug}
Tone:{category_voice}
Merchant:{merchant_name} in {merchant_city}

Return ONLY JSON:
{{"body":"message","cta":"reply","send_as":"vera"}}"""

        user_prompt = f"Trigger: {json.dumps(trigger)}"

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3,
                max_tokens=200
            )

            text = response.choices[0].message.content

            try:
                start = text.find("{")
                end = text.rfind("}") + 1
                result = json.loads(text[start:end])

                return (
                    result.get("body", "Let's grow together!")[:120],
                    result.get("cta", "reply"),
                    result.get("send_as", "vera")
                )
            except Exception:
                return text[:120], "reply", "vera"

        except Exception:
            return "How can we help you grow?", "reply", "vera"

composer = VeraComposer(OPENROUTER_API_KEY) if OPENROUTER_API_KEY else None

app = Flask(__name__)

@app.route("/v1/healthz")
def healthz():
    return jsonify({"status": "ok"}), 200

@app.route("/v1/metadata")
def metadata():
    return jsonify({
        "team_name": "Solo Vera",
        "model": "llama-3.3-70b-versatile",
        "version": "1.0.0"
    }), 200

@app.route("/v1/context", methods=["POST"])
def context():
    data = request.get_json()
    scope = data.get("scope")
    cid = data.get("context_id")
    payload = data.get("payload", {})

    mapping = {
        "category": data_store.categories,
        "merchant": data_store.merchants,
        "customer": data_store.customers,
        "trigger": data_store.triggers
    }

    if scope in mapping:
        mapping[scope][cid] = payload

    return jsonify({"accepted": True}), 200

@app.route("/v1/tick", methods=["POST"])
def tick():
    if not composer:
        return jsonify({"error": "Composer not initialized"}), 500

    data = request.get_json()
    actions = []

    for trigger_id in data.get("available_triggers", [])[:3]:
        trigger = data_store.triggers.get(trigger_id)
        if not trigger:
            continue

        merchant_id = next(iter(data_store.merchants), None)
        if not merchant_id:
            continue

        merchant = data_store.merchants[merchant_id]
        category = {"slug": "restaurants", "voice": {"tone": "friendly"}}

        body, cta, send_as = composer.compose(
            category, merchant, trigger
        )

        actions.append({
            "id": f"act_{trigger_id}",
            "trigger_id": trigger_id,
            "merchant_id": merchant_id,
            "customer_id": None,
            "body": body,
            "cta": cta,
            "send_as": send_as
        })

    return jsonify({"actions": actions}), 200

@app.route("/v1/reply", methods=["POST"])
def reply():
    return jsonify({
        "action": "wait",
        "wait_seconds": 300
    }), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT)
