"""
static_bypass_block.py: статичный сервер «Обход №3» (🇩🇪, gr_bridge) + динамический экран нагрузки.

Подключение в главном файле:
    import static_bypass_block                       # рядом с остальными import ...
    ...
    async def main():
        ...
        init_db()
        static_bypass_block.setup(globals())         # ПЕРВЫМ среди блоков (до premium_emoji / auto_bypass_block и т.д.)

Что делает:
  * Сервер gr_bridge отдаётся всем готовой ссылкой (STATIC_LINK), панель для него не используется.
  * Все старые функции, перебирающие SERVERS (get_vpn_config_clean, продление, отзыв, замер нагрузки и т.д.),
    этот сервер больше не видят и не трогают.
  * get_vpn_config_clean получает обёртку: после обычных ссылок дописывает статичную (если сервер оплачен в /servers).
  * Экран «Нагрузка серверов» строится из SERVERS (только оплаченные), а не из прописанного текста.
"""
import asyncio
import logging
from urllib.parse import quote

from aiogram import F, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

SERVER_ID = "gr_bridge"
COUNTRY_FLAG = "🇩🇪"
COUNTRY_NAME = "Обход №3"

# ← ссылка без #названия: название добавится автоматически (флаг + имя)
STATIC_LINK = (
    "vless://90f5a140-7367-4f02-8c16-bb66e27f9961@ru.sn-go.ru:443"
    "?encryption=none&security=tls&sni=ru.sn-go.ru&fp=firefox"
    "&type=xhttp&path=%2Fapi%2Fv1%2Fstream&mode=auto"
)


def _paid(g, srv) -> bool:
    return g["is_server_paid"](srv)


def _static_links(g) -> list:
    out = []
    for s in g["SERVERS"].all():
        link = s.get("static_link")
        if link and _paid(g, s):
            out.append(f"{link}#{quote(s['country_flag'] + s['country_name'])}")
    return out


def setup(g: dict):
    SERVERS = g["SERVERS"]

    # 1. Запись сервера: добавляем static_link (или создаём запись, если её нет)
    srv = next((s for s in SERVERS.all() if s["id"] == SERVER_ID), None)
    if srv is None:
        srv = {"id": SERVER_ID, "paid": True}
        list.append(SERVERS, srv)
    srv["static_link"] = STATIC_LINK
    srv["country_flag"] = COUNTRY_FLAG
    srv["country_name"] = COUNTRY_NAME
    srv.setdefault("my_ip", "")   # на случай, если какой-то старый код читает поле

    # 2. Обычный перебор SERVERS пропускает статичные серверы
    cls = type(SERVERS)
    if not getattr(cls, "_static_patched", False):
        def _iter(self):
            return (s for s in list.__iter__(self) if g["is_server_paid"](s) and not s.get("static_link"))
        cls.__iter__ = _iter
        cls._static_patched = True

    # 3. Обёртка get_vpn_config_clean: + статичные ссылки
    orig = g["get_vpn_config_clean"]
    if not getattr(orig, "_static_wrapped", False):
        async def get_vpn_config_clean(user_id, username=""):
            links, expiry_ms = await orig(user_id, username)
            return list(links) + _static_links(g), expiry_ms
        get_vpn_config_clean._static_wrapped = True
        g["get_vpn_config_clean"] = get_vpn_config_clean

    # 4. Новый экран нагрузки серверов
    async def server_status(callback: types.CallbackQuery):
        await callback.answer("Получаю данные от серверов...")

        servers = [s for s in SERVERS.all() if _paid(g, s)]

        async def _load(s):
            if s.get("static_link"):
                return "static"
            try:
                return await g["fetch_real_server_load"](s)
            except Exception:
                return None

        loads = await asyncio.gather(*[_load(s) for s in servers])

        def status_text(load):
            if load == "static":
                return "⚙️ Статичный узел (без замера)"
            if load is None:
                return "⚪️ Недоступен"
            if load < 40:
                return f"{load}% — 🟢 Стабильно"
            if load < 75:
                return f"{load}% — 🟡 Умеренно"
            return f"{load}% — 🔴 Загружен"

        lines = [f"{s['country_flag']} <b>{s['country_name']}:</b> {status_text(l)}"
                 for s, l in zip(servers, loads)]
        text = ("<b>📊 Актуальная нагрузка на сервера:</b>\n\n" + "\n".join(lines) +
                "\n\n<i>Данные обновляются в реальном времени. Если сервер загружен, "
                "рекомендуем переключиться на другой.</i>")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="info")]
        ])
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            try:
                await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
            except Exception:
                pass

    # заменяем старый хендлер на том же месте очереди
    obs = g["dp"].callback_query
    idx = next((i for i, h in enumerate(obs.handlers)
                if getattr(h.callback, "__name__", "") == "server_status"), None)
    obs.register(server_status, F.data == "server_status")
    new_handler = obs.handlers.pop()
    if idx is not None:
        obs.handlers.pop(idx)               # убрали старый
        obs.handlers.insert(idx, new_handler)
    else:
        obs.handlers.append(new_handler)

    logging.info("[STATIC BYPASS] Обход №3 (gr_bridge): статичная ссылка активна, экран нагрузки обновлён")