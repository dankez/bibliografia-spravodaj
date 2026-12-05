"""Tests for spatial block alignment and multi-source OCR comparison."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ocr_compare_sources as ocs
from ocr_domain_lexicon import DomainLexicon
from ocr_extract_page import SpatialWord


def _mini_lexicon() -> DomainLexicon:
    return DomainLexicon(
        cave_names={"Domica", "Gombasecká jaskyňa", "Silická ľadnica", "Kunia priepasť"},
        author_surnames={"Lucinkiewicz", "Rusnák", "Rozložník", "Lakatoš"},
        region_names={"Slovenský kras", "Aggtelekský kras"},
        karst_terms={"polje", "polja", "škrapy", "závrty", "uvaly", "príkrov", "príkrovu", "koróznou", "eróznou"},
    )


def test_reconstructs_lines_and_joins_end_of_line_hyphens():
    words = [
        SpatialWord("stredoeuróp-", 10, 100, 90, 112, conf=95.0, line_key=(1, 1, 1), pixel_bbox=(20, 300, 180, 336)),
        SpatialWord("sky", 10, 120, 40, 132, conf=96.0, line_key=(1, 1, 2), pixel_bbox=(20, 360, 80, 396)),
        SpatialWord("kras", 45, 120, 85, 132, conf=97.0, line_key=(1, 1, 2), pixel_bbox=(90, 360, 170, 396)),
    ]
    joined = ocs.join_hyphenated_spatial_words(words)

    assert [w.text for w in joined] == ["stredoeurópsky", "kras"]
    assert joined[0].pixel_bbox == (20, 300, 180, 396)


def test_flags_disputes_on_terms_names_and_numbers_while_accepting_polja_agreement():
    lex = _mini_lexicon()
    block = {
        "index": 1,
        "label": "text",
        "bbox_1000": [30, 260, 320, 440],
        "text": "okrajové polja vápence silického príkovru 1525 m A. Rushák",
        "continues_previous": False,
    }
    tess_words = [
        SpatialWord("okrajové", 35, 270, 80, 282, conf=96.0, line_key=(1, 1, 1), pixel_bbox=(80, 900, 190, 940)),
        SpatialWord("polja", 85, 270, 120, 282, conf=94.0, line_key=(1, 1, 1), pixel_bbox=(200, 900, 280, 940)),
        SpatialWord("vápence", 125, 270, 175, 282, conf=95.0, line_key=(1, 1, 1), pixel_bbox=(290, 900, 410, 940)),
        SpatialWord("silického", 35, 290, 95, 302, conf=96.0, line_key=(1, 1, 2), pixel_bbox=(80, 960, 220, 1000)),
        SpatialWord("príkrovu", 100, 290, 165, 302, conf=95.0, line_key=(1, 1, 2), pixel_bbox=(235, 960, 390, 1000)),
        SpatialWord("1525", 170, 290, 205, 302, conf=97.0, line_key=(1, 1, 2), pixel_bbox=(400, 960, 480, 1000)),
        SpatialWord("m", 210, 290, 222, 302, conf=97.0, line_key=(1, 1, 2), pixel_bbox=(490, 960, 520, 1000)),
        SpatialWord("A.", 35, 310, 50, 322, conf=95.0, line_key=(1, 1, 3), pixel_bbox=(80, 1020, 115, 1060)),
        SpatialWord("Rusnák", 55, 310, 110, 322, conf=93.0, line_key=(1, 1, 3), pixel_bbox=(125, 1020, 260, 1060)),
    ]
    pdf_words = [
        SpatialWord("okrajové", 35, 270, 80, 282, line_key=(1,)),
        SpatialWord("polja", 85, 270, 120, 282, line_key=(1,)),
        SpatialWord("vápence", 125, 270, 175, 282, line_key=(1,)),
        SpatialWord("silického", 35, 290, 95, 302, line_key=(2,)),
        SpatialWord("príkrovu", 100, 290, 165, 302, line_key=(2,)),
        SpatialWord("1S25", 170, 290, 205, 302, line_key=(2,)),
        SpatialWord("m", 210, 290, 222, 302, line_key=(2,)),
        SpatialWord("A.", 35, 310, 50, 322, line_key=(3,)),
        SpatialWord("Rusnák", 55, 310, 110, 322, line_key=(3,)),
    ]

    result = ocs.compare_block(block, tess_words, pdf_words, lexicon=lex, image_size=(2368, 3356))
    uncertain = result["uncertain_items"]

    # "polja" agreed across all 3 sources -> NOT uncertain!
    assert all("polja" not in (u["lightonocr"] + " " + u["tesseract"]) for u in uncertain)

    # All three real disputes caught: príkovru vs príkrovu, 1525 vs 1S25, Rushák vs Rusnák
    reasons_blob = [
        (u["lightonocr"], u["tesseract"], u["pdf_text"], u["reason"])
        for u in uncertain
    ]
    assert any("príkovru" in lo and "príkrovu" in ts for lo, ts, _, _ in reasons_blob)
    assert any("1525" in lo and "1S25" in pt for lo, _, pt, _ in reasons_blob)
    assert any("Rushák" in lo and "Rusnák" in ts for lo, ts, _, _ in reasons_blob)


def test_auto_confirms_harmless_pdftotext_missing_caron_when_tesseract_and_lighton_agree():
    lex = _mini_lexicon()
    block = {
        "index": 2,
        "label": "text",
        "bbox_1000": [30, 140, 320, 260],
        "text": "vzdialenosť návštevníkov",
        "continues_previous": False,
    }
    tess_words = [
        SpatialWord("vzdialenosť", 35, 150, 110, 162, conf=96.0, line_key=(1, 1, 1), pixel_bbox=(80, 500, 250, 540)),
        SpatialWord("návštevníkov", 115, 150, 200, 162, conf=96.0, line_key=(1, 1, 1), pixel_bbox=(260, 500, 460, 540)),
    ]
    # Classic Aragonit 2000 PDF font layer degradation: missing caron on t -> jarak "vzdialenost"
    pdf_words = [
        SpatialWord("vzdialenost", 35, 150, 110, 162, line_key=(1,)),
        SpatialWord("návštevníkov", 115, 150, 200, 162, line_key=(1,)),
    ]

    result = ocs.compare_block(block, tess_words, pdf_words, lexicon=lex, image_size=(2368, 3356))
    assert result["uncertain_items"] == []
    assert len(result["auto_confirmed"]) == 1
    assert result["auto_confirmed"][0]["chosen"] == "vzdialenosť"


def test_strips_html_table_tags_before_comparing_table_cells():
    lex = _mini_lexicon()
    block = {
        "index": 1,
        "label": "table",
        "bbox_1000": [50, 100, 900, 300],
        "text": "<table><thead><tr><th>Jaskyňa</th><th>Dĺžka</th></tr></thead><tbody><tr><td>Domica</td><td>5080</td></tr></tbody></table>",
        "continues_previous": False,
    }
    tess_words = [
        SpatialWord("Jaskyňa", 60, 110, 160, 130, conf=95.0, line_key=(1, 1, 1), pixel_bbox=(100, 200, 300, 240)),
        SpatialWord("Dĺžka", 400, 110, 500, 130, conf=95.0, line_key=(1, 1, 1), pixel_bbox=(800, 200, 1000, 240)),
        SpatialWord("Domica", 60, 150, 160, 170, conf=96.0, line_key=(1, 1, 2), pixel_bbox=(100, 280, 300, 320)),
        SpatialWord("5080", 400, 150, 480, 170, conf=97.0, line_key=(1, 1, 2), pixel_bbox=(800, 280, 960, 320)),
    ]
    result = ocs.compare_block(block, tess_words, [], lexicon=lex, image_size=(2000, 3000))
    assert [t["text"] for t in result["tokens"]] == ["Jaskyňa", "Dĺžka", "Domica", "5080"]
    assert result["uncertain_items"] == []
