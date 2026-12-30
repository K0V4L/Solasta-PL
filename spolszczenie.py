#!/usr/bin/env python3
"""Polskie spolszczenie gry Solasta: Crown of the Magister.

Użycie:
  python3 spolszczenie.py zainstaluj [ścieżka do Solasta.app lub folderu gry]
  python3 spolszczenie.py odinstaluj [ścieżka]

Teksty polskie zastępują wersję portugalską, więc w grze trzeba wybrać język "Polski".
Potrzebny jest tylko Python 3, bez dodatkowych bibliotek.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import sys
from pathlib import Path

TU = Path(__file__).resolve().parent
ZNACZNIK = b"SOLASTA-PL\0\0"
KOPIA = ".oryginal"
JEZYK = "Portuguese"
NAZWA_JEZYKA = "Setting/&TextLanguagept-BR"
OGONKI = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
STEAM = "~/Library/Application Support/Steam/steamapps/common"


class Blad(Exception):
    pass


# ---------- odczyt i zapis bazy tekstów I2Languages ----------

class Czytnik:
    def __init__(self, dane, poz=0):
        self.dane, self.poz = dane, poz

    def liczba(self):
        w = struct.unpack_from("<i", self.dane, self.poz)[0]
        self.poz += 4
        return w

    def bajty(self):
        n = self.liczba()
        if n < 0 or self.poz + n > len(self.dane):
            raise Blad("Nieznany format bazy tekstów.")
        w = self.dane[self.poz:self.poz + n]
        self.poz = (self.poz + n + 3) & ~3
        return w

    def tekst(self):
        return self.bajty().decode("utf-8")


def pole(b):
    return struct.pack("<i", len(b)) + b + b"\0" * (-len(b) % 4)


def czytaj_teksty(b):
    c = Czytnik(b, 28)
    if c.tekst() != "I2Languages":
        raise Blad("Nie znaleziono bazy tekstów.")
    c.poz += 12  # trzy flagi logiczne, każda wyrównana do 4 bajtów
    # W zależności od wersji flagi zajmują 4-12 bajtów: szukamy pierwszego klucza.
    for poz in range(c.poz - 12, c.poz + 8, 4):
        n, dl = struct.unpack_from("<ii", b, poz)
        if 1000 < n < 1000000 and 0 < dl < 300 and b"/&" in b[poz + 8:poz + 8 + dl]:
            c.poz = poz
            break
    else:
        raise Blad("Nieznany format bazy tekstów.")
    naglowek = b[:c.poz]
    wpisy = []
    for _ in range(c.liczba()):
        klucz, typ = c.tekst(), c.liczba()
        jezyki = [c.bajty() for _ in range(c.liczba())]
        flagi = c.bajty()
        dotyk = [c.bajty() for _ in range(c.liczba())]
        wpisy.append((klucz, typ, jezyki, flagi, dotyk))
    ogon = b[c.poz:]
    c.liczba(), c.liczba(), c.bajty()
    nazwy = []
    for _ in range(c.liczba()):
        nazwy.append(c.tekst())
        c.bajty()
        c.poz += 4
    return naglowek, wpisy, ogon, nazwy


def zapisz_teksty(naglowek, wpisy, ogon):
    w = [naglowek, struct.pack("<i", len(wpisy))]
    for klucz, typ, jezyki, flagi, dotyk in wpisy:
        w += [pole(klucz.encode()), struct.pack("<ii", typ, len(jezyki))]
        w += [pole(x) for x in jezyki]
        w += [pole(flagi), struct.pack("<i", len(dotyk))]
        w += [pole(x) for x in dotyk]
    return b"".join(w) + ogon


# ---------- plik zasobów Unity ----------

def znajdz_obiekt(b, nazwa):
    """Zwraca (pozycja wpisu w metadanych, początek obiektu, rozmiar)."""
    meta, _, wersja, start = struct.unpack_from(">IIII", b, 0)
    if not 17 <= wersja <= 21:
        raise Blad(f"Nieobsługiwana wersja pliku Unity: {wersja}.")
    szukane = pole(nazwa.encode())
    poz = b.find(szukane, start)
    while poz >= 0:
        poczatek = poz - 28
        wzor = struct.pack("<I", poczatek - start)
        m = b.find(wzor, 20, 20 + meta)
        while m >= 0:
            rozmiar = struct.unpack_from("<I", b, m + 4)[0]
            if (m % 4 == 0 and rozmiar > len(szukane) + 28
                    and poczatek + rozmiar <= len(b)
                    and struct.unpack_from("<q", b, m - 8)[0] > 0):
                return m, poczatek, rozmiar
            m = b.find(wzor, m + 1, 20 + meta)
        poz = b.find(szukane, poz + 1)
    raise Blad(f"Nie znaleziono obiektu {nazwa}.")


def podmien_obiekt(b, wpis, nowy):
    """Dopisuje nową wersję obiektu na końcu pliku i przestawia na nią wskaźnik."""
    start = struct.unpack_from(">I", b, 12)[0]
    b = bytearray(b)
    b += b"\0" * (-len(b) % 16)
    struct.pack_into("<II", b, wpis, len(b) - start, len(nowy))
    b += nowy
    b += b"\0" * (-len(b) % 16) + ZNACZNIK
    struct.pack_into(">I", b, 4, len(b))
    return bytes(b)


# ---------- tłumaczenie ----------

def wczytaj_tlumaczenie():
    t = {}
    for plik in sorted((TU / "tlumaczenie").glob("*.tsv")):
        for nr, linia in enumerate(plik.read_text("utf-8").splitlines(), 1):
            if not linia.strip() or linia.startswith("#"):
                continue
            klucz, tab, tekst = linia.partition("\t")
            if not tab or not tekst:
                raise Blad(f"{plik.name}, wiersz {nr}: brak tekstu.")
            if klucz in t:
                raise Blad(f"{plik.name}, wiersz {nr}: powtórzony klucz {klucz}.")
            t[klucz] = tekst.replace("\\n", "\n")
    return t


def wstaw_polski(b, bez_ogonkow=False):
    wpis, poczatek, rozmiar = znajdz_obiekt(b, "I2Languages")
    naglowek, wpisy, ogon, nazwy = czytaj_teksty(b[poczatek:poczatek + rozmiar])
    if JEZYK not in nazwy or "English" not in nazwy:
        raise Blad(f"Gra nie zawiera języka {JEZYK}.")
    cel, zrodlo = nazwy.index(JEZYK), nazwy.index("English")
    tlum = wczytaj_tlumaczenie()
    ile = 0
    for klucz, _, jezyki, _, _ in wpisy:
        if klucz in tlum:
            tekst = tlum.pop(klucz)
            if bez_ogonkow:
                tekst = tekst.translate(OGONKI)
            if klucz.startswith(NAZWA_JEZYKA):
                # Lista języków jest wyświetlana w bieżącym języku gry,
                # więc nazwa "Polski" musi być w każdym z nich.
                jezyki[:] = [tekst.encode()] * len(jezyki)
            jezyki[cel] = tekst.encode()
            ile += 1
        else:
            jezyki[cel] = jezyki[zrodlo]
    if tlum:
        print(f"Uwaga: gra nie zna {len(tlum)} kluczy, np. {next(iter(tlum))}")
    print(f"Przetłumaczone teksty: {ile} z {len(wpisy)} (reszta pozostaje po angielsku).")
    return podmien_obiekt(b, wpis, zapisz_teksty(naglowek, wpisy, ogon))


def popraw_czcionki(b):
    """Zwraca poprawiony plik albo None, gdy to inna wersja czcionek."""
    suma = hashlib.sha256(b).hexdigest()
    for plik in sorted((TU / "dane").glob("czcionki-*.json")):
        d = json.loads(plik.read_text("utf-8"))
        if suma != d["sha256_przed"]:
            continue
        w = bytearray(b)
        for poz, dane in d["zmiany"]:
            nowe = base64.b64decode(dane)
            w[poz:poz + len(nowe)] = nowe
        if hashlib.sha256(w).hexdigest() != d["sha256_po"]:
            raise Blad("Plik czcionek jest uszkodzony.")
        return bytes(w)
    return None


# ---------- kampanie z Kreatora Lochów (Caer Falcarn, Dun Cuin) ----------

ZAPISY_GRY = "~/Library/Application Support"
POLE_JSON = re.compile(r'"(stringValue|description)":("(?:[^"\\]|\\.)*")')


def skrot(b):
    return hashlib.sha256(b).hexdigest()


def pliki_kampanii(d):
    """Pliki wzorcowe w grze oraz ich kopie, które gra tworzy w folderze użytkownika i z których czyta."""
    foldery = [d / "StreamingAssets/UserCampaigns", d / "StreamingAssets/UserLocations"]
    baza = Path(ZAPISY_GRY).expanduser()
    for wzor in ("*actical*", "*actical*/*"):
        for f in sorted(baza.glob(wzor + "/UserContent")):
            foldery += [f / "Campaigns", f / "Locations"]
    return [p for f in foldery for p in sorted(f.glob("*.json"))]


def przetlumacz_kampanie(b, tlum):
    """Podmienia tylko teksty identyczne z oryginałem. Zwraca nowe dane i liczbę zmian."""
    ile = 0

    def zamien(m):
        nonlocal ile
        nowy = tlum.get(skrot(json.loads(m[2], strict=False).encode())[:16])
        if nowy is None:
            return m[0]
        ile += 1
        return f'"{m[1]}":{json.dumps(nowy, ensure_ascii=False)}'

    t = POLE_JSON.sub(zamien, b.decode("utf-8"))
    if ile and '"userLocations":' in t:
        # Inna wersja sprawia, że przy starym zapisie gra pyta, czy użyć wersji z dysku.
        t = re.sub(r'"authorVersion":"([^"\\]*)"', r'"authorVersion":"\1 PL"', t, count=1)
    return t.encode(), ile


def pomocnicze(plik):
    return plik.with_name(plik.name + KOPIA), plik.with_name(plik.name + ".spolszczenie")


def nasz_plik(plik, b):
    """Czy plik jest dokładnie taki, jaki zapisał instalator (użytkownik go nie zmieniał)."""
    kopia, znak = pomocnicze(plik)
    return kopia.is_file() and znak.is_file() and znak.read_text() == skrot(b)


def zainstaluj_kampanie(d, bez_ogonkow):
    tlum = {}
    for linia in (TU / "kampanie/loch.tsv").read_text("utf-8").splitlines():
        klucz, _, tekst = linia.partition("\t")
        tekst = tekst.replace("\\n", "\n")
        tlum[klucz] = tekst.translate(OGONKI) if bez_ogonkow else tekst
    razem = 0
    for plik in pliki_kampanii(d):
        b = plik.read_bytes()
        kopia, znak = pomocnicze(plik)
        if nasz_plik(plik, b):
            b = kopia.read_bytes()
        try:
            nowe, ile = przetlumacz_kampanie(b, tlum)
        except ValueError:
            continue  # nieczytelny plik użytkownika zostawiamy w spokoju
        if ile:
            kopia.write_bytes(b)
            zapisz(plik, nowe)
            znak.write_text(skrot(nowe))
            razem += 1
    print(f"Przetłumaczone pliki kampanii Kreatora Lochów: {razem}.")


def odinstaluj_kampanie(d):
    for plik in pliki_kampanii(d):
        kopia, znak = pomocnicze(plik)
        if nasz_plik(plik, plik.read_bytes()):
            os.replace(kopia, plik)
            znak.unlink()


# ---------- instalacja ----------

def folder_danych(sciezka):
    if sciezka:
        kandydaci = [Path(sciezka).expanduser()]
    else:
        kandydaci = sorted(Path(STEAM).expanduser().glob("*/Solasta.app"))
    for p in kandydaci:
        for d in [p, p / "Contents/Resources/Data", p / "Solasta.app/Contents/Resources/Data", p / "Solasta_Data"]:
            if (d / "resources.assets").is_file():
                return d
    raise Blad("Nie znaleziono gry. Podaj ścieżkę do Solasta.app jako drugi argument.")


def zapisz(plik, dane):
    tymczasowy = plik.with_name(plik.name + ".nowy")
    tymczasowy.write_bytes(dane)
    shutil.copymode(plik, tymczasowy)
    os.replace(tymczasowy, plik)


def czcionki_po(suma):
    return any(json.loads(p.read_text("utf-8"))["sha256_po"] == suma
               for p in (TU / "dane").glob("czcionki-*.json"))


def zmieniony(plik, b):
    if plik.name == "resources.assets":
        return b.endswith(ZNACZNIK)
    return czcionki_po(hashlib.sha256(b).hexdigest())


def oryginal(plik):
    """Czyta oryginał i dba o aktualną kopię zapasową."""
    b = plik.read_bytes()
    kopia = plik.with_name(plik.name + KOPIA)
    if zmieniony(plik, b):
        if not kopia.is_file():
            raise Blad(f"Brak kopii {kopia.name}. W Steam wybierz: Właściwości > Zainstalowane pliki > "
                       "Sprawdź spójność plików gry, a potem uruchom instalator ponownie.")
        return kopia.read_bytes()
    zapisz_kopie = kopia.with_name(kopia.name + ".nowy")
    zapisz_kopie.write_bytes(b)
    os.replace(zapisz_kopie, kopia)
    return b


def zainstaluj(sciezka):
    d = folder_danych(sciezka)
    print(f"Gra: {d}")
    teksty, czcionki = d / "resources.assets", d / "sharedassets0.assets"
    nowe_czcionki = popraw_czcionki(oryginal(czcionki))
    if nowe_czcionki is None:
        print("Uwaga: nieznana wersja czcionek. Instaluję teksty bez polskich znaków.")
    nowe_teksty = wstaw_polski(oryginal(teksty), bez_ogonkow=nowe_czcionki is None)
    if nowe_czcionki is not None:
        zapisz(czcionki, nowe_czcionki)
    zapisz(teksty, nowe_teksty)
    zainstaluj_kampanie(d, bez_ogonkow=nowe_czcionki is None)
    print("Gotowe. W grze wybierz: Settings > Game > Texts Language > Polski.")


def odinstaluj(sciezka):
    d = folder_danych(sciezka)
    for nazwa in ("resources.assets", "sharedassets0.assets"):
        plik = d / nazwa
        kopia = plik.with_name(nazwa + KOPIA)
        if not kopia.is_file():
            continue
        if zmieniony(plik, plik.read_bytes()):
            os.replace(kopia, plik)
        else:
            kopia.unlink()  # gra została zaktualizowana, stara kopia jest zbędna
    odinstaluj_kampanie(d)
    print("Przywrócono oryginalne pliki gry.")


def main(argv):
    polecenia = {"zainstaluj": zainstaluj, "odinstaluj": odinstaluj}
    if len(argv) not in (2, 3) or argv[1] not in polecenia:
        print(__doc__)
        return 2
    try:
        polecenia[argv[1]](argv[2] if len(argv) == 3 else None)
    except PermissionError as e:
        print(f"Błąd: macOS nie pozwala zmienić pliku {e.filename}.\n"
              "Otwórz Ustawienia systemowe > Prywatność i ochrona > Zarządzanie aplikacjami, "
              "włącz Terminal i spróbuj ponownie.", file=sys.stderr)
        return 1
    except (Blad, OSError) as e:
        print(f"Błąd: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
