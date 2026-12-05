"""Tests for assembling verified OCR text, CER/WER metrics, and safe override export."""

from __future__ import annotations

import json
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ocr_apply_verified as oav


def _write_fixture_page(page_dir: Path, decisions: dict | None = None) -> None:
    page_dir.mkdir(parents=True, exist_ok=True)
    (page_dir / "comparison.json").write_text(
        json.dumps(
            {
                "physical_page": 30,
                "pdf_url": "https://www.ssj.sk/sk/user_files/Aragonit5_komplet.pdf",
                "boundary_status": "verified",
                "summary": {"total_tokens": 6, "auto_confirmed_tokens": 1, "uncertain_count": 1},
                "articles": {
                    "4007": {
                        "block_count": 2,
                        "token_count": 6,
                        "auto_confirmed_count": 1,
                        "uncertain_count": 1,
                        "auto_confirmed": [
                            {
                                "block_index": 1,
                                "token_index": 0,
                                "chosen": "Väčšina",
                                "lightonocr": "Väčšina",
                                "tesseract": "Väčšina",
                                "pdf_text": "Väcšina",
                                "tesseract_conf": 96.0,
                            }
                        ],
                        "blocks": [
                            {
                                "block_index": 1,
                                "label": "text",
                                "bbox_1000": [30, 260, 320, 440],
                                "continues_previous": False,
                                "tokens": [
                                    {"index": 0, "text": "Väčšina", "status": "auto_confirmed"},
                                    {"index": 1, "text": "vápence", "status": "agreed"},
                                    {"index": 2, "text": "silického", "status": "agreed"},
                                ],
                            },
                            {
                                "block_index": 2,
                                "label": "text+",
                                "bbox_1000": [336, 140, 626, 260],
                                "continues_previous": True,
                                "tokens": [
                                    {
                                        "index": 0,
                                        "text": "príkovru.",
                                        "status": "uncertain",
                                        "item_id": "p030_a4007_b02_t000",
                                    },
                                    {"index": 1, "text": "Okrajové", "status": "agreed"},
                                    {"index": 2, "text": "polja.", "status": "agreed"},
                                ],
                            },
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    if decisions is not None:
        (page_dir / "manual_decisions.json").write_text(
            json.dumps({"decisions": decisions}),
            encoding="utf-8",
        )


def test_assembles_continues_previous_blocks_and_audit_log(tmp_path: Path):
    pdir = tmp_path / "page_030"
    _write_fixture_page(
        pdir,
        decisions={"p030_a4007_b02_t000": {"chosen": "príkrovu.", "status": "confirmed"}},
    )

    assembled = oav.assemble_article("4007", [pdir])
    assert assembled["unresolved_count"] == 0
    assert assembled["has_neiste"] is False
    # `text+` joined onto previous paragraph with a space, not a paragraph break
    assert assembled["text"] == "Väčšina vápence silického príkrovu. Okrajové polja."
    assert "príkovru." in assembled["audit_markdown"]
    assert "príkrovu." in assembled["audit_markdown"]


def test_blocks_override_export_when_unresolved_or_neiste_or_existing_override(tmp_path: Path):
    pdir = tmp_path / "page_030"
    _write_fixture_page(pdir, decisions=None)

    unresolved = oav.assemble_article("4007", [pdir])
    assert unresolved["unresolved_count"] == 1

    overrides_path = tmp_path / "fulltext_overrides.json"
    overrides_path.write_text('{"3070": {"text": "keep me"}}\n', encoding="utf-8")

    # 1. Rejects unresolved items
    with pytest.raises(ValueError, match="unresolved"):
        oav.export_to_overrides(
            unresolved,
            overrides_path=overrides_path,
            article_meta={"id": 4007, "journal_id": "aragonit", "year": 2000, "pdf_url": "https://x/a.pdf", "pdf_page_start": 30, "pdf_page_end": 30},
        )

    # 2. Rejects [NEISTÉ] marker
    _write_fixture_page(
        pdir,
        decisions={"p030_a4007_b02_t000": {"chosen": "[NEISTÉ]", "status": "uncertain"}},
    )
    with_neiste = oav.assemble_article("4007", [pdir])
    assert with_neiste["has_neiste"] is True
    with pytest.raises(ValueError, match="NEISTÉ"):
        oav.export_to_overrides(
            with_neiste,
            overrides_path=overrides_path,
            article_meta={"id": 4007, "journal_id": "aragonit", "year": 2000, "pdf_url": "https://x/a.pdf", "pdf_page_start": 30, "pdf_page_end": 30},
        )

    # 3. Succeeds when confirmed, creates backup, and refuses silent overwrite without force=True
    _write_fixture_page(
        pdir,
        decisions={"p030_a4007_b02_t000": {"chosen": "príkrovu.", "status": "confirmed"}},
    )
    clean = oav.assemble_article("4007", [pdir])
    bak = oav.export_to_overrides(
        clean,
        overrides_path=overrides_path,
        article_meta={"id": 4007, "journal_id": "aragonit", "year": 2000, "pdf_url": "https://x/a.pdf", "pdf_page_start": 30, "pdf_page_end": 30},
    )
    assert bak.exists()
    saved = json.loads(overrides_path.read_text(encoding="utf-8"))
    assert saved["3070"]["text"] == "keep me"
    assert saved["4007"]["text"] == "Väčšina vápence silického príkrovu. Okrajové polja."

    with pytest.raises(ValueError, match="already exists"):
        oav.export_to_overrides(
            clean,
            overrides_path=overrides_path,
            article_meta={"id": 4007, "journal_id": "aragonit", "year": 2000, "pdf_url": "https://x/a.pdf", "pdf_page_start": 30, "pdf_page_end": 30},
            force=False,
        )


def test_cer_and_wer_metrics():
    metrics = oav.compute_cer_wer("Silická radnica 1S25 m", "Silická ľadnica 1525 m")
    assert 0.05 < metrics["cer"] < 0.15
    assert metrics["wer"] == pytest.approx(2 / 4)
