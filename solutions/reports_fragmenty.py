"""solutions/reports_fragmenty.py — ćwiczenie 09 (W7, konkatenacja stringów — mikrooptymalizacja).

POMIAR (Python 3.14.10, macOS, raport z N ID): w przebiegach autora do N = 3000 wierszy `+=`
i `join()` trwały tyle samo w granicach szumu między przebiegami, bo czas zjada Image.open()
i I/O, a nie sklejanie. CPython w funkcji często rozszerza string w miejscu.
Konkatenacja robi się kwadratowa na przykład wtedy, gdy trzymasz drugą referencję do budowanego
stringa, gdy akumulator jest atrybutem albo zmienną globalną, albo dla `bytes` (04a-cpu-od-srodka.md).
Wniosek ćwiczenia: profil pokazuje, że to NIE jest wąskie gardło — nie optymalizuj bez pomiaru.

app/reports.py jest w bazowej wersji już POPRAWNY (lista linii + jeden
`join()` na końcu). W ćwiczeniu 09 uczeń ma świadomie ZEPSUĆ tę funkcję na
chwilę, zobaczyć skutek w profilu, i naprawić z powrotem. Ten plik pokazuje
OBIE wersje, żeby zarówno treść ćwiczenia, jak i klucz odpowiedzi, mogły się
do nich odwołać.
"""

from __future__ import annotations

from PIL import Image


def generate_batch_report_broken(image_ids: list[str], _image_path, ImageNotFoundError) -> str:
    """WERSJA DO WPROWADZENIA W ĆWICZENIU 09 (celowa regresja, W7).

    Zamiast listy + join, konkatenacja stringów w pętli: `report += line`.
    Czy każde dopisanie kopiuje cały dotychczasowy tekst, zależy od optymalizacji
    in-place w CPythonie (04a-cpu-od-srodka.md); przy lokalnym akumulatorze
    zwykle nie kopiuje, więc zmierz, zanim wyciągniesz wniosek — o to chodzi
    w ★ Bonusie B. Jeśli kopiowanie zachodzi, koszt jest kwadratowy (O(n^2))
    w liczbie linii zamiast liniowego i widać go w profilu CPU jako czas
    w kopiowaniu pamięci.

    Jak wprowadzić: w app/reports.py w `generate_batch_report` zamień:
        lines = [...]
        lines.append(line)
        return "\\n".join(lines)
    na:
        report = "id,format,width,height,size_bytes\\n"
        report += line + "\\n"    # w pętli, dla każdego obrazu
        return report
    """
    report = "id,format,width,height,size_bytes\n"
    for image_id in image_ids:
        try:
            path = _image_path(image_id)
            with Image.open(path) as img:
                fmt = img.format or "?"
                width, height = img.size
            size_bytes = path.stat().st_size
            report += f"{image_id},{fmt},{width},{height},{size_bytes}\n"  # W7: konkatenacja w pętli
        except ImageNotFoundError:
            report += f"{image_id},ERROR,,,not_found\n"
    return report.rstrip("\n")


def generate_batch_report_fixed(image_ids: list[str], _image_path, ImageNotFoundError) -> str:
    """NAPRAWIONA (= oryginalna) wersja — identyczna logika jak app/reports.py.

    Lista linii + jeden `"\\n".join()` na końcu: O(n) łączenia zamiast O(n^2).
    """
    lines = ["id,format,width,height,size_bytes"]
    for image_id in image_ids:
        try:
            path = _image_path(image_id)
            with Image.open(path) as img:
                fmt = img.format or "?"
                width, height = img.size
            size_bytes = path.stat().st_size
            lines.append(f"{image_id},{fmt},{width},{height},{size_bytes}")
        except ImageNotFoundError:
            lines.append(f"{image_id},ERROR,,,not_found")
    return "\n".join(lines)
