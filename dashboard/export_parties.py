"""Convert parties.csv to dashboard/parties.json for the NYE Party Finder dashboard.

Runs check_parties.py first and refuses to export while duplicates remain (just like JobFinder).
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check_parties  # noqa: E402


def main() -> int:
    if check_parties.main() != 0:
        print("\nNot exported: resolve duplicate parties in parties.csv first.", file=sys.stderr)
        return 1

    audio_path = ROOT / "dashboard" / "audio_previews.json"
    audio_map = json.loads(audio_path.read_text(encoding="utf-8")) if audio_path.exists() else {}

    rows = []
    seen: dict[str, int] = {}
    with open(ROOT / "parties.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r = {k: (v or "").strip() for k, v in r.items()}
            r["attending"] = int(r["attending"]) if r.get("attending", "").isdigit() else 0
            r["tags"] = [t.strip() for t in r.get("music_tags", "").split(",") if t.strip()]
            base = re.sub(r"[^a-z0-9]+", "-", f"{r['venue']} {r['name']} {r['date']}".lower()).strip("-")[:80]
            seen[base] = seen.get(base, 0) + 1
            r["id"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
            if r["id"] in audio_map:
                r["audio"] = audio_map[r["id"]]
            rows.append(r)

    out = ROOT / "dashboard" / "parties.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} rows -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
