# Čiastočné opravy fulltextov – 3. 12. 2026

V desiatich existujúcich textoch sa opravili jednotlivé chybné podoby.
Kontext a umiestnenie výskytov boli overené v textovej vrstve lokálnych
originálov PDF pomocou `pdftotext -bbox-layout`; diakritika a podoby slov
boli doplnené podľa pravopisu. Nejde o úplnú opravu článkov: obsahujú
ďalšie chyby a zostávajú v Kontrole. Celé články sa negenerovali.

| ID | Oprava | Originál, fyzická strana |
|---:|---|---|
| 3954 | `v zadnej casti` → `v zadnej časti` | Aragonit 4, 17 |
| 3957 | `Recentná cerad netopierov` → `Recentná čeľaď netopierov` | Aragonit 4, 21 |
| 3969 | `budovania náucných` → `budovania náučných` | Aragonit 4, 31 |
| 3993 | `Podla neho` → `Podľa neho` | Aragonit 5, 5 |
| 3994 | `tak nárocné projekty` → `tak náročné projekty` | Aragonit 5, 8 |
| 3995 | `celková dfžka jaskynného` → `celková dĺžka jaskynného` | Aragonit 5, 11 |
| 3996 | `niknút viaceré generácie` → `niknúť viaceré generácie` | Aragonit 5, 14 |
| 3997 | `Demänovskej ladovej` → `Demänovskej ľadovej` | Aragonit 5, 17 |
| 3998 | `má málo ovplyvnitelný` → `má málo ovplyvniteľný` | Aragonit 5, 19 |
| 3999 | `1989 s ceskými chiropterológmi` → `1989 s českými chiropterológmi` | Aragonit 5, 21 |

## Stav a overenie

- Plne vyriešených zostáva **182/665**, v Kontrole je **483** článkov.
  Táto dávka čiastočne opravila 10 rôznych článkov. Celkovo bolo pred
  dávkou doložených najmenej **32** čiastočne opravených článkov; presný
  počet nemožno z dostupných údajov bezpečne určiť pre možné prekryvy.
- Desať incidentov uvedených ID bolo prevzatých z čerstvého auditu a je
  sémanticky zhodných s predchádzajúcimi. Ďalších **471** sa zachovalo zo
  starej fronty a je zhodných s čerstvým auditom. ID **421 a 428** zostávajú
  staré neisté nálezy, ktoré čerstvý audit nedetekuje. Fronta je zmiešaná
  a `source_generated_at` je prázdne. Žiadny iný incident mimo cieľových
  ID nezmizol, nepribudol ani sa nezmenil.
- Snapshot a podklady sú v `.review-session-20261203-verified-next`.
  Selektívne sa zmenili len príslušné výskyty v dvoch shardoch a ich ID
  chunkov; všetkých 140 shardov sa porovnalo, ostatné články a ich metadáta
  zostali zachované. Manifest bol prepočítaný a overený.
  `data/research_chunks.jsonl` sa neprebudoval a jeho SHA-256 sa nezmenil.
- Cielené testy: audit **11 passed**, fronta **6 passed**, index **13 passed,
  1 failed**. Zlyhanie je známe zastarané očakávanie chybného nadpisu ID 3995;
  test sa nemenil a ďalšie asercie tohto testu sa preto nevykonali.

Bez zmien produkčného kódu, OCR, commitu, nasadenia alebo uploadu.

## Pokračovanie: ďalších 10 čiastočných opráv

V existujúcich textoch sa podľa jednoznačného jazykového kontextu opravili
jednotlivé podoby: ID **419, 3916, 3993 a 3995** `ked` → `keď`,
ID **3928, 3959, 3998 a 3999** `pricom` → `pričom`, ID **3996**
`cinnosti` → `činnosti` a ID **3997** `pocas` → `počas`. Nejde o úplnú
opravu článkov; všetky zostali v Kontrole. Pri tejto dávke sa nepreusporadúvali
stĺpce ani neoverovala úplnosť textov podľa PDF.

Plne vyriešených zostáva **182/665**, čiastočne opravených je naďalej
najmenej **32**; pre prekryvy s predchádzajúcimi dávkami celkový presný
počet nie je známy. Fronta obsahuje **483** incidentov. Desať incidentov
cielene upravených ID pochádza z čerstvého auditu a ďalších **471** sa
zhoduje s čerstvým auditom. **421 a 428** zostávajú zachované staré neisté
nálezy, ktoré čerstvý audit nedetekuje; fronta je zmiešaná a
`source_generated_at` je prázdne. Mimo cieľových ID nezmizol žiadny iný
incident, žiadny nepribudol ani sa nezmenil.

ID **3974 a 3982** sa vynechali pre predtým zistený nesúlad indexu a textu.
Preskočené bolo aj ID **418**, v ktorého texte sa zistila prímes nasledujúceho
článku. Pred zápisom a po úprave sa pri všetkých desiatich cieľových ID
porovnali celé texty indexových chunkov s chunkmi pripravenými z override.
Všetkých **140 shardov** sa porovnalo; selektívne sa zmenili štyri a len
cieľové ID. Manifest bol prepočítaný, `research_chunks.jsonl` sa nezmenil.
Podklady a snapshot sú v `.review-session-20261203-0827-safe`.

Cielené testy: audit **11 passed**, fronta **6 passed**, index **13 passed,
1 failed**. Zlyhanie je známe zastarané očakávanie chybného nadpisu ID 3995;
test sa nemenil a ďalšie asercie tohto testu sa preto nevykonali.
