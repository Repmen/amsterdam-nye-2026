# Amsterdam NYE 2026/2027 Party Finder

Geïnspireerd op de `JobFinder`-architectuur (`tracker.csv` → deduplicator → live statuschecker → self-contained dashboard + Antigravity artifact), maar dan voor **alle Oud & Nieuw (31 dec 2026) en Nieuwjaarsdag (1 jan 2027) feesten in Amsterdam**.

## Bestanden

- `parties.csv` — Centrale database van alle gevonden Amsterdamse NYE-feesten (venue, buurt, datum/tijd, primair muziekgenre + subgenres, ticketstatus, prijs, resale-status + TicketSwap/RA Resale link, line-up, populariteit en je eigen shortlist).
- `scrape_parties.py` — Live scraper die automatisch data ophaalt van **Resident Advisor** (GraphQL API), **DJGuide.nl** en **Partyflock.nl**, cross-source ontdubbelt, muziekgenres labelt en eerdere details/shortlist bewaart.
- `check_tickets.py` — Controleert officiële ticketshops live op uitverkocht (`SoldOut`), laatste kaarten (`Final Release`), wachtlijsten en TicketSwap-links (`--apply` om updates naar `parties.csv` te schrijven).
- `check_parties.py` — Controleert `parties.csv` op dubbele feesten (zelfde URL of zelfde locatie + sessie + vergelijkbare naam).
- `dashboard/export_parties.py` — Draait eerst `check_parties.py` en exporteert `parties.csv` naar `dashboard/parties.json`.
- `dashboard/template.html` — Interactief dashboard met KPI-tegels, Uitgelicht-sectie, klikbare genre-grafiek, uitgebreide filters, 3-koloms ticketstatus-overzicht, shortlist (met WhatsApp-kopieerknop) en volledige tabel.
- `dashboard/build_dashboard.py` — Bouwt zowel het lokale browser-dashboard (`dashboard/dashboard.html`) als een Antigravity-artifact (`--artifact <pad>`).

## Verversen (bijv. dagelijks tot 31 december)

```bash
cd /Users/marcuswitkamp/.gemini/antigravity/scratch/NYEPartyFinder
python3 scrape_parties.py
python3 check_tickets.py --apply
python3 dashboard/build_dashboard.py
```

Open daarna `dashboard/dashboard.html` in je browser (of gebruik `--artifact <pad>` voor een Antigravity-artifact).
