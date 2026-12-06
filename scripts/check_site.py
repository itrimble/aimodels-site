#!/usr/bin/env python3
"""Check the generated static site: local links and images resolve, no template placeholders, CNAME is set."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'(?:href|src)="([^"]+)"')
PLACEHOLDER = re.compile(r"\{\{[^}]+\}\}")


def target_for(source: Path, raw: str) -> Path | None:
    if raw.startswith(("http://", "https://", "mailto:", "tel:", "data:", "#", "/")):
        return None
    raw = unquote(raw.split("#", 1)[0].split("?", 1)[0])
    if not raw:
        return None
    return (source.parent / raw).resolve()


def main() -> int:
    pages = sorted(ROOT.glob("*.html")) + sorted((ROOT / "models").glob("*.html"))
    errors: list[str] = []
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if PLACEHOLDER.search(text):
            errors.append(f"{page.relative_to(ROOT)}: template placeholder")
        for raw in LINK.findall(text):
            target = target_for(page, raw)
            if target is not None and not target.exists():
                errors.append(f"{page.relative_to(ROOT)}: missing {raw}")
    cname = ROOT / "CNAME"
    if not cname.is_file() or cname.read_text().strip() != "aimodels.remnantsecurity.com":
        errors.append("CNAME is missing or does not name aimodels.remnantsecurity.com")
    if errors:
        print("site: FAIL", file=sys.stderr)
        for error in errors:
            print("  " + error, file=sys.stderr)
        return 1
    print(f"site: ok ({len(pages)} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
