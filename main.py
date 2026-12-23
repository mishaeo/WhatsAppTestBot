import os
import time
import httpx
from fastapi import FastAPI, Request, Response, HTTPException

app = FastAPI()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
GRAPH_VERSION = os.getenv("GRAPH_VERSION", "v21.0")

# Единый источник тем: id -> (title, description, answer)
TOPICS = {
    "klassen": (
        "Führerscheinklassen",
        "Welche Klassen gibt es?",
        "🚗 *Führerscheinklassen*\n\n"
        "• *B* – Pkw (ab 18, mit BF17 ab 17)\n"
        "• *BE* – Pkw mit Anhänger\n"
        "• *A1 / A2 / A / AM*\n\n"
        "Anpassen: [Klassen der Fahrschule]",
    ),
    "unterlagen": (
        "Unterlagen",
        "Was Sie zur Anmeldung brauchen",
        "📄 *Benötigte Unterlagen*\n\n"
        "• Ausweis / Reisepass (ggf. Aufenthaltstitel)\n"
        "• Biometrisches Passfoto\n"
        "• Sehtest & Erste-Hilfe-Kurs\n"
        "• Bei Minderjährigen: Einverständnis der Eltern\n\n"
        "Originale bringen Sie bitte ins Büro mit.",
    ),
    "theorie": (
        "Theorieunterricht",
        "Zeiten des Theorieunterrichts",
        "📚 *Theorieunterricht*\n\n"
        "• [Mo/Mi/Sa]: [Uhrzeiten]\n"
        "Einstieg jederzeit nach Absprache.",
    ),
    "adresse": (
        "Adresse",
        "So finden Sie uns",
        "📍 *Fahrschule [Name]*\n[Straße], [PLZ] Stuttgart\nTel: [Nummer]",
    ),
    "zeiten": (
        "Öffnungszeiten",
        "Wann wir für Sie da sind",
        "🕒 *Öffnungszeiten*\nMo–Fr: [09–18], Sa: [10–13], So: geschlossen",
    ),
    "preise": (
        "Preise",
        "Kosten für den Führerschein",
        "💶 *Preise (Klasse B)*\n"
        "Grundbetrag: [XXX] €, Fahrstunde: [XX] €.\n"
        "Finales Angebot nach Beratung.",
    ),
}

KEYWORDS = {
    "preis": "preise",
    "kosten": "preise",
    "adresse": "adresse",
    "anfahrt": "adresse",
    "öffnungszeit": "zeiten",
    "geöffnet": "zeiten",
    "theorie": "theorie",
    "unterlagen": "unterlagen",
    "dokumente": "unterlagen",
    "klasse": "klassen",
}

WELCOME = "👋 Willkommen bei der Fahrschule [Name]!\nBitte wählen Sie ein Thema."
UNSUPPORTED = "Bitte nutzen Sie das Menü oder schreiben Sie kurz Ihr Anliegen."

# Простой TTL-кэш для защиты от дублей webhook (на 1 инстансе Railway)
SEEN_IDS: dict[str, float] = {}
SEEN_TTL_SEC = 600


def is_duplicate(msg_id: str | None) -> bool:
    if not msg_id:
        return False
    now = time.monotonic()
    expired = [k for k, exp in SEEN_IDS.items() if exp < now]
    for k in expired:
        del SEEN_IDS[k]
    if msg_id in SEEN_IDS:
        return True
    SEEN_IDS[msg_id] = now + SEEN_TTL_SEC
    return False


def messages_url() -> str:
    return f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/messages"


async def send_payload(payload: dict):
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        print("Missing WHATSAPP_TOKEN or PHONE_NUMBER_ID")
        return
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(messages_url(), json=payload, headers=headers)
        if not resp.is_success:
            print("WA send error:", resp.status_code, resp.text)
    except httpx.HTTPError as e:
        print("WA network error:", repr(e))


async def send_menu(to: str, body: str = WELCOME):
    rows = [
        {"id": k, "title": title[:24], "description": desc[:72]}
        for k, (title, desc, _) in TOPICS.items()
    ]
    await send_payload({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body},
            "action": {"button": "Menü öffnen", "sections": [{"title": "Themen", "rows": rows}]},
        },
    })


async def send_answer(to: str, topic_id: str):
    topic = TOPICS.get(topic_id)
    if not topic:
        await send_menu(to, "Wie kann ich Ihnen helfen?")
        return
    await send_payload({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": topic[2]},
            "action": {
                "buttons": [{"type": "reply", "reply": {"id": "menu", "title": "Zurück zum Menü"}}]
            },
        },
    })


async def handle_message(message: dict):
    if is_duplicate(message.get("id")):
        return

    phone = message["from"]
    msg_type = message["type"]

    if msg_type == "text":
        text = message["text"]["body"].strip().lower()
        for kw, topic_id in KEYWORDS.items():
            if kw in text:
                await send_answer(phone, topic_id)
                return
        await send_menu(phone)

    elif msg_type == "interactive":
        reply = (
            message["interactive"].get("list_reply")
            or message["interactive"].get("button_reply")
        )
        if not reply:
            return
        action_id = reply["id"]
        if action_id in TOPICS:
            await send_answer(phone, action_id)
        else:
            await send_menu(phone, "Wie kann ich Ihnen noch helfen?")

    else:
        await send_payload({
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": UNSUPPORTED},
        })


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/webhook")
async def verify_webhook(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(content=p.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def receive_message(request: Request):
    data = await request.json()
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for message in value.get("messages", []):
                    await handle_message(message)
    except (KeyError, TypeError) as e:
        print("Webhook parse error:", repr(e))
    return {"status": "ok"}