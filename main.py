import sys, time, traceback
def _crash_hook(t, v, tb):
    err = "".join(traceback.format_exception(t, v, tb))
    print(err, flush=True)
    try:
        open("/app/data/crash.txt", "w").write(err)
    except Exception:
        pass
    time.sleep(3600)   # контейнер остаётся живым, терминал заработает
sys.excepthook = _crash_hook

import sys
import subprocess

# Автоматический установщик потерянных библиотек хостинга
try:
    import qrcode
except ImportError:
    print("[СИСТЕМА] Модуль qrcode не найден. Запускаю принудительную установку...")
    try:
        # Скрытно вызываем pip текущего контейнера и ставим нужный пакет
        subprocess.check_call([sys.executable, "-m", "pip", "install", "qrcode[pil]"])
        import qrcode
        print("[СИСТЕМА] Модуль qrcode успешно установлен силами самого бота!")
    except Exception as e:
        print(f"[ОШИБКА СБОРКИ] Не удалось установить модуль через subprocess: {e}")

import asyncio
import logging
import json
import uuid
import time
import urllib.parse
import secrets
import os
import base64
import zlib
import subprocess
import hashlib
import re
import sqlite3  
import datetime
import shutil
import io
import sys
import qrcode


import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice
from aiogram.types import Message
from aiogram.filters import CommandStart
from aiogram.filters import Command, CommandObject
from aiogram.exceptions import TelegramBadRequest
import datetime as dt_module
from datetime import datetime, timedelta
from aiogram import types
from aiogram import BaseMiddleware
from aiogram.types import ErrorEvent
from aiogram.enums.button_style import ButtonStyle
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter


from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import WebAppInfo, InlineKeyboardButton
from aiogram.types import LinkPreviewOptions


from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext

import premium_emoji
import tg_widgets
import trial_block
import ads_tracker
import domain_manager_block
import auto_bypass_block
import static_bypass_block



import logging
import aiohttp

async def log_my_ip():
    """Пишет исходящий IP бота в лог. Вызывать один раз при старте."""
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com"):
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=5)) as r:
                    ip = (await r.text()).strip()
                    logging.info(f"[MY_IP] Исходящий IP бота: {ip}")
                    return ip
        except Exception as e:
            logging.warning(f"[MY_IP] {url} не ответил: {type(e).__name__}")
    logging.error("[MY_IP] Не удалось определить IP")
    return None
    
    

class PromoStates(StatesGroup):
    waiting_for_promo = State()  # Состояние ожидания текста промокода




# --- ПРАВА АДМИНИСТРАТОРА ---
ADMIN_ID = 8759913724  # ОБЯЗАТЕЛЬНО: Замените эти цифры на ваш настоящий Telegram ID

# --- НАСТРОЙКА ПУТИ К БД ДЛЯ ХОСТИНГА AMVERA ---
os.makedirs("/data", exist_ok=True)
DB_PATH = "/app/users.db"



# Конфигурация логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
# --- Настройки (ОБЯЗАТЕЛЬНО ОБНОВИТЕ ТОКЕН И ПАРОЛЬ) ---
API_TOKEN = '8728088789:AAFZSnTY46Z2v2-5hk3Henv5JBSkHXi5avQ'

# ТОКЕН ПЛАТЕЖКИ ЮKASSA
PROVIDER_TOKEN = "390540012:LIVE:96775"

bot = Bot(token=API_TOKEN)
dp = Dispatcher()




# ===== АВТО-РЕМОНТ БАЗЫ ПРИ ЗАПУСКЕ (можно убрать, когда всё стабильно) =====
def _repair_db_once():
    import shutil, time as _t

    def _ok():
        try:
            c = sqlite3.connect(DB_PATH)
            c.execute("SELECT name FROM sqlite_master").fetchall()
            r = c.execute("PRAGMA quick_check").fetchone()
            c.close()
            return bool(r) and r[0] == "ok"
        except Exception as e:
            print(f"[REPAIR] проверка: {e}", flush=True)
            return False


    print(f"[REPAIR] DB_PATH={DB_PATH}, существует={os.path.exists(DB_PATH)}", flush=True)
    if not os.path.exists(DB_PATH) or _ok():
        print("[REPAIR] база в порядке", flush=True)
        return

    stamp = int(_t.time())
    for suf in ("", "-wal", "-shm"):                       # копии перед любыми правками
        if os.path.exists(DB_PATH + suf):
            shutil.copy2(DB_PATH + suf, f"{DB_PATH}{suf}.bak{stamp}")
    print(f"[REPAIR] копии сохранены (*.bak{stamp})", flush=True)

    # Шаг 1: старые хвосты WAL/SHM от другого файла базы
    for suf in ("-wal", "-shm"):
        try: os.remove(DB_PATH + suf)
        except FileNotFoundError: pass
    if _ok():
        print("[REPAIR] помогло удаление старых -wal/-shm", flush=True); return

    # Шаг 2: убрать битую запись о таблице sub_track
    try:
        c = sqlite3.connect(DB_PATH)
        c.execute("PRAGMA writable_schema=ON")
        c.execute("DELETE FROM sqlite_master WHERE tbl_name='sub_track'")
        c.commit(); c.close()
    except Exception as e:
        print(f"[REPAIR] шаг 2: {e}", flush=True)
    if _ok():
        print("[REPAIR] помогло удаление записи sub_track", flush=True); return

    # Шаг 3: пересборка базы в новый файл (копируем всё, что читается)
    new = DB_PATH + ".rebuilt"
    try:
        if os.path.exists(new): os.remove(new)
        src = sqlite3.connect(DB_PATH)
        src.execute("PRAGMA writable_schema=ON")
        dst = sqlite3.connect(new)
        objs = src.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL "
                           "AND name NOT LIKE 'sqlite_%' AND tbl_name != 'sub_track'").fetchall()
        for t, n, tn, sql in [o for o in objs if o[0] == "table"]:
            try:
                dst.execute(sql)
                rows = src.execute(f'SELECT * FROM "{n}"').fetchall()
                if rows:
                    dst.executemany(f'INSERT INTO "{n}" VALUES ({",".join("?" * len(rows[0]))})', rows)
                print(f"[REPAIR] таблица {n}: {len(rows)} строк", flush=True)
            except Exception as e:
                print(f"[REPAIR] таблица {n}: ПРОПУЩЕНА ({e})", flush=True)
        for t, n, tn, sql in [o for o in objs if o[0] != "table"]:
            try: dst.execute(sql)
            except Exception as e: print(f"[REPAIR] {t} {n}: {e}", flush=True)
        dst.commit(); dst.close(); src.close()
        for suf in ("-wal", "-shm"):
            try: os.remove(DB_PATH + suf)
            except FileNotFoundError: pass
        os.replace(new, DB_PATH)
        print("[REPAIR] база пересобрана", flush=True)
    except Exception as e:
        print(f"[REPAIR] НЕ УДАЛОСЬ: {e}", flush=True)

_repair_db_once()






 

# ======================================================================
# 🎬 ВИДЕО ДЛЯ КАЖДОГО ЭКРАНА (хранится в bot_data.json рядом с БД, на Amvera — в /data)
# ======================================================================
DB_FILE = os.path.join(os.path.dirname(DB_PATH), "bot_data.json")
MSG_EFFECT = "5046509860389126442"
_OLD_DEFAULT_MAIN = "BAACAgIAAxkBAAIOpWqgNjSsk8bIJe5cwxpzRMEnoQABbQACN6UAAuJaAAFJOmUXBuvE6gk9BA"

# (ключ, подпись для админа) — порядок = порядок вопросов в /setvideos
VIDEO_SLOTS = [
    ("welcome", "👋 Приветствие (самое длинное, после капчи)"),
    ("main",    "🏠 Главное меню (/start и кнопка «Назад»)"),
    ("connect", "📲 Подключиться (верхняя вставка)"),
    ("cabinet", "👤 Личный кабинет"),
    ("promo",   "🎟 Активация промокода"),
    ("buy",     "💳 Покупка подписки / тарифы"),
    ("info",    "📖 Информация и поддержка"),
]
VIDEO_TITLES = dict(VIDEO_SLOTS)

VIDEOS: dict = {}   # {"main": {"id": "...", "kind": "video"|"animation"}, ...}

def load_videos():
    global VIDEOS
    VIDEOS = {}
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            VIDEOS = dict(data.get("videos", {}))
            if "main" not in VIDEOS and data.get("video_main"):   # миграция со старого формата
                VIDEOS["main"] = {"id": data["video_main"], "kind": "video"}
        except Exception as e:
            logging.error(f"Не удалось прочитать {DB_FILE}: {e}")
    if "main" not in VIDEOS:
        VIDEOS["main"] = {"id": _OLD_DEFAULT_MAIN, "kind": "video"}

def save_videos():
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump({"videos": VIDEOS}, f, ensure_ascii=False, indent=2)

def set_video(key: str, file_id: str, kind: str = "video"):
    VIDEOS[key] = {"id": file_id, "kind": kind}
    save_videos()

def get_video(key: str):
    """Видео экрана; если для него ещё не загружено — берём видео главного меню."""
    return VIDEOS.get(key) or VIDEOS.get("main")

load_videos()

from aiogram.types import InputMediaVideo, InputMediaAnimation

async def send_screen(chat_id: int, key: str, text: str, kb=None, effect: bool = False):
    """Отправляет НОВОЕ сообщение с видео экрана key (или просто текст, если видео не отправилось)."""
    v = get_video(key)
    extra = {"message_effect_id": MSG_EFFECT} if effect else {}
    if v:
        try:
            if v["kind"] == "animation":
                await bot.send_animation(chat_id, v["id"], caption=text, reply_markup=kb, parse_mode="HTML", **extra)
            else:
                await bot.send_video(chat_id, v["id"], caption=text, reply_markup=kb, parse_mode="HTML", **extra)
            return
        except Exception as e:
            logging.error(f"Ошибка отправки видео '{key}': {e}")
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode="HTML", **extra)

async def show_screen(callback: types.CallbackQuery, key: str, text: str, kb=None):
    """Показывает экран: меняет видео+подпись в том же сообщении, иначе удаляет старое и шлёт новое."""
    msg = callback.message
    v = get_video(key)
    if v and (msg.video or msg.animation):
        media_cls = InputMediaAnimation if v["kind"] == "animation" else InputMediaVideo
        try:
            await msg.edit_media(media=media_cls(media=v["id"], caption=text, parse_mode="HTML"), reply_markup=kb)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e).lower():
                return
            logging.warning(f"edit_media '{key}' не удался, шлю заново: {e}")
        except Exception as e:
            logging.warning(f"edit_media '{key}' ошибка: {e}")
    try:
        await msg.delete()
    except Exception:
        pass
    await send_screen(msg.chat.id, key, text, kb)


# ---------- Команда /setvideos: бот по очереди просит видео на каждую кнопку ----------
class VideoSetup(StatesGroup):
    waiting = State()

def _slot_prompt(i: int) -> str:
    key, title = VIDEO_SLOTS[i]
    return (f"🎬 <b>Видео {i + 1} из {len(VIDEO_SLOTS)}</b>\n{title}\n\n"
            "Пришли видео (как видео, не файлом).\n"
            "/skip — оставить как есть, /cancel_videos — выйти.")

async def _next_slot(message: types.Message, state: FSMContext, idx: int):
    if idx >= len(VIDEO_SLOTS):
        await state.clear()
        await message.answer("✅ <b>Готово!</b> Все видео сохранены. Проверь: /videos", parse_mode="HTML")
        return
    await state.update_data(idx=idx)
    await message.answer(_slot_prompt(idx), parse_mode="HTML")

@dp.message(Command("setvideos"))
async def cmd_setvideos(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.set_state(VideoSetup.waiting)
    await message.answer("Начинаем загрузку видео для экранов. Присылай по одному — после каждого я спрошу следующее.")
    await _next_slot(message, state, 0)

@dp.message(Command("videos"))
async def cmd_videos(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    lines = [f"{'✅' if k in VIDEOS else '❌'} {t}" for k, t in VIDEO_SLOTS]
    await message.answer("<b>Видео экранов:</b>\n" + "\n".join(lines) + "\n\n/setvideos — загрузить заново", parse_mode="HTML")

@dp.message(VideoSetup.waiting, Command("cancel_videos"))
async def cmd_cancel_videos(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Загрузка видео отменена.")

@dp.message(VideoSetup.waiting, Command("skip"))
async def cmd_skip_video(message: types.Message, state: FSMContext):
    idx = (await state.get_data()).get("idx", 0)
    await _next_slot(message, state, idx + 1)

@dp.message(VideoSetup.waiting, F.video | F.animation)
async def receive_slot_video(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    idx = (await state.get_data()).get("idx", 0)
    key = VIDEO_SLOTS[idx][0]
    if message.video:
        set_video(key, message.video.file_id, "video")
    else:
        set_video(key, message.animation.file_id, "animation")
    await message.answer(f"✅ Сохранено: {VIDEO_TITLES[key]}")
    await _next_slot(message, state, idx + 1)

@dp.message(VideoSetup.waiting)
async def video_setup_wrong_input(message: types.Message):
    await message.answer("Жду видео (отправь именно как видео, не файлом). /skip — пропустить, /cancel_videos — выйти.")

# Видео вне режима /setvideos — просто подсказка (раньше оно молча заменяло видео главного меню)
@dp.message(F.video | F.animation)
async def video_outside_setup(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.reply("Чтобы обновить видео экранов, используй /setvideos — я буду спрашивать по одному.")


# 2. ПЕРЕХВАТЧИК ОШИБОК (Срабатывает, если Telegram не смог отправить старое видео)
@dp.errors()
async def video_error_handler(event: ErrorEvent):
    exception = event.exception
    
    # Ловим ошибку, если Telegram ругается на невалидное видео/ID
    if isinstance(exception, TelegramBadRequest):
        err_msg = str(exception).lower()
        if "video" in err_msg or "file id" in err_msg or "wrong" in err_msg or "failed to get" in err_msg:
            
            # А. Моментально отправляем уведомление тебе в ЛС
            try:
                await event.bot.send_message(
                    chat_id=ADMIN_ID,
                    text="⚠️ <b>Внимание! Видео устарело или удалено!</b>\n\n"
                         "Пользователь нажал кнопку или ввел /start, но видео не отправилось.\n"
                         "Отправь /setvideos и пришли видео заново — я обновлю ID.",
                    parse_mode="HTML"
                )
            except Exception as admin_err:
                print(f"Не удалось отправить алерт админу: {admin_err}")
            
            # Б. Спасаем пользователя (отправляем ему меню текстом, чтобы бот не завис)
            chat_id = None
            if event.update.message:
                chat_id = event.update.message.chat.id
            elif event.update.callback_query:
                chat_id = event.update.callback_query.message.chat.id

            if chat_id:
                # Символ &#8203; делает ссылку невидимой в тексте, но Telegram всё равно рисует кнопку превью!
                text1 = (
                    "<a href='https://sn-go.ru/Instruktion'>&#8203;</a>"
                    "<b>👋 Привет, добро пожаловать в наш VPN-сервис</b>\n\n"
                    "<blockquote>"
                    "🖥️ Доступны <b>Белые Списки</b> и серверы разных стран для стабильного обхода блокировок."
                    "</blockquote>\n\n"
                    "📖 <b>Выберите действие ниже:</b>"
                )
                try:
                    await event.bot.send_message(
                        chat_id=chat_id,
                        text=text1,
                        reply_markup=main_kb(),
                        parse_mode="HTML",
                        link_preview_options=LinkPreviewOptions(
                            is_disabled=False,
                            url="https://sn-go.ru/Instruktion",
                            prefer_small_media=True,  # Делает плашку компактной, без огромной картинки
                            show_above_text=False     # False — кнопка внизу текста, True — над текстом
                        )
                    )
                except Exception as user_err:
                    print(f"Не удалось отправить текстовую панель пользователю: {user_err}")
            
            return True
            
    return False  # Все остальные ошибки (например, синтаксические) не трогаем, пусть летят в консоль
















#-----------Работа с базой данных----------------


# Путь к вашей базе данных (определен в вашем проекте)
# DB_PATH = "users.db"

def log_system_routing():
    """Выводит в логи информацию о путях БД при старте бота"""
    absolute_db_path = os.path.abspath(DB_PATH)
    logging.info("=" * 70)
    logging.info(f"⚙️  БАЗА ДАННЫХ УСПЕШНО ИНИЦИАЛИЗИРОВАНА ПО АДРЕСУ -> {absolute_db_path}")
    logging.info("=" * 70)

def init_db():
    logging.info(f"Диспетчер: Инициализация базы данных: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()

    cursor.execute('PRAGMA journal_mode=WAL;')
    cursor.execute('PRAGMA synchronous=NORMAL;')

    # 1. Ваша существующая таблица пользователей (Добавлено поле is_bot в конец)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            vpn_config TEXT,
            github_raw_url TEXT,
            expiry_time INTEGER DEFAULT 0,
            role TEXT DEFAULT 'user',
            actions_gift INTEGER DEFAULT 0,
            actions_gen INTEGER DEFAULT 0,
            saved_os TEXT DEFAULT NULL,
            saved_app TEXT DEFAULT NULL,
            device_limit INTEGER DEFAULT 5,
            active_devices_count INTEGER DEFAULT 0,
            is_bot INTEGER DEFAULT 0  -- 13-е поле: 0 = человек, 1 = бот
        )
    ''')

    # 2. Обновленная таблица промокодов
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promocodes (
            code TEXT PRIMARY KEY,
            days INTEGER NOT NULL,
            max_uses INTEGER DEFAULT 1,
            current_uses INTEGER DEFAULT 0
        )
    ''')
    
    # ТЕХНИЧЕСКИЙ ХАК ДЛЯ ПРОМОКОДОВ
    # Кто и когда создал промокод (для статистики в мини-приложении)
    for col in ("created_by INTEGER", "created_at INTEGER"):
        try:
            cursor.execute(f"ALTER TABLE promocodes ADD COLUMN {col};")
        except sqlite3.OperationalError:
            pass


    # ТЕХНИЧЕСКИЙ ХАК ДЛЯ ТАБЛИЦЫ USERS (добавление старых колонок)
    try: cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user';")
    except sqlite3.OperationalError: pass 

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN actions_gift INTEGER DEFAULT 0;")
        cursor.execute("ALTER TABLE users ADD COLUMN actions_gen INTEGER DEFAULT 0;")
    except sqlite3.OperationalError: pass 

    # 3. Таблица для логирования активаций
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promocode_activations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            activated_at TEXT DEFAULT NULL,
            UNIQUE(code, user_id)
        )
    ''')

    # 4. Таблица для учета реферальных связей
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS referral_connections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inviter_id INTEGER NOT NULL,
            referral_id INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(referral_id)
        )
    ''')

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN saved_os TEXT DEFAULT NULL;")
        cursor.execute("ALTER TABLE users ADD COLUMN saved_app TEXT DEFAULT NULL;")
        logging.info("Диспетчер: Колонки saved_os и saved_app успешно проверены/добавлены.")
    except sqlite3.OperationalError: pass

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN device_limit INTEGER DEFAULT 5;")
        cursor.execute("ALTER TABLE users ADD COLUMN active_devices_count INTEGER DEFAULT 0;")
        logging.info("Диспетчер: Колонки device_limit и active_devices_count успешно проверены/добавлены.")
    except sqlite3.OperationalError: pass

    # 🔥 🔥 🔥 НОВЫЙ ТЕХНИЧЕСКИЙ ХАК ДЛЯ АВТО-МИГРАЦИИ КОЛОНКИ IS_BOT НА AMVERA
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN is_bot INTEGER DEFAULT 0;")
        logging.info("Диспетчер: Колонка is_bot успешно проверена/добавлена в существующую БД.")
    except sqlite3.OperationalError:
        pass # Если колонка уже создана, SQLite её пропустит

    # 5. Таблица для конкретных сессий устройств
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_devices (
            user_id INTEGER,
            ip TEXT,
            device_os TEXT,
            vpn_app TEXT,
            last_seen INTEGER,
            UNIQUE(user_id, ip)
        )
    ''')
    
    conn.commit()
    conn.close()
    log_system_routing()


def add_or_update_user(user_id, username, vpn_config=None, github_raw_url=None, expiry_time=None, role=None, 
                       saved_os=None, saved_app=None, device_limit=None, active_devices_count=None, is_bot=None):
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT user_id, username, vpn_config, github_raw_url, expiry_time, 
               role, actions_gift, actions_gen, saved_os, saved_app,
               device_limit, active_devices_count, is_bot
        FROM users WHERE user_id = ?
    ''', (user_id,))
    row = cursor.fetchone()

    clean_expiry = int(expiry_time) if expiry_time is not None else None

    if not row:
        cursor.execute('''
            INSERT INTO users (
                user_id, username, vpn_config, github_raw_url, expiry_time, 
                role, actions_gift, actions_gen, saved_os, saved_app, 
                device_limit, active_devices_count, is_bot
            ) 
            VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?)
        ''', (
                user_id, username, vpn_config, github_raw_url,
                clean_expiry if clean_expiry is not None else 0,
                role if role is not None else 'user',
                saved_os, saved_app,
                device_limit if device_limit is not None else 5,
                active_devices_count if active_devices_count is not None else 0,
                is_bot if is_bot is not None else 0
            )
        )
    else:
        new_config = vpn_config if vpn_config is not None else row[2]
        new_github = github_raw_url if github_raw_url is not None else row[3]
        new_expiry = clean_expiry if clean_expiry is not None else row[4]
        new_role = role if role is not None else row[5]
        new_os = saved_os if saved_os is not None else row[8]
        new_app = saved_app if saved_app is not None else row[9]
        new_limit = device_limit if device_limit is not None else row[10]
        new_active = active_devices_count if active_devices_count is not None else row[11]
        new_is_bot = is_bot if is_bot is not None else row[12]

        try:
            new_expiry = int(new_expiry)
        except (ValueError, TypeError):
            new_expiry = 0

        cursor.execute('''
            UPDATE users SET 
                username = ?, vpn_config = ?, github_raw_url = ?, expiry_time = ?, role = ?,
                saved_os = ?, saved_app = ?, device_limit = ?, active_devices_count = ?, is_bot = ?
            WHERE user_id = ?
        ''', (username, new_config, new_github, new_expiry, new_role, new_os, new_app, new_limit, new_active, new_is_bot, user_id))
        
    conn.commit()
    conn.close()

    # обновить Mini App сразу (без ожидания фонового цикла)
    try:
        asyncio.get_running_loop().create_task(sync_user_to_miniapp(user_id, force=False))
    except RuntimeError:
        pass







def get_user_from_db(user_id):
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # Строго соблюдаем структуру выдачи кортежа (tuple):
    # [0]  = user_id
    # [1]  = username
    # [2]  = vpn_config
    # [3]  = github_raw_url
    # [4]  = expiry_time
    # [5]  = role
    # [6]  = actions_gift
    # [7]  = actions_gen
    # [8]  = saved_os
    # [9]  = saved_app
    # [10] = device_limit         <- Новое поле: разрешенный лимит устройств
    # [11] = active_devices_count   
    # [12] = is_bot проверка на бота
    cursor.execute('''
        SELECT user_id, username, vpn_config, github_raw_url, expiry_time, 
               role, actions_gift, actions_gen, saved_os, saved_app,
               device_limit, active_devices_count, is_bot
        FROM users WHERE user_id = ?
    ''', (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row




def set_user_role(user_id, new_role):
    """Вспомогательная функция смены роли в БД, не задевающая остальные данные"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET role = ? WHERE user_id = ?', (new_role, user_id))
    conn.commit()
    conn.close()


def log_subscription_routing(user_id, username, sub_id, sub_url):
    """Логирует направление базы данных и сформированную ссылку"""
    absolute_db_path = os.path.abspath(DB_PATH)
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    logging.info("-" * 80)
    logging.info(f"[{timestamp}] [МАРШРУТИЗАЦИЯ] Запрос подписки от @{username} (ID: {user_id})")
    logging.info(f"[{timestamp}] [БАЗА ДАННЫХ] Данные записаны в файл -> {absolute_db_path}")
    logging.info(f"[{timestamp}] [ТОКЕН] Сайт index.php заберет данные по токену: {sub_id}")
    logging.info(f"[{timestamp}] [ГОТОВАЯ ССЫЛКА] Ссылка для клиента -> {sub_url}")
    logging.info("-" * 80)






def generate_new_promocode(days: int, custom_code: str = None, max_uses: int = 1, created_by: int = None) -> str:
    """Генерирует промокод. max_uses=1 (для одного), max_uses=0 (многоразовый)"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()

    if not custom_code:
        random_part = secrets.token_hex(4).upper()
        code = f"SONATA-{random_part}"
    else:
        code = custom_code.strip().upper()

    try:
        cursor.execute(
            'INSERT INTO promocodes (code, days, max_uses, current_uses, created_by, created_at) '
            'VALUES (?, ?, ?, 0, ?, ?)',
            (code, days, max_uses, created_by, int(time.time()))
        )
        conn.commit()
        return code
    except sqlite3.IntegrityError:
        return "EXISTS"
    finally:
        conn.close()




def activate_promo_in_db(code: str, user_id: int) -> str | int:
    """
    Проверяет промокод с учетом лимитов использования.
    Защищает от повторного ввода одним и тем же пользователем.
    """
    code = code.strip().upper()
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # 1. Ищем сам промокод
    cursor.execute('SELECT days, max_uses, current_uses FROM promocodes WHERE code = ?', (code,))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return "NOT_FOUND"
        
    days, max_uses, current_uses = row
    
    # 2. Проверяем, не активировал ли ЭТОТ пользователь ЭТОТ промокод ранее
    cursor.execute('SELECT 1 FROM promocode_activations WHERE code = ? AND user_id = ?', (code, user_id))
    already_activated_by_me = cursor.fetchone()
    if already_activated_by_me:
        conn.close()
        return "YOU_ALREADY_USED" # Личная ошибка: вы этот код уже вводили

    # 3. Проверяем глобальный лимит использований (только если max_uses > 0, то есть код не бесконечный)
    if max_uses > 0 and current_uses >= max_uses:
        conn.close()
        return "ALREADY_USED" # Код исчерпал лимиты полностью

    now_str = dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    try:
        # Логируем, что этот юзер ввел этот код
        cursor.execute(
            'INSERT INTO promocode_activations (code, user_id, activated_at) VALUES (?, ?, ?)',
            (code, user_id, now_str)
        )
        # Увеличиваем счетчик использований промокода на +1
        cursor.execute(
            'UPDATE promocodes SET current_uses = current_uses + 1 WHERE code = ?',
            (code,)
        )
        conn.commit()
        return days
    except sqlite3.IntegrityError:
        return "YOU_ALREADY_USED"
    finally:
        conn.close()


def delete_promocode_from_db(code: str) -> bool:
    """Полностью удаляет промокод из базы данных. Возвращает True, если код существовал и удален."""
    code = code.strip().upper()
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # Сначала проверяем, есть ли такой код
    cursor.execute('SELECT 1 FROM promocodes WHERE code = ?', (code,))
    exists = cursor.fetchone()
    
    if not exists:
        conn.close()
        return False
        
    # Удаляем промокод
    cursor.execute('DELETE FROM promocodes WHERE code = ?', (code,))
    conn.commit()
    conn.close()
    return True





def add_referral_connection(inviter_id: int, referral_id: int):
    """Фиксирует приглашение в базе данных"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    try:
        cursor.execute(
            'INSERT INTO referral_connections (inviter_id, referral_id) VALUES (?, ?)',
            (inviter_id, referral_id)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        pass # Защита от дублей, если связь уже записана
    finally:
        conn.close()


def reward_referrer_in_db(inviter_id: int) -> int or None:
    """
    Находит инвайтера в SQLite базе данных, прибавляет к его 
    подписке 7 дней и сохраняет изменения.
    Возвращает новый expiry_seconds в случае успеха, иначе None.
    """
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    new_expiry = None
    try:
        # 1. Получаем текущее время окончания подписки из таблицы пользователей (предполагаем таблицу users)
        cursor.execute('SELECT expiry_time FROM users WHERE user_id = ?', (inviter_id,))
        row = cursor.fetchone()
        
        current_expiry = 0
        if row and row[0] is not None:
            try:
                current_expiry = int(row[0])
            except (ValueError, TypeError):
                current_expiry = 0
                
        current_time = int(time.time())
        # Если подписка уже кончилась — считаем от сейчас, если активна — накидываем сверху
        base_time = current_expiry if current_expiry > current_time else current_time
        new_expiry = base_time + 604800 # +7 дней в секундах
        
        # 2. Обновляем значение expiry_time для инвайтера в базе данных
        cursor.execute(
            'UPDATE users SET expiry_time = ? WHERE user_id = ?',
            (new_expiry, inviter_id)
        )
        conn.commit()
        
    except Exception as e:
        logging.error(f"Ошибка при начислении реферальных дней в SQLite для {inviter_id}: {e}")
        new_expiry = None
    finally:
        conn.close()
        
    return new_expiry







def get_monthly_top_inviters(limit: int = 10):
    """Возвращает ТОП пользователей по приглашениям за последние 30 дней"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # Считаем приглашения за последние 30 дней, склеиваем с таблицей users для получения красивого username
    cursor.execute('''
        SELECT 
            r.inviter_id, 
            u.username, 
            COUNT(r.referral_id) as invite_count
        FROM referral_connections r
        LEFT JOIN users u ON r.inviter_id = u.user_id
        WHERE r.created_at >= datetime('now', '-30 days', 'localtime')
        GROUP BY r.inviter_id
        ORDER BY invite_count DESC
        LIMIT ?
    ''', (limit,))
    
    top_list = cursor.fetchall()
    conn.close()
    return top_list # Возвращает список кортежей: [(inviter_id, username, count), ...]



def get_user_invite_count(user_id: int) -> int:
    """Возвращает общее количество приглашенных пользователем людей за все время"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM referral_connections WHERE inviter_id = ?', (user_id,))
    count = cursor.fetchone()[0] 
    conn.close()
    return count


def save_user_device_prefs(user_id, os_name, app_name):
    """Быстрое сохранение только ОС и приложения без изменения остальных полей"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET saved_os = ?, saved_app = ? WHERE user_id = ?', (os_name, app_name, user_id))
    conn.commit()
    conn.close()

def clear_user_device_prefs(user_id):
    """Сброс настроек устройства (запись NULL в базу)"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET saved_os = NULL, saved_app = NULL WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()






import sqlite3
import os
import datetime

# Функция автоматического создания новой таблицы для промоакций
def init_promo_table():
    """Создает таблицу для хранения состояния акций, если её еще нет"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promo_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            promo_name TEXT NOT NULL,
            end_time TEXT NOT NULL,
            is_active INTEGER DEFAULT 1
        )
    ''')
    conn.commit()
    conn.close()

# Сразу вызываем инициализацию, чтобы таблица создалась при запуске бота
init_promo_table()


def get_all_users_ids():
    """Выгружает ID абсолютно всех зарегистрированных пользователей для рассылки"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users')
    rows = cursor.fetchall()
    conn.close()
    # Превращаем список кортежей [(123,), (456,)] в обычный список [123, 456]
    return [row[0] for row in rows]


def set_promo_discount(hours=24):
    """Записывает в БД время окончания акции (текущее время + hours)"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # Сначала деактивируем старые акции, чтобы не было путаницы
    cursor.execute('UPDATE promo_actions SET is_active = 0')
    
    # Считаем время окончания и переводим в строку ISO-формата
    end_dt = datetime.datetime.now() + datetime.timedelta(hours=hours)
    end_time_str = end_dt.isoformat()
    
    cursor.execute('''
        INSERT INTO promo_actions (promo_name, end_time, is_active)
        VALUES (?, ?, 1)
    ''', ("discount_30", end_time_str))
    
    conn.commit()
    conn.close()


def check_promo_active_db() -> bool:
    """Проверяет в БД, действует ли сейчас скидка"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT end_time FROM promo_actions 
        WHERE promo_name = 'discount_30' AND is_active = 1
        ORDER BY id DESC LIMIT 1
    ''')
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return False
        
    try:
        # Парсим время окончания из строки назад в объект datetime
        end_time = datetime.datetime.fromisoformat(row[0])
        if datetime.datetime.now() < end_time:
            return True
    except Exception as e:
        logging.error(f"Ошибка при проверке промокода из БД: {e}")
        
    return False





def get_id_by_username(username: str):
    """Ищет user_id в базе данных по юзернейму (без учета знака @)"""
    clean_username = username.lstrip('@')
    
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    
    # Ищем пользователя, игнорируя регистр букв (NOCASE)
    cursor.execute('''
        SELECT user_id, expiry_time, role 
        FROM users 
        WHERE username = ? COLLATE NOCASE
    ''', (clean_username,))
    
    row = cursor.fetchone()
    conn.close()
    return row






def init_partner_db():
    """Инициализация таблиц партнерской программы"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # 1. Таблица связей (кто кого пригласил)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS partner_refs (
            user_id INTEGER PRIMARY KEY,           -- ID пришедшего покупателя
            partner_id INTEGER,                     -- ID партнера 1-го уровня (28%)
            sub_partner_id INTEGER,                 -- ID партнера 2-го уровня (9%)
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        
        # 2. Таблица статистики и балансов партнеров (работает в фоне)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS partner_stats (
            partner_id INTEGER PRIMARY KEY,
            balance_rub REAL DEFAULT 0.0,           -- Текущий фоновый баланс в рублях
            total_earned REAL DEFAULT 0.0,          -- Сколько всего заработал за всё время
            referrals_count INTEGER DEFAULT 0,      -- Сколько лично пригласил пользователей
            sub_partners_count INTEGER DEFAULT 0,   -- Сколько субпартнеров пригласил
            quest_claimed INTEGER DEFAULT 0         -- 0 - квест на 10 человек не выполнен, 1 - выполнен и награда выдана
        );
        """)

        # 3. 🔥 НОВАЯ ЧАСТЬ: Таблица контроля заявок на вывод средств
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS partner_withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            partner_id INTEGER,
            amount REAL,
            method TEXT,                            -- 'card' или 'cryptobot'
            credentials TEXT,                       -- Номер карты или юзернейм/кошелек
            status TEXT DEFAULT 'pending',          -- 'pending', 'paid', 'rejected'
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        
        conn.commit()
        conn.close()
    except Exception as e:
        logging.error(f"Ошибка инициализации БД партнерки: {e}")

# Запускаем создание таблиц при импорте модуля
init_partner_db()

def get_partners_for_user(user_id: int):
    """Возвращает (partner_id, sub_partner_id) для конкретного пользователя или None"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT partner_id, sub_partner_id FROM partner_refs WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        conn.close()
        return result if result else (None, None)
    except Exception as e:
        logging.error(f"Ошибка получения партнеров для {user_id}: {e}")
        return None, None

def get_partner_profile(partner_id: int):
    """Возвращает статистику партнера. Если записи нет — создает дефолтную."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT balance_rub, total_earned, referrals_count, quest_claimed FROM partner_stats WHERE partner_id = ?", (partner_id,))
        row = cursor.fetchone()
        
        if not row:
            cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_id,))
            conn.commit()
            cursor.execute("SELECT balance_rub, total_earned, referrals_count, quest_claimed FROM partner_stats WHERE partner_id = ?", (partner_id,))
            row = cursor.fetchone()
            
        conn.close()
        return row # (balance_rub, total_earned, referrals_count, quest_claimed)
    except Exception as e:
        logging.error(f"Ошибка получения профиля партнера {partner_id}: {e}")
        return 0.0, 0.0, 0, 0

async def add_partner_balance(partner_id: int, amount_coins: float, level: int, from_user_id: int, bot):
    """Фоновое начисление баланса партнерам и отправка логов/уведомлений"""
    amount_in_rub = amount_coins / 100
    percent = 28 if level == 1 else 9
    bonus_rub = round(amount_in_rub * (percent / 100), 2)
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Гарантируем наличие строчки в статистике
        cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_id,))
        # Начисляем рубли на баланс
        cursor.execute("""
            UPDATE partner_stats 
            SET balance_rub = balance_rub + ?, total_earned = total_earned + ? 
            WHERE partner_id = ?
        """, (bonus_rub, bonus_rub, partner_id))
        
        conn.commit()
        conn.close()
        
        logging.info(f"💰 [ПАРТНЕРКА ФОН] Партнеру {partner_id} ({level}-й ур.) начислено +{bonus_rub} руб. за платеж юзера {from_user_id}")
        
        # ТЕСТИРОВАНИЕ: Отправляем уведомление, если партнер — Владелец (ADMIN_ID)
        if partner_id == ADMIN_ID:
            try:
                await bot.send_message(
                    ADMIN_ID,
                    f"🧪 <b>[ТЕСТ ПАРТНЕРКИ] Начисление!</b>\n"
                    f"👤 Покупатель: <code>{from_user_id}</code>\n"
                    f"📊 Уровень начисления: <b>{level}-й</b> ({percent}%)\n"
                    f"💵 Сумма платежа: <code>{amount_in_rub} руб.</code>\n"
                    f"🎉 Фоновый баланс увеличен на: <b>+{bonus_rub} руб.</b>"
                )
            except Exception:
                pass
    except Exception as e:
        logging.error(f"Ошибка фонового обновления баланса партнера {partner_id}: {e}")

# =========================================================================
# 🔥 НОВЫЕ ФУНКЦИИ ДЛЯ УПРАВЛЕНИЯ ВЫВОДОМ СРЕДСТВ
# =========================================================================

def create_withdrawal_request(partner_id: int, amount: float, method: str, credentials: str):
    """Создает заявку на вывод средств в таблице логов"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO partner_withdrawals (partner_id, amount, method, credentials) VALUES (?, ?, ?, ?)",
            (partner_id, amount, method, credentials)
        )
        req_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return req_id
    except Exception as e:
        logging.error(f"Ошибка создания заявки на вывод для {partner_id}: {e}")
        return None

def confirm_withdrawal_db(req_id: int):
    """Списывает доступный баланс у партнера и переводит статус заявки в 'paid'"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Получаем данные текущей заявки
        cursor.execute("SELECT partner_id, amount, status FROM partner_withdrawals WHERE id = ?", (req_id,))
        row = cursor.fetchone()
        
        if row and row[2] == 'pending':
            partner_id, amount = row[0], row[1]
            
            # Списываем деньги только с текущего баланса (balance_rub), total_earned не трогаем для статистики
            cursor.execute("UPDATE partner_stats SET balance_rub = balance_rub - ? WHERE partner_id = ?", (amount, partner_id))
            cursor.execute("UPDATE partner_withdrawals SET status = 'paid' WHERE id = ?", (req_id,))
            
            conn.commit()
            conn.close()
            return partner_id, amount
        
        conn.close()
        return None
    except Exception as e:
        logging.error(f"Ошибка подтверждения выплаты в БД по заявке №{req_id}: {e}")
        return None





#-------статус бд ------------------
  


# Переменные DP, ADMIN_ID, DB_PATH должны быть объявлены выше в вашем коде

@dp.message(Command("status_db"))
async def cmd_admin_stats(message: types.Message):
    # Строгая проверка на права администратора
    if message.from_user.id != ADMIN_ID:
        return

    status_msg = await message.answer("🔄 <b>Собираю аналитику и проверяю базу данных...</b>", parse_mode="HTML")

    try:
        current_unix_time = int(time.time())
        
        # Подключаемся к SQLite
        conn = sqlite3.connect(DB_PATH, timeout=30.0)
        cursor = conn.cursor()

        # ==========================================
        # 1. СТАТИСТИКА ПО ПОЛЬЗОВАТЕЛЯМ И УСТРОЙСТВАМ
        # ==========================================
        # Всего пользователей
        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]

        # Действующие VPN-подписки (expiry_time > текущего времени)
        cursor.execute("SELECT COUNT(*) FROM users WHERE expiry_time > ?", (current_unix_time,))
        active_keys = cursor.fetchone()[0]

        # Группировка по операционным системам (saved_os)
        cursor.execute("""
            SELECT saved_os, COUNT(*) 
            FROM users 
            WHERE saved_os IS NOT NULL AND saved_os != 'NULL' AND saved_os != '' 
            GROUP BY saved_os
        """)
        os_stats = cursor.fetchall()
        
        # Группировка по приложениям импорта (saved_app)
        cursor.execute("""
            SELECT saved_app, COUNT(*) 
            FROM users 
            WHERE saved_app IS NOT NULL AND saved_app != 'NULL' AND saved_app != '' 
            GROUP BY saved_app
        """)
        app_stats = cursor.fetchall()

        # ==========================================
        # 2. АНАЛИТИКА ДОСТУПНЫХ ПРОМОКОДОВ
        # ==========================================
        # Выгружаем промокоды, которые еще можно активировать
        cursor.execute("""
            SELECT code, days, max_uses, current_uses 
            FROM promocodes 
            WHERE max_uses = 0 OR current_uses < max_uses
        """)
        available_promos = cursor.fetchall()
        
        conn.close()

        # ==========================================
        # 3. ТЕХНИЧЕСКИЙ СТАТУС ФАЙЛА БД
        # ==========================================
        db_size_mb = 0.0
        if os.path.exists(DB_PATH):
            db_size_mb = os.path.getsize(DB_PATH) / (1024 * 1024)

        # ==========================================
        # 4. ФОРМИРОВАНИЕ ОТЧЕТА И ВЫВОД
        # ==========================================
        report = []
        report.append("📊 <b>ГЛУБОКАЯ АНАЛИТИКА ВПН-СЕРВИСА</b>\n")
        
        # Блок пользователей
        report.append("👥 <b>Пользователи и подписки:</b>")
        report.append(f"• Всего в базе: <code>{total_users}</code> строк")
        report.append(f"• Активных подписок: <code>{active_keys}</code> шт. 🔥")
        
        # Блок операционных систем
        if os_stats:
            report.append("\n📱 <b>Устройства клиентов (OS):</b>")
            for os_name, count in os_stats:
                report.append(f"• {os_name}: <code>{count}</code> польз.")
        
        # Блок приложений
        if app_stats:
            report.append("\n⚙️ <b>Используемые приложения:</b>")
            for app_name, count in app_stats:
                report.append(f"• {app_name}: <code>{count}</code> шт.")

        # Блок промокодов
        report.append("\n🎟 <b>Доступные промокоды:</b>")
        if available_promos:
            for code, days, max_uses, current_uses in available_promos:
                limit_text = "Безлимит" if max_uses == 0 else f"{current_uses}/{max_uses}"
                report.append(f"• <code>{code}</code> | Дней: <b>{days}</b> | Использовано: <code>{limit_text}</code>")
        else:
            report.append("• <i>Нет доступных к активации промокодов</i>")
        
        # Технический блок
        report.append("\n💾 <b>Техническое состояние:</b>")
        report.append(f"• Размер файла БД на Amvera: <code>{db_size_mb:.2f} MB</code>")

        # Отправляем итоговый красивый отчет администратору
        await status_msg.edit_text("\n".join(report), parse_mode="HTML")

    except Exception as e:
        # Логирование критических ошибок миграции/сбора
        logging.error(f"Критическая ошибка статистики: {e}", exc_info=True)
        await status_msg.edit_text(f"❌ <b>Ошибка сбора данных:</b>\n<code>{e}</code>", parse_mode="HTML")








def optimize_database_speed():
    """
    Качественно ускоряет работу SQLite без изменения структуры таблиц.
    Переводит БД в WAL-режим, кэширует данные в ОЗУ и убирает зависания.
    """
    try:
        import sqlite3
        import logging
        
        # Подключаемся с увеличенным таймаутом, чтобы пробиться через любые блокировки
        conn = sqlite3.connect(DB_PATH, timeout=60.0)
        cursor = conn.cursor()
        
        # 1. Включаем WAL (Write-Ahead Logging) — чтение больше не блокируется записью!
        cursor.execute("PRAGMA journal_mode=WAL;")
        
        # 2. Ускоряем транзакции (снижаем нагрузку на диск сервера)
        cursor.execute("PRAGMA synchronous=NORMAL;")
        
        # 3. Переносим временные таблицы и индексы в оперативную память
        cursor.execute("PRAGMA temp_store=MEMORY;")
        
        # 4. Выделяем ~40 МБ оперативной памяти под кэш базы данных
        cursor.execute("PRAGMA cache_size=-10000;")
        
        conn.commit()
        conn.close()
        logging.info("🚀 [БАЗА ДАННЫХ] Режим максимальной скорости успешно активирован!")
    except Exception as e:
        import logging
        logging.error(f"❌ [БАЗА ДАННЫХ] Не удалось оптимизировать скорость: {e}")

# 🔥 АВТОЗАПУСК: Эта строчка сама запустит оптимизацию при включении бота.
# Вам больше НЕ нужно вызывать её в main.py или где-либо еще!
optimize_database_speed()







import aiohttp
import json
import uuid
import secrets
import logging
import urllib.parse
from urllib.parse import quote


# ---------------- Статусы оплаты (БД + память) ----------------
SERVER_PAID: dict = {}      # переопределения из команды /servers: {"ru_bridge_1": False, ...}


def _srv_flags_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute("CREATE TABLE IF NOT EXISTS server_flags (server_id TEXT PRIMARY KEY, paid INTEGER NOT NULL)")
    return conn


def load_server_flags():
    """Читает сохранённые командой /servers статусы из БД."""
    SERVER_PAID.clear()
    try:
        conn = _srv_flags_conn()
        try:
            for sid, paid in conn.execute("SELECT server_id, paid FROM server_flags").fetchall():
                SERVER_PAID[str(sid)] = bool(paid)
        finally:
            conn.close()
    except Exception as e:
        logging.error(f"[SERVERS] Не удалось прочитать статусы оплаты: {e}")


def is_server_paid(srv) -> bool:
    """Сначала смотрим то, что выставлено командой /servers, иначе поле "paid" из списка."""
    sid = srv["id"]
    if sid in SERVER_PAID:
        return SERVER_PAID[sid]
    return bool(srv.get("paid", True))


def set_server_paid(server_id: str, paid: bool) -> bool:
    if not any(s["id"] == server_id for s in SERVERS.all()):
        return False
    try:
        conn = _srv_flags_conn()
        try:
            conn.execute("INSERT OR REPLACE INTO server_flags (server_id, paid) VALUES (?, ?)",
                         (server_id, 1 if paid else 0))
            conn.commit()
        finally:
            conn.close()
        SERVER_PAID[server_id] = bool(paid)
        logging.info(f"[SERVERS] {server_id}: {'ОПЛАЧЕН' if paid else 'НЕ ОПЛАЧЕН (пропускается)'}")
        return True
    except Exception as e:
        logging.error(f"[SERVERS] Не удалось сохранить статус {server_id}: {e}")
        return False


class _ServerList(list):
    """Список серверов, который при обычном переборе (for srv in SERVERS) отдаёт ТОЛЬКО оплаченные.
    Поэтому все старые функции бота сами пропускают неоплаченные сервера и не пишут мусор в логи.
    Индексация SERVERS[0], SERVERS[1] ... работает как раньше (по полному списку).
    Полный список (с неоплаченными) — SERVERS.all()."""
    def __iter__(self):
        return (s for s in list.__iter__(self) if is_server_paid(s))

    def all(self):
        return list(list.__iter__(self))


def get_active_servers() -> list:
    return list(SERVERS)


# ---------------- СПИСОК СЕРВЕРОВ ----------------
# "paid": True — оплачен, False — не оплачен (пропускается везде)



"""
Исправленная get_vpn_config_clean для Sonata VPN.

Что изменено:
  * check_server(): быстрая TCP-проверка + понятная причина сбоя одной строкой в логе.
  * Упавший сервер запоминается на DOWN_TTL секунд и пропускается без повторных логов.
  * Лишний "фейковый" GET перед list убран (он дублировал запрос).
  * Короткий таймаут на подключение (connect=4), общий 10с.
  * Ответы панели проверяются: HTTP-статус, JSON, поле success.
    Если клиента создать не удалось, битая ссылка пользователю не отдаётся.
  * Сетевые ошибки логируются одной строкой, полный traceback только для настоящих багов.
  * Порт и название ссылки берутся из SERVERS ("link_port", "remark"),
    а при их отсутствии работает прежняя логика по id сервера.

Нужно, чтобы в модуле уже были SERVERS и остальные ваши импорты.
Функцию check_server и блок констант вставь выше get_vpn_config_clean.
"""
import asyncio
import errno
import json
import logging
import secrets
import socket
import time
import urllib.parse
import uuid
from urllib.parse import quote, urlparse

import aiohttp

# ---------------- Настройки проверки ----------------
DOWN_TTL = 60            # сколько секунд не трогать упавший сервер
CONNECT_TIMEOUT = 4      # таймаут TCP-проверки и подключения aiohttp
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10, connect=CONNECT_TIMEOUT)

_DOWN = {}               # id сервера -> (время, причина)


def _mark_down(srv_id, reason):
    _DOWN[srv_id] = (time.time(), reason)


async def check_server(srv, timeout=CONNECT_TIMEOUT):
    """Возвращает (True, "") если порт панели доступен, иначе (False, причина).
    Упавший сервер кэшируется на DOWN_TTL секунд, чтобы не спамить логи."""
    sid = srv["id"]
    cached = _DOWN.get(sid)
    if cached and time.time() - cached[0] < DOWN_TTL:
        return False, cached[1]  # молча, без повторного лога

    u = urlparse(srv["panel_url"])
    host = u.hostname
    port = u.port or (443 if u.scheme == "https" else 80)

    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
        w.close()
        try:
            await w.wait_closed()
        except Exception:
            pass
        _DOWN.pop(sid, None)
        return True, ""
    except asyncio.TimeoutError:
        reason = f"таймаут {timeout}с: порт {port} не отвечает (файрвол / бан IP / сервер выключен)"
    except ConnectionRefusedError:
        reason = f"отказ в соединении: на порту {port} ничего не слушает (панель остановлена или другой порт)"
    except socket.gaierror:
        reason = f"DNS: не удалось найти хост {host}"
    except OSError as e:
        if e.errno == errno.ENETUNREACH:
            reason = "сеть недоступна (проблема сети у бота или Docker)"
        elif e.errno == errno.EHOSTUNREACH:
            reason = "нет маршрута до хоста (сервер выключен или IP не тот)"
        elif e.errno == errno.ECONNRESET:
            reason = "соединение сброшено сервером (вероятно, бан IP)"
        else:
            reason = f"сетевая ошибка: {e}"
    except Exception as e:
        reason = f"{type(e).__name__}: {e}"

    _mark_down(sid, reason)
    logging.warning(f"[{sid}] {srv.get('country_name', '')} недоступен: {reason}. Пропускаю на {DOWN_TTL}с")
    return False, reason


# ---------------- Вспомогательные функции ----------------
def _base_url(srv):
    panel_url = srv["panel_url"].rstrip("/")
    base_path = (srv.get("base_path") or "").strip("/")
    return f"{panel_url}/{base_path}" if base_path else panel_url


def _api_ok(text):
    """True, если ответ панели это JSON с success=true."""
    try:
        return bool(json.loads(text).get("success"))
    except Exception:
        return False


def _parse_json(srv_id, what, status, text):
    """Разбирает JSON-ответ. При проблеме пишет понятную причину и возвращает None."""
    if status != 200:
        logging.error(f"[{srv_id}] {what}: HTTP={status}, ответ='{text[:150]}'")
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logging.error(
            f"[{srv_id}] {what}: ответ не JSON (неверная схема http/https, путь или токен?): '{text[:150]}'"
        )
        return None


async def _request(session, method, url, headers, **kw):
    async with session.request(method, url, headers=headers, timeout=REQUEST_TIMEOUT, **kw) as resp:
        return resp.status, await resp.text()







SERVERS = _ServerList([
    {
        "id": "fi_1",
        "paid": False,                     # Финляндия — не оплачена
        "transport": "tcp",
        "panel_url": "http://78.17.11.14:2053",
        "base_path": "/xD2SJTfdphAmQqisoB",
        "version": "old",
        "flow": "",
        "fp": "chrome",
        "api_token": "",
        "panel_user": "Asad",
        "panel_password": "Lodka120259",
        "inbound_id": 1,
        "my_ip": "78.17.11.14",
        "pbk": "GMs90LvYkQoeBfFcvbFxvSOqV9BCGleUliZueyNrZQ0",
        "sid": "d35e733e16c7a4d0",
        "sni": "www.amd.com",
        "country_flag": "🇫🇮",
        "country_name": "Финляндия"
    },
    {
        "id": "de_1",
        "paid": True,
        "transport": "xhttp",
        "panel_url": "https://89.125.84.11:27734",
        "base_path": "/EacVxpJxjeLXA96Hry",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "jPwQemS9Xuuuut22zbzZtdNfB8vfmJHokE2F05jR9bXIIphm",
        "panel_user": "Soul",
        "panel_password": "Lodka1321",
        "inbound_id": 2,
        "my_ip": "89.125.84.11",
        "link_port": 8443,
        "pbk": "Q6-5qkT72sgRMDEIFMD43lxBnT077lqiasMaRZqHv2Y",
        "sid": "d4",
        "sni": "cloudflare.com",
        "xhttp_path": "/api/v1/stream",
        "xhttp_mode": "auto",
        "xhttp_extra": "%257B%250A%2520%2520%2522mode%2522%2520:%2520%2522auto%2522,%250A%2520%2520%2522xPaddingBytes%2522%2520:%2520%2522100-1000%2522%250A%257D",
        "xhttp_spx": "/39458635b0e486f",
        "country_flag": "🇵🇱",
        "country_name": "Польша"
    },
    {
        "id": "fr_1",
        "paid": True,
        "transport": "xhttp",
        "panel_url": "https://78.17.160.100:27795",
        "base_path": "/25chFuNzXU9RWEMFoZ",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "7SIe16UGHoIUZsTyq8VDcKKMLk3kRJQlP9ONDcZnEZiiaTbJ",
        "panel_user": "Soul",
        "panel_password": "1321",
        "inbound_id": 2,
        "my_ip": "78.17.160.100",
        "link_port": 8443,
        "pbk": "Gj25vQ2Hfz1RuIufZs0vHc5ZdMlupf2pXZ86c6iCu1g",
        "sid": "1d096fcc59",
        "sni": "cloudflare.com",
        "xhttp_path": "/api/v1/stream",
        "xhttp_mode": "auto",
        "xhttp_extra": "%257B%250A%2520%2520%2522mode%2522%2520:%2520%2522auto%2522,%250A%2520%2520%2522xPaddingBytes%2522%2520:%2520%2522100-1000%2522%250A%257D",
        "xhttp_spx": "/3f4e3114573305c",
        "country_flag": "🇫🇷",
        "country_name": "Франция"
    },
    {
        "id": "ge_1",
        "paid": True,
        "transport": "xhttp",
        # вход в панель Германии идёт по IP/порту Франции — так надо, не менять
        "panel_url": "https://78.17.160.100:28053",
        "base_path": "/eO21UOYWjz6Tf5ntDA",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "S02Y8YAczxYQxTgQuAzeenxnqOUiCV8cCBkrHkjUov4qBhCp",
        "panel_user": "Kadin",
        "panel_password": "5420",
        "inbound_id": 2,
        "my_ip": "89.125.154.154",
        "link_port": 52436,
        "pbk": "sTsAMndi36JgUXtG__br9wRDJBI_NqEDjLigSexJAF4",
        "sid": "a7f06214a6",
        "sni": "cloudflare.com",
        "xhttp_path": "/api/v1/stream",
        "xhttp_mode": "auto",
        "xhttp_extra": "%257B%250A%2520%2520%2522mode%2522%2520:%2520%2522auto%2522,%250A%2520%2520%2522xPaddingBytes%2522%2520:%2520%2522100-1000%2522%250A%257D",
        "xhttp_spx": "/a226368d14c4973",
        "country_flag": "🇩🇪",
        "country_name": "Германия"
    },
    {
        "id": "nd_1",
        "paid": True,
        "transport": "xhttp",
        "panel_url": "https://202.71.13.170:37294",
        "base_path": "/61Ahgtg635jgMRRoK2",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "d79KHAujmO8wC722PuqQ5XcC3qzUTXz72RCHJcaK79h4MCeR",
        "panel_user": "KeZCBumZDN",
        "panel_password": "tkuxRpqesp",
        "inbound_id": 1,
        "my_ip": "202.71.13.170",
        "link_port": 443,
        "pbk": "ZYsCy9xoilMCM2TLO3OZxwAs_Ui5rd2foxGzp1k6vUk",
        "sid": "bd9ecc",
        "sni": "cloudflare.com",
        "xhttp_path": "/api/v1/stream",
        "xhttp_mode": "auto",
        "xhttp_extra": "%257B%250A%2520%2520%2522mode%2522%2520:%2520%2522auto%2522,%250A%2520%2520%2522xPaddingBytes%2522%2520:%2520%2522100-1000%2522%250A%257D",
        "xhttp_spx": "/DWoEsIFtf0heX1i",
        "country_flag": "🇳🇱",
        "country_name": "Нидерланды"
    },
    {
        "id": "ru_bridge_1",
        "paid": True,
        "transport": "xhttp",
        "panel_url": "https://78.17.101.204:2053",
        "base_path": "/sStN4TwNhzf4dBS4PI",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "fFMIwjUzDNtJI1ikFUOytdMmSCdRxtd140fgbId9VYECioyH",
        "panel_user": "Asad",
        "panel_password": "5420",
        "inbound_id": 2,
        "my_ip": "78.17.101.204",
        "link_port": 443,
        "pbk": "m8u6fCZZUaKZC95NnCIhVxRTjljkwOiwa8FfXDjfOwI",
        "sid": "4dfa",
        "sni": "cloudflare.com",
        "xhttp_path": "/stream",
        "xhttp_mode": "auto",
        "xhttp_extra": "%257B%250A%2520%2520%2522mode%2522%2520:%2520%2522auto%2522,%250A%2520%2520%2522xPaddingBytes%2522%2520:%2520%2522100-1000%2522%250A%257D",
        "xhttp_spx": "/2eda6bf291f6db7",
        "country_flag": "🇫🇮",
        "country_name": "Финляндия"
    },
    {
        "id": "ru_1",
        "paid": True,                     
        "panel_url": "https://157.22.230.194:57360",
        "base_path": "/9pldiMQrwbIcEkfGJ0",
        "version": "3x-ui",
        "flow": "",
        "fp": "chrome",
        "api_token": "VMlHsfT39ygV1Cos3Lda8DnSGWrUtfcgwP6DDz313fVjLQ5A",
        "panel_user": "mLOcZhbkmo",
        "panel_password": "b6rmNjidyz",
        "inbound_id": 1,
        "my_ip": "51.250.1.140",
        "link_port": 443,
        "pbk": "MWy1nxfIc9dnr41kXOPsolnK6WJXG1EB-j3xzI03Agk",
        "sid": "393b",
        "sni": "yandex.ru",
        "country_flag": "🇷🇺",
        "country_name": "Обход №1"
    },
    {
        "id": "nd_bridge",
        "paid": True,                     
        "panel_url": "https://202.71.13.170:37294",
        "base_path": "/61Ahgtg635jgMRRoK2",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "d79KHAujmO8wC722PuqQ5XcC3qzUTXz72RCHJcaK79h4MCeR",
        "panel_user": "KeZCBumZDN",
        "panel_password": "tkuxRpqesp",
        "inbound_id": 2,
        "my_ip": "84.201.150.20",
        "link_port": 443,
        "pbk": "CNUiMKH4CFpNf28bWErJVyPGdF7ajEsSa4iS593iZ2o",
        "sid": "a5245f",
        "sni": "vk.ru",
        "country_flag": "🇳🇱",
        "country_name": "Обход №2"
    },
    {
        "id": "gr_bridge",
        "paid": True,                     
        "panel_url": "https://163.5.97.104:28053",
        "base_path": "/eO21UOYWjz6Tf5ntDA",
        "version": "3x-ui",
        "flow": "",
        "fp": "firefox",
        "api_token": "S02Y8YAczxYQxTgQuAzeenxnqOUiCV8cCBkrHkjUov4qBhCp",
        "panel_user": "Kadin",
        "panel_password": "5420",
        "inbound_id": 1,
        "my_ip": "72.56.243.65",
        "link_port": 443,
        "pbk": "5T7_OZSnZhNKT2h8ajJNBQxGXNldJkEjDkK7slrGNgA",
        "sid": "b9024a",
        "sni": "rutube.ru",
        "country_flag": "🇩🇪",
        "country_name": "Обход №3"
    }
])

load_server_flags()


# ---------------- Конфиг пользователя ----------------
async def get_vpn_config_clean(user_id, username=""):
    vless_links = []
    final_expiry_time_ms = 0

    active_servers = list(SERVERS)  # только оплаченные
    if not active_servers:
        logging.warning("[SERVERS] Нет ни одного оплаченного сервера — конфиг не собран")
        return vless_links, final_expiry_time_ms

    jar = aiohttp.CookieJar(unsafe=True)
    connector = aiohttp.TCPConnector(ssl=False)

    async with aiohttp.ClientSession(connector=connector, cookie_jar=jar) as session:
        for srv in active_servers:
            srv_id = srv["id"]
            try:
                # --- 0. БЫСТРАЯ ПРОВЕРКА ДОСТУПНОСТИ ---
                ok, _reason = await check_server(srv)
                if not ok:
                    continue

                transport = (srv.get("transport") or "tcp").lower()   # "tcp" или "xhttp"
                is_xhttp = transport == "xhttp"

                token_raw = (srv.get("api_token") or "").strip()
                has_token = bool(token_raw)
                use_token = srv.get("version") == "3x-ui" or has_token

                srv_flow = srv.get("flow", "")
                if is_xhttp:
                    srv_flow = ""   # у xhttp flow не используется
                current_fp = srv.get("fp", "chrome")
                email_for_panel = f"{srv['country_flag']}_{srv['country_name']}_#{user_id}".replace(" ", "_")
                base_url = _base_url(srv)
                headers = {"Accept": "application/json"}

                logging.info(f"[{srv_id}] обработка ({srv['country_name']}), версия: {srv.get('version')}, транспорт: {transport}")

                # --- 1. АВТОРИЗАЦИЯ ---
                if use_token:
                    if not has_token:
                        logging.error(f"[{srv_id}] версия 3x-ui, но api_token пустой — пропускаю")
                        continue
                    headers["Authorization"] = f"Bearer {token_raw}"
                else:
                    status, text = await _request(
                        session, "POST", f"{base_url}/login",
                        headers, data={"username": srv["panel_user"], "password": srv["panel_password"]},
                    )
                    if status != 200 or not _api_ok(text):
                        logging.error(f"[{srv_id}] логин не удался: HTTP={status}, ответ='{text[:150]}'")
                        continue

                # --- 2. ПОЛУЧЕНИЕ ИНБАУНДА ---
                if use_token:
                    status, text = await _request(session, "GET", f"{base_url}/panel/api/inbounds/list/", headers)
                    res_json = _parse_json(srv_id, "inbounds/list", status, text)
                    if res_json is None:
                        continue
                    inbound_obj = next(
                        (i for i in (res_json.get("obj") or []) if i.get("id") == srv["inbound_id"]), None
                    )
                else:
                    status, text = await _request(
                        session, "GET", f"{base_url}/panel/api/inbounds/get/{srv['inbound_id']}", headers
                    )
                    res_json = _parse_json(srv_id, "inbounds/get", status, text)
                    if res_json is None:
                        continue
                    inbound_obj = res_json.get("obj")

                if not inbound_obj:
                    logging.error(f"[{srv_id}] инбаунд с ID {srv['inbound_id']} не найден")
                    continue

                raw_settings = inbound_obj.get("settings")
                settings = raw_settings if isinstance(raw_settings, dict) else (
                    json.loads(raw_settings) if raw_settings else {}
                )
                clients = settings.get("clients", [])

                current_client = None
                for c in clients:
                    if str(c.get("tgId", "")) == str(user_id) or str(c.get("email", "")) == email_for_panel:
                        current_client = c
                        break

                client_uuid = current_client.get("id") if current_client else None
                raw_stream = inbound_obj.get("streamSettings")
                stream_settings = json.loads(raw_stream) if isinstance(raw_stream, str) else (raw_stream or {})

                # flow vision подхватываем только для tcp
                if not is_xhttp and not srv_flow and "xtls-rprx-vision" in str(raw_stream):
                    srv_flow = "xtls-rprx-vision"

                # --- 3. ДОБАВЛЕНИЕ ИЛИ ОБНОВЛЕНИЕ КЛИЕНТА ---
                if not client_uuid:
                    client_uuid = str(uuid.uuid4())
                    sub_id = secrets.token_hex(16)
                    logging.info(f"[{srv_id}] пользователь {user_id} не найден, создаю (UUID {client_uuid})")

                    if use_token:
                        h = dict(headers, **{"Content-Type": "application/json; charset=utf-8"})
                        payload = {
                            "client": {
                                "email": email_for_panel,
                                "totalGB": 0,
                                "expiryTime": 0,
                                "tgId": int(user_id) if str(user_id).isdigit() else 0,
                                "limitIp": 200,
                                "limitHwid": 0,
                                "enable": True,
                                "id": client_uuid,
                                "flow": srv_flow,
                                "subId": sub_id,
                            },
                            "inboundIds": [int(srv["inbound_id"])],
                        }
                        status, add_resp = await _request(
                            session, "POST", f"{base_url}/panel/api/clients/add", h, json=payload
                        )
                    else:
                        h = dict(headers, **{"Content-Type": "application/x-www-form-urlencoded"})
                        client_payload = {
                            "id": client_uuid,
                            "email": email_for_panel,
                            "totalGB": 0,
                            "expiryTime": 0,
                            "enable": True,
                            "tgId": user_id,
                            "subId": sub_id,
                            "alterId": 0,
                            "flow": srv_flow,
                        }
                        status, add_resp = await _request(
                            session, "POST", f"{base_url}/panel/api/inbounds/addClient", h,
                            data={
                                "id": str(srv["inbound_id"]),
                                "settings": json.dumps({"clients": [client_payload]}, ensure_ascii=False),
                            },
                        )

                    logging.info(f"[{srv_id}] add client: HTTP={status}, ответ='{add_resp[:200]}'")
                    if status != 200 or not _api_ok(add_resp):
                        logging.error(f"[{srv_id}] клиент не создан, ссылку не выдаю")
                        continue

                else:
                    expiry_time_ms = current_client.get("expiryTime", 0)

                    if use_token:
                        h = dict(headers, **{"Content-Type": "application/json; charset=utf-8"})
                        email_in_url = urllib.parse.quote(email_for_panel, safe="")
                        payload = {
                            "client": {
                                "email": email_for_panel,
                                "totalGB": int(current_client.get("totalGB", 0)),
                                "expiryTime": int(expiry_time_ms),
                                "tgId": int(user_id) if str(user_id).isdigit() else 0,
                                "limitIp": int(current_client.get("limitIp", 200)),
                                "limitHwid": int(current_client.get("limitHwid", 0)),
                                "enable": bool(current_client.get("enable", True)),
                                "id": client_uuid,
                                "flow": srv_flow,
                                "subId": current_client.get("subId") or secrets.token_hex(16),
                            },
                            "inboundIds": [int(srv["inbound_id"])],
                        }
                        status, upd_resp = await _request(
                            session, "POST", f"{base_url}/panel/api/clients/update/{email_in_url}", h, json=payload
                        )
                    else:
                        h = dict(headers, **{"Content-Type": "application/x-www-form-urlencoded"})
                        client_payload = {
                            "id": client_uuid,
                            "email": email_for_panel,
                            "limitIp": int(current_client.get("limitIp", 200)),
                            "totalGB": int(current_client.get("totalGB", 0)),
                            "expiryTime": int(expiry_time_ms),
                            "enable": bool(current_client.get("enable", True)),
                            "tgId": user_id,
                            "subId": current_client.get("subId") or secrets.token_hex(16),
                            "alterId": 0,
                            "flow": srv_flow,
                        }
                        status, upd_resp = await _request(
                            session, "POST", f"{base_url}/panel/api/inbounds/updateClient/{client_uuid}", h,
                            data={
                                "id": str(srv["inbound_id"]),
                                "settings": json.dumps({"clients": [client_payload]}, ensure_ascii=False),
                            },
                        )

                    if status != 200 or not _api_ok(upd_resp):
                        logging.warning(f"[{srv_id}] update client: HTTP={status}, ответ='{upd_resp[:200]}'")
                    else:
                        logging.info(f"[{srv_id}] update client: OK")

                expiry_time_ms = current_client.get("expiryTime", 0) if current_client else 0
                if expiry_time_ms > 0:
                    final_expiry_time_ms = expiry_time_ms

                # --- 4. ГЕНЕРАЦИЯ ССЫЛКИ ---
                port = inbound_obj.get("port")
                reality_settings = stream_settings.get("realitySettings", {})

                pbk = reality_settings.get("publicKey", srv.get("pbk", ""))

                short_ids = reality_settings.get("shortIds", [])
                sid = short_ids[0] if isinstance(short_ids, list) and short_ids else srv.get("sid", "")

                server_names = reality_settings.get("serverNames", [])
                sni = server_names[0] if isinstance(server_names, list) and server_names else srv.get("sni", "google.com")

                # Порт: SERVERS["link_port"], иначе прежняя логика
                my_port = (
                    srv.get("link_port")
                    or (443 if srv_id == "ru_bridge_1" else None)
                    or port
                    or 443
                )

                remark = srv.get("remark")
                if not remark:
                    if srv_id in ("fi_1", "ru_bridge_1"):
                        remark = f"{srv['country_flag']} {srv['country_name']}"
                    else:
                        remark = f"{srv['country_flag']}{srv['country_name']}"
                safe_remark = quote(remark)

                if is_xhttp:
                    xh = stream_settings.get("xhttpSettings") or {}
                    x_path = srv.get("xhttp_path") or xh.get("path") or "/"
                    x_mode = srv.get("xhttp_mode") or xh.get("mode") or "auto"
                    x_host = srv.get("xhttp_host", "")
                    x_extra = srv.get("xhttp_extra", "")      # уже в закодированном виде, как в ссылке из панели
                    x_spx = srv.get("xhttp_spx", "")
                    if not x_spx:
                        x_spx = (reality_settings.get("settings") or {}).get("spiderX", "")

                    config_link = (
                        f"vless://{client_uuid}@{srv['my_ip']}:{my_port}"
                        f"?flow=&type=xhttp&host={x_host}&path={x_path}&mode={x_mode}"
                        + (f"&extra={x_extra}" if x_extra else "")
                        + f"&security=reality&fp={current_fp}&sni={sni}&pbk={pbk}&sid={sid}"
                        + (f"&spx={x_spx}" if x_spx else "")
                        + f"#{safe_remark}"
                    )
                else:
                    config_link = (
                        f"vless://{client_uuid}@{srv['my_ip']}:{my_port}"
                        f"?flow={srv_flow}&type=tcp&headerType=none&security=reality&fp={current_fp}"
                        f"&sni={sni}&pbk={pbk}&sid={sid}#{safe_remark}"
                    )
                vless_links.append(config_link)

            except (aiohttp.ClientConnectionError, asyncio.TimeoutError) as e:
                logging.warning(f"[{srv_id}] ошибка связи с панелью: {type(e).__name__}: {e}")
                _mark_down(srv_id, f"{type(e).__name__}")
                continue
            except Exception as e:
                logging.error(f"[{srv_id}] ошибка обработки сервера: {e}", exc_info=True)
                continue

    return vless_links, final_expiry_time_ms









# ---------------- Команда /servers (только Создатель) ----------------
def _srv_paid_text() -> str:
    lines = ["🖥 <b>Серверы Sonata VPN</b>\n"]
    for s in SERVERS.all():
        paid = is_server_paid(s)
        lines.append(f"{'🟢' if paid else '🔴'} {s['country_flag']} <b>{s['country_name']}</b> "
                     f"(<code>{s['id']}</code>) — {'оплачен' if paid else 'НЕ оплачен'}")
    lines.append("\n<i>Неоплаченные сервера бот полностью пропускает: конфиги, продление, отзыв, промокоды.</i>")
    return "\n".join(lines)


def _srv_paid_list_kb():
    rows = []
    for s in SERVERS.all():
        mark = "🟢" if is_server_paid(s) else "🔴"
        rows.append([InlineKeyboardButton(text=f"{mark} {s['country_flag']} {s['country_name']}",
                                          callback_data=f"srvpay:open:{s['id']}")])
    rows.append([InlineKeyboardButton(text="✖️ Закрыть", callback_data="srvpay:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(Command("servers"))
async def cmd_servers_paid(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer(_srv_paid_text(), reply_markup=_srv_paid_list_kb(), parse_mode="HTML")


@dp.callback_query(F.data.startswith("srvpay:"))
async def cb_servers_paid(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("❌ Нет прав.", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action == "close":
        await callback.answer()
        try:
            await callback.message.delete()
        except Exception:
            pass
        return

    if action == "list":
        await callback.answer()
        try:
            await callback.message.edit_text(_srv_paid_text(), reply_markup=_srv_paid_list_kb(), parse_mode="HTML")
        except TelegramBadRequest:
            pass
        return

    server_id = parts[2] if len(parts) > 2 else ""
    srv = next((s for s in SERVERS.all() if s["id"] == server_id), None)
    if not srv:
        await callback.answer("Сервер не найден.", show_alert=True)
        return

    if action == "set" and len(parts) > 3:
        if not set_server_paid(server_id, parts[3] == "1"):
            await callback.answer("❌ Не удалось сохранить.", show_alert=True)
            return
        await callback.answer("✅ Сохранено")
    elif action == "open":
        await callback.answer()
    else:
        await callback.answer()
        return

    paid = is_server_paid(srv)
    text = (f"{srv['country_flag']} <b>{srv['country_name']}</b> (<code>{srv['id']}</code>)\n"
            f"IP: <code>{srv['my_ip']}</code>\n\n"
            f"Статус: {'🟢 <b>Оплачен</b>' if paid else '🔴 <b>Не оплачен</b> (пропускается)'}\n\n"
            "<i>Пользователи получат обновлённый список серверов при следующем «Подключиться» или продлении. "
            "Чтобы обновить сразу всем — /update_servers.</i>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=("✅ Оплачен ✔" if paid else "✅ Отметить оплаченным"),
                              callback_data=f"srvpay:set:{server_id}:1")],
        [InlineKeyboardButton(text=("❌ Не оплачен ✔" if not paid else "❌ Отметить неоплаченным"),
                              callback_data=f"srvpay:set:{server_id}:0")],
        [InlineKeyboardButton(text="⬅️ К списку", callback_data="srvpay:list")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest:
        pass










  
















#-------------нагрузки на сервера, функция---------


async def fetch_real_server_load(srv):
    """CPU % сервера. Поддерживает 3x-ui 3.x (Bearer-токен) и старые панели 2.x (логин/пароль)."""
    panel_url = srv['panel_url'].rstrip('/')
    base_path = (srv.get('base_path') or '').strip('/')
    base_url = f"{panel_url}/{base_path}" if base_path else panel_url
    token = (srv.get('api_token') or '').strip()

    def extract_cpu(data):
        if not isinstance(data, dict):
            return None
        obj = data.get('obj') if 'obj' in data else data
        if isinstance(obj, dict) and obj.get('cpu') is not None:
            try:
                return int(round(float(obj['cpu'])))
            except (TypeError, ValueError):
                return None
        return None

    # новые пути первыми, старые — запасные
    attempts = [
        ("GET", "/panel/api/server/status"),
        ("POST", "/panel/api/server/status"),
        ("POST", "/server/status"),
        ("GET", "/server/status"),
    ]

    async def try_status(session, headers):
        for method, path in attempts:
            try:
                async with session.request(method, base_url + path, headers=headers) as resp:
                    text = await resp.text()
                    if resp.status != 200:
                        logging.info(f"[STATUS] {srv['id']} {method} {path} -> HTTP {resp.status}")
                        continue
                    try:
                        data = json.loads(text)
                    except ValueError:
                        logging.info(f"[STATUS] {srv['id']} {method} {path} -> не JSON: {text[:80]!r}")
                        continue
                    cpu = extract_cpu(data)
                    if cpu is not None:
                        return cpu
                    logging.info(f"[STATUS] {srv['id']} {method} {path} -> нет поля cpu: {text[:120]!r}")
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logging.info(f"[STATUS] {srv['id']} {method} {path} -> {type(e).__name__}: {e}")
        return None

    jar = aiohttp.CookieJar(unsafe=True)
    connector = aiohttp.TCPConnector(ssl=False)
    timeout = aiohttp.ClientTimeout(total=8)

    async with aiohttp.ClientSession(connector=connector, cookie_jar=jar, timeout=timeout) as session:
        try:
            # 1) по API-токену (панель 3.x)
            if token:
                cpu = await try_status(session, {"Accept": "application/json", "Authorization": f"Bearer {token}"})
                if cpu is not None:
                    return cpu

            # 2) по логину и паролю (старые панели, а также запасной путь для 3.x)
            if srv.get('panel_user') and srv.get('panel_password'):
                async with session.post(f"{base_url}/login",
                                        data={"username": srv['panel_user'], "password": srv['panel_password']}) as resp:
                    await resp.text()
                cpu = await try_status(session, {"Accept": "application/json"})
                if cpu is not None:
                    return cpu

            logging.error(f"❌ Сервер {srv['id']} не отдал статус ни по одному способу.")
            return None
        except Exception as e:
            logging.error(f"❌ Ошибка получения статуса сервера {srv['id']}: {e}")
            return None






async def send_sub_to_website(token, b64_content, expiry, is_blocked=False, device_limit=None):
    """
    Синхронизирует данные подписки с VPS-сервером.
    Включает глубокое логирование для детекции двойного Base64.
    """
    url = "https://" + "sn-go.ru" + "/index.php?update_sub=1"
    
    logging.info("=" * 60)
    logging.info(f"🔍 [ДЕТЕКТОР] СТАРТ СИНХРОНИЗАЦИИ ДЛЯ ТОКЕНА: {token}")

    try:
        expiry_int = int(expiry)
    except (ValueError, TypeError):
        expiry_int = 1893456000

    raw_content = str(b64_content).strip()
    
    # 🕵️‍♂️ ШАГ 1: Логируем то, что РЕАЛЬНО прилетело в функцию из хэндлеров бота
    logging.info(f"📥 [ДЕТЕКТОР] Длина входящего контента: {len(raw_content)} симв.")
    logging.info(f"📥 [ДЕТЕКТОР] Первые 30 симв. входа: '{raw_content[:30]}'")
    
    # Пытаемся сделать тестовый декод, чтобы понять природу данных
    is_input_raw_text = "vless://" in raw_content or "ss://" in raw_content
    

    content_to_send = ""
    source_type = "НЕИЗВЕСТНО"

    if is_input_raw_text:
        # Кейс: Прилетел сырой текст vless://
        source_type = "Пайтон передал СЫРОЙ текст (vless://). Кодируем 1 раз."
        content_to_send = base64.b64encode(raw_content.encode('utf-8')).decode('utf-8')
    else:
        # Кейс: Прилетел какой-то шифр (Base64)
        try:
            first_decode = base64.b64decode(raw_content, validate=True).decode('utf-8', errors='ignore')
            
            if "vless://" in first_decode or "ss://" in first_decode:
                source_type = "Пайтон передал ЧИСТЫЙ ОДИНАРНЫЙ Base64"
                content_to_send = raw_content
            else:
                # Пробуем декодировать второй раз
                try:
                    second_decode = base64.b64decode(first_decode, validate=True).decode('utf-8', errors='ignore')
                    if "vless://" in second_decode or "ss://" in second_decode:
                        source_type = "🚨 АЛАРМ! Пайтон передал ДВОЙНОЙ Base64! Срезаем 1 лишний слой."
                        content_to_send = first_decode
                    else:
                        source_type = "Пайтон передал непонятный бинарный Base64. Кодируем заново."
                        content_to_send = base64.b64encode(raw_content.encode('utf-8')).decode('utf-8')
                except Exception:
                    source_type = "Пайтон передал нормальный Base64 (второй декод не прошел). Отправляем КАК ЕСТЬ."
                    content_to_send = raw_content
        except Exception:
            source_type = "Пайтон передал невалидный Base64/Текст. Вынужденно кодируем."
            content_to_send = base64.b64encode(raw_content.encode('utf-8')).decode('utf-8')

    # Блокировка
    if is_blocked or expiry_int <= int(time.time()):
        logging.info("🔒 [ДЕТЕКТОР] Подписка заблокирована или истекла. Контент обнулен.")
        content_to_send = ""

    # 🕵️‍♂️ ШАГ 2: Логируем то, что РЕАЛЬНО отправляется на PHP-сайт
    logging.info(f"📤 [ДЕТЕКТОР] ВЕРДИКТ АНАЛИЗА: {source_type}")
    logging.info(f"📤 [ДЕТЕКТОР] Первые 30 симв. отправки на VPS: '{content_to_send[:30]}'")
    logging.info("=" * 60)

    # Вытаскиваем user_id и лимит из БД
    found_user_id = ""
    try:
        conn = sqlite3.connect(DB_PATH, timeout=10.0)
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, device_limit FROM users WHERE github_raw_url = ?", (token,))
        row = cursor.fetchone()
        if not row and str(token).isdigit():
            cursor.execute("SELECT user_id, device_limit FROM users WHERE user_id = ?", (int(token),))
            row = cursor.fetchone()
        conn.close()
        
        if row:
            found_user_id = str(row[0])
            if device_limit is None:
                device_limit = row[1]
    except Exception as db_err:
        logging.error(f"[БД ОШИБКА] Не удалось получить лимиты: {db_err}")

    final_limit = 5 if (device_limit is None or int(device_limit) <= 0) else int(device_limit)

    payload = {
        "token": str(token),
        "content": str(content_to_send),
        "expiry": str(expiry_int),
        "device_limit": str(final_limit),
        "user_id": str(found_user_id) if found_user_id else str(token)
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=payload, timeout=5) as response:
                res_text = await response.text()
                logging.info(f"[МАРШРУТИЗАЦИЯ] Синхронизация подписки {token} (Лимит: {final_limit}): {res_text}")
    except Exception as ex:
        logging.error(f"[ОШИБКА СИНХРОНИЗАЦИИ] Не удалось связаться с VPS: {ex}")











 




    





MINIAPP_URL = "https://sn-go.ru/miniapp"
MINIAPP_SYNC_URL = MINIAPP_URL + "/index.php?bot_sync=1"
MINIAPP_SYNC_SECRET = "SuperSecretVpnKey123"      # должен совпадать с SYNC_SECRET в index.php
_miniapp_last_hash: dict = {}


def _miniapp_collect(user_id: int):
    """Читает из БД всё, что нужно сайту. Возвращает dict или None, если юзера нет в БД."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        r = conn.execute(
            "SELECT username, vpn_config, github_raw_url, expiry_time, role, device_limit FROM users WHERE user_id = ?",
            (user_id,)).fetchone()
        if not r:
            return None
        role = "creator" if user_id == ADMIN_ID else (r["role"] or "user")
        d = {
            "username": r["username"] or "", "vpn_config": r["vpn_config"] or "",
            "github_raw_url": r["github_raw_url"] or "", "expiry_time": int(r["expiry_time"] or 0),
            "role": role, "device_limit": int(r["device_limit"] or 5),
        }
        # --- скидка: лучшая из общей акции -30% и персональной ---
        pct, until, global_on = 0, 0, 0
        try:
            if check_promo_active_db():
                row = conn.execute("SELECT end_time FROM promo_actions WHERE promo_name='discount_30' "
                                   "AND is_active=1 ORDER BY id DESC LIMIT 1").fetchone()
                pct, global_on = 30, 1
                until = int(dt_module.datetime.fromisoformat(row[0]).timestamp()) if row else 0
        except Exception:
            pass
        try:
            o = get_best_offer(user_id)
            if o and o["percent"] > pct:
                pct, until, global_on = o["percent"], o["expires_ts"], 0
        except Exception:
            pass
        d.update(discount_percent=pct, discount_until=until, promo_global=global_on)
        # --- друзья ---
        try:
            d["friends_count"] = conn.execute("SELECT COUNT(*) FROM referral_connections WHERE inviter_id=?",
                                              (user_id,)).fetchone()[0]
        except Exception:
            pass
        # --- партнёрка (для всех, кроме обычных пользователей) ---
        if role != "user":
            try:
                bal, total, refs, quest = get_partner_profile(user_id)
                d.update(partner_balance=bal or 0, partner_total=total or 0, partner_refs=refs or 0,
                         partner_quest=1 if quest else 0)
                s = conn.execute("SELECT sub_partners_count FROM partner_stats WHERE partner_id=?", (user_id,)).fetchone()
                d["sub_partners"] = (s[0] if s else 0) or 0
            except Exception:
                pass
        return d
    finally:
        conn.close()


async def sync_user_to_miniapp(user_id: int, username: str = "", vpn_config: str = "", expiry_time: int = 0,
                               github_raw_url: str = "", force: bool = True, **_ignored):
    """Отправляет профиль на сайт Mini App. Аргументы vpn_config/expiry_time/... оставлены для совместимости
    со старыми вызовами: реальные значения читаются из БД; аргументы нужны только если юзера в БД ещё нет."""
    data = await asyncio.to_thread(_miniapp_collect, user_id)
    if data is None:
        if not github_raw_url:
            return None
        data = {"username": username or "", "vpn_config": vpn_config or "",
                "github_raw_url": github_raw_url, "expiry_time": int(expiry_time or 0)}
    if not data.get("username"):
        data["username"] = username or "Пользователь"
    h = hashlib.md5(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if not force and _miniapp_last_hash.get(user_id) == h:
        return "UNCHANGED"
    form = {"secret": MINIAPP_SYNC_SECRET, "user_id": str(user_id), **{k: str(v) for k, v in data.items()}}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(MINIAPP_SYNC_URL, data=form, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                res = (await resp.text()).strip()
        if res == "OK_SYNCED":
            _miniapp_last_hash[user_id] = h
        else:
            logging.warning(f"[MINIAPP SYNC] {user_id}: сайт ответил «{res[:80]}»")
        return res
    except Exception as e:
        logging.error(f"[MINIAPP SYNC ERROR] {user_id}: {e}")
        return None


async def miniapp_resync_loop(period: int = 300):
    await asyncio.sleep(20)
    cycle = 0
    while True:
        try:
            cycle += 1
            if cycle % 72 == 0:
                _miniapp_last_hash.clear()

            def _ids():
                c = sqlite3.connect(DB_PATH, timeout=30.0)
                try:
                    return [r[0] for r in c.execute("SELECT user_id FROM users").fetchall()]
                finally:
                    c.close()
            for uid in await asyncio.to_thread(_ids):
                await sync_user_to_miniapp(uid, force=False)
                await asyncio.sleep(0.05)
        except Exception as e:
            logging.error(f"[MINIAPP RESYNC] {e}", exc_info=True)
        await asyncio.sleep(period)














# ==================== СТРОГИЕ ФИЛЬТРЫ БЕЗОПАСНОСТИ ====================

from aiogram.filters import BaseFilter
from aiogram import types

class IsCreator(BaseFilter):
    """Фильтр строго для Создателя (Владельца ADMIN_ID)"""
    async def __call__(self, message: types.Message) -> bool:
        return message.from_user.id == ADMIN_ID

class IsAdmin(BaseFilter):
    """Фильтр для Администраторов (Управление подписками)"""
    async def __call__(self, message: types.Message) -> bool:
        if message.from_user.id == ADMIN_ID:
            return True
        user = get_user_from_db(message.from_user.id)
        # ИСПРАВЛЕНО: Проверяем длину кортежа и смотрим строго на индекс 5 (поле role)
        return user is not None and len(user) > 5 and user[5] == 'admin'

class IsAmbassador(BaseFilter):
    """Фильтр для Амбассадоров (Управление промокодами)"""
    async def __call__(self, message: types.Message) -> bool:
        if message.from_user.id == ADMIN_ID:
            return True
        user = get_user_from_db(message.from_user.id)
        # ИСПРАВЛЕНО: Проверяем длину кортежа и смотрим строго на индекс 5 (поле role)
        return user is not None and len(user) > 5 and user[5] == 'ambassador'






#-----------команды------------



@dp.message(F.text.startswith("/team"), IsCreator())
async def handle_show_team(message: types.Message):
    """Выводит полный список Администраторов и Амбассадоров с их статистикой действий"""
    
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    # Выгружаем персонал (ID, имя, роль, и наши новые счетчики действий)
    cursor.execute("SELECT user_id, username, role, actions_gift, actions_gen FROM users WHERE role IN ('admin', 'ambassador')")
    team_members = cursor.fetchall()
    conn.close()

    if not team_members:
        await message.answer(
            "👥 <b>Команда Sonata VPN</b>\n\n"
            "<blockquote>❌ В вашей команде пока нет ни одного администратора или амбассадора.</blockquote>\n"
            "Вы можете назначить их с помощью команды:\n<code>/setrole [ID] [admin/ambassador]</code>",
            parse_mode="HTML"
        )
        return

    # Разделяем сотрудников по спискам
    admins_list = []
    ambassadors_list = []

    for member in team_members:
        tg_id = member[0]
        username = f"@{member[1]}" if member[1] and member[1] != "Unknown" else "<i>Нет юзернейма</i>"
        role = member[2]
        gifts_count = member[3] if member[3] is not None else 0
        gens_count = member[4] if member[4] is not None else 0

        if role == "admin":
            admins_list.append(f"• 👤 ID: <code>{tg_id}</code> | {username}\n  └ 📊 Выдано подписок (/gift): <b>{gifts_count} шт.</b>")
        elif role == "ambassador":
            ambassadors_list.append(f"• 👤 ID: <code>{tg_id}</code> | {username}\n  └ 📊 Создано промокодов (/gen): <b>{gens_count} шт.</b>")

    # Сборка финального сообщения
    report_text = "👑 <b>Управление командой Sonata VPN</b>\n\n"

    # Секция Администраторов (Красная плашка)
    report_text += "🔴 <b>АДМИНИСТРАТОРЫ (Управление подписками):</b>\n"
    if admins_list:
        # Упаковываем весь список админов в один фиолетовый блок цитаты
        report_text += "<blockquote>" + "\n\n".join(admins_list) + "</blockquote>\n\n"
    else:
        report_text += "<blockquote><i>Администраторы не назначены</i></blockquote>\n\n"

    # Секция Амбассадоров (Оранжевая плашка)
    report_text += "🟠 <b>АМБАССАДОРЫ (Управление промокодами):</b>\n"
    if ambassadors_list:
        # Упаковываем весь список амбассадоров в один фиолетовый блок цитаты
        report_text += "<blockquote>" + "\n\n".join(ambassadors_list) + "</blockquote>\n\n"
    else:
        report_text += "<blockquote><i>Амбассадоры не назначены</i></blockquote>\n\n"

    report_text += (
        "💡 <i>Чтобы снять права и аннулировать безлимитный VPN сотрудника, используйте команду:</i>\n"
        "<code>/demote [ID]</code>"
    )

    await message.answer(report_text, parse_mode="HTML")






from aiogram import types, F
from aiogram.filters import Command

# Вспомогательный словарь для красивого вывода ролей
ROLE_NAMES = {
    "admin": "🛡️ Администратор | Staff",
    "ambassador": "✨ Амбассадор | Partner",
    "user": "👤 Обычный пользователь"
}

from aiogram import types
from aiogram.filters import Command

@dp.message(F.text.startswith("/panel"), IsCreator())
async def creator_panel_help(message: types.Message):
    """Справка по управлению ботом и партнерской программой для Создателя"""
    
    help_text = (
        "👑 <b>ПАНЕЛЬ УПРАВЛЕНИЯ ВЛАДЕЛЬЦА (CREATOR)</b>\n"
        "───────────────────────────────\n\n"
        
        "ℹ️ <i>Используйте команды ниже для полного контроля над ролями, промокодами, лимитами и партнерской системой бота. All операции выполняются по Telegram ID.</i>\n\n"
        
        "👥 <b>УПРАВЛЕНИЕ РОЛЯМИ И КОМАНДОЙ</b>\n"
        "├ <code>/setrole [ID] admin</code> — Назначить Администратора (Staff)\n"
        "├ <code>/setrole [ID] ambassador</code> — Назначить Амбассадора\n"
        "├ <code>/setpartner [ID]</code> — 🟣 Назначить <b>Партнера</b> (Бизнес-программа)\n"
        "├ <code>/demote [ID]</code> — Разжаловать до статуса обычного Пользователя\n"
        "└ <code>/team</code> — Посмотреть актуальный список Админов, Амбассадоров и Партнеров\n\n"
        
        "🟣 <b>ПАРТНЕРСКАЯ СИСТЕМА И ВЫВОДЫ</b>\n"
        "├ <code>/panel_partner</code> — Открыть бизнес-панель (просмотр баланса, ссылок и квестов)\n"
        "└ <i>💡 Заявки на партнерство и запросы выплат (на карты/CryptoBot) приходят интерактивными плашками прямо вам в ЛС с кнопками мгновенного аппрува.</i>\n\n"
        
        "🎫 <b>ГЕНЕРАЦИЯ ПРОМОКОДОВ (/gen)</b>\n"
        "├ <code>/gen [дни] [код]</code> — Одноразовый промокод\n"
        "├ <code>/gen [дни] [код] 0</code> — Бесконечный по использованиям промокод\n"
        "└ <code>/gen [дни] [код] [лимит]</code> — Ограниченный на X человек промокод\n\n"
        
        "⚙️ <b>СЕРВИСНЫЕ И МАРКЕТИНГОВЫЕ КОМАНДЫ</b>\n"
        "├ <code>/send</code>(TG ID) — Запустить массовую рассылку сообщений пользователям или написать пользователю лично\n"
        "├ <code>/set_limit [ID] [кол-во]</code> — Изменить лимит одновременных устройств пользователю\n"
        "├ <code>/start_promo</code> — Объявить о начале глобальной акции (скидки 30%)\n"
        "├ <code>/find_user [username]</code> — 🔍 Найти информацию о клиенте по юзернейму пользователя\n"
        "├ <code>/status_db</code> — Узнать статус Базы Данных\n"
        "├ <code>/top</code> — Список людей которые привели больше всех рефераллов\n"
        "└ <code>/update_servers</code> - Обновить сервера у всех пользователей\n\n"

        "🟣 <b>ПАРТНЕРСКАЯ СИСТЕМА И ВЫВОДЫ</b>\n"
        "├ <code>/panel_partner</code> — Открыть бизнес-панель (просмотр баланса, ссылок и квестов)\n"
        "├ <code>/setbalance [ID] [сумма]</code> — 🔥 Изменить (начислить/списать) баланс партнера вручную\n"
        "└ <i>💡 Заявки на партнерство и запросы выплат (на карты/CryptoBot) приходят интерактивными плашками прямо вам в ЛС с кнопками мгновенного аппрува.</i>\n\n"
    )

    await message.answer(help_text, parse_mode="HTML")




@dp.message(F.text.startswith("/setrole"), IsCreator())
async def handle_set_role(message: types.Message):
    parts = message.text.split()
    
    if len(parts) < 3:
        await message.answer(
            "⚠️ <b>Неверный формат команды!</b>\n"
            "Используйте: <code>/setrole [ID_пользователя] [admin/ambassador]</code>",
            parse_mode="HTML"
        )
        return

    try:
        target_user_id = int(parts[1])
        requested_role = parts[2].strip().lower()

        if requested_role not in ["admin", "ambassador"]:
            await message.answer("❌ <b>Ошибка:</b> Допустимые роли только: <code>admin</code> или <code>ambassador</code>")
            return

        # Проверяем наличие юзера в вашей локальной БД
        user_in_db = get_user_from_db(target_user_id)
        if not user_in_db:
            await message.answer(
                f"❌ <b>Пользователь с ID <code>{target_user_id}</code> не найден в базе данных!</b>\n"
                f"Он должен хотя бы раз запустить бота через /start."
            )
            return

        # 1. Записываем новую роль в SQLite3
        set_user_role(target_user_id, requested_role)
        
        # Уведомляем админа о начале синхронизации
        await message.answer(f"⏳ Роль изменена. Синхронизирую безлимитную подписку на серверах X-UI для {target_user_id}...")

        # 2. Вызываем функцию безлимита на серверах и локально (наша прошлая функция)
        granted = await grant_infinity_access_for_staff(target_user_id)
        if not granted:
            await message.answer("⚠️ Роль выдана, но безлимит применился не на всех серверах. Подробности в логах [STAFF] / [RENEW].")


        # Выводим красивый ответ в зависимости от выданной роли
        if requested_role == "admin":
            role_report = "<blockquote>🔴 НАЗНАЧЕН: АДМИНИСТРАТОР\n⚙️ Статус: Доступ к /gift и /revoke открыт\n♾️ Подписка: Активирован безлимит</blockquote>"
            user_notify = "🔴 <b>Внимание!</b> Создатель назначил вас Администратором. Вам доступно управление подписками через /gift и /revoke, а также выдан безлимитный VPN!"
        else:
            role_report = "<blockquote>🟠 НАЗНАЧЕН: АМБАССАДОР\n⚙️ Статус: Доступ к /gen и /delpromo открыт\n♾️ Подписка: Активирован безлимит</blockquote>"
            user_notify = "🟠 <b>Внимание!</b> Создатель назначил вас Амбассадором. Вам доступно управление промокодами через /gen и /delpromo, а также выдан безлимитный VPN!"

        await message.answer(
            f"👑 <b>Права пользователя успешно обновлены!</b>\n\n"
            f"{role_report}",
            parse_mode="HTML"
        )
        
        # Отправляем уведомление самому пользователю
        try:
            await message.bot.send_message(chat_id=target_user_id, text=user_notify, parse_mode="HTML")
        except Exception:
            pass

    except ValueError:
        await message.answer("❌ <b>Ошибка:</b> Telegram ID должен состоять только из цифр!")




@dp.message(F.text.startswith("/demote"), IsCreator())
async def handle_demote_user(message: types.Message):
    """Полное снятие прав и возвращение к роли обычного юзера"""
    parts = message.text.split()
    
    if len(parts) < 2:
        await message.answer(
            "⚠️ <b>Неверный формат команды!</b>\n"
            "Используйте: <code>/demote [ID_пользователя]</code>",
            parse_mode="HTML"
        )
        return

    try:
        target_user_id = int(parts[1])

        user_in_db = get_user_from_db(target_user_id)
        if not user_in_db:
            await message.answer(f"❌ Пользователь с ID <code>{target_user_id}</code> не найден в БД.")
            return

        # Возвращаем дефолтную роль 'user'
        set_user_role(target_user_id, "user")
        
        await message.answer(f"⏳ Разжалую пользователя {target_user_id}. Отзываю безлимитную подписку со всех серверах X-UI...")

        # 2. Вызываем вашу родную функцию аннулирования подписки (она отключит в панели и сбросит expiry_time в 0)
        is_revoked = await revoke_vpn_subscription(target_user_id)
        try:
            conn = sqlite3.connect(DB_PATH, timeout=30.0)
            conn.execute("UPDATE users SET device_limit = ? WHERE user_id = ?", (DEFAULT_DEVICE_LIMIT, target_user_id))
            conn.commit(); conn.close()
            if user_in_db[3]:
                await send_sub_to_website(user_in_db[3], "", 0, device_limit=DEFAULT_DEVICE_LIMIT)
        except Exception as e:
            logging.error(f"[STAFF] Не удалось сбросить лимит устройств {target_user_id}: {e}")


        if is_revoked:
            status_vpn = "🟢 Успешно отключен везде и обнулен"
        else:
            status_vpn = "⚠️ Роль снята, но в панелях X-UI пользователь не найден (возможно, удален ранее)"

        # Вывод красивого фиолетового отчета для вас
        await message.answer(
            f"🔨 <b>Пользователь разжалован!</b>\n\n"
            f"<blockquote>👤 Пользователь: {target_user_id}\n"
            f"🏷️ Текущая роль: Обычный пользователь\n"
            f"🔴 Доступ: Административные привилегии отозваны</blockquote>",
            parse_mode="HTML"
        )

        try:
            await message.bot.send_message(
                chat_id=target_user_id,
                text="⚠️ Ваш административный статус в боте был аннулирован Создателем. Вы переведены в режим обычного пользователя."
            )
        except Exception:
            pass

    except ValueError:
        await message.answer("❌ <b>Ошибка:</b> Telegram ID должен состоять только из цифр!")


#-----с пользователями и создание---



def get_user_comprehensive(search_term):
    """
    Ищет пользователя по ID или Юзернейму с полной очисткой ввода.
    """
    import sqlite3
    # Подставьте ваш точный DB_PATH
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    cursor = conn.cursor()
    
    # Очищаем ввод: убираем пробелы и символ @, если пользователь его ввел
    clean_term = str(search_term).strip().replace("@", "")
    
    if clean_term.isdigit():
        # Если только цифры — ищем строго по целому числу user_id
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (int(clean_term),))
    else:
        # Иначе ищем по юзернейму (в нижнем или обычном регистре в зависимости от записи в вашей БД)
        cursor.execute("SELECT * FROM users WHERE username = ?", (clean_term,))
        
    row = cursor.fetchone()
    conn.close()
    return row


import datetime
import time
from aiogram.filters import CommandObject, Command
from aiogram import types

@dp.message(Command("find_user"))
async def find_user_universal_cmd(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer(
            "⚠️ <b>Ошибка использования команды!</b>\n\n"
            "Пишите так: <code>/find_user юзернейм_или_ID</code>\n"
            "Примеры:\n"
            "• <code>/find_user exm512</code>\n"
            "• <code>/find_user @exm512</code>\n"
            "• <code>/find_user 396022610</code>", 
            parse_mode="HTML"
        )
        return

    raw_input = command.args.strip()
    
    # Ищем запись в базе данных
    db_row = get_user_comprehensive(raw_input)
    
    if db_row:
        # Раскладываем строго по колонкам со скриншота:
        uid = db_row[0]
        username = db_row[1]
        github_raw_url = db_row[3]
        expiry_timestamp = db_row[4]
        role = str(db_row[5]).strip()
        actions_gift = db_row[6]
        actions_gen = db_row[7]
        saved_os = db_row[8]
        saved_app = db_row[9]
        device_limit = db_row[10]
        active_devices = db_row[11] if len(db_row) > 11 else 0

        # Красивое отображение юзернейма
        username_display = f"@{username}" if username and str(username).lower() != "null" else "Не установлен"
        
        # Форматирование даты окончания подписки
        try:
            if expiry_timestamp and int(expiry_timestamp) > 0:
                expiry_date = datetime.datetime.fromtimestamp(int(expiry_timestamp)).strftime('%d.%m.%Y %H:%M')
            else:
                expiry_date = "Нет активной подписки ❌"
        except Exception:
            expiry_date = "Не определена"

        # Начало формирования текста ответа
        text = (
            f"🔍 <b>Пользователь найден!</b>\n\n"
            f"🆔 <b>Telegram ID:</b> <code>{uid}</code>\n"
            f"👤 <b>Юзернейм:</b> {username_display}\n"
            f"👑 <b>Текущая роль:</b> <code>{role}</code>\n"
            f"📅 <b>Подписка до:</b> {expiry_date}\n"
            f"🔗 <b>Хэш ссылки (github_raw_url):</b> <code>{github_raw_url if github_raw_url else 'NULL'}</code>\n\n"
            f"📊 <b>Параметры сессии устройства:</b>\n"
            f" OS: <code>{saved_os if saved_os else 'Не выбрана'}</code>\n"
            f" App: <code>{saved_app if saved_app else 'Не выбрано'}</code>\n"
            f"📱 Слоты устройств: <code>{active_devices}</code> из <code>{device_limit}</code>\n"
        )

        # ДИНАМИЧЕСКИЙ БЛОК: Выводим спец-поля, только если роль отличная от рядового 'user'
        if role != "user":
            text += "\n⚙️ <b>Статистика прав (Админ/Амбассадор):</b>\n"
            text += f"🎁 Выдано подписок (actions_gift): <code>{actions_gift}</code>\n"
            text += f"🎫 Создано промокодов (actions_gen): <code>{actions_gen}</code>\n"

        await message.answer(text, parse_mode="HTML")
    else:
        await message.answer(
            f"❌ Пользователь со значением <b>{raw_input}</b> отсутствует в базе данных бота.\n"
            f"Проверьте правильность написания ID или юзернейма.",
            parse_mode="HTML"
        )








import asyncio
from aiogram import types
from aiogram.filters import Command

@dp.message(Command("top"))
async def cmd_top_inviters(message: types.Message):
    # Отправляем предварительное сообщение, так как запросы имен из TG API могут занять пару секунд
    loading_msg = await message.answer("📊 <b>Загрузка рейтинга лидеров...</b>", parse_mode="HTML")
    
    # Получаем данные из БД за последние 30 дней
    top_data = get_monthly_top_inviters(limit=10)
    
    if not top_data:
        await loading_msg.edit_text("📊 Топ приглашающих за месяц:\n\nПока никто никого не пригласил. Будьте первыми!")
        return

    text = "🏆 <b>ТОП-10 лидеров по приглашениям за 30 дней</b>\n\n"
    
    # Иконки для первых трех мест
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    
    for index, row in enumerate(top_data, start=1):
        inviter_id, username, count = row
        
        # --- ПОЛУЧЕНИЕ НАСТОЯЩЕГО ИМЕНИ ИЗ TELEGRAM ---
        try:
            # Запрашиваем информацию о чате пользователя напрямую у Telegram
            chat_info = await message.bot.get_chat(inviter_id)
            # Берем имя (First Name). Если у человека есть фамилия, можно сделать f"{chat_info.first_name} {chat_info.last_name or ''}"
            display_name = chat_info.first_name
        except Exception:
            # Если бот не смог достучаться до API (юзер удален/заблокировал бота), используем старый username или заглушку
            display_name = f"@{username}" if username and username != "Unknown" else "Пользователь"

        # Создаем красивое текстовое упоминание (работает для всех, даже если нет @username)
        # При клике на имя откроется профиль человека
        user_mention = f'<a href="tg://user?id={inviter_id}">{display_name}</a>'
        
        # Определяем эмодзи места (медаль или просто цифра)
        place_emoji = medals.get(index, f"<code>{index}.</code>")
        
        # Склоняем слово "человек" в зависимости от количества
        if count % 10 == 1 and count % 100 != 11:
            word = "человек"
        else:
            word = "человек(а)"
            
        text += f"{place_emoji} {user_mention} — <b>{count}</b> {word}\n"
        # Небольшая микропауза, чтобы Telegram API не выдал ошибку Flood Wait при частых запросах get_chat
        await asyncio.sleep(0.1)
        
    text += "\n\n<i>Зовите друзей по своей реферальной ссылке и поднимайтесь в рейтинге!</i>"
    
    # Редактируем сообщение о загрузке на финальный красивый топ
    try:
        await loading_msg.edit_text(text, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        # Если вдруг редактирование не сработало, просто отправляем новым сообщением
        await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)






@dp.message(Command("gen"), IsAmbassador())
async def handle_generate_promo(message: types.Message):
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            "Использование:\n"
            "• Одноразовый: <code>/gen [дни] [код]</code>\n"
            "• Бесконечный: <code>/gen [дни] [код] 0</code>\n"
            "• Лимитированный: <code>/gen [дни] [код] [кол-во_человек]</code>",
            parse_mode="HTML"
        )
        return

    try:
        days = int(parts[1])
        custom_code = parts[2].strip().upper() if len(parts) > 2 else None
        max_uses = int(parts[3]) if len(parts) > 3 else 1

        result_code = generate_new_promocode(days, custom_code, max_uses, message.from_user.id)

        if result_code == "EXISTS":
            await message.answer("❌ Такой кастомный промокод уже существует в базе данных!")
            return

        conn = sqlite3.connect(DB_PATH)
        conn.cursor().execute("UPDATE users SET actions_gen = actions_gen + 1 WHERE user_id = ?", (message.from_user.id,))
        conn.commit()
        conn.close()

        if max_uses == 0:
            uses_text = "♾ Без ограничений (каждый юзер по 1 разу)"
        elif max_uses == 1:
            uses_text = "👤 Одноразовый (для 1 человека)"
        else:
            uses_text = f"👥 Ограниченный (для {max_uses} разных человек)"

        await message.answer(
            f"🎟 <b>Промокод успешно создан!</b>\n\n"
            f"🔑 Код: <code>{result_code}</code>\n"
            f"⏳ Срок: <b>{days} дней</b>\n"
            f"📊 Лимит активаций: <b>{uses_text}</b>\n\n"
            f"<i>Вы можете передать его пользователям.</i>",
            parse_mode="HTML"
        )
    except ValueError:
        await message.answer("❌ Ошибка: количество дней и лимит активаций должны быть целыми числами.")





@dp.message(PromoStates.waiting_for_promo, F.text)
async def handle_promo_text_activation(message: types.Message, state: FSMContext):
    promo_code = message.text.strip().upper()
    user_id = message.from_user.id
    username = message.from_user.username or f"user_{user_id}"

    await state.clear()
    logging.info(f"🔍 [ПРОМО] Пользователь {user_id} ввел промокод: {promo_code}")

    db_result = activate_promo_in_db(promo_code, user_id)
    logging.info(f"🔍 [ПРОМО] Результат activate_promo_in_db: {db_result}")

    if db_result == "NOT_FOUND":
        await message.answer("❌ <b>Такого промокода не существует.</b>", parse_mode="HTML")
        return
    elif db_result == "ALREADY_USED":
        await message.answer("❌ <b>Этот промокод больше не активен.</b>", parse_mode="HTML")
        return
    elif db_result == "YOU_ALREADY_USED":
        await message.answer("❌ <b>Вы уже активировали этот промокод ранее!</b>", parse_mode="HTML")
        return

    days_to_add = db_result
    if not isinstance(days_to_add, int) or days_to_add <= 0:
        logging.error(f"⚠️ Некорректное значение дней: {db_result}")
        await message.answer("❌ Внутренняя ошибка базы данных.")
        return

    status_msg = await message.answer(f"🔄 Промокод принят!\nНачисляю {days_to_add} дней подписки и обновляю сервера...")

    ok = await apply_subscription_extension(user_id, username, days_to_add)

    user_data = get_user_from_db(user_id)
    try:
        updated_expiry = int(user_data[4]) if (user_data and len(user_data) > 4 and user_data[4] is not None) else 0
    except (ValueError, TypeError):
        updated_expiry = 0
    expiry_date = dt.datetime.fromtimestamp(updated_expiry).strftime('%d.%m.%Y в %H:%M') if updated_expiry > 0 else "Не определена"

    text = (
        f"🎉 <b>Промокод успешно активирован!</b>\n\n"
        f"➕ Начислено: <b>{days_to_add} дней</b>\n"
        f"📅 Новая дата окончания: <b>{expiry_date}</b>"
    )
    if not ok:
        text += ("\n\n⚠️ <i>Часть серверов обновилась с задержкой. Если VPN не подключается — "
                 "нажмите «Подключиться» ещё раз или напишите в поддержку.</i>")
    try:
        await status_msg.edit_text(text, parse_mode="HTML")
    except Exception:
        await message.answer(text, parse_mode="HTML")





@dp.message(Command("delpromo"), IsAmbassador())
async def handle_delete_promo(message: types.Message):
    
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            "⚠️ <b>Пожалуйста, укажите промокод для удаления!</b>\n\n"
            "Пример использования:\n<code>/delpromo SONATA-A1B2C3D4</code>", 
            parse_mode="HTML"
        )
        return
        
    promo_code = parts[1].strip().upper()
    
    # Вызываем функцию удаления из БД
    is_deleted = delete_promocode_from_db(promo_code)
    
    if is_deleted:
        await message.answer(
            f"🗑 <b>Промокод успешно удален!</b>\n\n"
            f"🔑 Код: <code>{promo_code}</code>\n"
            f"❌ Больше никто не сможет его активировать.", 
            parse_mode="HTML"
        )
    else:
        await message.answer(
            f"❌ <b>Ошибка:</b> Промокод <code>{promo_code}</code> не найден в базе данных.", 
            parse_mode="HTML"
        )







UPD_DEFAULT_TEXT = (
    "🔄 <b>Серверы Sonata VPN обновлены</b>\n\n"
    "Мы обновили список серверов. Откройте VPN-приложение и обновите подписку "
    "(значок обновления рядом с ней), чтобы получить свежие настройки.\n\n"
    "Если что-то не подключается — напишите в поддержку, поможем."
)
_UPD_LOCK = asyncio.Lock()
_UPD_JOBS: dict = {}


def _upd_active_users():
    """[(user_id, username, expiry, заблокировал_бота)] — только с активной подпиской."""
    conn = _ret_db()   # гарантирует наличие таблицы user_meta
    try:
        return conn.execute(
            "SELECT u.user_id, u.username, CAST(u.expiry_time AS INTEGER), COALESCE(m.blocked, 0) "
            "FROM users u LEFT JOIN user_meta m ON m.user_id = u.user_id "
            "WHERE CAST(u.expiry_time AS INTEGER) > ? AND COALESCE(u.is_bot, 0) = 0",
            (int(time.time()),)
        ).fetchall()
    finally:
        conn.close()


def _upd_mark_blocked(user_id: int):
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO user_meta (user_id) VALUES (?)', (user_id,))
        conn.execute('UPDATE user_meta SET blocked = 1 WHERE user_id = ?', (user_id,))
        conn.commit()
    finally:
        conn.close()


def _upd_notice_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Инструкция", url=RET_GUIDE_URL)],
        [InlineKeyboardButton(text="🆘 Поддержка", url=RET_SUPPORT_URL)],
    ])


@dp.message(Command("update_servers"))
async def admin_update_servers(message: types.Message, command: CommandObject):
    if message.from_user.id != ADMIN_ID:
        return
    if _UPD_LOCK.locked():
        await message.answer("⏳ Обновление или рассылка уже выполняется — дождитесь завершения.")
        return
    custom_text = (command.args or "").strip()

    async with _UPD_LOCK:
        try:
            users = await asyncio.to_thread(_upd_active_users)
        except Exception as e:
            logging.error(f"[UPDATE] Ошибка чтения БД: {e}", exc_info=True)
            await message.answer(f"❌ Ошибка чтения БД: <code>{e}</code>", parse_mode="HTML")
            return
        if not users:
            await message.answer("ℹ️ Нет пользователей с активной подпиской.")
            return

        total = len(users)
        status = await message.answer(f"🚀 Обновляю конфиги: 0 / {total}")
        ok_cnt, failed, streak, last_edit, aborted = 0, [], 0, 0.0, False

        for i, (uid, uname, expiry, _blocked) in enumerate(users, 1):
            try:
                res = await asyncio.wait_for(
                    renew_vpn_subscription_flexible(int(uid), 0, uname or "", set_absolute_expiry=int(expiry)),
                    timeout=180)
            except Exception as e:
                logging.error(f"[UPDATE] {uid}: {type(e).__name__}: {e}")
                res = False
            if res:
                ok_cnt += 1
                streak = 0
            else:
                failed.append(uid)
                streak += 1
                if streak >= 5:
                    aborted = True
                    break
            if time.time() - last_edit > 4:
                last_edit = time.time()
                try:
                    await status.edit_text(f"🚀 Обновляю конфиги: {i} / {total}\n✅ {ok_cnt}  ❌ {len(failed)}")
                except Exception:
                    pass
            await asyncio.sleep(0.3)

        if aborted:
            await status.edit_text(
                f"🛑 <b>Остановлено:</b> 5 пользователей подряд не обновились — похоже, панели недоступны.\n"
                f"Обновлено до остановки: <b>{ok_cnt}</b>. Рассылка не предлагается. "
                f"Проверьте панели и запустите /update_servers снова.", parse_mode="HTML")
            return

        failed_txt = ""
        if failed:
            failed_txt = "\n⚠️ Не обновились: " + ", ".join(f"<code>{x}</code>" for x in failed[:15]) \
                         + (f" и ещё {len(failed) - 15}" if len(failed) > 15 else "")
        await status.edit_text(
            f"✅ <b>Обновление серверов завершено</b>\nУспешно: <b>{ok_cnt}</b> из {total}{failed_txt}",
            parse_mode="HTML")

        # ---- запрос подтверждения рассылки ----
        notify_count = sum(1 for u in users if not u[3])
        blocked_count = total - notify_count
        text = custom_text or UPD_DEFAULT_TEXT
        job = secrets.token_hex(4)
        _UPD_JOBS[job] = {"text": text}
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Отправить ({notify_count})", callback_data=f"upd:send:{job}")],
            [InlineKeyboardButton(text="👁 Тест мне", callback_data=f"upd:test:{job}")],
            [InlineKeyboardButton(text="❌ Не отправлять", callback_data=f"upd:skip:{job}")],
        ])
        await message.answer(
            f"📣 <b>Уведомить пользователей об обновлении?</b>\n\n"
            f"С активной подпиской: <b>{total}</b>\n"
            f"Получат сообщение: <b>{notify_count}</b>\n"
            f"Пропущены (заблокировали бота): <b>{blocked_count}</b>\n\n"
            f"<b>Текст:</b>\n<blockquote>{text}</blockquote>",
            reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("upd:"))
async def admin_update_servers_decision(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("❌ Нет прав.", show_alert=True)
        return
    try:
        _, action, job = callback.data.split(":", 2)
    except ValueError:
        await callback.answer()
        return

    if action == "test":
        data = _UPD_JOBS.get(job)
        if not data:
            await callback.answer("Задание устарело. Запустите /update_servers заново.", show_alert=True)
            return
        try:
            await bot.send_message(ADMIN_ID, data["text"], parse_mode="HTML", reply_markup=_upd_notice_kb())
            await callback.answer("Тест отправлен вам в чат.")
        except Exception as e:
            await callback.answer(f"Не удалось отправить тест: {e}", show_alert=True)
        return

    if action == "skip":
        _UPD_JOBS.pop(job, None)
        await callback.answer("Отклонено.")
        try:
            await callback.message.edit_text("❌ Рассылка об обновлении серверов отклонена. Пользователям ничего не отправлено.")
        except Exception:
            pass
        return

    if action != "send":
        await callback.answer()
        return

    if _UPD_LOCK.locked():
        await callback.answer("Уже выполняется.", show_alert=True)
        return
    data = _UPD_JOBS.pop(job, None)     # pop = защита от двойного нажатия
    if not data:
        await callback.answer("Задание устарело (бот перезапускался). Запустите /update_servers заново.", show_alert=True)
        return
    await callback.answer("Запускаю рассылку…")

    async with _UPD_LOCK:
        users = await asyncio.to_thread(_upd_active_users)
        recipients = [int(u[0]) for u in users if not u[3]]
        total = len(recipients)
        sent = blocked_new = failed = 0
        last_edit = 0.0
        try:
            await callback.message.edit_text(f"📤 Рассылка: 0 / {total}")
        except Exception:
            pass

        for i, uid in enumerate(recipients, 1):
            for attempt in (1, 2):
                try:
                    await bot.send_message(uid, data["text"], parse_mode="HTML",
                                           reply_markup=_upd_notice_kb(), disable_notification=True)
                    sent += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                    if attempt == 2:
                        failed += 1
                except TelegramForbiddenError:
                    _upd_mark_blocked(uid)
                    blocked_new += 1
                    break
                except TelegramBadRequest as e:
                    m = str(e).lower()
                    if "chat not found" in m or "deactivated" in m or "blocked" in m:
                        _upd_mark_blocked(uid)
                        blocked_new += 1
                    else:
                        failed += 1
                        logging.warning(f"[UPDATE-NOTIFY] {uid}: {e}")
                    break
                except Exception as e:
                    failed += 1
                    logging.warning(f"[UPDATE-NOTIFY] {uid}: {type(e).__name__}: {e}")
                    break
            if time.time() - last_edit > 4:
                last_edit = time.time()
                try:
                    await callback.message.edit_text(f"📤 Рассылка: {i} / {total}")
                except Exception:
                    pass
            await asyncio.sleep(0.06)

        try:
            await callback.message.edit_text(
                f"✅ <b>Рассылка завершена</b>\n\n"
                f"Доставлено: <b>{sent}</b>\n"
                f"Заблокировали бота (помечены, больше не получают рассылки): <b>{blocked_new}</b>\n"
                f"Другие ошибки: <b>{failed}</b>", parse_mode="HTML")
        except Exception:
            pass









# ---------- 3. Безлимит для admin / ambassador ----------
STAFF_INF_EXPIRY = 4070908800   # 2099-01-01 00:00 UTC
STAFF_DEVICE_LIMIT = 999


async def grant_infinity_access_for_staff(user_id: int) -> bool:
    """Безлимитная подписка (до 2099) + безлимит устройств (999) для admin/ambassador.
    Даже если какая-то панель недоступна, БД и сайт всё равно получают 2099 и 999."""
    user_data = get_user_from_db(user_id)
    username = user_data[1] if (user_data and len(user_data) > 1 and user_data[1]) else ""
    panels_ok = False
    try:
        # 1. Лимит устройств в БД — до продления, чтобы сайт сразу получил 999
        conn = sqlite3.connect(DB_PATH, timeout=30.0)
        conn.execute("UPDATE users SET device_limit = ? WHERE user_id = ?", (STAFF_DEVICE_LIMIT, user_id))
        conn.commit()
        conn.close()

        # 2. Срок 2099 на всех панелях + пересборка конфига
        panels_ok = bool(await renew_vpn_subscription_flexible(
            user_id, 0, username, set_absolute_expiry=STAFF_INF_EXPIRY))

        # 3. Страховка: в БД точно 2099 и 999, даже если renew не дошёл до записи
        fresh = get_user_from_db(user_id)
        try:
            db_exp = int(fresh[4]) if (fresh and fresh[4] is not None) else 0
        except (ValueError, TypeError):
            db_exp = 0
        if fresh and db_exp != STAFF_INF_EXPIRY:
            add_or_update_user(user_id, username, expiry_time=STAFF_INF_EXPIRY, device_limit=STAFF_DEVICE_LIMIT)
            fresh = get_user_from_db(user_id)

        # 4. Закрепляем срок и лимит на сайте
        if fresh and len(fresh) > 3 and fresh[3]:
            payload = base64.b64encode((fresh[2] or "").strip().encode('utf-8')).decode('utf-8')
            await send_sub_to_website(fresh[3], payload, STAFF_INF_EXPIRY, device_limit=STAFF_DEVICE_LIMIT)

        asyncio.create_task(sync_user_to_miniapp(user_id))
        logging.info(f"[STAFF] Безлимит для {user_id}: панели ok={panels_ok}")
        return panels_ok
    except Exception as e:
        logging.error(f"[STAFF] Ошибка выдачи безлимита {user_id}: {e}", exc_info=True)
        return False
        
        



# ---------- 3. Безлимит для admin / ambassador ----------
STAFF_INF_EXPIRY = 4070908800   # 2099-01-01 00:00 UTC
STAFF_DEVICE_LIMIT = 999


async def grant_infinity_access_for_staff(user_id: int) -> bool:
    """Безлимитная подписка (до 2099) + безлимит устройств (999) для admin/ambassador.
    Даже если какая-то панель недоступна, БД и сайт всё равно получают 2099 и 999."""
    user_data = get_user_from_db(user_id)
    username = user_data[1] if (user_data and len(user_data) > 1 and user_data[1]) else ""
    panels_ok = False
    try:
        # 1. Лимит устройств в БД — до продления, чтобы сайт сразу получил 999
        conn = sqlite3.connect(DB_PATH, timeout=30.0)
        conn.execute("UPDATE users SET device_limit = ? WHERE user_id = ?", (STAFF_DEVICE_LIMIT, user_id))
        conn.commit()
        conn.close()

        # 2. Срок 2099 на всех панелях + пересборка конфига
        panels_ok = bool(await renew_vpn_subscription_flexible(
            user_id, 0, username, set_absolute_expiry=STAFF_INF_EXPIRY))

        # 3. Страховка: в БД точно 2099 и 999, даже если renew не дошёл до записи
        fresh = get_user_from_db(user_id)
        try:
            db_exp = int(fresh[4]) if (fresh and fresh[4] is not None) else 0
        except (ValueError, TypeError):
            db_exp = 0
        if fresh and db_exp != STAFF_INF_EXPIRY:
            add_or_update_user(user_id, username, expiry_time=STAFF_INF_EXPIRY, device_limit=STAFF_DEVICE_LIMIT)
            fresh = get_user_from_db(user_id)

        # 4. Закрепляем срок и лимит на сайте
        if fresh and len(fresh) > 3 and fresh[3]:
            payload = base64.b64encode((fresh[2] or "").strip().encode('utf-8')).decode('utf-8')
            await send_sub_to_website(fresh[3], payload, STAFF_INF_EXPIRY, device_limit=STAFF_DEVICE_LIMIT)

        asyncio.create_task(sync_user_to_miniapp(user_id))
        logging.info(f"[STAFF] Безлимит для {user_id}: панели ok={panels_ok}")
        return panels_ok
    except Exception as e:
        logging.error(f"[STAFF] Ошибка выдачи безлимита {user_id}: {e}", exc_info=True)
        return False








async def apply_subscription_extension(user_id: int, username: str, days_to_add: int) -> bool:
    """Продлевает подписку на days_to_add дней на всех оплаченных серверах.
    Вся работа делается в renew_vpn_subscription_flexible (Bearer-токен для 3x-ui, flow, inbound_id,
    пересборка конфига, запись в БД и на сайт). Возвращает True, если панели обновились и конфиг собран."""
    user_data = get_user_from_db(user_id)
    try:
        cur_exp = int(user_data[4]) if (user_data and len(user_data) > 4 and user_data[4] is not None) else 0
    except (ValueError, TypeError):
        cur_exp = 0

    # у безлимитных (staff, год 2099 и т.п.) срок не двигаем
    if cur_exp > int(time.time()) + 3000 * 86400:
        logging.info(f"[PROMO] У {user_id} безлимитная подписка — срок не меняю")
        return True

    try:
        ok = await renew_vpn_subscription_flexible(user_id, int(days_to_add), username or "")
    except Exception as e:
        logging.error(f"[PROMO] renew упал для {user_id}: {e}", exc_info=True)
        return False

    if not ok:
        logging.warning(f"[PROMO] Дни для {user_id} записаны в БД, но панели обновились не полностью (см. логи [RENEW])")
    return bool(ok)



def _panel_resp_ok(status: int, text: str) -> bool:
    if status != 200:
        return False
    try:
        return bool(json.loads(text).get("success", False))
    except Exception:
        return True


async def _panel_fetch_inbound(session, srv, headers, base_url, is_3x):
    if is_3x:
        async with session.get(f"{base_url}/panel/api/inbounds/list/", headers=headers, timeout=10) as resp:
            res_json = json.loads(await resp.text())
        return next((i for i in (res_json.get("obj") or []) if i.get("id") == srv['inbound_id']), None)
    async with session.get(f"{base_url}/panel/api/inbounds/get/{srv['inbound_id']}", headers=headers, timeout=10) as resp:
        res_json = json.loads(await resp.text())
    return res_json.get("obj")


def _panel_find_client(inbound_obj, user_id, email_for_panel):
    if not inbound_obj:
        return None
    raw = inbound_obj.get("settings")
    settings = raw if isinstance(raw, dict) else (json.loads(raw) if raw else {})
    for c in settings.get("clients", []):
        if str(c.get("tgId", "")) == str(user_id) or str(c.get("email", "")) == email_for_panel:
            return c
    return None


async def renew_vpn_subscription_flexible(user_id: int, days: int, username: str = "", set_absolute_expiry: int = None):
    """Продлевает подписку на days дней на всех серверах. Если задан set_absolute_expiry —
    ставит ровно эту дату (unix-секунды) вместо расчёта. Возвращает True, если хотя бы одна панель
    обновилась и конфиг собран."""
    user_data = get_user_from_db(user_id)
    try:
        current_expiry_seconds = int(user_data[4]) if (user_data and len(user_data) > 4 and user_data[4] is not None) else 0
    except (ValueError, TypeError):
        current_expiry_seconds = 0

    now_s = int(time.time())
    if set_absolute_expiry is not None:
        new_expiry_seconds = int(set_absolute_expiry)
    elif current_expiry_seconds > now_s:
        new_expiry_seconds = current_expiry_seconds + days * 86400
    else:
        new_expiry_seconds = now_s + days * 86400
    new_expiry_ms = new_expiry_seconds * 1000

    jar = aiohttp.CookieJar(unsafe=True)
    connector = aiohttp.TCPConnector(ssl=False)
    servers_ok = 0

    async with aiohttp.ClientSession(connector=connector, cookie_jar=jar) as session:
        for srv in SERVERS:
            if srv["id"] == "fi_1":
                continue
            try:
                token_raw = (srv.get("api_token") or "").strip()
                is_3x = srv.get("version") == "3x-ui" or bool(token_raw)
                srv_flow = srv.get("flow", "")
                email_for_panel = f"{srv['country_flag']}_{srv['country_name']}_#{user_id}".replace(" ", "_")
                email_in_url = urllib.parse.quote(email_for_panel, safe="")

                panel_url = srv['panel_url'].rstrip('/')
                base_path = srv['base_path'].strip('/')
                base_url = f"{panel_url}/{base_path}" if base_path else panel_url

                headers = {"Accept": "application/json"}
                if is_3x:
                    headers["Authorization"] = f"Bearer {token_raw}"
                else:
                    async with session.post(f"{base_url}/login",
                                            data={"username": srv['panel_user'], "password": srv['panel_password']},
                                            timeout=10) as resp:
                        await resp.text()

                current_client = _panel_find_client(
                    await _panel_fetch_inbound(session, srv, headers, base_url, is_3x), user_id, email_for_panel)

                if not current_client:
                    logging.info(f"[RENEW] Клиент {user_id} не найден на {srv['id']} — создаю")
                    await get_vpn_config_clean(user_id, username)
                    current_client = _panel_find_client(
                        await _panel_fetch_inbound(session, srv, headers, base_url, is_3x), user_id, email_for_panel)

                if not current_client:
                    logging.error(f"[RENEW] Не удалось найти/создать клиента {user_id} на {srv['id']}")
                    continue

                client_uuid = current_client.get("id")
                sub_id = current_client.get("subId") or secrets.token_hex(16)

                if is_3x:
                    update_url = f"{base_url}/panel/api/clients/update/{email_in_url}"
                    headers["Content-Type"] = "application/json; charset=utf-8"
                    payload = {
                        "client": {
                            "email": email_for_panel,
                            "totalGB": int(current_client.get("totalGB", 0) or 0),
                            "expiryTime": int(new_expiry_ms),
                            "tgId": int(user_id) if str(user_id).isdigit() else 0,
                            "limitIp": int(current_client.get("limitIp", 2) or 0),
                            "limitHwid": int(current_client.get("limitHwid", 0) or 0),
                            "enable": True,
                            "id": client_uuid,
                            "flow": srv_flow,
                            "subId": sub_id
                        },
                        "inboundIds": [int(srv['inbound_id'])]
                    }
                    async with session.post(update_url, headers=headers, json=payload, timeout=10) as r:
                        txt = await r.text()
                        ok = _panel_resp_ok(r.status, txt)
                        logging.info(f"[RENEW] {srv['id']} 3x-ui: HTTP={r.status} ok={ok} ответ={txt[:160]}")
                else:
                    update_url = f"{base_url}/panel/api/inbounds/updateClient/{client_uuid}"
                    headers["Content-Type"] = "application/x-www-form-urlencoded"
                    client_payload = {
                        "id": client_uuid,
                        "email": email_for_panel,
                        "limitIp": int(current_client.get("limitIp", 2) or 0),
                        "totalGB": int(current_client.get("totalGB", 0) or 0),
                        "expiryTime": int(new_expiry_ms),
                        "enable": True,
                        "tgId": user_id,
                        "subId": sub_id,
                        "alterId": 0,
                        "flow": srv_flow
                    }
                    client_data = {"id": str(srv['inbound_id']),
                                   "settings": json.dumps({"clients": [client_payload]}, ensure_ascii=False)}
                    async with session.post(update_url, headers=headers, data=client_data, timeout=10) as r:
                        txt = await r.text()
                        ok = _panel_resp_ok(r.status, txt)
                        logging.info(f"[RENEW] {srv['id']} x-ui: HTTP={r.status} ok={ok} ответ={txt[:160]}")

                if ok:
                    servers_ok += 1
            except Exception as e:
                logging.error(f"[RENEW] Ошибка на сервере {srv['id']} для {user_id}: {e}", exc_info=True)
                continue

    # ---- Пересборка конфига + БД + сайт ----
    vless_links = []
    try:
        vless_links, _ = await get_vpn_config_clean(user_id, username)
    except Exception as e:
        logging.error(f"[RENEW] get_vpn_config_clean упал для {user_id}: {e}", exc_info=True)

    if vless_links:
        combined_configs = "\n".join(vless_links)
    else:
        # панели не ответили — НЕ затираем рабочий конфиг пустым
        combined_configs = (user_data[2] if (user_data and len(user_data) > 2 and user_data[2]) else "")
        logging.error(f"[RENEW] Для {user_id} не получено ни одной ссылки — оставляю прежний конфиг")

    sub_id_db = "e" + hashlib.md5(str(user_id).encode()).hexdigest()[:15]
    real_username = username or (user_data[1] if (user_data and len(user_data) > 1 and user_data[1]) else "")
    try:
        add_or_update_user(user_id, real_username, combined_configs, sub_id_db, new_expiry_seconds)
        base64_payload = base64.b64encode(combined_configs.strip().encode('utf-8')).decode('utf-8')
        await send_sub_to_website(sub_id_db, base64_payload, new_expiry_seconds)
    except Exception as db_err:
        logging.error(f"[RENEW] Ошибка записи в БД/сайт для {user_id}: {db_err}")
        try:
            add_or_update_user(user_id, real_username, None, None, new_expiry_seconds)
        except Exception:
            pass

    return servers_ok > 0 and bool(vless_links)


async def renew_vpn_subscription(user_id: int) -> bool:
    """
    Стандартная функция продления подписки на 30 дней для платежной системы ЮKassa.
    Итерируется по всем серверам из SERVERS, рассчитывает время, 
    активирует клиентов и обновляет локальную БД Amvera вместе с сайтом.
    """
    try:
        logging.info(f"💳 [ЮKassa] Получено уведомление об оплате. Запуск продления на 30 дней для ID: {user_id}")
        
        # Получаем имя пользователя из БД, чтобы не затереть его при обновлении
        user_data = get_user_from_db(user_id)
        username = user_data[0] if (user_data and len(user_data) > 0) else ""
        
        # Вызываем нашу универсальную функцию гибкого продления на 30 дней
        success = await renew_vpn_subscription_flexible(user_id=user_id, days=30, username=username)
        
        if success:
            logging.info(f"✅ [ЮKassa] Подписка для пользователя {user_id} успешно продлена на 30 дней на всех серверах.")
            return True
        else:
            logging.error(f"❌ [ЮKassa] Ошибка при вызове гибкого продления для пользователя {user_id}.")
            return False
            
    except Exception as e:
        logging.error(f"⚠️ Критическая ошибка внутри renew_vpn_subscription (ЮKassa) для {user_id}: {e}", exc_info=True)
        return False








async def revoke_vpn_subscription(user_id: int) -> bool:
    """
    Аннулирует подписку на всех серверах из SERVERS (старая x-ui и новая 3x-ui):
    отключает клиента и сбрасывает срок в локальной БД.
    """
    jar = aiohttp.CookieJar(unsafe=True)
    connector = aiohttp.TCPConnector(ssl=False)

    any_server_updated = False
    had_errors = False

    def _is_ok(status: int, text: str) -> bool:
        if status != 200:
            return False
        try:
            return bool(json.loads(text).get("success", False))
        except Exception:
            return True  # 200 и не JSON — считаем успехом

    try:
        async with aiohttp.ClientSession(connector=connector, cookie_jar=jar) as session:
            for srv in SERVERS:
                if srv["id"] == "fi_1":
                    continue

                try:
                    token_raw = (srv.get("api_token") or "").strip()
                    is_3x = srv.get("version") == "3x-ui" or bool(token_raw)

                    email_for_panel = f"{srv['country_flag']}_{srv['country_name']}_#{user_id}".replace(" ", "_")
                    email_in_url = urllib.parse.quote(email_for_panel, safe="")  # '#' и эмодзи нельзя класть в URL как есть

                    panel_url = srv['panel_url'].rstrip('/')
                    base_path = srv['base_path'].strip('/')
                    base_url = f"{panel_url}/{base_path}" if base_path else panel_url

                    headers = {"Accept": "application/json"}

                    # 1. Авторизация
                    if is_3x:
                        headers["Authorization"] = f"Bearer {token_raw}"
                        # первый запрос, чтобы панель выдала сессионную куку
                        async with session.get(f"{base_url}/panel/api/inbounds/list/", headers=headers, timeout=10) as resp:
                            await resp.text()
                    else:
                        async with session.post(
                            f"{base_url}/login",
                            data={"username": srv['panel_user'], "password": srv['panel_password']},
                            timeout=10
                        ) as resp:
                            await resp.text()

                    # 2. Получаем инбаунд
                    if is_3x:
                        async with session.get(f"{base_url}/panel/api/inbounds/list/", headers=headers, timeout=10) as resp:
                            res_json = json.loads(await resp.text())
                        if not res_json.get("success"):
                            logging.error(f"[REVOKE] {srv['id']}: не удалось получить список инбаундов")
                            had_errors = True
                            continue
                        inbound_obj = next((i for i in res_json.get("obj", []) if i.get("id") == srv['inbound_id']), None)
                    else:
                        async with session.get(f"{base_url}/panel/api/inbounds/get/{srv['inbound_id']}", headers=headers, timeout=10) as resp:
                            res_json = json.loads(await resp.text())
                        if not res_json.get("success"):
                            logging.error(f"[REVOKE] {srv['id']}: не удалось получить инбаунд")
                            had_errors = True
                            continue
                        inbound_obj = res_json.get("obj")

                    if not inbound_obj:
                        logging.error(f"[REVOKE] {srv['id']}: инбаунд {srv['inbound_id']} не найден")
                        had_errors = True
                        continue

                    raw_settings = inbound_obj.get("settings")
                    settings = raw_settings if isinstance(raw_settings, dict) else (json.loads(raw_settings) if raw_settings else {})
                    clients = settings.get("clients", [])

                    current_client = None
                    for c in clients:
                        if str(c.get("tgId", "")) == str(user_id) or str(c.get("email", "")) == email_for_panel:
                            current_client = c
                            break

                    if not current_client:
                        logging.warning(f"[REVOKE] Клиент {user_id} не найден на {srv['id']} — пропуск")
                        continue

                    client_uuid = current_client['id']
                    past_expiry = 1  # прошедшее время = подписка закончилась

                    # 3. Отключение клиента
                    if is_3x:
                        update_url = f"{base_url}/panel/api/clients/update/{email_in_url}"
                        headers["Content-Type"] = "application/json; charset=utf-8"
                        payload = {
                            "client": {
                                "email": current_client.get("email", email_for_panel),
                                "totalGB": int(current_client.get("totalGB", 0) or 0),
                                "expiryTime": past_expiry,
                                "tgId": int(user_id) if str(user_id).isdigit() else 0,
                                "limitIp": int(current_client.get("limitIp", 2) or 0),
                                "limitHwid": int(current_client.get("limitHwid", 0) or 0),
                                "enable": False,
                                "id": client_uuid,
                                "flow": current_client.get("flow", ""),
                                "subId": current_client.get("subId", "")
                            },
                            "inboundIds": [int(srv['inbound_id'])]
                        }
                        async with session.post(update_url, headers=headers, json=payload, timeout=10) as r:
                            update_text = await r.text()
                            ok = _is_ok(r.status, update_text)
                            logging.info(f"[REVOKE] {srv['id']} 3x-ui: HTTP={r.status}, ответ={update_text[:200]}")
                    else:
                        update_url = f"{base_url}/panel/api/inbounds/updateClient/{client_uuid}"
                        headers["Content-Type"] = "application/x-www-form-urlencoded"
                        client_data = {
                            "id": str(srv['inbound_id']),
                            "settings": json.dumps({
                                "clients": [{
                                    "id": client_uuid,
                                    "email": current_client.get("email", email_for_panel),
                                    "limitIp": int(current_client.get("limitIp", 2) or 0),
                                    "totalGB": int(current_client.get("totalGB", 0) or 0),
                                    "expiryTime": past_expiry,
                                    "enable": False,
                                    "tgId": user_id,
                                    "subId": current_client.get("subId", ""),
                                    "flow": current_client.get("flow", "")
                                }]
                            }, ensure_ascii=False)
                        }
                        async with session.post(update_url, headers=headers, data=client_data, timeout=10) as r:
                            update_text = await r.text()
                            ok = _is_ok(r.status, update_text)
                            logging.info(f"[REVOKE] {srv['id']} x-ui: HTTP={r.status}, ответ={update_text[:200]}")

                    if ok:
                        logging.info(f"[REVOKE] Клиент {user_id} отключён на {srv['id']}")
                        any_server_updated = True
                    else:
                        logging.error(f"[REVOKE] {srv['id']} вернул ошибку: {update_text[:300]}")
                        had_errors = True

                except Exception as srv_err:
                    logging.error(f"[REVOKE] Ошибка на сервере {srv['id']}: {srv_err}", exc_info=True)
                    had_errors = True
                    continue

        # Хоть где-то отключили, либо ошибок не было (клиента просто нигде нет) — обнуляем БД
        if any_server_updated or not had_errors:
            user_data = get_user_from_db(user_id)
            current_username = user_data[1] if (user_data and len(user_data) > 1) else ""
            add_or_update_user(user_id, current_username, expiry_time=0)
            logging.info(f"[REVOKE] Локальная подписка {user_id} обнулена.")
            return True

        return False

    except Exception as e:
        logging.error(f"Критическая ошибка в revoke_vpn_subscription: {e}", exc_info=True)
        return False




@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: types.PreCheckoutQuery):
    # Одобряем платеж со стороны бота
    await pre_checkout_query.answer(ok=True)










from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
import logging

# Замените на ID вашего канала (обязательно с @ для публичных или -100... для приватных)
CHANNEL_ID = "@Sonata_Information" 

async def check_user_subscription(bot: Bot, user_id: int) -> bool:
    """
    Проверяет, подписан ли пользователь на обязательный канал.
    Возвращает True, если подписан, и False, если нет.
    """
    # Создатель, Администраторы и Амбассадоры проходят без проверок
    if user_id == ADMIN_ID:
        return True
        
    user_data = get_user_from_db(user_id)
    if user_data and len(user_data) > 5 and user_data[5] in ["admin", "ambassador"]:
        return True

    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        # Разрешенные статусы: участник, администратор, создатель канала
        if member.status in ["member", "administrator", "creator"]:
            return True
        return False
    except TelegramBadRequest as e:
        # Если бот не добавлен в канал как администратор, он не сможет проверить подписку
        logging.error(f"Ошибка проверки подписки: бот не является админом в канале {CHANNEL_ID}. Ошибка: {e}")
        return True  # Пропускаем пользователя, чтобы бот не завис из-за ошибки админа
    except Exception as ex:
        logging.error(f"Критическая ошибка при проверке подписки: {ex}")
        return True






@dp.message(Command("start_promo"))
async def start_promo_command(message: types.Message, bot: Bot):
    # 1. Проверка прав администратора
    if message.from_user.id != ADMIN_ID:
        return
        
    # 2. Фиксируем акцию на 24 часа в базе данных
    set_promo_discount(hours=24)
    
    await message.answer("✅ <b>Акция на 24 часа зафиксирована в БД!</b>\nНачинаю рассылку по пользователям...")
    
    # 3. Текст рекламного сообщения
    promo_text = (
        "🎉 <b>Внимание! Действует временная скидка!</b> 🎉\n\n"
        "Ровно на <b>24 часа</b> мы снижаем цены на все варианты!\n\n"
        "🔥 Скидка <b>30%</b> уже активирована в меню покупки и применится автоматически.\n\n"
        "Успейте продлить доступ по самой выгодной цене, пока таймер акции не истек! Скидка закроется ровно через сутки."
    )

    
    # 4. Выгружаем реальные ID всех пользователей из БД
    try:
        all_users = get_all_users_ids() 
    except Exception as db_error:
        logging.error(f"Ошибка при запросе пользователей из БД: {db_error}")
        await message.answer("❌ Ошибка при получении пользователей из базы данных.")
        return

    # 5. Цикл рассылки с защитой от флуд-бана Telegram
    success_count = 0
    blocked_count = 0
    
    for uid in all_users:
        try:
            await bot.send_message(chat_id=uid, text=promo_text, parse_mode="HTML")
            success_count += 1
            await asyncio.sleep(0.05) # Пауза, чтобы не спамить серверы Telegram слишком быстро
        except Exception as e:
            # Сюда залетают те, кто заблокировал бота или удалил аккаунт
            blocked_count += 1
            
    await message.answer(
        f"📢 <b>Рассылка успешно завершена!</b>\n\n"
        f"✅ Успешно доставлено: <b>{success_count}</b>\n"
        f"🚫 Бот заблокирован пользователями: <b>{blocked_count}</b>"
    )






# --- Клавиатуры ---
def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Подключиться", callback_data="connect", style=ButtonStyle.PRIMARY)], 
        [InlineKeyboardButton(text="👤 Личный кабинет", callback_data="cabinet", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton(text="💳 Купить подписку", callback_data="buy_menu", style=ButtonStyle.SUCCESS)],
        [InlineKeyboardButton(text="🎟 Активировать промокод", callback_data="enter_promo")],
        [InlineKeyboardButton(text="📖 Информация и поддержка", callback_data="info")]
    ])


def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]
    ])

# --- Хендлеры ---



# Секунды в 3 днях
#THREE_DAYS_SECONDS = 3 * 24 * 3600


#@dp.message(Command("start"))
#async def cmd_start(message: types.Message, command: CommandObject = None):
#    user_id = message.from_user.id
#    username = message.from_user.username or f"user_{user_id}"

    # === ШАГ 0: МГНОВЕННЫЙ ОТВЕТ ПОЛЬЗОВАТЕЛЮ ===
#    loading_msg = await message.answer("⏳ <b>Загрузка...</b>", parse_mode="HTML")


    # === ШАГ 0.1: НАСТРОЙКА КНОПКИ MINI APP (Open) В УГЛУ ЭКРАНА ===
#    try:
        # Формируем правильную ссылку с явным GET-параметром ?tg_id=
#        personal_miniapp_url = f"https://sn-go.ru/miniapp?tg_id={uid}"

#        await bot.set_chat_menu_button(
#            chat_id=message.chat.id,
#            menu_button=MenuButtonWebApp(
#                text="Open",  # Текст на синей кнопке в углу экрана
#                web_app=WebAppInfo(url=personal_miniapp_url)
#            )
#        )
#        logging.info(f"✅ [MINI APP] Кнопка MenuButtonWebApp успешно привязана к ссылке для пользователя {uid}")
#    except Exception as e:
#        logging.error(f"❌ [MINI APP ERROR] Ошибка установки Menu Button для пользователя {uid}: {e}")

    # === 🔥 ШАГ 0.2: ПРЯМАЯ И ПРИНУДИТЕЛЬНАЯ ВЫГРУЗКА ДАННЫХ ИЗ SQLITE НА САЙТ ===
#    try:
        # Подключаемся напрямую к локальному файлу базы вашего Docker-бота
        # Если в контейнере путь к базе другой, поменяйте '/app/users.db' на ваш рабочий путь
#        with sqlite3.connect('/app/users.db') as conn:
#            conn.row_factory = sqlite3.Row  # Позволяет обращаться к колонкам по их именам
#            cursor = conn.cursor()
            
            # Делаем точный запрос к вашей таблице users на основе вашего скриншота структуры
#            cursor.execute(
#                "SELECT username, vpn_config, expiry_time, github_raw_url FROM users WHERE user_id = ?", 
#                (uid,)
#            )
#            row = cursor.fetchone()
            
#            if row:
#                username_str = row['username'] if row['username'] else f"User_{uid}"
#                vpn_config_str = row['vpn_config'] if row['vpn_config'] else ""
#                expiry_time_int = int(row['expiry_time']) if row['expiry_time'] else 0
#                github_raw_url_str = row['github_raw_url'] if row['github_raw_url'] else ""

#               logging.info(f"🛰 [DB READ] Данные юзера {uid} успешно прочитаны из локального users.db. Отправляем POST на сайт...")

                # Вызываем вашу сетевую функцию aiohttp отправки данных на PHP-сайт
                # ВНИМАНИЕ: Обязательно передаем github_raw_url пятым аргументом!
#                await sync_user_to_miniapp(
#                    user_id=uid,
#                    username=username_str,
#                    vpn_config=vpn_config_str,
#                    expiry_time=expiry_time_int,
#                    github_raw_url=github_raw_url_str
#                )
#            else:
#                logging.warning(f"⚠️ [AUTO SYNC] Пользователь {uid} нажал /start, но его еще нет в таблице users базы данных бота.")
                
#    except Exception as sync_err:
        # Если база заблокирована или путь неверный — мы гарантированно увидим причину в логах!
#       logging.error(f"❌ [CRITICAL SYNC ERROR] Не удалось принудительно выгрузить данные юзера {uid}: {sync_err}")



    
    # 1. Проверяем наличие пользователя в БД ДО каких-либо действий
#    existing_user = get_user_from_db(user_id)
#    is_new_user = existing_user is None
    
#    ref_bonus_text = ""
    
    # =========================================================================
    # 🔥 МОДЕРНИЗИРОВАННАЯ ДЕНЕЖНАЯ ПАРТНЕРСКАЯ ПРОГРАММА (28% / 9%)
    # =========================================================================
#    if command and command.args and command.args.startswith("p") and is_new_user:
#        try:
#            partner_1st = int(command.args[1:])  # Отрезаем букву "p", получаем ID партнера 1-го уровня
            
#            if partner_1st != user_id:
#                # Проверяем, существует ли такой партнер в основной базе данных
#                partner_data = get_user_from_db(partner_1st)
#                if partner_data:
#                    conn = sqlite3.connect(DB_PATH)
#                    cursor = conn.cursor()
#                    
#                    # 🔥 Ищем партнера 2-го уровня (кто пригласил нашего партнера 1-го уровня)
#                    cursor.execute("SELECT partner_id FROM partner_refs WHERE user_id = ?", (partner_1st,))
#                    parent_row = cursor.fetchone()
#                    partner_2nd = parent_row[0] if parent_row else None
#                    
#                    # Жестко фиксируем денежную связку: Новичок -> Партнер 1 (28%) -> Партнер 2 (9%)
#                    cursor.execute(
#                        "INSERT OR IGNORE INTO partner_refs (user_id, partner_id, sub_partner_id) VALUES (?, ?, ?)",
#                        (user_id, partner_1st, partner_2nd)
#                    )
#                    
#                    # В фоне увеличиваем счетчик приглашенных пользователей у партнера 1-го уровня
#                    cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_1st,))
#                    cursor.execute("UPDATE partner_stats SET referrals_count = referrals_count + 1 WHERE partner_id = ?", (partner_1st,))
#                    
#                    # Если есть партнер 2-го уровня, увеличиваем ему счетчик субпартнеров в фоне
#                    if partner_2nd:
#                        cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_2nd,))
#                        cursor.execute("UPDATE partner_stats SET sub_partners_count = sub_partners_count + 1 WHERE partner_id = ?", (partner_2nd,))
#                    
#                    # 💥 КВЕСТ НА БЕЗЛИМИТ: Проверяем, набрал ли партнер 10 приглашенных
#                    cursor.execute("SELECT referrals_count, quest_claimed FROM partner_stats WHERE partner_id = ?", (partner_1st,))
#                    quest_row = cursor.fetchone()
#                    
#                    if quest_row and quest_row[0] >= 10 and quest_row[1] == 0:
#                        # Помечаем квест как выполненный
#                        cursor.execute("UPDATE partner_stats SET quest_claimed = 1 WHERE partner_id = ?", (partner_1st,))
#                        conn.commit()
#                        
#                        # Начисляем вечный безлимит партнеру (Ставим expiry до 2060 года и 999 устройств)
#                        eternal_timestamp = 2840000000
#                        p_role = partner_data[5] if len(partner_data) > 5 else "user"
#                        p_username = partner_data[1] if len(partner_data) > 1 else f"user_{partner_1st}"
#                        
#                        add_or_update_user(partner_1st, p_username, expiry_time=eternal_timestamp, role=p_role, device_limit=999)
#                        await renew_vpn_subscription_flexible(partner_1st, 99999)
#                        
#                        try:
#                            await message.bot.send_message(
#                                chat_id=partner_1st,
#                                text="🔥 <b>Цель достигнута!</b>\n\n"
#                                     "<blockquote>Вы привели 10 платящих пользователей!\n"
#                                     "🎁 Вам автоматически активирована <b>БЕЗЛИМИТНАЯ подписка на VPN</b> без ограничения по устройствам! Спасибо за работу! 🚀</blockquote>",
#                                parse_mode="HTML"
#                            )
#                        except Exception:
#                            pass
#                    else:
#                        conn.commit()
                    
#                    conn.close()
#                    logging.info(f"🔗 [ПАРТНЕРКА ФОН] Новый пользователь {user_id} привязан к денежному партнеру {partner_1st}")
#        except Exception as p_err:
#            logging.error(f"Ошибка в фоновом партнерском блоке /start: {p_err}")

    # =========================================================================
    # 🎁 КЛИЕНТСКАЯ РЕФЕРАЛКА НА ДНИ (ref123) С ЗАЩИТОЙ ОТ НАЧИСЛЕНИЯ ПАРТНЕРАМ
    # =========================================================================
#    elif command and command.args and command.args.startswith("ref") and is_new_user:
#        try:
#            inviter_id = int(command.args.replace("ref", ""))
#            if inviter_id != user_id:
#                inviter_data = get_user_from_db(inviter_id)
#                if inviter_data:
                    # Узнаем роль пригласившего
#                    inviter_role = inviter_data[5] if len(inviter_data) > 5 else "user"
#                    inviter_username = inviter_data[1] if len(inviter_data) > 1 else f"user_{inviter_id}"
                    
                    # 🔥 ПРОВЕРКА: Если пригласивший — партнер или админ, ДНИ ЕМУ НЕ ДАЕМ
#                    if inviter_role in ["partner", "ambassador", "admin", "creator"]:
#                        logging.info(f"🚫 [РЕФ СИСТЕМА] Партнеру {inviter_id} не начислены 3 дня, так как он на денежной программе.")
                        
                        # Но новичку (клиенту) 3 дня всё равно даем, чтобы была мотивация переходить!
#                        add_or_update_user(user_id, username, expiry_time=int(time.time() + THREE_DAYS_SECONDS))
#                        await renew_vpn_subscription_flexible(user_id, 3)
                        
#                        ref_bonus_text = (
#                            f"<blockquote>🎉 <b>Вам начислен приветственный бонус!</b>\n"
#                            f"🎁 Подарочные <b>3 дня подписки</b> уже активированы.</blockquote>\n\n"
#                        )
#                    else:
                        # СТАНДАРТНАЯ ЛОГИКА ОБОИМ (если пригласивший — обычный юзер)
#                        try: inviter_old_expiry = int(inviter_data[4]) if inviter_data[4] is not None else 0
#                        except (ValueError, TypeError): inviter_old_expiry = 0
                        
#                        current_time = int(time.time())
#                        if inviter_old_expiry > current_time:
#                            new_expiry_timestamp = inviter_old_expiry + THREE_DAYS_SECONDS
#                        else:
#                            new_expiry_timestamp = current_time + THREE_DAYS_SECONDS

#                        add_or_update_user(inviter_id, inviter_username, expiry_time=new_expiry_timestamp, role=inviter_role)
#                        await renew_vpn_subscription_flexible(inviter_id, 3)

                        # Уведомление обычному юзеру
#                        try:
#                            await message.bot.send_message(
#                                chat_id=inviter_id,
#                                text=f"🤝 <b>Новый реферал!</b>\n\n"
#                                     f"<blockquote>Пользователь @{username} зарегистрировался по вашей ссылке.\n"
#                                     f"🎁 Вам начислено: <b>+3 дня подписки</b>!</blockquote>",
#                                parse_mode="HTML"
#                            )
#                        except Exception: pass

                        # Выдача дней новичку
#                        add_or_update_user(user_id, username, expiry_time=int(time.time() + THREE_DAYS_SECONDS))
#                        await renew_vpn_subscription_flexible(user_id, 3)
                        
#                        ref_bonus_text = (
#                            f"<blockquote>🎉 <b>Вам начислен реферальный бонус!</b>\n"
#                            f"🎁 Подарочные <b>3 дня подписки</b> уже активированы.</blockquote>\n\n"
#                        )

#                    try: add_referral_connection(inviter_id, user_id)
#                    except Exception: pass 
#        except (ValueError, TypeError): pass


    # 3. Финализация регистрации в основной БД
#    if is_new_user and not ref_bonus_text:
#        add_or_update_user(user_id, username, expiry_time=0)
#    elif not is_new_user:
#        try: old_expiry = int(existing_user[4]) if existing_user[4] is not None else 0
#        except (ValueError, TypeError): old_expiry = 0
#        add_or_update_user(user_id, username, expiry_time=old_expiry, role=existing_user[5])

    # === ШАГ 4: УДАЛЕНИЕ СООБЩЕНИЯ О ЗАГРУЗКЕ ===
#    try: await loading_msg.delete()
#    except Exception: pass

#    # 5. Отправка главного сообщения (видео)
#    final_caption = f"{ref_bonus_text}{text1}"
#    await message.answer_video(
#        video=VIDEO_MAIN,  
#        caption=final_caption,
#        reply_markup=main_kb(), 
#        parse_mode="HTML",
#        message_effect_id="5046509860389126442"
#    )





import time
import random
import logging
import sqlite3
from aiogram import types, F
from aiogram.filters import Command, CommandObject
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import WebAppInfo, MenuButtonWebApp

# Набор смайликов животных для капчи
ANIMAL_MAP = {
    "🐶": "Собака", "🐱": "Кошка", "🐭": "Мышь", "🐹": "Хомяк",
    "🐰": "Кролик", "🦊": "Лиса", "🐻": "Медведь", "🐼": "Панда",
    "🦁": "Лев", "🐯": "Тигр", "🐨": "Коала", "🐸": "Лягушка",
    "🐵": "Обезьяна", "🐔": "Курица", "🐧": "Пингвин", "🐦": "Птица",
    "🦆": "Утка", "🦅": "Орел", "🦉": "Сова", "🦇": "Летучая мышь"
}
THREE_DAYS_SECONDS = 3 * 24 * 3600

@dp.message(Command("start"))
async def cmd_start(message: types.Message, command: CommandObject = None):
    user_id = message.from_user.id
    username = message.from_user.username or f"user_{user_id}"

    # === ШАГ 0: МГНОВЕННЫЙ ОТВЕТ ПОЛЬЗОВАТЕЛЮ ===
    loading_msg = await message.answer("⏳ <b>Загрузка...</b>", parse_mode="HTML")

# === MINI APP: кнопка Open + выгрузка профиля на сайт (в фоне, /start не тормозит) ===
    async def _miniapp_start_sync(uid: int, uname: str, chat_id: int):
        # 1) Кнопка Open. Ссылка без ?tg_id=: сайт сам определяет юзера по подписи Telegram
        try:
            await message.bot.set_chat_menu_button(
                chat_id=chat_id,
                menu_button=MenuButtonWebApp(text="Open", web_app=WebAppInfo(url="https://sn-go.ru/miniapp"))
            )
        except Exception as e:
            logging.error(f"❌ [MINI APP] Не удалось поставить кнопку Open для {uid}: {e}")

        # 2) Выгрузка данных из БД бота на сайт
        try:
            conn = sqlite3.connect(DB_PATH, timeout=30.0)   # DB_PATH уже есть в боте, '/app/users.db' не нужен
            conn.row_factory = sqlite3.Row
            try:
                row = conn.execute(
                    "SELECT username, vpn_config, expiry_time, github_raw_url FROM users WHERE user_id = ?",
                    (uid,)
                ).fetchone()
            finally:
                conn.close()

            if row:
                await sync_user_to_miniapp(
                    user_id=uid,
                    username=row["username"] or uname,
                    vpn_config=row["vpn_config"] or "",
                    expiry_time=int(row["expiry_time"] or 0),
                    github_raw_url=row["github_raw_url"] or ""
                )
            else:
                logging.warning(f"⚠️ [AUTO SYNC] {uid} нажал /start, но его ещё нет в таблице users")
        except Exception as sync_err:
            logging.error(f"❌ [MINI APP SYNC] Не удалось выгрузить данные {uid}: {sync_err}")

    asyncio.create_task(_miniapp_start_sync(user_id, username, message.chat.id))



    
    # 1. Проверяем наличие пользователя в БД ДО каких-либо действий
    existing_user = get_user_from_db(user_id)
    is_new_user = existing_user is None
    ads_tracker.track_start(user_id, command.args if command else None, is_new_user)
    
    # === ЕСЛИ ПОЛЬЗОВАТЕЛЬ СТАРЫЙ: СРАЗУ ВЫДАЕМ МЕНЮ БЕЗ КАПЧИ ===
    if not is_new_user:
        try: old_expiry = int(existing_user[4]) if existing_user[4] is not None else 0
        except (ValueError, TypeError): old_expiry = 0
        add_or_update_user(user_id, username, expiry_time=old_expiry, role=existing_user[5])
        
        try: await loading_msg.delete()
        except Exception: pass



        # 2. Формируем текст сообщения
        text1 = (
            "<a href='https://sn-go.ru/Instruktion'>&#8203;</a>"
            "<b>👋 Привет, добро пожаловать в наш VPN-сервис</b>\n\n"
            "<blockquote>"
            "🖥️ Доступны <b>Белые Списки</b> и серверы разных стран для стабильного обхода блокировок."
            "</blockquote>\n\n"
            "📖 <b>Выберите действие ниже:</b>"
        )

        # 3. Отправляем видео с текстом в caption
        await send_screen(message.chat.id, "main", text1, main_kb(), effect=True)
        return


    # === ЕСЛИ ПОЛЬЗОВАТЕЛЬ НОВЫЙ: УДАЛЯЕМ ЗАГЛУШКУ И ГЕНЕРИРУЕМ КАПЧУ ===
    try: await loading_msg.delete()
    except Exception: pass

    ref_arg = command.args if (command and command.args) else "none"
    if await tg_widgets.send_captcha_widget(message.chat.id, user_id, ref_arg):
        return


    random_animals = random.sample(list(ANIMAL_MAP.keys()), 4)
    correct_animal = random.choice(random_animals)
    correct_name = ANIMAL_MAP[correct_animal]

    # Сохраняем входящий реф-аргумент (если его нет, пишем 'none')
    ref_arg = command.args if (command and command.args) else "none"

    kb = InlineKeyboardBuilder()
    for animal in random_animals:
        status = "yes" if animal == correct_animal else "no"
        kb.button(
            text=animal, 
            callback_data=f"captcha:{status}:{ref_arg}"
        )
    kb.adjust(4)

    # Животное выводится только текстом (например: "Выбери животное: Кошка"), сам смайлик удален
    await message.answer(
        f"<b>Добро пожаловать! Пройдите верификацию.</b>\n\n"
        f"Выбери животное: <b>{correct_name}</b>",
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )


# =========================================================================
# 📧 РЕФЕРАЛЫ С ПОДТВЕРЖДЕНИЕМ E-MAIL (защита от накрутки аккаунтов)
#
# Схема:
#   1. Новый пользователь пришёл по ссылке ?start=ref<ID> и прошёл капчу -> запись "pending" (дни НЕ начисляются).
#   2. Он нажимает «Подтвердить почту», вводит e-mail -> бот шлёт 6-значный код.
#   3. Вводит код -> в ОДНОЙ транзакции БД проверяются все условия и запись переходит в "rewarded".
#   4. Только после этого начисляются +3 дня ему и пригласившему (роли partner/ambassador/admin/creator дней не получают).
# Защиты: один e-mail = один аккаунт (с нормализацией gmail-точек и +тегов), одноразовые/временные
# домены блокируются, код хранится только как HMAC-хэш, TTL 10 мин, 5 попыток, кулдаун 60 сек,
# лимиты отправок на пользователя/адрес/сутки, дневной потолок наград на пригласившего,
# награда выдаётся ровно один раз (идемпотентно), срок жизни приглашения 7 дней.
# =========================================================================
import hmac as _hmac
import ssl as _ssl
import smtplib as _smtplib
import html as _html
from email.message import EmailMessage as _EmailMessage
from email.utils import formataddr as _formataddr, make_msgid as _make_msgid, formatdate as _formatdate

# ---------- НАСТРОЙКИ ПОЧТЫ ----------
# 👇 ЗАПОЛНИТЕ ДВЕ ПЕРЕМЕННЫЕ — и подтверждение по e-mail включится САМО (после перезапуска бота).
#    Пока хотя бы одна пустая/неверная — рефералы работают по-старому (дни начисляются сразу).
GMAIL_ADDRESS = "sonata.vpn.services@gmail.com"            # Gmail, с которого будут уходить коды, например: "sonatavpn.noreply@gmail.com"
GMAIL_APP_PASSWORD = "jroicoyvuknthibq"       # 16-значный «пароль приложения» Google, например: "abcd efgh ijkl mnop" (пробелы можно оставлять)
# (можно не править код, а задать переменными окружения GMAIL_ADDRESS и GMAIL_APP_PASSWORD на хостинге)
GMAIL_ADDRESS = (GMAIL_ADDRESS or os.getenv("GMAIL_ADDRESS", "")).strip()
GMAIL_APP_PASSWORD = re.sub(r"\s+", "", (GMAIL_APP_PASSWORD or os.getenv("GMAIL_APP_PASSWORD", "")))

EMAIL_VERIFY_SWITCH = True    # главный рубильник: False — принудительно вернуть старую схему даже при заполненной почте
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465               # SSL
SMTP_USER = GMAIL_ADDRESS
SMTP_PASSWORD = GMAIL_APP_PASSWORD
SMTP_FROM = GMAIL_ADDRESS
SMTP_FROM_NAME = "Sonata VPN"

REF_BONUS_DAYS = 3
EMAIL_CODE_TTL = 10 * 60                 # код живёт 10 минут
EMAIL_CODE_MAX_ATTEMPTS = 5              # неверных вводов до сгорания кода
EMAIL_RESEND_COOLDOWN = 60               # пауза между отправками, сек
EMAIL_MAX_SENDS_PER_HOUR_USER = 3        # писем в час на одного пользователя
EMAIL_MAX_SENDS_PER_DAY_ADDRESS = 3      # писем в сутки на один адрес (даже от разных аккаунтов)
EMAIL_MAX_SENDS_PER_DAY_GLOBAL = 400     # общий потолок в сутки (защита лимитов SMTP-провайдера)
REF_PENDING_TTL = 7 * 24 * 3600          # приглашение действует 7 дней
REF_INVITER_DAILY_CAP = 10               # не более N наград пригласившему за 24 часа
REF_EXEMPT_ROLES = ("partner", "ambassador", "admin", "creator")   # у них денежная программа — дни не начисляем

DISPOSABLE_EMAIL_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "guerrillamail.biz", "sharklasers.com",
    "grr.la", "guerrillamailblock.com", "10minutemail.com", "10minutemail.net", "20minutemail.com", "tempmail.com",
    "temp-mail.org", "temp-mail.io", "tempmail.net", "tempmailo.com", "tempail.com", "yopmail.com", "yopmail.net",
    "yopmail.fr", "trashmail.com", "trashmail.net", "trashmail.de", "getnada.com", "nada.email", "dispostable.com",
    "maildrop.cc", "fakeinbox.com", "mohmal.com", "emailondeck.com", "throwawaymail.com", "mintemail.com",
    "spamgourmet.com", "mailnesia.com", "mailcatch.com", "mytemp.email", "burnermail.io", "discard.email",
    "moakt.com", "moakt.cc", "tmpmail.org", "tmpmail.net", "tmail.ws", "dropmail.me", "emltmp.com", "fexpost.com",
    "inboxkitten.com", "luxusmail.org", "mail.tm", "mailpoof.com", "minuteinbox.com", "owlymail.com", "spambox.us",
    "tempinbox.com", "tempr.email", "temporary-mail.net", "throwam.com", "wegwerfmail.de", "zeroe.ml", "1secmail.com",
    "1secmail.net", "1secmail.org", "etranquil.com", "kzccv.com", "qiott.com", "vjuum.com", "laafd.com", "txcct.com",
    "rteet.com", "esiix.com", "wwjmp.com", "xojxe.com", "yoggm.com", "icznn.com", "ezztt.com", "spamavert.com",
    "rhyta.com", "armyspy.com", "cuvox.de", "dayrep.com", "einrot.com", "fleckens.hu", "gustr.com", "jourrapide.com",
    "superrito.com", "teleworm.us",
}

_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]{1,64}@([a-z0-9\-]+\.)+[a-z]{2,24}$")
_YANDEX_ALIASES = {"ya.ru", "yandex.com", "yandex.by", "yandex.kz", "yandex.ua", "yandex.uz"}


def normalize_email(raw):
    """Возвращает (адрес_для_отправки, нормализованный_ключ) или None, если адрес некорректен."""
    e = (raw or "").strip().lower()
    if len(e) > 254 or " " in e or e.count("@") != 1 or not _EMAIL_RE.match(e):
        return None
    local, domain = e.split("@", 1)
    if ".." in local or local.startswith(".") or local.endswith(".") or ".." in domain or domain.startswith("-"):
        return None
    if domain == "googlemail.com":
        domain = "gmail.com"
    if domain in _YANDEX_ALIASES:
        domain = "yandex.ru"
    key_local = local.split("+", 1)[0]          # name+tag@ -> name@
    if domain == "gmail.com":
        key_local = key_local.replace(".", "")   # n.a.m.e@gmail.com == name@gmail.com
    if not key_local:
        return None
    return e, f"{key_local}@{domain}"


def is_disposable_email(email_norm: str) -> bool:
    domain = email_norm.split("@", 1)[1]
    parts = domain.split(".")
    # проверяем и сам домен, и родительские (x.mailinator.com)
    return any(".".join(parts[i:]) in DISPOSABLE_EMAIL_DOMAINS for i in range(len(parts) - 1))


def mask_email(email: str) -> str:
    local, domain = email.split("@", 1)
    shown = local[:1] if len(local) <= 2 else local[:2]
    return f"{shown}{'*' * max(2, len(local) - len(shown))}@{domain}"


# ---------- БАЗА ДАННЫХ ----------
_RV_READY = False

def _rv_conn():
    global _RV_READY
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    if not _RV_READY:
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS referral_pending (
            referral_id INTEGER PRIMARY KEY,
            inviter_id INTEGER NOT NULL,
            inviter_role TEXT,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            email_norm TEXT,
            verified_at INTEGER,
            rewarded_at INTEGER,
            inviter_rewarded INTEGER NOT NULL DEFAULT 0
        )''')
        cur.execute('''CREATE TABLE IF NOT EXISTS email_verifications (
            user_id INTEGER PRIMARY KEY,
            email TEXT NOT NULL,
            email_norm TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            sent_at INTEGER NOT NULL
        )''')
        cur.execute('''CREATE TABLE IF NOT EXISTS verified_emails (
            email_norm TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            verified_at INTEGER NOT NULL
        )''')
        cur.execute('''CREATE TABLE IF NOT EXISTS email_send_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            email_norm TEXT NOT NULL,
            ts INTEGER NOT NULL
        )''')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_esl_user ON email_send_log(user_id, ts)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_esl_email ON email_send_log(email_norm, ts)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_rp_inviter ON referral_pending(inviter_id, status, rewarded_at)')
        conn.commit()
        _RV_READY = True
    return conn


def rv_create_pending(referral_id: int, inviter_id: int, inviter_role: str) -> bool:
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('INSERT OR IGNORE INTO referral_pending (referral_id, inviter_id, inviter_role, created_at) VALUES (?,?,?,?)',
                    (referral_id, inviter_id, inviter_role or "user", int(time.time())))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def rv_get_pending(user_id: int):
    """Активное (не просроченное) приглашение пользователя или None. Просроченные помечает expired."""
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT inviter_id, inviter_role, created_at, status FROM referral_pending WHERE referral_id = ?', (user_id,))
        row = cur.fetchone()
        if not row or row[3] != 'pending':
            return None
        if int(time.time()) - int(row[2]) > REF_PENDING_TTL:
            cur.execute("UPDATE referral_pending SET status='expired' WHERE referral_id=? AND status='pending'", (user_id,))
            cur.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
            conn.commit()
            return None
        return {"inviter_id": row[0], "inviter_role": row[1], "created_at": row[2]}
    finally:
        conn.close()


def rv_user_is_verified(user_id: int) -> bool:
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM verified_emails WHERE user_id=? LIMIT 1', (user_id,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def rv_send_allowed(user_id: int, email_norm: str):
    """(можно_ли_слать, причина, ждать_секунд). Все лимиты проверяются ДО отправки."""
    now = int(time.time())
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT email_norm FROM verified_emails WHERE email_norm=? AND user_id<>?', (email_norm, user_id))
        if cur.fetchone():
            return False, "email_taken", 0
        cur.execute('SELECT MAX(ts) FROM email_send_log WHERE user_id=?', (user_id,))
        last = cur.fetchone()[0] or 0
        if now - last < EMAIL_RESEND_COOLDOWN:
            return False, "cooldown", EMAIL_RESEND_COOLDOWN - (now - last)
        cur.execute('SELECT COUNT(*) FROM email_send_log WHERE user_id=? AND ts>?', (user_id, now - 3600))
        if cur.fetchone()[0] >= EMAIL_MAX_SENDS_PER_HOUR_USER:
            cur.execute('SELECT MIN(ts) FROM email_send_log WHERE user_id=? AND ts>?', (user_id, now - 3600))
            oldest = cur.fetchone()[0] or now
            return False, "hour_limit", max(1, oldest + 3600 - now)
        cur.execute('SELECT COUNT(*) FROM email_send_log WHERE email_norm=? AND ts>?', (email_norm, now - 86400))
        if cur.fetchone()[0] >= EMAIL_MAX_SENDS_PER_DAY_ADDRESS:
            return False, "address_limit", 0
        cur.execute('SELECT COUNT(*) FROM email_send_log WHERE ts>?', (now - 86400,))
        if cur.fetchone()[0] >= EMAIL_MAX_SENDS_PER_DAY_GLOBAL:
            return False, "global_limit", 0
        return True, "", 0
    finally:
        conn.close()


def _code_hash(user_id: int, email_norm: str, code: str) -> str:
    return _hmac.new(SECRET_KEY.encode("utf-8"), f"{user_id}:{email_norm}:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def rv_issue_code(user_id: int, email: str, email_norm: str) -> str:
    """Создаёт новый код (старый становится недействительным), возвращает код. В БД — только HMAC-хэш."""
    code = f"{secrets.randbelow(10 ** 6):06d}"
    now = int(time.time())
    conn = _rv_conn()
    try:
        conn.execute('INSERT OR REPLACE INTO email_verifications (user_id, email, email_norm, code_hash, expires_at, attempts, sent_at) VALUES (?,?,?,?,?,0,?)',
                     (user_id, email, email_norm, _code_hash(user_id, email_norm, code), now + EMAIL_CODE_TTL, now))
        conn.commit()
    finally:
        conn.close()
    return code


def rv_log_send(user_id: int, email_norm: str):
    conn = _rv_conn()
    try:
        conn.execute('INSERT INTO email_send_log (user_id, email_norm, ts) VALUES (?,?,?)', (user_id, email_norm, int(time.time())))
        conn.commit()
    finally:
        conn.close()


def rv_drop_code(user_id: int):
    conn = _rv_conn()
    try:
        conn.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
        conn.commit()
    finally:
        conn.close()


def rv_get_active_code(user_id: int):
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT email, email_norm, expires_at, attempts FROM email_verifications WHERE user_id=?', (user_id,))
        row = cur.fetchone()
        if not row or int(row[2]) < int(time.time()):
            return None
        return {"email": row[0], "email_norm": row[1], "expires_at": row[2], "attempts": row[3]}
    finally:
        conn.close()


def rv_check_code(user_id: int, code: str):
    """Возвращает ('ok', email_norm) | ('wrong', осталось_попыток) | ('locked', 0) | ('expired', 0) | ('none', 0)."""
    now = int(time.time())
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT email_norm, code_hash, expires_at, attempts FROM email_verifications WHERE user_id=?', (user_id,))
        row = cur.fetchone()
        if not row:
            return "none", 0
        email_norm, stored_hash, expires_at, attempts = row
        if int(expires_at) < now:
            cur.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
            conn.commit()
            return "expired", 0
        if int(attempts) >= EMAIL_CODE_MAX_ATTEMPTS:
            cur.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
            conn.commit()
            return "locked", 0
        if _hmac.compare_digest(stored_hash, _code_hash(user_id, email_norm, code)):
            return "ok", email_norm
        attempts += 1
        if attempts >= EMAIL_CODE_MAX_ATTEMPTS:
            cur.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
            conn.commit()
            return "locked", 0
        cur.execute('UPDATE email_verifications SET attempts=? WHERE user_id=?', (attempts, user_id))
        conn.commit()
        return "wrong", EMAIL_CODE_MAX_ATTEMPTS - attempts
    finally:
        conn.close()


def rv_finalize(user_id: int, email_norm: str) -> dict:
    """Единая транзакция: проверка всех условий + однократная фиксация награды."""
    now = int(time.time())
    conn = sqlite3.connect(DB_PATH, timeout=30.0, isolation_level=None)
    _rv_conn().close()   # гарантируем создание таблиц
    try:
        cur = conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        cur.execute('SELECT inviter_id, inviter_role, created_at, status FROM referral_pending WHERE referral_id=?', (user_id,))
        row = cur.fetchone()
        if not row or row[3] != 'pending':
            cur.execute("ROLLBACK"); return {"ok": False, "reason": "not_pending"}
        inviter_id, inviter_role, created_at, _status = row
        if now - int(created_at) > REF_PENDING_TTL:
            cur.execute("UPDATE referral_pending SET status='expired' WHERE referral_id=?", (user_id,))
            cur.execute("COMMIT"); return {"ok": False, "reason": "expired"}
        cur.execute('SELECT user_id FROM verified_emails WHERE email_norm=?', (email_norm,))
        owner = cur.fetchone()
        if owner and int(owner[0]) != int(user_id):
            cur.execute("ROLLBACK"); return {"ok": False, "reason": "email_taken"}
        cur.execute('SELECT 1 FROM verified_emails WHERE user_id=? AND email_norm=?', (inviter_id, email_norm))
        if cur.fetchone():
            cur.execute("ROLLBACK"); return {"ok": False, "reason": "self_referral"}
        cur.execute('INSERT OR IGNORE INTO verified_emails (email_norm, user_id, verified_at) VALUES (?,?,?)', (email_norm, user_id, now))
        cur.execute("SELECT COUNT(*) FROM referral_pending WHERE inviter_id=? AND status='rewarded' AND inviter_rewarded=1 AND rewarded_at>?", (inviter_id, now - 86400))
        done_today = cur.fetchone()[0]
        reward_inviter = (inviter_role or "user") not in REF_EXEMPT_ROLES and done_today < REF_INVITER_DAILY_CAP
        cap_hit = (inviter_role or "user") not in REF_EXEMPT_ROLES and done_today >= REF_INVITER_DAILY_CAP
        cur.execute("UPDATE referral_pending SET status='rewarded', email_norm=?, verified_at=?, rewarded_at=?, inviter_rewarded=? WHERE referral_id=? AND status='pending'",
                    (email_norm, now, now, 1 if reward_inviter else 0, user_id))
        if cur.rowcount != 1:
            cur.execute("ROLLBACK"); return {"ok": False, "reason": "not_pending"}
        cur.execute('DELETE FROM email_verifications WHERE user_id=?', (user_id,))
        cur.execute("COMMIT")
        return {"ok": True, "inviter_id": inviter_id, "inviter_role": inviter_role, "reward_inviter": reward_inviter, "cap_hit": cap_hit}
    except Exception as e:
        try: cur.execute("ROLLBACK")
        except Exception: pass
        logging.error(f"[REF-EMAIL] Ошибка транзакции награды для {user_id}: {e}")
        return {"ok": False, "reason": "db_error"}
    finally:
        conn.close()


# ---- ASYNC / TELEGRAM PART ----

_SMTP_ALERT_TS = 0

def _smtp_configured() -> bool:
    """Адрес — корректный e-mail, пароль приложения Google — ровно 16 латинских букв/цифр."""
    return bool(GMAIL_ADDRESS and normalize_email(GMAIL_ADDRESS) and re.fullmatch(r"[A-Za-z0-9]{16}", GMAIL_APP_PASSWORD or ""))


def email_verify_active() -> bool:
    """True только когда почта настроена И рубильник включён. Иначе действует старая схема рефералов."""
    return bool(EMAIL_VERIFY_SWITCH and _smtp_configured())


logging.info("[REF-EMAIL] Подтверждение рефералов по e-mail: %s",
             "ВКЛЮЧЕНО" if email_verify_active() else "выключено (не заполнены GMAIL_ADDRESS / GMAIL_APP_PASSWORD) — работает старая схема")


def _smtp_send_sync(to_addr: str, subject: str, text_body: str, html_body: str):
    msg = _EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _formataddr((SMTP_FROM_NAME, SMTP_FROM))
    msg["To"] = to_addr
    msg["Date"] = _formatdate(localtime=True)
    msg["Message-ID"] = _make_msgid(domain=SMTP_FROM.split("@")[-1])
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    ctx = _ssl.create_default_context()
    if SMTP_PORT == 465:
        with _smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=20) as s:
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with _smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as s:
            s.ehlo(); s.starttls(context=ctx); s.ehlo()
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)


def _build_code_email(code: str):
    spaced = f"{code[:3]} {code[3:]}"
    text = (f"Sonata VPN — код подтверждения: {spaced}\n\n"
            f"Введите его в Telegram-боте. Код действует {EMAIL_CODE_TTL // 60} минут.\n"
            f"Если вы не запрашивали код — просто проигнорируйте это письмо.")
    html = f'''<!DOCTYPE html><html><body style="margin:0;padding:0;background:#0b0b0c;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#0b0b0c;padding:32px 12px;"><tr><td align="center">
<table width="460" cellpadding="0" cellspacing="0" style="max-width:460px;background:#141416;border:1px solid #2a2a2e;border-radius:20px;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;">
<tr><td style="padding:28px 28px 8px;color:#ffffff;font-size:20px;font-weight:800;letter-spacing:.3px;">Sonata <span style="color:#ffd60a;">VPN</span></td></tr>
<tr><td style="padding:0 28px;color:#a0a0a8;font-size:14px;line-height:1.5;">Код подтверждения почты для получения бонуса:</td></tr>
<tr><td align="center" style="padding:22px 28px;"><div style="display:inline-block;background:#ffd60a;color:#111;border-radius:14px;padding:14px 26px;font-size:34px;font-weight:900;letter-spacing:8px;">{spaced}</div></td></tr>
<tr><td style="padding:0 28px 26px;color:#7d7d85;font-size:12.5px;line-height:1.55;">Код действует {EMAIL_CODE_TTL // 60} минут. Если вы не запрашивали его — просто проигнорируйте это письмо.</td></tr>
</table></td></tr></table></body></html>'''
    return text, html


async def send_code_email(to_addr: str, code: str) -> bool:
    global _SMTP_ALERT_TS
    if not _smtp_configured():
        logging.error("[REF-EMAIL] SMTP не настроен (SMTP_HOST/SMTP_USER/SMTP_PASSWORD).")
        return False
    text, html = _build_code_email(code)
    try:
        await asyncio.wait_for(asyncio.to_thread(_smtp_send_sync, to_addr, f"Sonata VPN: код подтверждения {code[:3]} {code[3:]}", text, html), timeout=30)
        return True
    except Exception as e:
        logging.error(f"[REF-EMAIL] Не удалось отправить письмо на {mask_email(to_addr)}: {type(e).__name__}: {e}")
        if time.time() - _SMTP_ALERT_TS > 1800:
            _SMTP_ALERT_TS = time.time()
            hint = "\nПроверьте GMAIL_APP_PASSWORD (нужен именно пароль приложения, а в аккаунте включена двухэтапная аутентификация)." if isinstance(e, _smtplib.SMTPAuthenticationError) else ""
            try: await bot.send_message(ADMIN_ID, f"⚠️ Не отправляются письма с кодами (реферальная проверка).\n<code>{_html.escape(type(e).__name__)}: {_html.escape(str(e))[:300]}</code>{hint}", parse_mode="HTML")
            except Exception: pass
        return False


class RefMail(StatesGroup):
    waiting_email = State()
    waiting_code = State()


def _rv_kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])

RV_KB_CANCEL = _rv_kb([("❌ Отмена", "refv:cancel")])
RV_KB_CODE = _rv_kb([("🔁 Отправить код снова", "refv:resend")], [("✏️ Изменить почту", "refv:change"), ("❌ Отмена", "refv:cancel")])
RV_KB_NUDGE = _rv_kb([("📧 Подтвердить почту и получить бонус", "refv:start")])

RV_INTRO = (
    "📧 <b>Подтверждение e-mail</b>\n\n"
    f"Пришлите адрес почты — я отправлю на него <b>6-значный код</b>. После ввода кода <b>вы и пригласивший вас</b> получите по <b>+{REF_BONUS_DAYS} дня</b> подписки.\n\n"
    "<i>Почта нужна только для защиты от фейковых аккаунтов. Один e-mail — один аккаунт.</i>"
)


async def _rv_prompt_email(target: types.Message, state: FSMContext, extra: str = ""):
    await state.set_state(RefMail.waiting_email)
    await target.answer(f"{extra}{RV_INTRO}", reply_markup=RV_KB_CANCEL, parse_mode="HTML")


async def _rv_prompt_code(target: types.Message, state: FSMContext, email: str, prefix: str = ""):
    await state.set_state(RefMail.waiting_code)
    await target.answer(
        f"{prefix}✉️ Код отправлен на <code>{_html.escape(mask_email(email))}</code>\n\n"
        f"Введите <b>6 цифр</b> из письма. Код действует {EMAIL_CODE_TTL // 60} минут.\n"
        "<i>Не пришло? Проверьте папку «Спам».</i>",
        reply_markup=RV_KB_CODE, parse_mode="HTML")


def _rv_wait_text(reason: str, wait: int) -> str:
    if reason == "cooldown":
        return f"⏳ Подождите <b>{wait} сек.</b> перед повторной отправкой."
    if reason == "hour_limit":
        return f"⏳ Слишком много писем. Попробуйте снова через <b>{max(1, wait // 60)} мин.</b>"
    if reason == "address_limit":
        return "⏳ На этот адрес уже отправлено максимум писем за сутки. Попробуйте другой адрес или вернитесь завтра."
    if reason == "global_limit":
        return "⚠️ Сервис подтверждения временно перегружен. Попробуйте позже."
    if reason == "email_taken":
        return "❌ Эта почта уже привязана к другому аккаунту. Укажите другой адрес."
    return "⚠️ Не удалось отправить код. Попробуйте позже."


async def _rv_send_to(message: types.Message, state: FSMContext, user_id: int, email: str, email_norm: str, resend: bool = False):
    ok, reason, wait = rv_send_allowed(user_id, email_norm)
    if not ok:
        await message.answer(_rv_wait_text(reason, wait), parse_mode="HTML",
                             reply_markup=(RV_KB_CODE if reason in ("cooldown", "hour_limit") else RV_KB_CANCEL))
        return
    code = rv_issue_code(user_id, email, email_norm)
    if not await send_code_email(email, code):
        rv_drop_code(user_id)
        await message.answer("⚠️ Не удалось отправить письмо. Проверьте адрес и попробуйте ещё раз чуть позже.", reply_markup=RV_KB_CANCEL)
        await state.set_state(RefMail.waiting_email)
        return
    rv_log_send(user_id, email_norm)
    await _rv_prompt_code(message, state, email, prefix=("🔁 Новый код отправлен.\n\n" if resend else ""))


async def _rv_entry(message: types.Message, state: FSMContext, user_id: int):
    """Общая точка входа (кнопка и /verify)."""
    if not email_verify_active():
        await message.answer("Подтверждение почты сейчас отключено.")
        return
    pending = rv_get_pending(user_id)
    if not pending:
        if rv_user_is_verified(user_id):
            await message.answer("✅ Ваша почта уже подтверждена, бонус за приглашение начислен.")
        else:
            await message.answer("ℹ️ Для вашего аккаунта нет активного приглашения с бонусом (оно действует 7 дней после регистрации по реферальной ссылке).")
        await state.clear()
        return
    active = rv_get_active_code(user_id)
    if active:   # код уже отправлен — просто возвращаемся к вводу кода
        await _rv_prompt_code(message, state, active["email"])
        return
    await _rv_prompt_email(message, state)



@dp.message(Command("ref_email_status"))
async def rv_cmd_status(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    conn = _rv_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT status, COUNT(*) FROM referral_pending GROUP BY status")
        stats = dict(cur.fetchall())
        cur.execute("SELECT COUNT(*) FROM email_send_log WHERE ts>?", (int(time.time()) - 86400,))
        sent_24h = cur.fetchone()[0]
    finally:
        conn.close()
    state = "✅ ВКЛЮЧЕНО" if email_verify_active() else "⏸ выключено (работает старая схема)"
    why = ""
    if not email_verify_active():
        if not GMAIL_ADDRESS or not normalize_email(GMAIL_ADDRESS):
            why += "\n• не задан корректный GMAIL_ADDRESS"
        if not re.fullmatch(r"[A-Za-z0-9]{16}", GMAIL_APP_PASSWORD or ""):
            why += "\n• GMAIL_APP_PASSWORD должен быть ровно 16 символов"
        if not EMAIL_VERIFY_SWITCH:
            why += "\n• рубильник EMAIL_VERIFY_SWITCH = False"
    await message.answer(
        f"<b>📧 Подтверждение рефералов по e-mail</b>\nСтатус: {state}{why}\n\n"
        f"Ожидают подтверждения: <b>{stats.get('pending', 0)}</b>\nНачислено: <b>{stats.get('rewarded', 0)}</b>\n"
        f"Истекло: <b>{stats.get('expired', 0)}</b>\nПисем за 24 ч: <b>{sent_24h}</b>\n\n"
        "Проверка почты: <code>/ref_email_test адрес@пример.ру</code>", parse_mode="HTML")


@dp.message(Command("ref_email_test"))
async def rv_cmd_test(message: types.Message, command: CommandObject):
    if message.from_user.id != ADMIN_ID:
        return
    if not _smtp_configured():
        await message.answer("⚠️ Почта не настроена: заполните GMAIL_ADDRESS и GMAIL_APP_PASSWORD (16 символов) и перезапустите бота.")
        return
    parsed = normalize_email(command.args or "")
    if not parsed:
        await message.answer("Укажите адрес: <code>/ref_email_test name@gmail.com</code>", parse_mode="HTML")
        return
    ok = await send_code_email(parsed[0], f"{secrets.randbelow(10 ** 6):06d}")
    await message.answer("✅ Тестовое письмо отправлено — проверьте ящик (и «Спам»)." if ok else "❌ Не удалось отправить. Подробности — в логе [REF-EMAIL] и в сообщении выше (если пришло).")


@dp.callback_query(F.data == "refv:start")
async def rv_cb_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await _rv_entry(callback.message, state, callback.from_user.id)


@dp.message(Command("verify"))
async def rv_cmd_verify(message: types.Message, state: FSMContext):
    await _rv_entry(message, state, message.from_user.id)


@dp.callback_query(F.data == "refv:cancel")
async def rv_cb_cancel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Отменено")
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await callback.message.answer("Хорошо. Вернуться к подтверждению можно в любой момент: /verify (приглашение действует 7 дней).")


@dp.callback_query(F.data == "refv:change")
async def rv_cb_change(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    if not rv_get_pending(callback.from_user.id):
        await state.clear()
        await callback.message.answer("ℹ️ Приглашение недействительно или уже использовано.")
        return
    rv_drop_code(callback.from_user.id)
    await _rv_prompt_email(callback.message, state, extra="✏️ Укажите другой адрес.\n\n")


@dp.callback_query(F.data == "refv:resend")
async def rv_cb_resend(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    if not rv_get_pending(user_id):
        await callback.answer()
        await state.clear()
        await callback.message.answer("ℹ️ Приглашение недействительно или уже использовано.")
        return
    active = rv_get_active_code(user_id)
    if not active:
        await callback.answer()
        await _rv_prompt_email(callback.message, state)
        return
    await callback.answer()
    await _rv_send_to(callback.message, state, user_id, active["email"], active["email_norm"], resend=True)


@dp.message(RefMail.waiting_email, F.text, ~F.text.startswith("/"))
async def rv_receive_email(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not rv_get_pending(user_id):
        await state.clear()
        await message.answer("ℹ️ Приглашение недействительно или уже использовано.")
        return
    parsed = normalize_email(message.text)
    if not parsed:
        await message.answer("❌ Это не похоже на e-mail. Пример: <code>name@gmail.com</code>\nПопробуйте ещё раз.", parse_mode="HTML", reply_markup=RV_KB_CANCEL)
        return
    email, email_norm = parsed
    if is_disposable_email(email_norm):
        await message.answer("❌ Временные и одноразовые почты не подходят. Укажите свой постоянный e-mail.", reply_markup=RV_KB_CANCEL)
        return
    await _rv_send_to(message, state, user_id, email, email_norm)


@dp.message(RefMail.waiting_code, F.text, ~F.text.startswith("/"))
async def rv_receive_code(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    code = re.sub(r"\D", "", message.text or "")
    if len(code) != 6:
        await message.answer("Введите <b>6 цифр</b> из письма.", parse_mode="HTML", reply_markup=RV_KB_CODE)
        return
    status, extra = rv_check_code(user_id, code)
    if status == "wrong":
        await message.answer(f"❌ Неверный код. Осталось попыток: <b>{extra}</b>.", parse_mode="HTML", reply_markup=RV_KB_CODE)
        return
    if status in ("locked", "expired", "none"):
        text = {"locked": "🔒 Слишком много неверных попыток — код аннулирован.",
                "expired": "⌛ Срок действия кода истёк.",
                "none": "ℹ️ Активного кода нет."}[status]
        await message.answer(f"{text}\nЗапросите новый — укажите e-mail ещё раз.", reply_markup=RV_KB_CANCEL)
        await _rv_prompt_email(message, state)
        return

    result = rv_finalize(user_id, extra)
    if not result.get("ok"):
        reason = result.get("reason")
        await state.clear()
        msg = {"email_taken": "❌ Эта почта уже привязана к другому аккаунту — бонус не начислен. Нажмите /verify и укажите другой адрес.",
               "self_referral": "❌ Нельзя использовать почту пригласившего. Нажмите /verify и укажите свой адрес.",
               "expired": "⌛ Срок приглашения (7 дней) истёк, бонус недоступен.",
               "not_pending": "ℹ️ Бонус за это приглашение уже получен или недоступен.",
               }.get(reason, "⚠️ Произошла ошибка. Попробуйте ещё раз: /verify")
        await message.answer(msg)
        return

    await state.clear()
    username = message.from_user.username or f"user_{user_id}"
    granted_self = False
    try:
        await renew_vpn_subscription_flexible(user_id, REF_BONUS_DAYS, username)
        granted_self = True
    except Exception as e:
        logging.error(f"[REF-EMAIL] Не удалось начислить дни рефералу {user_id}: {e}", exc_info=True)

    inviter_id = result["inviter_id"]
    granted_inviter = False
    if result.get("reward_inviter"):
        try:
            inv = get_user_from_db(inviter_id)
            inv_name = inv[1] if (inv and len(inv) > 1 and inv[1]) else f"user_{inviter_id}"
            await renew_vpn_subscription_flexible(inviter_id, REF_BONUS_DAYS, inv_name)
            granted_inviter = True
            try:
                await bot.send_message(inviter_id,
                    f"🤝 <b>Новый реферал!</b>\n\n<blockquote>Пользователь @{_html.escape(username)} подтвердил аккаунт по вашей ссылке.\n"
                    f"🎁 Вам начислено: <b>+{REF_BONUS_DAYS} дня подписки</b>!</blockquote>", parse_mode="HTML")
            except Exception:
                pass
        except Exception as e:
            logging.error(f"[REF-EMAIL] Не удалось начислить дни пригласившему {inviter_id}: {e}", exc_info=True)
    elif result.get("cap_hit"):
        logging.info(f"[REF-EMAIL] Пригласивший {inviter_id} достиг дневного лимита наград ({REF_INVITER_DAILY_CAP}).")

    try: add_referral_connection(inviter_id, user_id)
    except Exception: pass

    if not granted_self or (result.get("reward_inviter") and not granted_inviter):
        try:
            await bot.send_message(ADMIN_ID, f"⚠️ Реферальная награда подтверждена, но дни начислены не полностью.\nреферал={user_id} (ок={granted_self}), пригласивший={inviter_id} (ок={granted_inviter}). Смотрите лог [REF-EMAIL].")
        except Exception:
            pass

    if granted_self:
        await message.answer(f"✅ <b>Почта подтверждена!</b>\n\n<blockquote>🎁 Вам начислено <b>+{REF_BONUS_DAYS} дня подписки</b>.</blockquote>", parse_mode="HTML")
    else:
        await message.answer("✅ Почта подтверждена! Бонус будет начислен в ближайшее время — если дни не появятся, напишите в поддержку.")


@dp.message(RefMail.waiting_email, ~F.text)   # стикер/фото и т.п.; команды и текст сюда не попадают
@dp.message(RefMail.waiting_code, ~F.text)
async def rv_wrong_input(message: types.Message):
    await message.answer("Отправьте текстом: e-mail или код из письма. /verify — начать заново.")



async def legacy_instant_referral(callback: types.CallbackQuery, user_id: int, username: str, inviter_id: int, inviter_data) -> str:
    """СТАРАЯ СХЕМА (используется, пока не заполнены GMAIL_ADDRESS и GMAIL_APP_PASSWORD):
    дни начисляются сразу после капчи — ровно так, как работало раньше. Возвращает текст-вставку для приветствия."""
    ref_bonus_text = ""
    inviter_role = inviter_data[5] if len(inviter_data) > 5 else "user"
    inviter_username = inviter_data[1] if len(inviter_data) > 1 else f"user_{inviter_id}"
    
    if inviter_role in ["partner", "ambassador", "admin", "creator"]:
        logging.info(f"🚫 [РЕФ СИСТЕМА] Партнеру {inviter_id} не начислены 3 дня, так как он на денежной программе.")
        add_or_update_user(user_id, username, expiry_time=int(time.time() + THREE_DAYS_SECONDS))
        await renew_vpn_subscription_flexible(user_id, 3)
        
        ref_bonus_text = (
            f"<blockquote>🎉 <b>Вам начислен приветственный бонус!</b>\n"
            f"🎁 Подарочные <b>3 дня подписки</b> уже активированы.</blockquote>\n\n"
        )
    else:
        try: inviter_old_expiry = int(inviter_data[4]) if inviter_data[4] is not None else 0
        except (ValueError, TypeError): inviter_old_expiry = 0
        
        current_time = int(time.time())
        if inviter_old_expiry > current_time:
            new_expiry_timestamp = inviter_old_expiry + THREE_DAYS_SECONDS
        else:
            new_expiry_timestamp = current_time + THREE_DAYS_SECONDS

        add_or_update_user(inviter_id, inviter_username, expiry_time=new_expiry_timestamp, role=inviter_role)
        await renew_vpn_subscription_flexible(inviter_id, 3)

        try:
            await callback.bot.send_message(
                chat_id=inviter_id,
                text=f"🤝 <b>Новый реферал!</b>\n\n"
                     f"<blockquote>Пользователь @{username} зарегистрировался по вашей ссылке.\n"
                     f"🎁 Вам начислено: <b>+3 дня подписки</b>!</blockquote>",
                parse_mode="HTML"
            )
        except Exception: pass

        add_or_update_user(user_id, username, expiry_time=int(time.time() + THREE_DAYS_SECONDS))
        await renew_vpn_subscription_flexible(user_id, 3)
        
        ref_bonus_text = (
            f"<blockquote>🎉 <b>Вам начислен реферальный бонус!</b>\n"
            f"🎁 Подарочные <b>3 дня подписки</b> уже активированы.</blockquote>\n\n"
        )

    try: add_referral_connection(inviter_id, user_id)
    except Exception: pass
    return ref_bonus_text


# =========================================================================
# 🔥 ОБРАБОТЧИК НАЖАТИЯ НА КНОПКИ КАПЧИ
# =========================================================================
@dp.callback_query(F.data.startswith("captcha:"))
async def process_captcha(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    username = callback.from_user.username or f"user_{user_id}"
    
    data_parts = callback.data.split(":")
    status = data_parts[1]
    ref_arg = data_parts[2]

    if status == "no":
        await callback.answer("❌ Неверно! Нажмите /start для новой попытки.", show_alert=True)
        try: await callback.message.delete()
        except Exception: pass
        return

    await callback.answer("✅ Проверка пройдена! Нажмите /start")
    
    existing_user = get_user_from_db(user_id)
    is_new_user = existing_user is None

    if not is_new_user:
        await callback.message.edit_text("❌ Ваш аккаунт уже зарегистрирован.")
        return

    ref_bonus_text = ""
    ref_pending = False   # приглашение ждёт подтверждения e-mail (дни пока НЕ начислены)

    # =========================================================================
    # 🔥 МОДЕРНИЗИРОВАННАЯ ДЕНЕЖНАЯ ПАРТНЕРСКАЯ ПРОГРАММА (Внутри Капчи)
    # =========================================================================
    if ref_arg != "none" and ref_arg.startswith("p") and is_new_user:
        try:
            partner_1st = int(ref_arg[1:])
            if partner_1st != user_id:
                partner_data = get_user_from_db(partner_1st)
                if partner_data:
                    conn = sqlite3.connect(DB_PATH)
                    cursor = conn.cursor()
                    
                    cursor.execute("SELECT partner_id FROM partner_refs WHERE user_id = ?", (partner_1st,))
                    parent_row = cursor.fetchone()
                    partner_2nd = parent_row[0] if parent_row else None
                    
                    cursor.execute(
                        "INSERT OR IGNORE INTO partner_refs (user_id, partner_id, sub_partner_id) VALUES (?, ?, ?)",
                        (user_id, partner_1st, partner_2nd)
                    )
                    
                    cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_1st,))
                    cursor.execute("UPDATE partner_stats SET referrals_count = referrals_count + 1 WHERE partner_id = ?", (partner_1st,))
                    
                    if partner_2nd:
                        cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_2nd,))
                        cursor.execute("UPDATE partner_stats SET sub_partners_count = sub_partners_count + 1 WHERE partner_id = ?", (partner_2nd,))
                    
                    cursor.execute("SELECT referrals_count, quest_claimed FROM partner_stats WHERE partner_id = ?", (partner_1st,))
                    quest_row = cursor.fetchone()
                    
                    if quest_row and quest_row[0] >= 10 and quest_row[1] == 0:
                        cursor.execute("UPDATE partner_stats SET quest_claimed = 1 WHERE partner_id = ?", (partner_1st,))
                        conn.commit()
                        
                        eternal_timestamp = 2840000000
                        p_role = partner_data[5] if len(partner_data) > 5 else "user"
                        p_username = partner_data[1] if len(partner_data) > 1 else f"user_{partner_1st}"
                        
                        add_or_update_user(partner_1st, p_username, expiry_time=eternal_timestamp, role=p_role, device_limit=999)
                        await renew_vpn_subscription_flexible(partner_1st, 99999)
                        
                        try:
                            await callback.bot.send_message(
                                chat_id=partner_1st,
                                text="🔥 <b>Цель достигнута!</b>\n\n"
                                     "<blockquote>Вы привели 10 платящих пользователей!\n"
                                     "🎁 Вам автоматически активирована <b>БЕЗЛИМИТНАЯ подписка на VPN</b> без ограничения по устройствам! Спасибо за работу! 🚀</blockquote>",
                                parse_mode="HTML"
                            )
                        except Exception:
                            pass
                    else:
                        conn.commit()
                    
                    conn.close()

                    logging.info(f"🔗 [ПАРТНЕРКА ФОН] Новый пользователь {user_id} привязан к денежному партнеру {partner_1st}")
        except Exception as p_err:
            logging.error(f"Ошибка в фоновом партнерском блоке капчи: {p_err}")

    # =========================================================================
    # 🎁 КЛИЕНТСКАЯ РЕФЕРАЛКА НА ДНИ (ref123) (Внутри Капчи)
    # =========================================================================
    elif ref_arg != "none" and ref_arg.startswith("ref") and is_new_user:
        # 📧 Дни НЕ начисляются сразу: сначала подтверждение e-mail (см. блок «РЕФЕРАЛЫ С ПОДТВЕРЖДЕНИЕМ E-MAIL»)
        try:
            inviter_id = int(ref_arg.replace("ref", ""))
            if inviter_id != user_id:
                inviter_data = get_user_from_db(inviter_id)
                if inviter_data and email_verify_active():
                    inviter_role = inviter_data[5] if len(inviter_data) > 5 else "user"
                    if rv_create_pending(user_id, inviter_id, inviter_role):
                        ref_pending = True
                        ref_bonus_text = (
                            f"<blockquote>🎁 <b>Бонус за приглашение</b>\n"
                            f"Подтвердите e-mail — и вы оба получите по <b>+{REF_BONUS_DAYS} дня</b>.</blockquote>\n\n"
                        )
                elif inviter_data:
                    # почта ещё не настроена — работает прежняя схема (дни сразу)
                    ref_bonus_text = await legacy_instant_referral(callback, user_id, username, inviter_id, inviter_data)
        except (ValueError, TypeError): pass

    # 3. Финализация регистрации в основной БД, если бонуса дней не было
    if is_new_user and (not ref_bonus_text or ref_pending):
        # Также принудительно выставляем is_bot = 0, так как капча успешно пройдена
        add_or_update_user(user_id, username, expiry_time=0, is_bot=0)

    asyncio.create_task(sync_user_to_miniapp(user_id, username))
       
    # === УДАЛЯЕМ ТЕКСТ КАПЧИ ИЗ ЧАТА ===
    try: 
        await callback.message.delete()
    except Exception: 
        pass

    # Формируем текст главного меню (точно такой же, как в вашей команде /start)
    text1 = (
        "<b>👋 Привет, добро пожаловать в наш VPN сервис</b>\n\n"
        "🖥️ У нас доступны Белые Списки, а также иные страны для обхода блокировок.\n\n"
        "📖 Выберите действие:\n\n"
        "<pre>Сейчас бот находится на тех. работах</pre>"
    )

    # Если переменная ref_bonus_text не была определена выше в реф-системе, создаем её пустой
    if 'ref_bonus_text' not in locals():
        ref_bonus_text = ""

    # 4. Отправка главного сообщения с медиа-эффектом через bot.send_video
    final_caption = f"{ref_bonus_text}{text1}"
    await send_screen(user_id, "welcome", final_caption, main_kb(), effect=True)

    if ref_pending:
        try:
            await bot.send_message(
                user_id,
                f"🎁 <b>Ваш бонус ждёт подтверждения</b>\n\nПодтвердите e-mail — и вы оба с пригласившим получите по <b>+{REF_BONUS_DAYS} дня</b>. Это займёт меньше минуты.",
                reply_markup=RV_KB_NUDGE, parse_mode="HTML")
        except Exception as _nudge_err:
            logging.warning(f"[REF-EMAIL] Не удалось отправить напоминание о бонусе: {_nudge_err}")













@dp.callback_query(F.data == "enter_promo")
async def enter_promo_callback(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    
    # Включаем состояние ожидания промокода
    await state.set_state(PromoStates.waiting_for_promo)
    
    text = (
        "🎟 <b>Активация промокода</b>\n\n"
        "<blockquote>Отправьте ваш промокод в ответ на это сообщение (просто текстом в чат, без команд).</blockquote>"
    )
    
    # Кнопка возврата в главное меню (использует стандартный 'back')
    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]
    ])
    
    await show_screen(callback, "promo", text, back_kb)







@dp.callback_query(F.data == "cabinet")
async def cabinet(callback: types.CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id

    # Генерация реферальной ссылки
    try:
        bot_info = await callback.bot.get_me()
        ref_url = f"https://t.me/{bot_info.username}?start=ref{user_id}"
    except Exception:
        ref_url = f"https://t.me/bot?start=ref{user_id}"

    # Получаем количество приглашенных пользователей за всё время
    invite_count = get_user_invite_count(user_id)

    # Блок реферальной программы
    ref_text_block = (
        f"🤝 <b>Партнерская программа:</b>\n"
        f"Приглашайте друзей по ссылке и <a href=\"https://sn-go.ru/bonuses\">получайте бонусы</a>!\n"
        f"🔗 Ссылка: <code>{ref_url}</code>\n"
        f"👥 Приглашено друзей: <b>{invite_count}</b> чел.\n\n"
    )

    # Запрашиваем кортеж из нашей обновленной структуры БД
    db_data = get_user_from_db(user_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[])

    # Проверяем, что запись найдена и в ней достаточно полей
    if db_data and len(db_data) > 4:
        db_role = db_data[5] if len(db_data) > 5 and db_data[5] is not None else "user"
        
        # Задаем статус создателя
        if user_id == ADMIN_ID:
            role = "creator"
        else:
            role = db_role

        # Настройка текстовых плашек ролей
        if role == "creator":
            role_badge = "<b>Статус:</b> 👁️Куратор"
            is_premium_role = True
        elif role == "admin":
            role_badge = "<b>Статус:</b> 🛡️Администратор"
            is_premium_role = True
        elif role == "ambassador":
            role_badge = "<b>Статус:</b> 📣Амбассадор"
            is_premium_role = True
        elif role == "partner":
            role_badge = "<b>Статус:</b> 🤝Партнер"
            is_premium_role = True
        else:
            role_badge = "<b>Статус:</b> 👤Пользователь"
            is_premium_role = False

        # Извлекаем время подписки по индексу 4
        expiry_timestamp = db_data[4] if db_data[4] is not None else 0
        current_time = time.time()
        
        days_left = 0
        if expiry_timestamp > current_time:
            days_left = int((expiry_timestamp - current_time) / (24 * 3600))

        # Настройка статуса подписки
        if days_left > 3000 or is_premium_role:
            status_text = "<b>🟢 ∞ Безлимитная подписка</b>"
            has_access = True
        elif days_left > 0:
            status_text = f"🟢 Активна (осталось {days_left} дн.)"
            has_access = True
        else:
            status_text = "🔴 Не активна (требуется оплата)"
            has_access = False

        # --- 📱 ФОРМИРОВАНИЕ БЛОКА ЛИМИТА УСТРОЙСТВ ---
        # Вытаскиваем значения лимита [10] и текущих активных устройств [11]
        device_limit = db_data[10] if (len(db_data) > 10 and db_data[10] is not None) else 5
        active_devices = db_data[11] if (len(db_data) > 11 and db_data[11] is not None) else 0

        # Если лимит равен 999 (наш годовой безлимитный тариф), красиво выводим бесконечность
        if device_limit >= 999 or is_premium_role:
            devices_display = f"<b>{active_devices} из ∞ (Безлимит)</b>" #{active_devices}
        else:
            devices_display = f"<b>{active_devices} из {device_limit}</b>"

        devices_text_block = f"📱 <b>Устройства:</b> {devices_display}\n"

        # Сборка итогового сообщения
        text = (
            f"<b>👤 Личный кабинет</b>\n\n"
            f"<blockquote>"
            f"{role_badge}\n"
            f"<b>ID пользователя:</b> <code>{user_id}</code>\n"
            f"<b>Статус подписки:</b> {status_text}\n"
            f"{devices_text_block}</blockquote>"  # Подключаем блок вывода устройств
            f"{ref_text_block}"
        )




        if has_access:
            text += "✨ Ваша подписка активна! Чтобы подключить устройство или обновить настройки, перейдите в главное меню бота и нажмите кнопку <b>«Подключиться»</b>."
            kb.inline_keyboard.append([InlineKeyboardButton(text="📋 Мои устройства", callback_data="my_devices")])
            kb.inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])
        else:
            text += "⚠️ Для получения доступа к высокоскоростному VPN Sonata, пожалуйста, приобретите подписку или активируйте промокод."
            # Исправлено: в aiogram 3 у инлайн-кнопок нет параметра style, оставляем чистую разметку
            kb.inline_keyboard.append([InlineKeyboardButton(text="💳 Купить подписку", callback_data="buy", style=ButtonStyle.SUCCESS)])
            kb.inline_keyboard.append([InlineKeyboardButton(text="🎟 Активировать промокод", callback_data="enter_promo")])
            kb.inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])
    else:
        text = "❌ Ошибка профиля. Нажмите /start для перезапуска бота."
        kb.inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])

    try:
        await show_screen(callback, "cabinet", text, kb)
    except TelegramBadRequest:
        pass



import os
import logging
import datetime as dt
import aiohttp
import sqlite3
from aiogram import types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ====================================================================
# 🛜 ОБНОВЛЕННЫЙ СЕТЕВОЙ API-МОСТ НА JSON (ДЛЯ AMVERA)
# ====================================================================
PROTOCOL = "https://"
DOMAIN = "sn-go"
ZONE = ".ru"
API_URL = f"{PROTOCOL}{DOMAIN}{ZONE}/index.php"   # устройства/лимиты берутся из панели по HWID (раньше api.php)
SECRET_KEY = "SuperSecretSonataKey777"

async def fetch_user_data_from_vps(sub_id: str) -> dict:
    """Запрашивает профиль и список устройств у сервера VPS по токену подписки"""
    url = f"{API_URL}?secret={SECRET_KEY}&get_user_by_sub={sub_id}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=5) as response:
                if response.status == 200:
                    return await response.json()
    except Exception as e:
        logging.error(f"❌ [API ERROR] Не удалось получить данные устройств с VPS: {e}")
    return None

async def request_clear_devices_on_vps(sub_id: str) -> bool:
    """Отправляет команду на VPS полностью очистить JSON-логи устройств"""
    url = f"{API_URL}?secret={SECRET_KEY}&clear_devices={sub_id}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=5) as response:
                if response.status == 200:
                    res_data = await response.json()
                    return res_data.get("status") == "success"
    except Exception as e:
        logging.error(f"❌ [API ERROR] Не удалось отправить команду сброса сессий на VPS: {e}")
    return False


# ====================================================================
# 1. МЕНЮ: СПИСОК УСТРОЙСТВ В ВИДЕ КНОПОК
# ====================================================================
@dp.callback_query(F.data.startswith("my_devices"))
async def show_user_devices(callback: types.CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id
    
    # Разбираем номер текущей страницы (по умолчанию 0 — первая страница)
    data_parts = callback.data.split(":")
    current_page = int(data_parts[1]) if len(data_parts) > 1 else 0
    
    db_data = get_user_from_db(user_id)
    if not db_data or len(db_data) <= 3:
        await callback.message.answer("❌ Сначала сгенерируйте VPN подписку.")
        return
        
    sub_id = db_data[3]

    vps_data = await fetch_user_data_from_vps(sub_id)
    if not vps_data or vps_data.get("status") != "success":
        await callback.message.answer("⚠️ Сервер синхронизации недоступен.")
        return

    devices = vps_data.get("devices", [])
    profile = vps_data.get("profile", {})
    device_limit = profile.get("device_limit", 5)
    real_active_count = len(devices)

    # Авто-синхронизация локальной БД
    try:
        conn = sqlite3.connect(DB_PATH, timeout=10.0)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET active_devices_count = ? WHERE user_id = ?", (real_active_count, user_id))
        conn.commit()
        conn.close()
    except Exception as db_sync_err:
        logging.error(f"❌ [БД СИНХРОНИЗАЦИЯ] Не удалось обновить active_devices_count в SQLite: {db_sync_err}")

    limit_text = "Безлимит" if int(device_limit) >= 999 else f"{device_limit}"

    
    text = (
        "📱 <b>Управление устройствами Sonata VPN</b>\n\n"
        f"Занято слотов: <b>{real_active_count} из {limit_text}</b>\n"
        "Ниже представлены ваши подключенные устройства. Нажмите на любое из них для просмотра детальной информации или удаления сессии:"
    )

    # === НАСТРОЙКА ПАГИНАЦИИ ===
    ITEMS_PER_PAGE = 5  # Сколько устройств показывать на одной странице
    
    # Вычисляем индексы среза для текущей страницы
    start_idx = current_page * ITEMS_PER_PAGE
    end_idx = start_idx + ITEMS_PER_PAGE
    page_devices = devices[start_idx:end_idx]
    
    inline_keyboard = []
    
    # Выводим устройства ТОЛЬКО для текущей страницы (начиная с правильного порядкового номера)
    for index, dev in enumerate(page_devices, start=start_idx + 1):
        os_type = dev.get("device_os", "Unknown OS")
        app_type = dev.get("vpn_app", "Unknown App")
        dev_uid = dev.get("uid") or f"i{dev.get('ip', '0.0.0.0')}"
        
        btn_text = f"{index}. {os_type} ({app_type})"
        inline_keyboard.append([InlineKeyboardButton(text=btn_text, callback_data=f"devview:{index}:{dev_uid}")])

    # Строка управления страницами (Пагинация)
    navigation_row = []
    
    # Если мы НЕ на первой странице, показываем кнопку "Назад"
    if current_page > 0:
        navigation_row.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_devices:{current_page - 1}"))
        
    # Если впереди есть еще устройства, показываем кнопку "Вперед"
    if end_idx < len(devices):
        navigation_row.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"my_devices:{current_page + 1}"))
        
    # Если строка навигации не пустая (кнопки появились), добавляем её в клавиатуру
    if navigation_row:
        inline_keyboard.append(navigation_row)

    # Системная кнопка возврата в кабинет
    inline_keyboard.append([InlineKeyboardButton(text="📱 Докупить устройства", callback_data="buy_device_limit", style=ButtonStyle.SUCCESS)])
    inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад в Кабинет", callback_data="cabinet", style=ButtonStyle.PRIMARY)])
    kb = InlineKeyboardMarkup(inline_keyboard=inline_keyboard)  

    try:
        if callback.message.caption:
            await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception as view_err:
        logging.error(f"❌ [ИНТЕРФЕЙС] Ошибка обновления меню устройств: {view_err}", exc_info=True)



# ====================================================================
# 2. КАРТОЧКА ДЕТАЛЬНОЙ ИНФОРМАЦИИ ОБ УСТРОЙСТВЕ И КНОПКА ОТКЛЮЧЕНИЯ
# ====================================================================
@dp.callback_query(F.data.startswith("devview:"))
async def view_single_device(callback: types.CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id
    
    parts = callback.data.split(":", 2)   # devview:<номер>:<uid> (uid может содержать ":" у IPv6)
    dev_num = parts[1]
    device_uid = parts[2]

    db_data = get_user_from_db(user_id)
    if not db_data or len(db_data) <= 3:
        await callback.message.answer("❌ Сначала сгенерируйте VPN подписку.")
        return
        
    # 🔥 ИСПРАВЛЕНО: Строго берём 3-й индекс (github_raw_url)
    sub_id = db_data[3]

    vps_data = await fetch_user_data_from_vps(sub_id)
    devices = vps_data.get("devices", []) if vps_data else []
    
    target_dev = None
    for dev in devices:
        if dev.get("uid") == device_uid:
            target_dev = dev
            break

    if not target_dev:
        await callback.message.answer("❌ Устройство не найдено или уже было удалено.")
        return

    os_type = target_dev.get("device_os", "Unknown OS")
    app_type = target_dev.get("vpn_app", "Unknown App")
    os_full = target_dev.get("os_full", "")
    fingerprint = target_dev.get("fingerprint", "")
    device_ip = target_dev.get("ip", "")
    last_seen = int(target_dev.get("last_seen") or dt.datetime.now().timestamp())
    time_str = dt.datetime.fromtimestamp(last_seen).strftime('%d.%m.%Y в %H:%M:%S')

    extra_lines = ""
    if os_full:
        extra_lines += f"🧩 <b>Система:</b> <code>{os_full}</code>\n"
    if fingerprint:
        extra_lines += f"🔑 <b>HWID (отпечаток):</b> <code>{fingerprint}</code>\n"
    if device_ip:
        extra_lines += f"🌍 <b>Сетевой IP-адрес:</b> <code>{device_ip}</code>\n"

    text = (
        f"<b>📋 Информация об устройстве #{dev_num}</b>\n\n"
        f"💻 <b>Устройство:</b> <code>{os_type}</code>\n"
        f"📥 <b>VPN Приложение:</b> <code>{app_type}</code>\n"
        f"{extra_lines}"
        f"🕒 <b>Последняя активность:</b> {time_str}\n\n"
        "<i>Вы можете принудительно отключить это устройство. Его сессия завершится, а ключ внутри приложения Happ перестанет работать.</i>"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отключить это устройство", callback_data=f"dev_del_{device_uid}", style=ButtonStyle.DANGER)],
        [InlineKeyboardButton(text="⬅️ Назад к списку", callback_data="my_devices")]
    ])
    
    try:
        if callback.message.caption or callback.message.video or callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception as err:
        logging.error(f"❌ [ИНТЕРФЕЙС] Критическая ошибка вывода карточки девайса: {err}", exc_info=True)


# ====================================================================
# 3. ОБРАБОТКА КНОПКИ ТОЧЕЧНОГО УДАЛЕНИЯ И ЗАПУСКА БАНА
# ====================================================================
@dp.callback_query(F.data.startswith("dev_del_"))
async def delete_single_device(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    device_uid = callback.data.replace("dev_del_", "", 1)

    db_data = get_user_from_db(user_id)
    if not db_data or len(db_data) <= 4:
        await callback.message.answer("⚠️ Ошибка: Токен подписки не найден.")
        return
    
    # 🔥 ИСПРАВЛЕНО: Строго берём 3-й индекс (github_raw_url)
    sub_id = db_data[3]

    url = f"{API_URL}?secret={SECRET_KEY}&sub_id={sub_id}&delete_device_uid={urllib.parse.quote(device_uid)}"
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                res_json = await response.json(content_type=None) if response.status == 200 else {}
                if response.status == 200 and res_json.get("status") == "success":
                    await callback.answer("✅ Устройство успешно отключено и удалено!", show_alert=True)
                else:
                    await callback.answer("⚠️ Не удалось удалить устройство. Попробуйте ещё раз.", show_alert=True)
    except Exception as e:
        logging.error(f"Ошибка удаления девайса: {e}")
        await callback.answer("❌ Ошибка соединения с сервером.")

    await show_user_devices(callback)























@dp.callback_query(F.data.in_({"connect", "connect_old"}))
async def connect(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()   # выходим из режима ожидания кода ТВ, если был
    user_id = callback.from_user.id
    username = callback.from_user.username or ""    
    
    # 1. Проверка подписки на канал
    is_subscribed = await check_user_subscription(callback.bot, user_id)
    if not is_subscribed:
        await callback.answer("⚠️ Требуется подписка!")
        channel_username = CHANNEL_ID.replace("@", "")
        channel_url = f"https://t.me/{channel_username}"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📢 Перейти в канал", url=channel_url, style=ButtonStyle.DANGER)],
            [InlineKeyboardButton(text="🔄 Я подписался (Проверить)", callback_data="connect", style=ButtonStyle.SUCCESS)]
        ])
        text = (
            "🔒 <b>Требуется подписка на канал</b>\n\n"
            "<blockquote>Для доступа к подписке, пожалуйста, подпишитесь на наш канал.\n\n"
            "Там мы публикуем важные обновления, информацию и промокоды.😉</blockquote>"
        )
        
        # Гарантированный способ: отправляем новое, удаляем старое. Никаких зависаний edit_text!
        try:
            await callback.message.answer(text=text, reply_markup=kb, parse_mode="HTML")
            await callback.message.delete()
        except Exception as e: 
            logging.warning(f"Ошибка обновления экрана подписки: {e}")
        return

    # Если подписан — гасим часики на кнопке
    await callback.answer()

    # 2. Получаем данные из БД
    db_data = get_user_from_db(user_id)
    saved_os = db_data[8] if (db_data and len(db_data) > 8) else None
    saved_app = db_data[9] if (db_data and len(db_data) > 9) else None

    # --- СЦЕНАРИЙ А: Пользователь УЖЕ выбирал устройство ранее (Экран дебага) ---
    if saved_os and saved_app:
        try:
            await callback.message.delete()
        except Exception:
            pass
        
        loading_msg = await callback.message.answer("⏳ Формирование и синхронизация...")
        await process_final_screen(callback, user_id, username, db_data, saved_os, saved_app)
        
        try:
            await loading_msg.delete()
        except Exception as e:
            logging.warning(f"Не удалось удалить сообщение статуса загрузки: {e}")
        return

    # --- СЦЕНАРИЙ Б: Пользователь зашел ВПЕРВЫЕ (Выбор ОС) ---
    # Чтобы edit_text не конфликтовал с удалением, мы просто отправляем НОВУЮ заглушку,
    # а старое приветственное сообщение удаляем. Это полностью убирает баг.
    if callback.data != "connect_old" and await tg_widgets.send_connect_widget(callback.message.chat.id, user_id):
        try: await callback.message.delete()
        except Exception: pass
        return

    try:
        await callback.message.delete()
    except Exception:
        pass
        
    loading_msg = await callback.message.answer("⏳ Формирование и синхронизация...")

    try:
        # Тяжелая генерация VPN токенов
        vless_links, expiry_time_ms = await get_vpn_config_clean(user_id, username)
        sub_id = "e" + hashlib.md5(str(user_id).encode()).hexdigest()[:15]
        
        combined_configs = "\n".join(vless_links) if vless_links else ""
        base64_payload = base64.b64encode(combined_configs.strip().encode('utf-8')).decode('utf-8')

        try:
            expiry_in_db = int(db_data[4]) if (db_data and len(db_data) > 4 and db_data[4] is not None) else 0
        except (ValueError, TypeError):
            expiry_in_db = 0

        expiry_seconds = int(expiry_time_ms / 1000) if expiry_time_ms > 0 else int(expiry_in_db)
        if expiry_seconds == 0:
            expiry_seconds = int(time.time())

        # 🔥 УМНЫЙ РАСЧЕТ ЛИМИТА УСТРОЙСТВ (Проверка на БЕЗЛИМИТ)
        current_time_now = int(time.time())
        
        # Если до конца подписки осталось больше 360 дней — принудительно ставим Безлимит (999)
        if (expiry_seconds - current_time_now) > (360 * 24 * 60 * 60):
            calculated_device_limit = 999
        elif expiry_seconds <= current_time_now and not _is_limit_exempt(user_id, db_data[5] if (db_data and len(db_data) > 5) else None):
            # Подписка закончилась — лимит откатываем к стандартному (5), 999/докупленные слоты больше не действуют
            calculated_device_limit = DEFAULT_DEVICE_LIMIT
        else:
            # Иначе берем из БД лимит устройств (индекс 10 по вашей структуре), чтобы не сбросить купленные слоты
            calculated_device_limit = db_data[10] if (db_data and len(db_data) > 10 and db_data[10] is not None) else 5

        # Синхронизация с сайтом (передаем вычисленный calculated_device_limit)
        if expiry_seconds <= current_time_now:
            asyncio.create_task(send_sub_to_website(sub_id, "", expiry_seconds, device_limit=calculated_device_limit))
        else:
            asyncio.create_task(send_sub_to_website(sub_id, base64_payload, expiry_seconds, device_limit=calculated_device_limit))
            
        # Обновляем локальную БД бота, сохраняя Безлимит или текущую квоту устройств
        add_or_update_user(
            user_id=user_id, 
            username=username, 
            vpn_config=combined_configs, 
            github_raw_url=sub_id, 
            expiry_time=expiry_seconds,
            device_limit=calculated_device_limit
        )


        # Удаляем наш лоадер перед выводом клавиатуры выбора ОС
        try:
            await loading_msg.delete()
        except Exception:
            pass

        # Отправляем меню выбора операционной системы
        kb_os = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🍏 iPhone / iPad", callback_data=f"set_os_ios_{sub_id}"),
                InlineKeyboardButton(text="🤖 Android", callback_data=f"set_os_and_{sub_id}")
            ],
            [
                InlineKeyboardButton(text="🪟 Windows", callback_data=f"set_os_win_{sub_id}"),
                InlineKeyboardButton(text="💻 macOS", callback_data=f"set_os_mac_{sub_id}")
            ],
            [
                InlineKeyboardButton(text="🐧 Linux", callback_data=f"set_os_lin_{sub_id}")
            ],
            [
                InlineKeyboardButton(text="🍏📺 Apple TV", callback_data=f"set_os_atv_{sub_id}"),
                InlineKeyboardButton(text="🤖📺 Android TV", callback_data=f"set_os_antv_{sub_id}")
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data="back")
            ]
        ])

        text_os = (
            "💻 <b>Выберите ваше устройство</b>\n\n"
            "Пожалуйста, выберите операционную систему, на которую вы хотите установить VPN.\n\n "
            "<b>Нажмите один раз для продолжения.</b>"
        )

        await send_screen(callback.message.chat.id, "connect", text_os, kb_os)
            
    except Exception as e:
        logging.error(f"Критическая ошибка в connect: {e}", exc_info=True)
        try:
            await loading_msg.edit_text("⚠️ Произошла внутренняя ошибка бота при генерации.")
        except Exception:
            pass





@dp.callback_query(F.data.startswith("set_os_"))
async def process_os_choice(callback: types.CallbackQuery):
    await callback.answer()
    
    try:
        data_parts = callback.data.split("_")
        
        # Защита разбора строки callback_data
        if len(data_parts) >= 4:
            selected_os = data_parts[2] # ios, and, win, mac
            sub_id = data_parts[3]      # уникальный хэш
        else:
            selected_os = data_parts[2] if len(data_parts) > 2 else "ios"
            sub_id = "e" + hashlib.md5(str(callback.from_user.id).encode()).hexdigest()[:15]
        
        # ТЕПЕРЬ HAPP ДОСТУПЕН НА ВСЕХ ПЛАТФОРМАХ!
        apps_by_os = {
            "ios": [("Happ", "happ"), ("Streisand", "streisand"), ("Karing", "karing"), ("INCY", "incy")],
            "and": [("Happ", "happ"), ("v2rayNG", "v2rayng"), ("INCY", "incy"), ("Karing", "karing")],
            "win": [("Happ", "happ"), ("v2rayN", "v2rayn"), ("Nekobox", "nekobox"), ("Karing", "karing"), ("INCY", "incy")],
            "mac": [("Happ", "happ"), ("Sing-Box", "singbox"), ("FoXray", "foxray"), ("V2RayXS", "v2rayxs"), ("Karing", "karing"), ("INCY", "incy")],
            "lin": [("Happ", "happ"), ("Nekobox", "nekobox"), ("Sing-Box", "singbox"), ("v2rayN", "v2rayn"), ("Karing", "karing")],
            "atv": [("Happ 🍏📺 (По умолчанию)", "happ")],
            "antv": [("Happ 🤖📺 (По умолчанию)", "happ")]
        }


        
        available_apps = apps_by_os.get(selected_os, [("Happ", "happ")])
        
        # Строим клавиатуру. В callback_data зашиваем: save_ОС_ПРИЛОЖЕНИЕ_SUBID
        inline_keyboard = []
        row = []
        for app_name, app_code in available_apps:
            row.append(InlineKeyboardButton(text=app_name, callback_data=f"save_{selected_os}_{app_code}_{sub_id}"))
            if len(row) == 2:
                inline_keyboard.append(row)
                row = []
        if row:
            inline_keyboard.append(row)
            
        inline_keyboard.append([InlineKeyboardButton(text="⬅️ Изменить ОС", callback_data="connect")])
        
        kb_apps = InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
        
        text_apps = (
            f"📥 <b>Вы выбрали систему: {selected_os.upper()}</b>\n\n"
            "Теперь выберите приложение, через которое вы будете запускать VPN подписку на вашем устройстве.\n\n"
            "<b>Нажмите один раз для решения</b>\n"
            "<b>Рекомендуется INCY или Happ.</b>"
        )
        
        await show_screen(callback, "connect", text_apps, kb_apps)   # то же видео «Подключиться»
            
    except Exception as e:
        logging.error(f"Критическая ошибка в process_os_choice: {e}", exc_info=True)


import datetime as dt


from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# Сначала объявляем состояния для ТВ, если они еще не объявлены выше в вашем коде
class AppleTVState(StatesGroup):
    waiting_for_code = State()

class AndroidTVState(StatesGroup):
    waiting_for_code = State()


@dp.message(AppleTVState.waiting_for_code, F.text, ~F.text.startswith("/"))
async def apple_tv_code_received(message: types.Message, state: FSMContext):
    sub_id = (await state.get_data()).get("sub_id")
    if not sub_id:
        await state.clear()
        await message.answer("⚠️ Сессия устарела. Нажмите «Подключиться» и выберите Apple TV заново.")
        return
    if await send_payload_to_happ_tv(message, sub_id, "Apple TV"):
        await state.clear()

@dp.message(AndroidTVState.waiting_for_code, F.text, ~F.text.startswith("/"))
async def android_tv_code_received(message: types.Message, state: FSMContext):
    sub_id = (await state.get_data()).get("sub_id")
    if not sub_id:
        await state.clear()
        await message.answer("⚠️ Сессия устарела. Нажмите «Подключиться» и выберите Android TV заново.")
        return
    if await send_payload_to_happ_tv(message, sub_id, "Android TV"):
        await state.clear()


@dp.callback_query(F.data.startswith("save_"))
async def save_user_preferences(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    
    # ПРАВИЛЬНЫЙ РАЗБОР: принимаем элементы (save, os, app, sub_id)
    data_parts = callback.data.split("_")
    selected_os = data_parts[1]
    selected_app = data_parts[2]
    
    # Извлекаем sub_id, если он есть в callback_data, иначе генерируем по user_id
    if len(data_parts) > 3:
        sub_id = data_parts[3]
    else:
        sub_id = "e" + hashlib.md5(str(callback.from_user.id).encode()).hexdigest()[:15]
    
    user_id = callback.from_user.id
    username = callback.from_user.username or ""
    
    # Сохраняем в кэш БД выбор устройства и утилиты
    save_user_device_prefs(user_id, selected_os, selected_app)

    logging.info(f"Пользователь {user_id} сохранил выбор: ОС={selected_os}, Приложение={selected_app}")
    
    # Кнопка отмены для выхода из режима ожидания ввода кода ТВ
    kb_cancel = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="connect")]
    ])

    # 🍏 ВЕТКА APPLE TV
    if selected_os == "atv":
        await state.update_data(sub_id=sub_id)
        await state.set_state(AppleTVState.waiting_for_code)
        
        text_atv = (
            "🍏📺 <b>Настройка Happ на Apple TV</b>\n\n"
            "1. Откройте приложение <b>Happ</b> на вашем Apple TV.\n"
            "2. Перейдите в настройки и выберите <b>Web Import</b>.\n"
            "3. Экран телевизора покажет <b>5-значный код</b>.\n\n"
            "✍️ <b>Просто напишите этот код сообщением в чат:</b>"
        )
        await show_screen(callback, "connect", text_atv, kb_cancel)
        return  # Завершаем выполнение хендлера фоном, ждем текст

    # 🤖 ВЕТКА ANDROID TV
    if selected_os == "antv":
        await state.update_data(sub_id=sub_id)
        await state.set_state(AndroidTVState.waiting_for_code)
        
        text_antv = (
            "🤖📺 <b>Настройка Happ на Android TV</b>\n\n"
            "1. Запустите <b>Happ</b> на вашем телевизоре или медиаплеере.\n"
            "2. Нажмите на вкладку <b>Web Import</b> в меню приложения.\n"
            "3. На ТВ сгенерируется <b>5-значный код сопряжения</b>.\n\n"
            "✍️ <b>Напишите этот код сообщением в чат:</b>"
        )
        await show_screen(callback, "connect", text_antv, kb_cancel)
        return  # Завершаем выполнение хендлера фоном, ждем текст

    # Для всех остальных устройств (iOS, Android, Windows, macOS, Linux) вызываем стандартный финальный экран
    db_data = get_user_from_db(user_id)
    await process_final_screen(callback, user_id, username, db_data, selected_os, selected_app)



# Выносим генерацию экрана в отдельную функцию, чтобы вызывать её и при повторном входе
import io
import qrcode
import urllib.parse
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile

# Выносим генерацию экрана в отдельную функцию, чтобы вызывать её и при повторном входе
async def process_final_screen(callback: types.CallbackQuery, user_id, username, db_data, selected_os, selected_app):
    # Generation config (оригинальный рабочий код)
    vless_links, expiry_time_ms = await get_vpn_config_clean(user_id, username)
    sub_id = "e" + hashlib.md5(str(user_id).encode()).hexdigest()[:15]
    
    combined_configs = "\n".join(vless_links) if vless_links else ""
    base64_payload = base64.b64encode(combined_configs.strip().encode('utf-8')).decode('utf-8')

    # Безопасное чтение вашей колонки expiry_time на [4] месте в БД
    try:
        expiry_in_db = int(db_data[4]) if (db_data and len(db_data) > 4 and db_data[4] is not None) else 0
    except (ValueError, TypeError, IndexError):
        expiry_in_db = 0

    current_time = int(time.time())

    # Берем время из панели X-UI (конвертируем в секунды), если там 0 — берем из вашей БД
    expiry_seconds = int(expiry_time_ms / 1000) if expiry_time_ms > 0 else int(expiry_in_db)
    
    # ИСПРАВЛЕНИЕ БАГА: Если подписка отсутствует (0) или просрочена, НЕ начисляем 30 дней.
    # Фиксируем текущее время, чтобы показать статус "Истекла" и не давать бесплатный доступ.
    if expiry_seconds <= current_time:
        expiry_seconds = current_time
        expiry_date = "❌ Истекла или не приобреталась"
    else:
        expiry_date = dt.datetime.fromtimestamp(expiry_seconds).strftime('%d.%m.%Y в %H:%M')

    # Синхронизация с сайтом
    if expiry_seconds <= current_time:
        asyncio.create_task(send_sub_to_website(sub_id, "", expiry_seconds))
    else:
        asyncio.create_task(send_sub_to_website(sub_id, base64_payload, expiry_seconds))
        
    # Обновляем БД. В 5-й аргумент (к вашей колонке expiry_time) улетит актуальный Unix-штамп
    add_or_update_user(user_id, username, combined_configs, sub_id, expiry_seconds)

    # Список нод для дебага
    debug_servers_info = ""
    for link in vless_links:
        if "#" in link:
            server_name = urllib.parse.unquote(link.split("#")[-1]).strip()
        else:
            server_name = "Доступный узел"
        debug_servers_info += f"✅ {server_name} — <b>Успешно подключен</b>\n"

    if not vless_links:
        debug_servers_info = "❌ <b>Ни одна нода не ответила!</b>\n"

#    auto_connect_url = f"https://sn-go.ru/{sub_id}?auto=1&os={selected_os}&app={selected_app}"

    # 1. Базовая ссылка на подписку (голый base64)
    # Собираем домен по вашему правилу, чтобы обойти фильтры кода
    # Базовая ссылка на подписку с добавлением параметров-подсказок для логов сайта
    raw_sub_url = f"https://" + "sn-go.ru" + f"/{sub_id}?os={selected_os}&app={selected_app}"

    app_scheme = f"happ://add/"
    if selected_app.lower() == "happ":
        app_scheme = f"happ://add/"
    elif selected_app.lower() == "incy":
        app_scheme = f"incy://import/" + urllib.parse.quote(raw_sub_url)
    elif selected_app.lower() == "streisand":
        app_scheme = f"streisand://import/"
    elif selected_app.lower() in ["v2rayng", "v2rayn", "nekobox", "v2rayxs"]:
        app_scheme = f"{selected_app.lower()}://install-config?url="
    elif selected_app.lower() == "karing":
        app_scheme = f"karing://install-config?url=" + urllib.parse.quote(raw_sub_url) + "&name=SonataVPN"
    elif selected_app.lower() == "singbox":
        app_scheme = f"sing-box://import-remote?url=" + urllib.parse.quote(raw_sub_url) + "&name=SonataVPN"
    elif selected_app.lower() == "foxray":
        app_scheme = f"foxray://import/"

    # Жесткая гарантированная сборка ссылки через sn-go.ru
    if selected_app.lower() in ["happ", "streisand", "foxray", "v2rayng", "v2rayn", "nekobox", "v2rayxs"]:
        auto_connect_url = f"https://" + "sn-go.ru" + f"/?to=" + urllib.parse.quote(f"{app_scheme}{raw_sub_url}")
    else:
        auto_connect_url = f"https://" + "sn-go.ru" + f"/?to=" + urllib.parse.quote(app_scheme)


    # 3. 🔥 ЖЕСТКАЯ СБОРКА ССЫЛКИ ПО ТВОЕМУ ТРЕБОВАНИЮ В ОДНУ СТРОКУ
    # Для Happ, Streisand, FoXray и v2ray подставляется голая ссылка, для остальных — уже закодированная внутри условия выше
    if selected_app.lower() in ["happ", "streisand", "foxray", "v2rayng", "v2rayn", "nekobox", "v2rayxs"]:
        auto_connect_url = f"https://" + "sn-go.ru" + f"/?to=" + urllib.parse.quote(f"{app_scheme}{raw_sub_url}")
    else:
        # Для INCY, Karing и Singbox, где параметры уже внутри схемы
        auto_connect_url = f"https://" + "sn-go.ru" + f"/?to=" + urllib.parse.quote(app_scheme)


    # Клавиатура
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡️ Импортировать в {selected_app.upper()}", url=auto_connect_url, style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton(text="🖼 Получить QR-код", callback_data=f"showqr_{sub_id}")], 
        [InlineKeyboardButton(text="🔄 Выбрать другое устройство", callback_data="reset_device")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]
    ])

    text = (
        f"🚀 <b>РЕЖИМ ОТЛАДКИ Sonata VPN</b>\n\n"
        f"📱 Устройство: <b>{selected_os.upper()}</b> | Клиент: <b>{selected_app.upper()}</b>\n"
        f"📅 Срок действия: <b>{expiry_date}</b>\n"
        f"🔗 Ссылка импорта: <code>{auto_connect_url}</code>\n\n"
        f"<b>Статус синхронизации нод:</b>\n"
        f"{debug_servers_info}\n"
        f"Нажмите кнопку ниже для импорта настроек."
    )

    try:
        await callback.message.delete()
    except Exception: 
        pass
        
    await send_screen(callback.message.chat.id, "connect", text, kb)







# ------------------ ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ВАЛИДАЦИИ И ОТПРАВКИ НА ТВ ------------------
async def send_payload_to_happ_tv(message: types.Message, sub_id: str, platform_name: str):
    """
    Фоновая валидация кода ТВ, кодирование персональной ссылки подписки sonatavpn.ru в Base64
    и отправка на API-шлюз Happ.su.
    """
    # Очищаем код от пробелов и приводим к верхнему регистру
    tv_uid = message.text.strip().replace(" ", "").upper()
    
    # 1. Валидация кода (буквы и цифры, длина от 4 до 7 символов)
    if not tv_uid.isalnum() or len(tv_uid) < 4 or len(tv_uid) > 7:
        logging.warning(f"[Happ TV] Невалидный код от {message.from_user.id}: '{message.text}'")
        await message.answer(
            f"⚠️ <b>Неверный формат кода для {platform_name}!</b>\n\n"
            f"Код сопряжения должен состоять только из латинских букв и цифр (обычно 5 символов).\n"
            f"Пожалуйста, проверьте код на экране ТВ и отправьте заново:",
            parse_mode="HTML"
        )
        return False

    # Формируем точно такую же ссылку, которую генерирует ваш PHP-скрипт
    clean_token = sub_id.strip()
    clean_sub_url = f"https://sn-go.ru/{clean_token}"
    
    # Кодируем ССЫЛКУ подписки в Base64 (требование Happ API для удаленного Web Import)
    encoded_url_payload = base64.b64encode(clean_sub_url.encode('utf-8')).decode('utf-8')
    
    # Официальный шлюз API Happ.su для приема кодов с телевизора
    happ_api_endpoint = f"https://check.happ.su/sendtv/{tv_uid}"   # официальный API Happ (tv.happ.su — это сайт-форма, не API)
    payload_json = {"data": encoded_url_payload}

    logging.info(f"[Happ TV] Попытка отправки ссылки на {platform_name}. User: {message.from_user.id}, UID: {tv_uid}, Ссылка: {clean_sub_url}")

    # Отправляем предварительный статус пользователю
    status_msg = await message.answer(f"⏳ <i>Фоном связываем подписку с вашим {platform_name}...</i>", parse_mode="HTML")

    # 2. HTTP POST-запрос к API
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(happ_api_endpoint, json=payload_json, timeout=aiohttp.ClientTimeout(total=15)) as response:
                response_text = await response.text()
                
                # Если Happ успешно сохранил ссылку в буфер для этого ТВ
                if 200 <= response.status < 300:
                    logging.info(f"[Happ TV] ССЫЛКА ДОСТАВЛЕНА УСПЕШНО. Платформа: {platform_name}, UID: {tv_uid}, Пользователь: {message.from_user.id}, Ответ: {response_text}")
                    
                    success_text = (
                        f"✅ <b>Успешно отправлено на {platform_name}!</b>\n\n"
                        f"Ваша персональная ссылка подписки <code>{clean_sub_url}</code> успешно передана на телевизор по коду <code>{tv_uid}</code>.\n"
                        f"Приложение Happ на ТВ должно автоматически подтянуть настройки вашей локации."
                    )
                    await status_msg.edit_text(text=success_text, parse_mode="HTML")
                    return True
                
                # Если сервер вернул ошибку
                else:
                    logging.error(f"[Happ TV] Ошибка Happ API ({response.status}) для {platform_name}. UID: {tv_uid}. Ответ: {response_text[:300]}")
                    
                    await status_msg.edit_text(
                        f"❌ <b>Ошибка импорта на {platform_name}!</b>\n\n"
                        f"Шлюз вернул статус {response.status}. Вероятнее всего, код <code>{tv_uid}</code> устарел или введен с ошибкой.\n\n"
                        f"Пожалуйста, откройте заново меню <b>Web Import</b> на вашем телевизоре и пришлите новый актуальный код.",
                        parse_mode="HTML"
                    )
                    return False
                    
    except aiohttp.ClientConnectorError:
        logging.error(f"[Happ TV] Ошибка подключения к check.happ.su для {platform_name}.")
        await status_msg.edit_text("⚠️ Ошибка сети: Не удалось установить соединение с сервером импорта Happ. Попробуйте позже.")
        return False
    except asyncio.TimeoutError:
        logging.error(f"[Happ TV] Таймаут операции при отправке на ТВ {tv_uid}.")
        await status_msg.edit_text("⚠️ Время ожидания запроса истекло. Пожалуйста, попробуйте отправить код еще раз.")
        return False
    except Exception as e:
        logging.error(f"[Happ TV] Критическая ошибка API: {e}", exc_info=True)
        await status_msg.edit_text("⚠️ Произошла непредвиденная ошибка при фоновой отправке ссылки на ТВ.")
        return False









@dp.callback_query(F.data.startswith("showqr_"))
async def send_sub_qr_callback(callback: types.CallbackQuery):
    await callback.answer("Генерирую QR-код...")
    
    # Получаем sub_id из callback_data ("showqr_e1a2b3...")
    sub_id = callback.data.split("_")[1]
    
    # Формируем чистую ссылку на сайт, которую распознают VPN-клиенты
    qr_link = f"https://sn-go.ru/{sub_id}"
    
    try:
        # Конфигурируем и создаем QR-код
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_link)
        qr.make(fit=True)

        # Рендерим черно-белое изображение подписки
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Сохраняем картинку прямо в оперативную память сервера
        img_io = io.BytesIO()
        img.save(img_io, format='PNG')
        img_io.seek(0)
        
        # Подготавливаем файл для отправки в aiogram 3.x
        photo_file = BufferedInputFile(img_io.getvalue(), filename="sonata_vpn_qr.png")
        
        # Подпись под фотографией с красивым оформлением через HTML тег <pre>
        caption_text = (
            f"🖼 <b>Ваш QR-код для подключения</b>\n"
            f"━━━━━━━━━━━━━━━━━\n"
            f"<pre>"
            f"Отсканируйте этот QR-код через камеру вашего VPN-клиента "
            f"(Happ, v2rayNG, Streisand, Karing и т.д.) для моментальной настройки подписки."
            f"</pre>"
        )
        
        # Отправляем фото следующим сообщением пользователю в чат
        await callback.message.answer_photo(
            photo=photo_file,
            caption=caption_text,
            parse_mode="HTML"
        )
        
    except Exception as e:
        logging.error(f"Ошибка при создании QR в боте: {e}")
        await callback.message.answer(
            f"⚠️ Не удалось сгенерировать QR-код.\nВаша ссылка для ручного ввода:\n<code>{qr_link}</code>",
            parse_mode="HTML"
        )






# Хэндлер сброса настроек устройства
@dp.callback_query(F.data == "reset_device")
async def reset_device_preferences(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id = callback.from_user.id
    
    clear_user_device_prefs(user_id)
    
    # После очистки вызываем заново хэндлер connect, который запустит опрос сначала!
    await connect(callback, state)













@dp.callback_query(F.data == "back")
async def back_to_main_menu(callback: types.CallbackQuery, state: FSMContext = None):
    await callback.answer()
    
    if state:
        await state.clear()
    
    text = (
        "<a href='https://sn-go.ru/Instruktion'>&#8203;</a>"
        "<b>👋 Привет, добро пожаловать в наш VPN-сервис</b>\n\n"
        "<blockquote>"
        "🖥️ Доступны <b>Белые Списки</b> и серверы разных стран для стабильного обхода блокировок."
        "</blockquote>\n\n"
        "📖 <b>Выберите действие ниже:</b>"
    )
    
    try:
        await callback.message.delete()
    except Exception:
        pass
        
    # Важно: внутри вашей функции send_screen при отправке текста нужно передавать
    # link_preview_options=LinkPreviewOptions(is_disabled=False, prefer_small_media=True)
    await send_screen(callback.message.chat.id, "main", text, main_kb(), effect=True)





from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

@dp.callback_query(F.data == "info")
async def info(callback: types.CallbackQuery):
    await callback.answer()
    text = (
        "⚙️ <b><a href=\"https://t.me/SonataSupport_bot\">Основная поддержка</a></b>\n"
        "📢 <b>Наш канал:</b> <a href=\"https://t.me/Sonata_Information\">Sonata | INFO</a>\n\n"
        "📋 <a href=\"https://sn-go.ru/terms\">Пользовательское соглашение</a>\n"
        "🔒 <a href=\"https://sn-go.ru/privacy\">Политика конфиденциальности</a>\n\n"
        "<i>Информация будет обновляться</i>"
    )

    
    # Создаем клавиатуру с кнопкой Инструкции (ссылка), Нагрузки и Назад
    # Инструкция сама открывается на устройстве и приложении пользователя (из его сохранённого выбора)
    guide_url = "https://sn-go.ru/Instruktion"
    try:
        _row = get_user_from_db(callback.from_user.id)
        if _row and len(_row) > 9 and _row[8]:
            guide_url += f"?os={urllib.parse.quote(str(_row[8]))}"
            if _row[9]:
                guide_url += f"&app={urllib.parse.quote(str(_row[9]))}"
    except Exception as _guide_err:
        logging.warning(f"Не удалось собрать персональную ссылку на инструкцию: {_guide_err}")

    info_kb = InlineKeyboardMarkup(inline_keyboard=[
        # Новая кнопка-ссылка на ваш HTML-сайт с инструкциями
        [InlineKeyboardButton(text="📖 Инструкция", url=guide_url)],
        [InlineKeyboardButton(text="📊 Нагрузка серверов", callback_data="server_status")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
        [InlineKeyboardButton(text="Тех. поддержка", url="https://t.me/SonataSupport_bot", style=ButtonStyle.DANGER)]
    ])
    
    try:
        await show_screen(callback, "info", text, info_kb)
    except Exception:
        pass






@dp.callback_query(F.data == "server_status")
async def server_status(callback: types.CallbackQuery):
    await callback.answer("Получаю данные от серверов...")

    loads = await asyncio.gather(
        fetch_real_server_load(SERVERS[0]),   # Финляндия (fi_1)
        fetch_real_server_load(SERVERS[1]),   # Польша (de_1)
        fetch_real_server_load(SERVERS[2]),   # Обход №1 (ru_bridge_1)
        return_exceptions=True
    )
    load_fi, load_pl, load_ru = [None if isinstance(x, Exception) else x for x in loads]

    def get_status_text(load):
        if load is None:
            return "⚪️ Недоступен"
        if load < 40:
            return f"{load}% — 🟢 Стабильно"
        elif load < 75:
            return f"{load}% — 🟡 Умеренно"
        return f"{load}% — 🔴 Загружен"

    status_text = (
        "<b>📊 Актуальная нагрузка на сервера:</b>\n\n"
        f"🇫🇮 <b>Финляндия:</b> {get_status_text(load_fi)}\n"
        f"🇵🇱 <b>Польша:</b> {get_status_text(load_pl)}\n"
        f"🇮🇪 <b>Обход №1:</b> {get_status_text(load_ru)}\n\n"
        "<i>Данные обновляются в реальном времени. Если сервер загружен, рекомендуем переключиться на другой.</i>"
    )

    back_to_info_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="info")]
    ])

    try:
        await callback.message.edit_caption(caption=status_text, reply_markup=back_to_info_kb, parse_mode="HTML")
    except Exception:
        try:
            await callback.message.edit_text(text=status_text, reply_markup=back_to_info_kb, parse_mode="HTML")
        except Exception:
            pass







def get_discount_price(base_price_rub: int) -> tuple[int, bool]:
    """
    Возвращает (итоговая_цена_руб, активна_ли_скидка).
    Данные берутся напрямую из долговечной Базы Данных SQLite.
    """
    # Вызываем функцию проверки, которую мы добавили в блок работы с БД выше
    is_promo = check_promo_active_db() 
    
    if is_promo:
        # Скидка 30%, округляем до целых рублей
        discount_price = int(base_price_rub * 0.7)
        return discount_price, True
        
    return base_price_rub, False








# Хендлер главного меню покупок (подставьте ваш триггер, например callback_data или команду)
@dp.callback_query(F.data == "buy_menu")
async def show_buy_options(callback: types.CallbackQuery):
    await callback.answer()
    
    kb_buy = InlineKeyboardMarkup(inline_keyboard=[
        # Кнопка ведет на ваш текущий хендлер выбора тарифов (30, 90 дней и т.д.)
        [InlineKeyboardButton(text="🛒 Купить подписку", callback_data="buy")], 
        # Новая кнопка для покупки дополнительного слота
        [InlineKeyboardButton(text="📱 Расширить лимит устройств", callback_data="buy_device_limit")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]
    ])
    
    text = (
        "💳 <b>Магазин Sonata VPN</b>\n\n"
        "Выберите, что вы хотите приобрести:\n\n"
        "<blockquote>• <b>Купить подписку</b> — оформление или продление времени доступа к VPN.\n</blockquote>"
        "<blockquote>• <b>Расширить лимит</b> — покупка дополнительных слотов для одновременного подключения новых устройств.</blockquote>"
    )
    
    await show_screen(callback, "buy", text, kb_buy)





import logging
from aiogram import F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice

# =====================================================================
# 1. БЛОК: ПОКУПКА ДОПОЛНИТЕЛЬНЫХ УСТРОЙСТВ (40 РУБ / ШТ, МИН. 2 ШТ)
# =====================================================================

class CustomDevicesPayment(StatesGroup):
    waiting_for_devices = State()

# Нажатие на кнопку покупки лимита устройств
@dp.callback_query(F.data == "buy_device_limit")
async def start_custom_devices_process(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    
    kb_back = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="buy_menu")]
    ])
    
    text = (
        "📱 <b>Покупка дополнительных слотов устройств</b>\n\n"
        "Стоимость одного дополнительного устройства составляет <b>40 рублей</b>.\n"
        "⚠️ <i>Минимальный заказ — от 2 устройств (80 руб.)</i>\n\n"
        "<blockquote><b>Введите числом в чат, сколько устройств вы хотите докупить:</b></blockquote>"
    )
    
    await state.set_state(CustomDevicesPayment.waiting_for_devices)
    try:
        await callback.message.edit_text(text=text, reply_markup=kb_back, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text=text, reply_markup=kb_back, parse_mode="HTML")


# Прием числа устройств от пользователя
@dp.message(CustomDevicesPayment.waiting_for_devices)
async def process_custom_devices_entered(message: types.Message, state: FSMContext):
    print(f"[DEBUG DEVICES] Пользователь {message.from_user.id} ввел: {message.text}")
    
    kb_back = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="buy_menu")]
    ])

    text_input = message.text.strip()
    
    if not text_input.isdigit():
        await message.answer("⚠️ <b>Пожалуйста, введите корректное число устройств (только цифры)!</b>", parse_mode="HTML", reply_markup=kb_back)
        return
        
    slots_to_buy = int(text_input)
    
    # КРИТИЧЕСКИЙ ПОРОГ: минимум 2 устройства (80 рублей), чтобы чек был больше 50 руб.
    if slots_to_buy < 2:
        await message.answer("❌ <b>Минимальный заказ — от 2 устройств (80 руб.)</b>\n\nПожалуйста, введите число от 2 и более:", parse_mode="HTML", reply_markup=kb_back)
        return

    total_price = slots_to_buy * 40
    
    try:
        final_price_rub, is_promo = get_discount_price(total_price)
        print(f"[DEBUG DEVICES] Скидка: final_price_rub={final_price_rub}, is_promo={is_promo}")
    except Exception as e:
        logging.error(f"Ошибка при расчете скидки устройств в боте: {e}")
        await message.answer("❌ Произошла ошибка при расчете стоимости.")
        return
    
    # Защита от багов рефералки
    if not final_price_rub or final_price_rub <= 0:
        print(f"[WARN DEVICES] Рефералка вернула некорректную цену: {final_price_rub}. Сброс на базовую.")
        final_price_rub = total_price
        is_promo = False

    calculated_amount = int(final_price_rub * 100)
    
    await state.clear()

    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить {slots_to_buy} устр. — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="buy_menu")]
    ])

    try:
        await message.answer_invoice(
            title=f"Слоты устройств (+{slots_to_buy} шт.) {'-30%' if is_promo else ''}",
            description=f"Расширение лимита на {slots_to_buy} дополнительных устройств.",
            payload=f"addslots_{slots_to_buy}", 
            provider_token=PROVIDER_TOKEN,
            currency="RUB",
            prices=[LabeledPrice(label=f"Доп. устройства (+{slots_to_buy} устр.)", amount=calculated_amount)], 
            start_parameter=f"vpn-add-{slots_to_buy}-slots",
            reply_markup=invoice_kb
        )
        print(f"[DEBUG DEVICES] Инвойс успешно отправлен!")
    except Exception as e:
        logging.error(f"Ошибка при отправке инвойса устройств в боте: {e}")


# =====================================================================
# 2. БЛОК: ПОДНЕВНАЯ ОПЛАТА ПОДПИСКИ (ОТ 8 ДНЕЙ, 10 РУБ / ДЕНЬ)
# =====================================================================

class CustomDaysPayment(StatesGroup):
    waiting_for_days = State()

# Нажатие на кнопку подневной оплаты
@dp.callback_query(F.data == "pay_custom_days")
async def start_custom_days_process(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    
    kb_back = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="buy")]
    ])
    
    text = (
        "📆 <b>Подневной тариф Sonata VPN</b>\n\n"
        "Стоимость подписки составляет <b>10 рублей за 1 день</b>.\n"
        "⚠️ <i>Минимальный срок заказа — 8 дней (60 руб.)</i>\n\n"
        "<blockquote><b>Введите числом в чат, сколько дней подписки вы хотите купить:</b></blockquote>"
    )
    
    await state.set_state(CustomDaysPayment.waiting_for_days)
    try:
        await callback.message.edit_text(text=text, reply_markup=kb_back, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text=text, reply_markup=kb_back, parse_mode="HTML")


# Прием числа дней от пользователя
@dp.message(CustomDaysPayment.waiting_for_days)
async def process_custom_days_entered(message: types.Message, state: FSMContext):
    print(f"[DEBUG DAYS] Пользователь {message.from_user.id} ввел: {message.text}")
    
    kb_back = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="buy")]
    ])

    text_input = message.text.strip()
    
    if not text_input.isdigit():
        await message.answer("⚠️ <b>Пожалуйста, введите корректное число дней (только цифры)!</b>", parse_mode="HTML", reply_markup=kb_back)
        return
        
    days = int(text_input)
    
    # КРИТИЧЕСКИЙ ПОРОГ: минимум 6 дней (60 рублей), чтобы чек был строго больше 50 рублей
    if days < 8:
        await message.answer("❌ <b>Минимальный заказ для этого тарифа — от 8 дней (80 руб.)</b>\n\nПожалуйста, введите число от 8 и более:", parse_mode="HTML", reply_markup=kb_back)
        return

    total_price = days * 10
    
    try:
        final_price_rub, is_promo = get_discount_price(total_price)
        print(f"[DEBUG DAYS] Скидка: final_price_rub={final_price_rub}, is_promo={is_promo}")
    except Exception as e:
        logging.error(f"Ошибка при расчете скидки дней в боте: {e}")
        await message.answer("❌ Произошла ошибка при расчете стоимости.")
        return
    
    # Защита от багов рефералки
    if not final_price_rub or final_price_rub <= 0:
        print(f"[WARN DAYS] Рефералка вернула некорректную цену: {final_price_rub}. Сброс на базовую.")
        final_price_rub = total_price
        is_promo = False

    calculated_amount = int(final_price_rub * 100)

    await state.clear()

    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить {days} дн. — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="buy")]
    ])

    try:
        await message.answer_invoice(
            title=f"Подписка на {days} дней {'-30%' if is_promo else ''}",
            description=f"Индивидуальный тариф доступа к VPN Sonata на {days} дней.",
            payload=f"customdays_{days}", 
            provider_token=PROVIDER_TOKEN,
            currency="RUB",
            prices=[LabeledPrice(label=f"Подписка на {days} дн.", amount=calculated_amount)], 
            start_parameter=f"vpn-custom-{days}-days",
            reply_markup=invoice_kb
        )
        print(f"[DEBUG DAYS] Инвойс успешно отправлен!")
    except Exception as e:
        logging.error(f"Ошибка при отправке инвойса дней в боте: {e}")










import time
import logging
from aiogram import F, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ВЫБОР ТАРИФА (Вызывается по кнопке "buy" или "back" из инвойса)
@dp.callback_query(F.data == "buy")
async def subscription(callback: types.CallbackQuery):
    await callback.answer()
    
    user_id = callback.from_user.id
    try:
        await callback.message.delete()
    except Exception:
        pass
        
    # --- 1. ВЫЧИСЛЕНИЕ ВРЕМЕНИ ПОДПИСКИ ИЗ ВАШЕЙ БД ---
    try:
        # Получаем данные пользователя из вашей функции БД
        db_data = get_user_from_db(user_id)
        
        status_sub = "⚪️ Нет активной подписки"  # Значение по умолчанию
        
        if db_data and len(db_data) > 4:
            db_role = db_data[5] if len(db_data) > 5 and db_data[5] is not None else "user"
            
            # Определение роли (Владелец / Администрация / Пользователь)
            if user_id == ADMIN_ID:
                role = "creator"
            else:
                role = db_role

            # Флаг премиум-ролей для безлимита
            is_premium_role = role in ["creator", "admin", "ambassador", "partner"]

            # Извлекаем timestamp окончания подписки по индексу 4
            expiry_timestamp = db_data[4] if db_data[4] is not None else 0
            current_time = time.time()
            
            days_left = 0
            if expiry_timestamp > current_time:
                days_left = int((expiry_timestamp - current_time) / (24 * 3600))

            # Формируем статус-текст точно так же, как в кабинете
            if days_left > 3000 or is_premium_role:
                status_sub = "<b>🟢 ∞ Безлимитная подписка</b>"
            elif days_left > 0:
                status_sub = f"🟢 Активна (осталось {days_left} дн.)"
            else:
                status_sub = "🔴 Не активна (требуется оплата)"
        else:
            status_sub = "⚪️ Нет активной подписки"
            
    except Exception as e:
        logging.error(f"Ошибка при получении expiry_time в меню тарифов: {e}")
        status_sub = "⚠️ <i>Не удалось загрузить данные</i>"

    # --- 2. РАСЧЕТ ДИНАМИЧЕСКИХ СКИДОК ---
    p30, is_promo, pct30 = get_discount_price_ex(150, user_id)
    p90, _, _ = get_discount_price_ex(350, user_id)
    p150, _, _ = get_discount_price_ex(650, user_id)
    p365, _, _ = get_discount_price_ex(1099, user_id)
    
    prefix = "🔥 " if is_promo else "💳 "
    
    # --- 3. КЛАВИАТУРА ТАРИФОВ (СО СТРОГИМИ ЛИМИТАМИ ОТ 50+ РУБ) ---
    buy_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{prefix}1 месяц (5 устр.) — {p30} руб.", callback_data="pay_30_days")],
        [InlineKeyboardButton(text=f"{prefix}3 месяца (10 устр.) — {p90} руб.", callback_data="pay_90_days")],
        [InlineKeyboardButton(text=f"{prefix}5 месяцев (20 устр.) — {p150} руб.", callback_data="pay_150_days")],
        [InlineKeyboardButton(text=f"{prefix}1 год (Безлимит устр.) — {p365} руб.", callback_data="pay_365_days")],
        [InlineKeyboardButton(text="📆 Свой тариф (10 руб/день, от 6 дн.)", callback_data="pay_custom_days")],
        [InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="buy_menu")]
    ])
    
    # --- 4. КРАСИВОЕ ТЕКСТОВОЕ ОФОРМЛЕНИЕ МЕНЮ ---
    promo_header = "🔥 <b>Внимание! Действует скидка 30% на все помесячные тарифы!</b>\n\n" if is_promo else ""
    _personal = get_discount_info(150, user_id)
    if _personal["source"] == "personal":
        _o = get_best_offer(user_id)
        promo_header = f"🎁 <b>Ваша персональная скидка −{pct30}%</b> уже учтена в ценах ниже (до {_ret_date(_o['expires_ts'])} МСК)\n\n"
    
    caption_text = (
        f"{promo_header}"
        "💳 <b>Выбор тарифа:</b>\n"
        "────────────────\n"
        f"👤 <b>Ваш ID:</b> <code>{user_id}</code>\n"
        f"📊 <b>Статус подписки:</b> {status_sub}\n"
        "────────────────\n\n"
        " <blockquote><b>Доступные варианты подписки:</b></blockquote>"
    )
    
    # --- 5. ОТПРАВКА С ВИДЕО ИЛИ ОБЫЧНЫМ ТЕКСТОМ ---
    await send_screen(callback.message.chat.id, "buy", caption_text, buy_kb)












# КНОПКА «НАЗАД» ВНУТРИ ИНВОЙСОВ
@dp.callback_query(F.data == "back_to_tariffs")
async def back_to_tariffs(callback: types.CallbackQuery):
    await subscription(callback)


# 1 МЕСЯЦ (5 устройств)
@dp.callback_query(F.data == "pay_30_days")
async def send_invoice_30(callback: types.CallbackQuery, bot: Bot):
    await callback.answer()
    try: await callback.message.delete()
    except Exception: pass
        
    await get_vpn_config_clean(callback.from_user.id, callback.from_user.username or "")
    final_price_rub, is_promo, _disc_pct = get_discount_price_ex(150, callback.from_user.id)
    
    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Подписка на 1 месяц {('-' + str(_disc_pct) + '%') if is_promo else ''}",
        description="Доступ к VPN Sonata на 30 дней. Лимит: до 5 устройств одновременно.",
        payload="vpn_30_days_subscription",
        provider_token=PROVIDER_TOKEN,
        currency="RUB",
        prices=[LabeledPrice(label="1 месяц (5 устр.)", amount=final_price_rub * 100)],
        start_parameter="vpn-sub-30-days",
        reply_markup=invoice_kb
    )

# 3 МЕСЯЦА (10 устройств)
@dp.callback_query(F.data == "pay_90_days")
async def send_invoice_90(callback: types.CallbackQuery, bot: Bot):
    await callback.answer()
    try: await callback.message.delete()
    except Exception: pass
        
    await get_vpn_config_clean(callback.from_user.id, callback.from_user.username or "")
    final_price_rub, is_promo, _disc_pct = get_discount_price_ex(350, callback.from_user.id)
    
    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Подписка на 3 месяца {('-' + str(_disc_pct) + '%') if is_promo else ''}",
        description="Доступ к VPN Sonata на 90 дней. Лимит: до 10 устройств одновременно.",
        payload="vpn_90_days_subscription",
        provider_token=PROVIDER_TOKEN,
        currency="RUB",
        prices=[LabeledPrice(label="3 месяца (10 устр.)", amount=final_price_rub * 100)],
        start_parameter="vpn-sub-90-days",
        reply_markup=invoice_kb
    )

# 5 МЕСЯЦЕВ (20 устройств)
@dp.callback_query(F.data == "pay_150_days")
async def send_invoice_150(callback: types.CallbackQuery, bot: Bot):
    await callback.answer()
    try: await callback.message.delete()
    except Exception: pass
        
    await get_vpn_config_clean(callback.from_user.id, callback.from_user.username or "")
    final_price_rub, is_promo, _disc_pct = get_discount_price_ex(650, callback.from_user.id)
    
    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Подписка на 5 месяцев {('-' + str(_disc_pct) + '%') if is_promo else ''}",
        description="Доступ к VPN Sonata на 150 дней. Лимит: до 20 устройств одновременно.",
        payload="vpn_150_days_subscription",
        provider_token=PROVIDER_TOKEN,
        currency="RUB",
        prices=[LabeledPrice(label="5 месяцев (20 устр.)", amount=final_price_rub * 100)],
        start_parameter="vpn-sub-150-days",
        reply_markup=invoice_kb
    )

# 🔥 НОВЫЙ ТАРИФ: 1 ГОД (Безлимит устройств)
@dp.callback_query(F.data == "pay_365_days")
async def send_invoice_365(callback: types.CallbackQuery, bot: Bot):
    await callback.answer()
    try: await callback.message.delete()
    except Exception: pass
        
    await get_vpn_config_clean(callback.from_user.id, callback.from_user.username or "")
    final_price_rub, is_promo, _disc_pct = get_discount_price_ex(1099, callback.from_user.id)
    
    invoice_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить — {final_price_rub} руб.", pay=True)],
        [InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Безлимитная подписка на 1 год {('-' + str(_disc_pct) + '%') if is_promo else ''}",
        description="Максимальный доступ к VPN Sonata на 365 дней. ПОЛНЫЙ БЕЗЛИМИТ по устройствам!",
        payload="vpn_365_days_subscription",
        provider_token=PROVIDER_TOKEN,
        currency="RUB",
        prices=[LabeledPrice(label="1 год (Безлимит)", amount=final_price_rub * 100)],
        start_parameter="vpn-sub-365-days",
        reply_markup=invoice_kb
    )






@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or f"user_{user_id}"
    
    # Получаем payload, который мы указывали при создании инвойса
    payload = message.successful_payment.invoice_payload
    logging.info(f"💳 [ПЛАТЕЖ] Успешная оплата от {user_id}. Payload: {payload}")
    
    # Определяем количество дней и ЛИМИТ УСТРОЙСТВ в зависимости от купленного тарифа
    days_to_add = 0
    device_limit = 5  # Дефолтное значение
    tariff_name = ""



    # ==========================================================
    # КЕЙС А: ПОЛЬЗОВАТЕЛЬ КУПИЛ РАСШИРЕНИЕ ЛИМИТА УСТРОЙСТВ
    # ==========================================================
    if payload.startswith("addslots_") or payload == "add_1_device_slot":
        # Извлекаем количество купленных устройств (если старый payload "add_1_device_slot", то ставим 1)
        if payload == "add_1_device_slot":
            slots_bought = 1
        else:
            try:
                slots_bought = int(payload.split("_")[1])
            except (IndexError, ValueError):
                slots_bought = 1

        user_data = get_user_from_db(user_id)
        if not user_data:
            await message.answer("❌ Произошла ошибка: профиль не найден. Обратитесь в поддержку.")
            return

        current_config = user_data[2] if user_data[2] is not None else ""
        sub_id = user_data[3] if user_data[3] is not None else ""
        expiry_timestamp = user_data[4] if user_data[4] is not None else 0
        current_limit = user_data[10] if (len(user_data) > 10 and user_data[10] is not None) else 5
        
        # Прибавляем именно то количество устройств, которое оплатил пользователь
        new_limit = current_limit + slots_bought

        try:
            # 1. Записываем новый суммарный лимит в локальную SQLite
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET device_limit = ? WHERE user_id = ?", (new_limit, user_id))
            conn.commit()
            conn.close()

            asyncio.create_task(sync_user_to_miniapp(user_id))

            # 2. Подготавливаем base64
            base64_payload = base64.b64encode(current_config.strip().encode('utf-8')).decode('utf-8')

            # 3. Мгновенно синхронизируем новые лимиты устройств с вашим сайтом sn-go.ru
            await send_sub_to_website(
                token=sub_id, 
                b64_content=base64_payload, 
                expiry=expiry_timestamp, 
                device_limit=new_limit
            )

            # 4. Радуем пользователя
            await message.answer(
                f"🎉 <b>Слоты успешно добавлены! Спасибо за покупку!</b>\n\n"
                f"<blockquote>📱 Ваш лимит одновременных устройств увеличен.\n"
                f"📥 Куплено дополнительных слотов: <b>+{slots_bought} шт.</b>\n"
                f"🔄 Прежний лимит: <code>{current_limit} устр.</code>\n"
                f"🚀 Новый суммарный лимит: <b>{new_limit} устр.</b>\n\n"
                f"Настройки применились автоматически. Приятного пользования Sonata VPN! 😉</blockquote>",
                parse_mode="HTML"
            )
            return  # Завершаем выполнение, на сервер X-UI лишний раз не ходим!
        except Exception as limit_err:
            logging.error(f"Ошибка начисления слота устройств для {user_id}: {limit_err}", exc_info=True)
            await message.answer("⚠️ Оплата прошла, но возникла ошибка обновления лимита. Напишите администратору.")
            return

    # ==========================================================
    # КЕЙС Б: ПОЛЬЗОВАТЕЛЬ ВЫБРАЛ ПОДНЕВНОЙ ТАРИФ (ПРОИЗВОЛЬНЫЕ ДНИ)
    # ==========================================================
    elif payload.startswith("customdays_"):
        try:
            days_to_add = int(payload.split("_")[1])
            tariff_name = f"{days_to_add} дн."
        except (IndexError, ValueError):
            logging.error(f"Ошибка разбора подневного payload: {payload}")
            await message.answer("⚠️ Ошибка обработки тарифа. Обратитесь в техподдержку.")
            return

    # ==========================================================
    # КЕЙС В: ВАШИ СТАНДАРТНЫЕ ФИКСИРОВАННЫЕ ТАРИФЫ
    # ==========================================================
    if payload == "vpn_30_days_subscription":
        days_to_add = 30
        device_limit = 5
        tariff_name = "1 месяц (до 5 устройств)"
    elif payload == "vpn_90_days_subscription":
        days_to_add = 90
        device_limit = 10
        tariff_name = "3 месяца (до 10 устройств)"
    elif payload == "vpn_150_days_subscription":
        days_to_add = 150
        device_limit = 20
        tariff_name = "5 месяцев (до 20 устройств)"
    elif payload == "vpn_365_days_subscription":  # 🔥 ТАРИФ НА ГОД
        days_to_add = 365
        device_limit = 999  # БЕЗЛИМИТ устройств
        tariff_name = "1 год (🚀 Безлимит устройств)"
        
    if days_to_add > 0:
        try:
            # 1. Сначала проверяем текущий лимит в БД, чтобы не ухудшить условия пользователя
            user_data_before = get_user_from_db(user_id)
            # Извлекаем текущий лимит из 10-й колонки SQLite
            current_db_limit = user_data_before[10] if (user_data_before and len(user_data_before) > 10 and user_data_before[10] is not None) else 5

            # 🔄 Если к моменту оплаты прошлая подписка уже истекла — старый лимит (999/докупленные слоты) не сохраняем
            try:
                _old_exp = int(user_data_before[4]) if (user_data_before and user_data_before[4] is not None) else 0
            except (ValueError, TypeError):
                _old_exp = 0
            _old_role = user_data_before[5] if (user_data_before and len(user_data_before) > 5) else None
            if _old_exp > 0 and _old_exp <= int(time.time()) and not _is_limit_exempt(user_id, _old_role):
                current_db_limit = DEFAULT_DEVICE_LIMIT
            
            # 🔥 ЗАЩИТА: Если у пользователя уже безлимит (999) or лимит выше, оставляем его!
            if current_db_limit >= 999 or current_db_limit > device_limit:
                device_limit = current_db_limit

            # Начисляем дни на ВСЕ сервера и синхронизируем с локальной БД
            await renew_vpn_subscription_flexible(user_id=user_id, days=days_to_add, username=username)
            
            # Достаем обновленные данные из вашей БД
            user_data = get_user_from_db(user_id)
            updated_expiry = user_data[4] if (user_data and len(user_data) > 4) else 0
            current_config = user_data[2] if (user_data and len(user_data) > 2) else ""
            sub_id = user_data[3] if (user_data and len(user_data) > 3) else ""
            
            # Кодируем актуальный конфиг в base64 для сайта
            base64_payload = base64.b64encode(current_config.strip().encode('utf-8')).decode('utf-8')
            expiry_date = dt.datetime.fromtimestamp(updated_expiry).strftime('%d.%m.%Y в %H:%M')
            
            # 2. Сохраняем итоговый защищенный лимит устройств в локальную базу данных бота
            add_or_update_user(
                user_id=user_id,
                username=username,
                vpn_config=current_config,
                github_raw_url=sub_id,
                expiry_time=updated_expiry,
                device_limit=device_limit
            )
            
            # 3. 🔥 МГНОВЕННАЯ СИНХРОНИЗАЦИЯ С САЙТОМ (sn-go.ru)
            try:
                await send_sub_to_website(
                    token=sub_id, 
                    b64_content=base64_payload, 
                    expiry=updated_expiry, 
                    device_limit=device_limit
                )
                logging.info(f"🔄 [СИНХРОНИЗАЦИЯ] На сайт успешно передан лимит {device_limit} для {user_id}")
            except Exception as site_err:
                logging.error(f"Не удалось отправить новый лимит на сайт: {site_err}")
            
            # =====================================================================
            # 🔥 ФОНОВЫЙ БЛОК: НАЧИСЛЕНИЕ ДВУХУРОВНЕВЫХ ПАРТНЕРСКИХ БОНУСОВ (28% и 9%)
            # =====================================================================
            try:
                # Получаем полную стоимость платежа в копейках напрямую из объекта сообщения Telegram
                total_amount_coins = message.successful_payment.total_amount
                
                # Ищем, закреплены ли за оплатившим пользователем партнеры в таблице партнерки
                partners = get_partners_for_user(user_id)
                
                if partners:
                    partner_1st_lvl, partner_2nd_lvl = partners
                    
                    # 1. Начисление 28% партнеру 1-го уровня (кто пригласил напрямую)
                    if partner_1st_lvl:
                        bonus_1st_coins = total_amount_coins * 0.28
                        await add_partner_balance(
                            partner_id=partner_1st_lvl, 
                            amount=bonus_1st_coins, 
                            level=1, 
                            from_user_id=user_id,
                            bot=bot
                        )
                        
                    # 2. Начисление 9% партнеру 2-го уровня (кто пригласил этого партнера)
                    if partner_2nd_lvl:
                        bonus_2nd_coins = total_amount_coins * 0.09
                        await add_partner_balance(
                            partner_id=partner_2nd_lvl, 
                            amount=bonus_2nd_coins, 
                            level=2, 
                            from_user_id=user_id,
                            bot=bot
                        )
            except Exception as partner_err:
                # Обернуто в try/except, чтобы ошибки партнерки ни в коем случае не ломали основную выдачу VPN
                logging.error(f"Ошибка в фоновом начислении партнерских бонусов: {partner_err}", exc_info=True)
            # =====================================================================

            # Формируем красивый вывод лимита для сообщения
            limit_display_text = "🚀 БЕЗЛИМИТ" if device_limit >= 999 else f"{device_limit} устр."
            
            await message.answer(
                f"🎉 <b>Оплата прошла успешно! Спасибо за покупку!</b>\n\n"
                f"📦 Тариф: <b>{tariff_name} (+{days_to_add} дн.)</b>\n"
                f"📅 Подписка продлена до: <b>{expiry_date}</b>\n"
                f"📱 Доступный лимит устройств: <b>{limit_display_text}</b>\n\n"
                f"<i>✨ Лимиты устройств и сервера успешно обновлены! Вы можете зайти в меню «Подключиться», выбрать свое устройство и импортировать обновленный ключ подписки.</i>",
                parse_mode="HTML"
            )
            # 🎯 ретеншн: журнал покупки, списание применённой скидки, благодарность за продление
            try:
                await ret_on_purchase(bot, user_id, payload, days_to_add, int(message.successful_payment.total_amount // 100))
            except Exception as ret_err:
                logging.error(f"[RET] Ошибка ret_on_purchase: {ret_err}", exc_info=True)
        except Exception as e:
            logging.error(f"Ошибка при начислении дней после оплаты для {user_id}: {e}", exc_info=True)
            await message.answer(
                "⚠️ <b>Оплата получена, но произошел сбой автоматического обновления серверов.</b>\n"
                "Не переживайте! Пожалуйста, напишите администратору или в поддержку, вам мгновенно активируют подписку вручную.",
                parse_mode="HTML"
            )
    else:
        logging.error(f"Неизвестный payload платежа: {payload}")
        await message.answer("⚠️ Произошла ошибка: неизвестный тип подписки.")








from aiogram.types import LabeledPrice

@dp.message(F.web_app_data)
async def handle_miniapp_data(message: types.Message, bot: Bot):
    # Получаем строку от Mini App (работает, если запущено из Menu или Reply кнопок)
    incoming_data = message.web_app_data.data
    user_id = message.from_user.id
    username = message.from_user.username or ""
    
    # Сначала запрашиваем свежие данные юзера из вашей локальной БД, чтобы передать их сайту
    user_data = get_user_from_db(user_id)
    # Предполагаем структуру вашей БД: [username, vless_configs, sub_id, expiry_seconds, ...]
    current_expiry = user_data[4] if (user_data and len(user_data) > 4) else 0
    current_config = user_data[2] if (user_data and len(user_data) > 2) else ""
    current_sub_id = user_data[3] if (user_data and len(user_data) > 3) else ""

    # СРАЗУ СИНХРОНИЗИРУЕМ ДАННЫЕ С САЙТОМ ПРИ ОТКРЫТИИ/ВЗАИМОДЕЙСТВИИ
    await sync_user_to_miniapp(
        user_id=user_id,
        username=username,
        vpn_config=current_config,
        expiry_time=current_expiry,
        github_raw_url=current_sub_id
    )

    # -------------------------------------------------------------
    # 💳 ЛОГИКА 1: ОБРАБОТКА ОПЛАТЫ ТАРИФОВ
    # -------------------------------------------------------------
    if incoming_data.startswith("pay_"):
        await get_vpn_config_clean(user_id, username)
        
        if incoming_data == "pay_30_days":
            title = "Подписка на VPN (30 дней)"
            description = "Продление доступа к подписке VPN Sonata на 1 месяц."
            payload = "vpn_30_days_subscription"
            start_param = "vpn-sub-30-days"
            base_price = 150
            price_label = "1 месяц подписки"
            
        elif incoming_data == "pay_90_days":
            title = "Подписка на VPN (3 месяца)"
            description = "Продление доступа к подписке VPN Sonata на 3 месяца."
            payload = "vpn_90_days_subscription"
            start_param = "vpn-sub-90-days"
            base_price = 350
            price_label = "3 месяца подписки"
            
        elif incoming_data == "pay_150_days":
            title = "Подписка на VPN (5 месяцев)"
            description = "Продление доступа к подписке VPN Sonata на 5 месяцев."
            payload = "vpn_150_days_subscription"
            start_param = "vpn-sub-150-days"
            base_price = 650
            price_label = "5 месяцев подписки"
        else:
            return

        final_price_rub, is_promo, _disc_pct = get_discount_price_ex(base_price, message.from_user.id)
        if is_promo:
            title += f" -{_disc_pct}%"

        try:
            invoice_link = await bot.create_invoice_link(
                title=title,
                description=description,
                payload=payload,
                provider_token=PROVIDER_TOKEN,
                currency="RUB",
                prices=[LabeledPrice(label=price_label, amount=int(final_price_rub * 100))],
                start_parameter=start_param
            )
            
            await message.answer(
                f"💰 Ссылка для оплаты тарифа **{title}** сформирована!\n"
                f"Нажмите кнопку ниже, чтобы перети к оплате через ЮKassa.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=f"💳 Оплатить — {final_price_rub} руб.", url=invoice_link)]
                ]),
                parse_mode="Markdown"
            )
        except Exception as e:
            await message.answer("⚠️ Не удалось создать платежную сессию. Попробуйте позже.")
            logging.error(f"Ошибка MiniApp Invoice link: {e}")

    # -------------------------------------------------------------
    # 🎁 ЛОГИКА 2: ОБРАБОТКА И АКТИВАЦИЯ ПРОМОКОДОВ
    # -------------------------------------------------------------
    elif incoming_data.startswith("promo_"):
        promo_code = incoming_data.replace("promo_", "").strip().upper()
        
        # 1. Проверяем купон в БД
        result = activate_promo_in_db(promo_code, user_id)
        
        if result == "NOT_FOUND":
            await message.answer(f"❌ Промокод **{promo_code}** не существует.")
        elif result == "YOU_ALREADY_USED":
            await message.answer(f"⚠️ Вы уже активировали промокод **{promo_code}** ранее.")
        elif result == "ALREADY_USED":
            await message.answer(f"🚫 Промокод **{promo_code}** исчерпал лимиты.")
            
        elif isinstance(result, int):
            # 2. Начисляем дни на X-UI панели и пишем в локальную БД Amvera
            await renew_vpn_subscription_flexible(user_id=user_id, days=result, username=username)
            
            # 3. Достаем ОБНОВЛЕННЫЕ данные из локальной БД после начисления дней
            updated_user = get_user_from_db(user_id)
            new_expiry = updated_user[4] if (updated_user and len(updated_user) > 4) else 0
            new_config = updated_user[2] if (updated_user and len(updated_user) > 2) else ""
            new_sub_id = updated_user[3] if (updated_user and len(updated_user) > 3) else ""
            
            # 🔥 ЖЕЛЕЗНАЯ СВЯЗЬ: Бот САМ отправляет обновленные данные по вашей ссылке!
            await sync_user_to_miniapp(
                user_id=user_id,
                username=username,
                vpn_config=new_config,
                expiry_time=new_expiry,
                github_raw_url=new_sub_id
            )
            
            await message.answer(
                f"🎉 **Успешная активация!**\n\n"
                f"Промокод **{promo_code}** успешно применен.\n"
                f"Вам начислено **{result} дн.** к вашей подписке.\n"
                f"Данные на сайте успешно обновлены! 🚀",
                parse_mode="Markdown"
            )
        else:
            await message.answer("⚠️ Ошибка базы данных при обработке промокода.")







# --- АДМИН-ПАНЕЛЬ: РАССЫЛКА, ПОДАРКИ С ССЫЛКАМИ И ОТЗЫВ ---

@dp.message(Command("send"))
async def admin_send_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    # Очищаем текст от самой команды /send
    raw_text = message.text.replace("/send", "").strip()
    
    if not raw_text:
        await message.answer(
            "⚠️ <b>Ошибка:</b> Пустая команда.\n\n"
            "• Для личного сообщения: <code>/send ID Текст</code>\n"
            "• Для общей рассылки: <code>/send Текст для всех</code>"
        )
        return

    # Разбиваем текст по первому пробелу, чтобы проверить, указан ли ID
    parts = raw_text.split(maxsplit=1)
    first_word = parts[0]

    # КЕЙС 1: Если первое слово состоит только из цифр, отправляем ЛИЧНОЕ сообщение
    if first_word.isdigit() and len(first_word) >= 5: 
        if len(parts) < 2:
            await message.answer("⚠️ <b>Ошибка:</b> Вы указали ID, но забыли написать текст сообщения.")
            return
            
        target_user_id = int(first_word)
        text_to_send = parts[1].strip()

        try:
            await bot.send_message(chat_id=target_user_id, text=text_to_send, parse_mode="HTML")
            await message.answer(f"✅ <b>Личное сообщение доставлено</b> пользователю <code>{target_user_id}</code>")
        except Exception as e:
            await message.answer(f"❌ <b>Ошибка доставки:</b> Пользователь заблокировал бота или ID не существует.\n<i>({e})</i>")
        return

    # КЕЙС 2: Если первого слова-цифры нет, запускаем МАССОВУЮ рассылку (ваш оригинальный код)
    all_users = get_all_users_from_db()
    await message.answer(f"⏳ <b>Начата массовая рассылка</b> для {len(all_users)} пользователей...")
    
    success_count = 0
    for user_id in all_users:
        try:
            await bot.send_message(chat_id=user_id, text=raw_text, parse_mode="HTML")
            success_count += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass

    await message.answer(f"✅ <b>Массовая рассылка завершена успешно!</b>\nДоставлено сообщений: {success_count} из {len(all_users)}")


from aiogram import types
from aiogram.filters import Command

@dp.message(Command("gift"), IsAdmin())
async def admin_gift_sub(message: types.Message):
    try:
        parts = message.text.split()
        target_user_id = int(parts[1])  
        days_to_add = int(parts[2])     
    except (IndexError, ValueError):
        await message.answer(
            "⚠️ <b>Неверный формат!</b> Пишите так:\n"
            "<code>/gift ID_ПОЛЬЗОВАТЕЛЯ ДНИ</code>\n\n"
            "Пример: <code>/gift 584930211 5</code>",
            parse_mode="HTML"
        )
        return

    await message.answer(f"⏳ Связываюсь с панелью X-UI для выдачи подписки на {days_to_add} дн. пользователю {target_user_id}...")

    # Вызываем функцию гибкого продления
    sub_id = await renew_vpn_subscription_flexible(target_user_id, days_to_add)
    
    if sub_id:
        conn = sqlite3.connect(DB_PATH); conn.cursor().execute("UPDATE users SET actions_gift = actions_gift + 1 WHERE user_id = ?", (message.from_user.id,)); conn.commit(); conn.close()
        await get_vpn_config_clean(target_user_id)
        
        # Выводим только подтверждение без лишних ссылок
        await message.answer(
            f"🎉 <b>Успех! Подписка выдана.</b>\n\n"
            f"<blockquote>👤 Пользователь: {target_user_id}\n"
            f"⏳ Продлено на: {days_to_add} дней\n"
            f"🟢 Статус: Успешно обновлено в X-UI</blockquote>",
            parse_mode="HTML"
        )
        
        try:
            await message.bot.send_message(
                chat_id=target_user_id,
                text=f"✚ <b>Внесены изменения от администратора!</b>\n"
                     f"Ваша подписка успешно активирована на {days_to_add} дней. Проверьте ваш Личный кабинет!",
                parse_mode="HTML"
            )
        except Exception:
            pass
    else:
        await message.answer("❌ <b>Ошибка X-UI панели:</b> Не удалось продлить подписку. Убедитесь, что пользователь нажал /start и существует в панели.")


@dp.message(Command("revoke"), IsAdmin())
async def admin_revoke_sub(message: types.Message):
    try:
        parts = message.text.split()
        target_user_id = int(parts[1])
    except (IndexError, ValueError):
        await message.answer("⚠️ <b>Неверный формат!</b> Пишите так:\n<code>/revoke ID_ПОЛЬЗОВАТЕЛЯ</code>", parse_mode="HTML")
        return

    await message.answer(f"⏳ Отзываю подписку у пользователя {target_user_id} в панели X-UI...")

    success = await revoke_vpn_subscription(target_user_id)
    
    if success:
        # === СИНХРОНИЗАЦИЯ: ОБНУЛЯЕМ СРОК В КОЛОНКЕ expiry_time (индекс) ===
        current_time = int(time.time())
        target_sub_id = "e" + hashlib.md5(str(target_user_id).encode()).hexdigest()[:15]
        
        # Записываем пустые конфиги и текущее Unix-время (что означает окончание подписки прямо сейчас)
        add_or_update_user(target_user_id, "", "", target_sub_id, current_time)
        asyncio.create_task(send_sub_to_website(target_sub_id, "", current_time))

        # =======================================================================

        await message.answer(
            f"🛑 <b>Доступ аннулирован!</b>\n\n"
            f"<blockquote>👤 Пользователь: {target_user_id}\n"
            f"🔴 Статус: Подписка досрочно завершена и сброшена в БД\n"
            f"🔒 Доступ: Заблокирован в панели X-UI</blockquote>",
            parse_mode="HTML"
        )
        
        try:
            await message.bot.send_message(
                chat_id=target_user_id,
                text="⚠️ <b>Ваша VPN подписка была аннулирована или досрочно завершена администратором.</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass
    else:
        await message.answer("❌ <b>Ошибка X-UI панели:</b> Не удалось отозвать подписку. Возможно, пользователя нет в панели.")


@dp.message(Command("set_limit"), IsAdmin())
async def admin_set_device_limit(message: types.Message):
    try:
        parts = message.text.split()
        target_user_id = int(parts[1])  # ID пользователя
        new_limit = int(parts[2])       # Новый лимит устройств
    except (IndexError, ValueError):
        await message.answer(
            "⚠️ <b>Неверный формат!</b> Пишите так:\n"
            "<code>/set_limit ID_ПОЛЬЗОВАТЕЛЯ ЛИМИТ</code>\n\n"
            "Пример (поставить 10 устройств): <code>/set_limit 584930211 10</code>\n"
            "Пример (сделать безлимит): <code>/set_limit 584930211 999</code>",
            parse_mode="HTML"
        )
        return

    if new_limit < 1:
        await message.answer("❌ Лимит устройств не может быть меньше 1.")
        return

    await message.answer(f"⏳ Обновляю лимиты устройств для пользователя {target_user_id}...")

    # 1. Получаем текущие данные пользователя, чтобы узнать его github_raw_url (sub_id) и конфиг
    user_data = get_user_from_db(target_user_id)
    
    if not user_data:
        await message.answer("❌ <b>Пользователь не найден в базе данных бота!</b> Убедитесь, что он хотя бы раз нажимал /start.")
        return

    current_config = user_data[2] if user_data[2] is not None else ""
    sub_id = user_data[3] if user_data[3] is not None else ""
    expiry_timestamp = user_data[4] if user_data[4] is not None else 0

    try:
        # 2. Обновляем лимит устройств в локальной SQLite3 базе данных бота (колонка device_limit)
        # Также инкрементируем счетчик админских действий actions_gen для отчетности
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET device_limit = ?, actions_gen = actions_gen + 1 WHERE user_id = ?", 
            (new_limit, target_user_id)
        )
        conn.commit()
        conn.close()

        asyncio.create_task(sync_user_to_miniapp(target_user_id))


        # Подготавливаем base64 конфиг для отправки на PHP-сайт
        base64_payload = base64.b64encode(current_config.strip().encode('utf-8')).decode('utf-8')

        # 3. 🔥 МГНОВЕННАЯ СИНХРОНИЗАЦИЯ С САЙТОМ
        # Отправляем новый лимит на sonatavpn.ru, чтобы PHP сразу применил изменения
        await send_sub_to_website(
            token=sub_id, 
            b64_content=base64_payload, 
            expiry=expiry_timestamp, 
            device_limit=new_limit
        )

        # Формируем красивый текст лимита для вывода
        limit_display = "🚀 БЕЗЛИМИТ" if new_limit >= 999 else f"{new_limit} устр."

        # 4. Отвечаем админу об успешном выполнении
        await message.answer(
            f"🎉 <b>Успех! Лимит устройств изменен.</b>\n\n"
            f"<blockquote>👤 Пользователь: {target_user_id}\n"
            f"📱 Новая квота: <b>{limit_display}</b>\n"
            f"🔄 Статус: Синхронизировано с базой и сайтом</blockquote>",
            parse_mode="HTML"
        )

        # 5. Уведомляем пользователя о расширении лимита (если он не заблокировал бота)
        try:
            await message.bot.send_message(
                chat_id=target_user_id,
                text=f"🔔 <b>Администратор изменил ваш лимит устройств!</b>\n"
                     f"Теперь вы можете использовать VPN Sonata одновременно на <b>{limit_display}</b>.\n"
                     f"Статус обновлен в вашем Личном кабинете! 😉",
                parse_mode="HTML"
            )
        except Exception:
            pass

    except Exception as e:
        logging.error(f"Ошибка при изменении лимита устройств админом для {target_user_id}: {e}", exc_info=True)
        await message.answer(f"❌ <b>Произошла критическая ошибка базы данных:</b> {e}")





def update_partner_balance_manually(partner_id: int, amount: float):
    """
    Прибавляет или вычитает рубли из баланса партнера.
    amount может быть положительным (начисление) или отрицательным (списание).
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Гарантируем, что у партнера есть запись в статистике
        cursor.execute("INSERT OR IGNORE INTO partner_stats (partner_id) VALUES (?)", (partner_id,))
        
        # Обновляем баланс и общую сумму дохода (если идет начисление)
        if amount > 0:
            cursor.execute("""
                UPDATE partner_stats 
                SET balance_rub = balance_rub + ?, total_earned = total_earned + ? 
                WHERE partner_id = ?
            """, (amount, amount, partner_id))
        else:
            # При списании общую историю заработка (total_earned) не уменьшаем
            cursor.execute("""
                UPDATE partner_stats 
                SET balance_rub = balance_rub + ? 
                WHERE partner_id = ?
            """, (amount, partner_id))
            
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logging.error(f"Ошибка ручного изменения баланса партнера {partner_id}: {e}")
        return False






from aiogram.filters import Command

@dp.message(Command("setpartner"))
async def set_partner_command(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return  # Обычные пользователи команду не увидят

    args = message.text.split()
    if len(args) < 2:
        await message.answer("❌ Формат команды: <code>/setpartner ID_ЮЗЕРА</code>")
        return

    target_id = args[1]
    if not target_id.isdigit():
        await message.answer("❌ ID должен содержать только цифры.")
        return

    target_id = int(target_id)

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # Меняем поле role на 'partner' в твоей таблице users
        cursor.execute("UPDATE users SET role = 'partner' WHERE user_id = ?", (target_id,))
        conn.commit()
        conn.close()

        await message.answer(f"✅ Пользователю <code>{target_id}</code> успешно выдан статус <b>Партнер (Бизнес)</b>!")
        
        # ФОНОВОЕ оповещение пользователя, если он не заблокал бота
        try:
            await bot.send_message(target_id, "🎉 Поздравляем! Вам присвоен статус <b>Партнер</b>. Теперь вы можете зарабатывать на приглашениях.")
        except Exception:
            pass
            
    except Exception as e:
        await message.answer(f"❌ Ошибка выполнения SQL: {e}")






@dp.message(Command("panel_partner"))
async def panel_partner_cmd(message: types.Message, bot: Bot):
    user_id = message.from_user.id
    
    user_data = get_user_from_db(user_id)
    db_role = user_data[5] if (user_data and len(user_data) > 5) else "user"
    role = "creator" if user_id == ADMIN_ID else db_role
    
    # ЕСЛИ ПОЛЬЗОВАТЕЛЬ ПАРТНЕР / АДМИН / ВЛАДЕЛЕЦ
    if role in ["partner", "ambassador", "admin", "creator"]:
        balance_rub, total_earned, refs_count, quest_claimed = get_partner_profile(user_id)
        
        bot_info = await bot.get_me()
        quest_progress = min(refs_count, 10)
        quest_status = "✅ Цель достигнута! Вечный безлимит выдан." if quest_claimed == 1 else f"⏳ Прогресс цели: <code>{quest_progress}/10</code> приглашенных"
        
        menu_text = (
            f"🟣 <b>БИЗНЕС-ПАНЕЛЬ ПАРТНЕРА</b>\n\n"
            f"💰 Доступный баланс: <b>{balance_rub} руб.</b>\n"
            f"📈 Суммарный доход: <code>{total_earned} руб.</code>\n"
            f"👥 Активных рефералов (Уровень 1): <b>{refs_count} чел.</b>\n\n"
            f"🎯 <b>Активная цель:</b>\n"
            f"Приведи 10 пользователей по партнерской ссылке и получи вечную безлимитную подписку на VPN!\n"
            f"{quest_status}\n\n"
            f"<i>💡 Нажми на кнопки ниже, чтобы мгновенно сгенерировать реферальную ссылку и получить QR-код для приглашения партнеров или клиентов.</i>"
        )
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💸 Вывести заработок", callback_data="partner_withdraw_start")],
            [InlineKeyboardButton(text="🤝 Пригласить Партнера", callback_data=f"get_qr_partner_{user_id}")],
            [InlineKeyboardButton(text="👤 Пригласить Клиента", callback_data=f"get_qr_client_{user_id}")]
        ])
        
        await message.answer(menu_text, reply_markup=kb, parse_mode="HTML")
        
    # ЕСЛИ ОБЫЧНЫЙ ПОЛЬЗОВАТЕЛЬ — ИНТЕРФЕЙС ЗАЯВКИ
    else:
        text_invite = (
            f"👋 <b>Хотите зарабатывать на партнерстве с Sonata VPN?</b>\n\n"
            f"Мы запустили закрытую двухуровневую систему начислений:\n"
            f"💰 <b>28%</b> наличными со всех трат пользователей, пришедших напрямую по твоей ссылке.\n"
            f"💸 <b>9%</b> от оплат пользователей, которых приведут твои субпартнеры (у них процент не вычитается!).\n"
            f"🎁 Приведи первых 10 человек и забери <b>Вечный Безлимитный VPN</b>!\n\n"
            f"Нажми кнопку ниже, чтобы отправить тестовую заявку на статус партнера."
        )
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📝 Подать заявку на статус Партнера", callback_data=f"apply_partner_{user_id}")]
        ])
        await message.answer(text_invite, reply_markup=kb, parse_mode="HTML")



# -------------------------------------------------------------------------
# 🔥 ХЭНДЛЕРЫ ОБРАБОТКИ ЗАЯВОК И ВЫДАЧИ QR-КОДОВ
# -------------------------------------------------------------------------

@dp.callback_query(F.data.startswith("apply_partner_"))
async def apply_partner_callback(callback: types.CallbackQuery, bot: Bot):
    applicant_id = int(callback.data.split("_")[2])
    await callback.answer("⏳ Ваша заявка успешно отправлена администратору!", show_alert=True)
    await callback.message.edit_text("⏳ <b>Ваша заявка находится на рассмотрении у администратора.</b>", parse_mode="HTML")
    
    # Отправляем заявку админу (ADMIN_ID) с инлайн-кнопками аппрува
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Одобрить", callback_data=f"admin_approve_{applicant_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"admin_decline_{applicant_id}")
        ]
    ])
    
    try:
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=f"🔔 <b>Новая заявка на статус Партнера!</b>\n\n"
                 f"👤 Пользователь: @{callback.from_user.username or 'без юзернейма'}\n"
                 f"🆔 Telegram ID: <code>{applicant_id}</code>",
            reply_markup=admin_kb,
            parse_mode="HTML"
        )
    except Exception as e:
        logging.error(f"Не удалось отправить заявку админу: {e}")

@dp.callback_query(F.data.startswith("admin_"))
async def admin_decision_callback(callback: types.CallbackQuery, bot: Bot):
    # Защита: кликать кнопки админ-панели может только ADMIN_ID
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("❌ У вас нет прав на это действие.", show_alert=True)
        return
        
    action = callback.data.split("_")[1]
    target_user_id = int(callback.data.split("_")[2])
    
    if action == "approve":
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET role = 'partner' WHERE user_id = ?", (target_user_id,))
            conn.commit()
            conn.close()
            
            await callback.message.edit_text(f"✅ Заявка пользователя <code>{target_user_id}</code> успешно одобрена!", parse_mode="HTML")
            
            # Уведомляем счастливчика
            await bot.send_message(
                chat_id=target_user_id,
                text="🎉 <b>Ваша заявка одобрена!</b>\n\nТеперь вам доступен статус <b>Партнер</b>. Введите команду /panel_partner, чтобы зайти в личный кабинет и получить реферальные ссылки! 🚀",
                parse_mode="HTML"
            )
        except Exception as e:
            await callback.answer(f"Ошибка БД: {e}", show_alert=True)
            
    elif action == "decline":
        await callback.message.edit_text(f"❌ Заявка пользователя <code>{target_user_id}</code> отклонена.", parse_mode="HTML")
        try:
            await bot.send_message(
                chat_id=target_user_id,
                text="⚠️ К сожалению, ваша заявка на участие в партнерской программе была отклонена администрацией.",
                parse_mode="HTML"
            )
        except Exception:
            pass

import io
import logging
import qrcode
from aiogram import types, F, Bot
from aiogram.types import BufferedInputFile

@dp.callback_query(F.data.startswith("get_qr_"))
async def send_partner_qr(callback: types.CallbackQuery, bot: Bot):
    await callback.answer("Генерирую QR-код...")
    
    data_parts = callback.data.split("_")
    qr_type = data_parts[2]    # "partner" или "client"
    partner_id = int(data_parts[3])
    
    # 1. Защита: Проверяем, что партнер запрашивает QR именно для себя
    if callback.from_user.id != partner_id:
        await callback.answer("❌ Вы не можете запрашивать чужие QR-коды.", show_alert=True)
        return

    # Получаем юзернейм бота динамически для формирования tg-ссылки
    bot_info = await bot.get_me()
    bot_username = bot_info.username
    
    # 2. Формируем ссылки и маркетинговый текст под тип кнопки
    if qr_type == "partner":
        target_link = f"https://t.me/{bot_username}?start=p{partner_id}"
        caption_text = (
            f"🟣 <b>Ваш QR-код для привлечения Партнеров!</b>\n\n"
            f"🔗 <b>Бизнес-ссылка:</b>\n<code>{target_link}</code>\n\n"
            f"💵 <b>Ваш заработок:</b>\n"
            f"├ <b>28%</b> от трат личных рефералов\n"
            f"└ <b>9%</b> от трафика ваших субпартнеров\n\n"
            f"<i>📢 Перешлите это фото или скопируйте ссылку для размещения в своих соцсетях и каналах!</i>"
        )
    else:
        target_link = f"https://t.me/{bot_username}?start=ref{partner_id}"
        caption_text = (
            f"🎁 <b>Ваш QR-код для привлечения Клиентов!</b>\n\n"
            f"🔗 <b>Реферальная ссылка:</b>\n<code>{target_link}</code>\n\n"
            f"🎉 <b>Условия для пользователей:</b>\n"
            f"├ Пришедший по ней пользователь гарантированно получает <b>+3 дня бесплатного теста</b> при старте!\n"
            f"💵 <b>Ваш доход:</b>\n"
            f"└ Вы получаете <b>28%</b> от всех его последующих оплат подписок наличными на баланс вывода.\n\n"
            f"<i>(Напоминаем: так как вы партнер, бесплатные реф-дни за этот тип ссылок вам не начисляются — вы зарабатываете реальные деньги!)</i>"
        )

    # 3. ГЕНЕРАЦИЯ И РЕНДЕРИНГ КАРТИНКИ QR-КОДА В ОЗУ
    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(target_link)
        qr.make(fit=True)

        # Рендерим изображение (черно-белый классический QR)
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Сохраняем картинку прямо в оперативную память сервера
        img_io = io.BytesIO()
        img.save(img_io, format='PNG')
        img_io.seek(0)
        
        # Подготавливаем файл для отправки в aiogram 3.x
        photo_file = BufferedInputFile(img_io.getvalue(), filename=f"partner_{partner_id}_qr.png")
        
        # Отправляем фото с красивым описанием прямо в чат партнеру
        await callback.message.answer_photo(
            photo=photo_file,
            caption=caption_text,
            parse_mode="HTML"
        )
        
    except Exception as qr_err:
        logging.error(f"❌ Ошибка при генерации или отправке фото QR-кода для партнера {partner_id}: {qr_err}", exc_info=True)
        # Если картинка сломалась (например, не установлена библиотека), бот выдаст хотя бы текст и ссылку
        await callback.message.answer(
            f"⚠️ <b>Не удалось сгенерировать QR-картинку, но ваша ссылка готова:</b>\n\n"
            f"📌 Ссылка: <code>{target_link}</code>",
            parse_mode="HTML"
        )






from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext

class WithdrawStates(StatesGroup):
    choosing_method = State()
    entering_details = State()



# 🛠 Начало процесса вывода с лимитом от 2500 рублей
@dp.callback_query(F.data == "partner_withdraw_start")
async def withdraw_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    balance_rub, _, _, _ = get_partner_profile(user_id)
    
    # 🔥 ЖЕСТКИЙ ЛИМИТ: Минимальная сумма вывода — 2500 рублей
    MIN_WITHDRAW = 2500.0
    
    if balance_rub < MIN_WITHDRAW:
        await callback.answer(
            f"❌ Минимальная сумма для вывода составляет {int(MIN_WITHDRAW)} руб.\n"
            f"Ваш текущий баланс: {balance_rub} руб.", 
            show_alert=True
        )
        return
        
    await callback.answer()
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 На банковскую карту", callback_data="method_card")],
        [InlineKeyboardButton(text="🤖 Через CryptoBot (USDT/Крипта)", callback_data="method_cryptobot")],
        [InlineKeyboardButton(text="⬅️ Отмена", callback_data="back_to_partner_panel")]
    ])
    
    await callback.message.edit_text(
        f"💰 Ваш текущий фоновый баланс: <b>{balance_rub} руб.</b>\n"
        f"⚠️ <i>Минимальный порог выплаты в 2500 руб. успешно пройден!</i>\n\n"
        f"Выберите удобный способ получения выплаты:",
        reply_markup=kb,
        parse_mode="HTML"
    )
    await state.set_state(WithdrawStates.choosing_method)


# 🛠 Выбор метода выплаты
@dp.callback_query(WithdrawStates.choosing_method, F.data.startswith("method_"))
async def withdraw_method_chosen(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    method = callback.data.split("_")[1]
    
    await state.update_data(chosen_method=method)
    
    if method == "card":
        prompt_text = "💳 Введите <b>номер вашей банковской карты или номер телефона</b> и название банка (например: <i>2202... Тинькофф</i>):"
    else:
        prompt_text = "🤖 Введите ваш <b>Telegram юзернейм или адрес кошелька</b> для перевода через CryptoBot Чеки/Счета:"
        
    await callback.message.edit_text(prompt_text, parse_mode="HTML")
    await state.set_state(WithdrawStates.entering_details)

# 🛠 Получение реквизитов и отправка заявки админу
@dp.message(WithdrawStates.entering_details)
async def withdraw_details_received(message: types.Message, state: FSMContext, bot: Bot):
    partner_id = message.from_user.id
    credentials = message.text
    
    # Извлекаем метод и баланс
    state_data = await state.get_data()
    method = state_data.get("chosen_method")
    balance_rub, _, _, _ = get_partner_profile(partner_id)
    
    await state.clear() # Сбрасываем FSM-состояние
    
    # 1. Записываем заявку в БД
    req_id = create_withdrawal_request(partner_id, balance_rub, method, credentials)
    
    # 2. Уведомляем партнера
    method_name = "Банковская карта" if method == "card" else "CryptoBot"
    await message.answer(
        f"⏳ <b>Заявка на вывод успешно создана!</b>\n\n"
        f"💵 Сумма: <b>{balance_rub} руб.</b>\n"
        f"📊 Способ: <code>{method_name}</code>\n"
        f"📌 Реквизиты: <code>{credentials}</code>\n\n"
        f"<i>Администрация рассмотрит заявку в течение 24 часов. Баланс спишется после подтверждения выплаты.</i>",
        parse_mode="HTML"
    )
    
    # 3. 🔥 Мгновенная отправка заявки ВЛАДЕЛЬЦУ (ADMIN_ID) с инлайн-кнопками управления
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Выплачено (Списать баланс)", callback_data=f"p_pay_{req_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"p_reject_{req_id}")
        ]
    ])
    
    try:
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=f"💰 <b>ЗАЯВКА НА ВЫВОД СРЕДСТВ</b>\n\n"
                 f"👤 От партнера: ID <code>{partner_id}</code> (@{message.from_user.username or 'нет'})\n"
                 f"💵 Сумма к выплате: <b>{balance_rub} руб.</b>\n"
                 f"📊 Метод: <b>{method_name}</b>\n"
                 f"📌 Реквизиты: <code>{credentials}</code>\n\n"
                 f"<i>Переведите указанную сумму, после чего нажмите кнопку «Выплачено» для автоматического списания фонового баланса у партнера.</i>",
            reply_markup=admin_kb,
            parse_mode="HTML"
        )
    except Exception as e:
        logging.error(f"Не удалось отправить заявку на вывод админу: {e}")


@dp.callback_query(F.data.startswith("p_pay_") | F.data.startswith("p_reject_"))
async def admin_withdrawal_decision(callback: types.CallbackQuery, bot: Bot):
    # Жесткая проверка на права администратора
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("❌ Доступ запрещен.", show_alert=True)
        return
        
    data_parts = callback.data.split("_")
    action = data_parts[1]  # "pay" или "reject"
    req_id = int(data_parts[2])
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Берем инфу о заявке
    cursor.execute("SELECT partner_id, amount, status, method, credentials FROM partner_withdrawals WHERE id = ?", (req_id,))
    row = cursor.fetchone()
    
    if not row or row[2] != 'pending':
        await callback.answer("⚠️ Заявка не найдена или уже обработана.", show_alert=True)
        conn.close()
        return
        
    partner_id, amount, _, method, credentials = row
    
    if action == "pay":
        # Списываем баланс через нашу функцию
        result = confirm_withdrawal_db(req_id)
        if result:
            await callback.message.edit_text(
                f"✅ <b>Выплата подтверждена!</b>\n"
                f"Сумма <b>{amount} руб.</b> списана с фонового баланса партнера <code>{partner_id}</code>.", 
                parse_mode="HTML"
            )
            # Отправляем радостное уведомление партнеру
            try:
                await bot.send_message(
                    chat_id=partner_id,
                    text=f"💸 <b>Выплата успешно произведена!</b>\n\n"
                         f"Сумма <b>{amount} руб.</b> отправлена на ваши реквизиты. "
                         f"Спасибо за сотрудничество с Sonata VPN! 🚀",
                    parse_mode="HTML"
                )
            except Exception: pass
            
    elif action == "reject":
        cursor.execute("UPDATE partner_withdrawals SET status = 'rejected' WHERE id = ?", (req_id,))
        conn.commit()
        
        await callback.message.edit_text(
            f"❌ <b>Заявка №{req_id} отклонена.</b> Баланс партнера не изменялся.", 
            parse_mode="HTML"
        )
        # Уведомляем партнера об отказе
        try:
            await bot.send_message(
                chat_id=partner_id,
                text=f"⚠️ Ваша заявка на вывод <b>{amount} руб.</b> была отклонена администратором. "
                     f"Обратитесь в поддержку для уточнения деталей.",
                parse_mode="HTML"
            )
        except Exception: pass
        
    conn.close()




from aiogram.filters import Command

@dp.message(Command("setbalance"))
async def set_balance_command(message: types.Message, bot: Bot):
    # Защита: только для Создателя (Владельца)
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()
    if len(args) < 3:
        await message.answer(
            "❌ <b>Недостаточно аргументов!</b>\n"
            "Format: <code>/setbalance [ID_ЮЗЕРА] [СУММА]</code>\n\n"
            "<i>💡 Пример начисления: /setbalance 8840224964 2500\n"
            "💡 Пример списания: /setbalance 8840224964 -500</i>",
            parse_mode="HTML"
        )
        return

    target_id = args[1]
    amount_str = args[2]

    # Валидация ID
    if not target_id.isdigit():
        await message.answer("❌ Telegram ID должен состоять только из цифр.")
        return
    
    target_id = int(target_id)

    # Валидация суммы (поддерживаем и отрицательные, и дробные числа)
    try:
        amount = float(amount_str)
    except ValueError:
        await message.answer("❌ Сумма должна быть числом (например: 2500 или -150.50).")
        return

    # Выполняем изменение в базе данных
    success = update_partner_balance_manually(target_id, amount)
    
    if success:
        action_word = "начислено" if amount > 0 else "списано"
        abs_amount = abs(amount)
        
        # Получаем новый итоговый баланс для вывода админу
        balance_rub, _, _, _ = get_partner_profile(target_id)
        
        await message.answer(
            f"✅ Пользователю <code>{target_id}</code> успешно <b>{action_word} {abs_amount} руб.</b>\n"
            f"💰 Новый фоновый баланс партнера: <b>{balance_rub} руб.</b>",
            parse_mode="HTML"
        )
        
        # Отправляем уведомление самому партнеру в фоновом режиме
        try:
            if amount > 0:
                notification_text = f"💰 <b>Баланс пополнен администратором!</b>\n\nВам начислено: <b>+{abs_amount} руб.</b>\nТекущий баланс партнерской панели: <b>{balance_rub} руб.</b>"
            else:
                notification_text = f"⚠️ <b>Баланс изменен администратором!</b>\n\nС вашего счета списано: <b>-{abs_amount} руб.</b>\nТекущий баланс партнерской панели: <b>{balance_rub} руб.</b>"
                
            await bot.send_message(chat_id=target_id, text=notification_text, parse_mode="HTML")
        except Exception:
            pass  # Игнорируем, если пользователь заблокировал бота
    else:
        await message.answer("❌ Произошла ошибка при обновлении таблицы в базе данных.")




# --- Валидация платежа ---
@dp.pre_checkout_query()
async def pre_checkout_query_handler(pre_checkout_query: types.PreCheckoutQuery, bot: Bot):
    try:
        await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)
    except Exception as e:
        logging.error(f"Ошибка в pre_checkout_query: {e}")

# --- Обработка успешного платежа ---
@dp.message(F.successful_payment)
async def successful_payment_handler(message: types.Message, bot: Bot): # bot: Bot в аргументах для отправки пуша
    user_id = message.from_user.id
    username = message.from_user.username or ""
    payload = message.successful_payment.invoice_payload

    # 1. Определение тарифа
    days_to_add = 0
    tariff_name = ""

    if payload == "vpn_30_days_subscription":
        days_to_add = 30
        tariff_name = "30 дней"
    elif payload == "vpn_90_days_subscription":
        days_to_add = 90
        tariff_name = "3 месяца"
    elif payload == "vpn_150_days_subscription":
        days_to_add = 150
        tariff_name = "5 месяцев"
    elif payload == "vpn_365_days_subscription":
        days_to_add = 365
        tariff_name = "Год"
    
    if days_to_add == 0:
        logging.error(f"Неизвестный payload платежа: {payload} от пользователя {user_id}")
        return

    # 2. Продление подписки в БД
    success = True
    try:
        loops = days_to_add // 30
        for _ in range(loops):
            res = await renew_vpn_subscription(user_id)
            if not res:
                success = False
    except Exception as e:
        logging.error(f"Ошибка при вызове renew_vpn_subscription для {user_id}: {e}")
        success = False

    try:
        # 3. Фоновая сборка данных подписки (без вывода ключей на экран)
        vless_links, expiry_time_ms = await get_vpn_config_clean(user_id, username)
        
        sub_id = "e" + hashlib.md5(str(user_id).encode()).hexdigest()[:15]
        sub_web_url = "https://sn-go.ru" + "/" + str(sub_id)
        auto_connect_url = "https://sn-go.ru" + "/" + str(sub_id) + "?auto=1"

        combined_configs = "\n".join(vless_links) if vless_links else ""
        base64_payload = base64.b64encode(combined_configs.strip().encode('utf-8')).decode('utf-8')
        expiry_seconds = int(expiry_time_ms / 1000) if expiry_time_ms > 0 else 1893456000

        # Кнопка по вашему запросу
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Подключиться", callback_data="connect")]
        ])

        if success:
            text = (
                f"🎉 <b>Спасибо, что выбираете наш сервис!</b>\n\n"
                f"Оплата прошла успешно, ваша подписка продлена на <b>{tariff_name}</b>.\n\n"
                f"🔗 <b>Ваша постоянная ссылка подписки:</b>\n"
                f"<code>{sub_web_url}</code>\n\n"
                f"👇 Нажмите кнопку ниже для быстрой настройки приложения."
            )
        else:
            text = (
                f"⚠️ <b>Оплата прошла успешно, но возник сбой синхронизации!</b>\n"
                f"Не переживайте, ваш платеж зафиксирован. Подписка на <b>{tariff_name}</b> будет активирована администратором вручную в ближайшее время.\n\n"
                f"🔗 <b>Ваша ссылка для настройки:</b> <code>{sub_web_url}</code>\n"
                f"🆔 Ваш ID для поддержки: <code>{user_id}</code>"
            )

        # 4. Пересылка данных на сайт и запись в БД Amvera
        asyncio.create_task(send_sub_to_website(sub_id, base64_payload, expiry_seconds))
        add_or_update_user(user_id, username, combined_configs, sub_id, expiry_seconds)

        await message.answer(text=text, reply_markup=kb, parse_mode="HTML")

        # ====================================================================
        # 🎁 РЕФЕРАЛЬНАЯ СИСТЕМА: НАЧИСЛЕНИЕ ДНЕЙ ЧЕРЕЗ SQLITE3 И СИНХРОНИЗАЦИЯ
        # ====================================================================
        inviter_id = get_inviter_id(user_id)
        
        if inviter_id:
            # 1. Запрашиваем данные инвайтера (User 1) из твоей SQLite3 базы данных
            inviter_data = get_user_from_db(inviter_id)
            
            if inviter_data:
                try:
                    # Извлекаем текущий таймштамп подписки инвайтера (по аналогии с кодом старта рефа)
                    inviter_old_expiry = int(inviter_data[4]) if inviter_data[4] is not None else 0
                except (ValueError, TypeError):
                    inviter_old_expiry = 0

                current_time = int(time.time())

                # Рассчитываем новое время окончания подписки (+7 дней = 604800 секунд)
                if inviter_old_expiry > current_time:
                    new_inviter_expiry = inviter_old_expiry + 604800
                else:
                    new_inviter_expiry = current_time + 604800

                # 2. Обновляем локальную sqlite3 базу бота на хостинге через твою функцию
                try:
                    inviter_role = inviter_data[5] if len(inviter_data) > 5 else "user"
                    inviter_username = inviter_data[1] if len(inviter_data) > 1 else f"user_{inviter_id}"
                    inviter_sub_id = "e" + hashlib.md5(str(inviter_id).encode()).hexdigest()[:15]
                    
                    # Продлеваем подписку инвайтера в базе sqlite3
                    add_or_update_user(inviter_id, inviter_username, expiry_time=new_inviter_expiry, role=inviter_role)
                    
                    # 3. Синхронизируем новые данные с сайтом, чтобы обновить JSON-файл инвайтера
                    # Передаем base64_payload=None, чтобы обновился только срок действия, не ломая ключи
                    asyncio.create_task(send_sub_to_website(inviter_sub_id, base64_payload=None, expiry_seconds=new_inviter_expiry))
                    
                    # 4. Отправляем короткое пуш-уведомление пригласившему (User 1) в Telegram
                    await bot.send_message(
                        chat_id=inviter_id,
                        text=(
                            f"🎁 <b>Реферальный бонус +7 дней!</b>\n\n"
                            f"Пользователь, которого вы пригласили, успешно оплатил подписку.\n"
                            f"К вашей подписке добавлена <b>1 неделя</b> бесплатного VPN. Спасибо за рекомендацию! 🚀"
                        ),
                        parse_mode="HTML"
                    )
                    logging.info(f"Инвайтер {inviter_id} успешно получил 7 дней в SQLite и уведомлен в ТГ.")
                except Exception as db_ex:
                    logging.error(f"Ошибка обновления реферера при оплате: {db_ex}")

    except Exception as e:
        logging.error(f"Критическая ошибка в обработчике успешного платежа: {e}", exc_info=True)
        await message.answer("⚠️ Оплата прошла успешно, но при генерации ссылки возникла ошибка. Пожалуйста, обратитесь в поддержку.")




import sqlite3
import time
import asyncio
import logging
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

async def check_and_notify_expiring_subscriptions(bot):
    """Оставлено для совместимости: теперь всё делает ретеншн-движок (см. ret_tick)."""
    await ret_tick(bot)


# =====================================================================
# 🎯 РЕТЕНШН-ДВИЖОК: уведомления об окончании, персональные скидки, заботливые сообщения
#
#  Что исправлено в уведомлениях об окончании подписки:
#   • проверка раз в 5 минут (раньше раз в сутки), поэтому «подписка закончилась» приходит сразу, а не через сутки;
#   • в сообщении — РЕАЛЬНЫЙ остаток времени («осталось 1 день 3 ч»), а не всегда «менее 3 дней»;
#   • напоминание отправляется только если подписка была ДОЛЬШЕ этого порога, когда её оформили:
#     на 2 дня — не придёт «за 3 дня»; на 5 часов — придёт только «за 3 часа»;
#   • каждое напоминание — один раз на каждую дату окончания, лишние (пропущенные) пороги не сыплются пачкой.
#  Персональные акции (скидки) хранятся в таблице user_offers и применяются к тарифам автоматически.
#  Типы сообщений: service (важное, всегда), soft (мягкие вопросы, не ночью), marketing (акции: не ночью,
#  не чаще 1 в 20 ч и 3 в неделю, можно отключить кнопкой «Отключить акции» или /promo_off).
# =====================================================================
import datetime as dt
RET_TICK_SECONDS = 300
RET_BOT_USERNAME = "SonataVPN_bot"
RET_SUPPORT_URL = "https://t.me/SonataSupport_bot"
RET_GUIDE_URL = "https://sn-go.ru/Instruktion"
RET_TZ = dt.timezone(dt.timedelta(hours=3))          # Москва
RET_QUIET_START, RET_QUIET_END = 22, 10               # тихие часы: с 22:00 до 10:00 акции и мягкие вопросы не шлём
RET_MARKETING_GAP = 20 * 3600
RET_MARKETING_PER_WEEK = 3
RET_API_BUDGET_PER_TICK = 25                          # сколько раз за один проход спрашиваем список устройств у сайта
RET_EXEMPT_ROLES = ("creator", "admin", "ambassador", "partner")
RET_PRICES = {"vpn_30_days_subscription": 150, "vpn_90_days_subscription": 350,
              "vpn_150_days_subscription": 650, "vpn_365_days_subscription": 1099}
RET_INF_DAYS = 3000                                    # дольше — считаем «безлимитной» (партнёры и т.п.)

# Сценарии скидок: ключ -> (процент, часов действия, название)
RET_OFFERS = {
    "first_buy": (20, 72, "скидка на первую подписку"),
    "last_day": (10, 48, "скидка «последний день»"),
    "loyal_renew": (20, 60 * 24, "скидка за продление"),
    "winback_1d": (15, 72, "скидка «возвращайтесь»"),
    "winback_7d": (25, 72, "скидка «скучаем»"),
    "winback_30d": (35, 120, "особая скидка для возвращения"),
    "loyal_long": (15, 14 * 24, "скидка постоянному клиенту"),
    "year_upsell": (12, 7 * 24, "скидка на годовой тариф"),
    "manual": (0, 0, "персональная скидка"),
}

_RET_READY = False


def _ret_db():
    global _RET_READY
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    if not _RET_READY:
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS sub_track (
            user_id INTEGER, expiry_time INTEGER, first_seen_ts INTEGER, first_remaining INTEGER,
            PRIMARY KEY (user_id, expiry_time))''')
        cur.execute('''CREATE TABLE IF NOT EXISTS user_meta (
            user_id INTEGER PRIMARY KEY, first_seen_ts INTEGER DEFAULT 0,
            promos_off INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, payload TEXT, days INTEGER,
            paid_rub INTEGER, ts INTEGER, is_first INTEGER DEFAULT 0, discount_pct INTEGER DEFAULT 0)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS user_offers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, offer_key TEXT, percent INTEGER,
            created_ts INTEGER, expires_ts INTEGER, used_ts INTEGER)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS campaign_log (
            user_id INTEGER, campaign_key TEXT, ref_key TEXT, sent_ts INTEGER,
            kind TEXT DEFAULT 'service', skipped INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, campaign_key, ref_key))''')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_offers_user ON user_offers(user_id, used_ts, expires_ts)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_purch_user ON purchases(user_id, ts)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_camp_kind ON campaign_log(user_id, kind, sent_ts)')
        # Те, кто уже был в боте до запуска движка, помечаются «старыми» (first_seen_ts = 0): им не шлём «приветственные» сообщения
        cur.execute('SELECT COUNT(*) FROM user_meta')
        if cur.fetchone()[0] == 0:
            cur.execute('INSERT OR IGNORE INTO user_meta (user_id, first_seen_ts) SELECT user_id, 0 FROM users')
        conn.commit()
        _RET_READY = True
    return conn


def ret_human(seconds: int) -> str:
    """2 дня 5 ч / 1 день / 7 ч 20 мин / 45 мин"""
    seconds = max(0, int(seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    def plural(n, one, few, many):
        n10, n100 = n % 10, n % 100
        return one if (n10 == 1 and n100 != 11) else (few if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else many)
    if d >= 1:
        return f"{d} {plural(d, 'день', 'дня', 'дней')}" + (f" {h} ч" if h and d < 3 else "")
    if h >= 1:
        return f"{h} ч" + (f" {m} мин" if m and h < 6 else "")
    return f"{max(m, 1)} мин"


def ret_is_quiet(now=None) -> bool:
    h = dt.datetime.fromtimestamp(now or time.time(), RET_TZ).hour
    return h >= RET_QUIET_START or h < RET_QUIET_END


def _ret_date(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, RET_TZ).strftime("%d.%m %H:%M")


# ---------------------------------------------------------------- ПЕРСОНАЛЬНЫЕ СКИДКИ
def grant_offer(user_id: int, key: str, percent: int = None, hours: int = None, now: int = None) -> int:
    """Выдаёт скидку. Если у пользователя уже есть активная не меньшая — новую не создаёт. Возвращает id скидки или 0."""
    now = now or int(time.time())
    base_pct, base_hours, _ = RET_OFFERS.get(key, RET_OFFERS["manual"])
    percent = int(percent if percent is not None else base_pct)
    hours = int(hours if hours is not None else base_hours)
    if percent <= 0 or hours <= 0:
        return 0
    conn = _ret_db()
    try:
        cur = conn.cursor()
        cur.execute('SELECT id, percent FROM user_offers WHERE user_id=? AND used_ts IS NULL AND expires_ts>? ORDER BY percent DESC LIMIT 1', (user_id, now))
        row = cur.fetchone()
        if row and int(row[1]) >= percent:
            return 0
        cur.execute('INSERT INTO user_offers (user_id, offer_key, percent, created_ts, expires_ts) VALUES (?,?,?,?,?)',
                    (user_id, key, percent, now, now + hours * 3600))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_best_offer(user_id: int, now: int = None):
    now = now or int(time.time())
    conn = _ret_db()
    try:
        cur = conn.cursor()
        cur.execute('SELECT id, offer_key, percent, expires_ts FROM user_offers WHERE user_id=? AND used_ts IS NULL AND expires_ts>? ORDER BY percent DESC, expires_ts ASC LIMIT 1', (user_id, now))
        r = cur.fetchone()
        return {"id": r[0], "key": r[1], "percent": int(r[2]), "expires_ts": int(r[3])} if r else None
    finally:
        conn.close()


def consume_offer(offer_id: int, now: int = None):
    conn = _ret_db()
    try:
        conn.execute('UPDATE user_offers SET used_ts=? WHERE id=? AND used_ts IS NULL', (now or int(time.time()), offer_id))
        conn.commit()
    finally:
        conn.close()


def get_discount_info(base_price_rub: int, user_id: int = None) -> dict:
    """Лучшая из скидок: общая акция (promo_actions) или персональная. percent=0 — скидки нет."""
    pct, source, offer_id = 0, None, None
    try:
        if check_promo_active_db():
            pct, source = 30, "global"
    except Exception:
        pass
    if user_id:
        o = get_best_offer(user_id)
        if o and o["percent"] > pct:
            pct, source, offer_id = o["percent"], "personal", o["id"]
    price = max(1, int(base_price_rub * (100 - pct) / 100)) if pct else int(base_price_rub)
    return {"price": price, "percent": pct, "source": source, "offer_id": offer_id}


def get_discount_price_ex(base_price_rub: int, user_id: int = None):
    """(цена, есть_ли_скидка, процент) — с учётом персональных скидок."""
    info = get_discount_info(base_price_rub, user_id)
    return info["price"], info["percent"] > 0, info["percent"]


# ---------------------------------------------------------------- ОТПРАВКА С ЗАЩИТАМИ
def _ret_kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[b for b in row] for row in rows])

def _btn(text, cb=None, url=None, style=None):
    kw = {"style": style} if style else {}
    return InlineKeyboardButton(text=text, callback_data=cb, **kw) if cb else InlineKeyboardButton(text=text, url=url, **kw)


RET_OFF_ROW = [_btn("🔕 Отключить акции", cb="ret:off")]


async def ret_try_send(bot, user_id: int, text: str, rows, key: str, ref: str, kind: str = "service", silent: bool = False, now: int = None) -> str:
    """Возвращает 'sent' | 'skip' | 'defer' | 'fail'. Лог отправки пишется только после успешной доставки."""
    now = now or int(time.time())
    conn = _ret_db()
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key=? AND ref_key=?', (user_id, key, ref))
        if cur.fetchone():
            return "skip"
        cur.execute('SELECT promos_off, blocked FROM user_meta WHERE user_id=?', (user_id,))
        meta = cur.fetchone() or (0, 0)
        if meta[1]:
            return "skip"
        if kind in ("soft", "marketing") and ret_is_quiet(now):
            return "defer"
        if kind == "marketing":
            if meta[0]:
                return "skip"
            cur.execute("SELECT MAX(sent_ts), COUNT(*) FROM campaign_log WHERE user_id=? AND kind='marketing' AND skipped=0 AND sent_ts>?", (user_id, now - 7 * 86400))
            last_ts, cnt = cur.fetchone()
            if (last_ts and now - last_ts < RET_MARKETING_GAP) or (cnt or 0) >= RET_MARKETING_PER_WEEK:
                return "defer"
            rows = list(rows) + [RET_OFF_ROW]
    finally:
        conn.close()
    try:
        await bot.send_message(chat_id=user_id, text=text, parse_mode="HTML", reply_markup=_ret_kb(rows), disable_notification=silent)
    except Exception as e:
        name = type(e).__name__
        msg = str(e).lower()
        conn = _ret_db()
        try:
            if name == "TelegramForbiddenError" or "blocked" in msg or "deactivated" in msg or "chat not found" in msg:
                conn.execute('INSERT OR IGNORE INTO user_meta (user_id) VALUES (?)', (user_id,))
                conn.execute('UPDATE user_meta SET blocked=1 WHERE user_id=?', (user_id,))
                conn.execute('INSERT OR IGNORE INTO campaign_log (user_id, campaign_key, ref_key, sent_ts, kind, skipped) VALUES (?,?,?,?,?,1)', (user_id, key, ref, now, kind))
                conn.commit()
                logging.info(f"[RET] Пользователь {user_id} недоступен ({name}) — больше не пишем")
                return "skip"
        finally:
            conn.close()
        logging.error(f"[RET] Не удалось отправить '{key}' пользователю {user_id}: {name}: {e}")
        return "fail"
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO campaign_log (user_id, campaign_key, ref_key, sent_ts, kind) VALUES (?,?,?,?,?)', (user_id, key, ref, now, kind))
        conn.commit()
    finally:
        conn.close()
    await asyncio.sleep(0.05)
    return "sent"


def ret_mark(user_id: int, key: str, ref: str, kind: str = "service", now: int = None):
    """Тихо пометить «обработано» (без отправки) — чтобы не возвращаться к этому снова."""
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO campaign_log (user_id, campaign_key, ref_key, sent_ts, kind, skipped) VALUES (?,?,?,?,?,1)', (user_id, key, ref, now or int(time.time()), kind))
        conn.commit()
    finally:
        conn.close()


async def ret_devices_info(sub_id: str):
    """(кол-во устройств, последняя активность, лимит) из API сайта (данные панели по HWID) или None, если сайт не ответил."""
    if not sub_id:
        return None
    data = await fetch_user_data_from_vps(sub_id)
    if not data or data.get("status") != "success":
        return None
    devs = data.get("devices", []) or []
    last = 0
    for d in devs:
        try: last = max(last, int(d.get("last_seen", 0) or 0))
        except (TypeError, ValueError): pass
    return len(devs), last, int((data.get("profile") or {}).get("device_limit") or 0)


def _ret_base_users_sql(extra: str = "") -> str:
    ex = ",".join(f"'{r}'" for r in RET_EXEMPT_ROLES)
    return (f"SELECT u.user_id, u.github_raw_url, u.expiry_time, COALESCE(u.role,'user'), COALESCE(u.device_limit,5) FROM users u "
            f"LEFT JOIN user_meta m ON m.user_id=u.user_id WHERE COALESCE(u.is_bot,0)=0 AND COALESCE(m.blocked,0)=0 "
            f"AND COALESCE(u.role,'user') NOT IN ({ex}) {extra}")


def _ret_query(sql: str, params=()):
    conn = _ret_db()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _ret_offer_line(user_id: int, now: int = None) -> str:
    o = get_best_offer(user_id, now)
    if not o:
        return ""
    return f"\n\n🎁 <b>Ваша скидка −{o['percent']}%</b> действует до <b>{_ret_date(o['expires_ts'])}</b> (МСК) — применится к цене автоматически."


def _buy_btn(user_id: int, now: int = None, text: str = "💳 Продлить подписку", style=ButtonStyle.SUCCESS):
    o = get_best_offer(user_id, now)
    return _btn(f"💳 Продлить со скидкой −{o['percent']}%" if o else text, cb="buy")


# ---------------------------------------------------------------- 1. УВЕДОМЛЕНИЯ ОБ ОКОНЧАНИИ
RET_TIERS = [(72 * 3600, "t72"), (24 * 3600, "t24"), (3 * 3600, "t3")]    # от дальнего к ближнему


async def ret_expiry_notices(bot, now: int):
    horizon = now + 72 * 3600 + 60
    rows = _ret_query(_ret_base_users_sql(
        "AND u.expiry_time>? AND u.expiry_time<=?"), (now, horizon))
    for user_id, sub_id, expiry, role, limit in rows:
        t = _ret_query("SELECT first_remaining FROM sub_track WHERE user_id=? AND expiry_time=?", (user_id, expiry))
        first_remaining = int(t[0][0]) if t else 0
        remaining = expiry - now
        # пороги, которые уже наступили и при оформлении подписки ещё были впереди
        due = [(T, k) for T, k in RET_TIERS if remaining <= T and first_remaining > T + 600]
        if not due:
            continue
        T, k = due[-1]                                        # берём самый близкий; более дальние помечаем как пропущенные
        for T2, k2 in due[:-1]:
            ret_mark(user_id, f"exp_{k2}", str(expiry), "service", now)
        had_purchases = bool(_ret_query("SELECT 1 FROM purchases WHERE user_id=? LIMIT 1", (user_id,)))
        offer_note = ""
        if k == "t24":
            granted = grant_offer(user_id, "first_buy" if not had_purchases else "last_day", now=now)
            offer_note = _ret_offer_line(user_id, now)
        elif k == "t3":
            offer_note = _ret_offer_line(user_id, now)
        left = ret_human(remaining)
        if k == "t72":
            text = f"⏳ <b>Подписка скоро закончится</b>\n\nДо окончания осталось: <b>{left}</b> (до {_ret_date(expiry)} МСК).\nПродлите заранее — доступ не прервётся."
        elif k == "t24":
            text = f"⚠️ <b>Остался примерно один день</b>\n\nПодписка закончится через <b>{left}</b> ({_ret_date(expiry)} МСК).{offer_note}"
        else:
            text = f"🔔 <b>Подписка заканчивается через {left}</b>\n\nПосле {_ret_date(expiry)} МСК VPN отключится.{offer_note}"
        await ret_try_send(bot, user_id, text, [[_buy_btn(user_id, now)]], f"exp_{k}", str(expiry), "service", silent=ret_is_quiet(now), now=now)


async def ret_expired_notices(bot, now: int):
    """Подписка закончилась — сообщаем сразу (в пределах нескольких минут), а не через сутки."""
    rows = _ret_query(_ret_base_users_sql("AND u.expiry_time>? AND u.expiry_time<=?"), (now - 6 * 3600, now))
    for user_id, sub_id, expiry, role, limit in rows:
        text = (f"🛑 <b>Срок подписки истёк</b>\n\nДоступ к VPN отключён с {_ret_date(expiry)} МСК.\n"
                f"Чтобы вернуть подключение, оформите продление — всё заработает на тех же устройствах.{_ret_offer_line(user_id, now)}")
        await ret_try_send(bot, user_id, text, [[_buy_btn(user_id, now, "💳 Продлить подписку", style=ButtonStyle.SUCCESS)]], "exp_expired", str(expiry), "service", silent=ret_is_quiet(now), now=now)


# ---------------------------------------------------------------- 2. ЗАБОТА ПОСЛЕ ПОКУПКИ / РЕГИСТРАЦИИ
async def ret_connect_checks(bot, now: int, budget: list):
    # 2.1 первая покупка: через 3 часа ни одного устройства -> спросить, что случилось; через сутки — ещё раз
    purchases = _ret_query(
        "SELECT p.id, p.user_id, p.ts, u.github_raw_url FROM purchases p JOIN users u ON u.user_id=p.user_id "
        "WHERE p.is_first=1 AND p.ts<=? AND p.ts>? ", (now - 3 * 3600, now - 72 * 3600))
    for pid, user_id, ts, sub_id in purchases:
        key = "nc24h" if now - ts >= 24 * 3600 else "nc3h"
        if key == "nc24h" and not _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='nc3h' AND ref_key=? AND skipped=0", (user_id, str(pid))):
            continue                                           # 24-часовое напоминание только если 3-часовое было отправлено
        if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key=? AND ref_key=?", (user_id, key, str(pid))):
            continue
        if budget[0] <= 0:
            return
        budget[0] -= 1
        info = await ret_devices_info(sub_id)
        if info is None:
            continue
        if info[0] > 0:
            ret_mark(user_id, "nc3h", str(pid), "soft", now); ret_mark(user_id, "nc24h", str(pid), "soft", now)   # подключился — молчим
            continue
        if key == "nc3h":
            text = ("👋 <b>Как дела с подключением?</b>\n\nВы оформили подписку, но мы пока не видим ни одного подключённого устройства. "
                    "Возможно, что-то пошло не так?\n\nЭто бывает: не тот импорт, приложение не обновилось или не получилось вставить ссылку. "
                    "Мы поможем — выберите, что удобнее:")
        else:
            text = ("🤝 <b>Всё ещё не подключились?</b>\n\nПрошли сутки, а подключённых устройств нет. Не оставляйте это на потом — "
                    "напишите в поддержку, мы разберёмся вместе и подскажем, что сделать именно на вашем устройстве.")
        rows = [[_btn("🆘 Написать в поддержку", url=RET_SUPPORT_URL)], [_btn("📖 Инструкция", url=RET_GUIDE_URL)], [_btn("📲 Подключиться", cb="connect", style=ButtonStyle.PRIMARY)]]
        await ret_try_send(bot, user_id, text, rows, key, str(pid), "soft", now=now)

    # 2.2 новый пользователь с бонусными днями не подключил устройство за 6 часов
    rows_new = _ret_query(_ret_base_users_sql(
        "AND m.first_seen_ts>? AND m.first_seen_ts<=? AND u.expiry_time>? "
        "AND NOT EXISTS (SELECT 1 FROM purchases p WHERE p.user_id=u.user_id)"), (now - 48 * 3600, now - 6 * 3600, now))
    for user_id, sub_id, expiry, role, limit in rows_new:
        if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='new_unused'", (user_id,)):
            continue
        if budget[0] <= 0:
            return
        budget[0] -= 1
        info = await ret_devices_info(sub_id)
        if info is None:
            continue
        if info[0] > 0:
            ret_mark(user_id, "new_unused", "1", "soft", now)
            continue
        text = ("🎁 <b>Ваши бонусные дни ещё не используются</b>\n\nПодключиться — это пара кликов: выберите своё устройство, "
                "импортируйте ключ, и VPN работает. Если что-то не получается — мы на связи.")
        rows = [[_btn("📲 Подключиться", cb="connect", style=ButtonStyle.PRIMARY)], [_btn("📖 Инструкция", url=RET_GUIDE_URL)], [_btn("🆘 Поддержка", url=RET_SUPPORT_URL)]]
        await ret_try_send(bot, user_id, text, rows, "new_unused", "1", "soft", now=now)

    # 2.3 давно не видели ни одного устройства при активной подписке
    idle = _ret_query(_ret_base_users_sql(
        "AND u.expiry_time>? AND u.expiry_time<?"), (now + 3 * 86400, now + RET_INF_DAYS * 86400))
    month = dt.datetime.fromtimestamp(now, RET_TZ).strftime("%Y-%m")
    for user_id, sub_id, expiry, role, limit in idle:
        if budget[0] <= 3:
            return
        if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='idle7d' AND ref_key=?", (user_id, month)):
            continue
        if not _ret_query("SELECT 1 FROM purchases WHERE user_id=? AND ts<? LIMIT 1", (user_id, now - 7 * 86400)):
            continue
        budget[0] -= 1
        info = await ret_devices_info(sub_id)
        if info is None or info[0] == 0 or info[1] == 0:
            continue
        if now - info[1] > 7 * 86400:
            text = ("👀 <b>Давно вас не видели</b>\n\nПодписка активна, но подключений за последнюю неделю не было. Всё ли в порядке? "
                    "Если VPN перестал работать или что-то не подключается — напишите нам, поможем.")
            rows = [[_btn("🆘 Написать в поддержку", url=RET_SUPPORT_URL)], [_btn("📲 Подключиться", cb="connect", style=ButtonStyle.PRIMARY)]]
            await ret_try_send(bot, user_id, text, rows, "idle7d", month, "soft", now=now)


# ---------------------------------------------------------------- 3. АКЦИИ И ВОЗВРАТ
async def ret_winback(bot, now: int):
    """Подписка истекла и не продлена: три волны со скидкой (1, 7 и 30 дней после окончания)."""
    stages = [("winback_1d", 1 * 86400, "👋 <b>Мы по вам скучаем</b>\n\nПодписка закончилась вчера. Вернитесь — и подключение заработает на ваших устройствах без повторной настройки."),
              ("winback_7d", 7 * 86400, "💛 <b>Неделя без Sonata VPN</b>\n\nЗнаем, что без доступа неудобно. Мы подготовили для вас скидку на возвращение."),
              ("winback_30d", 30 * 86400, "🔥 <b>Лучшее предложение для возвращения</b>\n\nПрошёл месяц — и мы хотим, чтобы вы вернулись. Это самая большая скидка, которую мы даём.")]
    for key, delay, intro in stages:
        rows = _ret_query(_ret_base_users_sql("AND u.expiry_time>0 AND u.expiry_time<=? AND u.expiry_time>?"), (now - delay, now - delay - 36 * 3600))
        for user_id, sub_id, expiry, role, limit in rows:
            if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key=? AND ref_key=?", (user_id, key, str(expiry))):
                continue
            if _ret_query("SELECT 1 FROM purchases WHERE user_id=? AND ts>? LIMIT 1", (user_id, expiry - 86400)):
                ret_mark(user_id, key, str(expiry), "marketing", now)    # уже продлил после окончания — не тревожим
                continue
            if ret_is_quiet(now):
                continue
            grant_offer(user_id, key, now=now)
            text = intro + _ret_offer_line(user_id, now)
            await ret_try_send(bot, user_id, text, [[_buy_btn(user_id, now)]], key, str(expiry), "marketing", now=now)


async def ret_offer_expiring(bot, now: int):
    rows = _ret_query("SELECT id, user_id, percent, expires_ts, created_ts FROM user_offers WHERE used_ts IS NULL AND expires_ts>? AND expires_ts<=? AND expires_ts-created_ts>=259200",
                      (now, now + 24 * 3600))
    for oid, user_id, pct, exp, created in rows:
        text = f"⏰ <b>Скидка −{pct}% сгорает</b>\n\nОсталось <b>{ret_human(exp - now)}</b> (до {_ret_date(exp)} МСК). Потом цена вернётся к обычной."
        await ret_try_send(bot, user_id, text, [[_buy_btn(user_id, now, "💳 Выбрать тариф", style=ButtonStyle.SUCCESS)]], "offer_expiring", str(oid), "marketing", now=now)


async def ret_loyalty(bot, now: int):
    """Постоянным клиентам: каждые 3 покупки — скидка в благодарность."""
    rows = _ret_query(_ret_base_users_sql("AND u.expiry_time>?"), (now,))
    for user_id, sub_id, expiry, role, limit in rows:
        n = _ret_query("SELECT COUNT(*) FROM purchases WHERE user_id=?", (user_id,))[0][0]
        if n < 3:
            continue
        ref = str(n // 3)
        if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='loyal_long' AND ref_key=?", (user_id, ref)):
            continue
        if expiry - now > 10 * 86400 or ret_is_quiet(now):
            continue                                                # напоминаем ближе к продлению
        grant_offer(user_id, "loyal_long", now=now)
        text = f"💛 <b>Спасибо, что вы с нами!</b>\n\nВы продлевали подписку уже {n} раз(а) — для нас это лучшая оценка. Дарим скидку постоянному клиенту.{_ret_offer_line(user_id, now)}"
        await ret_try_send(bot, user_id, text, [[_buy_btn(user_id, now, "💳 Выбрать тариф", style=ButtonStyle.SUCCESS)]], "loyal_long", ref, "marketing", now=now)


async def ret_referral_nudge(bot, now: int, budget: list):
    """Через 3 дня после первой покупки, если устройство подключено — предлагаем позвать друга (+3 дня обоим)."""
    rows = _ret_query("SELECT p.id, p.user_id, u.github_raw_url FROM purchases p JOIN users u ON u.user_id=p.user_id WHERE p.is_first=1 AND p.ts<=? AND p.ts>?",
                      (now - 3 * 86400, now - 10 * 86400))
    for pid, user_id, sub_id in rows:
        if _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='ref_nudge'", (user_id,)):
            continue
        if budget[0] <= 0:
            return
        budget[0] -= 1
        info = await ret_devices_info(sub_id)
        if not info or info[0] == 0:
            continue
        link = f"https://t.me/{RET_BOT_USERNAME}?start=ref{user_id}"
        text = (f"🤝 <b>Позовите друга — получите бонус</b>\n\nЗа каждого друга, который подтвердит аккаунт по вашей ссылке, вы оба получаете <b>+3 дня</b> подписки.\n\n"
                f"Ваша ссылка:\n<code>{link}</code>")
        await ret_try_send(bot, user_id, text, [[_btn("👤 Личный кабинет", cb="cabinet")]], "ref_nudge", "1", "marketing", now=now)


async def ret_year_upsell(bot, now: int):
    """Тем, кто продлевает месячную подписку, показываем выгоду годового тарифа (с реальным расчётом)."""
    rows = _ret_query(_ret_base_users_sql("AND u.expiry_time>? AND u.expiry_time<=?"), (now, now + 7 * 86400))
    month = dt.datetime.fromtimestamp(now, RET_TZ).strftime("%Y-%m")
    for user_id, sub_id, expiry, role, limit in rows:
        n30 = _ret_query("SELECT COUNT(*) FROM purchases WHERE user_id=? AND payload='vpn_30_days_subscription'", (user_id,))[0][0]
        if n30 < 2 or _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='year_upsell' AND ref_key=?", (user_id, month)):
            continue
        monthly_year = RET_PRICES["vpn_30_days_subscription"] * 12
        year_price = RET_PRICES["vpn_365_days_subscription"]
        grant_offer(user_id, "year_upsell", now=now)
        year_now = get_discount_info(year_price, user_id)["price"]
        text = (f"📈 <b>Годовой тариф выгоднее</b>\n\n12 месяцев по {RET_PRICES['vpn_30_days_subscription']} ₽ — это {monthly_year} ₽. Годовой — <b>{year_now} ₽</b> "
                f"(экономия {max(0, monthly_year - year_now)} ₽) и <b>безлимит устройств</b>.{_ret_offer_line(user_id, now)}")
        await ret_try_send(bot, user_id, text, [[_btn(f"🚀 Годовой — {year_now} ₽", cb="pay_365_days", style=ButtonStyle.DANGER)]], "year_upsell", month, "marketing", now=now)


async def ret_slots_upsell(bot, now: int, budget: list):
    """Если все слоты устройств заняты — предлагаем расширить лимит."""
    rows = _ret_query(_ret_base_users_sql("AND u.expiry_time>? AND u.expiry_time<?"), (now + 2 * 86400, now + RET_INF_DAYS * 86400))
    for user_id, sub_id, expiry, role, limit in rows:
        if budget[0] <= 5:
            return
        if limit >= 999 or _ret_query("SELECT 1 FROM campaign_log WHERE user_id=? AND campaign_key='slots_upsell' AND sent_ts>?", (user_id, now - 30 * 86400)):
            continue
        if not _ret_query("SELECT 1 FROM purchases WHERE user_id=? LIMIT 1", (user_id,)):
            continue
        budget[0] -= 1
        info = await ret_devices_info(sub_id)
        if not info or info[2] <= 0 or info[0] < info[2]:
            continue
        text = f"📱 <b>Все слоты устройств заняты</b>\n\nПодключено {info[0]} из {info[2]}. Чтобы добавить ещё телефон, ноутбук или ТВ, расширьте лимит — это недорого и применяется сразу."
        await ret_try_send(bot, user_id, text, [[_btn("📱 Расширить лимит устройств", cb="buy_device_limit", style=ButtonStyle.SUCCESS)]], "slots_upsell", str(now // 86400), "marketing", now=now)


async def ret_ref_email_reminder(bot, now: int):
    """Напоминание о бонусе за приглашение, если e-mail ещё не подтверждён (работает только когда включена проверка по почте)."""
    try:
        if not email_verify_active():
            return
    except NameError:
        return
    rows = _ret_query("SELECT referral_id, created_at FROM referral_pending WHERE status='pending' AND created_at<=? AND created_at>?", (now - 24 * 3600, now - 6 * 86400))
    for user_id, created in rows:
        ref = "d5" if now - created >= 5 * 86400 else "d1"
        text = "🎁 <b>Бонус за приглашение ждёт вас</b>\n\nПодтвердите e-mail — и вы с пригласившим получите по +3 дня. Это займёт минуту."
        await ret_try_send(bot, user_id, text, [[_btn("📧 Подтвердить почту", cb="refv:start", style=ButtonStyle.PRIMARY)]], "ref_email_rem", ref, "soft", now=now)


# ---------------------------------------------------------------- 4. ХУКИ И ГЛАВНЫЙ ЦИКЛ
async def ret_on_purchase(bot, user_id: int, payload: str, days: int, paid_rub: int, now: int = None):
    """Вызывается после успешной оплаты тарифа: журнал покупок, списание применённой скидки, награда за продление."""
    now = now or int(time.time())
    conn = _ret_db()
    try:
        cur = conn.cursor()
        cur.execute('INSERT OR IGNORE INTO user_meta (user_id, first_seen_ts) VALUES (?, 0)', (user_id,))
        cur.execute('SELECT first_seen_ts FROM user_meta WHERE user_id=?', (user_id,))
        first_seen = cur.fetchone()[0] or 0
        cur.execute('SELECT COUNT(*) FROM purchases WHERE user_id=?', (user_id,))
        n_before = cur.fetchone()[0]
        is_first = 1 if (n_before == 0 and first_seen > 0) else 0
        conn.commit()
    finally:
        conn.close()
    pct_used = 0
    base = RET_PRICES.get(payload)
    if base and paid_rub < base:                                  # скидка действительно была применена — сжигаем подходящую персональную
        o = get_best_offer(user_id, now - 600)
        if o and max(1, int(base * (100 - o["percent"]) / 100)) == paid_rub:
            consume_offer(o["id"], now); pct_used = o["percent"]
        else:
            pct_used = round(100 - paid_rub * 100 / base)
    conn = _ret_db()
    try:
        conn.execute('INSERT INTO purchases (user_id, payload, days, paid_rub, ts, is_first, discount_pct) VALUES (?,?,?,?,?,?,?)',
                     (user_id, payload, days, paid_rub, now, is_first, pct_used))
        conn.commit()
    finally:
        conn.close()
    n = n_before + 1
    if n == 2:                                                    # человек продлил — благодарим скидкой на следующее продление (2 месяца)
        if grant_offer(user_id, "loyal_renew", now=now):
            text = (f"💛 <b>Спасибо, что остаётесь с нами!</b>\n\nВы продлили подписку — в благодарность даём скидку на следующее продление."
                    f"{_ret_offer_line(user_id, now)}")
            await ret_try_send(bot, user_id, text, [[_btn("👤 Личный кабинет", cb="cabinet")]], "loyal_renew", str(n), "service", now=now)


async def ret_tick(bot, now: int = None):
    now = now or int(time.time())
    conn = _ret_db()
    try:
        cur = conn.cursor()
        cur.execute('INSERT OR IGNORE INTO user_meta (user_id, first_seen_ts) SELECT user_id, ? FROM users', (now,))
        cur.execute("INSERT OR IGNORE INTO sub_track (user_id, expiry_time, first_seen_ts, first_remaining) "
                    "SELECT user_id, expiry_time, ?, expiry_time-? FROM users WHERE expiry_time>? AND expiry_time<?",
                    (now, now, now, now + RET_INF_DAYS * 86400))
        cur.execute('DELETE FROM sub_track WHERE expiry_time<?', (now - 45 * 86400,))
        cur.execute("DELETE FROM campaign_log WHERE sent_ts<? AND kind<>'marketing'", (now - 120 * 86400,))
        conn.commit()
    finally:
        conn.close()
    budget = [RET_API_BUDGET_PER_TICK]
    for step in (ret_expiry_notices, ret_expired_notices):
        try: await step(bot, now)
        except Exception as e: logging.error(f"[RET] Ошибка шага {step.__name__}: {e}", exc_info=True)
    for step in (ret_connect_checks, ret_referral_nudge, ret_slots_upsell):
        try: await step(bot, now, budget)
        except Exception as e: logging.error(f"[RET] Ошибка шага {step.__name__}: {e}", exc_info=True)
    for step in (ret_winback, ret_offer_expiring, ret_loyalty, ret_year_upsell, ret_ref_email_reminder):
        try: await step(bot, now)
        except Exception as e: logging.error(f"[RET] Ошибка шага {step.__name__}: {e}", exc_info=True)


async def scheduler(bot):
    """Главный цикл: проверка каждые 5 минут (раньше — раз в сутки)."""
    await asyncio.sleep(15)
    while True:
        try:
            await ret_tick(bot)
        except Exception as e:
            logging.error(f"Критическая ошибка ретеншн-планировщика: {e}", exc_info=True)
        await asyncio.sleep(RET_TICK_SECONDS)


# ---------------------------------------------------------------- 5. КОМАНДЫ
@dp.callback_query(F.data == "ret:off")
async def ret_cb_off(callback: types.CallbackQuery):
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO user_meta (user_id) VALUES (?)', (callback.from_user.id,))
        conn.execute('UPDATE user_meta SET promos_off=1 WHERE user_id=?', (callback.from_user.id,))
        conn.commit()
    finally:
        conn.close()
    await callback.answer("Акции отключены. Важные уведомления о подписке продолжат приходить.", show_alert=True)
    try: await callback.message.edit_reply_markup(reply_markup=None)
    except Exception: pass


@dp.message(Command("promo_off"))
async def ret_cmd_off(message: types.Message):
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO user_meta (user_id) VALUES (?)', (message.from_user.id,))
        conn.execute('UPDATE user_meta SET promos_off=1 WHERE user_id=?', (message.from_user.id,))
        conn.commit()
    finally:
        conn.close()
    await message.answer("🔕 Акции отключены. Важные уведомления о подписке продолжат приходить. Включить обратно: /promo_on")


@dp.message(Command("promo_on"))
async def ret_cmd_on(message: types.Message):
    conn = _ret_db()
    try:
        conn.execute('INSERT OR IGNORE INTO user_meta (user_id) VALUES (?)', (message.from_user.id,))
        conn.execute('UPDATE user_meta SET promos_off=0 WHERE user_id=?', (message.from_user.id,))
        conn.commit()
    finally:
        conn.close()
    await message.answer("🔔 Акции снова включены.")


@dp.message(Command("offer"))
async def ret_cmd_offer(message: types.Message, command: CommandObject):
    """Админ: /offer <user_id> <процент> <часов> — выдать персональную скидку вручную."""
    if message.from_user.id != ADMIN_ID:
        return
    try:
        uid, pct, hours = (int(x) for x in (command.args or "").split())
    except ValueError:
        await message.answer("Формат: <code>/offer ID_пользователя процент часов</code>\nПример: <code>/offer 123456789 25 48</code>", parse_mode="HTML")
        return
    if not (1 <= pct <= 90 and 1 <= hours <= 24 * 90):
        await message.answer("Процент 1–90, срок 1–2160 часов.")
        return
    oid = grant_offer(uid, "manual", pct, hours)
    if not oid:
        await message.answer("У пользователя уже есть не меньшая активная скидка.")
        return
    await ret_try_send(bot, uid, f"🎁 <b>Для вас персональная скидка −{pct}%</b>{_ret_offer_line(uid)}", [[_btn("💳 Выбрать тариф", cb="buy", style=ButtonStyle.SUCCESS)]], "manual", str(oid), "service")
    await message.answer(f"✅ Скидка −{pct}% на {hours} ч. выдана пользователю {uid}.")


@dp.message(Command("ret_status"))
async def ret_cmd_status(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    now = int(time.time())
    active = _ret_query("SELECT COUNT(*) FROM user_offers WHERE used_ts IS NULL AND expires_ts>?", (now,))[0][0]
    used = _ret_query("SELECT COUNT(*) FROM user_offers WHERE used_ts IS NOT NULL")[0][0]
    camp = _ret_query("SELECT campaign_key, COUNT(*) FROM campaign_log WHERE sent_ts>? AND skipped=0 GROUP BY campaign_key ORDER BY 2 DESC", (now - 86400,))
    pur = _ret_query("SELECT COUNT(*), COALESCE(SUM(paid_rub),0) FROM purchases WHERE ts>?", (now - 7 * 86400,))[0]
    lines = "\n".join(f"• {k}: {c}" for k, c in camp) or "—"
    await message.answer(f"<b>🎯 Ретеншн-движок</b>\nАктивных скидок: <b>{active}</b>, использовано: <b>{used}</b>\nПокупок за 7 дней: <b>{pur[0]}</b> на <b>{pur[1]} ₽</b>\n\n<b>Сообщений за 24 ч:</b>\n{lines}", parse_mode="HTML")


# =====================================================================
# 🔄 ОТКАТ ЛИМИТА УСТРОЙСТВ ПОСЛЕ ОКОНЧАНИЯ ПОДПИСКИ (999 / докупленные слоты -> 5)
# =====================================================================
DEFAULT_DEVICE_LIMIT = 5
LIMIT_EXEMPT_ROLES = ("creator", "admin", "ambassador", "partner")   # этим ролям лимит не трогаем

def _is_limit_exempt(user_id, role) -> bool:
    return user_id == ADMIN_ID or (role or "user") in LIMIT_EXEMPT_ROLES

async def reset_expired_device_limits() -> int:
    """Всем, у кого подписка закончилась, а лимит устройств не равен 5 — возвращает 5 (в БД и на сайте)."""
    now = int(time.time())
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT user_id, github_raw_url, expiry_time, role FROM users "
        "WHERE expiry_time > 0 AND expiry_time <= ? AND device_limit IS NOT NULL AND device_limit != ?",
        (now, DEFAULT_DEVICE_LIMIT)
    )
    rows = [r for r in cursor.fetchall() if not _is_limit_exempt(r[0], r[3])]
    for user_id, _sub, _exp, _role in rows:
        cursor.execute("UPDATE users SET device_limit = ? WHERE user_id = ?", (DEFAULT_DEVICE_LIMIT, user_id))
    conn.commit()
    conn.close()

    for user_id, sub_id, expiry, _role in rows:
        logging.info(f"🔄 [ЛИМИТ] Подписка {user_id} истекла — лимит устройств сброшен до {DEFAULT_DEVICE_LIMIT}")
        if sub_id:
            try:
                await send_sub_to_website(sub_id, "", expiry, device_limit=DEFAULT_DEVICE_LIMIT)
            except Exception as e:
                logging.error(f"Не удалось передать сброшенный лимит на сайт для {user_id}: {e}")
    return len(rows)

async def device_limit_watchdog():
    """Проверка каждые 15 минут (и сразу после запуска бота)."""
    await asyncio.sleep(5)
    while True:
        try:
            await reset_expired_device_limits()
        except Exception as e:
            logging.error(f"Ошибка отката лимитов устройств: {e}")
        await asyncio.sleep(15 * 60)


from db_partners import init_partner_db

# Вызывать строго ПЕРЕД запуском бота (перед start_polling)
init_partner_db()

#======================================================================
# 🔕 Кнопка «Отключить уведомления об этом устройстве» (приходит из index.php)
# Вставьте этот блок в main.py на уровне модуля — например, перед `async def main():`.
# Использует уже существующие в боте: dp, F, types, aiohttp, logging, re, API_URL, SECRET_KEY,
# get_user_from_db, InlineKeyboardMarkup, InlineKeyboardButton.
# (если `import re` в main.py ещё нет — он есть: в файле уже используется re)
# ======================================================================
@dp.callback_query(F.data.startswith("dnm:") | F.data.startswith("dnu:"))
async def device_notify_toggle(callback: types.CallbackQuery):
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not re.fullmatch(r"e[a-f0-9]{15}", parts[1]) or not re.fullmatch(r"[a-f0-9]{16}", parts[2]):
        await callback.answer("Некорректная кнопка.", show_alert=True)
        return
    action, sub_id, dev_key = parts
    mute = (action == "dnm")

    # Кнопку может нажать только владелец этой подписки
    row = get_user_from_db(callback.from_user.id)
    if not row or len(row) <= 3 or row[3] != sub_id:
        await callback.answer("Эта кнопка относится к другой подписке.", show_alert=True)
        return

    url = f"{API_URL}?secret={SECRET_KEY}&mute_device={sub_id}&dev_key={dev_key}&mute={'1' if mute else '0'}"
    data = {}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
    except Exception as e:
        logging.error(f"[MUTE DEVICE] Не удалось связаться с сайтом: {e}")

    if not isinstance(data, dict) or data.get("status") != "success":
        await callback.answer("Не удалось сохранить настройку. Попробуйте позже.", show_alert=True)
        return

    await callback.answer("Готово")

    if mute:
        text = (
            "🔕 <b>Уведомления для этого устройства отключены</b>\n\n"
            "<blockquote>Вы больше не получите сообщения «Новое устройство» и «Лимит устройств» именно по нему.\n"
            "Подключение работает как прежде, слот остаётся занятым. Остальных устройств это не касается.</blockquote>\n\n"
            f"ID устройства: <code>{dev_key}</code>\n"
            "<i>Если вы не узнаёте это устройство — удалите его в Личном кабинете.</i>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Включить уведомления обратно", callback_data=f"dnu:{sub_id}:{dev_key}")]
        ])
    else:
        text = (
            "🔔 <b>Уведомления для этого устройства снова включены</b>\n\n"
            f"ID устройства: <code>{dev_key}</code>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отключить уведомления об этом устройстве", callback_data=f"dnm:{sub_id}:{dev_key}")]
        ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        logging.warning(f"[MUTE DEVICE] Не удалось обновить сообщение: {e}")

# --- Запуск ---
async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    init_db()
    logging.info("Диспетчер: База данных успешно инициализирована таблицами.")
    static_bypass_block.setup(globals())
    await premium_emoji.setup(bot, dp, ADMIN_ID)
    auto_bypass_block.setup(globals())
    tg_widgets.setup(dp, globals())
    trial_block.setup(globals())
    ads_tracker.setup(globals())
    domain_manager_block.setup(globals())


    try:
        import miniapp_api
        miniapp_api.configure_from_bot(globals())
        await miniapp_api.start_server()
    except Exception as e:
        logging.error(f"Ошибка запуска miniapp_api: {e}", exc_info=True)

    asyncio.create_task(scheduler(bot))
    asyncio.create_task(device_limit_watchdog())
    asyncio.create_task(miniapp_resync_loop())
    asyncio.create_task(log_my_ip())
    asyncio.create_task(trial_block.trial_sweep_loop(bot))
    logging.info("Диспетчер: запускаю polling")
    try:
        await dp.start_polling(bot, allowed_updates=tg_widgets.allowed_updates(dp))
    finally:
        await bot.session.close()






def get_all_users_from_db():
    """Получить список Telegram ID всех пользователей бота для рассылки"""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users')
    rows = cursor.fetchall()
    conn.close()
    # Превращаем список кортежей [(123,), (456,)] в обычный список [123, 456]
    return [row[0] for row in rows]


if __name__ == '__main__':
    asyncio.run(main())
