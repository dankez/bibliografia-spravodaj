# Odovzdanie: opravy fulltextov a OCR

Tento dokument je určený správcovi, ktorý prevezme projekt na inom počítači.
Cieľom je obnoviť aktuálne dáta, pokračovať v kontrole článkov podľa pôvodných
PDF a neprísť o ručne overené opravy. Stav je zachytený k 5. 12. 2026.

## Stav a význam výsledkov

- Lokálna fronta má **380 incidentov**: 3 vysoké, 62 stredných a 315 nízkych.
  Prevádzkový ukazovateľ je **285/665**; nie je to počet nezávisle
  overených bezchybných článkov. Pôvodný snapshot s presne 665 položkami sa
  nenašiel; najstarší dohľadateľný mal 652.
- Produkčný web mal pri overení 5. 12. 2026 **416 incidentov** a commit
  `43db085567d02cf4fa1d5d09f8ce8128ad887457`. Rozdiel 36 je čistý rozdiel
  veľkosti fronty, nie dôkaz 36 úplne bezchybných článkov.
- Výsledky kontroly sú v samostatnej vetve `handoff/ocr-20261205`. Jej push
  nenahrádza schválené nasadenie na produkciu.
- Články 4000, 4010, 4011, 4012, 4017 a 4018 boli v poslednej rozpracovanej
  dávke rekonštruované podľa PDF. Podklady tejto dávky sú medzi dôkazmi
  odovzdania. Dávka sa pred prerušením relácie nedokončila.
- Nezávislý audit vybral 14 rizikových článkov: pri 6 našiel zostávajúce
  poškodenie a 3 neboli úplne overené. Kategórie sa prekrývajú a vzorka nie
  je reprezentatívna pre celý súbor. Z 237 dohľadateľných vyradených položiek
  sa text zmenil pri 168 a pri 69 zostal nezmenený. Zmiznutie incidentu teda
  samo osebe nedokazuje opravu.

## Obnovenie na inom počítači

V repozitári sú aj veľké PDF a delené archívy. Pred klonovaním si pripravte
dostatok voľného miesta; pôvodná PDF cache mala približne 14 GB vrátane
rozbalených kópií. Príkazy sú pre Linux alebo prostredie s kompatibilným shellom:

```bash
git clone --branch handoff/ocr-20261205 https://github.com/dankez/bibliografia-spravodaj.git
cd bibliografia-spravodaj
```

Komprimované snapshoty troch bežne ignorovaných dátových súborov sú v
`handoff/data/`. Pred rozbalením sa uistite, že cieľové súbory ešte neexistujú:

```bash
test ! -e data/article_fulltext.jsonl && gzip -dc handoff/data/article_fulltext.jsonl.gz > data/article_fulltext.jsonl
test ! -e data/research_chunks.jsonl && gzip -dc handoff/data/research_chunks.jsonl.gz > data/research_chunks.jsonl
test ! -e data/research_knowledge.sqlite && gzip -dc handoff/data/research_knowledge.sqlite.gz > data/research_knowledge.sqlite
sha256sum -c handoff/data/SHA256SUMS
```

Ak niektorý cieľ už existuje, príkaz ho neprepíše. Najprv porovnajte jeho
kontrolný súčet a zálohujte ho. Tieto snapshoty sú pôvodné výskumné dáta,
nie automaticky aktualizovaný výsledok posledných opráv. Aktuálne overené
opravy majú prednosť v `data/fulltext_overrides.json` a webových shardoch.
SQLite databáza tiež môže byť staršia ako aktuálny webový index.

Časť veľkých originálnych PDF je v `data/pdf_cache/` uložená ako delený ZIP
(`.zip`, `.z01`, prípadne ďalšie časti). Ak potrebné PDF chýba, obnovte iba
konkrétny archív; nemeníte jeho vstupné časti. Napríklad:

```bash
mkdir -p data/ocr_work
zip -s 0 data/pdf_cache/0091306b57_36_1998.pdf.zip --out data/ocr_work/jedno-pdf.zip
unzip -l data/ocr_work/jedno-pdf.zip
unzip data/ocr_work/jedno-pdf.zip -d data/ocr_work
```

Pri ďalšom archíve zmeňte meno vstupu aj výstupu a najprv skontrolujte obsah.
Ak sú časti archívu neúplné alebo PDF chýba aj v repozitári, získajte
príslušný originál z jeho bibliografického odkazu. Nepredpokladajte, že
cache alebo staré metadáta obsahujú správny rozsah strán.

Základné nástroje sú Python 3, Poppler (`pdfinfo`, `pdftotext`, `pdftoppm`),
`zip`, `unzip`, `gzip` a pre testy `pytest`. Web potrebuje Node.js aspoň
22.12 a závislosti z `web/package-lock.json`. Tesseract so slovenskými a
českými jazykovými dátami je potrebný iba pri zvolenom lokálnom OCR;
posledné ručné opravy používali PDF a vizuálnu kontrolu, nie Tesseract ani
externé OCR API.

## Dátové vrstvy a pravidlá integrity

- `data/articles.json`, `data/articles_with_urls.json` a
  `web/src/data/articles.json` obsahujú bibliografické metadáta. Rozlišujte
  tlačenú stranu a fyzickú stranu PDF.
- `data/fulltext_overrides.json` obsahuje overené náhrady textu a zdrojové
  identifikátory. `data/fulltext_review_decisions.json` obsahuje rozhodnutia
  viazané na konkrétny `decision_key`.
- `web/public/data/fulltext/` obsahuje 140 webových shardov.
  `web/public/data/fulltext_manifest.json` opisuje ich počty a veľkosti.
- `web/public/data/fulltext_review_queue.json` je aktuálna zmiešaná fronta;
  `web/src/data/fulltext_review_summary.json` musí mať rovnaký `summary`.
  `source_generated_at` je zámerne `null`.
- `data/article_fulltext.jsonl`, `data/research_chunks.jsonl` a výskumná SQLite
  databáza sú samostatné vrstvy. Ich snapshoty neprenášajú nové opravy
  automaticky. Pred rozhodnutím o ich aktualizácii porovnajte obsah a zálohujte
  ich; nerozbiehajte ich plošný rebuild počas opravy jednotlivej dávky.

Pred každou dávkou zálohujte overrides, rozhodnutia, frontu, súhrn, manifest
a všetkých 140 shardov. Pri zmene metadát zálohujte aj všetky ich zrkadlá.
Zaznamenajte hash výskumných chunkov a pred/po stav konkrétnych článkov.
Po dávke porovnajte všetky shardy: meniť sa smú iba cieľové záznamy. Overte
počty, bajty, počty znakov a chunkov v manifeste a zhodu fronty so súhrnom.

**Nebezpečenstvo:** `scripts/export_web_fulltext_index.py` maže JSON súbory
v cieľovom priečinku. Nikdy ho nesmerujte na existujúci index. Prípadný
export vytvorte izolovane a až po porovnaní selektívne preneste overené
zmeny. Samotný nový audit ani export nenahrádza zmiešanú frontu: mohol by
odstrániť stále nevyriešené incidenty.

`scripts/ocr_apply_verified.py` je experimentálny a má známe nedostatky
bezpečnosti zápisu. Nepoužívajte ho ako jedinú ochranu produkčných dát.
Hybridné OCR je návrh, nie dôkaz dokončenej ani bezpečne overenej automatizácie.

## Postup opravy jedného článku

1. Vyberte aktuálny incident z fronty. Overte ID, názov, autora, číslo
   časopisu a príslušné PDF. Ak rozsah nesedí, hľadajte v celom čísle.
2. Získajte výstup `pdftotext -layout` alebo `-bbox-layout` a zobrazte všetky
   fyzické PDF strany článku pomocou `pdftoppm`. Textová vrstva nie je dôkaz
   správneho poradia stĺpcov.
3. Porovnajte celý článok: začiatok a koniec, názov, autora, odseky a stĺpce,
   čísla, názvy, popisy obrázkov, tabuľky, literatúru a susedné články.
   Jednoznačný OCR preklep možno opraviť podľa kontextu celej vety; mená,
   čísla a odborné údaje overte v PDF.
4. Zachovajte dobové formulácie a pôvodné tlačové chyby. Nevymýšľajte
   nečitateľný text ani vety spájajúce pomiešané stĺpce. Neistý alebo
   neúplný článok ponechajte vo fronte.
5. Zapíšte iba overený cieľový text a autentické rozhodnutie. Aktualizujte
   iba príslušné webové chunky, manifest a incident. Doložte ID, názov,
   pôvodný a nový stav, fyzické aj tlačené strany a rozsah kontroly.
6. Overte integritu celej dávky a spustite príslušné existujúce testy. Pri
   hlásení oddeľte skutočné opravy, falošné poplachy, čiastočné opravy a
   nevyriešené prípady.

Neisté položky **154, 421, 428, 433 a 778** zachovajte, kým sa ich zdroj
spoľahlivo neoverí. Pri 154 sú nečitateľné časti kresleného humoru; pri 433
a 778 sa nepodarilo spoľahlivo lokalizovať správny obsah. Nový audit nemusí
vrátiť každý z týchto existujúcich incidentov.

## OCR a ďalšie kroky

Experimentálne skripty `scripts/ocr_*.py` a ich testy sú prenesené. Návrh
porovnáva textovú vrstvu, Tesseract a ďalší OCR
zdroj; sám o sebe nezaručuje správnosť ani bezpečný zápis. Pred nasadením
nového OCR najprv vykonajte izolovaný pilot s ručne overeným referenčným
prepisom a merajte chyby znakov, slov, mien a čísel. Neodosielajte PDF ani
výrezy externým službám bez osobitného súhlasu.

Publikovaná verzia skriptu nemá prednastavenú adresu vzdialenej služby.
Pri jej výslovne schválenom použití treba nastaviť `LLMHUB_ENDPOINT` a
príslušný kľúč mimo repozitára; údaje o internom prostredí neboli zverejnené.

Ďalšia práca: dokončiť prerušenú dávku, overiť zostávajúce incidenty a
auditovať aj prípady už vyradené z Kontroly. Uprednostnite úplnosť a vernosť
pred počítadlom. Preskúmajte bezpečnostné nedostatky zápisu OCR a opravte
zastaralé testové očakávania až po potvrdení zdrojom.

Pri predchádzajúcich testoch zostali známe neaktuálne očakávania pre nadpis
ID 3995 a incidenty 387/4001; niektoré testy s `tmp_path` boli vynechané.
Posledná rozpracovaná dávka nemá potvrdenú úplnú testovaciu sadu. Nepovažujte
staršie čiastočné výsledky za úspech celého test suite.

Zachované dôkazy sú v `handoff/evidence/` a historické správy v
`reports/review_log/`. Neobsahujú všetky dočasné obrázky, pracovné snapshoty
ani úplný prepis relácie. Originálne PDF a aktuálne projektové dáta sú zdroj
pravdy. Pri práci na zdieľanom počítači spúšťajte náročné úlohy sériovo a
rešpektujte dostupné systémové zdroje.
