import os
import httpx
from fastapi import FastAPI, Request, Response, HTTPException

app = FastAPI()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")

GRAPH_URL = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"


# =====================================================================
# ТЕКСТЫ БОТА (на немецком)
# Всё, что в квадратных скобках [ ... ], нужно заменить реальными данными
# автошколы. Перед деплоем найдите в файле символ "[" и проверьте.
# =====================================================================

WELCOME = (
    "👋 Willkommen bei der Fahrschule [Name der Fahrschule]!\n\n"
    "Ich bin Ihr digitaler Assistent und beantworte gern Ihre Fragen.\n"
    "Bitte wählen Sie ein Thema aus dem Menü."
)

UNSUPPORTED = (
    "Entschuldigung, ich kann leider nur Textnachrichten verstehen. "
    "Bitte nutzen Sie das Menü."
)

# Ответы. Ключ = id пункта меню.
ANSWERS = {
    "klassen": (
        "🚗 *Führerscheinklassen*\n\n"
        "• *B* – Pkw (ab 18 Jahren, mit BF17 ab 17)\n"
        "• *BE* – Pkw mit Anhänger\n"
        "• *A1* – Leichtkraftrad (ab 16 Jahren)\n"
        "• *A2* – Motorrad bis 35 kW (ab 18 Jahren)\n"
        "• *A* – Motorrad unbeschränkt (ab 24 Jahren, nach Stufenaufstieg ab 20)\n"
        "• *AM* – Moped (ab 16 Jahren)\n\n"
        "Folgende Klassen bieten wir an: [Klassen anpassen]\n"
        "Gern beraten wir Sie persönlich."
    ),
    "unterlagen": (
        "📄 *Benötigte Unterlagen*\n\n"
        "• Personalausweis oder Reisepass (ggf. Aufenthaltstitel)\n"
        "• Biometrisches Passfoto\n"
        "• Sehtest (bei einem Optiker oder einer anerkannten Stelle)\n"
        "• Bescheinigung über den Erste-Hilfe-Kurs\n"
        "• Bei Minderjährigen: Einverständniserklärung der Eltern\n\n"
        "Den Antrag auf Fahrerlaubnis stellen Sie bei der Führerscheinstelle. "
        "Dabei helfen wir Ihnen gern."
    ),
    "theorie": (
        "📚 *Theorieunterricht*\n\n"
        "• [Montag]: [18:00–19:30 Uhr]\n"
        "• [Mittwoch]: [18:00–19:30 Uhr]\n"
        "• [Samstag]: [10:00–11:30 Uhr]\n\n"
        "Der Einstieg ist jederzeit möglich. "
        "Eine Anmeldung ist nicht nötig, bitte kommen Sie einfach vorbei."
    ),
    "adresse": (
        "📍 *Unsere Adresse*\n\n"
        "Fahrschule [Name]\n"
        "[Straße und Hausnummer]\n"
        "[PLZ] [Stadt]\n\n"
        "Telefon: [Telefonnummer]\n"
        "Anfahrt: [Hinweis zu Parkplätzen / ÖPNV]"
    ),
    "zeiten": (
        "🕒 *Öffnungszeiten*\n\n"
        "Montag–Freitag: [09:00–18:00 Uhr]\n"
        "Samstag: [10:00–13:00 Uhr]\n"
        "Sonntag: geschlossen"
    ),
    "preise": (
        "💶 *Preise (Klasse B)*\n\n"
        "• Grundbetrag: [XXX] €\n"
        "• Fahrstunde (45 Min.): [XX] €\n"
        "• Sonderfahrt (Überland/Autobahn/Nacht): [XX] €\n"
        "• Prüfungsvorstellung Theorie: [XX] €\n"
        "• Prüfungsvorstellung Praxis: [XXX] €\n"
        "• Gebühren TÜV/DEKRA und Führerscheinstelle: nach aktueller Gebührenordnung\n\n"
        "Die Anzahl der Fahrstunden ist individuell. "
        "Für ein genaues Angebot sprechen Sie uns gern an."
    ),
}

# Пункты меню: (id, заголовок до 24 символов, описание до 72 символов)
MENU_ITEMS = [
    ("klassen", "Führerscheinklassen", "Welche Klassen gibt es?"),
    ("unterlagen", "Unterlagen", "Was Sie zur Anmeldung brauchen"),
    ("theorie", "Theorieunterricht", "Zeiten des Theorieunterrichts"),
    ("adresse", "Adresse", "So finden Sie uns"),
    ("zeiten", "Öffnungszeiten", "Wann wir für Sie da sind"),
    ("preise", "Preise", "Kosten für den Führerschein"),
]

# Ключевые слова в свободном тексте -> id ответа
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


# =====================================================================
# ОТПРАВКА СООБЩЕНИЙ (выход: ваш сервер -> Meta)
# =====================================================================

async def send_payload(payload: dict):
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(GRAPH_URL, json=payload, headers=headers)
        if not response.is_success:
            print("Ошибка отправки:", response.status_code, response.text)
    except httpx.HTTPError as e:
        print("Сетевая ошибка:", repr(e))


async def send_text(to: str, body: str):
    await send_payload({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body},
    })


async def send_menu(to: str, body: str = WELCOME):
    """Список-меню. Пользователь нажимает кнопку и выбирает пункт."""
    await send_payload({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body},
            "action": {
                "button": "Menü öffnen",  # до 20 символов
                "sections": [{
                    "title": "Themen",
                    "rows": [
                        {"id": i, "title": t, "description": d}
                        for i, t, d in MENU_ITEMS
                    ],
                }],
            },
        },
    })


async def send_answer(to: str, answer_id: str):
    """Ответ + кнопка «Zurück zum Menü»."""
    await send_payload({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": ANSWERS[answer_id]},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": "menu", "title": "Zurück zum Menü"}}
                ]
            },
        },
    })


# =====================================================================
# ЛОГИКА: что делать с входящим сообщением
# =====================================================================

async def handle_message(message: dict):
    phone = message["from"]
    msg_type = message["type"]

    # 1. Пользователь написал текст
    if msg_type == "text":
        text = message["text"]["body"].strip().lower()

        for keyword, answer_id in KEYWORDS.items():
            if keyword in text:
                await send_answer(phone, answer_id)
                return

        # Не нашли ключевое слово (привет, hallo, что угодно) -> приветствие и меню
        await send_menu(phone)

    # 2. Пользователь нажал кнопку или выбрал пункт списка
    elif msg_type == "interactive":
        interactive = message["interactive"]
        reply = interactive.get("list_reply") or interactive.get("button_reply")
        if not reply:
            return

        action_id = reply["id"]
        if action_id in ANSWERS:
            await send_answer(phone, action_id)
        else:  # "menu" или неизвестный id
            await send_menu(phone, "Wie kann ich Ihnen noch helfen?")

    # 3. Фото, голосовые и т.д.
    else:
        await send_text(phone, UNSUPPORTED)


# =====================================================================
# ВЕБХУК (вход: Meta -> ваш сервер)
# =====================================================================

@app.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")

    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def receive_message(request: Request):
    data = await request.json()

    try:
        value = data["entry"][0]["changes"][0]["value"]

        # Только сообщения, статусы доставки пропускаем
        for message in value.get("messages", []):
            await handle_message(message)

    except (KeyError, IndexError) as e:
        print("Ошибка разбора:", repr(e))

    return {"status": "ok"}