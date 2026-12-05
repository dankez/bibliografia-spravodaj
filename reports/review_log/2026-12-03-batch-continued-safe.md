# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich existujúcich článkoch bola opravená diakritika jednotlivých
výskytov. Ich znenie a poloha boli overené v textovej vrstve lokálnych PDF
pomocou `pdftotext -bbox-layout`. Poškodenia inde v článkoch zostávajú, preto
všetky tieto články zostávajú v Kontrole. Celé články sa negenerovali ani
nepreskupovali.

| ID | Oprava | Originál, fyzická strana |
|---:|---|---|
| 3911 | `líniu, pricom` → `líniu, pričom` | Aragonit 3, 14 |
| 3914 | `Pocas hibernácie` → `Počas hibernácie` | Aragonit 3, 22 |
| 3959 | `chodbe, pricom` → `chodbe, pričom` | Aragonit 4, 25 |
| 3960 | `novoobjavené casti` → `novoobjavené časti` | Aragonit 4, 25 |
| 3963 | `prevádzky sa zacala` → `prevádzky sa začala` | Aragonit 4, 28 |
| 3965 | `jaskýn zacala` → `jaskýn začala` | Aragonit 4, 29 |
| 3973 | `juhovýchodnej casti` → `juhovýchodnej časti` | Aragonit 4, 35 |
| 3974 | `vstupné casti` → `vstupné časti` | Aragonit 4, 36 |
| 3977 | `výskumnej cinnosti` → `výskumnej činnosti` | Aragonit 4, 41 |
| 3978 | `sprevádzali pocas` → `sprevádzali počas` | Aragonit 4, 42 |

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole **483** položiek.
  Doteraz je doložených najmenej **32** čiastočne opravených článkov;
  presný celkový počet nie je bezpečne známy pre prekryvy dávok.
- Desať incidentov cieľových ID bolo prevzatých z čerstvého auditu. Ďalších
  **471** sa zachovalo z predchádzajúcej fronty a je s čerstvým auditom
  sémanticky zhodných. **421 a 428** zostávajú staré neisté nálezy, ktoré
  čerstvý audit nedetekuje. Fronta je zmiešaná, `source_generated_at` je
  prázdne. Iný incident mimo cieľových ID nezmizol, nepribudol ani sa
  nezmenil.
- Predchádzajúci nesúlad medzi override a existujúcim indexom pri ID
  **3911, 3914, 3963, 3965, 3973, 3974, 3977 a 3978** nebol plošne
  prepisovaný. V oboch existujúcich verziách sa selektívne opravili len
  jednoznačne overené výskyty.
- Snapshot, PDF súradnice a izolovaný kandidát sú v
  `.review-session-20261203-continued-safe`. Všetkých **140 shardov** sa
  sémanticky porovnalo; mimo cieľových ID zostali články a ich metadáta
  nezmenené. Manifest sa prepočítal a nezávisle overil.
  `data/research_chunks.jsonl` sa neprebudoval a jeho SHA-256 sa nezmenil.
- Cielené testy: **30 passed, 1 failed**. Zlyhanie je známe zastarané
  očakávanie chybného nadpisu ID 3995. Samostatná kontrola zostávajúcich
  asercií zistila aj zastarané očakávania nadpisov **3996 a 3999**, iné
  zlyhania nezistila. Testy sa nemenili.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.
