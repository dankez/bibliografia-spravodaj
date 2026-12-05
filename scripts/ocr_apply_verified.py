#!/usr/bin/env python3
"""Step 4 of Hybrid OCR: Assemble verified article text, compute CER/WER, and safely export.

Enforces mandatory safety gates:
  1. Refuses to export to `data/fulltext_overrides.json` if any uncertain item is unresolved.
  2. Refuses to export to `data/fulltext_overrides.json` if `[NEISTÉ]` remains in the text.
  3. Refuses to overwrite an existing override entry unless `--force` is explicitly passed.
  4. Always creates a timestamped backup before touching `data/fulltext_overrides.json`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

import normalize_fulltext_cleanup as nfc

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OVERRIDES_PATH = BASE_DIR / "data" / "fulltext_overrides.json"
DEFAULT_ARTICLES_PATH = BASE_DIR / "data" / "articles_with_urls.json"


def _edit_distance_seq(seq_a: list[Any] | str, seq_b: list[Any] | str) -> int:
    la, lb = len(seq_a), len(seq_b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        curr = [i] + [0] * lb
        ca = seq_a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ca == seq_b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[lb]


def compute_cer_wer(hypothesis: str, reference: str) -> dict[str, Any]:
    """Compute exact Character Error Rate (CER) and Word Error Rate (WER)."""
    hyp_norm = " ".join((hypothesis or "").split())
    ref_norm = " ".join((reference or "").split())
    char_edits = _edit_distance_seq(hyp_norm, ref_norm)
    cer = char_edits / max(1, len(ref_norm))

    hyp_words = hyp_norm.split()
    ref_words = ref_norm.split()
    word_edits = _edit_distance_seq(hyp_words, ref_words)
    wer = word_edits / max(1, len(ref_words))
    return {
        "cer": round(cer, 5),
        "wer": round(wer, 5),
        "char_edits": char_edits,
        "ref_chars": len(ref_norm),
        "word_edits": word_edits,
        "ref_words": len(ref_words),
    }


def assemble_article(article_id: str | int, page_dirs: list[Path]) -> dict[str, Any]:
    """Assemble final text and audit log for `article_id` across ordered `page_dirs`."""
    aid_str = str(article_id)
    paragraphs: list[str] = []
    unresolved_ids: list[str] = []
    manual_changes: list[dict[str, Any]] = []
    auto_changes: list[dict[str, Any]] = []

    for pdir in page_dirs:
        comp = json.loads((pdir / "comparison.json").read_text(encoding="utf-8"))
        art_data = (comp.get("articles") or {}).get(aid_str)
        if not art_data:
            continue

        decisions_path = pdir / "manual_decisions.json"
        manual_map: dict[str, dict[str, Any]] = {}
        if decisions_path.exists():
            manual_map = json.loads(decisions_path.read_text(encoding="utf-8")).get("decisions") or {}

        for ac in art_data.get("auto_confirmed") or []:
            auto_changes.append({"page": comp["physical_page"], **ac})

        for blk in art_data.get("blocks") or []:
            tok_strs: list[str] = []
            for tok in blk.get("tokens") or []:
                if tok.get("status") == "uncertain":
                    iid = tok["item_id"]
                    dec = manual_map.get(iid)
                    if not dec or not str(dec.get("chosen") or "").strip():
                        unresolved_ids.append(iid)
                        tok_strs.append(tok["text"])
                    else:
                        chosen = str(dec["chosen"]).strip()
                        tok_strs.append(chosen)
                        manual_changes.append(
                            {
                                "item_id": iid,
                                "page": comp["physical_page"],
                                "original_lighton": tok["text"],
                                "chosen": chosen,
                                "status": dec.get("status", "confirmed"),
                            }
                        )
                else:
                    tok_strs.append(tok["text"])

            para_text = " ".join(tok_strs).strip()
            if not para_text:
                continue
            if blk.get("continues_previous") and paragraphs:
                # Join column/page continuation cleanly (merging trailing hyphen if present)
                if paragraphs[-1].endswith("-") and para_text[:1].islower():
                    paragraphs[-1] = paragraphs[-1][:-1] + para_text
                else:
                    paragraphs[-1] = paragraphs[-1] + " " + para_text
            else:
                paragraphs.append(para_text)

    final_text, _ = nfc.cleanup_text("\n\n".join(paragraphs))
    has_neiste = "[NEISTÉ]" in final_text or "[NEČITATEĽNÉ]" in final_text

    audit_lines = [
        f"# Audit OCR rekonštrukcie – článok ID {aid_str}",
        "",
        f"- Počet strán: {len(page_dirs)}",
        f"- Auto-potvrdené tokeny (zhoda LightOnOCR == Tesseract oproti degradovanej PDF vrstve): {len(auto_changes)}",
        f"- Manuálne / vizuálne potvrdené sporné miesta: {len(manual_changes)}",
        f"- Nevyriešené sporné miesta: {len(unresolved_ids)}",
        f"- Obsahuje `[NEISTÉ]`: {has_neiste}",
        "",
        "## Vizuálne potvrdené sporné miesta",
        "",
        "| Položka | Strana | LightOnOCR | Potvrdený tvar | Stav |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in manual_changes:
        audit_lines.append(
            f"| `{m['item_id']}` | {m['page']} | `{m['original_lighton']}` | `{m['chosen']}` | {m['status']} |"
        )
    audit_md = "\n".join(audit_lines) + "\n"

    # Persist into first page_dir/final_articles/
    if page_dirs:
        out_dir = page_dirs[0] / "final_articles"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{aid_str}.txt").write_text(final_text + "\n", encoding="utf-8")
        (out_dir / f"{aid_str}_audit.md").write_text(audit_md, encoding="utf-8")

    return {
        "article_id": aid_str,
        "text": final_text,
        "unresolved_count": len(unresolved_ids),
        "unresolved_ids": unresolved_ids,
        "has_neiste": has_neiste,
        "manual_changes_count": len(manual_changes),
        "auto_changes_count": len(auto_changes),
        "audit_markdown": audit_md,
    }


def export_to_overrides(
    assembled: dict[str, Any],
    article_meta: dict[str, Any],
    overrides_path: Path = DEFAULT_OVERRIDES_PATH,
    force: bool = False,
) -> Path:
    """Safely write a 100%-verified article text to `data/fulltext_overrides.json`, returning backup path."""
    if assembled["unresolved_count"] > 0:
        raise ValueError(
            f"Cannot export article {assembled['article_id']}: {assembled['unresolved_count']} unresolved items remain"
        )
    if assembled["has_neiste"]:
        raise ValueError(
            f"Cannot export article {assembled['article_id']} to curated overrides: text contains [NEISTÉ]"
        )
    if not assembled["text"].strip():
        raise ValueError(f"Cannot export empty text for article {assembled['article_id']}")

    aid_str = str(article_meta["id"])
    existing = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}
    if aid_str in existing and not force:
        raise ValueError(f"Override for article {aid_str} already exists in {overrides_path}; pass force=True to replace")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = overrides_path.with_name(f"{overrides_path.name}.bak-{stamp}")
    if overrides_path.exists():
        shutil.copy2(overrides_path, backup_path)
    else:
        backup_path.write_text("{}\n", encoding="utf-8")

    existing[aid_str] = {
        "journal_id": article_meta.get("journal_id") or "spravodaj_sss",
        "year": int(article_meta["year"]),
        "pdf_url": article_meta["pdf_url"],
        "pdf_page_start": int(article_meta["pdf_page_start"]),
        "pdf_page_end": int(article_meta["pdf_page_end"]),
        "text": assembled["text"],
    }
    ordered = {k: existing[k] for k in sorted(existing.keys(), key=int)}
    overrides_path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return backup_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--article-id", type=int, required=True)
    parser.add_argument("--page-dirs", type=Path, nargs="+", required=True)
    parser.add_argument("--apply-override", action="store_true", help="Write verified text to data/fulltext_overrides.json")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    assembled = assemble_article(args.article_id, [p.resolve() for p in args.page_dirs])
    print(
        f"Assembled ID {args.article_id}: chars={len(assembled['text'])}, "
        f"unresolved={assembled['unresolved_count']}, has_neiste={assembled['has_neiste']}"
    )
    if args.apply_override:
        articles = json.loads(DEFAULT_ARTICLES_PATH.read_text(encoding="utf-8"))
        art_meta = next(a for a in articles if a["id"] == args.article_id)
        bak = export_to_overrides(assembled, article_meta=art_meta, force=args.force)
        print(f"Exported to {DEFAULT_OVERRIDES_PATH} (backup: {bak})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
