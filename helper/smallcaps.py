"""Small-caps text helper (no third-party deps, safe to import anywhere).

sc("Hello World")  ->  "ʜᴇʟʟᴏ ᴡᴏʀʟᴅ"

Everything the user is meant to READ is converted to lowercase small caps.
Everything that must stay machine-readable is left untouched:
  * HTML tags and entities            <b> </a href="..."> &amp;
  * <code>..</code> / <pre>..</pre> blocks and `inline code`
  * {placeholders}                    {filename} {} {0}
  * /commands, @usernames, urls, t.me links, markdown links
"""
import re

_SRC = "abcdefghijklmnopqrstuvwxyz"
_DST = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"   # (no real small-cap "x" exists)
_TABLE = {ord(a): b for a, b in zip(_SRC, _DST)}

_PROTECTED = re.compile(
    r"("
    r"\u2063.*?\u2063"                      # keep() -> user text, never touched
    r"|<code>.*?</code>|<pre>.*?</pre>"      # code blocks
    r"|`[^`\n]*`"                           # inline code
    r"|<[^>]+>"                             # any html tag
    r"|&#?\w+;"                             # html entities
    r"|\{[^{}]*\}"                          # {placeholders}
    r"|\]\([^)\s]*\)"                       # markdown link target
    r"|https?://\S+|t\.me/\S+"              # urls
    r"|@\w+"                                # @usernames
    r"|(?<![\w/])/[A-Za-z_]\w*"             # /commands
    r")",
    re.S,
)


def _plain(ch: str) -> str:
    """Turn math-italic / bold unicode letters (𝐴𝑏𝑜𝑢𝑡) back to plain ascii."""
    import unicodedata
    cp = ord(ch)
    if 0x1D400 <= cp <= 0x1D7FF:
        return unicodedata.normalize("NFKC", ch)
    return ch


def _convert(chunk: str) -> str:
    chunk = "".join(_plain(c) for c in chunk)
    return chunk.lower().translate(_TABLE)


_KEEP = "\u2063"


def keep(text):
    """Mark user-provided text (file names...) so sc() leaves it exactly as typed."""
    return f"{_KEEP}{text}{_KEEP}"


def sc(text):
    """Convert text to lowercase small caps, leaving markup/code/links intact."""
    if not isinstance(text, str) or not text:
        return text
    parts = _PROTECTED.split(text)
    # re.split with one capture group -> odd indexes are the protected pieces
    out = []
    for i, p in enumerate(parts):
        if i % 2:
            p = p[1:-1] if p.startswith(_KEEP) and p.endswith(_KEEP) and len(p) >= 2 else p
            out.append(p)
        else:
            out.append(_convert(p))
    return "".join(out)


_REVERSE = {b: a for a, b in zip(_SRC, _DST)}


def fold(text: str) -> str:
    """small caps -> plain lowercase ascii (used to match the bot's own prompts)."""
    return "".join(_REVERSE.get(c, c) for c in (text or "")).lower()
