# Labyrinth 2.0

Česká hra pro Discord. Hráči procházejí labyrintem v soukromých vláknech a jeden z nich je vrah. Každá skupina se pohybuje vlastním tempem.

## Spuštění ve Windows

Použij Python 3.10 nebo novější. V PowerShellu otevři adresář `LabyrinthBot` a při první instalaci spusť

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item -LiteralPath .env.example -Destination .env
```

Pokud už máš vlastní `.env`, kopírování přeskoč. Do `.env` doplň hodnotu `DISCORD_TOKEN` pro samostatného LabyrinthBota. Při startu se synchronizují globální příkazy této aplikace. Bot používá výchozí intents.

Bot potřebuje na serveru aplikační příkazy a v běžném textovém kanálu oprávnění zobrazit kanál, číst historii, odesílat zprávy, vkládat odkazy, vytvářet soukromá vlákna, psát do vláken a spravovat je. Hráči musí vidět hlavní kanál, používat aplikační příkazy a mít možnost psát ve vláknech. Správci s právem spravovat vlákna mohou vidět i soukromá vlákna.

```powershell
.\.venv\Scripts\python.exe main.py
```

## První partie

1. V běžném textovém kanálu zadej `/lobby`. Zakladatel zvolí mapu a spustí hru. V jednom kanálu může běžet jedna partie.
2. V soukromém vlákně otevři **Moje role**. Najdeš zde schopnosti i při vypnutých soukromých zprávách. Výběr cíle rovnou provede akci.
3. Přes **Průzkum** otevři truhlu. První hráč dostane tři kanystry, tři mince, lucernu a pistoli. Další hráči si mohou doplnit chybějící světlo, minci a kanystr. V **Inventáři** vezmi světlo do ruky.
4. Vezmi kostky, hoď a vyber dveře. První volbou se spustí dvouminutový limit pro celou skupinu. Pokud někdo nevybere, bot mu přiřadí volné místo. Nevyužité kostky se vracejí za 30 sekund. Při rozdělení a spojení skupin sleduj nové vlákno.
5. Ve svatyních obětuj minci a zapal ohně. Každá odhalí jednu číslici společného kódu. Mapy 3×3, 4×4, 6×6 a 8×8 obsahují postupně 1, 2, 4 a 6 svatyní. Další zásoby hledej ve čtyřech rozích.
6. Ve strojovně doplň tři kanystry, spusť generátor a zadej kód. Po otevření zámku mohou ostatní nevinní projít bez kódu.

**Nevinní** vyhrají, když vrah zemře, nebo když alespoň jeden nevinný unikne a žádný další už v labyrintu nezůstane naživu. **Vrah** vyhraje, pokud zabije všechny nevinné a nikdo neunikne. V poradní síni lze jednou za hru při alespoň třech živých hráčích svolat tajné hlasování. Po dobu nejvýše 60 sekund se hra pozastaví. K vyřazení je potřeba více než polovina hlasů všech živých hráčů.

## Příkazy

| Příkaz | Co udělá |
| --- | --- |
| `/lobby` | Založí lobby. Při odchodu zakladatele přechází vedení na dalšího hráče. |
| `/labyrinth_rules` | Zobrazí pravidla a přehled osmi tříd. |
| `/labyrinth_status` | Najde aktuální vlákno, ovládání, stav paliva a známou část kódu. |
| `/labyrinth_cancel` | Zakladatel nebo správce serveru zruší lobby či partii bez bodů. |
| `/labyrinth_leaderboard` | Zobrazí deset nejúspěšnějších hráčů serveru. |

Bodované hry jsou pro 3–12 hráčů. Bod získají vítězové, kteří přežili nebo unikli. V jednom hráči si vyzkoušíš únik bez vraha, ve dvou i útok. Trénink se do skóre nezapočítává.

Lobby se zavře po 10 minutách nečinnosti a rozehraná partie po 30 minutách. Stav hry je v paměti jednoho procesu. Restart rozehrané partie ukončí. Žebříček je v `data/labyrinth2.sqlite3`. Při nasazení uchovej adresář `data` na trvalém disku. Původní verze v `labyrinth/` zůstává samostatná. Dvojka z ní používá obrázky tříd.

## Testy

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Testy nevyžadují token. Pracují se skutečnými komponentami discord.py, simulovaným serverem a dočasnou databází. Na živém serveru ověř především oprávnění k soukromým vláknům, přesun skupin a dostupnost tlačítek po rozdělení.
