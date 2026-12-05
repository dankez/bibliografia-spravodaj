#!/usr/bin/env python3
"""Domain lexicon built from existing sss-bibliografia JSON datasets.

Used exclusively for OCR validation and near-miss flagging (never for silent
text replacement). Zero external dependencies.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
ARTICLES_PATH = BASE_DIR / "data" / "articles_with_urls.json"
CAVES_PATH = BASE_DIR / "web" / "src" / "data" / "caves.json"
CAVE_ALIASES_PATH = BASE_DIR / "data" / "cave_aliases.json"
GEOMORPH_PATH = BASE_DIR / "data" / "geomorphology_regions.json"

WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", flags=re.UNICODE)

# Curated core speleological, karst, and geological terms (including frequent inflections)
# that general spellcheckers/LLMs often misclassify as typos (e.g. "polja", "príkrovu").
KARST_TERMS: tuple[str, ...] = (
    "polje", "polja", "poljí",
    "škrapy", "škrapov", "škrapové",
    "závrt", "závrty", "závrtov", "závrtu",
    "uvaly", "úvaly", "uvalov",
    "ponor", "ponory", "ponorov", "ponorový",
    "výver", "vývery", "výverová", "výverovú",
    "vyvieračka", "vyvieračky", "vyvieračku", "vyvieračiek",
    "príkrov", "príkrovu", "príkrovy", "príkrovov",
    "wettersteinské", "wettersteinských", "wettersteinského",
    "strednotriasové", "strednotriasových", "druhohorné",
    "sintrová", "sintrovej", "sintrovú", "sintrové",
    "stalaktit", "stalaktity", "stalagmit", "stalagmity", "stalagnát", "stalagnáty",
    "brčko", "brčká", "brčkami", "speleotémy", "speleotém",
    "korózia", "koróznou", "koróznej", "erózia", "eróznou", "eróznej",
    "kras", "krasu", "krasový", "krasové", "krasových", "krasovými", "krasovatenie",
    "pseudokras", "pseudokrasu", "fytokras", "endokras", "exokras",
    "troglobiont", "troglobiontné", "troglofil", "trogloxén", "biospeleológia",
    "chiropterológia", "osteológia", "paleontológia", "karsológia", "karsologická",
    "sifón", "sifóny", "sifónom", "komín", "komíny", "priepasť", "priepasti", "priepastí",
    "blokdiagram", "blokdiagramom", "travertín", "travertínové", "travertínových",
    "aragonit", "aragonitová", "kalcit", "dolomit", "dolomitov", "vápenec", "vápence", "vápencoch",
)


@dataclass(frozen=True)
class NearMatch:
    term: str
    category: str
    distance: int


def strip_token_punct(token: str) -> str:
    return token.strip(" \t\r\n.,;:!?()[]{}„“”\"'«»–—/")


def bounded_levenshtein(a: str, b: str, max_distance: int = 2) -> int:
    """Return Optimal String Alignment (Damerau-Levenshtein) distance if <= max_distance, else max_distance + 1."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > max_distance:
        return max_distance + 1
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        curr = [i] + [max_distance + 1] * lb
        lo = max(1, i - max_distance)
        hi = min(lb, i + max_distance)
        row_min = curr[0]
        for j in range(lo, hi + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            val = min(
                prev[j] + 1,
                curr[j - 1] + 1,
                prev[j - 1] + cost,
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                val = min(val, prev2[j - 2] + 1)
            curr[j] = val
            if val < row_min:
                row_min = val
        if row_min > max_distance:
            return max_distance + 1
        prev2 = prev
        prev = curr
    return prev[lb] if prev[lb] <= max_distance else max_distance + 1


class DomainLexicon:
    def __init__(
        self,
        cave_names: set[str],
        author_surnames: set[str],
        region_names: set[str],
        karst_terms: set[str],
    ) -> None:
        self.cave_names = cave_names
        self.author_surnames = author_surnames
        self.region_names = region_names
        self.karst_terms = karst_terms

        # Indexed single-word vocabulary by category (preserving canonical casing)
        self._candidates: list[tuple[str, str, str]] = []  # (lower, canonical, category)
        seen: set[tuple[str, str]] = set()

        def add_words(phrases: set[str], category: str) -> None:
            for phrase in phrases:
                for w in WORD_RE.findall(phrase):
                    if len(w) < 3:
                        continue
                    lw = w.lower()
                    if (lw, category) not in seen:
                        seen.add((lw, category))
                        self._candidates.append((lw, w, category))

        add_words(cave_names, "cave")
        add_words(author_surnames, "author")
        add_words(region_names, "region")
        add_words(karst_terms, "karst_term")

        self._known_lower: set[str] = {lw for lw, _, _ in self._candidates}
        # Bucket by word length for fast bounded edit-distance lookup
        self._by_len: dict[int, list[tuple[str, str, str]]] = {}
        for item in self._candidates:
            self._by_len.setdefault(len(item[0]), []).append(item)

    def is_known_token(self, token: str) -> bool:
        cleaned = strip_token_punct(token)
        if not cleaned:
            return False
        return cleaned.lower() in self._known_lower

    def find_near_matches(self, token: str, max_distance: int = 2) -> list[NearMatch]:
        """Find close lexicon entries (1 <= edit distance <= max_distance) for suspicious tokens."""
        cleaned = strip_token_punct(token)
        if len(cleaned) < 5:
            return []
        lw = cleaned.lower()
        hits: list[NearMatch] = []
        for length in range(max(3, len(lw) - max_distance), len(lw) + max_distance + 1):
            for cand_lw, canonical, category in self._by_len.get(length, ()):
                if cand_lw == lw:
                    continue
                dist = bounded_levenshtein(lw, cand_lw, max_distance=max_distance)
                if 1 <= dist <= max_distance:
                    hits.append(NearMatch(term=canonical, category=category, distance=dist))
        hits.sort(key=lambda h: (h.distance, h.category, h.term))
        return hits


@lru_cache(maxsize=1)
def load_default_lexicon(
    articles_path: Path = ARTICLES_PATH,
    caves_path: Path = CAVES_PATH,
    cave_aliases_path: Path = CAVE_ALIASES_PATH,
    geomorph_path: Path = GEOMORPH_PATH,
) -> DomainLexicon:
    cave_names: set[str] = set()
    if caves_path.exists():
        for row in json.loads(caves_path.read_text(encoding="utf-8")):
            name = (row.get("name") or "").strip()
            if name:
                cave_names.add(name)
            for alias in row.get("aliases") or []:
                if alias and alias.strip():
                    cave_names.add(alias.strip())
            area = (row.get("area") or "").strip()
            if area:
                cave_names.add(area)

    if cave_aliases_path.exists():
        alias_data = json.loads(cave_aliases_path.read_text(encoding="utf-8"))
        for entry in alias_data.get("aliases") or []:
            canon = (entry.get("canonical") or "").strip()
            if canon:
                cave_names.add(canon)
            for alias in entry.get("aliases") or []:
                if alias and alias.strip():
                    cave_names.add(alias.strip())

    author_surnames: set[str] = set()
    if articles_path.exists():
        for art in json.loads(articles_path.read_text(encoding="utf-8")):
            for raw_author in art.get("authors") or []:
                surname = raw_author.split(",", 1)[0].strip()
                if len(surname) >= 3 and surname.lower() != "anonymus":
                    author_surnames.add(surname)
            for cave in art.get("caves") or []:
                if cave and cave.strip():
                    cave_names.add(cave.strip())

    region_names: set[str] = {"Slovenský kras", "Aggtelekský kras", "Moravský kras"}
    if geomorph_path.exists():
        geo = json.loads(geomorph_path.read_text(encoding="utf-8"))
        for section in ("areas", "caves"):
            for key, meta in (geo.get(section) or {}).items():
                if key:
                    for part in key.split("/"):
                        if part.strip():
                            region_names.add(part.strip())
                if isinstance(meta, dict):
                    for field in ("local_area", "geomorph_unit", "geomorph_subunit", "geomorph_part", "geomorph_parent", "geomorph_area"):
                        val = (meta.get(field) or "").strip()
                        if val and not val.startswith("mimo "):
                            region_names.add(val)

    return DomainLexicon(
        cave_names=cave_names,
        author_surnames=author_surnames,
        region_names=region_names,
        karst_terms=set(KARST_TERMS),
    )
