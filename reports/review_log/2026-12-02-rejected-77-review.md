# Konzervatívna kontrola 77 odmietnutých fulltextov

Dátum: 2026-12-02

## Rozsah a postup

Pred kontrolou bolo v `data/fulltext_review_decisions.json` 77 rozhodnutí
`rejected` (56 podozrivých diakritík, 10 private-use znakov, 9 nízkej hustoty
textu a 2 veľmi krátke texty). Fronta pred zmenou mala 507 otvorených nálezov:
27 vysokých, 118 stredných a 362 nízkych priorít. Pred úpravami boli uložené
`queue-before.json` (SHA-256
`f83d15385130b7ae15ba3b3bf6d5dee8dc3c1d411f60cfa6ee066c27f1bd2bb9`) a úplný
`decisions-source-before.json`.

Individuálne bolo skontrolovaných všetkých 77 rozhodnutí. Z webových shardov sa
pre každý článok spojili **všetky** jeho textové časti (nie iba prvá); preverili
sa hranice, zalomenia, rozdelené písmená a podozrivé úseky. Pre každé ID sa
porovnal celý príslušný rozsah lokálneho PDF cez `pdftotext -layout`. V 11
rozsahoch PDF neobsahovalo extrahovateľnú textovú vrstvu. Vizuálne bolo v tejto
dávke skontrolovaných 22 záznamov vrátane strán, ktoré dokladajú nové prípady
3096 a 3617. **Zvyšných 55 záznamov nebolo v tejto dávke vizuálne znovu
preverených**; ich pôvodné poznámky a rozhodnutia boli zachované a nie sú tu
označené za novo vizuálne overené.

Prvé porovnanie pomocným skriptom nesprávne načítalo iba prvú časť dlhých
fulltextov; jeho počty sa nepoužili na rozhodovanie. Skript sa opravil na
spojenie všetkých častí a celý rozsah 77 záznamov sa porovnal znova. OCR ani
Tesseract sa nepoužili. PDF extrakcia, renderovanie a audit prebehli postupne,
každý náročnejší proces pod `systemd-run --user --scope -p CPUQuota=20%` a s
`OMP_THREAD_LIMIT=1`; pred spustením sa kontrolovalo, že nebeží OCR ani test.

## Vrátené ID a podklady

Pri každom zázname zostal pôvodný `note` aj `decision_key`; `decision` sa
zmenil na `needs_fix`, pôvodné `rejected` sa uložilo do `previous_decision` a
pribudli `reopened_at` a konkrétny `reopen_reason`.

| ID | Dôvod návratu do Kontroly |
|---:|---|
| 75 | Webový text na PDF s. 24–25 delí súvislé slová (`ve ľké`, `jasky ň`, `dopl ňované`, `skon čený`). |
| 1837 | Text PDF s. 6–13 má pomiešané stĺpce a poškodené slová vrátane rozdeleného `nachádzať`. |
| 3096 | Webový text vkladá pravý stĺpec medzi `ve-` a `novala`; PDF s. 9 vizuálne potvrdzuje, že ide o dve odlišné stĺpcové vety. |
| 3617 | Webový text vkladá popis fotografie medzi časti `spoluprá-ca`; PDF s. 7 ukazuje popis pod fotografiou v samostatnom stĺpci. |
| 4938 | Webový text má 3 časti a približne 1 354 slov, no `pdftotext -layout` z PDF s. 87–98 má 4 857 slov a obsahuje priebežné časti, ktoré vo webovom prepise chýbajú. |
| 5067 | Vo fulltexte sú ďalšie poškodené/rozostúpené úseky; kontrola tlačeného `hlbka` na s. 102 nedokladá čistotu celého textu. |
| 5124 | Fulltext strán 130–165 obsahuje opakované rozdelené alebo poškodené úseky mimo samotného `hlbka`. |
| 5147 | Fulltext strán 136–143 obsahuje poškodené a po písmenách rozdelené úseky; kontrola podpisu mapy nestačí na celý článok. |
| 5148 | Fulltext strán 144–158 má opakované rozdelené/poškodené úseky mimo tlačeného `hlbka`. |
| 5188 | Web aj PDF výrez začínajú uprostred vety; hranica článku nie je doložená. |
| 5205 | Fulltext strán 85–108 obsahuje opakované rozdelené alebo poškodené slová mimo kontrolovaného tokenu. |
| 5207 | Fulltext strán 122–131 obsahuje opakované poškodené/rozdelené slová mimo `hlbka`. |
| 5208 | Fulltext strán 132–137 obsahuje ďalšie poškodené/rozostúpené úseky mimo kontrolovaného tokenu. |
| 5224 | Dlhý fulltext strán 30–59 obsahuje opakované rozdelené a poškodené slová; kontrola s. 36 nestačí na celý záznam. |
| 5550 | Web má `solution ď autres`, kým PDF s. 32 tlačí `solution d'autres`. |
| 5694 | Web rozdeľuje `údaje`; v kontrolovanom PDF sú slová súvislé. |
| 5697 | Web rozdeľuje `mája`; PDF s. 61 má súvislý zápis. |
| 5698 | Web rozdeľuje `sú vrstvia`; lokálny PDF má súvislé slová. |
| 5703 | Fulltext strán 112–115 obsahuje ďalšie poškodené/rozdelené úseky mimo `hlbka`. |
| 5818 | Fulltext strán 23–70 obsahuje ďalšie rozdelené/poškodené slová; overenie skratky `Ved. techn. odd.` nedokladá celý záznam. |

Ostatné rozhodnutia z pôvodnej sedemdesiatsedmičky sa neprepisovali.

## Výsledok fronty a audit

Existujúci audit a export fronty boli obnovené skriptami
`scripts/audit_fulltext_quality.py` a `scripts/export_fulltext_review_queue.py`.
Fronta po zmene má **527 otvorených nálezov**: 27 vysokých, 121 stredných a
379 nízkych. Oproti snapshotu pribudlo presne 20 ID z tabuľky; nič sa
neodstránilo. `review_decisions_applied` klesol zo 79 na 59, pretože 20
rozhodnutí už nálezy neskrýva. Súhrnný audit teraz uvádza 5 774 záznamov, 586
záznamov s problémami a 26 bez textu.

Kontrola rozdielu rozhodnutí potvrdila 107 záznamov pred aj po zmene, presne 20
zmenených stavov, nezmenené pôvodné poznámky a kľúče a žiadne zmeny iných polí.
Žiadny kód sa nemenil; neprebehol commit, upload ani nasadenie.

## Testy

`tests/test_export_fulltext_review_queue.py` a
`tests/test_export_web_fulltext_index.py`: **20 passed**. Kombinovaný beh s
`tests/test_pdf_page_links.py`: **32 passed, 2 failed**. Zlyhania očakávajú
otvorené položky 387 a 4003; obe chýbali už v uloženom predkontrolnom snapshote
fronty a obnovený audit ich klasifikuje bez aktívnych issue. Tieto nesúvisiace
predchádzajúce stavy sa nemenili.
