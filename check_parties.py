"""Check parties.csv for duplicate parties (inspired by JobFinder/check_tracker.py).

Usage:
  python3 check_parties.py
Exit code 0 = no duplicates, 1 = duplicates found.
"""
from __future__ import annotations

import csv
import difflib
import pathlib
import re
import sys

CSV_PATH = pathlib.Path(__file__).resolve().parent / "parties.csv"

KNOWN_DISTINCT: list[tuple[str, str, str]] = [
    # (venue, name1, name2) confirmed distinct parties in the same venue/session
    ("Paradiso", "We Love 80s Oud & Nieuw", "Amsterdam BeatClub · Stardust NYE"),
    ("Paradiso", "We Love 80s · Oud & Nieuw", "Amsterdam BeatClub · Stardust NYE"),
    ("Paradiso", "We Love 80s · Oud & Nieuw", "Wavecave"),
    ("Paradiso", "Amsterdam BeatClub · Stardust NYE", "Wavecave"),
    ("Hard Rock Cafe Amsterdam", "New Year's Eve | Dinner & Party", "New Years Party"),
]

STOPWORDS = {"nye", "new", "year", "years", "eve", "oud", "nieuw", "amsterdam", "2026", "2027", "the", "and", "en", "at", "x", "by"}


def norm_venue(v: str) -> str:
    v = v.lower()
    v = re.sub(r"\(.*?\)", " ", v)
    v = re.sub(r"\bamsterdam\b|\bclub\b|\bterrein\b|\bthe\b", " ", v)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", v).split())


def norm_name(n: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", n.lower()).split())


def name_words(n: str) -> set[str]:
    return {w for w in norm_name(n).split() if w not in STOPWORDS and len(w) >= 3}


def url_key(u: str) -> str:
    u = (u or "").strip().lower()
    if not u:
        return ""
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = re.split(r"[?#]", u)[0]
    return u.rstrip("/")


def is_known_distinct(venue: str, n1: str, n2: str) -> bool:
    nv = norm_venue(venue)
    pair = {norm_name(n1), norm_name(n2)}
    for dv, a, b in KNOWN_DISTINCT:
        if norm_venue(dv) == nv and {norm_name(a), norm_name(b)} == pair:
            return True
    return False


def find_duplicates(rows: list[dict[str, str]]) -> list[tuple[int, int, str]]:
    dups: list[tuple[int, int, str]] = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            ua, ub = url_key(a.get("event_url", "")), url_key(b.get("event_url", ""))
            reason = None
            hub_urls = (
                "/programma", "gashouder.nl", "radion.amsterdam", "thuishaven.nl",
                "vunzigedeuntjes.nl", "iamsterdam.com", "ticketswap.com/search",
                "paradiso.nl", "volkshotel.nl/en/agenda", "theloftamsterdam.com",
            )
            if ua and ua == ub and not any(ua.endswith(h) or h in ua for h in hub_urls):
                reason = "same event_url"
            elif norm_venue(a["venue"]) == norm_venue(b["venue"]) and a["session"] == b["session"]:
                if is_known_distinct(a["venue"], a["name"], b["name"]):
                    continue
                na, nb = norm_name(a["name"]), norm_name(b["name"])
                wa, wb = name_words(a["name"]), name_words(b["name"])
                if na == nb:
                    reason = "same venue, session, and name"
                elif wa and wb and (wa <= wb or wb <= wa):
                    reason = "same venue & session, one name contains the other"
                elif difflib.SequenceMatcher(None, na, nb).ratio() >= 0.85:
                    reason = "same venue & session, nearly identical name"
            if reason:
                dups.append((i + 2, j + 2, reason))
    return dups


def main() -> int:
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    dups = find_duplicates(rows)
    if not dups:
        print(f"parties.csv: {len(rows)} rows, no duplicates")
        return 0
    print(f"parties.csv: {len(dups)} possible duplicate pair(s):")
    for la, lb, reason in dups:
        a, b = rows[la - 2], rows[lb - 2]
        print(f"  line {la} [{a['date']} {a['session']}] {a['venue']} | {a['name']}")
        print(f"  line {lb} [{b['date']} {b['session']}] {b['venue']} | {b['name']}")
        print(f"    -> {reason}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
