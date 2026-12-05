# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich článkoch bola opravená diakritika jedného existujúceho výskytu.
Poloha bola overená textovou vrstvou `pdftotext -bbox-layout` a podoba
vizuálne na výrezoch originálu Aragonit 4. Ďalšie poškodenia a neistoty
zostávajú, preto všetky články zostávajú v Kontrole.

| ID | Opravený výskyt | Fyzická strana PDF |
|---:|---|---:|
| 3957 | `pracovníci jaskýn` → `pracovníci jaskýň` | 22 |
| 3959 | `prevádzok jaskýn` → `prevádzok jaskýň` | 25 |
| 3961 | `Správa slovenských jaskýn` → `Správa slovenských jaskýň` | 26 |
| 3969 | `sprístupnených jaskýn` → `sprístupnených jaskýň` | 31 |
| 3973 | `smolenických jaskýn` → `smolenických jaskýň` | 35 |
| 3974 | `jaskýn Grotta di Is Zuddas` → `jaskýň Grotta di Is Zuddas` | 36 |
| 3977 | `kultúrne dedicstvo` → `kultúrne dedičstvo` | 41 |
| 3978 | `jaskyna Ali Sadr` → `jaskyňa Ali Sadr` | 42 |
| 3982 | `Správy slovenských jaskýn` → `Správy slovenských jaskýň` | 44 |
| 3983 | `Správy slovenských jaskýn` → `Správy slovenských jaskýň` | 45 |

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole je **483** položiek.
  Táto dávka predstavuje **10 čiastočných opráv** už predtým čiastočne
  opravovaných článkov. Celkovo je doložených najmenej **32** čiastočne
  opravených článkov; presný počet pre prekryvy dávok nie je známy.
- Desať cieľových incidentov je prevzatých z čerstvého auditu. Ďalších
  **471** sa zachovalo zo starej fronty a je s čerstvým auditom sémanticky
  zhodných. **421 a 428** zostávajú staré neisté nálezy, ktoré čerstvý audit
  nedetekuje. Fronta je zmiešaná, `source_generated_at` je prázdne. Iný
  incident mimo cieľov nezmizol, nepribudol ani sa nezmenil.
- Prvý izolovaný kandidát zahŕňal aj ID **3963**; po oprave by ho audit
  odstránil, hoci jeho text zostáva neistý. Kandidát nebol prenesený;
  oprava ID 3963 sa nevykonala a jeho existujúci incident zostal zachovaný.
- Predchádzajúci nesúlad medzi override a existujúcim indexom pri ID
  **3957, 3969, 3973, 3974, 3977, 3978, 3982 a 3983** nebol plošne
  prepisovaný. V oboch existujúcich verziách sa selektívne opravili iba
  overené výskyty.
- Snapshot, výrezy a izolovaný kandidát sú v
  `.review-session-20261203-next-verified`. Všetkých **140 shardov** sa
  sémanticky porovnalo; mimo cieľových ID zostali články a ich metadáta
  nezmenené. Manifest bol prepočítaný a overený aj po prenose.
  `data/research_chunks.jsonl` sa neprebudoval a jeho SHA-256 sa nezmenil.
- Požadované cielené testy: **30 passed, 1 failed**. Zlyhanie je známe
  zastarané očakávanie chybného nadpisu ID **3995**. Samostatná kontrola
  zostávajúcich asercií zistila aj zastarané nadpisy **3996 a 3999**, iné
  zlyhania nezistila. Testy sa nemenili.
- Bežiacemu vlastnému scope bol limit CPU zmenený z 20 % na **60 %**;
  systemd potvrdil `CPUQuotaPerSecUSec=600ms`. Následné náročné procesy
  bežali jednotlivo s `CPUQuota=60%`.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.
