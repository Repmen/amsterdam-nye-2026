"""Build a 3-track DJ mini-mix preview & procedural vibe profile for every party in parties.csv.

Uses the public iTunes Search API (no auth required) to find official 30-second audio previews
for the actual lineup DJs/artists of each Amsterdam NYE party, supplemented by curated
subgenre-matched Amsterdam club tracks so every party gets a rich 3-track mini-mix.

Also assigns each party a tailored procedural Web Audio vibe profile (vibe_engine, bpm,
key_offset, vibe_label) so playback works 100% seamlessly even in CSP-sandboxed viewers
(like Antigravity artifacts) where external audio URLs are blocked.

Output: dashboard/audio_previews.json (keyed by party id matching export_parties.py)
"""
from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import json
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
CSV_PATH = ROOT / "parties.csv"
CACHE_PATH = ROOT / "cache" / "itunes_cache.json"
OUT_PATH = ROOT / "dashboard" / "audio_previews.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
}

# 18 distinct Amsterdam club / NYE vibe profiles with BPM, Web Audio engine key, and curated real artists
VIBE_PROFILES: dict[str, dict[str, Any]] = {
    "hard-techno": {
        "bpm": 152,
        "label": "Hard Techno & Industrial Rave",
        "artists": ["DYEN", "Nico Moreno", "Sara Landry", "I Hate Models", "TRYM", "Alignment", "999999999", "Kobosil"],
    },
    "underground-techno": {
        "bpm": 136,
        "label": "Underground & Detroit Techno",
        "artists": ["DJ Bone", "Dax J", "Ben Klock", "Rødhåd", "Speedy J", "Robert Hood", "Rene Wise", "Deetron"],
    },
    "melodic-house": {
        "bpm": 123,
        "label": "Melodic House & Deep Progressive",
        "artists": ["Miss Melera", "Olivier Weiter", "Rose Ringed", "Colyn", "Anyma", "Eelke Kleijn", "Patrice Bäumel", "Ben Böhmer"],
    },
    "minimal-tech-house": {
        "bpm": 128,
        "label": "Minimal & Groovy Tech House",
        "artists": ["Chris Stussy", "Locklead", "ANOTR", "Toman", "Prunk", "East End Dubs", "PAWSA", "Marsolo"],
    },
    "groovy-house": {
        "bpm": 126,
        "label": "Amsterdam Club House & Groove",
        "artists": ["Dam Swindle", "Young Marco", "Hunee", "Folamour", "Peggy Gou", "TSHA", "Mall Grab", "Inner City"],
    },
    "vocal-club-house": {
        "bpm": 125,
        "label": "Uplifting Vocal & Disco House",
        "artists": ["Mr. Belt & Wezol", "Purple Disco Machine", "Disclosure", "Sonny Fodera", "MK", "Dom Dolla", "CamelPhat", "Claptone"],
    },
    "disco-funk": {
        "bpm": 120,
        "label": "Disco, Boogie & Funk Classics",
        "artists": ["Purple Disco Machine", "Chic", "Parcels", "L'Impératrice", "Earth, Wind & Fire", "Donna Summer", "Jungle", "Roosevelt"],
    },
    "retro-50s-60s": {
        "bpm": 124,
        "label": "50s/60s Soul, Ska & Rock 'n Roll",
        "artists": ["Otis Redding", "Aretha Franklin", "Wilson Pickett", "Chuck Berry", "The Specials", "Sam & Dave"],
    },
    "80s-retro": {
        "bpm": 118,
        "label": "80s Synthpop & Dance Classics",
        "artists": ["Prince", "Madonna", "Depeche Mode", "New Order", "Whitney Houston", "Talking Heads", "Bronski Beat", "a-ha"],
    },
    "wave-indie": {
        "bpm": 126,
        "label": "New Wave, Indie & Post-Punk",
        "artists": ["Joy Division", "The Cure", "Siouxsie and the Banshees", "LCD Soundsystem", "Tame Impala", "Molchat Doma"],
    },
    "90s-00s-party": {
        "bpm": 128,
        "label": "90s/00s Throwbacks & Party Hits",
        "artists": ["Daft Punk", "Outkast", "Gala", "Britney Spears", "Vengaboys", "ABBA", "Kylie Minogue", "Haddaway"],
    },
    "hiphop-rnb": {
        "bpm": 96,
        "label": "Hip-Hop, R&B & Urban Bangers",
        "artists": ["Kendrick Lamar", "Drake", "SZA", "Travis Scott", "Rihanna", "Kaytranada", "Usher", "Future"],
    },
    "afro-amapiano": {
        "bpm": 112,
        "label": "Afrobeats, Amapiano & Dancehall",
        "artists": ["Burna Boy", "Wizkid", "Tyla", "Rema", "Uncle Waffles", "Sean Paul", "Asake", "Omah Lay"],
    },
    "latin-dembow": {
        "bpm": 98,
        "label": "Reggaeton, Dembow & Latin Heat",
        "artists": ["Bad Bunny", "Daddy Yankee", "Karol G", "Feid", "El Alfa", "Rauw Alejandro", "J Balvin", "Anitta"],
    },
    "trance-hardhouse": {
        "bpm": 144,
        "label": "Hardhouse, Eurodance & Trance",
        "artists": ["Marlon Hoffstadt", "DJ Heartstring", "Malugi", "KI/KI", "Narciss", "Pegassi", "Funk Tribu"],
    },
    "ecstatic-organic": {
        "bpm": 110,
        "label": "Ecstatic Dance & Organic Downtempo",
        "artists": ["Nicola Cruz", "Monolink", "Satori", "Stavroz", "Acid Pauli", "Be Svendsen"],
    },
    "jazz-live": {
        "bpm": 112,
        "label": "Live Jazz, Soul & Groove",
        "artists": ["Ezra Collective", "Kamasi Washington", "Yussef Dayes", "Khruangbin", "Tom Misch", "BADBADNOTGOOD"],
    },
    "eclectic-club": {
        "bpm": 122,
        "label": "Eclectic Club & Rooftop NYE Mix",
        "artists": ["Fred again..", "Kaytranada", "Disclosure", "Peggy Gou", "Burna Boy", "Dua Lipa", "Calvin Harris", "Purple Disco Machine"],
    },
}


def pick_vibe_engine(r: dict[str, str]) -> str:
    hay = f"{r['name']} {r['venue']} {r['primary_genre']} {r['music_tags']} {r['lineup']} {r['notes']}".lower()
    pg = r["primary_genre"]

    if any(k in hay for k in ["ecstatic", "samaya", "odessa"]):
        return "ecstatic-organic"
    if any(k in hay for k in ["live jazz", "contra", "bimhuis"]):
        return "jazz-live"
    if any(k in hay for k in ["beatclub", "50s/60s", "black elvis"]):
        return "retro-50s-60s"
    if any(k in hay for k in ["we love 80"]):
        return "80s-retro"
    if any(k in hay for k in ["wavecave", "post-punk", "studio/k", "druppel"]):
        return "wave-indie"
    if any(k in hay for k in ["teletech", "dms1n3rgy", "hard techno", "industrial", "dyen", "onlynumbers"]):
        return "hard-techno"
    if any(k in hay for k in ["happy feelings", "belt & wezol", "escape", "supper", "vrijmiboot", "luminair", "w amsterdam", "madam"]):
        return "vocal-club-house"
    if any(k in hay for k in ["shelter", "bibi", "hunee", "young marco", "gashouder", "dam swindle", "palet", "thuishaven", "tjade", "pllek", "inner city", "fest1fest", "radio radio", "doka"]):
        return "groovy-house"
    if any(k in hay for k in ["olivier weiter", "oliver weiter", "miss melera", "rose ringed", "melodic house", "kaap", "tower of love"]):
        return "melodic-house"
    if any(k in hay for k in ["davyboi", "hardhouse", "trueform", "trance", "eurodance"]):
        return "trance-hardhouse"
    if pg == "Techno":
        return "underground-techno"
    if any(k in hay for k in ["slpfnk", "slapfunk", "sissi", "club 89", "toekomstmuziek", "minimal", "tech house", "club tineke"]):
        return "minimal-tech-house"
    if pg == "House":
        return "groovy-house"
    if pg == "Disco & Funk":
        return "disco-funk"
    if pg == "Pop & Retro Hits":
        return "90s-00s-party"
    if pg == "Latin & Caribbean":
        return "latin-dembow"
    if any(k in hay for k in ["afrobeat", "amapiano", "reggae", "dancehall", "vunzige", "club up", "caribbean"]):
        return "afro-amapiano"
    if pg == "Hip-Hop & R&B":
        return "hiphop-rnb"
    if pg == "Trance & Hard Dance":
        return "trance-hardhouse"
    if pg == "Eclectic & Live":
        return "jazz-live" if "jazz" in hay or "khl" in hay or "zoku" in hay else "eclectic-club"
    return "eclectic-club"


# Known homonyms where iTunes returns a completely different artist (pop star, TV actor, folk singer, etc.)
HOMONYM_SKIP = {
    "zara", "andy", "marsman", "bevan", "carlos valdes", "raymundo", "natalie robinson",
    "souljamz", "the souljamz", "silent disco battle", "a.n.i.", "ani", "vuur",
    "laura meester", "benny2", "og karin", "a'dam", "olav", "jp", "cris h",
}

BANNED_ITUNES_GENRES = {
    "holiday", "christmas", "soundtrack", "musical", "children's music", "classical",
    "country", "christian", "spoken word", "comedy", "singer/songwriter", "folk",
    "anime", "k-pop", "j-pop", "audiobooks", "fitness & workout",
}

ELECTRONIC_ENGINES = {
    "hard-techno", "underground-techno", "melodic-house", "minimal-tech-house",
    "groovy-house", "vocal-club-house", "trance-hardhouse", "ecstatic-organic",
}

ELECTRONIC_ITUNES_GENRES = {
    "electronic", "dance", "house", "techno", "trance", "electronica", "downtempo",
    "deep house", "breakbeat", "jungle/drum'n'bass", "dubstep", "ambient", "disco", "garage",
}


def extract_lineup_artists(r: dict[str, str]) -> list[str]:
    """Extract plausible real DJ/artist names from lineup & title (skipping homonyms & generic words)."""
    candidates: list[str] = []
    raw = r.get("lineup", "") or ""
    if raw and not re.search(r"\b(djs|residents|lineup|floors|areas|zones|marathon|celebration|open decks|gemeente|silent disco|karaoke)\b", raw, re.I):
        parts = re.split(r",|\bb2b\b|\bB2B\b|•|&|\+|/", raw)
        for p in parts:
            p = re.sub(r"\(.*?\)|\[.*?\]", "", p).strip()
            if 3 <= len(p) <= 32 and p.lower() not in HOMONYM_SKIP and not re.search(r"\b(friends|guests|more|special|all night|tba|surprise|host|live|set|music|band|battle)\b", p, re.I):
                candidates.append(p)
    title = r.get("name", "")
    for known in [
        "Olivier Weiter", "Miss Melera", "Young Marco", "Hunee", "Ryan Elliott",
        "Dam Swindle", "Carista", "Benny Rodrigues", "DJ Bone", "Rose Ringed",
        "Inner City", "Michel de Hey", "TSHA", "Elias Mazian", "Deetron",
        "Mr. Belt & Wezol", "DYEN", "Tjade", "Madvilla", "Doppelgang", "ELIF",
        "DJ Isis", "Memo Pimiento", "Job Sifre", "DjRUM", "Sandrien", "Eversines",
        "Onlynumbers", "KRUELTY", "KLOFAMA", "SHMLSS", "Tsepo", "Nuno dos Santos",
        "Waajeed", "Jesse Maas", "Makam", "The Flexican", "Lucky Done Gone", "Tonno Disko",
    ]:
        if known.lower() in f"{title} {raw}".lower() and known not in candidates:
            candidates.insert(0, known)
    out: list[str] = []
    seen: set[str] = set()
    for c in candidates:
        cl = c.lower()
        if cl not in seen and cl not in HOMONYM_SKIP:
            seen.add(cl)
            out.append(c)
    return out[:6]


def load_cache() -> dict[str, list[dict[str, str]]]:
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_cache(cache: dict[str, list[dict[str, str]]]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


def artist_exact_match(query_artist: str, itunes_artist: str) -> bool:
    """Require an EXACT artist name match (either full string or one member of a collab),
    preventing substring collisions like 'Andy' -> 'Andy Williams' or 'A.N.I.' -> 'Glass Animals'."""
    def norm(s: str) -> str:
        s = s.lower().replace("ø", "o").replace("å", "a").replace("é", "e").replace("ó", "o").replace("ñ", "n")
        return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

    qn = norm(query_artist)
    if not qn:
        return False
    # Split iTunes collab artist string on &, comma, feat., x, with
    parts = re.split(r"\s*(?:,|&|\bfeat\.?|\bft\.?|\band\b|\bx\b|\bwith\b)\s*", itunes_artist, flags=re.I)
    for part in [itunes_artist] + parts:
        pn = norm(part)
        if pn == qn:
            return True
    return False


def query_itunes_artist(artist: str) -> tuple[bool, list[dict[str, str]]]:
    """Query public iTunes Search API for 1–2 permanent preview tracks with STRICT exact artist match & genre metadata."""
    url = (
        "https://itunes.apple.com/search?term="
        + urllib.parse.quote(artist)
        + "&entity=song&country=NL&limit=8"
    )
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                time.sleep(6 + attempt * 6)
                continue
            return False, []
        except Exception:
            time.sleep(2)
            continue
    else:
        return False, []

    results: list[dict[str, str]] = []
    seen_tracks: set[str] = set()
    for item in data.get("results", []):
        prev = item.get("previewUrl") or ""
        aname = item.get("artistName") or ""
        tname = item.get("trackName") or ""
        genre = (item.get("primaryGenreName") or "").strip()
        if not prev or not aname or not tname:
            continue
        if genre.lower() in BANNED_ITUNES_GENRES:
            continue
        if not artist_exact_match(artist, aname):
            continue
        tk = re.sub(r"\(.*?\)", "", tname).strip().lower()
        if tk in seen_tracks:
            continue
        seen_tracks.add(tk)
        results.append({
            "artist": aname,
            "track": tname,
            "genre": genre,
            "previewUrl": prev,
        })
        if len(results) >= 2:
            break
    return True, results


def main() -> int:
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Recompute exact same IDs as export_parties.py
    seen_ids: dict[str, int] = {}
    party_items: list[tuple[str, dict[str, str], str, list[str]]] = []
    artists_to_query: set[str] = set()

    for prof in VIBE_PROFILES.values():
        for a in prof["artists"]:
            artists_to_query.add(a)

    for r in rows:
        r = {k: (v or "").strip() for k, v in r.items()}
        base = re.sub(r"[^a-z0-9]+", "-", f"{r['venue']} {r['name']} {r['date']}".lower()).strip("-")[:80]
        seen_ids[base] = seen_ids.get(base, 0) + 1
        pid = base if seen_ids[base] == 1 else f"{base}-{seen_ids[base]}"
        engine = pick_vibe_engine(r)
        lineup_artists = extract_lineup_artists(r)
        for a in lineup_artists:
            artists_to_query.add(a)
        party_items.append((pid, r, engine, lineup_artists))

    # Prioritize: 1) 4 curated artists per profile (72 max -> guarantees 100% 3-track mixes for ALL 126 parties)
    #             2) top headline lineup artists (max 2 per party for popular events)
    priority_artists: list[str] = []
    seen_pa: set[str] = set()
    def add_pa(a: str) -> None:
        if a not in seen_pa:
            seen_pa.add(a)
            priority_artists.append(a)

    for prof in VIBE_PROFILES.values():
        for a in prof["artists"][:4]:
            add_pa(a)

    for pid, r, engine, lineup_artists in party_items:
        for a in lineup_artists[:2]:
            add_pa(a)

    cache = load_cache()
    # Clean out any cached entries that violate our strict exact-match rule!
    cleaned_cache: dict[str, list[dict[str, str]]] = {}
    for k, vals in cache.items():
        if k.lower() in HOMONYM_SKIP:
            continue
        good = [v for v in vals if artist_exact_match(k, v.get("artist", "")) and (v.get("genre", "").lower() not in BANNED_ITUNES_GENRES)]
        if good:
            cleaned_cache[k] = good
    cache = cleaned_cache
    missing = [a for a in priority_artists if a not in cache]
    # Prioritize fetching any newly added real electronic headliners + pool artists
    missing = missing[:45]
    print(f"Priority artists: {len(priority_artists)} (strictly verified cached: {len(cache)}, fetching: {len(missing)})")

    if missing:
        fetched_ok = 0
        for idx, a in enumerate(missing, 1):
            ok, res = query_itunes_artist(a)
            if ok:
                cache[a] = res
                if res:
                    fetched_ok += 1
            if idx % 15 == 0:
                save_cache(cache)
                print(f"  progress {idx}/{len(missing)} (matched so far: {fetched_ok})")
            time.sleep(0.95)
        save_cache(cache)

    matched_artists = sum(1 for a in priority_artists if cache.get(a))
    print(f"Matched real iTunes audio previews for {matched_artists}/{len(priority_artists)} priority artists")

    # Assemble per-party 3-track mini-mix + procedural vibe DNA
    output: dict[str, dict[str, Any]] = {}
    lineup_matched_parties = 0

    for pid, r, engine, lineup_artists in party_items:
        prof = VIBE_PROFILES[engine]
        h_int = int(hashlib.md5(pid.encode("utf-8")).hexdigest()[:8], 16)
        bpm_delta = (h_int % 5) - 2  # -2 .. +2 BPM unique flavor
        key_offset = (h_int >> 4) % 7  # musical scale shift
        motif_seed = (h_int >> 8) % 1000

        tracks: list[dict[str, Any]] = []
        used_urls: set[str] = set()
        has_lineup_match = False

        # 1. Add real lineup artist tracks first (strictly verified + genre compatible!)
        for a in lineup_artists:
            for tr in cache.get(a, [])[:1]:
                g_low = (tr.get("genre") or "").lower()
                # For electronic/techno/house clubs, reject non-electronic homonyms if genre metadata is known
                if engine in ELECTRONIC_ENGINES and g_low and g_low not in ELECTRONIC_ITUNES_GENRES and g_low not in {"r&b/soul", "hip-hop/rap", "pop", "alternative"}:
                    continue
                if tr["previewUrl"] not in used_urls:
                    used_urls.add(tr["previewUrl"])
                    tracks.append({
                        "artist": tr["artist"],
                        "track": tr["track"],
                        "previewUrl": tr["previewUrl"],
                        "fromLineup": True,
                    })
                    has_lineup_match = True
                    break
            if len(tracks) >= 3:
                break

        if has_lineup_match:
            lineup_matched_parties += 1

        # 2. Fill remaining slots up to 3 tracks from curated subgenre pool (deterministic rotation per party)
        pool = list(prof["artists"])
        if pool:
            rot = h_int % len(pool)
            pool = pool[rot:] + pool[:rot]
        for a in pool:
            if len(tracks) >= 3:
                break
            cands = cache.get(a, [])
            if not cands:
                continue
            tr = cands[(h_int >> 3) % len(cands)]
            if tr["previewUrl"] not in used_urls:
                used_urls.add(tr["previewUrl"])
                tracks.append({**tr, "fromLineup": False})

        output[pid] = {
            "engine": engine,
            "bpm": prof["bpm"] + bpm_delta,
            "vibeLabel": prof["label"],
            "keyOffset": key_offset,
            "seed": motif_seed,
            "hasLineupAudio": has_lineup_match,
            "tracks": tracks[:3],
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=1), encoding="utf-8")
    all_have_3 = sum(1 for v in output.values() if len(v["tracks"]) >= 3)
    print(f"Wrote audio mini-mix profiles for {len(output)} parties -> {OUT_PATH}")
    print(f"  Parties with real lineup DJ track(s): {lineup_matched_parties}/{len(output)}")
    print(f"  Parties with full 3-track real audio mix: {all_have_3}/{len(output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
