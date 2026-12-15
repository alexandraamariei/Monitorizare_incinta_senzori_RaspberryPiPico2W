# Server web pentru monitorizarea mediului intr-o incinta urbana (Flask + SQLite)
# Pornire:  python app.py   -> deschide in browser http://localhost:5000
# Baza de date (date_senzori.db) se creeaza automat la prima pornire.
#
# Pico 2 W trimite date prin POST la  http://<IP-laptop>:5000/api/date  (JSON)
# Exemplu JSON: {"dispozitiv": "pico1", "stare": "NORMAL",
#                "temperatura": 22.5, "temp_stare": "Confortabil",
#                "apa_procent": 0.4, "apa_stare": "Uscat",
#                "gaz_v": 1.25, "gaz_rs": 3.0, "gaz_raport": 9.5, "gaz_ppm": 5, "gaz_stare": "Normal"}
# Toate campurile de senzori sunt optionale (null daca senzorul lipseste).

import csv
import io
import os
import sqlite3
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "date_senzori.db")
CAMPURI = ["temperatura", "apa_procent", "gaz_v", "gaz_rs", "gaz_raport", "gaz_ppm"]
TEXTE = ["stare", "temp_stare", "apa_stare", "gaz_stare"]

app = Flask(__name__)


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS masuratori (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timp TEXT NOT NULL,
                dispozitiv TEXT,
                gaz_v REAL, gaz_rs REAL, gaz_raport REAL, gaz_ppm REAL,
                stare TEXT
            )""")
        # migrare: adauga coloanele noi daca baza de date e dintr-o versiune mai veche
        existente = {r[1] for r in con.execute("PRAGMA table_info(masuratori)")}
        for col, tip in [("apa_procent", "REAL"), ("apa_stare", "TEXT"), ("gaz_stare", "TEXT"),
                         ("temperatura", "REAL"), ("temp_stare", "TEXT")]:
            if col not in existente:
                con.execute("ALTER TABLE masuratori ADD COLUMN {} {}".format(col, tip))


def numar(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


@app.post("/api/date")
def primeste_date():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(eroare="Trimite un obiect JSON"), 400
    valori = [numar(d.get(c)) for c in CAMPURI] + [
        None if d.get(c) is None else str(d.get(c)) for c in TEXTE]
    coloane = CAMPURI + TEXTE
    timp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db() as con:
        con.execute(
            "INSERT INTO masuratori (timp, dispozitiv, " + ", ".join(coloane) + ") "
            "VALUES (?, ?, " + ", ".join("?" * len(coloane)) + ")",
            [timp, str(d.get("dispozitiv", "pico"))] + valori,
        )
    print(timp, d)
    return jsonify(ok=True, timp=timp), 201


@app.get("/api/date")
def citeste_date():
    try:
        limita = max(1, min(int(request.args.get("limita", 200)), 5000))
    except ValueError:
        limita = 200
    with db() as con:
        randuri = con.execute(
            "SELECT * FROM masuratori ORDER BY timp DESC, id DESC LIMIT ?", (limita,)
        ).fetchall()
    return jsonify([dict(r) for r in reversed(randuri)])


@app.get("/api/export.csv")
def export_csv():
    """Toate masuratorile, ca fisier CSV (se deschide in Excel) - util pentru documentatie."""
    with db() as con:
        randuri = con.execute("SELECT * FROM masuratori ORDER BY timp, id").fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    if randuri:
        w.writerow(randuri[0].keys())
        w.writerows([tuple(r) for r in randuri])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=masuratori.csv"})


@app.get("/")
def pagina():
    return render_template("index.html")


init_db()

if __name__ == "__main__":
    # host="0.0.0.0" ca Pico (din aceeasi retea Wi-Fi) sa poata trimite date la laptop
    app.run(host="0.0.0.0", port=5000, debug=False)