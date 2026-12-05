"""Tests for line-crop generation, Vision prompt building, and static HTML review sheet."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ocr_verify_crops as ovc


def test_generates_padded_crops_and_self_contained_html_review_sheet(tmp_path: Path):
    page_dir = tmp_path / "page_030"
    page_dir.mkdir()

    # Create synthetic 300 DPI page image
    img = Image.new("RGB", (2400, 3400), color=(255, 255, 255))
    img.save(page_dir / "page_300dpi.png")

    (page_dir / "meta.json").write_text(
        json.dumps(
            {
                "pdf_path": "data/pdf_cache/697c9e5ce4_Aragonit5_komplet.pdf",
                "pdf_url": "https://www.ssj.sk/sk/user_files/Aragonit5_komplet.pdf",
                "physical_page": 30,
                "orig_image_size": [2400, 3400],
            }
        ),
        encoding="utf-8",
    )
    (page_dir / "uncertain_items.json").write_text(
        json.dumps(
            {
                "physical_page": 30,
                "pdf_path": "data/pdf_cache/697c9e5ce4_Aragonit5_komplet.pdf",
                "uncertain_count": 2,
                "uncertain_items": [
                    {
                        "item_id": "p030_a4007_b06_t068",
                        "article_id": "4007",
                        "physical_page": 30,
                        "block_index": 6,
                        "token_index": 68,
                        "lightonocr": "príkovru.",
                        "tesseract": "príkrovu.",
                        "pdf_text": "príkrovu.",
                        "tesseract_conf": 95.0,
                        "context_before": "svetlé wettersteinské vápence silického",
                        "context_after": "Svojrázne prírodné podmienky",
                        "reason": "ocr_disagreement",
                        "pixel_bbox": [220, 950, 390, 990],
                        "status": "needs_visual_check",
                    },
                    {
                        "item_id": "p030_a4007_b06_t050",
                        "article_id": "4007",
                        "physical_page": 30,
                        "block_index": 6,
                        "token_index": 50,
                        "lightonocr": "polja,",
                        "tesseract": "polia,",
                        "pdf_text": "polja,",
                        "tesseract_conf": 88.0,
                        "context_before": "kaňony, tiesňavy, okrajové",
                        "context_after": "jaskyne, priepasti, ponory",
                        "reason": "ocr_disagreement",
                        "pixel_bbox": [200, 880, 295, 920],
                        "status": "needs_visual_check",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    out = ovc.prepare_crops_and_review_html(page_dir)

    assert (page_dir / "crops" / "p030_a4007_b06_t068.png").exists()
    assert (page_dir / "crops" / "p030_a4007_b06_t068_box.png").exists()
    # Check crop padding expanded beyond tight word bbox
    with Image.open(page_dir / "crops" / "p030_a4007_b06_t068.png") as crop_im:
        assert crop_im.width > (390 - 220) + 100
        assert crop_im.height >= (990 - 950) + 40

    html_text = out["review_html_path"].read_text(encoding="utf-8")
    assert "data:image/png;base64," in html_text
    assert "príkovru." in html_text
    assert "príkrovu." in html_text
    assert "polja," in html_text
    assert "[NEISTÉ]" in html_text
    assert "manual_decisions.json" in html_text


def test_vision_prompt_forbids_grammar_modernization_and_requires_neiste():
    prompt = ovc.build_vision_crop_prompt(
        {
            "lightonocr": "Rushák,",
            "tesseract": "Rusňák,",
            "pdf_text": "Rusnák,",
            "context_before": "V. Rozložník, Š. Roda, A. Abonyi, A.",
            "context_after": "Š. Ivanec) združení",
        }
    )
    assert "Rusnák," in prompt
    assert "[NEISTÉ]" in prompt
    assert "jazykovo opravovať" in prompt
