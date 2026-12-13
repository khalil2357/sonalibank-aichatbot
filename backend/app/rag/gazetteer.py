"""Bangladesh divisions and districts in Bangla and English (with common spelling variants).

Public administrative geography, used only to match Bangla place names in questions to English directory
records. It contains no bank data.
"""
import re

# canonical English name -> (Bangla, [English variants])
PLACES: dict[str, tuple[str, list[str]]] = {
    "Dhaka": ("ঢাকা", []), "Chattogram": ("চট্টগ্রাম", ["Chittagong", "Ctg"]), "Rajshahi": ("রাজশাহী", []),
    "Khulna": ("খুলনা", []), "Barishal": ("বরিশাল", ["Barisal"]), "Sylhet": ("সিলেট", []),
    "Rangpur": ("রংপুর", []), "Mymensingh": ("ময়মনসিংহ", []),
    "Gazipur": ("গাজীপুর", []), "Narayanganj": ("নারায়ণগঞ্জ", ["Narayangonj"]), "Narsingdi": ("নরসিংদী", []),
    "Manikganj": ("মানিকগঞ্জ", []), "Munshiganj": ("মুন্সীগঞ্জ", ["Munshigonj"]), "Tangail": ("টাঙ্গাইল", []),
    "Kishoreganj": ("কিশোরগঞ্জ", []), "Faridpur": ("ফরিদপুর", []), "Gopalganj": ("গোপালগঞ্জ", []),
    "Madaripur": ("মাদারীপুর", []), "Rajbari": ("রাজবাড়ী", []), "Shariatpur": ("শরীয়তপুর", []),
    "Cumilla": ("কুমিল্লা", ["Comilla"]), "Brahmanbaria": ("ব্রাহ্মণবাড়িয়া", []), "Chandpur": ("চাঁদপুর", []),
    "Lakshmipur": ("লক্ষ্মীপুর", ["Laxmipur"]), "Noakhali": ("নোয়াখালী", []), "Feni": ("ফেনী", []),
    "Cox's Bazar": ("কক্সবাজার", ["Coxs Bazar", "Cox"]), "Rangamati": ("রাঙ্গামাটি", []),
    "Khagrachhari": ("খাগড়াছড়ি", ["Khagrachari"]), "Bandarban": ("বান্দরবান", []),
    "Bogura": ("বগুড়া", ["Bogra"]), "Joypurhat": ("জয়পুরহাট", []), "Naogaon": ("নওগাঁ", []),
    "Natore": ("নাটোর", []), "Chapainawabganj": ("চাঁপাইনবাবগঞ্জ", ["Chapai Nawabganj", "Nawabganj"]),
    "Pabna": ("পাবনা", []), "Sirajganj": ("সিরাজগঞ্জ", []), "Bagerhat": ("বাগেরহাট", []),
    "Chuadanga": ("চুয়াডাঙ্গা", []), "Jashore": ("যশোর", ["Jessore"]), "Jhenaidah": ("ঝিনাইদহ", []),
    "Kushtia": ("কুষ্টিয়া", []), "Magura": ("মাগুরা", []), "Meherpur": ("মেহেরপুর", []), "Narail": ("নড়াইল", []),
    "Satkhira": ("সাতক্ষীরা", []), "Barguna": ("বরগুনা", []), "Bhola": ("ভোলা", []),
    "Jhalokati": ("ঝালকাঠি", ["Jhalakathi", "Jhalakati"]), "Patuakhali": ("পটুয়াখালী", []),
    "Pirojpur": ("পিরোজপুর", []), "Habiganj": ("হবিগঞ্জ", []), "Moulvibazar": ("মৌলভীবাজার", ["Maulvibazar"]),
    "Sunamganj": ("সুনামগঞ্জ", []), "Dinajpur": ("দিনাজপুর", []), "Gaibandha": ("গাইবান্ধা", []),
    "Kurigram": ("কুড়িগ্রাম", []), "Lalmonirhat": ("লালমনিরহাট", []), "Nilphamari": ("নীলফামারী", []),
    "Panchagarh": ("পঞ্চগড়", []), "Thakurgaon": ("ঠাকুরগাঁও", []), "Jamalpur": ("জামালপুর", []),
    "Netrokona": ("নেত্রকোনা", ["Netrakona"]), "Sherpur": ("শেরপুর", []),
    "Motijheel": ("মতিঝিল", []), "Gulshan": ("গুলশান", []), "Dhanmondi": ("ধানমন্ডি", []),
    "Mirpur": ("মিরপুর", []), "Uttara": ("উত্তরা", []), "Agrabad": ("আগ্রাবাদ", []), "Benapole": ("বেনাপোল", []),
}
_BN_SUFFIX = re.compile(r"(য়ের|য়|ের|েরে|তে|এর|র|ে|ের)$")


def expand_place_terms(query: str) -> list[str]:
    """Return English names (and variants) for Bangla or English place names found in the query."""
    out: list[str] = []
    q_low = query.lower()
    for en, (bn, variants) in PLACES.items():
        names = [en, *variants]
        if bn in query or any(re.search(rf"\b{re.escape(n.lower())}", q_low) for n in names):
            out.extend(names)
            continue
        for tok in re.findall(r"[ঀ-৿]+", query):  # Bangla case endings: বরগুনায়, ঢাকার, সিলেটে
            if _BN_SUFFIX.sub("", tok) == bn or tok.startswith(bn):
                out.extend(names)
                break
    return list(dict.fromkeys(out))
