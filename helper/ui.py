"""Global look-and-feel layer: small-caps text + coloured buttons.

Imported once at start-up (see bot.py). It patches pyrogram so that
  * every InlineKeyboardButton label is small caps and gets a colour
    (primary = blue, success = green, danger = red)
  * every text the bot sends / edits / answers is small caps
Media captions that belong to the user's files are NOT touched.
"""
import asyncio
import functools
import json
import re
import inspect
import logging

from pyrogram import Client
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery

from helper.smallcaps import sc, fold

log = logging.getLogger(__name__)

PRIMARY, SUCCESS, DANGER = "primary", "success", "danger"
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2190-\u21FF\uFE0F\u200D]+")


def _strip_emoji(t):
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", t)).strip() or t

_DANGER_WORDS = ("back", "close", "cancel", "delete", "remove", "off", "stop", "no", "ban", "×", "✖", "❌")
_SUCCESS_WORDS = ("source", "join", "confirm", "yes", "on", "add", "set", "save", "approve",
                  "premium", "upgrade", "claim", "request", "again", "document", "video", "audio", "✅")

_orig_init = InlineKeyboardButton.__init__
try:
    _params = inspect.signature(_orig_init).parameters
except (TypeError, ValueError):
    _params = {}
STYLE_SUPPORTED = "style" in _params

try:  # newer pyrofork exposes an enum for the style
    from pyrogram.enums import ButtonStyle as _ButtonStyle
except Exception:
    _ButtonStyle = None


def _style_value(name):
    if _ButtonStyle is not None:
        for cand in (name.upper(), name.lower(), name.capitalize()):
            if hasattr(_ButtonStyle, cand):
                return getattr(_ButtonStyle, cand)
    return name


def auto_style(label: str) -> str:
    low = fold(label or "")
    words = low.replace("«", " ").replace("🔙", " back ").replace("⬅️", " back ").split()
    if any(w in _DANGER_WORDS for w in words) or any(w in low for w in ("🔙", "⬅️", "❌", "✖", "🗑")):
        return DANGER
    if any(w in _SUCCESS_WORDS for w in words) or any(w in low for w in ("✅", "🟢", "💎", "🎁")):
        return SUCCESS
    return PRIMARY


def _button_init(self, text, *args, **kwargs):
    style = kwargs.pop("style", None)
    if isinstance(text, str):
        text = sc(_strip_emoji(text))   # no emoji on buttons, colour only
    chosen = style if isinstance(style, str) else (None if style is not None else auto_style(text))
    if STYLE_SUPPORTED:
        kwargs["style"] = style if (style is not None and not isinstance(style, str)) else _style_value(chosen or PRIMARY)
    _orig_init(self, text, *args, **kwargs)
    self._color = chosen


def _wrap_text_arg(func, pos):
    """Convert the `text` argument (positional index `pos`, counted after self)."""
    @functools.wraps(func)
    async def wrapper(self, *args, **kwargs):
        args = list(args)
        if len(args) > pos and isinstance(args[pos], str):
            args[pos] = sc(args[pos])
        elif isinstance(kwargs.get("text"), str):
            kwargs["text"] = sc(kwargs["text"])
        return await func(self, *args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# Raw Bot API fallback for button colours
# ---------------------------------------------------------------------------
# Old pyrofork builds cannot send the `style` field of inline buttons. When that
# is the case we let pyrogram send the message normally (so parsing / return
# values stay identical) and then colour the buttons with one extra
# Bot API call: editMessageReplyMarkup (the Bot API supports "style").

def _has_colours(markup):
    return isinstance(markup, InlineKeyboardMarkup) and any(
        getattr(b, "_color", None) for row in markup.inline_keyboard for b in row)


def _markup_json(markup):
    rows = []
    for row in markup.inline_keyboard:
        out = []
        for b in row:
            d = {"text": b.text}
            cd = getattr(b, "callback_data", None)
            if cd is not None:
                d["callback_data"] = cd.decode() if isinstance(cd, bytes) else str(cd)
            if getattr(b, "url", None):
                d["url"] = b.url
            if getattr(b, "_color", None):
                d["style"] = b._color
            out.append(d)
        rows.append(out)
    return {"inline_keyboard": rows}


async def _colourise(client, res, markup):
    token = getattr(client, "bot_token", None)
    if not token or res is None or not _has_colours(markup):
        return
    try:
        payload = {"chat_id": res.chat.id, "message_id": res.id,
                   "reply_markup": json.dumps(_markup_json(markup))}
        async with _session().post(f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                                   data=payload) as r:
            body = await r.json(content_type=None)
            if not body.get("ok") and "not modified" not in str(body.get("description", "")):
                log.warning("button colour call failed: %s", body.get("description"))
    except Exception as e:  # never break the bot because of colours
        log.warning("button colour call error: %s", e)


_http = None


def _session():
    """one keep-alive connection pool for every Bot API call (no handshake per edit)."""
    global _http
    import aiohttp
    if _http is None or _http.closed:
        _http = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=20),
            connector=aiohttp.TCPConnector(limit=32, keepalive_timeout=75, ttl_dns_cache=300))
    return _http


_MISSING = object()
_SIMPLE_ENT = {"MessageEntityBold": "bold", "MessageEntityItalic": "italic",
               "MessageEntityUnderline": "underline", "MessageEntityStrike": "strikethrough",
               "MessageEntityCode": "code", "MessageEntitySpoiler": "spoiler"}
_KNOWN_KW = {"reply_markup", "parse_mode", "disable_web_page_preview", "reply_to_message_id",
             "reply_parameters", "protect_content", "disable_notification", "message_thread_id",
             "link_preview_options", "caption", "text", "chat_id", "message_id", "photo"}


def _ent_json(e):
    n = type(e).__name__
    d = {"offset": e.offset, "length": e.length}
    if n in _SIMPLE_ENT:
        d["type"] = _SIMPLE_ENT[n]
    elif n == "MessageEntityPre":
        d["type"] = "pre"
        if getattr(e, "language", ""):
            d["language"] = e.language
    elif n == "MessageEntityTextUrl":
        d["type"], d["url"] = "text_link", e.url
    elif n == "MessageEntityBlockquote":
        d["type"] = "expandable_blockquote" if getattr(e, "collapsed", False) else "blockquote"
    elif n in ("MessageEntityMentionName", "InputMessageEntityMentionName"):
        uid = e.user_id
        d["type"], d["user"] = "text_mention", {"id": int(getattr(uid, "user_id", uid))}
    elif n == "MessageEntityCustomEmoji":
        d["type"], d["custom_emoji_id"] = "custom_emoji", str(e.document_id)
    else:
        return None  # urls / mentions / hashtags are auto-detected by telegram
    return d


async def _parse(client, text, kwargs):
    text = sc(text) if isinstance(text, str) else text
    # parse_mode=None (what Message.edit_* passes) means "use the client default"
    mode = kwargs.get("parse_mode")
    if not text or getattr(mode, "name", None) == "DISABLED":
        return text, []
    parsed = await client.parser.parse(text, mode)
    ents = [j for j in (_ent_json(e) for e in parsed.get("entities") or []) if j]
    return parsed["message"], ents


async def _native_call(client, name, args, kwargs):
    """Send/edit with coloured buttons in ONE Bot API call (no flicker).
    Returns the pyrogram Message, or None if this call can't be done natively."""
    if any(v is not None and v is not False and k not in _KNOWN_KW for k, v in kwargs.items()):
        return None
    kw = dict(kwargs)
    payload, method = {}, None
    if name == "send_message":
        if len(args) > 2:
            return None
        chat_id = args[0] if args else kw.get("chat_id")
        text = args[1] if len(args) > 1 else kw.get("text")
        text, ents = await _parse(client, text, kw)
        method, payload = "sendMessage", {"chat_id": chat_id, "text": text, "entities": ents}
        if kw.get("disable_web_page_preview"):
            payload["link_preview_options"] = {"is_disabled": True}
    elif name == "send_photo":
        if len(args) > 2:
            return None
        chat_id = args[0] if args else kw.get("chat_id")
        photo = args[1] if len(args) > 1 else kw.get("photo")
        if not (isinstance(photo, str) and photo.startswith("http")):
            return None
        cap, ents = await _parse(client, kw.get("caption") or "", kw)
        method = "sendPhoto"
        payload = {"chat_id": chat_id, "photo": photo, "caption": cap, "caption_entities": ents}
    elif name in ("edit_message_text", "edit_message_caption"):
        if len(args) > 3:
            return None
        chat_id = args[0] if args else kw.get("chat_id")
        message_id = args[1] if len(args) > 1 else kw.get("message_id")
        if name == "edit_message_text":
            text, ents = await _parse(client, args[2] if len(args) > 2 else kw.get("text"), kw)
            method = "editMessageText"
            payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "entities": ents}
            if kw.get("disable_web_page_preview"):
                payload["link_preview_options"] = {"is_disabled": True}
        else:
            cap, ents = await _parse(client, args[2] if len(args) > 2 else kw.get("caption"), kw)
            method = "editMessageCaption"
            payload = {"chat_id": chat_id, "message_id": message_id, "caption": cap, "caption_entities": ents}
    else:
        return None

    if name.startswith("send"):
        rp = kw.get("reply_parameters")
        if rp is not None and (getattr(rp, "quote", None) or getattr(rp, "chat_id", None)):
            return None
        reply_to = kw.get("reply_to_message_id") or getattr(rp, "message_id", None)
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to}
        if kw.get("message_thread_id"):
            payload["message_thread_id"] = kw["message_thread_id"]
        if kw.get("disable_notification"):
            payload["disable_notification"] = True
        if kw.get("protect_content"):
            payload["protect_content"] = True
    payload["reply_markup"] = _markup_json(kw["reply_markup"])

    async with _session().post(f"https://api.telegram.org/bot{client.bot_token}/{method}",
                               json=payload) as r:
        body = await r.json(content_type=None)
    if not body.get("ok"):
        log.warning("native coloured %s failed (%s) - using 2-step fallback", method, body.get("description"))
        return None
    result = body["result"]
    mid = result["message_id"] if isinstance(result, dict) else message_id
    cid = result["chat"]["id"] if isinstance(result, dict) else chat_id
    try:
        return await client.get_messages(cid, mid)
    except Exception:
        return await client.get_messages(cid, mid)


async def fast_edit(message, text, markup):
    """Edit a bot message in ONE round trip (used for live progress bars).
    Raises pyrogram.errors.FloodWait on 429 so callers can back off."""
    client = getattr(message, "_client", None)
    if client is None or STYLE_SUPPORTED or not getattr(client, "bot_token", None) or not _has_colours(markup):
        return await message.edit(text=text, reply_markup=markup)
    from pyrogram.errors import FloodWait
    body_text, ents = await _parse(client, text, {})
    payload = {"chat_id": message.chat.id, "message_id": message.id, "text": body_text,
               "entities": ents, "reply_markup": _markup_json(markup),
               "link_preview_options": {"is_disabled": True}}
    async with _session().post(f"https://api.telegram.org/bot{client.bot_token}/editMessageText",
                               json=payload) as r:
        body = await r.json(content_type=None)
    if body.get("ok"):
        return
    desc = str(body.get("description", ""))
    if "not modified" in desc:
        return
    if body.get("error_code") == 429:
        raise FloodWait(value=int((body.get("parameters") or {}).get("retry_after", 5)))
    return await message.edit(text=text, reply_markup=markup)


def _wrap_markup(func, name):
    @functools.wraps(func)
    async def wrapper(self, *args, **kwargs):
        markup = kwargs.get("reply_markup")
        if _has_colours(markup) and getattr(self, "bot_token", None):
            try:
                res = await _native_call(self, name, args, kwargs)
                if res is not None:
                    return res
            except Exception as e:
                log.warning("native coloured send error (%s) - using 2-step fallback", e)
        res = await func(self, *args, **kwargs)
        if _has_colours(markup):
            await _colourise(self, res, markup)
        return res
    return wrapper


_installed = False


def install():
    global _installed
    if _installed:
        return
    _installed = True
    InlineKeyboardButton.__init__ = _button_init
    Client.send_message = _wrap_text_arg(Client.send_message, 1)        # (chat_id, text)
    Client.edit_message_text = _wrap_text_arg(Client.edit_message_text, 2)  # (chat_id, message_id, text)
    CallbackQuery.answer = _wrap_text_arg(CallbackQuery.answer, 0)      # (text)
    if not STYLE_SUPPORTED:
        for name in ("send_message", "send_photo", "edit_message_text", "edit_message_caption"):
            setattr(Client, name, _wrap_markup(getattr(Client, name), name))
    log.info("ui layer installed | button colours %s",
             "native" if STYLE_SUPPORTED else "raw bot-api fallback")


install()
