import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_fulltext_review_queue as exporter


def test_queue_uses_bibliography_page_mapping_not_stale_audit_pages():
    url = "https://sss.sk/wp-content/uploads/2011/10/Spravodaj-2012-1.pdf"
    record = {
        "id": 2814, "pages": "82", "pdf_url": url, "pdf_page_start": 44,
        "issues": [{"code": "empty_text", "severity": "high"}],
    }
    article = {"id": 2814, "pages": "82", "pdf_url": url}

    queue = exporter.build_queue({"records": [record]}, articles=[article])

    assert queue["incidents"][0]["pdf_links"] == [{"page": 45, "url": f"{url}#page=45"}]
    assert queue["incidents"][0]["decision_key"] == exporter.decision_key(record, "empty_text")


def test_queue_shows_current_bibliography_pages_without_changing_decision_identity():
    record = {
        "id": 3995, "pages": "", "status": "missing_page_range", "text_chars": 0, "words": 0,
        "issues": [{"code": "empty_text", "severity": "high"}],
    }
    article = {
        "id": 3995, "journal_id": "aragonit", "pages": "9-12",
        "pdf_url": "https://example.test/a.pdf", "pdf_page_start": 11, "pdf_page_offset": 0,
    }
    incident = exporter.build_queue({"records": [record]}, articles=[article])["incidents"][0]
    assert incident["pages"] == "9-12"
    assert incident["pdf_links"] == [{"page": 11, "url": "https://example.test/a.pdf#page=11"}]
    assert incident["decision_key"] == exporter.decision_key(record, "empty_text")


def test_build_queue_exports_only_active_non_ignored_incidents():
    audit = {
        "summary": {
            "generated_at": "2026-06-30T00:00:00+00:00",
            "ignored_outer_matter_records": 1,
            "records_without_text": 2,
            "duplicate_article_ids": 0,
        },
        "records": [
            {
                "id": 1,
                "line": 10,
                "title": "Chybný článok",
                "year": 2000,
                "status": "empty_text",
                "text_chars": 0,
                "words": 0,
                "issue_score": 300,
                "issues": [{"code": "empty_text", "severity": "high", "detail": "missing"}],
                "pdf_url": "https://example.test/a.pdf",
                "pdf_page_start": 5,
                "pdf_page_links": [{"page": 4, "url": "https://example.test/a.pdf#page=4"}],
            },
            {
                "id": 2,
                "line": 11,
                "title": "Obálka",
                "year": 2000,
                "ignored_reason": "outer_matter_page",
                "issue_score": 0,
                "issues": [],
            },
            {
                "id": 3,
                "line": 12,
                "title": "OK",
                "year": 2000,
                "issue_score": 0,
                "issues": [],
            },
            {
                "id": 4,
                "line": 13,
                "title": "Len layout",
                "year": 2001,
                "status": "ok",
                "text_chars": 1000,
                "words": 120,
                "issue_score": 30,
                "issues": [{"code": "cleanup_multispace_layout", "severity": "low", "detail": "layout"}],
            },
            {
                "id": 5,
                "line": 14,
                "title": "Diakritika aj layout",
                "year": 2002,
                "status": "ok",
                "text_chars": 1000,
                "words": 120,
                "issue_score": 130,
                "issues": [
                    {"code": "residual_bad_diacritic_tokens", "severity": "medium", "detail": "jaskyn"},
                    {"code": "cleanup_multispace_layout", "severity": "low", "detail": "layout"},
                ],
                "pdf_page_links": [{"page": 8, "url": "https://example.test/a.pdf#page=8"}],
            },
        ],
    }

    queue = exporter.build_queue(audit)

    assert queue["summary"]["active_incidents"] == 2
    assert queue["summary"]["high"] == 1
    assert queue["summary"]["first_year"] == 2000
    assert queue["summary"]["last_year"] == 2002
    assert queue["summary"]["ignored_outer_matter"] == 1
    assert queue["summary"]["auto_fixable_records_excluded"] == 1
    assert queue["incidents"][0]["id"] == 1
    assert queue["incidents"][0]["primary_label"] == "Chýba fulltext"
    assert queue["incidents"][0]["pdf_links"] == [{"page": 5, "url": "https://example.test/a.pdf#page=5"}]
    assert queue["incidents"][1]["id"] == 5
    assert queue["incidents"][1]["issue_codes"] == ["residual_bad_diacritic_tokens"]
    assert queue["incidents"][1]["auto_fixable_issue_codes"] == ["cleanup_multispace_layout"]
    assert queue["incidents"][1]["pdf_links"] == [{"page": 8, "url": "https://example.test/a.pdf#page=8"}]


def test_build_queue_filters_approved_fulltext_review_decisions():
    record = {
        "id": 81,
        "line": 40,
        "title": "Krátky text",
        "year": 1971,
        "status": "ok",
        "pages": "40",
        "text_chars": 12,
        "words": 2,
        "issue_score": 350,
        "issues": [{"code": "very_short_text", "severity": "high", "detail": "short"}],
        "pdf_url": "https://example.test/a.pdf",
        "pdf_page_start": 41,
        "pdf_page_end": 41,
    }
    incident = exporter.compact_incident(record)
    audit = {
        "summary": {"generated_at": "2026-06-30T00:00:00+00:00"},
        "records": [record],
    }
    decisions = {
        "schema_version": "sss-bibliografia/fulltext-review-decisions/v1",
        "decisions": [{"decision": "ok", "decision_key": incident["decision_key"], "article_id": "81"}],
    }

    queue = exporter.build_queue(audit, decisions)

    assert queue["summary"]["active_incidents"] == 0
    assert queue["summary"]["review_decisions_applied"] == 1
    assert queue["incidents"] == []


def test_needs_fix_decision_keeps_incident_active():
    record = {
        "id": 387,
        "status": "ok",
        "pages": "18",
        "text_chars": 26,
        "words": 2,
        "issues": [{"code": "very_short_text", "severity": "high"}],
    }
    key = exporter.decision_key(record, "very_short_text")

    queue = exporter.build_queue(
        {"records": [record]},
        {"decisions": [{"decision": "needs_fix", "decision_key": key, "article_id": "387"}]},
    )

    assert [incident["decision_key"] for incident in queue["incidents"]] == [key]
    assert queue["summary"]["review_decisions_applied"] == 0


def test_build_summary_omits_incident_payload():
    queue = {
        "generated_at": "2026-06-30T00:00:01+00:00",
        "source_generated_at": "2026-06-30T00:00:00+00:00",
        "summary": {"active_incidents": 2},
        "issue_labels": {"empty_text": "Chýba fulltext"},
        "incidents": [{"id": 1}, {"id": 2}],
    }

    summary = exporter.build_summary(queue)

    assert summary["summary"]["active_incidents"] == 2
    assert summary["issue_labels"]["empty_text"] == "Chýba fulltext"
    assert "incidents" not in summary
