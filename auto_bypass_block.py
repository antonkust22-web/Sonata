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
import base64
import json
import logging
import os
import sqlite3
import time
from urllib.parse import parse_qsl, unquote, urlsplit

import aiohttp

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
            "Перечитать JSON-файл без перезапуска: /autobypass reload\n"
            "Диагностика, где пропадает конфиг: /autobypass check</i>")


def _kb() -> InlineKeyboardMarkup:
    on = is_enabled()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=("✅ Включён ✔" if on else "✅ Включить"), callback_data="abp:1")],
        [InlineKeyboardButton(text=("❌ Выключен ✔" if not on else "❌ Выключить"), callback_data="abp:0")],
        [InlineKeyboardButton(text="🔄 Перечитать JSON", callback_data="abp:r")],
        [InlineKeyboardButton(text="🔍 Проверка", callback_data="abp:c")],
    ])


# ---------------------------------------------------------------- JSON-ПОДПИСКА ДЛЯ HAPP
# Happ читает JSON только целым массивом конфигов (как JSON-подписка 3x-ui), а не строкой среди ссылок.
# Поэтому бот собирает массив: каждая ссылка vless:// превращается в полный xray-конфиг,
# а ваш «Авто-обход» вставляется как есть. Массив уходит на сайт отдельным запросом (update_json).

def _decode_extra(v: str):
    """extra в ссылках бывает закодирован дважды (%257B...) — раскодируем, пока не получится JSON-объект."""
    cur = v
    for _ in range(4):
        try:
            obj = json.loads(cur)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        nxt = unquote(cur)
        if nxt == cur:
            break
        cur = nxt
    return None


def vless_to_xray(link: str):
    """Ссылка vless:// -> полный xray-конфиг (dict) или None, если формат не поддерживается."""
    try:
        sp = urlsplit(link.strip())
        if sp.scheme != "vless" or not sp.hostname or not sp.username or not sp.port:
            return None
        q = dict(parse_qsl(sp.query, keep_blank_values=True))
        remark = unquote(sp.fragment) or "Sonata VPN"
        net = (q.get("type") or "tcp").lower()
        sec = (q.get("security") or "none").lower()

        user = {"id": sp.username, "encryption": q.get("encryption") or "none"}
        if q.get("flow"):
            user["flow"] = q["flow"]

        stream = {"network": net, "security": sec}
        if sec == "reality":
            stream["realitySettings"] = {
                "show": False, "serverName": q.get("sni", ""), "fingerprint": q.get("fp") or "chrome",
                "publicKey": q.get("pbk", ""), "shortId": q.get("sid", ""), "spiderX": q.get("spx", ""),
            }
        elif sec == "tls":
            tls = {"serverName": q.get("sni", ""), "fingerprint": q.get("fp") or "chrome"}
            if q.get("alpn"):
                tls["alpn"] = [a for a in q["alpn"].split(",") if a]
            stream["tlsSettings"] = tls
        elif sec != "none":
            return None

        if net == "xhttp":
            x = {"path": q.get("path") or "/", "mode": q.get("mode") or "auto"}
            if q.get("host"):
                x["host"] = q["host"]
            if q.get("extra"):
                extra = _decode_extra(q["extra"])
                if extra:
                    x["extra"] = extra
            stream["xhttpSettings"] = x
        elif net == "ws":
            ws = {"path": q.get("path") or "/"}
            if q.get("host"):
                ws["headers"] = {"Host": q["host"]}
            stream["wsSettings"] = ws
        elif net == "tcp":
            pass
        else:
            return None            # grpc, kcp и т.п. — в ваших серверах не используются

        return {
            "remarks": remark,
            "log": {"loglevel": "warning"},
            "dns": {"servers": ["1.1.1.1", "8.8.8.8"], "queryStrategy": "UseIPv4"},
            "inbounds": [
                {"listen": "127.0.0.1", "port": 10808, "protocol": "socks", "tag": "socks",
                 "settings": {"auth": "noauth", "udp": True},
                 "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True}},
                {"listen": "127.0.0.1", "port": 10809, "protocol": "http", "tag": "http"},
            ],
            "outbounds": [
                {"tag": "proxy", "protocol": "vless",
                 "settings": {"vnext": [{"address": sp.hostname, "port": sp.port, "users": [user]}]},
                 "streamSettings": stream, "mux": {"enabled": False, "concurrency": -1}},
                {"tag": "direct", "protocol": "freedom", "settings": {"domainStrategy": "UseIPv4"}},
                {"tag": "block", "protocol": "blackhole"},
            ],
            "routing": {
                "domainStrategy": "IPIfNonMatch",
                "rules": [
                    {"type": "field", "ip": ["geoip:private"], "outboundTag": "direct"},
                    {"type": "field", "network": "udp", "port": "443", "outboundTag": "block"},
                ],
            },
        }
    except Exception as e:
        logging.error(f"[AUTOBYPASS] Не удалось превратить ссылку в конфиг: {type(e).__name__}: {e}")
        return None


def content_to_json_array(text: str):
    """Текст подписки (ссылки + JSON-строки, по одной в строке) -> JSON-массив для Happ (str) или None."""
    configs = []
    has_json = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                configs.append(json.loads(line))
                has_json = True
            except Exception as e:
                logging.error(f"[AUTOBYPASS] JSON-строка в конфиге повреждена: {e}")
                return None
        elif line.lower().startswith("vless://"):
            cfg = vless_to_xray(line)
            if cfg is None:
                logging.error("[AUTOBYPASS] Не удалось конвертировать ссылку — JSON-выдача для Happ пропущена")
                return None
            configs.append(cfg)
        else:
            return None            # неизвестная строка — не рискуем
    if not has_json or not configs:
        return None
    return json.dumps(configs, ensure_ascii=False, separators=(",", ":"))


def _decode_content(b64_or_text: str) -> str:
    """send_sub_to_website получает base64 (или голый текст) — возвращаем текст подписки."""
    c = (b64_or_text or "").strip()
    if not c:
        return ""
    if "vless://" in c or c.startswith("{"):
        return c
    try:
        return base64.b64decode(c + "=" * (-len(c) % 4)).decode("utf-8", "ignore")
    except Exception:
        return ""


async def _push_json_to_site(g: dict, token: str, text: str):
    arr = content_to_json_array(text)
    if arr is None:
        return
    url = f"{g.get('API_URL', 'https://sn-go.ru/index.php')}?update_json=1&secret={g.get('SECRET_KEY', '')}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, data={"token": str(token), "json_content": arr},
                              timeout=aiohttp.ClientTimeout(total=15)) as r:
                res = (await r.text()).strip()
        if res != "OK":
            logging.warning(f"[AUTOBYPASS] Сайт не принял JSON-выдачу для {token}: «{res[:80]}»")
    except Exception as e:
        logging.error(f"[AUTOBYPASS] Не удалось отправить JSON на сайт для {token}: {type(e).__name__}: {e}")


# ---------------------------------------------------------------- ДИАГНОСТИКА
async def _check(g: dict, user_id: int) -> str:
    """Показывает, на каком шаге пропадает «Авто-обход»: обёртки -> БД бота -> ответ сайта для Happ."""
    def ok(b):
        return "✅" if b else "❌"

    out = ["🔍 <b>Проверка «Авто-обхода»</b> (ваш аккаунт)\n"]
    w1 = bool(getattr(g.get("get_vpn_config_clean"), "_auto_bypass_wrapped", False))
    w2 = bool(getattr(g.get("send_sub_to_website"), "_auto_bypass_wrapped", False))
    out.append(f"{ok(w1)} Вставка в конфиг (get_vpn_config_clean): {'активна' if w1 else 'НЕ активна'}")
    out.append(f"{ok(w2)} JSON-выдача для Happ (send_sub_to_website): {'активна' if w2 else 'НЕ активна'}")
    out.append(f"{ok(is_enabled())} Выдача: {'включена' if is_enabled() else 'выключена'}")
    out.append(f"{ok(bool(_state['line']))} JSON-файл: {'загружен' if _state['line'] else 'не загружен'}")

    try:
        row = g["get_user_from_db"](user_id)
    except Exception as e:
        row = None
        out.append(f"❌ Не удалось прочитать БД: <code>{type(e).__name__}</code>")
    if not row:
        out.append("\n⚠️ Вас нет в БД бота — дальше проверять нечего.")
        return "\n".join(out)

    cfg = row[2] or ""
    sub_id = row[3] or ""
    in_db = bool(_state["line"]) and _state["line"] in cfg
    n_lines = len([l for l in cfg.splitlines() if l.strip()])
    out.append(f"{ok(in_db)} В БД бота: строк {n_lines}, JSON-строка {'есть' if in_db else 'ОТСУТСТВУЕТ'}")

    legacy_clean = None
    json_ok = None
    if sub_id:
        base = str(g.get("API_URL", "https://sn-go.ru/index.php")).rsplit("/", 1)[0]
        url = f"{base}/{sub_id}"
        for label, u in (("обычная подписка", url), ("JSON-подписка (?json=1)", url + "?json=1")):
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(u, headers={"User-Agent": "Happ/2.0.0"}, timeout=aiohttp.ClientTimeout(total=15)) as r:
                        raw = await r.read()
                        status, ctype = r.status, r.headers.get("Content-Type", "?").split(";")[0]
                text = raw.decode("utf-8", "ignore")
                st = text.strip()
                if st.startswith("["):
                    try:
                        arr = json.loads(st)
                        has = any(isinstance(c, dict) and (NAME in str(c.get("remarks", ""))) for c in arr)
                        out.append(f"{ok(has)} {label}: HTTP {status}, <code>{ctype}</code>, JSON-массив, конфигов: {len(arr)}, «{NAME}» {'есть' if has else 'ОТСУТСТВУЕТ'}")
                        json_ok = has
                    except Exception:
                        out.append(f"❌ {label}: HTTP {status}, пришёл повреждённый JSON")
                        json_ok = False
                else:
                    try:
                        dec = base64.b64decode(st + "=" * (-len(st) % 4)).decode("utf-8", "ignore")
                    except Exception:
                        dec = text
                    n_links = sum(1 for l in dec.splitlines() if l.strip().lower().startswith("vless://"))
                    stray = any(l.strip().startswith("{") for l in dec.splitlines())
                    if label.startswith("обычная"):
                        legacy_clean = not stray
                    out.append(f"{ok(not stray) if label.startswith('обычная') else '⚠️'} {label}: HTTP {status}, <code>{ctype}</code>, "
                               f"ссылок {n_links}, JSON-строк внутри: {'есть (index.php не обновлён?)' if stray else 'нет'}")
            except Exception as e:
                out.append(f"⚠️ {label}: сайт не ответил (<code>{type(e).__name__}</code>)")
    else:
        out.append("⚠️ У вас нет токена подписки — сайт не проверить.")

    out.append("")
    if not (w1 and w2) or not _state["line"] or not is_enabled():
        out.append("<b>Вывод:</b> модуль не работает полностью — см. красные пункты выше.")
    elif not in_db:
        out.append("<b>Вывод:</b> конфиг не дошёл до БД. Нажмите «Подключиться» или /update_servers и проверьте снова.")
    elif json_ok:
        out.append("<b>Вывод:</b> всё работает. Добавьте в Happ подписку со ссылкой вида <code>…/ваш_токен?json=1</code> "
                   "(пока на сайте режим «test»); когда убедитесь, что серверы видны, переключите режим на «on».")
    elif json_ok is False:
        out.append("<b>Вывод:</b> сайт не отдал JSON-массив. Проверьте, что новый index.php загружен, и нажмите /update_servers.")
    else:
        out.append("<b>Вывод:</b> проверить сайт не удалось.")
    out.append("\n<i>Проверка делает запросы к вашей подписке: в списке ваших устройств может появиться тестовое — его можно удалить.</i>")
    return "\n".join(out)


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
                    before = len(links)
                    links = _inject(links, g.get("SERVERS", []))
                    if len(links) > before:
                        uid = args[0] if args else kwargs.get("user_id", "?")
                        logging.info(f"[AUTOBYPASS] Вставлен в конфиг пользователя {uid} (ссылок теперь {len(links)})")
                return links, expiry
            except Exception as e:
                logging.error(f"[AUTOBYPASS] Ошибка вставки в конфиг: {e}", exc_info=True)
                return result

        wrapped._auto_bypass_wrapped = True
        wrapped.__name__ = getattr(original, "__name__", "get_vpn_config_clean")
        g["get_vpn_config_clean"] = wrapped

    # 1б) оборачиваем send_sub_to_website: после обычной отправки конфига на сайт отправляем JSON-массив для Happ
    orig_send = g.get("send_sub_to_website")
    if orig_send is None:
        logging.error("[AUTOBYPASS] send_sub_to_website не найдена — JSON-выдача для Happ НЕ работает")
    elif not getattr(orig_send, "_auto_bypass_wrapped", False):
        async def wrapped_send(*args, **kwargs):
            result = await orig_send(*args, **kwargs)
            try:
                token = args[0] if args else kwargs.get("token")
                content = args[1] if len(args) > 1 else kwargs.get("b64_content")
                expiry = args[2] if len(args) > 2 else kwargs.get("expiry")
                blocked = args[3] if len(args) > 3 else kwargs.get("is_blocked", False)
                try:
                    expired = expiry is not None and int(expiry) <= int(time.time())
                except (TypeError, ValueError):
                    expired = False
                if token and content and not blocked and not expired and is_enabled():
                    text = _decode_content(content)
                    if text:
                        await _push_json_to_site(g, token, text)
            except Exception as e:
                logging.error(f"[AUTOBYPASS] Ошибка JSON-выдачи: {e}", exc_info=True)
            return result

        wrapped_send._auto_bypass_wrapped = True
        wrapped_send.__name__ = getattr(orig_send, "__name__", "send_sub_to_website")
        g["send_sub_to_website"] = wrapped_send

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
        elif arg == "check":
            await message.answer(await _check(g, message.from_user.id), parse_mode="HTML")
            return
        await message.answer(_text(), reply_markup=_kb(), parse_mode="HTML")

    @dp.callback_query(F.data.startswith("abp:"))
    async def cb_autobypass(callback: types.CallbackQuery):
        if callback.from_user.id != admin_id:
            await callback.answer("❌ Нет прав.", show_alert=True)
            return
        action = callback.data.split(":")[1]
        if action == "c":
            await callback.answer("Проверяю…")
            await callback.message.answer(await _check(g, callback.from_user.id), parse_mode="HTML")
            return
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