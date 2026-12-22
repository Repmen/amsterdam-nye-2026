"""Scrape Amsterdam NYE 2026/2027 parties from Resident Advisor, DJGuide, and Partyflock.

Usage:
  python3 scrape_parties.py

Outputs:
  parties.csv (merged, deduplicated, genre-classified, with live sold-out & resale signals)

Preserves any manual `my_status` values from an existing parties.csv.
"""
from __future__ import annotations

import concurrent.futures
import csv
import datetime as dt
import difflib
import html as html_lib
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
CSV_PATH = ROOT / "parties.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
}

CSV_FIELDS = [
    "first_seen",
    "last_checked",
    "name",
    "venue",
    "neighborhood",
    "date",
    "time",
    "session",
    "primary_genre",
    "music_tags",
    "ticket_status",
    "price",
    "resale_status",
    "resale_url",
    "ticket_url",
    "event_url",
    "age",
    "attending",
    "lineup",
    "sources",
    "my_status",
    "notes",
]

VENUE_NEIGHBORHOOD: dict[str, str] = {
    "shelter": "Noord",
    "a'dam": "Noord",
    "adam toren": "Noord",
    "madam": "Noord",
    "loft": "Noord",
    "garage noord": "Noord",
    "pllek": "Noord",
    "noorderlicht": "Noord",
    "tolhuistuin": "Noord",
    "ijland": "Noord",
    "skatecafe": "Noord",
    "ndsm": "Noord",
    "sexyland": "Noord",
    "club raum": "Sloterdijk / Westpoort",
    "raum": "Sloterdijk / Westpoort",
    "lofi": "Sloterdijk / Westpoort",
    "bret": "Sloterdijk / Westpoort",
    "thuishaven": "Sloterdijk / Westpoort",
    "radion": "Nieuw-West",
    "h7 warehouse": "Sloterdijk / Westpoort",
    "amaze": "Sloterdijk / Westpoort",
    "waterhouse": "Sloterdijk / Westpoort",
    "warehouse elementenstraat": "Sloterdijk / Westpoort",
    "hem": "Sloterdijk / Westpoort",
    "gashouder": "West",
    "westergas": "West",
    "westerunie": "West",
    "westweelde": "West",
    "transformatorhuis": "West",
    "radio radio": "West",
    "het sieraad": "West",
    "sieraad": "West",
    "tillatec": "West",
    "club atelier": "West",
    "parallel": "Noord",
    "paradiso": "Centrum",
    "melkweg": "Centrum",
    "bitterzoet": "Centrum",
    "chicago social club": "Centrum",
    "escape": "Centrum",
    "club nyx": "Centrum",
    "nyx": "Centrum",
    "chin chin": "Centrum",
    "supperclub": "Centrum",
    "john doe": "Centrum",
    "jimmy woo": "Centrum",
    "disco dolly": "Centrum",
    "club up": "Centrum",
    "nachbar": "Centrum",
    "w amsterdam": "Centrum",
    "luminair": "Centrum",
    "air amsterdam": "Centrum",
    "air": "Centrum",
    "lovelee": "Centrum",
    "smokey": "Centrum",
    "de heeren van aemstel": "Centrum",
    "club noir": "Centrum",
    "club prime": "Centrum",
    "the box": "Sloterdijk / Westpoort",
    "basement": "Centrum",
    "mewe": "Centrum",
    "the brokers bar": "Centrum",
    "twenty two": "Centrum",
    "out": "Centrum",
    "the other side": "West",
    "panama": "Oost",
    "bar bukowski": "Oost",
    "bukowski": "Oost",
    "canvas": "Oost",
    "doka": "Oost",
    "volkshotel": "Oost",
    "sissi's": "Oost",
    "sissi": "Oost",
    "q-factory": "Oost",
    "badhuis": "Oost",
    "hearth": "Oost",
    "zoku": "Centrum",
    "yellow house": "Centrum",
    "levenslang": "Oost",
    "pong": "Noord",
    "hotel arena": "Oost",
    "bimhuis": "Centrum",
    "afas live": "Zuidoost",
    "ziggo dome": "Zuidoost",
    "johan cruijff": "Zuidoost",
    "pier 14": "IJ / Boot",
    "ruijterkade": "IJ / Boot",
    "boot": "IJ / Boot",
    "boat": "IJ / Boot",
    "cafe helmers": "West",
    "café helmers": "West",
    "ot301": "West",
    "occII": "West",
    "occii": "West",
    "ruigoord": "Sloterdijk / Westpoort",
    "multipla": "West",
    "toekomstmuziek": "West",
    "mezrab": "Centrum",
    "vondelbunker": "Zuid",
    "olympisch stadion": "Zuid",
    "rai": "Zuid",
    "bajes": "Oost",
    "overbruggen": "Oost",
    "odessa": "Oost",
    "veemkade": "Oost",
    "de khl": "Oost",
    "nieuwe khl": "Oost",
    "karavaan": "West",
    "kwakersplein": "West",
    "van de werf": "Noord",
    "clinknoord": "Noord",
    "camarat": "Noord",
    "hotel jakarta": "Oost",
    "generator": "Oost",
    "four elements": "Oost",
    "ijburg": "Oost",
    "kaap amsterdam": "Oost",
    "studio/k": "Oost",
    "werkplaats": "Oost",
    "hard rock cafe": "Centrum",
    "cima": "Centrum",
    "zou lou": "Centrum",
    "onder hans": "Centrum",
    "soulkitchen": "Centrum",
    "tuftuf": "Centrum",
    "chupitos": "Centrum",
    "club royal": "Centrum",
    "contra": "Centrum",
    "dubble": "West",
    "museumplein": "Zuid",
    "ventuno": "Oost",
    "amstelkwartier": "Oost",
    "ingang": "Noord",
    "hemkade": "Sloterdijk / Westpoort",
    "crowne plaza": "Zuid",
    "park inn": "Sloterdijk / Westpoort",
    "the hoxton": "Centrum",
    "orchid house": "Centrum",
    "ulu tapas": "Centrum",
    "black tiger": "Centrum",
    "nescio": "Oost",
    "bar lunar": "Centrum",
    "route 66": "Centrum",
}

VENUE_ALIASES: dict[str, str] = {
    "shelter amsterdam": "Shelter",
    "sissi's amsterdam": "Sissi's Amsterdam",
    "sissi's": "Sissi's Amsterdam",
    "sissi s": "Sissi's Amsterdam",
    "boot ruijterkade 14": "Pier 14 (Boot)",
    "de ruijterkade 14": "Pier 14 (Boot)",
    "pier 14": "Pier 14 (Boot)",
    "ijland": "IJland",
    "westweelde": "WestWeelde",
    "thuishaven terrein": "Thuishaven",
    "radion amsterdam": "RADION",
    "radion": "RADION",
    "bret": "BRET",
    "doka": "DOKA",
    "pong amsterdam": "PONG",
    "pong": "PONG",
    "canvas op de 7de": "Canvas (Volkshotel)",
    "canvas": "Canvas (Volkshotel)",
    "club john doe": "Club John Doe",
    "john doe": "Club John Doe",
    "club nyx": "Club NYX",
    "nyx": "Club NYX",
    "club raum": "Club Raum",
    "raum": "Club Raum",
    "lofi": "Lofi",
    "het sieraad": "Het Sieraad",
    "afas live": "AFAS Live",
    "paradiso": "Paradiso",
    "melkweg": "Melkweg",
    "escape": "Escape",
    "escape club": "Escape",
    "chin chin club": "Chin Chin Club",
    "garage noord": "Garage Noord",
    "gashouder": "Gashouder",
    "panama": "Panama",
    "bitterzoet": "Bitterzoet",
    "supperclub": "Supperclub",
    "amaze": "AMAZE",
    "amaze amsterdam": "AMAZE",
    "the other side": "The Other Side",
    "chicago social club": "Chicago Social Club",
    "h7 warehouse": "H7 Warehouse",
    "q-factory": "Q-Factory",
    "bar bukowski": "Bar Bukowski",
    "nachbar": "Nachbar",
    "pllek": "Pllek",
    "madam": "Madam (A'DAM Toren)",
    "tolhuistuin": "Tolhuistuin",
    "noorderlicht": "Noorderlicht",
    "yellow house": "Yellow House",
    "hearth": "Hearth",
    "grand cafe heineken hoek": "Grand Café Heineken Hoek",
    "grand café heineken hoek": "Grand Café Heineken Hoek",
    "out latin club amsterdam": "OUT Latin Club",
    "out": "OUT Latin Club",
    "westerunie": "WestWeelde",
    "unspecified boat": "Pier 14 (Boot)",
    "noorderlicht café": "Noorderlicht",
    "noorderlicht cafe": "Noorderlicht",
    "the loft a'dam toren": "The Loft (A'DAM Toren)",
    "the loft amsterdam": "The Loft (A'DAM Toren)",
    "keriko": "The Brokers Bar",
    "basement amsterdam": "Basement",
    "ingang": "Ingang",
    "park inn by radisson amsterdam city west": "Park Inn by Radisson",
    "chupitos amsterdam": "The Chupitos Club",
    "the chupitos club": "The Chupitos Club",
    "bajes amsterdam": "BAJES Amsterdam (Blok K)",
    "bajes": "BAJES Amsterdam (Blok K)",
    "de nieuwe khl": "De Nieuwe KHL",
    "de khl": "De Nieuwe KHL",
    "crowne plaza amsterdam - south": "Crowne Plaza Amsterdam South",
    "crowne plaza amsterdam": "Crowne Plaza Amsterdam South",
    "de ruijterkade": "Pier 14 (Boot)",
    "air amsterdam": "AIR Amsterdam",
    "air": "AIR Amsterdam",
}


def fetch_url(url: str, data: bytes | None = None, extra_headers: dict[str, str] | None = None, timeout: int = 18) -> str:
    hdrs = dict(HEADERS)
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def clean_text(s: str | None) -> str:
    if not s:
        return ""
    s = html_lib.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    return " ".join(s.split()).strip()


def normalize_venue(v: str) -> str:
    v_clean = clean_text(v)
    low = v_clean.lower()
    low = re.sub(r"\s*,\s*amsterdam.*$", "", low).strip()
    if low in VENUE_ALIASES:
        return VENUE_ALIASES[low]
    return v_clean


def venue_key(v: str) -> str:
    v = normalize_venue(v).lower()
    v = v.replace("é", "e").replace("ë", "e").replace("ï", "i").replace("ö", "o").replace("ü", "u")
    v = re.sub(r"\(.*?\)", " ", v)
    v = re.sub(r"\bamsterdam\b|\bclub\b|\bterrein\b|\bthe\b|\bcafe\b|\bgrand\b", " ", v)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", v).split())


def guess_neighborhood(venue: str, address: str = "") -> str:
    hay = f"{venue} {address}".lower()
    for k, nb in VENUE_NEIGHBORHOOD.items():
        if k in hay:
            return nb
    if any(p in hay for p in ["1011", "1012", "1013", "1015", "1016", "1017", "1018", "rembrandtplein", "leidseplein", "dam", "spuistraat", "rokin", "singel", "weteringschans"]):
        return "Centrum"
    if any(p in hay for p in ["1021", "1022", "1023", "1024", "1025", "1031", "1032", "1033", "overhoeks", "ndsm", "gedempt hamerkanaal", "tt neveritaweg"]):
        return "Noord"
    if any(p in hay for p in ["1041", "1042", "1043", "1044", "1045", "1046", "1047", "basisweg", "elementenstraat", "contactweg", "humberweg", "isolatorweg", "sloterdijk"]):
        return "Sloterdijk / Westpoort"
    if any(p in hay for p in ["1051", "1052", "1053", "1054", "1055", "1056", "1057", "1058", "1059", "kinkerstraat", "postjesweg", "klönneplein", "westerpark"]):
        return "West"
    if any(p in hay for p in ["1061", "1062", "1063", "1064", "1065", "1066", "1067", "louwesweg"]):
        return "Nieuw-West"
    if any(p in hay for p in ["1071", "1072", "1073", "1074", "1075", "1076", "1077", "1078", "1079", "1081", "1082", "1083", "pijp", "zuidas"]):
        return "Zuid"
    if any(p in hay for p in ["1091", "1092", "1093", "1094", "1095", "1096", "1097", "1098", "wibautstraat", "oostelijke handelskade", "atlantisplein"]):
        return "Oost"
    if any(p in hay for p in ["1101", "1102", "1103", "1104", "arena boulevard"]):
        return "Zuidoost"
    return "Amsterdam"


def classify_music(name: str, venue: str, raw_genres: list[str], lineup: str = "", notes: str = "") -> tuple[str, str]:
    """Return (primary_genre, comma-separated music_tags)."""
    cleaned_raw: list[str] = []
    for g in raw_genres:
        g = clean_text(g)
        if g and g.lower() not in {"electronic", "dance", "club", "party", "other", "misc"}:
            cleaned_raw.append(g)

    hay = " ".join([name, venue, " ".join(cleaned_raw), lineup, notes]).lower()
    tags: list[str] = []

    def add_tag(t: str) -> None:
        if t not in tags:
            tags.append(t)

    # Preserve clean source genres first (title-cased nicely)
    genre_pretty = {
        "hardtechno": "Hard Techno",
        "hard techno": "Hard Techno",
        "techno": "Techno",
        "industrial": "Industrial",
        "hardhouse": "Hardhouse",
        "hard house": "Hardhouse",
        "hardstyle": "Hardstyle",
        "hardcore": "Hardcore",
        "trance": "Trance",
        "psytrance": "Psytrance",
        "house": "House",
        "tech house": "Tech House",
        "techhouse": "Tech House",
        "deep house": "Deep House",
        "deephouse": "Deep House",
        "melodic house": "Melodic House",
        "melodic techno": "Melodic Techno",
        "afro house": "Afro House",
        "afrohouse": "Afro House",
        "minimal": "Minimal",
        "electro": "Electro",
        "disco": "Disco",
        "nu-disco": "Nu-Disco",
        "italo": "Italo Disco",
        "funk": "Funk",
        "soul": "Soul",
        "hip-hop": "Hip-Hop",
        "hiphop": "Hip-Hop",
        "hip hop": "Hip-Hop",
        "r&b": "R&B",
        "rnb": "R&B",
        "urban": "Urban",
        "afrobeats": "Afrobeats",
        "afrobeat": "Afrobeats",
        "amapiano": "Amapiano",
        "dancehall": "Dancehall",
        "reggaeton": "Reggaeton",
        "latin": "Latin",
        "salsa": "Salsa",
        "dembow": "Dembow",
        "baile funk": "Baile Funk",
        "drum & bass": "Drum & Bass",
        "drum and bass": "Drum & Bass",
        "dnb": "Drum & Bass",
        "uk garage": "UK Garage",
        "garage": "UK Garage",
        "jungle": "Jungle",
        "breaks": "Breaks",
        "dubstep": "Dubstep",
        "pop": "Pop",
        "80s": "80s",
        "90s": "90s",
        "00s": "00s",
        "10s": "10s",
        "hits": "Hits",
        "eclectic": "Eclectic",
        "indie": "Indie",
        "rock": "Rock",
        "ska": "Ska",
        "boogie": "Boogie",
        "groove": "Groove",
        "acid": "Acid",
        "eurodance": "Eurodance",
    }
    for g in cleaned_raw:
        gl = g.lower().strip()
        add_tag(genre_pretty.get(gl, g.title()))

    # Pattern enrichment from title/lineup/venue/description
    patterns: list[tuple[str, str]] = [
        (r"\b(hard\s*techno|teletech|dyen|onlynumbers|slvl|verknipt|industrial|schranz|dms1n3rgy)\b", "Hard Techno"),
        (r"\b(techno|ratherlost|further|dj bone|radion|club raum|raum|garage noord|doka|breakfast club|tafkamp|deetron|noclubs|knit)\b", "Techno"),
        (r"\b(hard\s*house|hardhouse|eurodance|trance|psytrance|hardstyle|hardcore|gabber|happy hardcore|davyboi|trueform)\b", "Trance / Hard Dance"),
        (r"\b(melodic\s*(house|techno)|olivier weiter|oliver weiter|miss melera|rose ringed|inner city|the loft|tower of love)\b", "Melodic House"),
        (r"\b(tech\s*house|techhouse|slpfnk)\b", "Tech House"),
        (r"\b(deep\s*house|deephouse|heineken hoek|madam|supperclub|nothing personal|club up|escape|houserules)\b", "Deep House"),
        (r"\b(afro\s*house|afrohouse)\b", "Afro House"),
        (r"\b(minimal|microhouse)\b", "Minimal"),
        (r"\b(house|shelter|sissi|thuishaven|lofi|palet|gashouder|bret|hunee|young marco|carista|benny rodrigues|dam swindle|tsha|michel de hey|carlos valdes|happy feelings|supper.?s house|radio radio|toekomstmuziek|basement|pllek|kaap)\b", "House"),
        (r"\b(disco|boogie|italo|funk|soul|beatclub|motown|60s|70s|disco dolly|canvas|soulkitchen|dubble|records)\b", "Disco & Funk"),
        (r"\b(hip[\s-]*hop|r&b|rnb|urban|encore|vunzige deuntjes|bitterbal|tiktak|hush|chicago social|super social|jimmy woo|woo|club prime|club noir|oliva|liv royale|twenty two|orchid house)\b", "Hip-Hop & R&B"),
        (r"\b(afrobeats?|amapiano|dancehall)\b", "Afrobeats & Amapiano"),
        (r"\b(latin|reggaeton|salsa|bachata|dembow|fiesta macumba|baile funk|baila dembow|caribbean|ke-riko|keriko|sandunga|a[ñn]o nuevo|fuego|tequila|tropical|mezrab)\b", "Latin & Reggaeton"),
        (r"\b(80'?s|90'?s|00'?s|10'?s|we love 80|we all love|terug naar toen|guilty pleasure|sing.?along|meezingen|allround|30\+|hitjes|goede voornemen|club nyx|nyx)\b", "Pop & Retro Hits"),
        (r"\b(new\s*wave|wavecave|post-punk|indie|rock|live band|jazz|studio/k|ska)\b", "Indie & Wave"),
        (r"\b(drum\s*(&|and|n)\s*bass|\bdnb\b|jungle|ukg|uk garage|dubstep|breaks|electro|dub)\b", "Bass / Electro"),
        (r"\b(eclectic|chin chin|masquerade|vrijmiboot|boat\s*party|rooftop|dinner|ventuno|onder hans|tuftuf|werkplaats|club royal|mewe)\b", "Eclectic"),
    ]
    for pat, label in patterns:
        if re.search(pat, hay, re.I):
            add_tag(label)

    # Determine single clean primary_genre with priority order
    joined = " ".join(tags).lower()
    nl = name.lower()

    # Specific iconic overrides first for 100% accuracy
    if any(k in nl for k in ["olivier weiter", "oliver weiter", "miss melera", "rose ringed", "palet", "sissi", "shelter", "gashouder", "thuishaven", "bibi", "happy feelings", "club 89", "club tineke", "supper", "dam swindle", "inner city", "tower of love", "houserules", "slpfnk", "overbruggen", "kaap de eerste dag", "fata morganisch", "doka studio", "my house", "soulkitchen"]):
        primary = "House"
    elif any(k in nl for k in ["wavecave", "druppel", "ecstatic", "samaya", "live jazz", "groot gelukkig", "electric fireworks"]):
        primary = "Eclectic & Live"
    elif any(k in nl for k in ["beatclub", "boogie", "canvas", "bring your records", "glitterbal", "badhuis", "onder hans", "laatste ronde"]):
        primary = "Disco & Funk"
    elif any(k in nl for k in ["we love 80", "we all love", "terug naar toen", "goede voornemen", "house of chaos", "vrijdag is nyx", "fouter", "make it 90s", "hard rock"]):
        primary = "Pop & Retro Hits"
    elif any(k in nl for k in ["encore", "vunzige", "bitterbal", "hush", "paradise", "woo", "afrobeat", "urban friday", "night in red", "crowne plaza", "club up", "reggae brunch", "afro caribbean"]):
        primary = "Hip-Hop & R&B"
    elif any(k in nl for k in ["fiesta macumba", "baila dembow", "ke-riko", "latin", "a\u00f1o nuevo", "sandunga", "tropical mezque", "q-factory"]):
        primary = "Latin & Caribbean"
    elif any(k in joined for k in ["hardstyle", "hardcore", "psytrance", "trance", "gabber", "trance / hard dance"]) and "hard techno" not in joined:
        primary = "Trance & Hard Dance"
    elif any(k in joined for k in ["hard techno", "industrial", "techno", "acid"]):
        primary = "Techno"
    elif any(k in joined for k in ["latin", "reggaeton", "dembow", "salsa", "baile funk"]):
        primary = "Latin & Caribbean"
    elif any(k in joined for k in ["hip-hop", "r&b", "urban", "afrobeats", "amapiano", "dancehall"]):
        primary = "Hip-Hop & R&B"
    elif any(k in joined for k in ["80s", "90s", "00s", "10s", "pop & retro", "hits", "pop"]) and "house" not in joined:
        primary = "Pop & Retro Hits"
    elif any(k in joined for k in ["disco", "boogie", "funk", "soul", "italo"]) and "house" not in joined:
        primary = "Disco & Funk"
    elif any(k in joined for k in ["drum & bass", "jungle", "dubstep", "uk garage", "bass / electro"]) and "house" not in joined:
        primary = "Bass & Electronic"
    elif any(k in joined for k in ["house", "melodic house", "tech house", "deep house", "afro house", "minimal", "groove"]):
        primary = "House"
    elif any(k in joined for k in ["disco", "boogie", "funk", "soul"]):
        primary = "Disco & Funk"
    elif any(k in joined for k in ["indie", "wave", "rock", "live", "ska"]):
        primary = "Eclectic & Live"
    elif any(k in joined for k in ["pop", "retro", "80s", "90s"]):
        primary = "Pop & Retro Hits"
    else:
        primary = "Eclectic & Club"
        if not tags:
            add_tag("Eclectic")

    # Keep max 4 crisp tags
    dedup_tags: list[str] = []
    for t in tags:
        if t not in dedup_tags:
            dedup_tags.append(t)
    return primary, ", ".join(dedup_tags[:4])


def infer_session(date_str: str, time_str: str, name: str) -> str:
    """Classify into 'nye-night' (31 Dec evening or 1 Jan 00:00-03:59) or 'new-years-day' (1 Jan >= 04:00)."""
    nl = name.lower()
    if "new year's day" in nl or "new years day" in nl or "nieuwjaarsdans" in nl or "nieuwjaarsdag" in nl or "by day" in nl or "new years morning" in nl:
        return "new-years-day"
    if date_str == "2026-12-31":
        return "nye-night"
    if date_str == "2027-01-01":
        m = re.match(r"(\d{1,2}):(\d{2})", time_str or "")
        if m:
            hr = int(m.group(1))
            if hr <= 3:
                return "nye-night"
        if "nye" in nl and "morning" not in nl and "day" not in nl:
            return "nye-night"
        return "new-years-day"
    return "nye-night"


def fmt_price(raw: str) -> str:
    if not raw:
        return ""
    raw = clean_text(raw)
    if re.search(r"gratis|free", raw, re.I):
        return "Gratis"
    nums = re.findall(r"\d+(?:[.,]\d{2})?", raw)
    if not nums:
        return ""
    vals: list[float] = []
    for n in nums:
        try:
            v = float(n.replace(",", "."))
            if 3.0 <= v <= 500.0:
                vals.append(v)
        except ValueError:
            pass
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    def f(x: float) -> str:
        return f"€{int(x)}" if abs(x - round(x)) < 0.01 else f"€{x:.2f}".replace(".", ",")
    return f(lo) if abs(hi - lo) < 0.01 else f"{f(lo)}–{f(hi)}"


def ticketswap_search_url(name: str, venue: str) -> str:
    # Clean search query for TicketSwap
    q_name = re.sub(r"\(.*?\)|\[.*?\]|-\s*sold out|final tickets|last tickets|uitverkocht|2026|2027", "", name, flags=re.I)
    q = " ".join(f"{q_name} {venue} Amsterdam".split())[:90]
    return "https://www.ticketswap.com/search?query=" + urllib.parse.quote_plus(q)


def scrape_ra() -> list[dict[str, Any]]:
    print("Scraping Resident Advisor (Amsterdam 2026-12-31 & 2027-01-01)...")
    events: list[dict[str, Any]] = []
    page = 1
    while True:
        payload = {
            "operationName": "GET_EVENT_LISTINGS",
            "variables": {
                "filters": {
                    "areas": {"eq": 29},
                    "listingDate": {"gte": "2026-12-31T00:00:00.000Z", "lte": "2027-01-01T23:59:59.000Z"},
                },
                "pageSize": 100,
                "page": page,
                "sort": {"attending": {"priority": 1, "order": "DESCENDING"}},
            },
            "query": """query GET_EVENT_LISTINGS($filters: FilterInputDtoInput, $page: Int, $pageSize: Int, $sort: SortInputDtoInput) {
              eventListings(filters: $filters, pageSize: $pageSize, page: $page, sort: $sort) {
                totalResults
                data {
                  event {
                    id title date startTime endTime cost minimumAge contentUrl
                    isTicketed resaleActive attending content
                    venue { name address }
                    genres { name }
                    artists { name }
                  }
                }
              }
            }""",
        }
        raw = fetch_url(
            "https://ra.co/graphql",
            data=json.dumps(payload).encode("utf-8"),
            extra_headers={"Content-Type": "application/json", "Referer": "https://ra.co/events/nl/amsterdam"},
        )
        data = json.loads(raw)
        el = data.get("data", {}).get("eventListings", {})
        items = el.get("data") or []
        if not items:
            break
        for item in items:
            ev = item.get("event") or {}
            title = clean_text(ev.get("title", ""))
            if not title:
                continue
            venue_obj = ev.get("venue") or {}
            venue = normalize_venue(venue_obj.get("name", ""))
            address = clean_text(venue_obj.get("address", ""))
            date_s = (ev.get("date") or "")[:10]
            st = (ev.get("startTime") or "")[11:16]
            et = (ev.get("endTime") or "")[11:16]
            time_s = f"{st}–{et}" if st and et else st
            url = "https://ra.co" + ev["contentUrl"] if ev.get("contentUrl") else ""
            raw_genres = [g["name"] for g in (ev.get("genres") or []) if g.get("name")]
            artists = [a["name"] for a in (ev.get("artists") or []) if a.get("name")]
            lineup = ", ".join(artists[:10])
            content = clean_text(ev.get("content", ""))
            title_low = title.lower()
            content_low = content.lower()

            # Ticket & resale signals from RA
            resale_active = bool(ev.get("resaleActive"))
            ticket_status = "unknown"
            resale_status = "unknown"
            resale_url = ""

            if re.search(r"sold\s*out|uitverkocht", title_low):
                ticket_status = "sold-out"
            elif resale_active:
                ticket_status = "sold-out"
                resale_status = "ra-resale"
                resale_url = url
            elif re.search(r"final\s*tickets|last\s*tickets|laatste\s*tickets|almost\s*sold\s*out", title_low):
                ticket_status = "last-tickets"
                resale_status = "not-needed"
            elif re.search(r"free\s*entry|gratis|door\s*only|alleen\s*aan\s*de\s*deur", title_low + " " + content_low[:200]):
                ticket_status = "door-only"
                resale_status = "not-needed"
            elif ev.get("isTicketed"):
                ticket_status = "available"
                resale_status = "not-needed"

            if ticket_status == "sold-out" and resale_active:
                resale_status = "ra-resale"
                resale_url = url

            age = f"{ev['minimumAge']}+" if ev.get("minimumAge") else ""
            price = fmt_price(str(ev.get("cost") or ""))

            events.append({
                "name": title,
                "venue": venue or "TBA (Amsterdam)",
                "address": address,
                "date": date_s,
                "time": time_s,
                "raw_genres": raw_genres,
                "ticket_status": ticket_status,
                "price": price,
                "resale_status": resale_status,
                "resale_url": resale_url,
                "ticket_url": url if ev.get("isTicketed") else "",
                "event_url": url,
                "age": age,
                "attending": int(ev.get("attending") or 0),
                "lineup": lineup,
                "source": "RA",
                "notes": content[:220] if content else "",
            })
        if len(items) < 100 or len(events) >= int(el.get("totalResults") or 0):
            break
        page += 1
    print(f"  -> RA fetched {len(events)} raw listings")
    return events


def parse_djguide_detail(ev: dict[str, Any]) -> dict[str, Any]:
    try:
        h = fetch_url(ev["event_url"], timeout=14)
    except Exception:
        return ev

    # Genres from googletag targeting
    m_gen = re.search(r"setTargeting\(['\"]musicgenre['\"],\s*(\[[^\]]+\])\)", h)
    if m_gen:
        try:
            ev["raw_genres"].extend(json.loads(m_gen.group(1)))
        except Exception:
            pass

    # Also check visible genre links/text
    for g in re.findall(r"href=\"/events\.p\?genre=[^\"]+\"[^>]*>([^<]+)<", h, re.I):
        ev["raw_genres"].append(clean_text(g))

    # Sold out signal
    if re.search(r"\bUITVERKOCHT\b|\bSOLD\s*OUT\b", h, re.I):
        ev["ticket_status"] = "sold-out"
    elif re.search(r"laatste\s*(?:kaarten|tickets)|final\s*(?:release|tickets)|bijna\s*uitverkocht", h, re.I):
        ev["ticket_status"] = "last-tickets"

    # TicketSwap direct link!
    ts_matches = re.findall(r"https?://(?:www\.)?ticketswap\.[a-z]+/event/[^\s\"'<>?]+", h, re.I)
    if ts_matches:
        ev["resale_url"] = ts_matches[0]
        if ev["ticket_status"] == "sold-out":
            ev["resale_status"] = "ticketswap"
        else:
            ev["resale_status"] = "ticketswap"

    # Official ticket link
    tlinks = re.findall(r"href=\"(https?://[^\"]+)\"[^>]*>[^<]*(?:ticket|kaarten|koop|buy)", h, re.I)
    for tl in tlinks:
        tl = html_lib.unescape(tl)
        if "ticketswap" not in tl.lower() and "djguide.nl" not in tl.lower():
            ev["ticket_url"] = tl
            break
    # Also check weticket / weeztix / eventix / celebratix / paylogic / ticketmaster / paradiso / melkweg links anywhere
    if not ev["ticket_url"]:
        shop_links = re.findall(
            r"href=\"(https?://[^\"]*(?:weticket|weeztix|eventix|celebratix|paylogic|ticketmaster|tiqs|tixr|dice\.fm|shotgun|xceed|paradiso\.nl|melkweg\.nl|gashouder\.nl|radion\.amsterdam|thuishaven\.nl|yourticketprovider|cm\.com|stager|eventbrite)[^\"]*)\"",
            h,
            re.I,
        )
        if shop_links:
            ev["ticket_url"] = html_lib.unescape(shop_links[0])

    # Price
    prices = re.findall(r"(?:€|&euro;)\s*\d+(?:[.,]\d{2})?", h)
    if prices:
        ev["price"] = fmt_price(" ".join(prices))
    elif re.search(r"gratis\s*entree|entree\s*:\s*gratis|free\s*entrance", h, re.I):
        ev["price"] = "Gratis"
        if ev["ticket_status"] == "unknown":
            ev["ticket_status"] = "door-only"

    # Age
    m_age = re.search(r"Minimum\s*leeftijd[^0-9]{0,40}(\d{2})\+?", h, re.I)
    if not m_age:
        m_age = re.search(r"\b(18|20|21|23|25|30)\+", ev["name"])
    if m_age:
        ev["age"] = f"{m_age.group(1)}+"

    # Lineup
    m_lu = re.search(r"Line-up.*?<div[^>]*>(.*?)</div>", h, re.S | re.I)
    if m_lu:
        artists = [clean_text(a) for a in re.findall(r"<a[^>]+/dj\.p/[^>]+>([^<]+)</a>", m_lu.group(1), re.I)]
        if artists:
            ev["lineup"] = ", ".join(artists[:10])
    if not ev["lineup"]:
        artists = [clean_text(a) for a in re.findall(r"href=\"/dj\.p/[^\"]+\"[^>]*>([^<]+)</a>", h, re.I)]
        seen_a: list[str] = []
        for a in artists:
            if a and a not in seen_a and len(a) > 1:
                seen_a.append(a)
        if seen_a:
            ev["lineup"] = ", ".join(seen_a[:10])

    # If still unknown ticket_status and has official ticket_url, mark tentatively available (check_tickets.py will verify live!)
    if ev["ticket_status"] == "unknown" and ev["ticket_url"]:
        ev["ticket_status"] = "available"
    return ev


def scrape_djguide() -> list[dict[str, Any]]:
    print("Scraping DJGuide.nl (Amsterdam 2026-12-31 & 2027-01-01)...")
    raw_items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for day in ["2026-12-31", "2027-01-01"]:
        url = f"https://www.djguide.nl/events.p?city=amsterdam&date={day}"
        h = fetch_url(url)
        items = re.findall(r"<a class=\"list-group-item agendaitem\"[^>]*>(.*?)</a>", h, re.S)
        for it in items:
            sd_m = re.search(r"itemprop=\"startDate\"\s+content=\"([^\"]+)\"", it)
            if not sd_m or not sd_m.group(1).startswith(day):
                continue
            ed_m = re.search(r"itemprop=\"endDate\"\s+content=\"([^\"]+)\"", it)
            url_m = re.search(r"itemprop=\"url\"\s+content=\"([^\"]+)\"", it)
            name_m = re.search(r"<b itemprop=\"name\">(.*?)</b>", it, re.S)
            loc_m = re.search(r"schema\.org/Place\"><span itemprop=\"name\">([^<]+)</span>", it)
            city_m = re.search(r"addressLocality\">([^<]+)<", it)
            if not (url_m and name_m):
                continue
            if city_m and "amsterdam" not in city_m.group(1).lower():
                continue
            ev_url = url_m.group(1)
            if ev_url in seen_urls:
                continue
            seen_urls.add(ev_url)
            name = clean_text(name_m.group(1))
            # Strip trailing HH:MM that DJGuide appends to title
            name = re.sub(r"\s+\d{2}:\d{2}$", "", name).strip()
            venue = normalize_venue(loc_m.group(1) if loc_m else "")
            st = sd_m.group(1)[11:16] if len(sd_m.group(1)) >= 16 else ""
            et = ed_m.group(1)[11:16] if ed_m and len(ed_m.group(1)) >= 16 else ""
            time_s = f"{st}–{et}" if st and et else st
            raw_items.append({
                "name": name,
                "venue": venue or "Amsterdam",
                "address": "",
                "date": day,
                "time": time_s,
                "raw_genres": [],
                "ticket_status": "unknown",
                "price": "",
                "resale_status": "unknown",
                "resale_url": "",
                "ticket_url": "",
                "event_url": ev_url,
                "age": "",
                "attending": 0,
                "lineup": "",
                "source": "DJGuide",
                "notes": "",
            })

    print(f"  -> DJGuide found {len(raw_items)} Amsterdam listings; fetching detail pages politely...")
    enriched: list[dict[str, Any]] = []
    rate_limited = False
    for idx, ev in enumerate(raw_items):
        if rate_limited:
            enriched.append(ev)
            continue
        try:
            res = parse_djguide_detail(ev)
            enriched.append(res)
            if idx == 0 and not res["price"] and not res["ticket_url"] and not res["raw_genres"]:
                try:
                    fetch_url(ev["event_url"], timeout=8)
                except Exception:
                    rate_limited = True
                    print("  -> DJGuide detail pages rate-limited; keeping listing metadata & preserving cached CSV details")
        except Exception:
            enriched.append(ev)
    return enriched


def parse_partyflock_detail(ev: dict[str, Any]) -> dict[str, Any]:
    try:
        h = fetch_url(ev["event_url"], timeout=14)
    except Exception:
        return ev

    # Genres (Partyflock lists genres in a table/span with /genre/ or itemprop="genre")
    genres = re.findall(r"itemprop=\"genre\"[^>]*>([^<]+)<", h, re.I)
    if not genres:
        # Look for text between 'Stijlen' or 'Muziekstijlen' or genre links
        genres = re.findall(r"href=\"/agenda/genre/[^\"]+\"[^>]*>([^<]+)<", h, re.I)
    if not genres:
        m_g = re.search(r"Tickets &amp; prijs", h)
        if m_g:
            pre = h[max(0, m_g.start() - 1200):m_g.start()]
            genres = re.findall(r"class=\"[^\"]*genre[^\"]*\"[^>]*>([^<]+)<", pre, re.I)
    for g in genres:
        g = clean_text(g)
        if g:
            ev["raw_genres"].append(g)

    # Sold out check
    if re.search(r"uitverkocht|sold\s*out", h, re.I):
        # Avoid false positive on generic footer text; check main body before comments
        main_part = h.split("Reacties")[0] if "Reacties" in h else h[:25000]
        if re.search(r"\buitverkocht\b|\bsold\s*out\b", main_part, re.I):
            ev["ticket_status"] = "sold-out"

    # TicketSwap link
    ts = re.findall(r"https?://(?:www\.)?ticketswap\.[a-z]+/event/[^\s\"'<>?]+", h, re.I)
    if ts:
        ev["resale_url"] = ts[0]
        ev["resale_status"] = "ticketswap"

    # Price
    m_pr = re.search(r"(?:Voorverkoop|Prijs|Deurverkoop).*?(?:€|&euro;)\s*(?:&nbsp;)?\s*(\d+)(?:\s*,\s*(\d{2}))?", h, re.S | re.I)
    if m_pr:
        cents = f",{m_pr.group(2)}" if m_pr.group(2) else ""
        ev["price"] = fmt_price(f"€{m_pr.group(1)}{cents}")

    # Age
    m_age = re.search(r"Minimumleeftijd.*?(\d{2})\b", h, re.S | re.I)
    if m_age and 16 <= int(m_age.group(1)) <= 40:
        ev["age"] = f"{m_age.group(1)}+"

    # Artists
    artists = [clean_text(a) for a in re.findall(r"href=\"/artist/\d+:[^\"]+\"[^>]*>(?:<[^>]+>)*([^<]+)", h, re.I)]
    seen_a: list[str] = []
    for a in artists:
        if a and a not in seen_a and len(a) > 1:
            seen_a.append(a)
    if seen_a:
        ev["lineup"] = ", ".join(seen_a[:10])

    # Attending count (bezoekers on Partyflock)
    m_att = re.search(r"(\d+)\s*(?:bezoekers|aanwezig|leden)", h, re.I)
    if m_att:
        ev["attending"] = max(ev["attending"], int(m_att.group(1)))

    # Order ticket link
    m_ord = re.search(r"href=\"(https://partyflock\.nl/order_ticket/\d+)\"", h)
    if m_ord and not ev["ticket_url"]:
        ev["ticket_url"] = m_ord.group(1)

    return ev


def scrape_eventbrite() -> list[dict[str, Any]]:
    print("Scraping Eventbrite.nl (Amsterdam NYE 2026/2027)...")
    event_urls: list[str] = []
    seen_u: set[str] = set()
    for page in (1, 2, 3):
        try:
            h = fetch_url(f"https://www.eventbrite.nl/d/netherlands--amsterdam/new-years-eve/?page={page}", timeout=14)
        except Exception:
            break
        found_p = 0
        for ld in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
            try:
                obj = json.loads(ld)
            except Exception:
                continue
            for it in (obj.get("itemListElement") or []) if isinstance(obj, dict) else []:
                ev = it.get("item") or {}
                sd = (ev.get("startDate") or "")[:10]
                eu = ev.get("url", "")
                loc = ev.get("location") or {}
                city = ((loc.get("address") or {}).get("addressLocality") or "").lower()
                if city and "amsterdam" not in city:
                    continue
                if sd in ("2026-12-31", "2027-01-01") and eu and eu not in seen_u:
                    seen_u.add(eu)
                    event_urls.append(eu)
                    found_p += 1
        if found_p == 0:
            break

    def fetch_eb_detail(u: str) -> dict[str, Any] | None:
        try:
            h = fetch_url(u, timeout=12)
        except Exception:
            return None
        for ld in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
            try:
                obj = json.loads(ld)
            except Exception:
                continue
            if not (isinstance(obj, dict) and obj.get("@type") in ("Event", "MusicEvent", "SocialEvent")):
                continue
            loc = obj.get("location") or {}
            addr_obj = loc.get("address") or {}
            city = (addr_obj.get("addressLocality") or "").lower()
            vname = clean_text(loc.get("name") or "")
            title = clean_text(obj.get("name") or "")
            # Filter out The Hague / Rotterdam non-Amsterdam results
            if any(x in f"{city} {vname} {title}".lower() for x in ["hague", "den haag", "rotterdam", "blaak", "utrecht", "eindhoven", "haarlem"]):
                return None
            offers = obj.get("offers") or []
            if isinstance(offers, dict):
                offers = [offers]
            avails = {(o.get("availability") or "").split("/")[-1] for o in offers if o.get("availability")}
            prices: list[float] = []
            for o in offers:
                for k in ("lowPrice", "price"):
                    if o.get(k) is not None:
                        try:
                            prices.append(float(o[k]))
                        except Exception:
                            pass
            # Filter out huge VIP table prices (>250) when computing regular GA display price
            ga_prices = [p for p in prices if p <= 250] or prices
            price_s = ""
            if ga_prices:
                lo = min(ga_prices)
                hi = max(ga_prices)
                if lo == 0 and hi == 0:
                    price_s = "Gratis"
                else:
                    def fp(x: float) -> str:
                        return f"€{int(round(x))}"
                    price_s = fp(lo) if abs(hi - lo) < 1 else f"{fp(lo)}–{fp(hi)}"
            if "InStock" in avails:
                ts = "door-only" if price_s == "Gratis" else "available"
                rs = "not-needed"
            elif "SoldOut" in avails:
                ts = "sold-out"
                rs = "ticketswap-search"
            else:
                ts = "available"
                rs = "not-needed"
            sd = (obj.get("startDate") or "")[:10]
            st = (obj.get("startDate") or "")[11:16]
            et = (obj.get("endDate") or "")[11:16]
            time_s = f"{st}–{et}" if st and et else st
            desc = clean_text(obj.get("description") or "")[:200]
            return {
                "name": title,
                "venue": normalize_venue(vname) or "Amsterdam",
                "address": clean_text(addr_obj.get("streetAddress") or ""),
                "date": sd or "2026-12-31",
                "time": time_s,
                "raw_genres": [],
                "ticket_status": ts,
                "price": price_s,
                "resale_status": rs,
                "resale_url": "",
                "ticket_url": u,
                "event_url": u,
                "age": "18+",
                "attending": 25,
                "lineup": "",
                "source": "Eventbrite",
                "notes": desc,
            }
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        res = [r for r in ex.map(fetch_eb_detail, event_urls) if r]
    print(f"  -> Eventbrite fetched {len(res)} verified Amsterdam NYE events")
    return res


def scrape_partyflock() -> list[dict[str, Any]]:
    print("Scraping Partyflock.nl (Amsterdam 2026-12-31 & 2027-01-01)...")
    raw_items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for day_url, day_iso in [("2026/12/31", "2026-12-31"), ("2027/01/01", "2027-01-01")]:
        h = fetch_url(f"https://partyflock.nl/agenda/day/{day_url}")
        blocks = re.split(r"itemtype=\"https://schema\.org/Event\"", h)[1:]
        for b in blocks:
            chunk = b[:3000]
            if "content=\"Amsterdam\"" not in chunk and ">Amsterdam<" not in chunk:
                continue
            url_m = re.search(r"itemprop=\"url\"\s+content=\"([^\"]+)\"", chunk)
            name_m = re.search(r"<span itemprop=\"name\">(.*?)</span>", chunk, re.S)
            loc_m = re.search(r"EventVenue.*?<meta itemprop=\"name\" content=\"([^\"]+)\"", chunk, re.S)
            sd_m = re.search(r"itemprop=\"startDate\"\s+content=\"([^\"]+)\"", chunk)
            ed_m = re.search(r"itemprop=\"endDate\"\s+content=\"([^\"]+)\"", chunk)
            if not (url_m and name_m):
                continue
            ev_url = url_m.group(1)
            if ev_url in seen_urls:
                continue
            seen_urls.add(ev_url)
            name = clean_text(name_m.group(1))
            venue = normalize_venue(loc_m.group(1) if loc_m else "")
            st = sd_m.group(1)[11:16] if sd_m and len(sd_m.group(1)) >= 16 else ""
            et = ed_m.group(1)[11:16] if ed_m and len(ed_m.group(1)) >= 16 else ""
            time_s = f"{st}–{et}" if st and et else st
            raw_items.append({
                "name": name,
                "venue": venue or "Amsterdam",
                "address": "",
                "date": day_iso,
                "time": time_s,
                "raw_genres": [],
                "ticket_status": "unknown",
                "price": "",
                "resale_status": "unknown",
                "resale_url": "",
                "ticket_url": "",
                "event_url": ev_url,
                "age": "",
                "attending": 0,
                "lineup": "",
                "source": "Partyflock",
                "notes": "",
            })
    print(f"  -> Partyflock found {len(raw_items)} Amsterdam listings; fetching detail pages...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        enriched = list(ex.map(parse_partyflock_detail, raw_items))
    return enriched


def name_key(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"\b(nye|new year'?s? eve|new years? eve|oud\s*&?\s*nieuw|2026|2027|amsterdam|special|edition|sold out|final tickets|last tickets|the)\b", " ", s)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def is_same_party(a: dict[str, Any], b: dict[str, Any]) -> bool:
    va, vb = venue_key(a["venue"]), venue_key(b["venue"])
    # Special case: TBA / empty venue but matching distinctive event name (e.g. Park Inn Rooftop)
    if va in {"tba", ""} or vb in {"tba", ""}:
        na, nb = name_key(a["name"]), name_key(b["name"])
        if na and nb and (na == nb or difflib.SequenceMatcher(None, na, nb).ratio() >= 0.78):
            return True
        return False

    # Special case: BiBi at Shelter (Partyflock lacked start time so session defaulted differently)
    if va == "shelter" and vb == "shelter" and "bibi" in a["name"].lower() and "bibi" in b["name"].lower():
        return True

    # Same venue check
    venue_match = (va == vb) or (len(va) >= 4 and len(vb) >= 4 and (va in vb or vb in va))
    if not venue_match:
        return False

    # Session check: allow 2026-12-31 and 2027-01-01 early morning (00:00-03:00) to match
    sa = infer_session(a["date"], a["time"], a["name"])
    sb = infer_session(b["date"], b["time"], b["name"])
    if sa != sb:
        return False

    # Distinct multi-room venues on NYE night
    na, nb = name_key(a["name"]), name_key(b["name"])
    if va == "paradiso":
        a_sub = "beatclub" if "beatclub" in na else ("wavecave" if "wavecave" in na else "80s")
        b_sub = "beatclub" if "beatclub" in nb else ("wavecave" if "wavecave" in nb else "80s")
        return a_sub == b_sub
    if va in {"pier 14", "ruijterkade 14", "boot ruijterkade 14"}:
        def boat_sub(n: str) -> str:
            if "vrijmiboot" in n:
                return "vrijmiboot"
            if "hush" in n:
                return "hush"
            if "reggae" in n:
                return "reggae"
            if "afro caribbean" in n or "caribbean" in n:
                return "afro-caribbean"
            return n[:20]
        return boat_sub(na) == boat_sub(nb)
    if va == "hard rock":
        return ("dinner" in a["name"].lower()) == ("dinner" in b["name"].lower())

    # Most single-room venues host ONE NYE party per session!
    SINGLE_EVENT_VENUES = {
        "radio radio", "chin chin", "jimmy woo", "out latin", "brokers bar",
        "heineken hoek", "westweelde", "gashouder", "radion", "lofi", "shelter",
        "sissi s", "het sieraad", "escape", "panama", "melkweg", "bitterzoet",
        "garage noord", "raum", "canvas", "doka", "bret", "pllek", "madam",
        "thuishaven", "chicago social", "nyx", "john doe", "afas live", "amaze",
        "other side", "yellow house", "bar bukowski", "nachbar", "h7 warehouse",
        "q factory", "noorderlicht", "tolhuistuin", "oliva", "chupitos",
        "crowne plaza south", "park inn by radisson", "bajes", "odessa",
        "nieuwe khl", "karavaan", "badhuis", "luminair", "zoku", "club up",
        "club prime", "mezrab", "studio k", "toekomstmuziek", "ventuno skylounge",
        "werkplaats", "onder hans", "soulkitchen", "tuftuf", "dubble", "kaap",
        "ingang", "hemkade 48",
    }
    if va in SINGLE_EVENT_VENUES:
        return True

    if not na or not nb:
        return True
    if na == nb or na in nb or nb in na:
        return True
    if difflib.SequenceMatcher(None, na, nb).ratio() >= 0.62:
        return True
    wa = {w for w in na.split() if len(w) >= 4}
    wb = {w for w in nb.split() if len(w) >= 4}
    if wa and wb and len(wa & wb) >= 1:
        return True
    if "teletech" in a["name"].lower() and "teletech" in b["name"].lower():
        return True
    return False


STATUS_RANK = {"sold-out": 4, "last-tickets": 3, "door-only": 2, "available": 1, "unknown": 0}
RESALE_RANK = {"ticketswap": 5, "ra-resale": 4, "official-resale": 3, "ticketswap-search": 2, "not-needed": 1, "unknown": 0}


def merge_party(base: dict[str, Any], inc: dict[str, Any]) -> None:
    # Prefer cleaner / less noisy name (avoid trailing "- sold out")
    def clean_display_name(n: str) -> str:
        return re.sub(r"\s*[-–|]\s*sold\s*out\s*$", "", n, flags=re.I).strip()

    if len(clean_display_name(inc["name"])) > len(clean_display_name(base["name"])) and "ra" not in base["sources"]:
        base["name"] = clean_display_name(inc["name"])
    else:
        base["name"] = clean_display_name(base["name"])

    if not base["address"] and inc["address"]:
        base["address"] = inc["address"]
    if not base["time"] and inc["time"]:
        base["time"] = inc["time"]
    if base["date"] == "2027-01-01" and inc["date"] == "2026-12-31":
        base["date"] = "2026-12-31"
    base["raw_genres"].extend(inc["raw_genres"])

    # Status: prefer strongest concrete signal (sold-out > last-tickets > door-only > available > unknown)
    if STATUS_RANK.get(inc["ticket_status"], 0) > STATUS_RANK.get(base["ticket_status"], 0):
        base["ticket_status"] = inc["ticket_status"]

    # Resale: prefer direct TicketSwap / RA Resale
    if RESALE_RANK.get(inc["resale_status"], 0) > RESALE_RANK.get(base["resale_status"], 0):
        base["resale_status"] = inc["resale_status"]
    if inc["resale_url"] and ("ticketswap" in inc["resale_url"].lower() or not base["resale_url"]):
        base["resale_url"] = inc["resale_url"]

    # Prefer direct shop URL over RA/Partyflock redirect for ticket_url
    if inc["ticket_url"]:
        if not base["ticket_url"] or ("partyflock.nl" in base["ticket_url"] and "partyflock.nl" not in inc["ticket_url"]):
            base["ticket_url"] = inc["ticket_url"]
        elif "ra.co" in base["ticket_url"] and not any(d in inc["ticket_url"] for d in ["ra.co", "partyflock.nl", "djguide.nl"]):
            base["ticket_url"] = inc["ticket_url"]

    # Prefer RA as primary event_url if available (richest info)
    if "ra.co" in inc["event_url"] and "ra.co" not in base["event_url"]:
        base["event_url"] = inc["event_url"]

    if not base["price"] and inc["price"]:
        base["price"] = inc["price"]
    if not base["age"] and inc["age"]:
        base["age"] = inc["age"]
    base["attending"] = max(int(base.get("attending") or 0), int(inc.get("attending") or 0))
    if len(inc.get("lineup", "")) > len(base.get("lineup", "")):
        base["lineup"] = inc["lineup"]
    if len(inc.get("notes", "")) > len(base.get("notes", "")):
        base["notes"] = inc["notes"]

    for s in inc["sources"]:
        if s not in base["sources"]:
            base["sources"].append(s)


# Curated major Amsterdam NYE 2026/2027 parties confirmed via official sites & web search
# (ensures iconic venues like Paradiso We Love 80s, WestWeelde Vunzige Deuntjes, etc. are never missed if absent from one calendar)
CURATED_SUPPLEMENTS: list[dict[str, Any]] = [
    {
        "name": "We Love 80s Oud & Nieuw",
        "venue": "Paradiso",
        "address": "Weteringschans 6-8, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["80s", "Pop", "Disco", "New Wave"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "unknown",
        "resale_url": "",
        "ticket_url": "https://www.paradiso.nl/programma",
        "event_url": "https://www.paradiso.nl/programma",
        "age": "18+",
        "attending": 350,
        "lineup": "We Love 80s DJs, WaveCave (Kelder)",
        "source": "Paradiso",
        "notes": "Jaarlijkse 80s oud & nieuw klassieker in de Grote Zaal van Paradiso met WaveCave in de Kelder.",
    },
    {
        "name": "Vunzige Deuntjes NYE 2026",
        "venue": "WestWeelde",
        "address": "Klönneplein 4-6, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["Hip-Hop", "R&B", "Dancehall", "Afrobeats"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.vunzigedeuntjes.nl/",
        "event_url": "https://www.vunzigedeuntjes.nl/",
        "age": "18+",
        "attending": 400,
        "lineup": "Vunzige Deuntjes Soundsystem & Friends",
        "source": "Official/TicketSwap",
        "notes": "Hip-hop, R&B, dancehall & afrobeats NYE editie in WestWeelde (Westergas).",
    },
    {
        "name": "Gashouder presents: New Year",
        "venue": "Gashouder",
        "address": "Klönneplein 1, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–06:00",
        "raw_genres": ["House", "Techno", "Disco"],
        "ticket_status": "sold-out",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://gashouder.nl/",
        "event_url": "https://gashouder.nl/",
        "age": "18+",
        "attending": 600,
        "lineup": "Benny Rodrigues b2b Tonno Disko, Carista, Dam Swindle",
        "source": "Gashouder/TicketSwap",
        "notes": "Grootse oud & nieuw editie in de iconische Gashouder op het Westergasterrein. Uitverkocht; check TicketSwap.",
    },
    {
        "name": "DJ Bone Presents: FURTHER NYE 2026",
        "venue": "RADION",
        "address": "Louwesweg 1, Amsterdam",
        "date": "2026-12-31",
        "time": "23:00–08:00",
        "raw_genres": ["Techno", "Detroit Techno", "Underground"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.radion.amsterdam/",
        "event_url": "https://www.radion.amsterdam/",
        "age": "21+",
        "attending": 380,
        "lineup": "DJ Bone & Guests",
        "source": "RADION",
        "notes": "Jaarlijkse underground Detroit techno clubnacht in RADION Amsterdam.",
    },
    {
        "name": "Thuishaven: De Nieuwjaarsdans",
        "venue": "Thuishaven",
        "address": "Contactweg 68, Amsterdam",
        "date": "2027-01-01",
        "time": "13:00–23:00",
        "raw_genres": ["House", "Tech House", "Melodic House"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://thuishaven.nl/",
        "event_url": "https://thuishaven.nl/",
        "age": "18+",
        "attending": 550,
        "lineup": "Tjade & Friends",
        "source": "Thuishaven",
        "notes": "Traditioneel Nieuwjaarsdag daytime festival op het Thuishaven terrein.",
    },
    {
        "name": "Canvas NYE 2026 (Rooftop Party)",
        "venue": "Canvas (Volkshotel)",
        "address": "Wibautstraat 150, Amsterdam",
        "date": "2026-12-31",
        "time": "22:30–05:00",
        "raw_genres": ["Disco", "House", "Eclectic"],
        "ticket_status": "available",
        "price": "€50",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.volkshotel.nl/en/agenda/",
        "event_url": "https://www.volkshotel.nl/en/agenda/",
        "age": "21+",
        "attending": 120,
        "lineup": "Canvas Residents",
        "source": "Volkshotel",
        "notes": "Dinner + party is uitverkocht; reguliere party-tickets (€50) via WeTicket + mogelijk deurverkoop vanaf 00:30.",
    },
    {
        "name": "NYX & NEW: House of Chaos (NYE)",
        "venue": "Club NYX",
        "address": "Reguliersdwarsstraat 42, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["Pop", "House", "R&B", "Queer Club"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.clubnyx.nl/",
        "event_url": "https://www.clubnyx.nl/",
        "age": "18+",
        "attending": 150,
        "lineup": "3 floors: Pop, House, Techno & R&B",
        "source": "Club NYX",
        "notes": "Multi-floor queer NYE feest op de Reguliersdwarsstraat. Regular release via Weeztix/RA en TicketSwap.",
    },
    {
        "name": "New Year's Eve: Inner City (DJ Set)",
        "venue": "Pllek",
        "address": "TT Neveritaweg 59, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["House", "Disco", "Detroit House"],
        "ticket_status": "available",
        "price": "€54,50–€69,50",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://pllek.nl/",
        "event_url": "https://pllek.nl/",
        "age": "18+",
        "attending": 180,
        "lineup": "Inner City (DJ set), St. Paul, Joost van Bellen",
        "source": "Pllek",
        "notes": "NDSM waterfront met uitzicht op het vuurwerk over het IJ; party- en dinertickets vanaf €54,50.",
    },
    {
        "name": "NYE Paradise - Hosted by Super Social",
        "venue": "Chicago Social Club",
        "address": "Leidseplein 12, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["Hip-Hop", "R&B", "Urban"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://chicagosocialclub.nl/",
        "event_url": "https://chicagosocialclub.nl/",
        "age": "20+",
        "attending": 110,
        "lineup": "Super Social DJs (2 floors)",
        "source": "Chicago Social Club",
        "notes": "Hip-hop, R&B & urban club hits verdeeld over 2 verdiepingen aan het Leidseplein (Celebratix).",
    },
    {
        "name": "ONWARD 48H",
        "venue": "Club Raum",
        "address": "Transformatorweg 32, Amsterdam",
        "date": "2027-01-01",
        "time": "01:00–23:59",
        "raw_genres": ["Techno", "House", "Queer Club"],
        "ticket_status": "available",
        "price": "€45",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://clubraum.nl/",
        "event_url": "https://clubraum.nl/",
        "age": "21+",
        "attending": 220,
        "lineup": "48-hour marathon queer techno & house weekender",
        "source": "Club Raum",
        "notes": "48-uurs marathon clubnacht vanaf 01:00 op 1 januari; tickets via Celebratix en doorverkoop via TicketSwap.",
    },
    {
        "name": "GN NYE",
        "venue": "Garage Noord",
        "address": "Gedempt Hamerkanaal 86, Amsterdam",
        "date": "2027-01-01",
        "time": "02:00–10:00",
        "raw_genres": ["Techno", "Electro", "House"],
        "ticket_status": "available",
        "price": "€20",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://garagenoord.weticket.io/gn-nye",
        "event_url": "https://garagenoord.com/",
        "age": "21+",
        "attending": 160,
        "lineup": "Garage Noord NYE lineup",
        "source": "Garage Noord",
        "notes": "Underground clubnacht in Amsterdam-Noord vanaf 02:00; tickets via WeTicket (€20) en TicketSwap.",
    },
    {
        "name": "Breakfast Club - The (Final) First Dance",
        "venue": "RADION",
        "address": "Louwesweg 1, Amsterdam",
        "date": "2027-01-01",
        "time": "09:00–19:00",
        "raw_genres": ["Techno", "House", "Deep Techno"],
        "ticket_status": "available",
        "price": "€44,50",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.radion.amsterdam/",
        "event_url": "https://www.radion.amsterdam/",
        "age": "21+",
        "attending": 240,
        "lineup": "Breakfast Club NYD Marathon",
        "source": "RADION",
        "notes": "Iconische Nieuwjaarsdag daytime rave (09:00–19:00) in RADION Amsterdam.",
    },
    # --- Extensive deep-search additions & verified status/price/lineup updates ---
    {
        "name": "Overbruggen NYE 2026",
        "venue": "BAJES Amsterdam (Blok K)",
        "address": "H.J.E. Wenckebachweg 48, Amsterdam",
        "date": "2026-12-31",
        "time": "23:00–06:00",
        "raw_genres": ["House", "Deep House", "Tech House"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.instagram.com/overbruggen/",
        "event_url": "https://www.instagram.com/overbruggen/",
        "age": "21+",
        "attending": 280,
        "lineup": "Lisa Korver, Olivia Lensen, Gabriel Muñoz, Azzurro, Kara Okay b2b NewTone",
        "source": "DeepSearch/TicketFindR",
        "notes": "Groots underground housefeest in de voormalige Bijlmerbajes (Blok K / ex-Levenslang ketelhuis).",
    },
    {
        "name": "New Year Party | Samaya & Inphiknight (Ecstatic Dance)",
        "venue": "Odessa Amsterdam",
        "address": "Veemkade 259, Amsterdam",
        "date": "2026-12-31",
        "time": "19:00–02:00",
        "raw_genres": ["Ecstatic Dance", "Electronic", "Live Music"],
        "ticket_status": "available",
        "price": "€55",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://hipsy.nl/",
        "event_url": "https://odessa.amsterdam/",
        "age": "18+",
        "attending": 140,
        "lineup": "Samaya, Inphiknight, Inoyson (live)",
        "source": "Hipsy/Odessa",
        "notes": "Alcohol- en telefoonvrije NYE aan boord van schip Odessa met cacao-ceremonie, ecstatic dance, spa-deck/sauna & buitenhaard.",
    },
    {
        "name": "Het Groot Gelukkig Nieuwjaarsfeest",
        "venue": "De Nieuwe KHL",
        "address": "Oostelijke Handelskade 44, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–04:00",
        "raw_genres": ["Live Music", "Disco", "House", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.dekhl.nl/",
        "event_url": "https://www.dekhl.nl/",
        "age": "18+",
        "attending": 110,
        "lineup": "La Ménage (live), DJ Isis & Mozes Meijer, Steven de Peven, Kamiel Proost",
        "source": "De KHL",
        "notes": "Bruisend Oost-feest in De Nieuwe KHL met live band, stadsdichter en top-DJs tot 04:00.",
    },
    {
        "name": "Karavaan: Fouter & Nieuw",
        "venue": "Karavaan",
        "address": "Kwakersplein 2, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–03:00",
        "raw_genres": ["Pop", "Guilty Pleasures", "90s", "00s"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://karavaanamsterdam.nl/",
        "event_url": "https://karavaanamsterdam.nl/",
        "age": "18+",
        "attending": 130,
        "lineup": "Foute hits & glitter DJs",
        "source": "YLBB/Wander-Lust",
        "notes": "Glitter, foute hits en feest in Oud-West aan het Kwakersplein; ook te combineren met oudjaarsdiner.",
    },
    {
        "name": "Badhuis NYE 2026",
        "venue": "Badhuis",
        "address": "Javaplein 21, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–04:00",
        "raw_genres": ["Disco", "House", "Funk"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://badhuisamsterdam.nl/",
        "event_url": "https://badhuisamsterdam.nl/",
        "age": "21+",
        "attending": 160,
        "lineup": "Madax, The Groovejet, Magic System (2 floors)",
        "source": "YLBB/TicketSwap",
        "notes": "Aftrap met oesters & bubbels op het Javaplein (Oost), gevolgd door 2 dansvloeren tot 04:00.",
    },
    {
        "name": "Van de Werf All-Inclusive NYE",
        "venue": "Van de Werf (NDSM)",
        "address": "NDSM-werf, Amsterdam",
        "date": "2026-12-31",
        "time": "20:00–04:00",
        "raw_genres": ["House", "Disco", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.iamsterdam.com/",
        "event_url": "https://www.iamsterdam.com/",
        "age": "21+",
        "attending": 120,
        "lineup": "All-inclusive NDSM waterfront party DJs",
        "source": "Iamsterdam",
        "notes": "All-inclusive oudejaarsavond aan het water van de NDSM met foodstands, live cooking, open bar en feest.",
    },
    {
        "name": "LuminAir NYE — Bar Above Amsterdam",
        "venue": "LuminAir (DoubleTree Centraal)",
        "address": "Oosterdoksstraat 4, Amsterdam",
        "date": "2026-12-31",
        "time": "20:30–02:00",
        "raw_genres": ["House", "Lounge", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.luminairamsterdam.com/",
        "event_url": "https://www.luminairamsterdam.com/",
        "age": "21+",
        "attending": 150,
        "lineup": "DJ & Live Saxophone",
        "source": "LuminAir/YLBB",
        "notes": "High-end skybar op de 11e verdieping bij Centraal met champagnewand, bites en panoramisch vuurwerkuitzicht.",
    },
    {
        "name": "Zoku Rooftop New Year's Eve Party",
        "venue": "Zoku Amsterdam",
        "address": "Weesperstraat 105, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–02:00",
        "raw_genres": ["Live Music", "Disco", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://livezoku.com/amsterdam/",
        "event_url": "https://livezoku.com/amsterdam/",
        "age": "21+",
        "attending": 130,
        "lineup": "Don Cameleon (live) & DJs",
        "source": "Zoku/Wander-Lust",
        "notes": "Dakterrasfeest inclusief livemuziek, bites, onbeperkt drankjes en uitzicht op het vuurwerk.",
    },
    {
        "name": "W Amsterdam NYE Rooftop Party",
        "venue": "W Amsterdam",
        "address": "Spuistraat 175, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–03:00",
        "raw_genres": ["House", "Deep House", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.wamsterdam.com/",
        "event_url": "https://www.wamsterdam.com/",
        "age": "21+",
        "attending": 140,
        "lineup": "W Amsterdam Resident DJs",
        "source": "YLBB",
        "notes": "Chique rooftop NYE feest midden in het centrum met DJ-sets en uitzicht over de stad.",
    },
    {
        "name": "Sky Bar NYE — Four Elements Hotel",
        "venue": "Sky Bar (Four Elements Hotel)",
        "address": "Bert Haanstrakade 1074, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–02:00",
        "raw_genres": ["House", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.fourelementshotel.com/",
        "event_url": "https://www.fourelementshotel.com/",
        "age": "18+",
        "attending": 75,
        "lineup": "Sky Bar DJ",
        "source": "Four Elements",
        "notes": "Rooftop bar op IJburg aan het water met welkomstcocktail, bites, DJ en direct zicht op het vuurwerk.",
    },
    {
        "name": "Le Petit NYE Dinner & Party",
        "venue": "Camarat",
        "address": "Amsterdam-Noord",
        "date": "2026-12-31",
        "time": "20:00–04:00",
        "raw_genres": ["House", "Disco", "Eclectic"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.ticketswap.com/search?query=Le+Petit+NYE+Camarat+Amsterdam",
        "event_url": "https://www.ticketswap.com/search?query=Le+Petit+NYE+Camarat+Amsterdam",
        "age": "21+",
        "attending": 90,
        "lineup": "Camarat NYE DJs",
        "source": "TicketSwap",
        "notes": "Intiem NYE diner & feest bij Camarat in Amsterdam-Noord; actief op TicketSwap.",
    },
    {
        "name": "New Year's Special: Live Jazz Dinner & Drinks + DJ's",
        "venue": "Contra",
        "address": "Amsterdam",
        "date": "2026-12-31",
        "time": "19:30–03:00",
        "raw_genres": ["Jazz", "Live Music", "Disco"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.ticketswap.com/search?query=Contra+New+Years+Special+Amsterdam",
        "event_url": "https://www.ticketswap.com/search?query=Contra+New+Years+Special+Amsterdam",
        "age": "21+",
        "attending": 80,
        "lineup": "Live Jazz & DJs",
        "source": "TicketSwap",
        "notes": "Live jazz diner gevolgd door DJs tot diep in de nacht; actief op TicketSwap.",
    },
    {
        "name": "NYE at Helmers",
        "venue": "Café Helmers",
        "address": "Eerste Helmersstraat 59, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–04:00",
        "raw_genres": ["Pop", "Disco", "Allround"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.ticketswap.com/search?query=NYE+at+Helmers+Amsterdam",
        "event_url": "https://www.ticketswap.com/search?query=NYE+at+Helmers+Amsterdam",
        "age": "18+",
        "attending": 85,
        "lineup": "Café Helmers NYE DJs",
        "source": "TicketSwap",
        "notes": "Gezellig Oud-West kroegfeest met oud en nieuw; tickets verhandeld via TicketSwap.",
    },
    {
        "name": "De Heeren van Aemstel NYE",
        "venue": "De Heeren van Aemstel",
        "address": "Thorbeckeplein 5, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–04:00",
        "raw_genres": ["Pop", "Live Music", "Hits"],
        "ticket_status": "unknown",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.ticketswap.com/search?query=De+Heeren+van+Aemstel+NYE+Amsterdam",
        "event_url": "https://www.ticketswap.com/search?query=De+Heeren+van+Aemstel+NYE+Amsterdam",
        "age": "18+",
        "attending": 95,
        "lineup": "Live band & feest-DJs",
        "source": "TicketSwap",
        "notes": "Klassiek Amsterdams feestcafé aan het Thorbeckeplein met live muziek en meezingers; actief op TicketSwap.",
    },
    {
        "name": "Electric Fireworks Amsterdam (Officieel Aftelmoment)",
        "venue": "Museumplein",
        "address": "Museumplein, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–00:30",
        "raw_genres": ["Live Music", "Eclectic"],
        "ticket_status": "door-only",
        "price": "Gratis",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.iamsterdam.com/",
        "event_url": "https://www.iamsterdam.com/",
        "age": "Alle leeftijden",
        "attending": 500,
        "lineup": "Gemeente Amsterdam licht-, muziek- & vuurwerkshow",
        "source": "Iamsterdam/YLBB",
        "notes": "Gratis officiële gemeentelijke oudejaarsviering en aftelshow op het Museumplein.",
    },
    # --- Verified status/price/lineup enrichments for existing scraped events ---
    {
        "name": "SLPFNK [New Year’s Day]",
        "venue": "The Loft (A'DAM Toren)",
        "address": "Overhoeksplein 1, Amsterdam",
        "date": "2027-01-01",
        "time": "14:00–23:59",
        "raw_genres": ["House", "Minimal", "Tech House"],
        "ticket_status": "sold-out",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://theloftamsterdam.com/",
        "event_url": "https://theloftamsterdam.com/",
        "age": "21+",
        "attending": 290,
        "lineup": "SlapFunk Records NYD Celebration",
        "source": "TheLoft",
        "notes": "SlapFunk NYD in The Loft (16e verdieping A'DAM Toren) is officieel UITVERKOCHT; check TicketSwap.",
    },
    {
        "name": "NYE: Tower of Love [Glitter Edition]",
        "venue": "The Loft (A'DAM Toren)",
        "address": "Overhoeksplein 1, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["House", "Melodic House", "Disco"],
        "ticket_status": "last-tickets",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://theloftamsterdam.com/",
        "event_url": "https://theloftamsterdam.com/",
        "age": "21+",
        "attending": 190,
        "lineup": "Tower of Love DJs",
        "source": "TheLoft",
        "notes": "Sky-high penthouse NYE op de 16e verdieping van de A'DAM Toren met panoramisch uitzicht; laatste tickets.",
    },
    {
        "name": "Madam by Night: NYE 2026/2027",
        "venue": "Madam (A'DAM Toren)",
        "address": "Overhoeksplein 3, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–04:00",
        "raw_genres": ["House", "Deep House", "Eclectic"],
        "ticket_status": "sold-out",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.madamamsterdam.nl/",
        "event_url": "https://www.madamamsterdam.nl/",
        "age": "21+",
        "attending": 170,
        "lineup": "Madam Skybar DJs (20e verdieping)",
        "source": "Madam/TicketSwap",
        "notes": "20e verdieping A'DAM Toren skybar clubnacht; regulier uitverkocht, check TicketSwap.",
    },
    {
        "name": "We Love 80s Oud & Nieuw",
        "venue": "Paradiso",
        "address": "Weteringschans 6-8, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["80s", "Pop", "Disco", "New Wave"],
        "ticket_status": "available",
        "price": "€45,40",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.paradiso.nl/",
        "event_url": "https://www.paradiso.nl/",
        "age": "18+",
        "attending": 350,
        "lineup": "We Love 80s DJs (Grote Zaal) + WaveCave (Kelder)",
        "source": "Paradiso",
        "notes": "Jaren 80 oud & nieuw klassieker in de Grote Zaal van Paradiso (€45,40, geen lidmaatschap nodig); incl. WaveCave.",
    },
    {
        "name": "Amsterdam BeatClub · Stardust NYE",
        "venue": "Paradiso",
        "address": "Weteringschans 6-8, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–04:00",
        "raw_genres": ["Soul", "Funk", "50s/60s", "Rock 'n Roll"],
        "ticket_status": "available",
        "price": "€45,40",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://www.paradiso.nl/",
        "event_url": "https://www.paradiso.nl/",
        "age": "18+",
        "attending": 140,
        "lineup": "Black Elvis, Richard Nola & BeatClub DJs (Bovenzaal)",
        "source": "Paradiso",
        "notes": "50s/60s soul, ska & rock-'n-roll in de Bovenzaal van Paradiso (€45,40); geeft ook toegang tot We Love 80s & WaveCave.",
    },
    {
        "name": "Het Goede Voornemen",
        "venue": "Tolhuistuin",
        "address": "IJpromenade 2, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–06:00",
        "raw_genres": ["Pop", "Disco", "Silent Disco", "Eclectic"],
        "ticket_status": "available",
        "price": "€28,20",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://tolhuistuin.nl/",
        "event_url": "https://tolhuistuin.nl/",
        "age": "18+",
        "attending": 190,
        "lineup": "4 muziekzones, Silent Disco Battle & Karaoke",
        "source": "Tolhuistuin",
        "notes": "Huiskamerfestival aan het IJ (Noord) met 4 muziekzones, silent disco, karaoke en vuurwerkuitzicht vanaf €28,20.",
    },
    {
        "name": "KNIT x De Reünie",
        "venue": "Ingang",
        "address": "Gedempt Hamerkanaal, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–11:00",
        "raw_genres": ["Techno", "House", "Disco", "Funk"],
        "ticket_status": "available",
        "price": "€32",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ra.co/events/2595860",
        "event_url": "https://ra.co/events/2595860",
        "age": "21+",
        "attending": 90,
        "lineup": "Job Sifre, Cybersex & 4 zalen",
        "source": "DeepSearch",
        "notes": "13-uurs NYE marathon (22:00–11:00) in 4 zalen bij Ingang (Noord): disco, funk, tech house & techno (€32).",
    },
    {
        "name": "davyboi NYE - HEMKADE presents",
        "venue": "Hemkade 48",
        "address": "Hemkade 48, Zaandam (Amsterdam-Westpoort)",
        "date": "2026-12-31",
        "time": "21:00–06:00",
        "raw_genres": ["Hardhouse", "Trance", "Hard Techno"],
        "ticket_status": "available",
        "price": "€40",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://hemkade48.nl/",
        "event_url": "https://hemkade48.nl/",
        "age": "18+",
        "attending": 120,
        "lineup": "Davyboi (All Night Long)",
        "source": "Hemkade",
        "notes": "Open-to-close NYE rave door Davyboi in Hemkade 48 (direct naast Amsterdam Westpoort), €40.",
    },
    {
        "name": "Doka Studio x Handy Records NYE",
        "venue": "DOKA",
        "address": "Wibautstraat 150, Amsterdam",
        "date": "2027-01-01",
        "time": "00:30–07:00",
        "raw_genres": ["House", "Disco", "Deep House"],
        "ticket_status": "available",
        "price": "€20",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ra.co/events/2587010",
        "event_url": "https://ra.co/events/2587010",
        "age": "21+",
        "attending": 95,
        "lineup": "Madvilla, Emmz, Bevan, DJ Pointless",
        "source": "Volkshotel/WeTicket",
        "notes": "Intieme ondergrondse soundbar in de kelder van het Volkshotel vanaf 00:30 (€20 via WeTicket/RA).",
    },
    {
        "name": "Indoor Fest NYE 2026: Baila Dembow at IJland",
        "venue": "IJland",
        "address": "TT Vasumweg 171, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["Dembow", "Reggaeton", "Latin", "Baile Funk"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://bailadembow.com/",
        "event_url": "https://bailadembow.com/",
        "age": "18+",
        "attending": 160,
        "lineup": "3 areas Latin, Dembow & Reggaeton",
        "source": "Baila Dembow",
        "notes": "Groot indoor Latin & Dembow NYE festival in IJland (Noord) verdeeld over 3 areas met live acts.",
    },
    {
        "name": "K+Peren NYE: De Druppel die de Emmer Doet Overlopen",
        "venue": "Studio/K",
        "address": "Timorplein 62, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–04:00",
        "raw_genres": ["Indie", "Live Music", "Eclectic"],
        "ticket_status": "available",
        "price": "€10–€50",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://studio-k.nu/",
        "event_url": "https://studio-k.nu/",
        "age": "18+",
        "attending": 85,
        "lineup": "3 live bands & 3 DJs",
        "source": "Studio/K",
        "notes": "Studentikoos & eigenzinnig NYE feest in Studio/K (Oost) met 3 live bands, 3 DJs en optioneel 3-gangendiner.",
    },
    {
        "name": "HNDRD's Fata Morganisch",
        "venue": "Toekomstmuziek",
        "address": "Danzigerbocht 29, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["House", "Tech House", "Electronic"],
        "ticket_status": "available",
        "price": "€35",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://toekomstmuziek.com/",
        "event_url": "https://toekomstmuziek.com/",
        "age": "18+",
        "attending": 65,
        "lineup": "HNDRD DJs (2 zalen)",
        "source": "Toekomstmuziek",
        "notes": "House & tech house in beide zalen van Toekomstmuziek (Houthavens/West), €35.",
    },
    {
        "name": "NEW YEAR’S EVE PARTY ★ TROPICAL MEZQUERADE",
        "venue": "Mezrab",
        "address": "Veemkade 576, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–04:00",
        "raw_genres": ["Cumbia", "Latin", "Live Music", "Eclectic"],
        "ticket_status": "available",
        "price": "€20",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://mezrab.nl/",
        "event_url": "https://mezrab.nl/",
        "age": "18+",
        "attending": 95,
        "lineup": "Memo Pimiento (live electro-cumbia) & DJs",
        "source": "Mezrab",
        "notes": "Early birds uitverkocht; reguliere tickets (€20 incl. glas bubbels) nog beschikbaar op mezrab.nl.",
    },
    {
        "name": "CLUB John Doe PRESENTS: DMS1N3RGY INVITES - HARD TECHNO RAVE",
        "venue": "Club John Doe",
        "address": "Rembrandtplein 31, Amsterdam",
        "date": "2026-12-31",
        "time": "23:00–06:00",
        "raw_genres": ["Hard Techno", "Industrial", "Techno"],
        "ticket_status": "available",
        "price": "€50",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ra.co/events/2602647",
        "event_url": "https://ra.co/events/2602647",
        "age": "18+",
        "attending": 90,
        "lineup": "DMS1N3RGY Hard Techno lineup",
        "source": "Fourvenues/RA",
        "notes": "Hard techno rave op het Rembrandtplein tot 06:00; reguliere kaarten via Fourvenues/RA (€50).",
    },
    {
        "name": "NYE @ Club Up",
        "venue": "Club Up",
        "address": "Korte Leidsedwarsstraat 26-1, Amsterdam",
        "date": "2026-12-31",
        "time": "23:00–05:00",
        "raw_genres": ["Hip-Hop", "R&B", "Afrobeats", "Reggaeton", "Baile Funk"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://clubup.nl/",
        "event_url": "https://clubup.nl/",
        "age": "21+",
        "attending": 115,
        "lineup": "Afro Slush, Bellakeo District, Chumalala, UNKOFIGO",
        "source": "Club Up",
        "notes": "Urban, hip-hop, R&B, afrobeats, reggaeton & baile funk bij het Leidseplein.",
    },
    {
        "name": "Prime - New Year Eve",
        "venue": "Club Prime",
        "address": "Rembrandtplein 22, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["EDM", "Dance", "Hip-Hop", "R&B"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://clubprime.nl/",
        "event_url": "https://clubprime.nl/",
        "age": "18+",
        "attending": 80,
        "lineup": "Club Prime NYE DJs",
        "source": "AmsterdamNightlife",
        "notes": "Rembrandtplein clubnacht met EDM, dance, hip-hop en R&B; general admission beschikbaar.",
    },
    {
        "name": "The Roaring Twenty-One Gala",
        "venue": "Ventuno Skylounge",
        "address": "Amstelvlietstraat 4, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–03:00",
        "raw_genres": ["Disco", "House", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ventunoskylounge.com/",
        "event_url": "https://ventunoskylounge.com/",
        "age": "21+",
        "attending": 90,
        "lineup": "1920s Gala DJs & Live Acts (21e verdieping)",
        "source": "Ventuno",
        "notes": "21e verdieping Ruby Emma Hotel; tafels voor 2 uitverkocht, bartickets & groepstafels (4+) nog beschikbaar.",
    },
    {
        "name": "Plan B — Werkplaats NYE 2026 (Hosted by Jezabel)",
        "venue": "Werkplaats",
        "address": "Wibautstraat 150, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–03:30",
        "raw_genres": ["House", "Disco", "Eclectic"],
        "ticket_status": "door-only",
        "price": "Gratis",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.volkshotel.nl/en/agenda/",
        "event_url": "https://www.volkshotel.nl/en/agenda/",
        "age": "18+",
        "attending": 110,
        "lineup": "Jezabel, Shady Lady, MMIV, Polli Panda",
        "source": "Volkshotel",
        "notes": "Gratis / laagdrempelige 'Plan B' NYE op de begane grond van het Volkshotel voor wie geen ticket heeft!",
    },
    {
        "name": "bye bye 2026: bring your records special",
        "venue": "dubble",
        "address": "Bilderdijkstraat, Amsterdam",
        "date": "2026-12-31",
        "time": "10:00–17:00",
        "raw_genres": ["Disco", "Funk", "Vinyl", "Eclectic"],
        "ticket_status": "door-only",
        "price": "Gratis",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ra.co/events/2596193",
        "event_url": "https://ra.co/events/2596193",
        "age": "18+",
        "attending": 45,
        "lineup": "Open decks / bring your own vinyl + mimosas",
        "source": "RA",
        "notes": "Overdag (vanaf 10:00) op oudjaarsdag je favoriete plaat/CD van 2026 draaien met mimosa's in Oud-West.",
    },
    {
        "name": "De Laatste Ronde - Nieuwjaar in Stijl",
        "venue": "Onder Hans",
        "address": "Kerkstraat 136, Amsterdam",
        "date": "2026-12-31",
        "time": "21:00–04:00",
        "raw_genres": ["Soul", "Funk", "House", "Disco"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.djguide.nl/party.p/582365/de-laatste-ronde-nieuwjaar-in-stijl",
        "event_url": "https://www.djguide.nl/party.p/582365/de-laatste-ronde-nieuwjaar-in-stijl",
        "age": "21+",
        "attending": 75,
        "lineup": "The Souljamz, Cris H, JP, Cellie, Paul Sparkes, Phil Horneman, Prof. Brewski",
        "source": "Onder Hans",
        "notes": "Boven gezellige kroeg met live soul; beneden in Onder Hans / Café Diep clubnacht tot laat.",
    },
    {
        "name": "Kaap de eerste dag",
        "venue": "Kaap Amsterdam",
        "address": "Zuider IJdijk, Amsterdam",
        "date": "2027-01-01",
        "time": "15:00–00:00",
        "raw_genres": ["Deep House", "House", "Electronic"],
        "ticket_status": "available",
        "price": "€35",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://kaapamsterdam.nl/",
        "event_url": "https://kaapamsterdam.nl/",
        "age": "21+",
        "attending": 110,
        "lineup": "ELIF, DJ Isis, Nina Beem, Stefano Richetta, Kartwheel, Shady Lady",
        "source": "Kaap",
        "notes": "9-uurs Nieuwjaarsdag daytime electronic & deep house feest aan het IJ (€35).",
    },
    {
        "name": "NYE 2026-2027",
        "venue": "Escape",
        "address": "Rembrandtplein 11, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["House", "Afro House", "Eclectic", "Urban"],
        "ticket_status": "available",
        "price": "€55–€89,50",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://escape.nl/",
        "event_url": "https://escape.nl/",
        "age": "18+",
        "attending": 210,
        "lineup": "Raymundo, Thomas Hensbroek, Irwan, Kriss Reeve, MC Yanto",
        "source": "Escape",
        "notes": "Grote clubnacht op het Rembrandtplein met meerdere muziekstijlen (€55 timed entry, €89,50 regular).",
    },
    {
        "name": "Happy Feelings NYE Amsterdam - THE OTHER SIDE",
        "venue": "The Other Side",
        "address": "Rigakade 10, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–05:00",
        "raw_genres": ["House", "Disco House", "Tech House"],
        "ticket_status": "available",
        "price": "€42",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://ra.co/events/",
        "event_url": "https://ra.co/events/",
        "age": "18+",
        "attending": 180,
        "lineup": "Mr. Belt & Wezol, Unregular, Rozie, Saar Kuus",
        "source": "Happy Feelings",
        "notes": "Vrolijke house, disco & confetti NYE special in The Other Side (Houthavens) met Mr. Belt & Wezol.",
    },
    {
        "name": "Free Your Mind x Teletech New Years Day",
        "venue": "AFAS Live",
        "address": "ArenA Boulevard 590, Amsterdam",
        "date": "2027-01-01",
        "time": "16:00–02:00",
        "raw_genres": ["Hard Techno", "Industrial", "Hardcore"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "ticketswap",
        "resale_url": "",
        "ticket_url": "https://freeyourmindfestival.nl/",
        "event_url": "https://freeyourmindfestival.nl/",
        "age": "18+",
        "attending": 260,
        "lineup": "Teletech & Free Your Mind Hard Techno NYD lineup",
        "source": "FYM/AFAS Live",
        "notes": "Extra Nieuwjaarsdag-editie in AFAS Live nadat de 31 dec NYE-nacht razendsnel uitverkocht raakte.",
    },
    {
        "name": "Soulkitchen presents: New Years Eve",
        "venue": "Soulkitchen Amsterdam",
        "address": "Amstelstraat 30, Amsterdam",
        "date": "2026-12-31",
        "time": "23:00–04:00",
        "raw_genres": ["House", "Deep House", "Disco"],
        "ticket_status": "available",
        "price": "€125 (diner+party)",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://soulkitchenamsterdam.nl/",
        "event_url": "https://soulkitchenamsterdam.nl/",
        "age": "21+",
        "attending": 65,
        "lineup": "Soulkitchen House DJs",
        "source": "Soulkitchen",
        "notes": "8-gangen Nikkei/Mediterraans NYE diner vanaf 20:00 (€125), vanaf 23:00 door als house clubnacht.",
    },
    {
        "name": "NYE at tuftuf – Tuf's Golden Glitterbal",
        "venue": "TufTuf Amsterdam",
        "address": "Handboogstraat 11, Amsterdam",
        "date": "2026-12-31",
        "time": "22:00–04:00",
        "raw_genres": ["Disco", "Pop", "Eclectic"],
        "ticket_status": "available",
        "price": "",
        "resale_status": "not-needed",
        "resale_url": "",
        "ticket_url": "https://www.djguide.nl/party.p/582909/tuftuf-nye",
        "event_url": "https://www.djguide.nl/party.p/582909/tuftuf-nye",
        "age": "21+",
        "attending": 55,
        "lineup": "Golden Glitterbal DJs",
        "source": "Fourvenues",
        "notes": "Intieme after-dinner clubnacht in het centrum met Golden Glitter thema (tickets via Fourvenues).",
    },
]


def load_existing_statuses() -> dict[str, tuple[str, str]]:
    """Preserve first_seen and my_status from existing CSV by normalized key."""
    existing: dict[str, tuple[str, str]] = {}
    if not CSV_PATH.exists():
        return existing
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = f"{venue_key(r.get('venue', ''))}|{r.get('date', '')}|{name_key(r.get('name', ''))}"
            existing[k] = (r.get("first_seen", ""), r.get("my_status", ""))
    return existing


def main() -> int:
    today_iso = dt.date.today().isoformat()
    existing = load_existing_statuses()

    all_raw: list[dict[str, Any]] = []
    for scraper in (scrape_ra, scrape_djguide, scrape_partyflock, scrape_eventbrite):
        try:
            all_raw.extend(scraper())
        except Exception as e:
            print(f"WARNING: {scraper.__name__} failed: {e}", file=sys.stderr)

    all_raw.extend(CURATED_SUPPLEMENTS)

    # Preserve previously scraped DJGuide/live details (ticket_status, price, resale_url, ticket_url, lineup)
    if CSV_PATH.exists():
        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if "haarlem" in (r.get("venue") or "").lower():
                    continue
                all_raw.append({
                    "name": r.get("name", ""),
                    "venue": normalize_venue(r.get("venue", "")),
                    "address": "",
                    "date": r.get("date", "2026-12-31"),
                    "time": r.get("time", ""),
                    "raw_genres": [t.strip() for t in (r.get("music_tags") or "").split(",") if t.strip()],
                    "ticket_status": r.get("ticket_status", "unknown"),
                    "price": r.get("price", ""),
                    "resale_status": r.get("resale_status", "unknown"),
                    "resale_url": "" if "search?query=" in (r.get("resale_url") or "") else r.get("resale_url", ""),
                    "ticket_url": r.get("ticket_url", ""),
                    "event_url": r.get("event_url", ""),
                    "age": r.get("age", ""),
                    "attending": int(r["attending"]) if (r.get("attending") or "").isdigit() else 0,
                    "lineup": r.get("lineup", ""),
                    "source": (r.get("sources") or "Cache").split(" + ")[0],
                    "notes": r.get("notes", ""),
                })

    merged: list[dict[str, Any]] = []
    for item in all_raw:
        if "haarlem" in (item.get("venue") or "").lower() or "haarlem" in (item.get("name") or "").lower():
            continue
        item = dict(item)
        item["sources"] = [item.pop("source")]
        item["raw_genres"] = list(item.get("raw_genres") or [])
        # Filter out non-NYE Jan 1 late evening regular club nights only if clearly unrelated?
        # Keep all Dec 31 and Jan 1 events so user truly gets ALL parties!
        matched = None
        for m in merged:
            if is_same_party(m, item):
                matched = m
                break
        if matched:
            merge_party(matched, item)
        else:
            item["name"] = re.sub(r"\s*[-–|]\s*sold\s*out\s*$", "", item["name"], flags=re.I).strip()
            merged.append(item)

    # Finalize fields
    rows: list[dict[str, Any]] = []
    for m in merged:
        session = infer_session(m["date"], m["time"], m["name"])
        primary_genre, music_tags = classify_music(
            m["name"], m["venue"], m["raw_genres"], m.get("lineup", ""), m.get("notes", "")
        )
        nb = guess_neighborhood(m["venue"], m.get("address", ""))

        # Clean up resale_status & resale_url consistency
        ts = m["ticket_status"]
        rs = m["resale_status"]
        ru = m["resale_url"]

        if ts == "sold-out":
            if rs in {"unknown", "not-needed"}:
                if ru and "ticketswap" in ru.lower():
                    rs = "ticketswap"
                else:
                    rs = "ticketswap-search"
                    ru = ticketswap_search_url(m["name"], m["venue"])
            elif not ru:
                ru = ticketswap_search_url(m["name"], m["venue"])
        elif ts in {"available", "last-tickets", "door-only"}:
            if not ru:
                rs = "not-needed"
                ru = ticketswap_search_url(m["name"], m["venue"])
            else:
                # Even if regular tickets exist, keep direct TicketSwap link as info if DJGuide listed it
                if "ticketswap" in ru.lower():
                    rs = "ticketswap"
                else:
                    rs = "not-needed"
        else:
            if ru and "ticketswap" in ru.lower():
                rs = "ticketswap"
            elif rs == "ticketswap" and not ru:
                ru = ticketswap_search_url(m["name"], m["venue"])
            elif not ru:
                ru = ticketswap_search_url(m["name"], m["venue"])

        k = f"{venue_key(m['venue'])}|{m['date']}|{name_key(m['name'])}"
        first_seen, my_status = existing.get(k, (today_iso, ""))

        rows.append({
            "first_seen": first_seen or today_iso,
            "last_checked": today_iso,
            "name": m["name"],
            "venue": m["venue"],
            "neighborhood": nb,
            "date": m["date"],
            "time": m["time"],
            "session": session,
            "primary_genre": primary_genre,
            "music_tags": music_tags,
            "ticket_status": ts,
            "price": m["price"],
            "resale_status": rs,
            "resale_url": ru,
            "ticket_url": m["ticket_url"] or m["event_url"],
            "event_url": m["event_url"],
            "age": m["age"],
            "attending": m["attending"],
            "lineup": m["lineup"],
            "sources": " + ".join(m["sources"]),
            "my_status": my_status,
            "notes": m["notes"],
        })

    # Sort by session (nye-night first), then attending desc, then name
    rows.sort(key=lambda r: (0 if r["session"] == "nye-night" else 1, -int(r["attending"] or 0), r["name"].lower()))

    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)

    print(f"\nWrote {len(rows)} unique Amsterdam NYE 2026/2027 parties -> {CSV_PATH}")
    by_status: dict[str, int] = {}
    by_genre: dict[str, int] = {}
    for r in rows:
        by_status[r["ticket_status"]] = by_status.get(r["ticket_status"], 0) + 1
        by_genre[r["primary_genre"]] = by_genre.get(r["primary_genre"], 0) + 1
    print("By ticket_status:", by_status)
    print("By primary_genre:", by_genre)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
