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
        import aiohttp
        payload = {"chat_id": res.chat.id, "message_id": res.id,
                   "reply_markup": json.dumps(_markup_json(markup))}
        async with aiohttp.ClientSession() as http:
            async with http.post(f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                                 data=payload, timeout=aiohttp.ClientTimeout(total=15)) as r:
                body = await r.json(content_type=None)
                if not body.get("ok") and "not modified" not in str(body.get("description", "")):
                    log.warning("button colour call failed: %s", body.get("description"))
    except Exception as e:  # never break the bot because of colours
        log.warning("button colour call error: %s", e)


def _wrap_markup(func):
    @functools.wraps(func)
    async def wrapper(self, *args, **kwargs):
        res = await func(self, *args, **kwargs)
        markup = kwargs.get("reply_markup")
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
            setattr(Client, name, _wrap_markup(getattr(Client, name)))
    log.info("ui layer installed | button colours %s",
             "native" if STYLE_SUPPORTED else "raw bot-api fallback")


install()
