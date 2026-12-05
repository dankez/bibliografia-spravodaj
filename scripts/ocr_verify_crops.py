#!/usr/bin/env python3
"""Step 3 of Hybrid OCR: Padded line crops, optional Vision check, and static HTML review sheet.

Generates clean 300-DPI line crops (`item_id.png`) plus highlighted preview crops
(`item_id_box.png`) for every disputed token in `uncertain_items.json`, optionally
queries a `VisionCropProvider`, and writes a self-contained static `review_sheet.html`
(with inline base64 PNGs) that exports `manual_decisions.json`.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from ocr_extract_page import LLMHUB_ENDPOINT, OLLAMA_ENDPOINT, load_api_key_from_env_file


def build_vision_crop_prompt(item: dict[str, Any]) -> str:
    return (
        "Skontroluj sporné slovo/výraz priamo podľa priloženého originálneho výrezu riadku.\n\n"
        f"Okolitý kontext: ... {item.get('context_before', '')} [SPORNÉ] {item.get('context_after', '')} ...\n"
        "Alternatívne OCR čítania:\n"
        f"- LightOnOCR: {item.get('lightonocr', '')}\n"
        f"- Tesseract: {item.get('tesseract', '')}\n"
        f"- PDF vrstva: {item.get('pdf_text', '')}\n\n"
        "Pravidlá:\n"
        "- Urči presne to, čo je skutočne vytlačené v origináli.\n"
        "- Nesnaž sa text jazykovo opravovať ani modernizovať historické tvary.\n"
        "- Nemeň odbornú terminológiu (napr. 'polja') ani vlastné mená bez vizuálneho dôkazu.\n"
        "- Ak miesto nie je spoľahlivo čitateľné, vráť presne: [NEISTÉ]\n\n"
        "Vráť JSON objekt v tvare: "
        '{"reading": "...", "confidence": "high|medium|low", "note": "..."}'
    )


class VisionCropProvider:
    def read_crop(self, crop_png: Path, item: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class LLMHubVisionCropProvider(VisionCropProvider):
    def __init__(self, model: str = "Mistral-Small-4-119B-2603", timeout: int = 90) -> None:
        self.model = model
        self.timeout = timeout
        self._api_key = load_api_key_from_env_file()

    def read_crop(self, crop_png: Path, item: dict[str, Any]) -> dict[str, Any]:
        b64 = base64.b64encode(crop_png.read_bytes()).decode("ascii")
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": build_vision_crop_prompt(item)},
                    ],
                }
            ],
            "temperature": 0.0,
            "max_tokens": 256,
        }
        req = urllib.request.Request(
            LLMHUB_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw = data["choices"][0]["message"]["content"].strip()
        return {"model": self.model, "raw_response": raw}


class OllamaVisionCropProvider(VisionCropProvider):
    def __init__(self, model: str = "granite3.2-vision:latest", timeout: int = 180) -> None:
        self.model = model
        self.timeout = timeout

    def read_crop(self, crop_png: Path, item: dict[str, Any]) -> dict[str, Any]:
        b64 = base64.b64encode(crop_png.read_bytes()).decode("ascii")
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": build_vision_crop_prompt(item), "images": [b64]}],
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": 256},
        }
        req = urllib.request.Request(
            OLLAMA_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {"model": self.model, "raw_response": data.get("message", {}).get("content", "").strip()}


def crop_item_images(
    page_img: Image.Image,
    pixel_bbox: list[int] | tuple[int, int, int, int],
    crops_dir: Path,
    item_id: str,
    pad_x: int = 180,
    pad_y: int = 28,
) -> tuple[Path, Path]:
    """Save clean crop (`item_id.png`) and highlighted preview crop (`item_id_box.png`)."""
    iw, ih = page_img.size
    x1, y1, x2, y2 = [int(v) for v in pixel_bbox]
    cx1 = max(0, x1 - pad_x)
    cy1 = max(0, y1 - pad_y)
    cx2 = min(iw, x2 + pad_x)
    cy2 = min(ih, y2 + pad_y)

    clean_crop = page_img.crop((cx1, cy1, cx2, cy2)).convert("RGB")
    clean_path = crops_dir / f"{item_id}.png"
    clean_crop.save(clean_path, format="PNG")

    boxed_crop = clean_crop.copy()
    draw = ImageDraw.Draw(boxed_crop)
    # Draw highlight 5 px outside the word bbox so diacritics/carons are never obscured
    bx1 = max(1, (x1 - cx1) - 5)
    by1 = max(1, (y1 - cy1) - 6)
    bx2 = min(boxed_crop.width - 2, (x2 - cx1) + 5)
    by2 = min(boxed_crop.height - 2, (y2 - cy1) + 5)
    draw.rectangle((bx1, by1, bx2, by2), outline=(220, 38, 38), width=2)
    box_path = crops_dir / f"{item_id}_box.png"
    boxed_crop.save(box_path, format="PNG")
    return clean_path, box_path


def _render_review_html(
    meta: dict[str, Any],
    items: list[dict[str, Any]],
    box_b64_map: dict[str, str],
    vision_map: dict[str, dict[str, Any]],
) -> str:
    rows_html: list[str] = []
    for idx, u in enumerate(items, start=1):
        iid = u["item_id"]
        aid = html.escape(str(u.get("article_id", "")))
        lo = u.get("lightonocr") or ""
        ts = u.get("tesseract") or ""
        pt = u.get("pdf_text") or ""
        vis = vision_map.get(iid, {}).get("raw_response", "")

        # Collect distinct non-empty candidate strings while labelling their sources
        cand_sources: dict[str, list[str]] = {}
        for label, val in (("LightOnOCR", lo), ("Tesseract", ts), ("PDF vrstva", pt)):
            if val:
                cand_sources.setdefault(val, []).append(label)

        # Default prefill: if 2 of 3 sources agree verbatim (and non-empty), pre-populate input for fast review
        default_val = ""
        for val, srcs in cand_sources.items():
            if len(srcs) >= 2:
                default_val = val
                break

        btns_html: list[str] = []
        for val, srcs in cand_sources.items():
            esc_val = html.escape(val, quote=True)
            badge = " + ".join(srcs)
            is_two = "cand-strong" if len(srcs) >= 2 else ""
            btns_html.append(
                f'<button type="button" class="cand-btn {is_two}" data-target="{iid}" data-val="{esc_val}">'
                f'<span class="cand-val">{esc_val}</span>'
                f'<span class="cand-src">{html.escape(badge)}</span></button>'
            )
        btns_html.append(
            f'<button type="button" class="cand-btn cand-uncertain" data-target="{iid}" data-val="[NEISTÉ]">'
            f'<span class="cand-val">[NEISTÉ]</span><span class="cand-src">nečitateľné</span></button>'
        )

        vis_block = (
            f'<div class="vis-note"><strong>Vision návrh:</strong> {html.escape(vis)}</div>' if vis else ""
        )
        conf_str = f" (Tesseract conf: {u['tesseract_conf']}%)" if u.get("tesseract_conf") is not None else ""

        rows_html.append(
            f"""
            <section class="item-card" data-item-id="{iid}" data-article-id="{aid}">
              <div class="item-head">
                <div>
                  <span class="item-num">#{idx}</span>
                  <span class="badge-art">Článok ID {aid}</span>
                  <span class="item-id">{html.escape(iid)}</span>
                </div>
                <div class="reason">{html.escape(u.get('reason', ''))}{html.escape(conf_str)}</div>
              </div>
              <div class="crop-wrap">
                <img src="data:image/png;base64,{box_b64_map[iid]}" alt="Výrez {html.escape(iid)}" />
              </div>
              <div class="ctx-line">
                … {html.escape(u.get('context_before', ''))}
                <mark>{html.escape(lo or ts or pt)}</mark>
                {html.escape(u.get('context_after', ''))} …
              </div>
              {vis_block}
              <div class="controls">
                <div class="cand-list">{''.join(btns_html)}</div>
                <div class="final-input-wrap">
                  <label for="in_{iid}">Potvrdený tvar:</label>
                  <input id="in_{iid}" type="text" class="final-input" data-item-id="{iid}" value="{html.escape(default_val, quote=True)}" placeholder="Vyber tlačidlo alebo uprav podľa výrezu..." />
                </div>
              </div>
            </section>
            """
        )

    pdf_name = html.escape(str(meta.get("pdf_path", "")))
    phys_page = int(meta.get("physical_page", 0))
    total = len(items)

    return f"""<!DOCTYPE html>
<html lang="sk">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Kontrola OCR výrezov – strana {phys_page} ({pdf_name})</title>
  <style>
    :root {{
      --bg: #f8fafc; --card: #ffffff; --border: #cbd5e1; --text: #0f172a;
      --muted: #475569; --accent: #0284c7; --strong-bg: #ecfdf5; --strong-bd: #10b981;
      --warn-bg: #fef2f2; --warn-bd: #ef4444;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 0 0 4rem; font-family: system-ui, -apple-system, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.45;
    }}
    header {{
      position: sticky; top: 0; z-index: 20; background: #0f172a; color: #f8fafc;
      padding: 0.85rem 1.5rem; display: flex; flex-wrap: wrap; gap: 1rem;
      align-items: center; justify-content: space-between; box-shadow: 0 2px 8px rgba(0,0,0,0.18);
    }}
    header h1 {{ margin: 0; font-size: 1.05rem; font-weight: 600; }}
    header .sub {{ font-size: 0.82rem; color: #cbd5e1; }}
    .toolbar {{ display: flex; gap: 0.6rem; align-items: center; flex-wrap: wrap; }}
    .status-pill {{
      background: #1e293b; border: 1px solid #334155; padding: 0.35rem 0.75rem;
      border-radius: 999px; font-size: 0.85rem; font-weight: 600;
    }}
    button.action-btn {{
      background: var(--accent); color: #fff; border: none; border-radius: 6px;
      padding: 0.45rem 0.9rem; font-size: 0.88rem; font-weight: 600; cursor: pointer;
    }}
    button.action-btn.secondary {{ background: #334155; }}
    main {{ max-width: 1080px; margin: 1.25rem auto; padding: 0 1rem; display: grid; gap: 1rem; }}
    .item-card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 10px;
      padding: 1rem 1.15rem; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }}
    .item-card.resolved {{ border-left: 5px solid #10b981; }}
    .item-card.unresolved {{ border-left: 5px solid #f59e0b; }}
    .item-head {{
      display: flex; justify-content: space-between; align-items: baseline;
      flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.65rem;
    }}
    .item-num {{ font-weight: 700; color: var(--accent); margin-right: 0.4rem; }}
    .badge-art {{
      background: #e0f2fe; color: #0369a1; font-weight: 600; font-size: 0.78rem;
      padding: 0.15rem 0.5rem; border-radius: 4px; margin-right: 0.4rem;
    }}
    .item-id {{ font-family: monospace; font-size: 0.78rem; color: var(--muted); }}
    .reason {{ font-family: monospace; font-size: 0.78rem; color: #b45309; }}
    .crop-wrap {{
      background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 6px;
      padding: 0.5rem; overflow-x: auto; margin-bottom: 0.6rem;
    }}
    .crop-wrap img {{ display: block; max-height: 115px; height: auto; image-rendering: auto; }}
    .ctx-line {{ font-size: 0.92rem; color: var(--muted); margin-bottom: 0.65rem; }}
    .ctx-line mark {{
      background: #fef08a; color: #0f172a; padding: 0.05rem 0.3rem;
      border-radius: 3px; font-weight: 600;
    }}
    .vis-note {{
      background: #f0f9ff; border-left: 3px solid #0284c7; padding: 0.4rem 0.65rem;
      font-size: 0.84rem; margin-bottom: 0.65rem;
    }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; justify-content: space-between; }}
    .cand-list {{ display: flex; flex-wrap: wrap; gap: 0.45rem; }}
    .cand-btn {{
      display: inline-flex; flex-direction: column; align-items: flex-start;
      background: #f8fafc; border: 1px solid #94a3b8; border-radius: 6px;
      padding: 0.3rem 0.65rem; cursor: pointer; transition: all 0.12s;
    }}
    .cand-btn:hover {{ border-color: var(--accent); background: #e0f2fe; }}
    .cand-btn.cand-strong {{ background: var(--strong-bg); border-color: var(--strong-bd); }}
    .cand-btn.cand-uncertain {{ background: var(--warn-bg); border-color: var(--warn-bd); }}
    .cand-val {{ font-family: monospace; font-size: 0.95rem; font-weight: 700; color: var(--text); }}
    .cand-src {{ font-size: 0.7rem; color: var(--muted); }}
    .final-input-wrap {{ display: flex; align-items: center; gap: 0.45rem; flex: 1; min-width: 260px; justify-content: flex-end; }}
    .final-input-wrap label {{ font-size: 0.82rem; font-weight: 600; color: var(--muted); white-space: nowrap; }}
    .final-input {{
      font-family: monospace; font-size: 0.96rem; padding: 0.4rem 0.6rem;
      border: 1px solid #64748b; border-radius: 6px; width: 230px; font-weight: 600;
    }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Kontrola sporných OCR miest – fyzická strana {phys_page}</h1>
      <div class="sub">{pdf_name} · Originálny 300 DPI výrez je jediný zdroj pravdy (neopravovať dobovú gramatiku)</div>
    </div>
    <div class="toolbar">
      <span class="status-pill" id="progressPill">Vyplnené: 0 / {total}</span>
      <button type="button" class="action-btn secondary" id="copyBtn">Skopírovať JSON</button>
      <button type="button" class="action-btn" id="downloadBtn">Stiahnuť manual_decisions.json</button>
    </div>
  </header>
  <main>
    {''.join(rows_html)}
  </main>
  <script>
    const META = {json.dumps({"physical_page": phys_page, "pdf_path": meta.get("pdf_path", "")}, ensure_ascii=False)};
    function refreshProgress() {{
      const inputs = [...document.querySelectorAll('.final-input')];
      let filled = 0;
      for (const inp of inputs) {{
        const card = inp.closest('.item-card');
        if (inp.value.trim() !== '') {{
          filled++;
          card.classList.add('resolved');
          card.classList.remove('unresolved');
        }} else {{
          card.classList.add('unresolved');
          card.classList.remove('resolved');
        }}
      }}
      document.getElementById('progressPill').textContent = `Vyplnené: ${{filled}} / ${{inputs.length}}`;
    }}
    document.querySelectorAll('.cand-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const inp = document.getElementById('in_' + btn.dataset.target);
        inp.value = btn.dataset.val;
        refreshProgress();
      }});
    }});
    document.querySelectorAll('.final-input').forEach(inp => {{
      inp.addEventListener('input', refreshProgress);
    }});
    function buildPayload() {{
      const decisions = {{}};
      document.querySelectorAll('.final-input').forEach(inp => {{
        const val = inp.value.trim();
        if (val !== '') {{
          decisions[inp.dataset.itemId] = {{
            chosen: val,
            status: val === '[NEISTÉ]' ? 'uncertain' : 'confirmed'
          }};
        }}
      }});
      return {{
        schema: 'sss-bibliografia/ocr-manual-decisions/v1',
        physical_page: META.physical_page,
        pdf_path: META.pdf_path,
        reviewed_at: new Date().toISOString(),
        decisions
      }};
    }}
    document.getElementById('downloadBtn').addEventListener('click', () => {{
      const blob = new Blob([JSON.stringify(buildPayload(), null, 2) + '\\n'], {{type: 'application/json'}});
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'manual_decisions.json';
      a.click();
    }});
    document.getElementById('copyBtn').addEventListener('click', async () => {{
      await navigator.clipboard.writeText(JSON.stringify(buildPayload(), null, 2));
      const b = document.getElementById('copyBtn');
      const old = b.textContent;
      b.textContent = 'Skopírované ✓';
      setTimeout(() => b.textContent = old, 1500);
    }});
    refreshProgress();
  </script>
</body>
</html>
"""


def prepare_crops_and_review_html(
    page_dir: Path,
    vision_provider: VisionCropProvider | None = None,
) -> dict[str, Any]:
    meta = json.loads((page_dir / "meta.json").read_text(encoding="utf-8"))
    uncertain_doc = json.loads((page_dir / "uncertain_items.json").read_text(encoding="utf-8"))
    items = uncertain_doc.get("uncertain_items") or []

    crops_dir = page_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    box_b64_map: dict[str, str] = {}
    vision_map: dict[str, dict[str, Any]] = {}

    with Image.open(page_dir / "page_300dpi.png") as page_img:
        for u in items:
            iid = u["item_id"]
            clean_path, box_path = crop_item_images(page_img, u["pixel_bbox"], crops_dir, iid)
            box_b64_map[iid] = base64.b64encode(box_path.read_bytes()).decode("ascii")
            if vision_provider is not None:
                vision_map[iid] = vision_provider.read_crop(clean_path, u)

    if vision_map:
        (page_dir / "vision_decisions.json").write_text(
            json.dumps(
                {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(), "decisions": vision_map},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    review_html_path = page_dir / "review_sheet.html"
    html_str = _render_review_html(meta, items, box_b64_map, vision_map)
    review_html_path.write_text(html_str, encoding="utf-8")
    return {
        "crop_count": len(items),
        "crops_dir": crops_dir,
        "review_html_path": review_html_path,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page-dir", type=Path, required=True, help="Path to `page_NNN` work directory.")
    parser.add_argument("--vision", choices=("none", "llmhub", "ollama"), default="none")
    parser.add_argument("--vision-model", default="")
    args = parser.parse_args()

    vp: VisionCropProvider | None = None
    if args.vision == "llmhub":
        vp = LLMHubVisionCropProvider(model=args.vision_model or "Mistral-Small-4-119B-2603")
    elif args.vision == "ollama":
        vp = OllamaVisionCropProvider(model=args.vision_model or "granite3.2-vision:latest")

    out = prepare_crops_and_review_html(args.page_dir.resolve(), vision_provider=vp)
    print(f"Prepared {out['crop_count']} crops -> {out['review_html_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
