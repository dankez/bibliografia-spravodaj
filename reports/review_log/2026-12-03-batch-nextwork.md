# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich existujúcich textoch sa opravili jednotlivé slová overené vo
vizuálnych výrezoch lokálnych originálov PDF a pomocou súradníc textovej
vrstvy. Texty sú naďalej poškodené, niektoré majú premiešané stĺpce alebo
cudzí text; všetky zostávajú v Kontrole. Celé články sa negenerovali.

| ID | Oprava | Originál, fyzická strana |
|---:|---|---|
| 3959 | `odsúhlasit` → `odsúhlasiť` | Aragonit 4, 25 |
| 3969 | `Jaskyna` → `Jaskyňa` | Aragonit 4, 31 |
| 3973 | `co ... úcinok, i ked` → `čo ... účinok, i keď` | Aragonit 4, 35 |
| 3974 | `vytvorená i jaskyna` → `vytvorená i jaskyňa` | Aragonit 4, 36 |
| 3977 | `za svetové dedicstvo` → `za svetové dedičstvo` | Aragonit 4, 41 |
| 3978 | `jaskyna velmi` → `jaskyňa veľmi` | Aragonit 4, 42 |
| 3982 | `dvojrocných cykloch` → `dvojročných cykloch` | Aragonit 4, 44 |
| 3983 | `Svýstavbou ... sa zacalo` → `S výstavbou ... sa začalo` | Aragonit 4, 45 |
| 3993 | `Súcasne predkladá` → `Súčasne predkladá` | Aragonit 5, 5 |
| 3995 | `Súcasne sa vykonal` → `Súčasne sa vykonal` | Aragonit 5, 11 |

Prvotný kandidát opravy ID 3986 bol zamietnutý: odstránil by jediný
automaticky detegovaný nález napriek zostávajúcim chybám a premiešanému
textu. Produkčný text ani incident ID 3986 sa nemenil.

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole je **483** položiek:
  23 vysokých, 105 stredných a 355 nízkych. Táto dávka čiastočne opravila
  10 článkov; celkovo je známych najmenej **32** čiastočne opravených,
  presný celkový počet nie je doložený kvôli prekryvom dávok.
- Incidenty desiatich uvedených ID pochádzajú z nového auditu; ďalších
  **471** sa zachovalo zo starej fronty a je s novým auditom zhodných.
  **421 a 428** sú staré neisté nálezy, ktoré nový audit nedetekuje.
  Fronta je zmiešaná, `source_generated_at` je prázdne. Žiadny iný incident
  mimo cieľových ID nezmizol, nepribudol ani sa nezmenil.
- Snapshot a podklady sú v `.review-session-20261203-nextwork/snapshot`
  a jeho nadradenom adresári. Selektívne sa zmenili iba dotknuté výskyty v
  shardoch Aragonit 1999 a 2000, vrátane dvoch prekrývajúcich sa chunkov
  článku 3995. Všetkých **140** shardov bolo porovnaných; ostatné články a
  metadáta zostali zachované. Prepočítaný manifest a SHA-256 nezmeneného
  `data/research_chunks.jsonl` sú overené.
- Testy: audit **11 passed**, fronta **6 passed**, index **13 passed,
  1 failed**. Zlyhanie je známe zastarané očakávanie chybného nadpisu 3995.
  Samostatná kontrola zostávajúcich asercií zistila aj zastarané očakávania
  nadpisov **3996 a 3999**, iné zlyhania v týchto aserciách nezistila.
  Testy sa nemenili.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.
