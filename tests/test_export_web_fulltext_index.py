import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_web_fulltext_index as exporter


def test_export_index_writes_compact_search_records(tmp_path):
    chunks_path = tmp_path / "chunks.jsonl"
    output_dir = tmp_path / "fulltext"
    manifest_path = tmp_path / "fulltext_manifest.json"
    chunks_path.write_text(
        "\n".join(
            [
                json.dumps({"chunk_id": "a000001-c000-test", "article_id": 1, "journal_id": "spravodaj_sss", "year": 1970, "text": "Objav jaskyne v plnom texte."}),
                json.dumps({"chunk_id": "a000002-c000-test", "article_id": 2, "journal_id": "aragonit", "year": 2024, "text": "Mapa a plán podzemia."}),
                json.dumps({"chunk_id": "", "article_id": 3, "text": "Tento riadok sa preskočí."}),
            ]
        ),
        encoding="utf-8",
    )

    manifest = exporter.export_index(chunks_path, output_dir, manifest_path)

    spravodaj_records = json.loads((output_dir / "spravodaj_sss" / "1970.json").read_text(encoding="utf-8"))
    aragonit_records = json.loads((output_dir / "aragonit" / "2024.json").read_text(encoding="utf-8"))
    assert spravodaj_records == [
        {"id": "a000001-c000-test", "a": 1, "t": "Objav jaskyne v plnom texte."},
    ]
    assert aragonit_records == [
        {"id": "a000002-c000-test", "a": 2, "t": "Mapa a plán podzemia."},
    ]
    assert manifest["chunks"] == 2
    assert manifest["articles"] == 2
    assert manifest["version"] == 2
    assert {shard["path"] for shard in manifest["shards"]} == {
        "fulltext/aragonit/2024.json",
        "fulltext/spravodaj_sss/1970.json",
    }
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["bytes"] == sum(
        shard["bytes"] for shard in manifest["shards"]
    )


def test_export_replaces_stale_chunks_with_curated_text(tmp_path, monkeypatch):
    text = "Opravený obsah jaskyne. " * 220
    override = {"text": text, "journal_id": "spravodaj_sss", "year": 1970, "pdf_url": "https://example.test/a.pdf"}
    monkeypatch.setattr(exporter, "load_fulltext_overrides", lambda: {1: override})
    chunks_path = tmp_path / "chunks.jsonl"
    records = [
        {"chunk_id": "old-1", "article_id": 1, "journal_id": "spravodaj_sss", "year": 1970, "pdf_url": "https://example.test/a.pdf#page=3", "text": "chybný obsah"},
        {"chunk_id": "old-2", "article_id": 1, "journal_id": "spravodaj_sss", "year": 1970, "pdf_url": "https://example.test/a.pdf#page=4", "text": "ďalší chybný obsah"},
        {"chunk_id": "other", "article_id": 2, "journal_id": "spravodaj_sss", "year": 1970, "text": "iný článok"},
    ]
    chunks_path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in records), encoding="utf-8")
    manifest = exporter.export_index(chunks_path, tmp_path / "fulltext", tmp_path / "manifest.json")
    output = json.loads((tmp_path / "fulltext" / "spravodaj_sss" / "1970.json").read_text(encoding="utf-8"))
    corrected = [row for row in output if row["a"] == 1]
    assert len(corrected) > 1
    assert all("chybný obsah" not in row["t"] for row in corrected)
    assert "Opravený obsah jaskyne" in corrected[0]["t"]
    assert [row["t"] for row in output if row["a"] == 2] == ["iný článok"]
    assert manifest["chunks"] == len(output)
    assert manifest["articles"] == 2


def test_export_does_not_apply_override_to_different_source(tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, "load_fulltext_overrides", lambda: {
        1: {"text": "nesprávna náhrada", "journal_id": "spravodaj_sss", "year": 1970, "pdf_url": "https://example.test/a.pdf"}
    })
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(json.dumps({
        "chunk_id": "original", "article_id": 1, "journal_id": "spravodaj_sss",
        "year": 1970, "pdf_url": "https://example.test/other.pdf", "text": "pôvodný text",
    }), encoding="utf-8")
    exporter.export_index(chunks_path, tmp_path / "fulltext", tmp_path / "manifest.json")
    output = json.loads((tmp_path / "fulltext" / "spravodaj_sss" / "1970.json").read_text(encoding="utf-8"))
    assert output[0]["t"] == "pôvodný text"


def test_export_adds_verified_override_when_no_chunks_exist(tmp_path, monkeypatch):
    override = {"text": "Overený text článku", "journal_id": "spravodaj_sss", "year": 1970, "pdf_url": "https://example.test/a.pdf"}
    monkeypatch.setattr(exporter, "load_fulltext_overrides", lambda: {1: override, 2: override})
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text("", encoding="utf-8")
    articles = tmp_path / "articles.json"
    articles.write_text(json.dumps([
        {"id": 1, "year": 1970, "pdf_url": "https://example.test/a.pdf"},
        {"id": 2, "year": 1970, "pdf_url": "https://example.test/other.pdf"},
    ]), encoding="utf-8")

    manifest = exporter.export_index(chunks, tmp_path / "fulltext", tmp_path / "manifest.json", articles)

    output = json.loads((tmp_path / "fulltext" / "spravodaj_sss" / "1970.json").read_text(encoding="utf-8"))
    assert [(row["a"], row["t"]) for row in output] == [(1, "Overený text článku")]
    assert manifest["articles"] == 1


def test_published_index_keeps_corrected_text_and_article_boundaries():
    overrides = exporter.load_fulltext_overrides()
    ids = [289, 290, 291, 292, 566, 1502, 1782, 2579, 2598, 2803, *range(2806, 2815),
           3993, 3994, 4133, 4134, 4135, 4136, 4365, 4366, 4367, 4368, 4996, 5001, 5002]
    for article_id in ids:
        override = overrides[article_id]
        path = ROOT / "web" / "public" / "data" / "fulltext" / override["journal_id"] / f'{override["year"]}.json'
        records = json.loads(path.read_text(encoding="utf-8"))
        chunks = [row["t"] for row in records if row["a"] == article_id]
        expected = exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        assert chunks == [chunk["text"] for chunk in expected]

    assert "ZATOPENÁ PRIEPASŤ MORSKÉ OKO" not in overrides[4133]["text"]
    assert "International Relations of the Speleologists" not in overrides[289]["text"]
    assert "BOCNA PRITOKOVA CHODBA DO RIECISKA" not in overrides[3994]["text"]
    assert "PEDAGÓG JÁNOS EDE HANVAI" not in overrides[4996]["text"]
    assert "MOŠNICKÁ JASKYŇA V ZAČIATKOCH" not in overrides[5001]["text"]
    assert "relevant-\n\n20 2011\nVýskum krasu a jaskýň\nný." in overrides[4368]["text"]


def test_aragonit_2000_fulltexts_keep_boundaries_and_quality_review():
    cases = {
        3995: (11, 14, "BOCNA PRITOKOVA CHODBA DO RIECISKA", "MITTER, P. (1985)", "BOCNÉ CHODBY PRI PEKELNOM DÓME"),
        3996: (14, 16, "BOCNÉ CHODBY PRI PEKELNOM DÓME", "HOCHMUTH, Z. (1996)", "DOMERIAVANIE DEMÄNOVSKEJ JASKYNE MIERU"),
        3997: (17, 19, "DOMERIAVANIE DEMÄNOVSKEJ JASKYNE MIERU", "LUTONSKÝ, M. (1990)", "VLASTNOSTI SPELEOAEROSÓLOV"),
        3998: (19, 20, "VLASTNOSTI SPELEOAEROSÓLOV", "BOB RO, M. - HANCUtÁK", "ZAUJíMAVÉ NÁLEZY KOSTí"),
        3999: (21, 23, "ZAUJíMAVÉ NÁLEZY KOSTí", "OBUCH J., 1995", "TROGLOBIONTNÉ CHVOSTOSKOKY"),
    }
    overrides = exporter.load_fulltext_overrides()
    rows = json.loads((ROOT / "web/public/data/fulltext/aragonit/2000.json").read_text())
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (start, end, heading, ending, next_heading) in cases.items():
        override = overrides[article_id]
        assert (override["pdf_page_start"], override["pdf_page_end"]) == (start, end)
        assert override["text"].startswith(heading)
        assert ending in override["text"]
        assert next_heading not in override["text"]
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert any(
            incident["id"] == article_id and incident["primary_issue"] == "residual_bad_diacritic_tokens"
            for incident in queue["incidents"]
        )


def test_slovensky_kras_fulltexts_have_verified_ranges_and_leave_review_queue():
    overrides = exporter.load_fulltext_overrides()
    articles = {a["id"]: a for a in json.loads((ROOT / "web/src/data/articles.json").read_text())}
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, end, printed in [(4996, 47, "63-92"), (5001, 46, "179-211"), (5002, 48, "212-215")]:
        article = articles[article_id]
        assert article["pages"] == printed
        assert article["pdf_page_start"] == overrides[article_id]["pdf_page_start"]
        assert article["pdf_page_end"] == overrides[article_id]["pdf_page_end"] == end
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_spravodaj_fulltexts_use_verified_offset_pages():
    cases = {
        2536: (2013, 5, "Dear readers, dear cavers!", "chairman of the SSS"),
        2554: (2022, 5, "Slovak cavers in 2022", "total 101 155"),
        3505: (2022, 41, "Nebria", "Ján Lakota"),
        3521: (2022, 43, "Diablova diera", "Smerovník"),
        3525: (2022, 5, "speleo2025.org", "Petronela Ševčíková"),
    }
    overrides = exporter.load_fulltext_overrides()
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (year, page, first, last) in cases.items():
        override = overrides[article_id]
        assert override["pdf_page_start"] == override["pdf_page_end"] == page
        assert first in override["text"] and last in override["text"]
        rows = json.loads((ROOT / f"web/public/data/fulltext/spravodaj_sss/{year}.json").read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_spravodaj_multi_page_fulltexts_include_verified_ends():
    cases = {
        2540: (11, 18, "Let dragons nest"),
        2546: (43, 46, "not found any active watercourse"),
        2547: (47, 67, "Both caves are open"),
        2552: (90, 94, "penetration under Codula"),
        2562: (26, 32, "Little Carpathians"),
        2564: (36, 39, "20 individuals have been documented"),
    }
    overrides = exporter.load_fulltext_overrides()
    articles = {a["id"]: a for a in json.loads((ROOT / "web/src/data/articles.json").read_text())}
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (start, end, ending) in cases.items():
        override = overrides[article_id]
        assert (override["pdf_page_start"], override["pdf_page_end"]) == (start, end)
        assert (articles[article_id]["pdf_page_start"], articles[article_id]["pdf_page_end"]) == (start, end)
        assert ending in override["text"]
        rows = json.loads((ROOT / f'web/public/data/fulltext/spravodaj_sss/{override["year"]}.json').read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_corrected_short_and_low_density_articles_have_complete_indexed_text():
    cases = {
        2826: (61, 61, "Ľudovít Gaál"),
        2971: (63, 63, "Hasta pronto"),
        3046: (93, 93, "Stav rezervného fondu"),
        2995: (40, 40, "Kameninový banícky kahanec"),
        3735: (69, 69, "Mikuláš Erdős"),
        3356: (50, 51, "IX. ročník Zrazu"),
        2833: (38, 41, "Piatra Altarului"),
        2963: (36, 37, "dotiahnu do konca"),
        3086: (28, 32, "posunuli poznanie"),
        3114: (46, 54, "Mapu jaskyne bude stále musieť"),
        3121: (19, 26, "Pramienky informácií"),
        2561: (23, 25, "Map of the Partizánska Cave"),
        2553: (95, 98, "Schmidl, A."),
    }
    overrides = exporter.load_fulltext_overrides()
    articles = {a["id"]: a for a in json.loads((ROOT / "web/src/data/articles.json").read_text())}
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (start, end, ending) in cases.items():
        override = overrides[article_id]
        assert (override["pdf_page_start"], override["pdf_page_end"]) == (start, end)
        assert (articles[article_id]["pdf_page_start"], articles[article_id]["pdf_page_end"]) == (start, end)
        assert ending in override["text"]
        rows = json.loads((ROOT / f'web/public/data/fulltext/spravodaj_sss/{override["year"]}.json').read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_reextracted_corrupted_texts_have_verified_boundaries():
    cases = {
        3727: (17, 21, "nynější objevy"),
        3315: (50, 53, "13 256 m"),
        2848: (31, 34, "Celková hĺbka priepastí"),
        2947: (11, 14, "V najväčšom priestore jaskyne"),
        3063: (41, 42, "Foto: P. Huťka"),
        3227: (10, 22, "Problémy a možnosti speleológie"),
        3368: (13, 16, "Posledná skenovacia pozícia"),
        3660: (32, 37, "Halda pred jaskyňou Duva"),
    }
    overrides = exporter.load_fulltext_overrides()
    articles = {a["id"]: a for a in json.loads((ROOT / "web/src/data/articles.json").read_text())}
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (start, end, ending) in cases.items():
        override = overrides[article_id]
        assert (override["pdf_page_start"], override["pdf_page_end"]) == (start, end)
        assert (articles[article_id]["pdf_page_start"], articles[article_id]["pdf_page_end"]) == (start, end)
        assert ending in override["text"]
        rows = json.loads((ROOT / f'web/public/data/fulltext/spravodaj_sss/{override["year"]}.json').read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_verified_symbols_in_reextracted_articles_are_searchable():
    overrides = exporter.load_fulltext_overrides()
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    assert "CaCO3 + CO2 + H2O → Ca(HCO3)2" in overrides[2903]["text"]
    assert "← Rez štruktúrou" in overrides[3729]["text"]
    assert "↓ Výsek geologickej mapy" in overrides[3729]["text"]
    for article_id in (2903, 3729):
        override = overrides[article_id]
        rows = json.loads((ROOT / f'web/public/data/fulltext/spravodaj_sss/{override["year"]}.json').read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_two_page_articles_include_their_continuations_without_neighbors():
    cases = {
        2965: (41, 42, "39-40", "ostáva v rovine teórií", "Skalní duchovia"),
        3084: (22, 23, "20-21", "výskytu megalodontovej fauny", "Vtáčej jaskyne možno ďalej"),
    }
    overrides = exporter.load_fulltext_overrides()
    articles = {a["id"]: a for a in json.loads((ROOT / "web/src/data/articles.json").read_text())}
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    for article_id, (start, end, pages, included, excluded) in cases.items():
        override = overrides[article_id]
        assert (override["pdf_page_start"], override["pdf_page_end"]) == (start, end)
        assert (articles[article_id]["pages"], articles[article_id]["pdf_page_end"]) == (pages, end)
        assert included in override["text"] and excluded not in override["text"]
        rows = json.loads((ROOT / f'web/public/data/fulltext/spravodaj_sss/{override["year"]}.json').read_text())
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(override["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])


def test_2007_reviews_exclude_neighbor_and_graphic_artifacts():
    overrides = exporter.load_fulltext_overrides()
    queue = json.loads((ROOT / "web/public/data/fulltext_review_queue.json").read_text())
    first, second = overrides[2352]["text"], overrides[2353]["text"]
    assert "Moravský kras oplatí navštíviť" in first
    assert "Netuctová dvanástka" not in first
    assert "skupiny alebo klubu SSS" in second and "\ufffd" not in second
    rows = json.loads((ROOT / "web/public/data/fulltext/spravodaj_sss/2007.json").read_text())
    for article_id in (2352, 2353):
        assert [row["t"] for row in rows if row["a"] == article_id] == [
            chunk["text"] for chunk in exporter.chunk_text(exporter.clean_fulltext(overrides[article_id]["text"]), 3200, 350)
        ]
        assert all(incident["id"] != article_id for incident in queue["incidents"])
