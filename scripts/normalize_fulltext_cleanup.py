#!/usr/bin/env python3
"""Apply safe mechanical cleanup to article fulltext JSONL records."""

import argparse
import datetime as dt
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from typing import Any

import extract_pdf_fulltext as fulltext


BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FULLTEXT_PATH = fulltext.FULLTEXT_PATH
HYPHEN_LINEBREAK_RE = re.compile(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)")
MULTISPACE_RE = re.compile(r"[ \t]{3,}")
TRAILING_SPACE_RE = re.compile(r"[ \t]+\n")

# Unambiguous Slovak words whose diacritics were lost in PDF text layers
# (č/ť/ď/ľ/ň/á... dropped). Same-length substitutions, case preserved.
# "ved" and "dalsi" intentionally absent: ved is usually an abbreviation
# (ved. = vedúci/vedecký) or fragment, dalsi may be Czech další.
DIACRITIC_FIXES = {
    "bezpecnost": "bezpečnosť",
    "cinnost": "činnosť",
    "clanku": "článku",
    "clanok": "článok",
    "clovek": "človek",
    "dalsia": "ďalšia",
    "dalsie": "ďalšie",
    "dedicstvo": "dedičstvo",
    "desatrocia": "desaťročia",
    "dlzka": "dĺžka",
    "hlbka": "hĺbka",
    "jaskyn": "jaskýň",
    "jaskyna": "jaskyňa",
    "jaskýn": "jaskýň",
    "ked": "keď",
    "kolkokrat": "koľkokrát",
    "ladove": "ľadové",
    "ladovy": "ľadový",
    "moznost": "možnosť",
    "navstevnik": "návštevník",
    "navstevnikov": "návštevníkov",
    "nevyhnutnost": "nevyhnutnosť",
    "objavitelská": "objaviteľská",
    "oci": "oči",
    "opytat": "opýtať",
    "opýtat": "opýtať",
    "organizacia": "organizácia",
    "pozviechat": "pozviechať",
    "publikacna": "publikačná",
    "publikacná": "publikačná",
    "riaditel": "riaditeľ",
    "speleologicka": "speleologická",
    "spristupnenych": "sprístupnených",
    "sucasna": "súčasná",
    "sucasne": "súčasne",
    "sucasnost": "súčasnosť",
    "súcasne": "súčasne",
    "súcasnost": "súčasnosť",
    "súcasná": "súčasná",
    "udoli": "údolí",
    "usmernuje": "usmerňuje",
    "velke": "veľké",
    "vitazne": "víťazne",
    "vyhodnost": "výhodnosť",
    "vyskumna": "výskumná",
    "vítazne": "víťazne",
    "výhodnost": "výhodnosť",
    "zabezpecit": "zabezpečiť",
    "zahranici": "zahraničí",
    "zahranicne": "zahraničné",
    "zahranicné": "zahraničné",
    "zahranicí": "zahraničí",
    "zivot": "život",
}
_DIACRITIC_TOKEN_RE = re.compile(r"[0-9A-Za-zÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽĚŘŮáäčďéíĺľňóôŕšťúýžěřů]+")


def fix_diacritic_tokens(text: str) -> tuple[str, int]:
    """Replace whole-token diacritic losses; skip URL/e-mail/hyphen fragments."""
    out: list[str] = []
    last = 0
    changed = 0
    for match in _DIACRITIC_TOKEN_RE.finditer(text):
        token = match.group(0)
        repl = DIACRITIC_FIXES.get(token.casefold())
        if repl is None:
            continue
        prev = text[match.start() - 1:match.start()]
        nxt = text[match.end():match.end() + 1]
        if prev.isalpha() or nxt.isalpha():
            continue
        if (prev and prev in "/-@_") or (nxt and nxt in "-/@\u00ad"):
            continue
        repl = "".join(c.upper() if o.isupper() else c for o, c in zip(token, repl))
        end = match.end()
        # Apostrophe that encoded ť/ď/ľ/ň (ked' -> keď, riaditel' -> riaditeľ).
        if end < len(text) and text[end] in ("'", "’") and repl[-1].casefold() in "ťďľň":
            end += 1
        out.append(text[last:match.start()])
        out.append(repl)
        last = end
        changed += 1
    if not changed:
        return text, 0
    out.append(text[last:])
    return "".join(out), changed



def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(json.loads(line))
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp_path.replace(path)


def clean_hidden_characters(text: str) -> tuple[str, int]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
    allowed = {"\n", "\t"}
    changed = 0
    output: list[str] = []
    for char in text:
        if char in allowed:
            output.append(char)
            continue
        category = unicodedata.category(char)
        if category == "Cc":
            output.append(" ")
            changed += 1
        elif category == "Cf":
            changed += 1
        else:
            output.append(char)
    return "".join(output), changed


def cleanup_text(text: str) -> tuple[str, dict[str, int]]:
    stats = {
        "hidden_chars": 0,
        "hyphen_linebreaks": 0,
        "multispace_runs": 0,
        "trailing_space_lines": 0,
        "diacritic_fixes": 0,
    }
    cleaned, stats["hidden_chars"] = clean_hidden_characters(text)
    cleaned, stats["diacritic_fixes"] = fix_diacritic_tokens(cleaned)
    cleaned, stats["hyphen_linebreaks"] = HYPHEN_LINEBREAK_RE.subn("", cleaned)
    cleaned, stats["trailing_space_lines"] = TRAILING_SPACE_RE.subn("\n", cleaned)
    cleaned, stats["multispace_runs"] = MULTISPACE_RE.subn(" ", cleaned)
    return cleaned.strip(), stats


def merge_stats(total: dict[str, int], stats: dict[str, int]) -> None:
    for key, value in stats.items():
        total[key] = total.get(key, 0) + int(value)


def update_quality(record: dict[str, Any]) -> None:
    text = record.get("text") or ""
    if "text_quality" in record:
        record["text_quality"] = fulltext.text_quality_metrics(text)


def backup_path(path: Path) -> Path:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return path.with_name(f"{path.name}.bak-cleanup-{stamp}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize safe mechanical fulltext cleanup issues.")
    parser.add_argument("--fulltext", type=Path, default=DEFAULT_FULLTEXT_PATH)
    parser.add_argument("--apply", action="store_true", help="Write changes. Without this flag only reports changes.")
    parser.add_argument("--no-backup", action="store_true", help="Skip backup when applying changes.")
    args = parser.parse_args()

    if not args.fulltext.exists():
        print(f"Missing fulltext file: {args.fulltext}", file=sys.stderr)
        return 1

    records = load_jsonl(args.fulltext)
    changed_records = 0
    total_stats = {
        "hidden_chars": 0,
        "hyphen_linebreaks": 0,
        "multispace_runs": 0,
        "trailing_space_lines": 0,
        "diacritic_fixes": 0,
    }

    for record in records:
        original = record.get("text") or ""
        cleaned, stats = cleanup_text(original)
        if cleaned != original:
            record["text"] = cleaned
            update_quality(record)
            changed_records += 1
            merge_stats(total_stats, stats)

    print(f"records={len(records)} changed_records={changed_records}")
    for key in sorted(total_stats):
        print(f"{key}={total_stats[key]}")

    if not args.apply:
        print("dry_run=1")
        return 0

    if changed_records and not args.no_backup:
        backup = backup_path(args.fulltext)
        shutil.copy2(args.fulltext, backup)
        print(f"backup={backup}")

    write_jsonl(args.fulltext, records)
    print(f"updated={args.fulltext}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
