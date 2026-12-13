import os
import sqlite3
import time
import requests
import threading
from flask import Flask, request, jsonify

app = Flask(__name__)

# Токен и URL будут браться из настроек Render (Environment Variables)
BOT_TOKEN = os.environ.get('BOT_TOKEN')
RENDER_EXTERNAL_URL = os.environ.get('RENDER_EXTERNAL_URL')

def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, expires_at INTEGER)''')
    conn.commit()
    conn.close()

def send_telegram(method, data):
    if not BOT_TOKEN:
        print("ОШИБКА: Токен не задан!")
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        requests.post(url, json=data, timeout=5)
    except Exception as e:
        print(f"Error: {e}")

@app.route('/', methods=['POST'])
def telegram_webhook():
    update = request.get_json()
    if not update: 
        return "OK", 200

    # Обработка команды /start
    if "message" in update and "text" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        if update["message"]["text"] == "/start":
            keyboard = {
                "inline_keyboard": [
                    [{"text": "💳 Оплатить 490 ₽", "callback_data": "buy_rub"}],
                    [{"text": "⭐ Оплатить Stars (50 XTR)", "callback_data": "buy_month"}],
                    [{"text": "♾ Купить навсегда (150 ⭐)", "callback_data": "buy_forever"}]
                ]
            }
            welcome_text = (
                "📖 **Добро пожаловать в Lingua Art Reader!**\n\n"
                "Наш сервис помогает читать тексты на английском, испанском и китайском в 5 раз быстрее.\n\n"
                "**Что вас ждет:**\n"
                "✅ Доступ к уникальной читалке (RSVP-метод)\n"
                "✅ Эстетичные конспекты по искусству\n"
                "✅ Бот-репетитор и проверка домашек\n\n"
                "Выберите удобный способ оплаты:"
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
        
        if data == "buy_rub":
            send_telegram("sendMessage", {
                "chat_id": chat_id,
                "text": "⏳ Оплата картой временно недоступна. Пожалуйста, используйте Telegram Stars."
            })
            return "OK", 200
        elif data == "buy_month":
            title, price, payload = "Доступ на 1 месяц", 50, "sub_month"
        elif data == "buy_forever":
            title, price, payload = "Доступ навсегда", 150, "sub_forever"
        else:
            return "OK", 200

        # Отправляем счет (только для Stars)
        send_telegram("sendInvoice", {
            "chat_id": chat_id, 
            "title": title, 
            "description": "Оплата доступа к быстрой читалке",
            "payload": payload, 
            "currency": "XTR",
            "prices": [{"label": title, "amount": price}]
        })

    # Подтверждение готовности к оплате
    if "pre_checkout_query" in update:
        send_telegram("answerPreCheckoutQuery", {"pre_checkout_query_id": update["pre_checkout_query"]["id"], "ok": True})

    # Успешная оплата
    if "message" in update and "successful_payment" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        payload = update["message"]["successful_payment"]["invoice_payload"]
        
        if payload == "sub_month":
            expires_at = int(time.time()) + (30*24*60*60)
        else:
            expires_at = 9999999999
            
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO users (user_id, expires_at) VALUES (?, ?)", (chat_id, expires_at))
        conn.commit()
        conn.close()
        
        send_telegram("sendMessage", {"chat_id": chat_id, "text": "✅ Оплата прошла! Нажми кнопку 'Открыть читалку'."})

    return "OK", 200

@app.route('/check_access', methods=['GET'])
def check_access():
    user_id = request.args.get('user_id')
    if not user_id: 
        return jsonify({"active": False}), 400
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute("SELECT expires_at FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    
    return jsonify({"active": bool(result and result[0] > int(time.time()))})

@app.route('/set_webhook')
def set_webhook():
    if not RENDER_EXTERNAL_URL:
        return "Ошибка: RENDER_EXTERNAL_URL не задан на Render", 500
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook?url={RENDER_EXTERNAL_URL}/"
    res = requests.get(url)
    return f"Webhook setup: {res.text}"

# --- ВСТРОЕННЫЙ БУДИЛЬНИК (САМОПИНГ) ---
def keep_alive():
    while True:
        try:
            # Сервер стучится сам к себе каждые 10 минут, чтобы Render не усыплял его
            if RENDER_EXTERNAL_URL:
                requests.get(f"{RENDER_EXTERNAL_URL}/set_webhook", timeout=10)
        except Exception as e:
            print(f"Keep-alive error: {e}")
        time.sleep(600) # 600 секунд = 10 минут

# Запускаем будильник в фоновом режиме
threading.Thread(target=keep_alive, daemon=True).start()

# Инициализация БД при старте
init_db()
