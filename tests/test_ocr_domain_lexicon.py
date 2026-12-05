"""Tests for the domain lexicon built from existing repository datasets."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ocr_domain_lexicon as lex


def test_loads_repository_caves_authors_and_karst_terms():
    domain = lex.load_default_lexicon()

    assert len(domain.cave_names) >= 850
    assert len(domain.author_surnames) >= 900
    assert "Domica" in domain.cave_names
    assert "Jasovská jeskyně" in domain.cave_names
    assert "Lucinkiewicz" in domain.author_surnames
    assert "Rusnák" in domain.author_surnames
    assert "Rozložník" in domain.author_surnames
    assert "Slovenský kras" in domain.region_names


def test_recognizes_valid_karst_and_domain_tokens_including_polja():
    domain = lex.load_default_lexicon()

    for valid in ("polje", "polja", "škrapy", "závrty", "uvaly", "príkrovu", "Domica", "Rusnák", "Lucinkiewicz"):
        assert domain.is_known_token(valid), f"Expected {valid!r} to be recognized"

    for corrupted in ("Domicia", "Rushák", "prívokov", "krajinnnej"):
        assert not domain.is_known_token(corrupted), f"Expected {corrupted!r} NOT to be recognized"


def test_finds_near_domain_matches_without_auto_replacing():
    domain = lex.load_default_lexicon()

    domicia_hits = domain.find_near_matches("Domicia", max_distance=2)
    assert any(h.term == "Domica" and h.category == "cave" and h.distance == 1 for h in domicia_hits)

    rushak_hits = domain.find_near_matches("Rushák", max_distance=2)
    assert any(h.term == "Rusnák" and h.category == "author" and h.distance == 1 for h in rushak_hits)

    prikovru_hits = domain.find_near_matches("príkovru", max_distance=2)
    assert any(h.term == "príkrovu" and h.category == "karst_term" and h.distance <= 2 for h in prikovru_hits)

    aggletek_hits = domain.find_near_matches("Aggletekský", max_distance=2)
    assert any(h.term == "Aggtelekský" and h.category == "region" and h.distance <= 2 for h in aggletek_hits)

    swap_hits = domain.find_near_matches("Gombasceká", max_distance=2)
    assert any(h.term == "Gombasecká" and h.category == "cave" and h.distance == 1 for h in swap_hits)
