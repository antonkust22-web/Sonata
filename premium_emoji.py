"""
premium_emoji.py — премиум-эмодзи Sonata VPN (набор https://t.me/addemoji/Sonata_VPN)

Как это работает
  • При старте бот читает набор через getStickerSet и берёт id эмодзи.
  • Точные правила (TEXT_RULES / BTN_RULES) + «автозамена везде» (GENERIC): любой обычный эмодзи,
    который есть в наборе, заменяется на премиум в тексте и на кнопках.
  • НОВОЕ: РУЧНАЯ ПРИВЯЗКА. Если после правки набора какой-то эмодзи не заменяется, код менять не нужно:
        /emoji_missing            — какие эмодзи бот отправлял, но заменить не смог
        /emoji_map                — номера стикеров набора (с картинками)
        /emoji_bind ⬅️ 12         — привязать обычный эмодзи к стикеру №12
        /emoji_bind back 12       — переназначить ключ (back, qr, calendar, whitelist, connect ...)
        /emoji_unbind ⬅️          — снять привязку
    Привязки хранятся в файле (папка данных /app/data) и переживают перезапуск и редактирование набора.
  • Ошибки внутри модуля больше не ломают отправку сообщений: при сбое сообщение уходит как обычно.
  • Если Telegram отклоняет сообщение с премиум-эмодзи, оно уходит повторно с обычными. После 3 таких
    случаев модуль выключается и пишет админу.

Подключение (как раньше): import premium_emoji  и  await premium_emoji.setup(bot, dp, ADMIN_ID) в main()

Команды админа: /emoji_map /emoji_missing /emoji_bind /emoji_unbind /emoji_test /emoji_reload /emoji_off /emoji_on
"""
import html as _html
import json
import logging
import os
import re
from collections import Counter

try:
    from aiogram.client.session.middlewares.base import BaseRequestMiddleware
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.filters import Command
except ImportError:                       # для тестов вне бота
    BaseRequestMiddleware = object
    TelegramBadRequest = Exception
    Command = None

PACK_NAME = "Sonata_VPN"
ENABLED = True                            # главный рубильник
MAX_FAILS = 3                             # столько отказов Telegram — и модуль сам отключается
GENERIC = True                            # автозамена ВСЕХ эмодзи из набора везде

# Если нужно вписать id вручную: {"handshake": "5123456789012345678"}
MANUAL = {}


def _data_dir():
    for d in (os.getenv("DATA_DIR"), "/app/data", "/data"):
        if d and os.path.isdir(d) and os.access(d, os.W_OK):
            return d
    return os.getcwd()


DATA_DIR = _data_dir()
CACHE_PATH = os.path.join(DATA_DIR, "premium_emoji.json")        # кэш набора (если Telegram не ответил при старте)
BINDS_PATH = os.path.join(DATA_DIR, "premium_emoji_binds.json")  # ручные привязки

# Эмодзи, которых нет в наборе, но которые показываем уже имеющимся стикером: {обычный: ключ из SPEC}
ALIAS = {
    "🔁": "refresh", "🌐": "globe", "🔴": "expired", "🛑": "expired", "❌": "expired",
    "🖥": "whitelist", "📆": "calendar", "🗓": "calendar",
    "🔙": "back", "◀": "back", "⬅": "back", "🔳": "qr",
}

# ------------------------------------------------------------------------------------------
# 1. КЛЮЧ -> эмодзи-привязки в наборе (пробуются по порядку, берётся первая найденная)
# ------------------------------------------------------------------------------------------
SPEC = {
    "wave": ["👋"], "whitelist": ["🖥"], "book": ["📖"], "connect": ["📲"], "user": ["👤"],
    "card": ["💳"], "promo": ["🎟"], "clock": ["⏰"], "bell_off": ["🔕"], "phone": ["📱"],
    "link": ["🔗"], "sparkle": ["✨"], "back": ["⬅", "◀", "🔙"], "cart": ["🛒"], "rocket": ["🚀"],
    "check": ["✅"], "bolt": ["⚡"], "qr": ["🖼", "🔳"], "refresh": ["🔄"], "calendar": ["📅", "📆", "🗓"],
    "clip": ["📋"], "globe": ["🌍"], "expired": ["❌", "🔴", "🛑"],
    # "friends" (👥) и "handshake" (🤝) разбираются отдельно в pick_ids()
}
KEYS = set(SPEC) | {"friends", "handshake", "devices"}

# ------------------------------------------------------------------------------------------
# ВСТРОЕННЫЕ ПРИВЯЗКИ (по номеру стикера из /emoji_map). Живут в коде, поэтому не пропадают при
# перезапуске, пересборке и пропаже файла с привязками. Ключ — обычный эмодзи или ключ из SPEC.
# Команда /emoji_bind переопределяет любую из них. Если набор переставят местами — поправьте номера.
# ------------------------------------------------------------------------------------------
DEFAULT_BINDS = {
    # ключи (точные правила для текста и кнопок)
    "wave": 1, "connect": 4, "link": 12, "qr": 19, "globe": 23, "whitelist": 23,
    # «Мои устройства» и карточка устройства — стикер 22; обычный 📋 (соглашение, копирование ссылки) — книжка 03
    "devices": 22, "clip": 3, "📋": 3,
    # 01 приветствие
    "👋": 1,
    # 02 щит: статусы и защита
    "🛡": 2, "🔒": 2, "🔐": 2, "👁": 2,
    # 04 кнопка питания: «Подключиться»
    "📲": 4,
    # 12 ссылка
    "🔗": 12,
    # 17 «круг»: ожидание / активно
    "⏳": 17, "🟢": 17,
    # 13 искры: тариф и бонусы
    "⭐": 13, "🌟": 13,
    # 19 QR / устройства
    "🖼": 19, "🔳": 19,
    # 22 планшет с заметками
    "📝": 22, "📄": 22, "🗒": 22,
    # 23 планета: белые списки, сервера, сайт
    "🖥": 23, "🌍": 23, "🌐": 23, "🌎": 23, "🌏": 23,
    # 25 жёлтое рукопожатие: партнёрка, деньги
    "💼": 25, "💰": 25,
}


def _all_binds():
    """Встроенные привязки + ручные (ручные главнее)."""
    out = {(k if k in KEYS else _norm(k)): v for k, v in DEFAULT_BINDS.items()}
    out.update(BINDS)
    return out


def _norm(ch):
    return (ch or "").replace("\ufe0f", "").strip()


def pick_ids(rows):
    """rows: [(эмодзи_привязки, custom_emoji_id), ...] в порядке набора -> {ключ: id}"""
    by = {}
    for ch, cid in rows:
        by.setdefault(_norm(ch), []).append(cid)
    out = {}
    for key, chars in SPEC.items():
        for ch in chars:
            if by.get(ch):
                out[key] = by[ch][0]
                break
    handshakes = by.get("🤝", [])
    if handshakes:
        out["handshake"] = handshakes[-1]               # перерисованное рукопожатие — последнее
    if by.get("👥"):
        out["friends"] = by["👥"][0]
    elif len(handshakes) >= 2:
        out["friends"] = handshakes[0]
    out.update({k: v for k, v in MANUAL.items() if v})
    return out


# ------------------------------------------------------------------------------------------
# 2. ПРАВИЛА ЗАМЕНЫ
# ------------------------------------------------------------------------------------------
def E(ch):
    """эмодзи + необязательный селектор вариации"""
    return re.escape(ch) + "\ufe0f?"


# ТЕКСТ (только HTML-сообщения): эмодзи заменяется, если сразу за ним идут эти слова
_TEXT = [
    # главное меню / приветствие
    (E("👋") + r"(?=\s*(?:Привет, добро пожаловать|Добро пожаловать))", "wave"),
    (E("🖥") + r"(?=\s*(?:У нас доступны|Доступны))", "whitelist"),
    (E("📖") + r"(?=\s*Выберите действие)", "book"),
    # личный кабинет
    (E("👤") + r"(?=\s*Личный кабинет)", "user"),
    (r"(?<=</b> )" + E("👤") + r"(?=Пользователь\n)", "user"),
    (E("🤝") + r"(?=Партнер\n)", "handshake"),
    (E("🤝") + r"(?=\s*<b>(?:Партнерская программа|Новый реферал|Позовите друга))", "handshake"),
    (E("🔗") + r"(?=\s*Ссылка)", "link"),
    (E("👥") + r"(?=\s*Приглашено друзей)", "friends"),
    (E("✨") + r"(?=\s*Ваша подписка активна)", "sparkle"),
    (E("🔴") + r"(?=\s*Не активна)", "expired"),
    (E("📱") + r"(?=\s*(?:<b>Устройства:|<b>Управление устройствами|<b>Покупка дополнительных слотов|"
               r"<b>Все слоты|Устройство:|Доступный лимит устройств|Ваш лимит))", "phone"),
    # магазин и тарифы
    (E("💳") + r"(?=\s*<b>(?:Магазин Sonata VPN|Выбор тарифа))", "card"),
    (E("👤") + r"(?=\s*<b>Ваш ID:)", "user"),
    (E("🎟") + r"(?=\s*<b>Активация промокода)", "promo"),
    # подключение
    (E("🚀") + r"(?=\s*<b>РЕЖИМ ОТЛАДКИ)", "rocket"),
    (E("📅") + r"(?=\s*(?:Срок действия|Подписка продлена до|Новая дата окончания|<b>Действует до))", "calendar"),
    (E("✅") + r"(?=[^\n]*<b>Успешно подключен</b>)", "check"),
    (E("🖼") + r"(?=\s*<b>Ваш QR-код)", "qr"),
    (E("📋") + r"(?=\s*Информация об устройстве)", "devices"),
    # уведомления
    (E("⏰") + r"(?=\s*<b>Скидка)", "clock"),
    (E("🛑") + r"(?=\s*<b>Срок подписки истёк)", "expired"),
]
TEXT_RULES = [(re.compile(rx), key) for rx, key in _TEXT]

# КНОПКИ: (эмодзи, текст после него, ключ). Эмодзи уходит из текста, вместо него иконка.
_BTN = [
    ("📲", r"Подключиться", "connect"),
    ("👤", r"Личный кабинет|Пригласить Клиента", "user"),
    ("💳", r".+", "card"),
    ("🎟", r"Активировать промокод", "promo"),
    ("📖", r"Информация и поддержка|Инструкция", "book"),
    ("🛒", r"Купить подписку", "cart"),
    ("📱", r"Расширить лимит устройств|Докупить устройства", "phone"),
    ("📋", r"Мои устройства", "devices"),
    ("*", r"Скопировать ссылку.*", "book"),     # «*» — любой эмодзи в начале кнопки
    ("⚡", r"Импортировать.+", "bolt"),
    ("🖼", r"Получить QR-код", "qr"),
    ("🔄", r"Выбрать другое устройство|Я подписался.*", "refresh"),
    ("🔕", r"Отключить акции", "bell_off"),
    ("🤝", r"Пригласить Партнера", "handshake"),
    ("🚀", r"Годовой.+", "rocket"),
    ("⬅", r"Назад.*|Изменить ОС", "back"),
]
BTN_RULES = [(re.compile(("^[^\\w\\s]+" if ch == "*" else "^" + E(ch)) + r"\s*(" + rest + ")$"), key)
             for ch, rest, key in _BTN]

# ------------------------------------------------------------------------------------------
# 3. СОСТОЯНИЕ
# ------------------------------------------------------------------------------------------
IDS = {}          # ключ -> custom_emoji_id
ROWS = []         # [(индекс, эмодзи привязки, id)]
GEN = {}          # обычный эмодзи (без FE0F) -> custom_emoji_id
GEN_RX = None
BINDS = {}        # ручные привязки: {"⬅": 12, "qr": 7}  (номер стикера из /emoji_map)
UNMATCHED = Counter()   # эмодзи, которые бот отправлял, но заменить не смог
_TRACK = True
_fails = 0
_ADMIN = None

# Приблизительный набор эмодзи-символов (без стрелок → ← и прочей типографики)
EMOJI_RX = re.compile(
    "[\u2194-\u2199\u21a9\u21aa\u231a\u231b\u2328\u23cf\u23e9-\u23f3\u23f8-\u23fa\u24c2"
    "\u25aa\u25ab\u25b6\u25c0\u25fb-\u25fe\u2600-\u27bf\u2934\u2935\u2b05-\u2b07\u2b1b\u2b1c"
    "\u2b50\u2b55\u3030\u303d\u3297\u3299\U0001f000-\U0001f1e5\U0001f200-\U0001faff]\ufe0f?")


def build_gen(rows, ids, overrides=None):
    """rows: [(эмодзи, id)] -> (GEN, GEN_RX). overrides: {эмодзи: id} — ручные привязки, имеют приоритет."""
    by = {}
    for ch, cid in rows:
        n = _norm(ch)
        if n:
            by.setdefault(n, []).append(cid)
    gen = {ch: lst[0] for ch, lst in by.items()}
    if ids.get("handshake"):
        gen["🤝"] = ids["handshake"]
    if ids.get("friends"):
        gen["👥"] = ids["friends"]
    for ch, key in ALIAS.items():
        if ids.get(key):
            gen.setdefault(ch, ids[key])
    for ch, cid in (overrides or {}).items():
        gen[ch] = cid
    if not gen:
        return {}, None
    keys = sorted(gen, key=len, reverse=True)
    rx = "|".join("".join(re.escape(c) + "\ufe0f?" for c in k) for k in keys)
    return gen, re.compile(rx)


def _rebuild():
    """Пересчитывает IDS / GEN из ROWS и BINDS (без обращения к Telegram)."""
    global IDS, GEN, GEN_RX
    pairs = [(ch, cid) for _, ch, cid in ROWS]
    IDS = pick_ids(pairs)
    by_idx = {i: cid for i, _, cid in ROWS}
    over = {}
    for key, num in _all_binds().items():
        cid = by_idx.get(num - 1)
        if not cid:
            continue
        if key in KEYS:
            IDS[key] = cid
        else:
            over[key] = cid
    GEN, GEN_RX = build_gen(pairs, IDS, over)


def _load_binds():
    global BINDS
    try:
        with open(BINDS_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        BINDS = {(k if k in KEYS else _norm(k)): int(v) for k, v in raw.items()}
    except FileNotFoundError:
        BINDS = {}
    except Exception as e:
        logging.warning(f"[EMOJI] Не удалось прочитать привязки: {e}")
        BINDS = {}


def _save_binds():
    try:
        with open(BINDS_PATH, "w", encoding="utf-8") as f:
            json.dump(BINDS, f, ensure_ascii=False)
    except Exception as e:
        logging.error(f"[EMOJI] Не удалось сохранить привязки: {e}")


_TAG_RX = re.compile(r"(<[^>]*>)")
_PROTECT_RX = re.compile(r"^<(/?)(code|pre|tg-emoji)\b", re.I)


def _generic_text(s):
    """Заменяет все эмодзи из набора, кроме тех, что внутри <code>/<pre>/<tg-emoji> и внутри тегов."""
    if not GEN_RX:
        return s
    out, depth = [], 0
    for part in _TAG_RX.split(s):
        if not part:
            continue
        if part[0] == "<" and part[-1] == ">":
            m = _PROTECT_RX.match(part)
            if m:
                depth = max(0, depth + (-1 if m.group(1) else 1))
            out.append(part)
        elif depth:
            out.append(part)
        else:
            out.append(GEN_RX.sub(
                lambda m: (f'<tg-emoji emoji-id="{GEN[_norm(m.group(0))]}">{m.group(0)}</tg-emoji>'
                           if _norm(m.group(0)) in GEN else m.group(0)), part))
    return "".join(out)


def decorate_text(s):
    """HTML-текст: сначала точные правила, потом автозамена всего остального."""
    if not isinstance(s, str) or not IDS:
        return s
    for rx, key in TEXT_RULES:
        cid = IDS.get(key)
        if cid:
            s = rx.sub(lambda m, cid=cid: f'<tg-emoji emoji-id="{cid}">{m.group(0)}</tg-emoji>', s)
    if GENERIC:
        s = _generic_text(s)
    return s


def _plain_to_html(s):
    """Текст без parse_mode: экранируем и заменяем эмодзи. Если заменять нечего — возвращаем как есть."""
    if not isinstance(s, str) or not GEN_RX or not GEN_RX.search(s):
        return s
    return _generic_text(_html.escape(s, quote=False))


def decorate_button_text(text):
    """(новый_текст, id) или None, если у кнопки нет премиум-замены"""
    for rx, key in BTN_RULES:
        cid = IDS.get(key)
        m = rx.match(text or "")
        if cid and m:
            return m.group(1), cid
    if GENERIC and GEN_RX and text:
        m = GEN_RX.match(text)
        if m and m.start() == 0:
            cid = GEN.get(_norm(m.group(0)))
            rest = text[m.end():].strip()
            if cid and rest:
                return rest, cid
    return None


def _track(s):
    """Запоминает эмодзи, для которых в наборе нет замены (для /emoji_missing)."""
    if not _TRACK or not isinstance(s, str):
        return
    for m in EMOJI_RX.finditer(s):
        n = _norm(m.group(0))
        if n and n not in GEN:
            UNMATCHED[n] += 1


def _set(obj, attr, val):
    try:
        setattr(obj, attr, val)
    except Exception:
        object.__setattr__(obj, attr, val)


def _decorate(method, saved):
    fields = getattr(type(method), "model_fields", {}) or {}
    pm = getattr(method, "parse_mode", None)
    html_mode = pm == "HTML"
    plain_mode = (GENERIC and "parse_mode" in fields and not isinstance(pm, str)
                  and not getattr(method, "entities", None) and not getattr(method, "caption_entities", None))
    if html_mode or plain_mode:
        for attr in ("text", "caption"):
            v = getattr(method, attr, None)
            if not isinstance(v, str):
                continue
            _track(v)
            nv = decorate_text(v) if html_mode else _plain_to_html(v)
            if nv != v:
                saved[attr] = v
                _set(method, attr, nv)
        if plain_mode and saved:
            saved["parse_mode"] = pm
            _set(method, "parse_mode", "HTML")
    media = getattr(method, "media", None)
    if media is not None and hasattr(media, "model_copy"):
        mpm = getattr(media, "parse_mode", None)
        v = getattr(media, "caption", None)
        if isinstance(v, str):
            _track(v)
            if mpm == "HTML":
                nv, upd = decorate_text(v), {}
            elif GENERIC and not isinstance(mpm, str) and not getattr(media, "caption_entities", None):
                nv, upd = _plain_to_html(v), {"parse_mode": "HTML"}
            else:
                nv, upd = v, {}
            if nv != v:
                saved["media"] = media
                _set(method, "media", media.model_copy(update={"caption": nv, **upd}))
    rm = getattr(method, "reply_markup", None)
    rows = getattr(rm, "inline_keyboard", None)
    if rows:
        new_rows, changed = [], False
        for row in rows:
            new_row = []
            for b in row:
                if getattr(b, "icon_custom_emoji_id", None):
                    new_row.append(b)
                    continue
                r = decorate_button_text(b.text)
                if r:
                    changed = True
                    new_row.append(b.model_copy(update={"text": r[0], "icon_custom_emoji_id": r[1]}))
                else:
                    _track(b.text)
                    new_row.append(b)
            new_rows.append(new_row)
        if changed:
            saved["reply_markup"] = rm
            _set(method, "reply_markup", rm.model_copy(update={"inline_keyboard": new_rows}))


def restore_request(method, saved):
    for attr, val in saved.items():
        try:
            _set(method, attr, val)
        except Exception:
            pass


def decorate_request(method):
    """Подменяет text/caption/media/reply_markup. Возвращает {поле: оригинал} или {}. Никогда не бросает исключений."""
    saved = {}
    try:
        _decorate(method, saved)
    except Exception as e:
        logging.error(f"[EMOJI] Ошибка подготовки {type(method).__name__}: {e}", exc_info=True)
        restore_request(method, saved)
        return {}
    return saved


class PremiumEmojiMiddleware(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        global ENABLED, _fails
        if not (ENABLED and IDS):
            return await make_request(bot, method)
        saved = decorate_request(method)
        if not saved:
            return await make_request(bot, method)
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as first_err:
            restore_request(method, saved)
            res = await make_request(bot, method)      # без премиум-эмодзи; если и это упало — ошибка не про эмодзи
            _fails += 1
            logging.warning(f"[EMOJI] Telegram отклонил премиум-эмодзи ({_fails}/{MAX_FAILS}): {first_err}")
            if _fails >= MAX_FAILS:
                ENABLED = False
                await _notify(bot, "⚠️ Премиум-эмодзи автоматически отключены: Telegram несколько раз отклонил сообщения с ними.\n"
                                   f"Ответ: {first_err}\n\nПроверьте, что у владельца бота есть Telegram Premium "
                                   "(или у бота куплены доп. юзернеймы на Fragment). Потом: /emoji_on")
            return res


async def _notify(bot, text):
    if _ADMIN:
        try:
            await bot.send_message(_ADMIN, text)
        except Exception as e:
            logging.error(f"[EMOJI] Не удалось написать админу: {e}")


# ------------------------------------------------------------------------------------------
# 4. ЗАГРУЗКА НАБОРА И КОМАНДЫ
# ------------------------------------------------------------------------------------------
async def reload_pack(bot):
    """Читает набор, пересчитывает таблицы. Возвращает число найденных ключей."""
    global ROWS
    try:
        st = await bot.get_sticker_set(PACK_NAME)
        ROWS = [(i, s.emoji or "", s.custom_emoji_id) for i, s in enumerate(st.stickers) if s.custom_emoji_id]
        try:
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump({"rows": ROWS}, f, ensure_ascii=False)
        except Exception as e:
            logging.warning(f"[EMOJI] Кэш не записан: {e}")
    except Exception as e:
        logging.error(f"[EMOJI] Не удалось прочитать набор {PACK_NAME}: {e}")
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                ROWS = [tuple(r) for r in json.load(f).get("rows", [])]
            logging.info(f"[EMOJI] Взят кэш набора: {len(ROWS)} шт.")
        except Exception:
            ROWS = []
    _rebuild()
    logging.info(f"[EMOJI] Набор {PACK_NAME}: стикеров {len(ROWS)}, ключей {len(IDS)}, автозамена: {len(GEN)} эмодзи, привязок: {len(BINDS)}")
    return len(IDS)


def convert_html(text):
    """Для любых других модулей (в т.ч. эндпоинтов, через которые идут сообщения сайта): HTML-текст -> с премиум-эмодзи."""
    return decorate_text(text) if (ENABLED and IDS and isinstance(text, str)) else text


def convert_markup(markup):
    """Для reply_markup в виде dict (inline_keyboard): заменяет ведущий эмодзи на icon_custom_emoji_id. Возвращает новый dict."""
    if not (ENABLED and IDS) or not isinstance(markup, dict):
        return markup
    rows = []
    for row in markup.get("inline_keyboard", []):
        new_row = []
        for b in row:
            b = dict(b)
            if not b.get("icon_custom_emoji_id"):
                r = decorate_button_text(b.get("text", ""))
                if r:
                    b["text"], b["icon_custom_emoji_id"] = r
            new_row.append(b)
        rows.append(new_row)
    return {**markup, "inline_keyboard": rows}


def get_map():
    """Таблица для сайта: {"emoji": {эмодзи: id}, "keys": {ключ: id}}. Всегда актуальна после перезапуска/правки набора."""
    return {"emoji": dict(GEN), "keys": dict(IDS)}


def _is_admin(message):
    return _ADMIN is not None and message.from_user and message.from_user.id == _ADMIN


async def _cmd_map(message):
    if not _is_admin(message):
        return
    if not ROWS:
        await message.answer("Набор не прочитан. Проверьте PACK_NAME и /emoji_reload.")
        return
    used = {}
    for k, v in IDS.items():
        used.setdefault(v, []).append(k)
    lines = [f"<b>Набор {PACK_NAME}</b>: {len(ROWS)} шт. | {'✅ включено' if ENABLED else '⏸ выключено'}\n"
             "№ · стикер · привязан к ключу\n"]
    nums = {}
    for k, n in _all_binds().items():
        nums.setdefault(n - 1, []).append(k)
    for i, ch, cid in ROWS:
        tags = list(dict.fromkeys(used.get(cid, []) + nums.get(i, [])))
        lines.append(f'{i + 1:02d} <tg-emoji emoji-id="{cid}">{ch or "•"}</tg-emoji> → <b>{" ".join(tags) if tags else "— НЕ ИСПОЛЬЗУЕТСЯ"}</b>')
    if BINDS:
        lines.append("\n<b>Ручные привязки:</b> " + ", ".join(f"{k}→{v}" for k, v in BINDS.items()))
    missing = [k for k in sorted(KEYS) if k not in IDS]
    if missing:
        lines.append("\nКлючи без стикера: " + ", ".join(missing))
    lines.append("\nПривязать: <code>/emoji_bind ⬅️ 12</code> · Что не заменилось: /emoji_missing")
    await message.answer("\n".join(lines), parse_mode="HTML")


async def _cmd_missing(message):
    global _TRACK
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) > 1 and parts[1].lower() == "clear":
        UNMATCHED.clear()
        await message.answer("Список очищен. Прокликайте экраны бота и снова /emoji_missing.")
        return
    if not UNMATCHED:
        await message.answer("Пока нет незамененных эмодзи. Прокликайте экраны бота и повторите. "
                             "(Список копится с запуска бота; очистить: /emoji_missing clear)")
        return
    lines = ["<b>Не заменено (эмодзи — сколько раз отправлено):</b>\n"]
    lines += [f"{ch} — {n}" for ch, n in UNMATCHED.most_common(40)]
    lines.append("\nПривязать к стикеру: <code>/emoji_bind эмодзи номер</code>\nНомера смотрите в /emoji_map.")
    _TRACK = False                      # чтобы сам этот ответ не попал в счётчик
    try:
        await message.answer("\n".join(lines), parse_mode="HTML")
    finally:
        _TRACK = True


async def _cmd_bind(message):
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[2].isdigit():
        await message.answer("Формат: <code>/emoji_bind ⬅️ 12</code> — обычный эмодзи (или ключ, например <code>back</code>) "
                             "и номер стикера из /emoji_map.", parse_mode="HTML")
        return
    raw, num = parts[1], int(parts[2])
    key = raw.lower() if raw.lower() in KEYS else _norm(raw)
    if not key:
        await message.answer("Не вижу эмодзи.")
        return
    if not any(i == num - 1 for i, _, _ in ROWS):
        await message.answer(f"Стикера №{num} нет (всего {len(ROWS)}). Номера: /emoji_map")
        return
    BINDS[key] = num
    _save_binds()
    _rebuild()
    UNMATCHED.pop(key, None)
    await message.answer(f"✅ Привязано: <b>{key}</b> → №{num}. Работает сразу, перезапуск не нужен.", parse_mode="HTML")


async def _cmd_unbind(message):
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) != 2:
        await message.answer("Формат: <code>/emoji_unbind ⬅️</code>", parse_mode="HTML")
        return
    raw = parts[1]
    key = raw.lower() if raw.lower() in KEYS else _norm(raw)
    if BINDS.pop(key, None) is None:
        if key in _all_binds():
            await message.answer("Это встроенная привязка (в коде). Чтобы поменять — назначьте другой номер: /emoji_bind эмодзи номер.")
        else:
            await message.answer("Такой привязки нет.")
        return
    _save_binds()
    _rebuild()
    await message.answer("Привязка снята.")


async def _cmd_reload(message):
    if _is_admin(message):
        n = await reload_pack(message.bot)
        await message.answer(f"Готово: ключей {n}, привязок {len(BINDS)}. Подробности: /emoji_map")


async def _cmd_test(message):
    if not _is_admin(message):
        return
    if not IDS:
        await message.answer("Нет id эмодзи — набор не прочитан.")
        return
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    cid = IDS.get("handshake") or next(iter(IDS.values()))
    try:
        await message.bot.send_message(
            message.chat.id,
            f'Тест: <tg-emoji emoji-id="{cid}">🤝</tg-emoji> текст с премиум-эмодзи.\n'
            'Если выше обычный значок, а не анимированный, то у владельца бота нет Telegram Premium.',
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Кнопка с иконкой", callback_data="emoji_test", icon_custom_emoji_id=cid)]]))
    except Exception as e:
        await message.answer(f"❌ Telegram отклонил тест:\n{e}")


async def _cmd_off(message):
    global ENABLED
    if _is_admin(message):
        ENABLED = False
        await message.answer("⏸ Премиум-эмодзи выключены до перезапуска. Включить: /emoji_on")


async def _cmd_on(message):
    global ENABLED, _fails
    if _is_admin(message):
        ENABLED, _fails = True, 0
        await message.answer("✅ Премиум-эмодзи включены.")


async def setup(bot, dp, admin_id):
    """Вызвать один раз при старте бота (после init_db())."""
    global _ADMIN
    _ADMIN = admin_id
    bot.session.middleware(PremiumEmojiMiddleware())
    _load_binds()
    await reload_pack(bot)
    if Command is not None and dp is not None:
        for name, fn in (("emoji_map", _cmd_map), ("emoji_missing", _cmd_missing), ("emoji_bind", _cmd_bind),
                         ("emoji_unbind", _cmd_unbind), ("emoji_reload", _cmd_reload), ("emoji_test", _cmd_test),
                         ("emoji_off", _cmd_off), ("emoji_on", _cmd_on)):
            dp.message.register(fn, Command(name))