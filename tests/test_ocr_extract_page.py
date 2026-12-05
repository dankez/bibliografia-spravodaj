"""Tests for multi-source OCR extraction and multi-article page slicing."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ocr_extract_page as oep


def test_llmhub_requires_explicit_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(oep, "LLMHUB_ENDPOINT", "")

    with pytest.raises(RuntimeError, match="Set LLMHUB_ENDPOINT"):
        oep.call_lighton_llmhub(tmp_path / "page.png")


SAMPLE_GROUNDING = """![header](29,12,181,27) Jaskyne a verejnosť

![page_number](483,11,513,28) 28

![header](826,11,932,27) Aragonit

![title](147,51,818,79) # NÁUČNÉ PANELY PRI GOMBASECKEJ JASKYNI

![title](388,96,577,114) ## Anton Lucinkiewicz

![text](32,144,320,264) Poloha Gombaseckej jaskyne uprostred Slovenského krasu.

![text+](336,142,626,262) a Aggtelekského krasu zaradené do svetového prírodného dedičstva.

![image](335,431,933,784) Náučný panel pri parkovisku.

![caption](335,791,650,803) Náučný panel pri parkovisku pred Gombaseckou jaskyňou.

![title](207,841,750,866) # NÁUČNÉ PANELY PRI JASKYNI DRINY

![title](387,885,576,902) ## Anton Lucinkiewicz

![text](29,927,316,978) S cieľom podať pre návštevníkov jaskyne Driny zaujímavé informácie.
"""


SAMPLE_BBOX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title></title></head>
<body>
<doc>
  <page width="568.320000" height="805.440000">
    <flow>
      <block xMin="18.72" yMin="15.21" xMax="96.37" yMax="24.21">
        <line xMin="18.72" yMin="15.21" xMax="96.37" yMax="24.21">
          <word xMin="18.72" yMin="15.89" xMax="48.71" yMax="23.99">Jaskyne</word>
        </line>
      </block>
      <block xMin="18.00" yMin="120.00" xMax="180.00" yMax="140.00">
        <line xMin="18.00" yMin="120.00" xMax="180.00" yMax="140.00">
          <word xMin="18.00" yMin="120.00" xMax="60.00" yMax="132.00">Poloha</word>
          <word xMin="65.00" yMin="120.00" xMax="140.00" yMax="132.00">Gombaseckej</word>
        </line>
      </block>
    </flow>
  </page>
</doc>
</body>
</html>
"""


SAMPLE_TSV = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
1\t1\t0\t0\t0\t0\t0\t0\t2368\t3356\t-1\t
5\t1\t1\t1\t1\t1\t76\t50\t138\t44\t96.74\tJaskyne
5\t1\t3\t1\t1\t1\t80\t500\t160\t36\t95.10\tPoloha
5\t1\t3\t1\t1\t2\t255\t500\t300\t36\t91.25\tGombaseckej
"""


def test_parse_grounding_blocks_extracts_labels_coords_and_text():
    blocks = oep.parse_grounding_blocks(SAMPLE_GROUNDING)

    assert len(blocks) == 12
    assert blocks[0].label == "header"
    assert blocks[0].bbox_1000 == (29, 12, 181, 27)
    assert blocks[3].label == "title"
    assert "GOMBASECKEJ JASKYNI" in blocks[3].text
    assert blocks[6].label == "text+"
    assert blocks[6].continues_previous is True
    assert blocks[7].label == "image"


def test_parse_pdftotext_bbox_and_tesseract_tsv_normalize_to_1000_scale():
    pdf_words = oep.parse_pdftotext_bbox_xml(SAMPLE_BBOX_XML)
    assert len(pdf_words) == 3
    assert pdf_words[1].text == "Poloha"
    assert 0 <= pdf_words[1].x1_1000 < pdf_words[1].x2_1000 <= 1000
    assert 140 <= pdf_words[1].y1_1000 <= 165

    tsv_words = oep.parse_tesseract_tsv(SAMPLE_TSV, image_size=(2368, 3356))
    assert len(tsv_words) == 3
    assert tsv_words[2].text == "Gombaseckej"
    assert tsv_words[2].conf == 91.25
    assert 100 <= tsv_words[2].x1_1000 <= 120


def test_slice_blocks_by_articles_drops_headers_and_splits_two_articles():
    blocks = oep.parse_grounding_blocks(SAMPLE_GROUNDING)
    page_articles = [
        {"id": 4007, "title": "Náučné panely pri Gombaseckej jaskyni", "authors": ["Lucinkiewicz, A."], "pdf_page_start": 30, "pdf_page_end": 30},
        {"id": 4008, "title": "Náučné panely pri jaskyni Driny", "authors": ["Lucinkiewicz, A."], "pdf_page_start": 30, "pdf_page_end": 31},
    ]

    sliced = oep.slice_blocks_by_articles(blocks, page_articles, physical_page=30)

    assert sliced["boundary_status"] == "verified"
    art_4007_blocks = sliced["articles"]["4007"]
    art_4008_blocks = sliced["articles"]["4008"]

    # Header and page_number dropped; image block dropped from text blocks
    assert all(b["label"] not in ("header", "footer", "page_number", "image") for b in art_4007_blocks)
    assert any("GOMBASECKEJ JASKYNI" in b["text"] for b in art_4007_blocks)
    assert any("parkovisku pred Gombaseckou" in b["text"] for b in art_4007_blocks)
    assert all("DRINY" not in b["text"] for b in art_4007_blocks)

    assert any("JASKYNI DRINY" in b["text"] for b in art_4008_blocks)
    assert any("návštevníkov jaskyne Driny" in b["text"] for b in art_4008_blocks)
