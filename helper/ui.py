"""Global look-and-feel layer: small-caps text + coloured buttons.

Imported once at start-up (see bot.py). It patches pyrogram so that
  * every InlineKeyboardButton label is small caps and gets a colour
    (primary = blue, success = green, danger = red)
  * every text the bot sends / edits / answers is small caps
Media captions that belong to the user's files are NOT touched.
"""
import functools
import re
import inspect
import logging

from pyrogram import Client
from pyrogram.types import InlineKeyboardButton, CallbackQuery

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
    else:
        log.warning("pyrofork has no button style support - upgrade it for coloured buttons")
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
    log.info("ui layer installed | button colours %s",
             "native" if STYLE_SUPPORTED else "NOT supported - upgrade pyrofork")


install()
