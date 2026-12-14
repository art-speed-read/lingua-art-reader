import os
import sqlite3
import time
import requests
import threading
import uuid
from flask import Flask, request, jsonify

app = Flask(__name__)

# Данные бота и Render
BOT_TOKEN = os.environ.get('BOT_TOKEN')
RENDER_EXTERNAL_URL = os.environ.get('RENDER_EXTERNAL_URL')

# Данные ЮKassa (добавим их в настройках Render)
YOOKASSA_SHOP_ID = os.environ.get('YOOKASSA_SHOP_ID')
YOOKASSA_SECRET_KEY = os.environ.get('YOOKASSA_SECRET_KEY')

def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, expires_at INTEGER)''')
    conn.commit()
    conn.close()

def send_telegram(method, data):
    if not BOT_TOKEN: return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        requests.post(url, json=data, timeout=5)
    except Exception as e:
        print(f"Error: {e}")

@app.route('/', methods=['POST'])
def telegram_webhook():
    update = request.get_json()
    if not update: return "OK", 200

    # Обработка команды /start
    if "message" in update and "text" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        if update["message"]["text"] == "/start":
            keyboard = {
                "inline_keyboard": [
                    [{"text": "🚀 Попробовать (1 генерация) - 49 ₽", "callback_data": "buy_once"}],
                    [{"text": "📅 Доступ на 1 месяц - 390 ₽", "callback_data": "buy_month"}],
                    [{"text": "♾ Доступ навсегда - 490 ₽", "callback_data": "buy_forever"}],
                    [{"text": "⭐ Оплатить Stars (50 XTR)", "callback_data": "buy_stars_month"}]
                ]
            }
            welcome_text = (
                "📖 **Добро пожаловать в Lingua Art Reader!**\n\n"
                "Наш сервис помогает читать тексты на английском, испанском и китайском в 5 раз быстрее.\n\n"
                "**Выберите тариф:**\n"
                "🔹 1 генерация текста — отличный способ протестировать сервис.\n"
                "🔹 Месяц — для регулярных занятий.\n"
                "🔹 Навсегда — лучшая цена и доступ без ограничений.\n\n"
                "Оплата картой РФ, СБП или Telegram Stars:"
            )
            send_telegram("sendMessage", {
                "chat_id": chat_id, 
                "text": welcome_text, 
                "parse_mode": "Markdown",
                "reply_markup": keyboard
            }) 

    # Обработка нажатий на кнопки
    if "callback_query" in update:
        callback_id = update["callback_query"]["id"]
        chat_id = update["callback_query"]["message"]["chat"]["id"]
        data = update["callback_query"]["data"]
        
        send_telegram("answerCallbackQuery", {"callback_query_id": callback_id})
        
        # --- ОПЛАТА ЗВЕЗДАМИ ---
        if data == "buy_stars_month":
            send_telegram("sendInvoice", {
                "chat_id": chat_id, 
                "title": "Доступ на 1 месяц (Stars)", 
                "description": "Оплата доступа к быстрой читалке через Telegram Stars",
                "payload": "sub_month_stars", 
                "currency": "XTR",
                "prices": [{"label": "Месяц", "amount": 50}]
            })
            return "OK", 200

        # --- ОПЛАТА ЧЕРЕЗ ЮKASSA (Карта / СБП) ---
        if data in ["buy_once", "buy_month", "buy_forever"]:
            if not YOOKASSA_SHOP_ID or not YOOKASSA_SECRET_KEY:
                send_telegram("sendMessage", {"chat_id": chat_id, "text": "⚠️ Оплата картой временно настраивается. Пожалуйста, используйте Telegram Stars."})
                return "OK", 200

            # Определяем сумму и описание
            if data == "buy_once":
                amount = 4900 # 49.00 руб
                description = "1 генерация текста"
                payload = "tariff_once"
            elif data == "buy_month":
                amount = 39000 # 390.00 руб
                description = "Доступ на 1 месяц"
                payload = "tariff_month"
            else:
                amount = 49000 # 490.00 руб
                description = "Доступ навсегда"
                payload = "tariff_forever"

            # Создаем платеж в ЮKassa
            idempotence_key = str(uuid.uuid4())
            headers = {
                "Idempotence-Key": idempotence_key,
                "Content-Type": "application/json"
            }
            auth = (YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY)
            payment_data = {
                "amount": {"value": f"{amount/100:.2f}", "currency": "RUB"},
                "confirmation": {"type": "redirect", "return_url": RENDER_EXTERNAL_URL},
                "capture": True,
                "description": description,
                "metadata": {"chat_id": chat_id, "payload": payload}
            }
            
            try:
                res = requests.post("https://api.yookassa.ru/v3/payments", json=payment_data, headers=headers, auth=auth)
                res_data = res.json()
                if "confirmation" in res_data and "confirmation_url" in res_data["confirmation"]:
                    pay_url = res_data["confirmation"]["url"]
                    # Отправляем кнопку со ссылкой на оплату
                    keyboard = {"inline_keyboard": [[{"text": "💳 Перейти к оплате", "url": pay_url}]]}
                    send_telegram("sendMessage", {"chat_id": chat_id, "text": f"Вы выбрали: {description}. Нажмите кнопку ниже для оплаты:", "reply_markup": keyboard})
                else:
                    send_telegram("sendMessage", {"chat_id": chat_id, "text": "Ошибка создания платежа. Попробуйте позже."})
            except Exception as e:
                print(f"YooKassa Error: {e}")
                send_telegram("sendMessage", {"chat_id": chat_id, "text": "Ошибка соединения с платежной системой."})
            return "OK", 200

    # --- УСПЕШНАЯ ОПЛАТА ЗВЕЗДАМИ ---
    if "message" in update and "successful_payment" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        payload = update["message"]["successful_payment"]["invoice_payload"]
        
        # Пока делаем только месяц
        expires_at = int(time.time()) + (30*24*60*60) 
            
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO users (user_id, expires_at) VALUES (?, ?)", (chat_id, expires_at))
        conn.commit()
        conn.close()
        
        send_telegram("sendMessage", {"chat_id": chat_id, "text": "✅ Оплата Stars прошла! Нажми кнопку 'Открыть читалку'."})
        return "OK", 200

    return "OK", 200

# --- ВЕБХУК ДЛЯ ЮKASSA (Уведомление об оплате) ---
@app.route('/yookassa_webhook', methods=['POST'])
def yookassa_webhook():
    data = request.get_json()
    if not data: return "OK", 200
    
    # Если платеж успешен
    if data.get("event") == "payment.succeeded":
        metadata = data.get("object", {}).get("metadata", {})
        chat_id = metadata.get("chat_id")
        payload = metadata.get("payload")
        
        if chat_id and payload:
            # Выдаем доступ
            if payload == "tariff_once":
                expires_at = int(time.time()) + 3600 # 1 час доступа для теста (или логика 1 генерации)
            elif payload == "tariff_month":
                expires_at = int(time.time()) + (30*24*60*60)
            else:
                expires_at = 9999999999
                
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            c.execute("INSERT OR REPLACE INTO users (user_id, expires_at) VALUES (?, ?)", (chat_id, expires_at))
            conn.commit()
            conn.close()
            
            send_telegram("sendMessage", {"chat_id": chat_id, "text": "✅ Оплата картой прошла успешно! Нажми кнопку 'Открыть читалку'."})
            
    return "OK", 200

@app.route('/check_access', methods=['GET'])
def check_access():
    user_id = request.args.get('user_id')
    if not user_id: return jsonify({"active": False}), 400
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute("SELECT expires_at FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return jsonify({"active": bool(result and result[0] > int(time.time()))})

@app.route('/set_webhook')
def set_webhook():
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook?url={RENDER_EXTERNAL_URL}/"
    res = requests.get(url)
    return f"Webhook setup: {res.text}"

# --- БУДИЛЬНИК ---
def keep_alive():
    while True:
        try:
            if RENDER_EXTERNAL_URL:
                requests.get(f"{RENDER_EXTERNAL_URL}/set_webhook", timeout=10)
        except: pass
        time.sleep(600)

threading.Thread(target=keep_alive, daemon=True).start()
init_db()
