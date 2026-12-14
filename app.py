import os
import sqlite3
import time
import requests
import threading
from flask import Flask, request, jsonify

app = Flask(__name__)

# Данные бота и Render
BOT_TOKEN = os.environ.get('BOT_TOKEN')
RENDER_EXTERNAL_URL = os.environ.get('RENDER_EXTERNAL_URL')

# ⚠️ ВСТАВЬТЕ СЮДА ВАШИ 3 ССЫЛКИ ИЗ БОТА ЮKASSA
LINK_ONCE = "https://yookassa.ru/my/i/ax-ghl-GESEn/l"
LINK_MONTH = "https://yookassa.ru/my/i/ax-gwE8cqzHO/l"
LINK_FOREVER = "https://yookassa.ru/my/i/ax-g6xcEISm5/l"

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

    # --- ГЛАВНОЕ МЕНЮ (Выбор тарифа) ---
    if "message" in update and "text" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        if update["message"]["text"] == "/start":
            keyboard = {
                "inline_keyboard": [
                    [{"text": "🚀 Попробовать (1 генерация) - 49 ₽", "callback_data": "menu_once"}],
                    [{"text": "📅 Доступ на 1 месяц - 390 ₽", "callback_data": "menu_month"}],
                    [{"text": "♾ Доступ навсегда - 490 ₽", "callback_data": "menu_forever"}]
                ]
            }
            welcome_text = (
                "📖 **Добро пожаловать в Lingua Art Reader!**\n\n"
                "Наш сервис помогает читать тексты на английском, испанском и китайском в 5 раз быстрее.\n\n"
                "**Выберите подходящий тариф:**"
            )
            send_telegram("sendMessage", {
                "chat_id": chat_id, 
                "text": welcome_text, 
                "parse_mode": "Markdown",
                "reply_markup": keyboard
            }) 

    # --- ОБРАБОТКА НАЖАТИЙ ---
    if "callback_query" in update:
        callback_id = update["callback_query"]["id"]
        chat_id = update["callback_query"]["message"]["chat"]["id"]
        data = update["callback_query"]["data"]
        
        send_telegram("answerCallbackQuery", {"callback_query_id": callback_id})
        
        # 1. ВЫБОР ФОРМАТА (Показываем кнопки оплаты)
        if data == "menu_once":
            text = "🚀 **1 генерация текста**\n\nОтличный способ протестировать сервис. Вы получите доступ к одной генерации.\n\n**Выберите способ оплаты:**"
            keyboard = {"inline_keyboard": [
                [{"text": "💳 Оплатить картой / СБП (49 ₽)", "callback_data": "pay_once_rub"}],
                [{"text": "⭐ Оплатить Stars (50 Stars)", "callback_data": "pay_once_stars"}],
                [{"text": "⬅️ Назад", "callback_data": "back_to_menu"}]
            ]}
            send_telegram("editMessageText", {"chat_id": chat_id, "message_id": update["callback_query"]["message"]["message_id"], "text": text, "parse_mode": "Markdown", "reply_markup": keyboard})
            
        elif data == "menu_month":
            text = "📅 **Доступ на 1 месяц**\n\nПолный доступ ко всем функциям читалки на 30 дней.\n\n**Выберите способ оплаты:**"
            keyboard = {"inline_keyboard": [
                [{"text": "💳 Оплатить картой / СБП (390 ₽)", "callback_data": "pay_month_rub"}],
                [{"text": "⭐ Оплатить Stars (399 Stars)", "callback_data": "pay_month_stars"}],
                [{"text": "⬅️ Назад", "callback_data": "back_to_menu"}]
            ]}
            send_telegram("editMessageText", {"chat_id": chat_id, "message_id": update["callback_query"]["message"]["message_id"], "text": text, "parse_mode": "Markdown", "reply_markup": keyboard})

        elif data == "menu_forever":
            text = "♾ **Доступ навсегда**\n\nЛучшая цена! Доступ к сервису без ограничений по времени.\n\n**Выберите способ оплаты:**"
            keyboard = {"inline_keyboard": [
                [{"text": "💳 Оплатить картой / СБП (490 ₽)", "callback_data": "pay_forever_rub"}],
                [{"text": "⭐ Оплатить Stars (499 Stars)", "callback_data": "pay_forever_stars"}],
                [{"text": "⬅️ Назад", "callback_data": "back_to_menu"}]
            ]}
            send_telegram("editMessageText", {"chat_id": chat_id, "message_id": update["callback_query"]["message"]["message_id"], "text": text, "parse_mode": "Markdown", "reply_markup": keyboard})

        # Кнопка "Назад" в главное меню
        elif data == "back_to_menu":
            keyboard = {
                "inline_keyboard": [
                    [{"text": "🚀 Попробовать (1 генерация) - 49 ₽", "callback_data": "menu_once"}],
                    [{"text": "📅 Доступ на 1 месяц - 390 ₽", "callback_data": "menu_month"}],
                    [{"text": "♾ Доступ навсегда - 490 ₽", "callback_data": "menu_forever"}]
                ]
            }
            welcome_text = "📖 **Добро пожаловать в Lingua Art Reader!**\n\n**Выберите подходящий тариф:**"
            send_telegram("editMessageText", {"chat_id": chat_id, "message_id": update["callback_query"]["message"]["message_id"], "text": welcome_text, "parse_mode": "Markdown", "reply_markup": keyboard})

        # 2. ОПЛАТА РУБЛЯМИ (Ссылки ЮKassa)
        elif data in ["pay_once_rub", "pay_month_rub", "pay_forever_rub"]:
            if data == "pay_once_rub":
                pay_url, desc = LINK_ONCE, "1 генерация (49 ₽)"
            elif data == "pay_month_rub":
                pay_url, desc = LINK_MONTH, "Доступ на 1 месяц (390 ₽)"
            else:
                pay_url, desc = LINK_FOREVER, "Доступ навсегда (490 ₽)"
            
            keyboard = {"inline_keyboard": [[{"text": "💳 Перейти к оплате", "url": pay_url}]]}
            send_telegram("sendMessage", {"chat_id": chat_id, "text": f"Вы выбрали: {desc}. Нажмите кнопку ниже:", "reply_markup": keyboard})

        # 3. ОПЛАТА ЗВЕЗДАМИ
        elif data == "pay_once_stars":
            send_telegram("sendInvoice", {"chat_id": chat_id, "title": "1 генерация", "description": "Разовая генерация", "payload": "sub_once", "currency": "XTR", "prices": [{"label": "1 генерация", "amount": 50}]})
        elif data == "pay_month_stars":
            send_telegram("sendInvoice", {"chat_id": chat_id, "title": "Доступ на 1 месяц", "description": "Доступ на 30 дней", "payload": "sub_month", "currency": "XTR", "prices": [{"label": "Месяц", "amount": 399}]})
        elif data == "pay_forever_stars":
            send_telegram("sendInvoice", {"chat_id": chat_id, "title": "Доступ навсегда", "description": "Доступ без ограничений", "payload": "sub_forever", "currency": "XTR", "prices": [{"label": "Навсегда", "amount": 499}]})

    # --- УСПЕШНАЯ ОПЛАТА ЗВЕЗДАМИ ---
    if "message" in update and "successful_payment" in update["message"]:
        chat_id = update["message"]["chat"]["id"]
        payload = update["message"]["successful_payment"]["invoice_payload"]
        
        if payload == "sub_once":
            expires_at = int(time.time()) + 3600
            msg_text = "✅ Оплата прошла! Доступ к 1 генерации открыт (тест на 1 час)."
        elif payload == "sub_month":
            expires_at = int(time.time()) + (30*24*60*60)
            msg_text = "✅ Оплата прошла! Доступ на 1 месяц открыт."
        else:
            expires_at = 9999999999
            msg_text = "✅ Оплата прошла! Доступ навсегда открыт."
            
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO users (user_id, expires_at) VALUES (?, ?)", (chat_id, expires_at))
        conn.commit()
        conn.close()
        
        send_telegram("sendMessage", {"chat_id": chat_id, "text": f"{msg_text} Нажми кнопку 'Открыть читалку'."})
        return "OK", 200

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
