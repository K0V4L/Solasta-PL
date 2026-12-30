# Solasta PL

Nieoficjalne polskie spolszczenie gry **Solasta: Crown of the Magister**. Obejmuje całą grę i dodatki: menu, zasady, przedmioty, zadania i dialogi. Po angielsku pozostają tylko teksty prawne (licencja OGL i noty prawne).

## Instalacja (macOS, Steam)

1. Zamknij grę.
2. Uruchom `Zainstaluj.command` albo w Terminalu: `python3 spolszczenie.py zainstaluj`.
3. W grze wybierz *Settings > Game > Texts Language > Polski*. Polski zastępuje na liście język portugalski.

Instalator sam robi kopię oryginalnych plików. `Odinstaluj.command` ją przywraca. Po aktualizacji gry w Steam zainstaluj spolszczenie ponownie.

## Jak to działa

- `tlumaczenie/*.tsv`: polskie teksty, po jednym w wierszu, w układzie `klucz<TAB>tekst`. `\n` oznacza nowy wiersz.
- `kampanie/loch.tsv`: teksty kampanii Kreatora Lochów (Caer Falcarn, Dun Cuin), w układzie `skrót oryginału<TAB>tekst`. Instalator zmienia też ich kopie w folderze zapisów gry, bo z nich gra czyta. Stary zapis takiej kampanii pyta o wersję: wybierz *Z dysku*.
- `dane/czcionki-macos.json`: brakujące litery ą ć ń ź ż dorysowane do czcionki Assistant (licencja OFL).
- `spolszczenie.py`: wstawia teksty i litery do plików gry.

Znaczniki takie jak `{0}` czy `<sprite index={0}>` muszą pozostać bez zmian. Tekst zaczynający się od `$` może zawierać formy zależne od płci mówiącego, np. `[genspeak#m zrobiłem#f zrobiłam#nb zrobiłem]`, albo drużyny (`gengroup`).

Repozytorium nie zawiera plików ani oryginalnych tekstów gry.
