# Čiastočné opravy fulltextov – 3. 12. 2026

## Rozsah a výsledok

V desiatich existujúcich textoch sa opravili iba jednotlivé podoby priamo
overené na zobrazených stranách lokálnych originálnych PDF. Články neboli
prepisované celé, nemenili sa rozsahy strán ani rozhodnutia `fulltext_review_decisions.json`.
Všetkých desať záznamov zostalo vo fronte.

| ID | Oprava | Podklad (tlačená strana) |
|---:|---|---|
| 3993 | Nadpis `PROBLEMATIKA VYVOJOVYCH UROVNI` → `PROBLEMATIKA VÝVOJOVÝCH ÚROVNÍ` | `Aragonit5_komplet.pdf`, s. 3 |
| 3994 | Oprava diakritiky a medzery v nadpise `„ARIDNÍ“ SÍRANY HOŘČÍKU Z JESKYNĚ REPISKÁ` | `Aragonit5_komplet.pdf`, s. 6 |
| 3995 | `BOCNA PRITOKOVA CHODBA DO RIECISKA` → `BOČNÁ PRÍTOKOVÁ CHODBA DO RIEČISKA` | `Aragonit5_komplet.pdf`, s. 9 |
| 3996 | `BOCNÉ CHODBY` → `BOČNÉ CHODBY` | `Aragonit5_komplet.pdf`, s. 12 |
| 3998 | `jaskýn má` → `jaskýň má` | `Aragonit5_komplet.pdf`, s. 15 |
| 3999 | `ZAUJíMAVÉ NÁLEZY KOSTí` → `ZAUJÍMAVÉ NÁLEZY KOSTÍ` | `Aragonit5_komplet.pdf`, s. 17 |
| 405 | `Predsednictva` → `Predsedníctva`; existujúci nález `Cinnost` zostal nezmenený, aby článok nevypadol z Kontroly | `Spravodaj_SSS_2_1980.pdf`, s. 4 |
| 417 | `Jaskyn e sú vy tvorené` → `Jaskyne sú vytvorené` | `Spravodaj_SSS_3_1980.pdf`, s. 5 |
| 419 | `Aj ked dnes už zaujíma` → `Aj keď dnes už zaujíma` | `Spravodaj_SSS_3_1980.pdf`, s. 12 |
| 428 | `RladiteJom` → `Riaditeľom` | `Spravodaj_SSS_4_1980.pdf`, s. 10 |

Ostatné neistoty a chyby v týchto textoch sa neopravovali. Najmä záznamy
3993–3999 a 405, 417, 419 a 428 majú naďalej aktívne nálezy; neboli označené
za falošné pozitíva ani za plne vyriešené. Pri 405 sa zachoval detegovaný
`Cinnost` a opravila sa iná, vizuálne potvrdená chyba.

## Fronta, exporty a testy

- Pred obnovou sa uložil snapshot fronty. Po obnove auditu a fronty: **483**
  aktívnych položiek (23 vysokých, 112 stredných, 348 nízkych); oproti
  snapshotu nebolo pridané ani odobraté žiadne ID.
- Plne vyriešených zostáva **182/665**. V tejto dávke bolo čiastočne upravených
  10 záznamov; celkový počet čiastočne opravených článkov nie je známy (pred
  dávkou bolo známych najmenej 32 a možné prekrytie sa neodhaduje).
- Export indexu prebehol do izolovaného adresára. Podľa hashov sa zmenili iba
  shardy `aragonit/2000.json` a `spravodaj_sss/1980.json`; skopírovali sa iba
  tieto shardy. Cesty v manifeste zostali relatívne a `index_dir` smeruje na
  `web/public/data/fulltext`.
- `test_audit_fulltext_quality.py`: **11 passed**.
- `test_export_fulltext_review_queue.py`: **6 passed**.
- `test_export_web_fulltext_index.py`: **13 passed, 1 failed**. Zlyhanie
  `test_aragonit_2000_fulltexts_keep_boundaries_and_quality_review` vyžaduje
  starý zápis nadpisu `BOCNA PRITOKOVA CHODBA DO RIECISKA`; zdrojové PDF
  potvrdzuje opravený zápis `BOČNÁ PRÍTOKOVÁ CHODBA DO RIEČISKA`. Test sa
  nemenil.

Bez zmien kódu, commitu, nasadenia alebo uploadu.
