"""Input screening (NFR-SEC-01/04, FR-CHAT-09): sanitising, sensitive-number masking, injection detection."""
import re
import unicodedata
from dataclasses import dataclass

from ..pipeline.injection import find_injection

MAX_LEN = 1000
_CTRL = re.compile(r"[\x00-\x08\x0B-\x1F\x7F\u202a-\u202e\u2066-\u2069]")  # incl. bidi overrides
_LONG_DIGITS = re.compile(r"(?<![\d০-৯])(?:[\d০-৯][ -]?){10,19}(?![\d০-৯])")  # account / card numbers
_SECRET_CODE = re.compile(r"(otp|pin|password|passcode|cvv|পিন|ওটিপি|পাসওয়ার্ড)\D{0,20}([\d০-৯]{3,8})", re.I)


@dataclass
class Screened:
    text: str          # what the pipeline uses (masked)
    masked: bool
    injection: str | None


def sanitise(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = _CTRL.sub("", t).replace("\r\n", "\n")
    return re.sub(r"[ \t]+", " ", t).strip()[:MAX_LEN]


def mask_sensitive(text: str) -> tuple[str, bool]:
    masked = _LONG_DIGITS.sub("[REDACTED]", text)
    masked = _SECRET_CODE.sub(lambda m: f"{m.group(1)} [REDACTED]", masked)
    return masked, masked != text


def screen(text: str) -> Screened:
    clean = sanitise(text)
    masked, was_masked = mask_sensitive(clean)
    return Screened(masked, was_masked, find_injection(clean))
