"""PII redaction applied before any text is sent to an external AI provider.

Each sensitive value is replaced by a numbered placeholder such as [PHONE_1].
The same value always gets the same placeholder inside one call, so the model
can still tell that two mentions refer to the same thing.

Design choices (explain these in your report):
* Email addresses: only the part before '@' is replaced; the DOMAIN is kept,
  because a spoofed domain (bank-secure-login.example) is a key phishing signal.
* Card numbers are only redacted if they pass the Luhn checksum, which avoids
  hiding ordinary long numbers such as order IDs.
* NOT covered: personal names, postal addresses, free-text personal details.
  Regex cannot find those reliably, so redaction reduces risk but does not
  remove it. Use synthetic data with external APIs.
"""
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RedactionResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def luhn_valid(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


class _State:
    """Per-call bookkeeping: numbering and counts."""

    def __init__(self):
        self.numbers: dict[str, dict[str, int]] = {}
        self.counts: dict[str, int] = {}

    def placeholder(self, kind: str, value: str) -> str:
        seen = self.numbers.setdefault(kind, {})
        key = value.strip().lower()
        if key not in seen:
            seen[key] = len(seen) + 1
        self.counts[kind] = self.counts.get(kind, 0) + 1
        return f"[{kind}_{seen[key]}]"


_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,36}\d(?![\d-])")   # long on purpose: see card()
_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_IN = re.compile(r"(?<![\w.])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\w)")
_PHONE_INTL = re.compile(r"(?<![\w.])\+\d{1,3}[\s-]?\(?\d{1,4}\)?(?:[\s-]?\d{2,4}){2,4}(?!\w)")
_PHONE_STD = re.compile(r"(?<![\w.])0\d{2,4}[\s-]\d{6,8}(?!\w)")
_ACCOUNT = re.compile(r"(?i)\b(a/?c|acc(?:oun)?t)\.?(\s*(?:no\.?|number|num|#))?(\s*[:\-]?\s*)(\d{9,18})\b")
_CODE_AFTER = re.compile(
    r"(?i)\b(otp|pin|passcode|verification code)\b([^\n\d]{0,25}?)(\d{4,8})\b")
_CVV = re.compile(r"(?i)\b(cvv2?|cvc2?|security code)\b([^\n\d]{0,15}?)(\d{3,4})\b")
_CODE_BEFORE = re.compile(
    r"(?i)\b(\d{4,8})\b(?=\s+is\s+your\s+(?:one[- ]time\s+)?(?:password|otp|code|pin|passcode))")
_PASSWORD = re.compile(r"(?i)\b(password|passwd|pwd)(\s*[:=]\s*)(\S+)")
_SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,})\b")
_URL_SECRET = re.compile(
    r"(?i)([?&](?:token|key|api_key|apikey|password|pwd|sig|signature|auth|session|sid|access_token)=)([^&\s#]+)")


class Redactor:
    """Stateless; create one and reuse it."""

    def redact(self, text: str) -> RedactionResult:
        if not text:
            return RedactionResult(text or "", {})
        st = _State()

        def card(m):
            # The pattern may swallow neighbouring numbers ("98765 43210 4111 1111 1111 1111"),
            # so look for a Luhn-valid run of 13-19 digits made of WHOLE digit groups inside it.
            s = m.group(0)
            groups = list(re.finditer(r"\d+", s))
            for i in range(len(groups)):
                digits = ""
                for j in range(i, len(groups)):
                    digits += groups[j].group(0)
                    if len(digits) > 19:
                        break
                    if len(digits) >= 13 and luhn_valid(digits):
                        return (s[:groups[i].start()] + st.placeholder("CARD", digits)
                                + s[groups[j].end():])
            return s

        # Order matters: more specific / longer patterns first.
        text = _SECRET.sub(lambda m: st.placeholder("SECRET", m.group(0)), text)
        text = _URL_SECRET.sub(lambda m: m.group(1) + st.placeholder("URL_SECRET", m.group(2)), text)
        text = _PASSWORD.sub(lambda m: m.group(1) + m.group(2) + st.placeholder("PASSWORD", m.group(3)), text)
        text = _EMAIL.sub(lambda m: st.placeholder("EMAIL", m.group(1)) + "@" + m.group(2), text)
        text = _CARD.sub(card, text)
        text = _ACCOUNT.sub(lambda m: m.group(1) + (m.group(2) or "") + m.group(3)
                            + st.placeholder("ACCOUNT", m.group(4)), text)
        text = _CODE_AFTER.sub(lambda m: m.group(1) + m.group(2) + st.placeholder("CODE", m.group(3)), text)
        text = _CVV.sub(lambda m: m.group(1) + m.group(2) + st.placeholder("CODE", m.group(3)), text)
        text = _CODE_BEFORE.sub(lambda m: st.placeholder("CODE", m.group(1)), text)
        # Phones before Aadhaar: "+919876543210" has 12 digits and would otherwise look like an Aadhaar.
        for pattern in (_PHONE_INTL, _PHONE_IN, _PHONE_STD):
            text = pattern.sub(lambda m: st.placeholder("PHONE", re.sub(r"\D", "", m.group(0))[-10:]), text)
        text = _AADHAAR.sub(lambda m: st.placeholder("AADHAAR", re.sub(r"\D", "", m.group(0))), text)
        text = _SSN.sub(lambda m: st.placeholder("SSN", m.group(0)), text)
        text = _PAN.sub(lambda m: st.placeholder("PAN", m.group(0)), text)
        text = _IFSC.sub(lambda m: st.placeholder("IFSC", m.group(0)), text)
        return RedactionResult(text, dict(st.counts))


_DEFAULT = Redactor()


def redact_text(text: str) -> RedactionResult:
    """Convenience wrapper around a shared Redactor."""
    return _DEFAULT.redact(text)
