#!/usr/bin/env python3
"""Step 1 of Hybrid OCR: Multi-source page extraction and multi-article slicing.

Extracts three independent immutable sources per PDF page into `data/ocr_work/`:
  A. PDF text layer (`pdftotext -raw` + `pdftotext -bbox-layout` XML coordinates)
  B. Tesseract (`slk`, TXT + TSV with word bounding boxes & confidence, OMP_THREAD_LIMIT=1)
  C. LightOnOCR-3-4B (`temperature=0.0`, `grounding` mode, 2048 px longest edge)
     via a configured LLMHub-compatible API or local Ollama (`num_gpu=33`, `think=False`).

Then slices `grounding` blocks by article boundaries using `data/articles_with_urls.json`.
Never logs or prints API keys. Never overwrites repository data files.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PIL import Image

import extract_pdf_fulltext as ef
from pdf_page_links import normalized_pdf_url

BASE_DIR = Path(__file__).resolve().parents[1]
WORK_ROOT = BASE_DIR / "data" / "ocr_work"
ARTICLES_PATH = BASE_DIR / "data" / "articles_with_urls.json"
DEFAULT_LLMHUB_ENV = Path.home() / ".config" / "goose" / "llmhub.env"
LLMHUB_ENDPOINT = os.environ.get("LLMHUB_ENDPOINT", "").strip()
OLLAMA_ENDPOINT = "http://localhost:11434/api/chat"
OLLAMA_DEFAULT_MODEL = "hf.co/richardyoung/LightOnOCR-3-4B-GGUF:Q8_0"

GROUNDING_TAG_RE = re.compile(
    r"!\[([a-z_]+\+?)\]\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)"
)
DROPPED_BLOCK_LABELS = {"header", "footer", "page_header", "page_footer", "page_number", "image"}
TITLE_BLOCK_LABELS = {"title", "section_header"}


@dataclass
class GroundingBlock:
    index: int
    label: str
    bbox_1000: tuple[int, int, int, int]
    text: str
    continues_previous: bool = False


@dataclass
class SpatialWord:
    text: str
    x1_1000: float
    y1_1000: float
    x2_1000: float
    y2_1000: float
    conf: float | None = None
    line_key: tuple[int, ...] | None = None
    pixel_bbox: tuple[int, int, int, int] | None = None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", stripped.lower()).strip()


def load_api_key_from_env_file(env_path: Path = DEFAULT_LLMHUB_ENV) -> str:
    """Read LLMHUB_API_KEY from env or env file without ever printing it."""
    key = os.environ.get("LLMHUB_API_KEY", "").strip()
    if key:
        return key
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "LLMHUB_API_KEY":
                return v.strip().strip("\"'")
    raise RuntimeError(f"LLMHUB_API_KEY not found in environment or {env_path}")


def parse_grounding_blocks(markdown_text: str) -> list[GroundingBlock]:
    """Parse LightOnOCR grounding output into ordered spatial blocks."""
    matches = list(GROUNDING_TAG_RE.finditer(markdown_text or ""))
    blocks: list[GroundingBlock] = []
    for idx, m in enumerate(matches):
        label = m.group(1)
        bbox = (int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown_text)
        raw_body = markdown_text[start:end].strip()
        # Strip leading markdown heading hashes while preserving actual text verbatim
        cleaned_body = re.sub(r"^#{1,6}\s+", "", raw_body)
        blocks.append(
            GroundingBlock(
                index=idx,
                label=label,
                bbox_1000=bbox,
                text=cleaned_body,
                continues_previous=label.endswith("+"),
            )
        )
    return blocks


def parse_pdftotext_bbox_xml(xml_text: str) -> list[SpatialWord]:
    """Parse `pdftotext -bbox-layout` XHTML/XML into normalized 0..1000 SpatialWords."""
    if not (xml_text or "").strip():
        return []
    # Strip XHTML namespace for clean ElementTree traversal
    cleaned_xml = re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1)
    root = ET.fromstring(cleaned_xml)
    page_el = root.find(".//page")
    if page_el is None:
        return []
    pw = float(page_el.attrib.get("width") or 1.0)
    ph = float(page_el.attrib.get("height") or 1.0)
    words: list[SpatialWord] = []
    line_idx = 0
    for line_el in page_el.iter("line"):
        line_idx += 1
        for w_el in line_el.findall("word"):
            txt = (w_el.text or "").strip()
            if not txt:
                continue
            x1 = float(w_el.attrib["xMin"]) * 1000.0 / pw
            y1 = float(w_el.attrib["yMin"]) * 1000.0 / ph
            x2 = float(w_el.attrib["xMax"]) * 1000.0 / pw
            y2 = float(w_el.attrib["yMax"]) * 1000.0 / ph
            words.append(
                SpatialWord(
                    text=txt,
                    x1_1000=round(x1, 2),
                    y1_1000=round(y1, 2),
                    x2_1000=round(x2, 2),
                    y2_1000=round(y2, 2),
                    conf=None,
                    line_key=(line_idx,),
                )
            )
    return words


def parse_tesseract_tsv(tsv_text: str, image_size: tuple[int, int] | None = None) -> list[SpatialWord]:
    """Parse Tesseract TSV into normalized 0..1000 SpatialWords with pixel bboxes & conf."""
    lines = [l for l in (tsv_text or "").splitlines() if l.strip()]
    if len(lines) <= 1:
        return []
    iw, ih = image_size or (0, 0)
    words: list[SpatialWord] = []
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) < 12:
            continue
        level = int(parts[0])
        left, top, width, height = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
        if level == 1 and (iw == 0 or ih == 0) and width > 0 and height > 0:
            iw, ih = width, height
            continue
        if level != 5:
            continue
        txt = parts[11].strip()
        if not txt:
            continue
        conf = float(parts[10])
        if iw <= 0 or ih <= 0:
            raise ValueError("Cannot normalize Tesseract TSV without page dimensions")
        words.append(
            SpatialWord(
                text=txt,
                x1_1000=round(left * 1000.0 / iw, 2),
                y1_1000=round(top * 1000.0 / ih, 2),
                x2_1000=round((left + width) * 1000.0 / iw, 2),
                y2_1000=round((top + height) * 1000.0 / ih, 2),
                conf=conf,
                line_key=(int(parts[2]), int(parts[3]), int(parts[4])),
                pixel_bbox=(left, top, left + width, top + height),
            )
        )
    return words


def find_articles_on_physical_page(
    articles: list[dict[str, Any]],
    pdf_url: str,
    physical_page: int,
) -> list[dict[str, Any]]:
    """Return articles whose physical PDF page range covers `physical_page`, in start order."""
    target_url = normalized_pdf_url(pdf_url)
    matched: list[tuple[int, int, dict[str, Any]]] = []
    for art in articles:
        if normalized_pdf_url(art.get("pdf_url")) != target_url:
            continue
        ps = ef.int_or_none(art.get("pdf_page_start"))
        pe = ef.int_or_none(art.get("pdf_page_end")) or ps
        if ps is None:
            p_start, p_end = ef.parse_page_range(art.get("pages") or "")
            if p_start is not None:
                off = ef.article_pdf_page_offset(art)
                ps = max(1, p_start + off)
                pe = max(ps, (p_end or p_start) + off)
        if ps is not None and pe is not None and ps <= physical_page <= pe:
            matched.append((ps, int(art["id"]), art))
    matched.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in matched]


def _title_match_score(block_text: str, article: dict[str, Any]) -> float:
    bt = norm_ascii(block_text)
    at = norm_ascii(article.get("title") or "")
    if not bt or not at:
        return 0.0
    if at in bt or (len(bt) >= 12 and bt in at):
        return 1.0
    a_tokens = [t for t in at.split() if len(t) >= 3]
    if not a_tokens:
        return 0.0
    b_set = set(bt.split())
    hits = sum(1 for t in a_tokens if t in b_set)
    return hits / len(a_tokens)


def slice_blocks_by_articles(
    blocks: list[GroundingBlock],
    page_articles: list[dict[str, Any]],
    physical_page: int,
) -> dict[str, Any]:
    """Assign non-header/non-image grounding blocks to article IDs on `physical_page`."""
    usable = [b for b in blocks if b.label not in DROPPED_BLOCK_LABELS and b.text.strip()]
    if not page_articles:
        return {
            "physical_page": physical_page,
            "boundary_status": "no_matching_articles",
            "articles": {"unassigned": [asdict(b) for b in usable]},
        }

    if len(page_articles) == 1:
        aid = str(page_articles[0]["id"])
        return {
            "physical_page": physical_page,
            "boundary_status": "single_article",
            "articles": {aid: [asdict(b) for b in usable]},
        }

    # Multi-article page: locate heading anchor block index for each article that starts on this page
    continuing = [a for a in page_articles if (ef.int_or_none(a.get("pdf_page_start")) or physical_page) < physical_page]
    starting = [a for a in page_articles if a not in continuing]

    anchors: list[tuple[int, str]] = []  # (usable_pos, article_id_str)
    missing_starts: list[int] = []
    for art in starting:
        best_pos = None
        best_score = 0.0
        for pos, blk in enumerate(usable):
            if blk.label not in TITLE_BLOCK_LABELS and len(blk.text) > 140:
                continue
            score = _title_match_score(blk.text, art)
            if blk.label in TITLE_BLOCK_LABELS:
                score += 0.15
            if score > best_score:
                best_score = score
                best_pos = pos
        if best_pos is not None and best_score >= 0.65:
            anchors.append((best_pos, str(art["id"])))
        else:
            missing_starts.append(int(art["id"]))

    anchors.sort(key=lambda x: x[0])
    grouped: dict[str, list[dict[str, Any]]] = {str(a["id"]): [] for a in page_articles}

    if not anchors:
        return {
            "physical_page": physical_page,
            "boundary_status": "needs_manual_boundary_review",
            "missing_article_starts": missing_starts,
            "articles": {"unassigned": [asdict(b) for b in usable]},
        }

    # Blocks before the first starting-article title belong to the continuing article (if any), else first anchor
    lead_aid = str(continuing[-1]["id"]) if continuing else anchors[0][1]
    for pos, blk in enumerate(usable):
        target_aid = lead_aid
        for anchor_pos, anchor_aid in anchors:
            if pos >= anchor_pos:
                target_aid = anchor_aid
        grouped.setdefault(target_aid, []).append(asdict(blk))

    status = "verified" if not missing_starts else "needs_manual_boundary_review"
    return {
        "physical_page": physical_page,
        "boundary_status": status,
        "missing_article_starts": missing_starts,
        "articles": grouped,
    }


def call_lighton_llmhub(png_2048: Path, mode: str = "grounding", timeout: int = 180) -> dict[str, Any]:
    if not LLMHUB_ENDPOINT:
        raise RuntimeError("Set LLMHUB_ENDPOINT before using the LLMHub provider.")
    api_key = load_api_key_from_env_file()
    b64 = base64.b64encode(png_2048.read_bytes()).decode("ascii")
    content: list[dict[str, Any]] = [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]
    if mode == "grounding":
        content.append({"type": "text", "text": "grounding"})
    payload = {
        "model": "LightOnOCR-3-4B",
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": 4096,
    }
    req = urllib.request.Request(
        LLMHUB_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.monotonic() - t0, 2)
    return {
        "provider": "llmhub",
        "model": "LightOnOCR-3-4B",
        "temperature": 0.0,
        "mode": mode,
        "elapsed_s": elapsed,
        "usage": data.get("usage"),
        "text": data["choices"][0]["message"]["content"],
    }


def call_lighton_ollama(
    png_2048: Path,
    mode: str = "grounding",
    model: str = OLLAMA_DEFAULT_MODEL,
    timeout: int = 720,
) -> dict[str, Any]:
    b64 = base64.b64encode(png_2048.read_bytes()).decode("ascii")
    prompt = "grounding" if mode == "grounding" else ""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt, "images": [b64]}],
        "think": False,
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_predict": 4096,
            "num_ctx": 6144,
            "num_gpu": 33,
            "num_thread": 4,
        },
    }
    req = urllib.request.Request(
        OLLAMA_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.monotonic() - t0, 2)
    return {
        "provider": "ollama",
        "model": model,
        "temperature": 0.0,
        "mode": mode,
        "elapsed_s": elapsed,
        "usage": {
            "prompt_eval_count": data.get("prompt_eval_count"),
            "eval_count": data.get("eval_count"),
        },
        "text": data.get("message", {}).get("content", ""),
    }


def extract_page(
    pdf_path: Path,
    physical_page: int,
    pdf_url: str = "",
    provider: str = "llmhub",
    dpi: int = 300,
    longest_edge: int = 2048,
    tess_lang: str = "slk",
    tess_psm: int = 3,
    force_lighton: bool = False,
    work_root: Path = WORK_ROOT,
    articles_path: Path = ARTICLES_PATH,
) -> Path:
    """Run Step 1 extraction on one PDF page and return its work directory."""
    page_dir = work_root / pdf_path.stem / f"page_{physical_page:03d}"
    page_dir.mkdir(parents=True, exist_ok=True)

    # 1. Render 300 DPI master PNG & 2048 px LightOn PNG
    png_300 = page_dir / "page_300dpi.png"
    if not png_300.exists():
        prefix = page_dir / "_render"
        subprocess.run(
            ["pdftoppm", "-f", str(physical_page), "-l", str(physical_page), "-r", str(dpi), "-png", str(pdf_path), str(prefix)],
            check=True,
        )
        rendered = sorted(page_dir.glob("_render*.png"))
        if not rendered:
            raise RuntimeError(f"pdftoppm produced no output for {pdf_path} page {physical_page}")
        rendered[0].replace(png_300)
        for extra in rendered[1:]:
            extra.unlink()

    with Image.open(png_300) as im_orig:
        orig_size = im_orig.size
        png_2048 = page_dir / "page_2048.png"
        if not png_2048.exists():
            im_scaled = im_orig.convert("RGB")
            im_scaled.thumbnail((longest_edge, longest_edge), Image.Resampling.LANCZOS)
            im_scaled.save(png_2048, format="PNG")
            scaled_size = im_scaled.size
        else:
            with Image.open(png_2048) as im_s:
                scaled_size = im_s.size

    # 2A. PDF text layer (-raw and -bbox-layout)
    raw_txt_path = page_dir / "pdftotext_raw.txt"
    bbox_xml_path = page_dir / "pdftotext_bbox.xml"
    if not raw_txt_path.exists():
        raw_out = subprocess.run(
            ["pdftotext", "-f", str(physical_page), "-l", str(physical_page), "-raw", str(pdf_path), "-"],
            capture_output=True, text=True, check=True,
        ).stdout
        raw_txt_path.write_text(raw_out, encoding="utf-8")
    if not bbox_xml_path.exists():
        xml_out = subprocess.run(
            ["pdftotext", "-f", str(physical_page), "-l", str(physical_page), "-bbox-layout", str(pdf_path), "-"],
            capture_output=True, text=True, check=True,
        ).stdout
        bbox_xml_path.write_text(xml_out, encoding="utf-8")

    # 2B. Tesseract TXT + TSV (with OMP_THREAD_LIMIT=1 for cgroup quota compatibility)
    tess_txt_path = page_dir / "tesseract.txt"
    tess_tsv_path = page_dir / "tesseract.tsv"
    if not tess_txt_path.exists() or not tess_tsv_path.exists():
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        base_out = page_dir / "tesseract"
        subprocess.run(
            ["tesseract", str(png_300), str(base_out), "-l", tess_lang, "--psm", str(tess_psm), "txt", "tsv"],
            env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    # 2C. LightOnOCR-3-4B (grounding, cached)
    lighton_md_path = page_dir / "lightonocr_grounding.md"
    lighton_meta: dict[str, Any] = {"cached": True}
    if force_lighton or not lighton_md_path.exists():
        if provider == "llmhub":
            res = call_lighton_llmhub(png_2048, mode="grounding")
        elif provider == "ollama":
            res = call_lighton_ollama(png_2048, mode="grounding")
        else:
            raise ValueError(f"Unsupported LightOn provider: {provider}")
        lighton_md_path.write_text(res["text"], encoding="utf-8")
        lighton_meta = {k: v for k, v in res.items() if k != "text"}
        lighton_meta["cached"] = False

    # 3. Slice blocks by articles on this physical page
    articles = json.loads(articles_path.read_text(encoding="utf-8")) if articles_path.exists() else []
    inferred_url = pdf_url
    if not inferred_url:
        # Match by cached filename suffix `<hash>_<filename.pdf>`
        fname = pdf_path.name.split("_", 1)[-1]
        for a in articles:
            u = a.get("pdf_url") or ""
            if u.rstrip("/").endswith("/" + fname):
                inferred_url = u
                break

    page_articles = find_articles_on_physical_page(articles, inferred_url, physical_page) if inferred_url else []
    blocks = parse_grounding_blocks(lighton_md_path.read_text(encoding="utf-8"))
    slices = slice_blocks_by_articles(blocks, page_articles, physical_page=physical_page)
    (page_dir / "slices.json").write_text(json.dumps(slices, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    meta = {
        "extracted_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "pdf_path": str(pdf_path.relative_to(BASE_DIR)) if pdf_path.is_relative_to(BASE_DIR) else str(pdf_path),
        "pdf_sha256": sha256_file(pdf_path),
        "pdf_url": inferred_url,
        "physical_page": physical_page,
        "dpi": dpi,
        "orig_image_size": list(orig_size),
        "lighton_image_size": list(scaled_size),
        "tesseract": {"lang": tess_lang, "psm": tess_psm},
        "lighton": lighton_meta,
        "page_article_ids": [a["id"] for a in page_articles],
        "boundary_status": slices["boundary_status"],
    }
    (page_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return page_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True, help="Path to cached PDF file.")
    parser.add_argument("--page", type=int, required=True, help="1-based physical PDF page number.")
    parser.add_argument("--pdf-url", default="", help="Optional canonical PDF URL.")
    parser.add_argument("--provider", choices=("llmhub", "ollama"), default="llmhub")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--tess-lang", default="slk")
    parser.add_argument("--tess-psm", type=int, default=3)
    parser.add_argument("--force-lighton", action="store_true")
    args = parser.parse_args()

    out_dir = extract_page(
        pdf_path=args.pdf.resolve(),
        physical_page=args.page,
        pdf_url=args.pdf_url,
        provider=args.provider,
        dpi=args.dpi,
        tess_lang=args.tess_lang,
        tess_psm=args.tess_psm,
        force_lighton=args.force_lighton,
    )
    slices = json.loads((out_dir / "slices.json").read_text(encoding="utf-8"))
    print(
        f"Extracted {out_dir}: boundary_status={slices['boundary_status']}, "
        f"articles={ {k: len(v) for k, v in slices['articles'].items()} }"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
