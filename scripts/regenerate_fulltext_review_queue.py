#!/usr/bin/env python3
"""Regenerate the /kontrola/ fulltext review queue from data in the repository.

The original pipeline needed reports/fulltext_quality_audit.json, which is
gitignored and therefore missing in GitHub Actions; the queue silently stayed
at the last locally generated state. This script rebuilds the audit from the
fulltext shards that are committed under web/public/data/fulltext/ plus the
article metadata and review decisions, then writes the queue and summary the
web UI reads.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audit_fulltext_quality as audit
import export_fulltext_review_queue as exporter

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ARTICLES_PATH = BASE_DIR / "web" / "src" / "data" / "articles.json"
DEFAULT_MANIFEST_PATH = BASE_DIR / "web" / "public" / "data" / "fulltext_manifest.json"
DEFAULT_DECISIONS_PATH = BASE_DIR / "data" / "fulltext_review_decisions.json"
DEFAULT_QUEUE_PATH = BASE_DIR / "web" / "public" / "data" / "fulltext_review_queue.json"
DEFAULT_SUMMARY_PATH = BASE_DIR / "web" / "src" / "data" / "fulltext_review_summary.json"

CHUNK_ORDINAL_RE = re.compile(r"-c(\d+)-")


def int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def chunk_ordinal(chunk_id: str) -> int:
    match = CHUNK_ORDINAL_RE.search(chunk_id or "")
    return int(match.group(1)) if match else 0


def join_chunks(chunks: list[str]) -> str:
    """Join overlapping search chunks back into one article text."""
    text = ""
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        if not text:
            text = chunk
            continue
        overlap = 0
        max_overlap = min(len(text), len(chunk), 800)
        for size in range(max_overlap, 49, -1):
            if text.endswith(chunk[:size]):
                overlap = size
                break
        if overlap:
            text += chunk[overlap:]
        else:
            text += "\n\n" + chunk
    return text


def load_article_texts(manifest_path: Path) -> dict[int, str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    chunks_by_article: dict[int, list[tuple[int, str]]] = collections.defaultdict(list)
    for shard in manifest.get("shards", []):
        shard_path = manifest_path.parent / shard["path"]
        for chunk in json.loads(shard_path.read_text(encoding="utf-8")):
            article_id = int_or_none(chunk.get("a"))
            if article_id is not None and chunk.get("t"):
                chunks_by_article[article_id].append(
                    (chunk_ordinal(str(chunk.get("id") or "")), str(chunk["t"]))
                )
    return {
        article_id: join_chunks([text for _, text in sorted(chunks)])
        for article_id, chunks in chunks_by_article.items()
    }


def build_records(articles: list[dict[str, Any]], texts: dict[int, str]) -> list[dict[str, Any]]:
    records = []
    for line, article in enumerate(articles, start=1):
        if not article.get("pdf_url"):
            continue
        article_id = int_or_none(article.get("id"))
        text = texts.get(article_id, "") if article_id is not None else ""
        records.append(
            {
                "id": article_id,
                "_line": line,
                "title": article.get("title"),
                "year": int_or_none(article.get("year")) or article.get("year"),
                "issue": article.get("issue"),
                "pages": article.get("pages"),
                "pdf_url": article.get("pdf_url"),
                "pdf_page_start": int_or_none(article.get("pdf_page_start")),
                "pdf_page_end": int_or_none(article.get("pdf_page_end")),
                "status": "ok" if text.strip() else "missing_page_range",
                "text_source": "web_shards",
                "text": text,
            }
        )
    return records


def build_audit(records: list[dict[str, Any]]) -> dict[str, Any]:
    args = argparse.Namespace(
        min_chars=300,
        min_words=30,
        min_chars_per_page=600,
        min_words_per_page=80,
        bad_token_threshold=1,
        hyphen_linebreak_threshold=100,
        multispace_threshold=500,
        format_char_threshold=25,
        duplicate_min_chars=500,
    )
    audited = []
    for record in records:
        signals, issues = audit.classify_record(record, args)
        issues, ignored_reason = audit.ignore_outer_matter_issues(record, issues, None)
        audited.append(audit.compact_record(record, signals, issues, None, ignored_reason))
    duplicates = audit.duplicate_groups(records, args.duplicate_min_chars)
    return {
        "summary": audit.make_summary(records, audited, duplicates),
        "records": audited,
        "duplicate_groups": duplicates,
    }


def write_if_changed(path: Path, payload: dict[str, Any]) -> bool:
    """Write only when content changed, ignoring generation timestamps."""
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None
        if isinstance(existing, dict):
            comparable_existing = {k: v for k, v in existing.items() if k not in ("generated_at", "source_generated_at")}
            comparable_new = {k: v for k, v in payload.items() if k not in ("generated_at", "source_generated_at")}
            if comparable_existing == comparable_new:
                return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate fulltext review queue from repository shards.")
    parser.add_argument("--articles", type=Path, default=DEFAULT_ARTICLES_PATH)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--decisions", type=Path, default=DEFAULT_DECISIONS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_QUEUE_PATH)
    parser.add_argument("--summary-output", type=Path, default=DEFAULT_SUMMARY_PATH)
    args = parser.parse_args()

    articles = json.loads(args.articles.read_text(encoding="utf-8"))
    texts = load_article_texts(args.manifest)
    records = build_records(articles, texts)
    audit_payload = build_audit(records)
    queue = exporter.build_queue(audit_payload, exporter.read_decisions(args.decisions), articles)

    queue_changed = write_if_changed(args.output, queue)
    summary_changed = write_if_changed(args.summary_output, exporter.build_summary(queue))
    summary = queue["summary"]
    print(
        f"records={len(records)} active_incidents={summary['active_incidents']} "
        f"high={summary['high']} medium={summary['medium']} low={summary['low']} "
        f"decisions_applied={summary['review_decisions_applied']}"
    )
    print(f"queue_changed={queue_changed} summary_changed={summary_changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
