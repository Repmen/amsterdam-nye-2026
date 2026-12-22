"""Live ticket availability & resale verifier for parties.csv (inspired by JobFinder/check_open.py).

Usage:
  python3 check_tickets.py          # report only
  python3 check_tickets.py --apply  # update ticket_status, resale_status, price, last_checked in parties.csv
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import pathlib
import re
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
CSV_PATH = ROOT / "parties.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
}

SOLD_OUT_PATTERNS = [
    r"\buitverkocht\b",
    r"\bsold\s*out\b",
    r"alle\s+(?:kaarten|tickets)\s+zijn\s+(?:helaas\s+)?verkocht",
    r"geen\s+(?:kaarten|tickets)\s+meer\s+beschikbaar",
    r"no\s+tickets\s+(?:currently\s+)?available",
    r"\"availability\"\s*:\s*\"https?://schema\.org/SoldOut\"",
    r"\"isSoldOut\"\s*:\s*true",
    r"\"sold_out\"\s*:\s*true",
]

LAST_TICKETS_PATTERNS = [
    r"final\s*(?:release|tickets|wave|phase)",
    r"last\s*(?:tickets|few\s*tickets|chance|release)",
    r"laatste\s*(?:kaarten|tickets|fase)",
    r"bijna\s*uitverkocht",
    r"almost\s*sold\s*out",
    r"\"availability\"\s*:\s*\"https?://schema\.org/LimitedAvailability\"",
]

AVAILABLE_PATTERNS = [
    r"\"availability\"\s*:\s*\"https?://schema\.org/InStock\"",
    r"\bbuy\s*tickets?\b",
    r"\bkoop\s*tickets?\b",
    r"\bbestel\s*(?:tickets?|kaarten)\b",
    r"in\s*winkelwagen|add\s*to\s*cart|order\s*tickets",
    r"regular\s*ticket|early\s*bird|group\s*ticket|door\s*ticket",
]

WAITLIST_PATTERNS = [
    r"\bwachtlijst\b",
    r"\bwaitlist\b",
    r"waiting\s*list",
    r"notify\s*me\s*when\s*tickets",
]

OFFICIAL_RESALE_PATTERNS = [
    r"official\s*resale",
    r"offici[eë]le\s*(?:doorverkoop|resale)",
    r"ra\s*resale",
    r"resale\s*tickets",
]


def check_one(row: dict[str, str]) -> tuple[dict[str, str], str, str, str, str]:
    """Return (row, new_ticket_status, new_resale_status, new_resale_url, note)."""
    url = (row.get("ticket_url") or row.get("event_url") or "").strip()
    cur_ts = row.get("ticket_status", "unknown")
    cur_rs = row.get("resale_status", "unknown")
    cur_ru = row.get("resale_url", "")

    if not url or not url.startswith("http"):
        return (row, cur_ts, cur_rs, cur_ru, "no-url")
    # Skip RA/DJGuide/Eventbrite (already verified via structured API/JSON-LD) and multi-event club homepages
    if ("ra.co/" in url or "djguide.nl/" in url or "eventbrite." in url) and cur_ts != "unknown":
        return (row, cur_ts, cur_rs, cur_ru, "api-verified")
    if any(u in url for u in ("theloftamsterdam.com", "paradiso.nl", "volkshotel.nl", "radion.amsterdam", "iamsterdam.com", "ticketswap.com/search")):
        return (row, cur_ts, cur_rs, cur_ru, "hub-page")

    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            final_url = resp.geturl()
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        return (row, cur_ts, cur_rs, cur_ru, f"fetch-skip:{type(e).__name__}")

    # Strip scripts except JSON-LD / hydration data; examine text & schema.org markers
    text_clean = re.sub(r"<style.*?</style>", " ", html, flags=re.S | re.I)
    main_html = text_clean[:120000]

    # Check direct TicketSwap link on official shop page
    ts_links = re.findall(r"https?://(?:www\.)?ticketswap\.[a-z]+/event/[^\s\"'<>?]+", main_html, re.I)
    new_ru = cur_ru
    new_rs = cur_rs
    if ts_links and "ticketswap.com/search" in (cur_ru or ""):
        new_ru = ts_links[0]
        new_rs = "ticketswap"
    elif ts_links and not cur_ru:
        new_ru = ts_links[0]
        new_rs = "ticketswap"

    # Evaluate signals
    # Check if ALL tiers sold out vs only early bird sold out:
    has_schema_soldout = bool(re.search(r"schema\.org/SoldOut", main_html, re.I))
    has_schema_instock = bool(re.search(r"schema\.org/InStock", main_html, re.I))
    has_last = any(re.search(p, main_html, re.I) for p in LAST_TICKETS_PATTERNS)
    has_waitlist = any(re.search(p, main_html, re.I) for p in WAITLIST_PATTERNS)
    has_official_resale = any(re.search(p, main_html, re.I) for p in OFFICIAL_RESALE_PATTERNS)

    # Visible text only for sold-out phrase check (avoid JS bundle strings like "Sold out" templates)
    visible = re.sub(r"<script.*?</script>", " ", main_html, flags=re.S | re.I)
    visible = re.sub(r"<[^>]+>", " ", visible)
    visible = " ".join(visible.split())

    # If page says "Early Bird - Sold Out" AND "Regular - Available", it's NOT sold out!
    vis_soldout = bool(re.search(r"\b(uitverkocht|sold\s*out|alle\s+tickets\s+zijn\s+verkocht)\b", visible, re.I))
    vis_buy = bool(re.search(r"\b(regular\s*ticket|phase\s*[234]|late\s*ticket|final\s*ticket|koop\s*tickets|bestel\s*tickets|in\s*winkelwagen)\b", visible, re.I))

    new_ts = cur_ts
    note = "unchanged"

    if has_schema_soldout and not has_schema_instock:
        new_ts = "sold-out"
        note = "schema:SoldOut"
    elif has_schema_instock:
        new_ts = "last-tickets" if has_last else "available"
        note = "schema:InStock" + ("+last" if has_last else "")
    elif cur_ts == "sold-out":
        # Keep confirmed sold-out from DJGuide/RA unless schema explicitly says InStock
        note = "kept-sold-out"
    elif vis_soldout and not vis_buy:
        new_ts = "sold-out"
        note = "visible:sold-out"
    elif has_last:
        new_ts = "last-tickets"
        note = "visible:last-tickets"
    elif vis_buy and cur_ts == "unknown":
        new_ts = "available"
        note = "visible:available"

    # Update resale status based on findings
    if new_ts == "sold-out":
        if new_rs not in {"ticketswap", "ra-resale"}:
            if ts_links:
                new_rs = "ticketswap"
            elif has_official_resale:
                new_rs = "official-resale"
                if not new_ru or "search?query=" in new_ru:
                    new_ru = final_url
            elif has_waitlist:
                new_rs = "waitlist"
            else:
                new_rs = "ticketswap-search"
    elif new_ts in {"available", "last-tickets", "door-only"}:
        if new_rs not in {"ticketswap", "ra-resale"}:
            new_rs = "not-needed"

    return (row, new_ts, new_rs, new_ru, note)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check live ticket availability & resale for parties.csv")
    parser.add_argument("--apply", action="store_true", help="Write verified updates back to parties.csv")
    args = parser.parse_args()

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    print(f"Checking live ticket pages for {len(rows)} parties...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(check_one, rows))

    today_iso = dt.date.today().isoformat()
    changed = 0
    for row, new_ts, new_rs, new_ru, note in results:
        if new_ts != row["ticket_status"] or new_rs != row["resale_status"] or new_ru != row["resale_url"]:
            print(
                f"  UPDATE {row['name']} @ {row['venue']}: "
                f"ticket {row['ticket_status']}->{new_ts}, resale {row['resale_status']}->{new_rs} ({note})"
            )
            changed += 1
            if args.apply:
                row["ticket_status"] = new_ts
                row["resale_status"] = new_rs
                row["resale_url"] = new_ru
                row["last_checked"] = today_iso

    print(f"Done: {changed} update(s) detected across {len(rows)} parties.")
    if args.apply:
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        print(f"Saved updated {CSV_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
