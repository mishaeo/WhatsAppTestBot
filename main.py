import os
import httpx
from fastapi import FastAPI, Request, Response, HTTPException

app = FastAPI()

# Эти значения подтянутся из настроек Variables на Railway
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "TOKEN246") ### токен скрыть
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")


# 1. Верификация вебхука в Meta (GET-запрос)
@app.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")

    raise HTTPException(status_code=403, detail="Verification failed")


# 2. Прием входящих сообщений от WhatsApp (POST-запрос)
@app.post("/webhook") # ловит пост запрос
async def receive_message(request: Request): # что такое request
    data = await request.json() # Получение данных пользователя и сообщения

    try:
        entry = data["entry"][0] # Разбор json сообщения
        changes = entry["changes"][0] # Разбор json сообщения
        value = changes["value"] # Разбор json сообщения

        # Проверяем, что пришло именно сообщение, а не статус "доставлено/прочитано"
        if "messages" in value: # проверка на формат ключа messages
            message = value["messages"][0]
            sender_phone = message["from"] # Запись номера отправителя

            # Отправка сообщения пользователю
            if message["type"] == "text": # Проверка на формат сообщения "Текст"
                text_body = message["text"]["body"]
                text = text_body.strip().lower() # strip убирает пробелы по краям, lower переводит в нижний регистр

                if text == "привет":
                    reply = "Привет!"
                elif text == "пока":
                    reply = "Пока! Обращайтесь, если что."
                elif text == "как дела":
                    reply = "Всё хорошо, спасибо!"
                else:
                    reply = "Я вас не понял. Напишите «привет»."

                await send_whatsapp_message(sender_phone, reply)

    except (KeyError, IndexError):
        pass

    return {"status": "ok"} # говорим Meta что все хорошо и сообщение пришло


# 3. Отправка ответа пользователю через Meta API
async def send_whatsapp_message(to_phone: str, text: str):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    ### https:// - для ссылки
    ### graph.facebook.com -
    ### v21.0 - версия API
    ### {PHONE_NUMBER_ID} - номер отправителя
    ### /messages - что сделать

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}", ### предявить токен для ответа
        "Content-Type": "application/json", ### ответ в формате json
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": text}, ### ???
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code != 200:
            print("Ошибка отправки:", response.text)