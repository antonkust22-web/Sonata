"""
auto_bypass_block.py — «Авто-обход»: готовый xray JSON-конфиг (для Happ) в подписке Sonata VPN.

Подключение в основном файле:

    import auto_bypass_block
    ...
    async def main():
        ...
        auto_bypass_block.setup(globals())   # ПЕРВЫМ среди всех *.setup(globals()), до trial_block и miniapp_api

Рядом с этим файлом (в той же папке, что и основной файл бота) должен лежать
    auto_bypass_config.json
— тот самый JSON, который вы прислали, без единой правки.

Что делает модуль:
  * читает auto_bypass_config.json, меняет в нём только название (remarks -> «🇷🇺 Авто-обход»)
    и убирает log.access (путь к файлу логов с вашего iPhone, на других устройствах он не существует);
  * сжимает JSON в одну строку и добавляет её в каждый собранный конфиг перед сервером ru_1
    (если ru_1 нет в конфиге — в конец). Панели не опрашиваются, сервера нет в SERVERS;
  * дальше конфиг, как обычно, пишется в БД бота и уходит на сайт;
  * команда /autobypass (только ADMIN_ID): вкл/выкл выдачи, /autobypass reload — перечитать JSON без перезапуска;
  * переключатель хранится в БД бота (таблица auto_bypass_settings).

Работает через обёртку над get_vpn_config_clean в globals() основного файла: всё, что её вызывает
(подключение, продление, /update_servers, промокоды), получает конфиг с «Авто-обходом».
"""
import json
import logging
import os
import sqlite3

from aiogram import F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

# ---------------------------------------------------------------- НАСТРОЙКИ
NAME = "Авто-обход"
FLAG = "🇷🇺"
BEFORE_SERVER_ID = "ru_1"          # перед этим сервером вставляется «Авто-обход»
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto_bypass_config.json")

_state = {"enabled": True, "db_path": None, "line": None, "error": "", "size": 0}


# ---------------------------------------------------------------- JSON-КОНФИГ
def load_config() -> bool:
    """Читает JSON, меняет название, убирает log.access, сжимает в одну строку."""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            raise ValueError("корень JSON должен быть объектом { ... }")
        cfg["remarks"] = f"{FLAG} {NAME}"
        log = cfg.get("log")
        if isinstance(log, dict):
            log.pop("access", None)
        _state["line"] = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
        _state["size"] = len(_state["line"].encode("utf-8"))
        _state["error"] = ""
        logging.info(f"[AUTOBYPASS] JSON загружен: {_state['size']} байт")
        return True
    except Exception as e:
        _state["line"] = None
        _state["size"] = 0
        _state["error"] = f"{type(e).__name__}: {e}"
        logging.error(f"[AUTOBYPASS] Не удалось загрузить {CONFIG_PATH}: {_state['error']}")
        return False


# ---------------------------------------------------------------- ПЕРЕКЛЮЧАТЕЛЬ В БД
def _conn():
    conn = sqlite3.connect(_state["db_path"], timeout=30.0)
    conn.execute("CREATE TABLE IF NOT EXISTS auto_bypass_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    return conn


def _load_flag():
    try:
        conn = _conn()
        try:
            row = conn.execute("SELECT value FROM auto_bypass_settings WHERE key='enabled'").fetchone()
        finally:
            conn.close()
        _state["enabled"] = (row[0] != "0") if row else True     # по умолчанию включён
    except Exception as e:
        logging.error(f"[AUTOBYPASS] Не удалось прочитать настройку: {e}")


def is_enabled() -> bool:
    return bool(_state["enabled"])


def set_enabled(on: bool) -> bool:
    try:
        conn = _conn()
        try:
            conn.execute("INSERT OR REPLACE INTO auto_bypass_settings (key, value) VALUES ('enabled', ?)",
                         ("1" if on else "0",))
            conn.commit()
        finally:
            conn.close()
        _state["enabled"] = bool(on)
        logging.info(f"[AUTOBYPASS] {'ВКЛЮЧЁН' if on else 'ВЫКЛЮЧЕН'}")
        return True
    except Exception as e:
        logging.error(f"[AUTOBYPASS] Не удалось сохранить настройку: {e}")
        return False


# ---------------------------------------------------------------- ВСТАВКА В КОНФИГ
def _server_ip(servers, server_id):
    try:
        items = servers.all() if hasattr(servers, "all") else list(servers)
        return next((s.get("my_ip") for s in items if s.get("id") == server_id), None)
    except Exception:
        return None


def _inject(links, servers):
    """Новый список с JSON-строкой «Авто-обхода» перед BEFORE_SERVER_ID (или в конце)."""
    line = _state["line"]
    if not line or line in links:
        return links
    links = list(links)
    pos = None
    ip = _server_ip(servers, BEFORE_SERVER_ID)
    if ip:
        for i, l in enumerate(links):
            if f"@{ip}:" in l:
                pos = i
                break
    if pos is None:
        links.append(line)
    else:
        links.insert(pos, line)
    return links


# ---------------------------------------------------------------- ТЕКСТЫ КОМАНДЫ
def _text() -> str:
    on = is_enabled()
    if _state["line"]:
        cfg_state = f"✅ загружен ({_state['size'] // 1024 + 1} КБ)"
    else:
        cfg_state = f"❌ не загружен: <code>{_state['error'] or 'нет данных'}</code>"
    return (f"🛰 <b>{NAME}</b>\n\n"
            f"Статус: {'🟢 <b>включён</b>' if on else '🔴 <b>выключен</b>'}\n"
            f"JSON-конфиг: {cfg_state}\n"
            f"Стоит в конфиге перед «{BEFORE_SERVER_ID}» и выдаётся всем с подпиской.\n\n"
            "<i>Изменение попадёт в конфиги при следующем «Подключиться» или продлении. "
            "Чтобы обновить сразу всем активным — /update_servers.\n"
            "Перечитать JSON-файл без перезапуска: /autobypass reload</i>")


def _kb() -> InlineKeyboardMarkup:
    on = is_enabled()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=("✅ Включён ✔" if on else "✅ Включить"), callback_data="abp:1")],
        [InlineKeyboardButton(text=("❌ Выключен ✔" if not on else "❌ Выключить"), callback_data="abp:0")],
        [InlineKeyboardButton(text="🔄 Перечитать JSON", callback_data="abp:r")],
    ])


# ---------------------------------------------------------------- ПОДКЛЮЧЕНИЕ К БОТУ
def setup(g: dict):
    """Вызывать из main() как auto_bypass_block.setup(globals())."""
    dp = g["dp"]
    admin_id = g["ADMIN_ID"]

    _state["db_path"] = g["DB_PATH"]
    _load_flag()
    load_config()

    # 1) оборачиваем get_vpn_config_clean (один раз, даже если setup вызвали дважды)
    original = g.get("get_vpn_config_clean")
    if original is None:
        logging.error("[AUTOBYPASS] get_vpn_config_clean не найдена в globals() — вставка в конфиг НЕ работает")
    elif not getattr(original, "_auto_bypass_wrapped", False):
        async def wrapped(*args, **kwargs):
            result = await original(*args, **kwargs)
            try:
                links, expiry = result
                # если ни одна панель не ответила (links пуст) — ничего не трогаем,
                # чтобы renew_* оставлял прежний рабочий конфиг, а не затирал его одной строкой
                if links and is_enabled() and _state["line"]:
                    links = _inject(links, g.get("SERVERS", []))
                return links, expiry
            except Exception as e:
                logging.error(f"[AUTOBYPASS] Ошибка вставки в конфиг: {e}", exc_info=True)
                return result

        wrapped._auto_bypass_wrapped = True
        wrapped.__name__ = getattr(original, "__name__", "get_vpn_config_clean")
        g["get_vpn_config_clean"] = wrapped

    # 2) команда /autobypass (+ on | off | reload)
    @dp.message(Command("autobypass"))
    async def cmd_autobypass(message: types.Message, command: CommandObject):
        if message.from_user.id != admin_id:
            return
        arg = (command.args or "").strip().lower()
        if arg in ("on", "1", "вкл"):
            if not set_enabled(True):
                await message.answer("❌ Не удалось сохранить.")
                return
        elif arg in ("off", "0", "выкл"):
            if not set_enabled(False):
                await message.answer("❌ Не удалось сохранить.")
                return
        elif arg == "reload":
            load_config()
        await message.answer(_text(), reply_markup=_kb(), parse_mode="HTML")

    @dp.callback_query(F.data.startswith("abp:"))
    async def cb_autobypass(callback: types.CallbackQuery):
        if callback.from_user.id != admin_id:
            await callback.answer("❌ Нет прав.", show_alert=True)
            return
        action = callback.data.split(":")[1]
        if action == "r":
            ok = load_config()
            await callback.answer("✅ JSON перечитан" if ok else "❌ Ошибка чтения JSON", show_alert=not ok)
        else:
            if not set_enabled(action == "1"):
                await callback.answer("❌ Не удалось сохранить.", show_alert=True)
                return
            await callback.answer("✅ Сохранено")
        try:
            await callback.message.edit_text(_text(), reply_markup=_kb(), parse_mode="HTML")
        except TelegramBadRequest:
            pass

    logging.info(f"[AUTOBYPASS] Модуль подключён, выдача: {'ВКЛ' if is_enabled() else 'ВЫКЛ'}, "
                 f"JSON: {'ок' if _state['line'] else 'НЕ ЗАГРУЖЕН'}")