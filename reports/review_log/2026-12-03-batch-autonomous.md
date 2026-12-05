# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich článkoch bola opravená diakritika jednotlivých výskytov.
Poloha bola overená textovou vrstvou `pdftotext -bbox-layout` a podoba
vizuálne na výrezoch lokálnych originálnych PDF. Ostatné neistoty zostávajú;
všetkých desať článkov zostáva v Kontrole.

| ID | Oprava v kontexte | PDF, fyzická strana |
|---:|---|---|
| 3833 | `V súcasnosti` → `V súčasnosti` | Aragonit 1, 16 |
| 3839 | `casti Slovenského` → `časti Slovenského` | Aragonit 1, 22 |
| 3842 | `osvetovej cinnosti` → `osvetovej činnosti` | Aragonit 1, 24 |
| 3911 | `1997b), pricom` → `1997b), pričom` | Aragonit 3, 14 |
| 3928 | `padnej casti` → `padnej časti` | Aragonit 3, 40 |
| 3954 | `vrcholovej casti` → `vrcholovej časti` | Aragonit 4, 17 |
| 3955 | `genetickou súcastou` → `genetickou súčasťou` | Aragonit 4, 19 |
| 3957 | `ohrozujú casto` → `ohrozujú často` | Aragonit 4, 22 |
| 3969 | `výtvarnej casti` → `výtvarnej časti` | Aragonit 4, 31 |
| 3983 | `spolocnosti, Slovenského` → `spoločnosti, Slovenského` | Aragonit 4, 45 |

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole **483** položiek.
  V tejto dávke je presne **10 čiastočne opravených článkov**. Doterajší
  celkový počet čiastočne opravených je najmenej **32**; presný počet nie
  je bezpečne známy pre prekryvy s predchádzajúcimi dávkami.
- Desať cieľových incidentov je z čerstvého auditu; ďalších **471** sa
  zachovalo a je s ním sémanticky zhodných. **421 a 428** zostávajú staré,
  neisté nálezy, ktoré čerstvý audit nedetekuje. Fronta je zmiešaná,
  `source_generated_at` je prázdne. Žiadny ďalší incident mimo cieľov
  nezmizol, nepribudol ani sa nezmenil.
- Predchádzajúci nesúlad medzi override a existujúcim indexom pri ID
  **3833, 3911, 3954, 3955, 3957, 3969 a 3983** nebol plošne prepisovaný.
  V oboch existujúcich verziách sa selektívne opravili len overené výskyty.
  Snapshot, obrazové výrezy a izolovaný kandidát sú v
  `.review-session-20261203-autonomous`. Všetkých **140 shardov** sa
  sémanticky porovnalo; mimo cieľov články a ich metadáta zostali nezmenené.
  Manifest bol prepočítaný a overený. `data/research_chunks.jsonl` sa
  neprebudoval a jeho SHA-256 sa nezmenil.
- Tri požadované cielené testy: **30 passed, 1 failed**. Zlyhanie je
  známy zastaraný nadpis ID **3995**. Samostatná kontrola zostávajúcich
  asercií zistila aj zastarané očakávania nadpisov **3996 a 3999**,
  iné zlyhania nezistila. Testy sa nemenili.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.
