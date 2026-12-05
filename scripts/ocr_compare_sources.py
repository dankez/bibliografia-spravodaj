#!/usr/bin/env python3
"""Step 2 of Hybrid OCR: Spatial block ordering and multi-source comparator.

Orders Tesseract TSV and `pdftotext -bbox-layout` words using LightOnOCR's
grounding block geometry (solving 3-column reading order), aligns tokens across
each sliced article (eliminating paragraph-boundary word stealing), validates
against the repository domain lexicon, and outputs `uncertain_items.json` +
`comparison.json`.
"""

from __future__ import annotations

import argparse
import difflib
import html as html_lib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from ocr_domain_lexicon import DomainLexicon, load_default_lexicon, strip_token_punct
from ocr_extract_page import (
    SpatialWord,
    parse_pdftotext_bbox_xml,
    parse_tesseract_tsv,
)

DASH_CHARS = {"-", "–", "—", "―"}
QUOTE_MAP = str.maketrans({"„": '"', "“": '"', "”": '"', "«": '"', "»": '"', "‚": "'", "‘": "'", "’": "'"})

KNOWN_PDF_GLYPH_SWAPS = {
    ("ľ", "r"), ("ľ", "f"), ("ľ", "l"),
    ("ĺ", "f"), ("ĺ", "l"), ("ĺ", "í"),
    ("č", "c"), ("ň", "n"), ("ť", "t"), ("ď", "d"), ("ž", "z"), ("š", "s"),
    ("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ý", "y"), ("ô", "o"), ("ä", "a"),
    (")", "l"), ("(", "l"),
}


def normalize_token_surface(token: str) -> str:
    t = (token or "").replace("\u00ad", "").translate(QUOTE_MAP).strip()
    if t in DASH_CHARS:
        return "–"
    if len(t) > 1 and t.startswith("*") and not t.startswith("**"):
        t = t.lstrip("*")
    if len(t) > 1 and t.endswith("*") and not t.endswith("**"):
        t = t.rstrip("*")
    return t


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def has_digit(text: str) -> bool:
    return any(ch.isdigit() for ch in text)


def union_pixel_bbox(boxes: list[tuple[int, int, int, int] | None]) -> tuple[int, int, int, int] | None:
    valid = [b for b in boxes if b is not None]
    if not valid:
        return None
    return (
        min(b[0] for b in valid),
        min(b[1] for b in valid),
        max(b[2] for b in valid),
        max(b[3] for b in valid),
    )


def join_hyphenated_spatial_words(words: list[SpatialWord]) -> list[SpatialWord]:
    """Join end-of-line hyphenated word splits while merging their bounding boxes."""
    if not words:
        return []
    out: list[SpatialWord] = []
    i = 0
    while i < len(words):
        cur = words[i]
        if (
            i + 1 < len(words)
            and len(cur.text) >= 2
            and cur.text.endswith(("-", "¬"))
            and cur.text not in DASH_CHARS
            and cur.line_key is not None
            and words[i + 1].line_key is not None
            and words[i + 1].line_key != cur.line_key
            and words[i + 1].text[:1].islower()
        ):
            nxt = words[i + 1]
            merged_box = union_pixel_bbox([cur.pixel_bbox, nxt.pixel_bbox])
            confs = [c for c in (cur.conf, nxt.conf) if c is not None]
            merged = SpatialWord(
                text=cur.text[:-1] + nxt.text,
                x1_1000=min(cur.x1_1000, nxt.x1_1000),
                y1_1000=min(cur.y1_1000, nxt.y1_1000),
                x2_1000=max(cur.x2_1000, nxt.x2_1000),
                y2_1000=max(cur.y2_1000, nxt.y2_1000),
                conf=min(confs) if confs else None,
                line_key=nxt.line_key,
                pixel_bbox=merged_box,
            )
            out.append(merged)
            i += 2
            continue
        out.append(cur)
        i += 1
    return out


def block_tokens_from_text(block: dict[str, Any]) -> list[str]:
    """Extract clean word tokens from a block, stripping HTML table tags if present."""
    raw = block.get("text") or ""
    if "<table" in raw.lower() or str(block.get("label") or "").startswith("table"):
        cleaned = re.sub(r"</t[dh]>", " ", raw, flags=re.I)
        cleaned = re.sub(r"</tr\s*>", "\n", cleaned, flags=re.I)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        raw = html_lib.unescape(cleaned)
    return [normalize_token_surface(t) for t in raw.split() if normalize_token_surface(t)]


def is_harmless_pdf_degradation(agreed: str, pdf_tok: str) -> bool:
    """True if `pdf_tok` differs from `agreed` solely by missing diacritics, PDF kerning
    space splits/merges, ASCII apostrophe carons (`vel'mi`), or broken Type1 glyphs (never digits)."""
    a = normalize_token_surface(agreed)
    p = normalize_token_surface(pdf_tok)
    if a == p:
        return True
    if has_digit(a) or has_digit(p):
        return False

    # Legacy 1970s/1980s PDF layers often encode ľ/ť/ď as l'/t'/d' and hyphen-breaks with spaces/commas
    p_apos = (
        p.replace("l'", "ľ")
        .replace("L'", "Ľ")
        .replace("t'", "ť")
        .replace("d'", "ď")
        .replace(" – ", "")
        .replace(" - ", "")
        .replace(",", "")
    )
    if strip_token_punct(a) == strip_token_punct(p_apos):
        return True

    # Handle PDF kerning split inside a single word (e.g. "rezerváci í" vs "rezervácií")
    a_nospace = strip_accents(strip_token_punct(a)).lower().replace(" ", "")
    p_nospace = strip_accents(strip_token_punct(p)).lower().replace(" ", "")
    if a_nospace and a_nospace == p_nospace:
        return True

    # Handle PDF kerning merge of two words when agreed is lowercase (e.g. "miest" vs "miestdokumentujúcich")
    if a[:1].islower() and len(a_nospace) >= 3 and (p_nospace.startswith(a_nospace) or p_nospace.endswith(a_nospace)):
        return True

    if len(a) == len(p):
        ok = True
        for ch_a, ch_p in zip(a.lower(), p.lower()):
            if ch_a != ch_p and (ch_a, ch_p) not in KNOWN_PDF_GLYPH_SWAPS:
                ok = False
                break
        if ok:
            return True

    ca, cp = strip_token_punct(a), strip_token_punct(p)
    if not ca or not cp or len(ca) != len(cp):
        return False
    for ch_a, ch_p in zip(ca.lower(), cp.lower()):
        if ch_a == ch_p:
            continue
        if (ch_a, ch_p) not in KNOWN_PDF_GLYPH_SWAPS:
            return False
    return True


def _tokens_equivalent_compound(lo_tok: str, other_tok: str) -> bool:
    a = normalize_token_surface(lo_tok)
    b = normalize_token_surface(other_tok)
    if a == b:
        return True
    if "-" in a and a.replace("-", "") == b:
        return True
    return False


def _align_to_anchor(anchor: list[str], other_words: list[SpatialWord]) -> list[list[SpatialWord]]:
    other_norm = [strip_accents(normalize_token_surface(w.text)).lower() for w in other_words]
    anch_norm = [strip_accents(normalize_token_surface(t)).lower() for t in anchor]

    sm = difflib.SequenceMatcher(a=anch_norm, b=other_norm, autojunk=False)
    mapped: list[list[SpatialWord]] = [[] for _ in anchor]
    orphan_insertions: list[tuple[int, list[SpatialWord]]] = []

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapped[i1 + offset].append(other_words[j1 + offset])
        elif tag == "replace":
            span_a = i2 - i1
            span_b = j2 - j1
            if span_a == span_b:
                for offset in range(span_a):
                    mapped[i1 + offset].append(other_words[j1 + offset])
            elif span_a == 1:
                mapped[i1].extend(other_words[j1:j2])
            elif span_b == 1 and span_a > 1:
                mapped[i1].append(other_words[j1])
            else:
                common = min(span_a, span_b)
                for offset in range(common):
                    mapped[i1 + offset].append(other_words[j1 + offset])
                if span_b > common:
                    mapped[i2 - 1].extend(other_words[j1 + common : j2])
        elif tag == "insert":
            target = max(0, min(i1, len(anchor) - 1)) if anchor else -1
            if target >= 0:
                orphan_insertions.append((target, other_words[j1:j2]))
    for idx, extra in orphan_insertions:
        mapped[idx].extend(extra)
    return mapped


def _scale_1000_to_px(bbox_1000: list[float] | tuple[float, ...], image_size: tuple[int, int]) -> tuple[int, int, int, int]:
    iw, ih = image_size
    x1, y1, x2, y2 = bbox_1000
    return (
        int(round(x1 * iw / 1000.0)),
        int(round(y1 * ih / 1000.0)),
        int(round(x2 * iw / 1000.0)),
        int(round(y2 * ih / 1000.0)),
    )


def _evaluate_aligned_tokens(
    lo_entries: list[tuple[int, dict[str, Any], int, str]],  # (global_idx, block, block_tok_idx, lo_tok)
    tess_aligned: list[list[SpatialWord]],
    pdf_aligned: list[list[SpatialWord]],
    lexicon: DomainLexicon,
    image_size: tuple[int, int],
    item_prefix: str,
) -> tuple[dict[int, list[dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    tokens_by_block: dict[int, list[dict[str, Any]]] = {}
    auto_confirmed: list[dict[str, Any]] = []
    uncertain_items: list[dict[str, Any]] = []

    all_lo_strs = [e[3] for e in lo_entries]

    for g_idx, (_, blk, b_tok_idx, lo_tok) in enumerate(lo_entries):
        bidx = blk["index"]
        tws = tess_aligned[g_idx]
        pws = pdf_aligned[g_idx]
        ts_tok = " ".join(normalize_token_surface(w.text) for w in tws)
        pt_tok = " ".join(normalize_token_surface(w.text) for w in pws)
        min_conf = min((w.conf for w in tws if w.conf is not None), default=None)

        px_box = union_pixel_bbox([w.pixel_bbox for w in tws])
        if px_box is None and pws:
            b1000 = (
                min(w.x1_1000 for w in pws),
                min(w.y1_1000 for w in pws),
                max(w.x2_1000 for w in pws),
                max(w.y2_1000 for w in pws),
            )
            px_box = _scale_1000_to_px(b1000, image_size)
        if px_box is None:
            px_box = _scale_1000_to_px(blk["bbox_1000"], image_size)

        reasons: list[str] = []
        lo_clean = strip_token_punct(lo_tok)

        lo_ts_agree = bool(ts_tok) and _tokens_equivalent_compound(lo_tok, ts_tok)
        all_three_agree = lo_ts_agree and bool(pt_tok) and _tokens_equivalent_compound(lo_tok, pt_tok)

        if not lo_ts_agree:
            if has_digit(lo_tok) or has_digit(ts_tok) or has_digit(pt_tok):
                reasons.append("number_or_unit_disagreement")
            else:
                reasons.append("ocr_disagreement")
        else:
            if pt_tok and not _tokens_equivalent_compound(lo_tok, pt_tok):
                if has_digit(lo_tok) or has_digit(pt_tok):
                    reasons.append("number_disagreement_with_pdf_layer")
                elif not is_harmless_pdf_degradation(lo_tok, pt_tok):
                    reasons.append("pdf_layer_root_disagreement")
            if min_conf is not None and min_conf < 75.0 and not lexicon.is_known_token(lo_tok):
                reasons.append(f"low_tesseract_conf:{min_conf:.1f}")

        # Lexicon near-match check: only when OCR sources already have a non-harmless disagreement
        harmless_agree = lo_ts_agree and (not pt_tok or is_harmless_pdf_degradation(lo_tok, pt_tok))
        if not harmless_agree and lo_clean and len(lo_clean) >= 5 and not lexicon.is_known_token(lo_clean):
            if lo_clean[0].isupper():
                near = [h for h in lexicon.find_near_matches(lo_clean, max_distance=1) if h.category in ("cave", "author", "region")]
                if near:
                    reasons.append(f"lexicon_near_match:{near[0].category}={near[0].term}(d={near[0].distance})")
            elif reasons:
                near_kt = [h for h in lexicon.find_near_matches(lo_clean, max_distance=2) if h.category == "karst_term"]
                if near_kt:
                    reasons.append(f"lexicon_near_match:{near_kt[0].category}={near_kt[0].term}(d={near_kt[0].distance})")

        ctx_before = " ".join(all_lo_strs[max(0, g_idx - 5) : g_idx])
        ctx_after = " ".join(all_lo_strs[g_idx + 1 : min(len(all_lo_strs), g_idx + 6)])

        if not reasons:
            status = "agreed" if (all_three_agree or not pt_tok) else "auto_confirmed"
            if status == "auto_confirmed":
                auto_confirmed.append(
                    {
                        "block_index": bidx,
                        "token_index": b_tok_idx,
                        "chosen": lo_tok,
                        "lightonocr": lo_tok,
                        "tesseract": ts_tok,
                        "pdf_text": pt_tok,
                        "tesseract_conf": min_conf,
                    }
                )
            tokens_by_block.setdefault(bidx, []).append({"index": b_tok_idx, "text": lo_tok, "status": status})
        else:
            item_id = f"{item_prefix}_b{bidx:02d}_t{b_tok_idx:03d}"
            u_item = {
                "item_id": item_id,
                "block_index": bidx,
                "token_index": b_tok_idx,
                "lightonocr": lo_tok,
                "tesseract": ts_tok,
                "pdf_text": pt_tok,
                "tesseract_conf": round(min_conf, 2) if min_conf is not None else None,
                "context_before": ctx_before,
                "context_after": ctx_after,
                "reason": "; ".join(reasons),
                "pixel_bbox": list(px_box),
                "status": "needs_visual_check",
            }
            uncertain_items.append(u_item)
            tokens_by_block.setdefault(bidx, []).append({"index": b_tok_idx, "text": lo_tok, "status": "uncertain", "item_id": item_id})

    return tokens_by_block, auto_confirmed, uncertain_items


def compare_block(
    block: dict[str, Any],
    tess_words_raw: list[SpatialWord],
    pdf_words_raw: list[SpatialWord],
    lexicon: DomainLexicon,
    image_size: tuple[int, int],
    item_prefix: str = "u",
) -> dict[str, Any]:
    """Compare a single block against its spatial words (used in unit tests and single-block slices)."""
    lo_tokens = block_tokens_from_text(block)
    lo_entries = [(idx, block, idx, tok) for idx, tok in enumerate(lo_tokens)]
    tess_words = join_hyphenated_spatial_words(tess_words_raw)
    pdf_words = join_hyphenated_spatial_words(pdf_words_raw)
    tess_aligned = _align_to_anchor(lo_tokens, tess_words)
    pdf_aligned = _align_to_anchor(lo_tokens, pdf_words)
    tokens_by_block, auto_confirmed, uncertain_items = _evaluate_aligned_tokens(
        lo_entries, tess_aligned, pdf_aligned, lexicon, image_size, item_prefix
    )
    return {
        "block_index": block["index"],
        "label": block["label"],
        "bbox_1000": block["bbox_1000"],
        "tokens": tokens_by_block.get(block["index"], []),
        "auto_confirmed": auto_confirmed,
        "uncertain_items": uncertain_items,
    }


def _order_words_by_blocks(
    all_words: list[SpatialWord],
    blocks: list[dict[str, Any]],
    claimed_global: set[int],
) -> list[SpatialWord]:
    """Collect and order spatial words belonging to `blocks` in exact block reading order."""
    block_buckets: dict[int, list[int]] = {b["index"]: [] for b in blocks}

    # Assign each unclaimed word whose center falls within a block's x-column & y-range to the closest block
    for w_idx, w in enumerate(all_words):
        if w_idx in claimed_global:
            continue
        cx = 0.5 * (w.x1_1000 + w.x2_1000)
        cy = 0.5 * (w.y1_1000 + w.y2_1000)
        best_b = None
        best_dist = 9999.0
        for blk in blocks:
            x1, y1, x2, y2 = blk["bbox_1000"]
            if not ((x1 - 14.0) <= cx <= (x2 + 14.0)):
                continue
            if y1 <= cy <= y2:
                dist = 0.0
            else:
                dist = min(abs(cy - y1), abs(cy - y2))
            if dist <= 10.0 and dist < best_dist:
                best_dist = dist
                best_b = blk["index"]
        if best_b is not None:
            claimed_global.add(w_idx)
            block_buckets[best_b].append(w_idx)

    # Check if any block merged adjacent columns (e.g. bottom 2 columns of a page) or is a table (row-first)
    ordered_words: list[SpatialWord] = []
    for blk in blocks:
        bidx = blk["index"]
        idxs = block_buckets[bidx]
        is_table = str(blk.get("label") or "").startswith("table") or "<table" in (blk.get("text") or "").lower()
        expected_n = len(block_tokens_from_text(blk))
        if is_table:
            idxs = sorted(
                idxs,
                key=lambda i: (round(0.5 * (all_words[i].y1_1000 + all_words[i].y2_1000) / 11.0), all_words[i].x1_1000),
            )
        elif expected_n >= 12 and len(idxs) < 0.65 * expected_n:
            y1, y2 = blk["bbox_1000"][1], blk["bbox_1000"][3]
            extra = [
                i for i, w in enumerate(all_words)
                if i not in claimed_global and (y1 - 12.0) <= 0.5 * (w.y1_1000 + w.y2_1000) <= (y2 + 12.0)
            ]
            claimed_global.update(extra)
            idxs = sorted(
                idxs + extra,
                key=lambda i: (int(all_words[i].x1_1000 // 310), i),
            )
        else:
            idxs = sorted(idxs)
        ordered_words.extend(all_words[i] for i in idxs)

    return join_hyphenated_spatial_words(ordered_words)


def compare_page_dir(page_dir: Path, lexicon: DomainLexicon | None = None) -> dict[str, Any]:
    """Run Step 2 comparison across all sliced articles in an extracted `page_dir`."""
    lex = lexicon or load_default_lexicon()
    meta = json.loads((page_dir / "meta.json").read_text(encoding="utf-8"))
    slices = json.loads((page_dir / "slices.json").read_text(encoding="utf-8"))
    image_size = (int(meta["orig_image_size"][0]), int(meta["orig_image_size"][1]))

    tess_all = parse_tesseract_tsv((page_dir / "tesseract.tsv").read_text(encoding="utf-8"), image_size=image_size)
    pdf_all = parse_pdftotext_bbox_xml((page_dir / "pdftotext_bbox.xml").read_text(encoding="utf-8"))

    # Pre-claim strict inside-box words per article so cross-article expansion never steals another article's words
    claimed_tess: set[int] = set()
    claimed_pdf: set[int] = set()

    articles_comp: dict[str, Any] = {}
    all_uncertain: list[dict[str, Any]] = []
    total_tokens = 0
    total_auto = 0

    for aid, blks in slices["articles"].items():
        tess_ordered = _order_words_by_blocks(tess_all, blks, claimed_tess)
        pdf_ordered = _order_words_by_blocks(pdf_all, blks, claimed_pdf)

        lo_entries: list[tuple[int, dict[str, Any], int, str]] = []
        for blk in blks:
            b_toks = block_tokens_from_text(blk)
            for b_i, tok in enumerate(b_toks):
                lo_entries.append((len(lo_entries), blk, b_i, tok))

        anchor_strs = [e[3] for e in lo_entries]
        tess_aligned = _align_to_anchor(anchor_strs, tess_ordered)
        pdf_aligned = _align_to_anchor(anchor_strs, pdf_ordered)

        prefix = f"p{meta['physical_page']:03d}_a{aid}"
        tokens_by_block, auto_confirmed, uncertain_items = _evaluate_aligned_tokens(
            lo_entries, tess_aligned, pdf_aligned, lex, image_size, prefix
        )
        for u in uncertain_items:
            u["article_id"] = aid
            u["physical_page"] = meta["physical_page"]

        art_blocks = [
            {
                "block_index": blk["index"],
                "label": blk["label"],
                "bbox_1000": blk["bbox_1000"],
                "continues_previous": blk.get("continues_previous", False),
                "tokens": tokens_by_block.get(blk["index"], []),
            }
            for blk in blks
        ]
        articles_comp[aid] = {
            "block_count": len(art_blocks),
            "token_count": len(lo_entries),
            "auto_confirmed_count": len(auto_confirmed),
            "uncertain_count": len(uncertain_items),
            "auto_confirmed": auto_confirmed,
            "blocks": art_blocks,
        }
        all_uncertain.extend(uncertain_items)
        total_tokens += len(lo_entries)
        total_auto += len(auto_confirmed)

    comparison_doc = {
        "physical_page": meta["physical_page"],
        "pdf_url": meta.get("pdf_url"),
        "boundary_status": slices["boundary_status"],
        "summary": {
            "total_tokens": total_tokens,
            "auto_confirmed_tokens": total_auto,
            "uncertain_count": len(all_uncertain),
        },
        "articles": articles_comp,
    }
    uncertain_doc = {
        "physical_page": meta["physical_page"],
        "pdf_path": meta["pdf_path"],
        "uncertain_count": len(all_uncertain),
        "uncertain_items": all_uncertain,
    }
    (page_dir / "comparison.json").write_text(json.dumps(comparison_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (page_dir / "uncertain_items.json").write_text(json.dumps(uncertain_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return uncertain_doc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page-dir", type=Path, required=True, help="Path to extracted `page_NNN` work directory.")
    parser.add_argument("--max-print", type=int, default=25, help="Max uncertain items to print to stdout.")
    args = parser.parse_args()

    res = compare_page_dir(args.page_dir.resolve())
    print(f"Compared {args.page_dir}: uncertain_count={res['uncertain_count']}")
    for u in res["uncertain_items"][: args.max_print]:
        print(
            f"  [{u['item_id']}] LO={u['lightonocr']!r} | TS={u['tesseract']!r} | PDF={u['pdf_text']!r} -> {u['reason']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
