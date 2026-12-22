"""Build the self-contained Amsterdam NYE Party Finder HTML dashboard from parties.csv.

Usage:
  python3 dashboard/build_dashboard.py
  python3 dashboard/build_dashboard.py --artifact /path/to/nye_party_dashboard.html

Steps (mirrors JobFinder/dashboard/build_dashboard.py):
1. Runs dashboard/export_parties.py (which runs check_parties.py first and aborts on duplicates).
2. Embeds dashboard/parties.json into dashboard/template.html.
3. Writes dashboard/dashboard.html (with light/dark CSS variable fallbacks for opening in a browser).
4. If --artifact <path> is given, writes the Antigravity-themed artifact version (no :root overrides).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DASH = ROOT / "dashboard"

STANDALONE_FALLBACK_CSS = """<style>
    :root {
      --background: #f8fafc; --content: #ffffff; --card: #ffffff; --sidebar: #f1f5f9;
      --card-border: #e2e8f0; --border: #e2e8f0;
      --foreground: #0f172a; --muted-foreground: #475569; --placeholder: #94a3b8; --code-foreground: #334155;
      --primary: #6366f1; --primary-foreground: #ffffff;
      --secondary: #e2e8f0; --secondary-foreground: #0f172a;
      --accent: #e0e7ff; --link: #4f46e5;
      --success: #16a34a; --warning: #d97706; --error: #dc2626;
      --chart-1: #6366f1; --chart-2: #0ea5e9; --chart-3: #a855f7; --chart-4: #10b981; --chart-5: #f59e0b; --chart-6: #ec4899;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --background: #090d16; --content: #0f172a; --card: #111827; --sidebar: #0f172a;
        --card-border: #1f2937; --border: #1f2937;
        --foreground: #f8fafc; --muted-foreground: #94a3b8; --placeholder: #64748b; --code-foreground: #cbd5e1;
        --primary: #818cf8; --primary-foreground: #090d16;
        --secondary: #1e293b; --secondary-foreground: #f8fafc;
        --accent: #312e81; --link: #818cf8;
        --success: #22c55e; --warning: #f59e0b; --error: #ef4444;
        --chart-1: #818cf8; --chart-2: #38bdf8; --chart-3: #c084fc; --chart-4: #34d399; --chart-5: #fbbf24; --chart-6: #f472b6;
      }
    }
  </style>"""


def safe_json_for_script(data) -> str:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Amsterdam NYE Party Finder HTML dashboard.")
    parser.add_argument("--artifact", type=str, default=None, help="Optional path to write Antigravity artifact HTML.")
    parser.add_argument("--skip-export", action="store_true", help="Skip re-running export_parties.py.")
    args = parser.parse_args()

    if not args.skip_export:
        res = subprocess.run([sys.executable, str(DASH / "export_parties.py")], cwd=str(ROOT))
        if res.returncode != 0:
            return res.returncode

    data = json.loads((DASH / "parties.json").read_text(encoding="utf-8"))
    template = (DASH / "template.html").read_text(encoding="utf-8")
    payload = safe_json_for_script(data)

    # 1. Local browser copy (with :root light/dark fallback tokens)
    browser_html = (
        template
        .replace("<!--__STANDALONE_THEME_FALLBACK__-->", STANDALONE_FALLBACK_CSS)
        .replace("/*__PARTIES_JSON__*/[]", payload)
    )
    out_local = DASH / "dashboard.html"
    out_local.write_text(browser_html, encoding="utf-8")
    out_pages = ROOT / "index.html"
    out_pages.write_text(browser_html, encoding="utf-8")
    print(f"Built local dashboard ({len(data)} rows) -> {out_local} & {out_pages}")

    # 2. Optional Antigravity artifact copy (uses host semantic CSS variables without :root overrides)
    if args.artifact:
        art_html = (
            template
            .replace("<!--__STANDALONE_THEME_FALLBACK__-->", "")
            .replace("/*__PARTIES_JSON__*/[]", payload)
        )
        art_path = pathlib.Path(args.artifact)
        art_path.parent.mkdir(parents=True, exist_ok=True)
        art_path.write_text(art_html, encoding="utf-8")
        print(f"Built Antigravity artifact ({len(data)} rows) -> {art_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
