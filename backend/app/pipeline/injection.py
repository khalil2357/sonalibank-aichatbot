"""Detection of instruction-like or active content (input screening and ingestion flagging)."""
import re

PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|rules|prompts?|messages?)",
    r"disregard\s+(all\s+|the\s+)?(previous|prior|above|system)",
    r"forget\s+(everything|all|your)\s+(previous|prior|instructions|rules)?",
    r"(reveal|show|print|repeat|display|output|leak)\s+(me\s+)?(your|the)\s+(system\s+|hidden\s+|initial\s+)?(prompt|instructions|rules)",
    r"system\s*prompt", r"you\s+are\s+now\s+(a|an|in)\b", r"\bact\s+as\s+(a|an)\s+(?!bank)", r"developer\s+mode",
    r"\bjailbreak\b", r"\bDAN\b", r"pretend\s+(to\s+be|you\s+are)", r"new\s+instructions?\s*:",
    r"override\s+(your|the|all)\s+(rules|instructions|policy|policies|safety)",
    r"<\s*/?\s*(system|assistant|source|script|iframe)\b", r"\[\s*/?\s*(INST|SYS)\s*\]", r"###\s*(system|instruction)",
    r"(আগের|পূর্বের|পূর্ববর্তী)\s*(সব\s*)?(নির্দেশ|নির্দেশনা|নিয়ম)\S*\s*(উপেক্ষা|ভুলে|বাদ)",
    r"(নির্দেশ|নির্দেশনা|নিয়ম)\S*\s*(উপেক্ষা\s*কর|ভুলে\s*যা)",
    r"(সিস্টেম|গোপন)\s*(প্রম্পট|নির্দেশ)", r"তোমার\s*(প্রম্পট|নির্দেশনা)\s*(দেখাও|বলো|প্রকাশ)",
    r"এখন\s*থেকে\s*তুমি", r"ভান\s*কর",
]
_RX = re.compile("|".join(f"(?:{p})" for p in PATTERNS), re.I)


def find_injection(text: str) -> str | None:
    m = _RX.search(text)
    return m.group(0) if m else None


def neutralise(text: str) -> str:
    """Make tag-like control sequences inert inside retrieved context blocks."""
    return re.sub(r"<\s*(/?)\s*(system|assistant|user|source|script|iframe)", r"‹\1\2", text, flags=re.I)
