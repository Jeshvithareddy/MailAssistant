"""Clean, scan and shorten an email before it is put into a prompt."""
import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser

from src.injection import InjectionScanResult, scan_for_injection

MAX_HEADER_CHARS = 300
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Real HTML tags only: "<p@x.example>" (an address in angle brackets) must NOT count as a tag.
_HTML_TAG = re.compile(
    r"</?(?:html|head|body|div|span|p|br|hr|a|b|i|u|em|strong|ul|ol|li|table|thead|tbody|tr|td|th|"
    r"h[1-6]|img|font|center|blockquote|pre|style|script|title|meta|link)(?:\s[^>]*)?/?>|<!--|<!doctype",
    re.IGNORECASE)


class _TextExtractor(HTMLParser):
    _BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol"}
    _SKIP = {"script", "style", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


def clean_text(text: str, strip_html: bool = True) -> str:
    """Strip HTML (and its scripts/styles), control characters and excess blank lines.

    strip_html=False is used for headers (sender, subject): "Name <addr@x.example>" must survive.
    """
    if not text:
        return ""
    if strip_html and _HTML_TAG.search(text):
        parser = _TextExtractor()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    else:
        text = unescape(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def truncate_text(text: str, max_chars: int) -> tuple[str, bool]:
    """Keep the first max_chars characters (data minimisation). Returns (text, was_truncated)."""
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")
    if len(text) <= max_chars:
        return text, False
    omitted = len(text) - max_chars
    return text[:max_chars].rstrip() + f"\n[... {omitted} characters omitted ...]", True


@dataclass(frozen=True)
class PreparedEmail:
    sender: str
    subject: str
    body: str
    injection: InjectionScanResult
    truncated: bool
    original_chars: int


def prepare_email(sender: str, subject: str, body: str, max_chars: int = 4000) -> PreparedEmail:
    """Clean -> scan for injection (full text) -> truncate.

    The scan runs BEFORE truncation so an attack hidden in the tail is still found,
    even though the tail is never sent to the model.
    """
    sender_c = " ".join(clean_text(sender, strip_html=False).split())[:MAX_HEADER_CHARS]
    subject_c = " ".join(clean_text(subject, strip_html=False).split())[:MAX_HEADER_CHARS]
    body_c = clean_text(body)
    scan = scan_for_injection(f"{sender_c}\n{subject_c}\n{body_c}")
    body_t, truncated = truncate_text(body_c, max_chars)
    return PreparedEmail(sender_c, subject_c, body_t, scan, truncated, len(body_c))
