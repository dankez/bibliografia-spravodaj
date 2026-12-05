# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich existujúcich článkoch sa opravili jednotlivé chybné podoby.
Výskyty a ich poloha boli overené v textovej vrstve lokálnych PDF pomocou
`pdftotext -bbox-layout`; diakritika bola doplnená podľa jazykového kontextu.
Články obsahujú ďalšie poškodenia a všetky zostávajú v Kontrole. Celé články
sa negenerovali ani sa nepreskupovali stĺpce.

| ID | Oprava | Originál, fyzická strana |
|---:|---|---|
| 3928 | `Fantastických jaskýn` → `Fantastických jaskýň` | Aragonit 3, 40 |
| 3954 | `neolitického cloveka` → `neolitického človeka` | Aragonit 4, 17 |
| 3957 | `podla coho` → `podľa čoho` | Aragonit 4, 21 |
| 3969 | `Dolné casti` → `Dolné časti` | Aragonit 4, 31 |
| 3993 | `vyclenil tri vývojové` → `vyčlenil tri vývojové` | Aragonit 5, 5 |
| 3995 | `pricom úplne zaplavuje` → `pričom úplne zaplavuje` | Aragonit 5, 11 |
| 3996 | `pricom nadalej` → `pričom naďalej` | Aragonit 5, 15 |
| 3997 | `Podla možností` → `Podľa možností` | Aragonit 5, 17 |
| 3998 | `povrchové casti tela` → `povrchové časti tela` | Aragonit 5, 19 |
| 3999 | `Podla výsledkov zo zím` → `Podľa výsledkov zo zím` | Aragonit 5, 21 |

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole **483** položiek. Dávka
  čiastočne opravila 10 rôznych článkov, ktoré už boli čiastočne opravované.
  Celkovo bolo doteraz doložených najmenej **32** čiastočne opravených
  článkov; presný počet nie je bezpečne známy pre prekryvy dávok.
- Desať incidentov cieľových ID bolo prevzatých z čerstvého auditu. Ďalších
  **471** sa zachovalo zo starej fronty a je s čerstvým auditom sémanticky
  zhodných. **421 a 428** zostávajú staré neisté nálezy, ktoré čerstvý audit
  nedetekuje. Fronta je zmiešaná, `source_generated_at` je prázdne. Iný
  incident mimo cieľových ID nezmizol, nepribudol ani sa nezmenil.
- Predchádzajúci nesúlad medzi override a existujúcim indexom pri ID
  **3954, 3957 a 3969** nebol plošne prepisovaný. V oboch existujúcich
  verziách sa selektívne opravili len jednoznačne overené výskyty.
- Snapshot a podklady sú v `.review-session-20261203-current`. Všetkých
  **140 shardov** sa sémanticky porovnalo; mimo cieľových ID zostali články
  a ich metadáta nezmenené. Manifest sa prepočítal a nezávisle overil.
  `data/research_chunks.jsonl` sa neprebudoval a jeho SHA-256 sa nezmenil.
- Cielené testy: **30 passed, 1 failed**. Zlyhanie je známe zastarané
  očakávanie chybného nadpisu ID 3995. Samostatná kontrola zostávajúcich
  asercií zistila aj zastarané očakávania nadpisov **3996 a 3999**, iné
  zlyhania nezistila. Testy sa nemenili.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.
