"""Zbiorczy plik Excel z zamówień cateringu świątecznego – z archiwum pobranego przez pull-orders.py.

Użycie:  python tools/export-orders.py
Wynik:   archiwum-zgloszen/Avocado-catering-swiateczny-2026.xlsx  (dane osobowe – NIE commitować)
Pomija zamówienia testowe (TEST / OlekCodeTech) i zgłoszenia odrzucone przez walidację.
"""
import json, re
from collections import OrderedDict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "archiwum-zgloszen"
OUT = SRC / "Avocado-catering-swiateczny-2026.xlsx"
ITEM = re.compile(r"^- (.+): (\d+) × (.+?) po (\d+) zł = (\d+) zł$")


def field(body, label):
    m = re.search(rf"^{re.escape(label)}: (.*)$", body, re.M)
    return m.group(1).strip() if m else ""


def parse(r):
    b = r.get("tresc") or ""
    items = [ITEM.match(l) for l in b.splitlines()]
    items = [(m[1], int(m[2]), m[3], int(m[4]), int(m[5])) for m in items if m]
    notes = re.search(r"\nUwagi:\n(.*?)\n\nOŚWIADCZENIA", b, re.S)
    sposob = field(b, "Sposób otrzymania")
    return {
        "czas": r["czas"], "ref": r.get("ref") or field(b, "Numer zgłoszenia"),
        "name": field(b, "Imię i nazwisko"), "phone": field(b, "Telefon"), "email": field(b, "E-mail"),
        "home": field(b, "Adres zamieszkania"),
        "sposob": "Dostawa" if sposob.startswith("DOSTAWA") else "Odbiór osobisty",
        "sposob_full": sposob, "ship": field(b, "Adres dostawy"),
        "total": int(r.get("total") or 0), "items": items,
        "notes": notes.group(1).strip() if notes else "",
        "podejrzane": bool(r.get("podejrzane")), "status": r.get("status", ""),
    }


def main():
    orders, skipped = OrderedDict(), []
    for f in sorted(SRC.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("form") != "catering":
                if (r.get("dane") or {}).get("form") == "catering":
                    skipped.append(f"{r['czas']} odrzucone ({r['status']})")
                continue
            o = parse(r)
            if "TEST" in o["ref"] or "TEST OlekCodeTech" in o["notes"]:
                skipped.append(f"{o['czas']} {o['ref']} test")
                continue
            # to samo zamówienie wysłane drugi raz (np. podwójne kliknięcie) – inny numer, identyczna treść
            sig = (r.get("tresc") or "").replace(o["ref"], "")
            sig = re.sub(r"\((\d{4}-\d\d-\d\d \d\d:\d\d)\)|Wysłano: .*", "", sig)
            dup = next((p for p in orders.values() if p["sig"] == sig), None)
            if dup:
                dup["dups"].append(o["ref"])
                skipped.append(f"{o['czas']} {o['ref']} duplikat {dup['ref']}")
                continue
            o["sig"], o["dups"] = sig, []
            orders[o["ref"]] = o

    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="4E6B2F")

    def sheet(ws, headers, rows, widths):
        ws.append(headers)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
            c.alignment = Alignment(vertical="center", wrap_text=True)
        for row in rows:
            ws.append(row)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(vertical="top", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active
    ws.title = "Zamówienia"
    sheet(ws, ["Data zamówienia", "Numer", "Imię i nazwisko", "Telefon", "E-mail", "Sposób otrzymania",
               "Adres dostawy", "Adres zamieszkania", "Zamówione produkty (ilość, cena, razem)", "Wartość (zł)",
               "Dostawa / odbiór – szczegóły", "Uwagi klienta", "Do sprawdzenia", "Duplikat"],
          [[o["czas"][:16].replace("T", " "), o["ref"], o["name"], o["phone"], o["email"], o["sposob"],
            (o["ship"] if o["ship"] and "jak adres" not in o["ship"] else (o["home"] if o["sposob"] == "Dostawa" else "")),
            o["home"], "\n".join(f"{n} – {q} × {u} po {p} zł = {s} zł" for n, q, u, p, s in o["items"]), o["total"],
            o["sposob_full"], o["notes"], "tak" if o["podejrzane"] else "",
            ("Wysłane drugi raz jako " + ", ".join(o["dups"]) + " – to samo zamówienie, liczone raz") if o["dups"] else ""]
           for o in orders.values()],
          [17, 13, 24, 15, 28, 16, 32, 32, 60, 12, 40, 40, 12, 30])

    ws2 = wb.create_sheet("Pozycje")
    sheet(ws2, ["Numer", "Imię i nazwisko", "Produkt", "Ilość", "Jednostka", "Cena (zł)", "Razem (zł)", "Sposób otrzymania"],
          [[o["ref"], o["name"], n, q, u, p, s, o["sposob"]] for o in orders.values() for n, q, u, p, s in o["items"]],
          [13, 24, 40, 8, 14, 10, 11, 17])

    agg = OrderedDict()
    for o in orders.values():
        for n, q, u, p, s in o["items"]:
            a = agg.setdefault(n, [n, 0, u, 0, 0])
            a[1] += q; a[3] += s; a[4] += 1
    ws3 = wb.create_sheet("Suma produktów")
    sheet(ws3, ["Produkt", "Łączna ilość", "Jednostka", "Wartość (zł)", "Liczba zamówień"],
          sorted(agg.values(), key=lambda a: a[0]), [40, 13, 14, 13, 15])
    n = ws3.max_row + 1
    ws3.append(["RAZEM", None, None, sum(a[3] for a in agg.values()), len(orders)])
    for c in ws3[n]:
        c.font = Font(bold=True)

    wb.save(OUT)
    print(f"Zamówień: {len(orders)}, wartość: {sum(o['total'] for o in orders.values())} zł -> {OUT}")
    for o in orders.values():
        print(f"  {o['czas'][:16]}  {o['ref']}  {o['total']:>5} zł  {o['name']}{'  [do sprawdzenia]' if o['podejrzane'] else ''}")
    for s in skipped:
        print("  pominięto:", s)


if __name__ == "__main__":
    main()
