# Importa masuratori dintr-un fisier CSV in baza de date a aplicatiei (date_senzori.db).
#
# NU este necesar pentru functionarea proiectului: baza de date se umple singura cu datele
# trimise de Pico. Scriptul e util daca vrei sa:
#   - refolosesti un export facut anterior din pagina web (butonul "Descarca toate datele (CSV)");
#   - adaugi date dintr-un set public (Kaggle, UCI etc.), dupa ce redenumesti coloanele.
#
# Utilizare:   python import_csv.py fisier.csv
#
# Coloane recunoscute (restul sunt ignorate; lipsa unei coloane = valoare goala):
#   timp (format AAAA-LL-ZZ HH:MM:SS), dispozitiv, stare, apa_procent, apa_stare,
#   gaz_v, gaz_rs, gaz_raport, gaz_ppm, gaz_stare
# Separatorul poate fi virgula sau punct si virgula.

import csv
import sys

from app import CAMPURI, TEXTE, db, init_db


def main(cale):
    init_db()
    with open(cale, newline="", encoding="utf-8-sig") as f:
        mostra = f.read(2048)
        f.seek(0)
        dialect = csv.Sniffer().sniff(mostra, delimiters=",;")
        cititor = csv.DictReader(f, dialect=dialect)
        if "timp" not in (cititor.fieldnames or []):
            sys.exit("Fisierul trebuie sa aiba o coloana 'timp'.")
        adaugate = 0
        with db() as con:
            for r in cititor:
                def numar(c):
                    v = (r.get(c) or "").strip().replace(",", ".")
                    try:
                        return float(v) if v else None
                    except ValueError:
                        return None
                valori = [numar(c) for c in CAMPURI] + [(r.get(c) or None) for c in TEXTE]
                coloane = CAMPURI + TEXTE
                con.execute(
                    "INSERT INTO masuratori (timp, dispozitiv, " + ", ".join(coloane) + ") "
                    "VALUES (?, ?, " + ", ".join("?" * len(coloane)) + ")",
                    [r["timp"].strip(), (r.get("dispozitiv") or "import").strip()] + valori,
                )
                adaugate += 1
    print("Am importat {} masuratori.".format(adaugate))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Utilizare: python import_csv.py fisier.csv")
    main(sys.argv[1])
