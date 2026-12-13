"""Bilingual lexicon-based intent classifier (FR-RAG-01). Deterministic, fast, testable."""
import re

LEXICON: dict[str, list[str]] = {
    "atm": [r"\batms?\b", r"cash\s*machine", r"এটিএম", r"বুথ"],
    "branch": [r"\bbranch(es)?\b", r"swift", r"routing", r"office\s*hours?", r"opening\s*time", r"শাখা", r"ব্রাঞ্চ",
               r"অফিস"],
    "loan": [r"\bloans?\b", r"\bcredit\b", r"\badvance", r"\bemi\b", r"borrow", r"mortgage", r"cmsme", r"\bsme\b",
             r"nano", r"udyog", r"ঋণ", r"লোন", r"কিস্তি", r"ধার"],
    "deposit": [r"deposit", r"saving", r"\bdps\b", r"\bfdr?\b", r"fixed", r"scheme", r"account", r"hajj",
                r"interest\s*rate", r"profit\s*rate", r"আমানত", r"সঞ্চয়", r"ডিপিএস", r"এফডিআর", r"হিসাব", r"অ্যাকাউন্ট",
                r"একাউন্ট", r"স্কিম", r"মুনাফা", r"সুদ"],
    "service": [r"\bcard\b", r"debit", r"remit", r"internet\s*banking", r"i-?banking", r"\bapps?\b", r"mobile",
                r"e-?sheba", r"wallet", r"\bsms\b", r"locker", r"payment", r"bill", r"binimoy", r"transfer", r"swift",
                r"কার্ড", r"রেমিট্যান্স", r"রেমিটেন্স", r"প্রবাসী", r"অ্যাপ", r"লকার", r"সেবা", r"বিল", r"ইন্টারনেট"],
    "policy": [r"polic", r"charges?", r"\bfees?\b", r"\bcost\b", r"complain", r"grievance", r"rules?", r"guideline",
               r"নীতি", r"চার্জ", r"ফি", r"অভিযোগ", r"নিয়ম"],
    "faq": [r"\bfaq\b", r"how\s+(do|can)\s+i", r"কিভাবে", r"কীভাবে"],
}
GREETING = re.compile(r"^\s*(hi|hello|hey|salam|assalamu?\s*alaikum|good\s*(morning|afternoon|evening)|thanks?|thank\s*you|"
                      r"হ্যালো|হাই|আসসালামু?\s*আলাইকুম|সালাম|ধন্যবাদ|শুভ\s*(সকাল|সন্ধ্যা))[\s!.,।?]*$", re.I)
OUT_OF_SCOPE = re.compile(r"\b(weather|cricket|football|movie|song|recipe|politic|election|joke|poem|code|python|"
                          r"bitcoin|crypto)\b|আবহাওয়া|ক্রিকেট|সিনেমা|গান|রাজনীতি|নির্বাচন|কৌতুক|কবিতা", re.I)
BANK_HINT = re.compile(r"bank|sonali|ব্যাংক|সোনালী|টাকা|taka|\btk\b|bdt", re.I)
_COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in LEXICON.items()}
CATEGORY_FOR_INTENT = {"deposit": "deposit", "loan": "loan", "service": "service", "branch": "branch", "atm": "atm",
                       "faq": "faq", "policy": "policy"}


def classify(text: str) -> str:
    if GREETING.match(text):
        return "greeting"
    scores = {k: sum(len(rx.findall(text)) for rx in rxs) for k, rxs in _COMPILED.items()}
    best = max(scores, key=lambda k: scores[k])
    if scores[best] == 0:
        if OUT_OF_SCOPE.search(text) and not BANK_HINT.search(text):
            return "out_of_scope"
        return "general"
    if OUT_OF_SCOPE.search(text) and not BANK_HINT.search(text) and scores[best] < 2:
        return "out_of_scope"
    # specific beats generic when tied: atm > branch > loan > deposit > service > policy > faq
    order = ["atm", "branch", "loan", "deposit", "service", "policy", "faq"]
    top = max(scores.values())
    return next(k for k in order if scores[k] == top)
