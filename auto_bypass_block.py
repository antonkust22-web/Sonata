"""
auto_bypass_block.py — статичный сервер «Авто-обход» для Sonata VPN.

Подключение в основном файле:

    import auto_bypass_block
    ...
    async def main():
        ...
        auto_bypass_block.setup(globals())   # ПЕРВЫМ среди всех *.setup(globals()), до trial_block и miniapp_api

Что делает модуль:
  * добавляет в каждый собранный конфиг готовую ссылку vless:// «Авто-обход»
    (панели не опрашиваются, сервера нет в SERVERS — это просто строка в конфиге);
  * ставит её перед сервером ru_1 (если ru_1 нет в конфиге — в конец);
  * команда /autobypass (только ADMIN_ID) включает и выключает выдачу;
  * переключатель хранится в БД бота (таблица auto_bypass_settings) и переживает перезапуск.

Как это работает: setup() оборачивает функцию get_vpn_config_clean в globals() основного файла.
Всё, что её вызывает (подключение, продление, /update_servers, промокоды), автоматически
получает конфиг с «Авто-обходом», а дальше конфиг как обычно пишется в БД и на сайт.
"""
import logging
import sqlite3
import urllib.parse

from aiogram import F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

# ---------------------------------------------------------------- НАСТРОЙКИ
NAME = "Авто-обход"
FLAG = "🇷🇺"
BEFORE_SERVER_ID = "ru_1"          # перед этим сервером вставляется «Авто-обход»

SERVER = {
    "uuid": "bfb3e07b-b9a0-41ed-9613-83a1b64007bd",
    "host": "194.55.239.150",
    "port": 443,
    "path": "/catalog/feed/WeNxSvpliykH",
    "fp": "firefox",
    "alpn": "http/1.1",
    "vcn": "tavrmed.store",        # имя, по которому проверяется сертификат (verifyPeerCertByName)
}

_state = {"enabled": True, "db_path": None}


# ---------------------------------------------------------------- ПЕРЕКЛЮЧАТЕЛЬ В БД
def _conn():
    conn = sqlite3.connect(_state["db_path"], timeout=30.0)
    conn.execute("CREATE TABLE IF NOT EXISTS auto_bypass_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    return conn


def _load():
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


# ---------------------------------------------------------------- ССЫЛКА И ВСТАВКА
def build_link() -> str:
    c = SERVER
    q = {
        "encryption": "none", "security": "tls", "sni": c["host"], "fp": c["fp"],
        "alpn": c["alpn"], "type": "ws", "host": c["host"], "path": c["path"], "vcn": c["vcn"],
    }
    query = urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
    remark = urllib.parse.quote(f"{FLAG} {NAME}")
    return f"vless://{c['uuid']}@{c['host']}:{c['port']}?{query}#{remark}"


def _server_ip(servers, server_id):
    try:
        items = servers.all() if hasattr(servers, "all") else list(servers)
        return next((s.get("my_ip") for s in items if s.get("id") == server_id), None)
    except Exception:
        return None


def _inject(links, servers):
    """Возвращает новый список ссылок с «Авто-обходом» перед BEFORE_SERVER_ID (или в конце)."""
    link = build_link()
    uuid_marker = SERVER["uuid"]
    if any(uuid_marker in l for l in links):         # уже есть — не дублируем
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
        links.append(link)
    else:
        links.insert(pos, link)
    return links


# ---------------------------------------------------------------- ТЕКСТЫ КОМАНДЫ
def _text() -> str:
    on = is_enabled()
    return (f"🛰 <b>{NAME}</b>\n\n"
            f"Статус: {'🟢 <b>включён</b>' if on else '🔴 <b>выключен</b>'}\n"
            f"Стоит в конфиге перед «{BEFORE_SERVER_ID}» и выдаётся всем с подпиской.\n\n"
            "<i>Изменение попадёт в конфиги при следующем «Подключиться» или продлении. "
            "Чтобы обновить сразу всем активным — /update_servers.</i>")


def _kb() -> InlineKeyboardMarkup:
    on = is_enabled()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=("✅ Включён ✔" if on else "✅ Включить"), callback_data="abp:1")],
        [InlineKeyboardButton(text=("❌ Выключен ✔" if not on else "❌ Выключить"), callback_data="abp:0")],
    ])


# ---------------------------------------------------------------- ПОДКЛЮЧЕНИЕ К БОТУ
def setup(g: dict):
    """Вызывать из main() как auto_bypass_block.setup(globals())."""
    dp = g["dp"]
    admin_id = g["ADMIN_ID"]

    _state["db_path"] = g["DB_PATH"]
    _load()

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
                # чтобы renew_* по-прежнему оставлял прежний рабочий конфиг, а не затирал его одной ссылкой
                if links and is_enabled():
                    links = _inject(links, g.get("SERVERS", []))
                return links, expiry
            except Exception as e:
                logging.error(f"[AUTOBYPASS] Ошибка вставки в конфиг: {e}", exc_info=True)
                return result

        wrapped._auto_bypass_wrapped = True
        wrapped.__name__ = getattr(original, "__name__", "get_vpn_config_clean")
        g["get_vpn_config_clean"] = wrapped

    # 2) команда /autobypass (+ /autobypass on|off)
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
        await message.answer(_text(), reply_markup=_kb(), parse_mode="HTML")

    @dp.callback_query(F.data.startswith("abp:"))
    async def cb_autobypass(callback: types.CallbackQuery):
        if callback.from_user.id != admin_id:
            await callback.answer("❌ Нет прав.", show_alert=True)
            return
        if not set_enabled(callback.data.split(":")[1] == "1"):
            await callback.answer("❌ Не удалось сохранить.", show_alert=True)
            return
        await callback.answer("✅ Сохранено")
        try:
            await callback.message.edit_text(_text(), reply_markup=_kb(), parse_mode="HTML")
        except TelegramBadRequest:
            pass

    logging.info(f"[AUTOBYPASS] Модуль подключён, выдача: {'ВКЛ' if is_enabled() else 'ВЫКЛ'}")