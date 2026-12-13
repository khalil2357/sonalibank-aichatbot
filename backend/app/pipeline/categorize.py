"""Rule-based provisional categorisation of documents (FR-COL-10); administrators can correct it."""
import re

RULES: list[tuple[str, re.Pattern]] = [
    ("atm", re.compile(r"(?<![a-z])atms?(?![a-z])|এটিএম", re.I)),
    ("branch", re.compile(r"branch|office|swift|treasury|passport_br|শাখা", re.I)),
    ("loan", re.compile(r"loan|advance|credit|cmsme|udyog|nano|ঋণ|লোন", re.I)),
    ("deposit", re.compile(r"deposit|saving|scheme|hajj|dps|fdr|term|sanchay|আমানত|সঞ্চয়|স্কিম|unclaimed", re.I)),
    ("faq", re.compile(r"\bfaq\b|frequently|প্রশ্ন", re.I)),
    ("policy", re.compile(r"polic|charges|code.?of.?conduct|aml|guideline|nis|rti|grs|integrity|নীতি", re.I)),
    ("service", re.compile(r"card|remit|sms|locker|sheba|wallet|app|i-?banking|gateway|binimoy|blaze|"
                           r"exchange|ancillary|islami|digital|offshore|service|সেবা", re.I)),
]


def guess_category(url: str, title: str = "", text: str = "") -> str:
    path = url.lower().split("sonalibank.com.bd", 1)[-1]
    for cat, rx in RULES:  # URL is the strongest signal
        if rx.search(path):
            return cat
    for cat, rx in RULES:
        if rx.search(title):
            return cat
    head = text[:1500]
    scores = {cat: len(rx.findall(head)) for cat, rx in RULES}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] >= 2 else "general"
