# Monitorizare_incinta_senzori_RaspberryPiPico2W
Prototip IoT cu Raspberry Pi Pico 2 W (MicroPython) și aplicație web Flask + SQLite pentru monitorizarea temperaturii (DS18B20), prezenței apei și gazelor inflamabile/fumului (MQ-2) în incinte urbane, cu alerte, grafice și export CSV.
## Structura proiectului

```
pico/
  main.py               programul plăcii: senzori, decizie, acționare fereastră, trimitere prin Wi-Fi
  config_exemplu.py     model pentru config.py (rețea Wi-Fi, parolă, adresa serverului)
  config.py             setările tale – NU se pune pe GitHub (.gitignore)
server/
  app.py                serverul web Flask + baza de date SQLite + API
  templates/index.html  pagina web (dashboard + comanda ferestrei)
  import_csv.py         opțional: importă măsurători dintr-un CSV
  requirements.txt      bibliotecile Python necesare (Flask)
  static/               opțional: chart.umd.min.js pentru grafic fără internet
```

| Fișier | Unde rulează |
|---|---|
| `pico/main.py`, `pico/config.py` | **pe Raspberry Pi Pico** (copiate pe placă din Thonny) |
| tot folderul `server/` | pe laptop |

Baza de date (`server/date_senzori.db`) **se creează automat** la prima pornire a serverului și se
umple cu datele trimise de Pico. Nu trebuie descărcată sau creată de mână.

## Conectarea senzorilor

| Senzor | Pin senzor | Pico 2 W |
|---|---|---|
| DS18B20 (sondă) | roșu | 3V3(OUT) – pin fizic 36 |
| DS18B20 (sondă) | negru | GND |
| DS18B20 (sondă) | galben/alb (date) | GP17 – pin fizic 22, **+ rezistență 4,7 kΩ între firul de date și 3V3** |
| Apă | S | GP27 / ADC1 – pin fizic 32 |
| Apă | + | 3V3(OUT) – pin fizic 36 |
| Apă | – | GND – de ex. pin fizic 33 |
| MQ-2 | VCC | VBUS (5 V) – pin fizic 40 |
| MQ-2 | GND | GND – de ex. pin fizic 38 |
| MQ-2 | AO | prin R1 = 10 kΩ la GP26 / ADC0 (pin fizic 31); GP26 prin R2 = 20 kΩ la GND |
| MQ-2 | DO | neconectat |


În cod, `Pin()` și `ADC()` folosesc numărul GP, nu numărul pinului fizic.
Doar GP26, GP27 și GP28 pot citi valori analogice.

## Pașii, o singură dată (instalare)

1. **Python pe laptop:** instalează Python 3 de pe python.org și bifează „Add python.exe to PATH”.
   Închide și redeschide Command Prompt.
2. **Flask:** în Command Prompt, în folderul `server`, rulează `pip install -r requirements.txt`
   (sau `pip install flask`).
3. **Firewall:** la prima pornire a serverului, Windows întreabă dacă Python poate accesa rețeaua –
   alege **Permite**. Dacă nu a întrebat și Pico nu poate trimite date, rulează în Command Prompt
   deschis ca administrator:
   `netsh advfirewall firewall add rule name="Flask 5000" dir=in action=allow protocol=TCP localport=5000`
4. **MicroPython pe Pico:** trebuie să fie instalat MicroPython pentru Raspberry Pi Pico 2 W
   (în Thonny, consola arată `MicroPython ... Raspberry Pi Pico 2 W with RP2350`).

## Pașii de fiecare dată (rulare)

1. **Pornește serverul.** În Command Prompt:
   ```
   cd <folderul proiectului>\server
   python app.py
   ```
   Lasă fereastra deschisă. Notează a doua adresă afișată, de ex. `Running on http://ip_address`
   (o mai poți afla cu `ipconfig` → „IPv4 Address”).
2. **Deschide pagina** în browser: http://localhost:5000 (de pe laptop) sau
   http://192.168.1.105:5000 (de pe telefon, în aceeași rețea).
3. **Configurează placa** (o singură dată, apoi doar dacă se schimbă rețeaua):
   - copiază `pico/config_exemplu.py` ca `config.py` și completează `WIFI_NUME`, `WIFI_PAROLA`
     (rețea de **2,4 GHz**) și `SERVER_URL = "http://ip_address:5000/api/date"` (IP-ul de la pasul 1)
   - în `main.py`: `R0`, `RL` (calibrarea MQ-2) și pragurile senzorilor (vezi mai jos)
4. **Pune fișierele pe Pico:** în Thonny, deschide `config.py` și `main.py` și salvează fiecare cu
   *File → Save as → Raspberry Pi Pico*, cu exact aceleași nume.
5. **Pornește placa:** Run în Thonny sau scoate și reintrodu cablul USB. După preîncălzirea MQ-2
   (2 minute), în consolă coloana „trimis” arată „da”, iar pagina se actualizează la 5 secunde.

## Senzorul de temperatură DS18B20

- Comunică digital prin 1-Wire; MicroPython are deja modulele `onewire` și `ds18x20`.
- Rezistența de 4,7 kΩ (merge și 10 kΩ) între firul de date și 3V3 este obligatorie la sondă.
- Verificare: pune `TEST_TEMP = True`, rulează – trebuie să apară „senzori gasiti pe 1-Wire: [...]”
  și temperatura; ține sonda în mână și temperatura crește. Apoi `TEST_TEMP = False`.
- Praguri: `TEMP_MIN` (16 °C, prea frig), `TEMP_MAX` (28 °C, prea cald), `TEMP_ALARMA` (45 °C).
- Dacă senzorul lipsește sau nu răspunde, programul continuă, iar temperatura apare goală pe pagină.



## Calibrare și praguri

- **Senzorul de apă:** pune `TEST_APA = True`, rulează și notează procentele pentru: uscat,
  câteva picături, senzor parțial în apă. Ajustează `APA_PRAG_DETECTIE` (implicit 5 %) și
  `APA_PRAG_INUNDATIE` (implicit 40 %), apoi pune `TEST_APA = False`.
  Nu ține senzorul în apă mai mult decât e necesar – traseele corodează.
- **MQ-2:** pune `CALIBRARE = True`, ține senzorul în aer curat, copiază valoarea R0 afișată în
  `R0 = ...`, apoi `CALIBRARE = False`. Ideal după ce senzorul a stat alimentat câteva ore.

## Date pentru documentație și date externe

- **Export:** pe pagină, „Descarcă toate datele (CSV)” – fișierul se deschide în Excel
  (grafice, tabele pentru documentație).
- **Import (opțional):** `python import_csv.py fisier.csv` adaugă în baza de date măsurători dintr-un
  CSV (de ex. un export anterior sau un set public, cu coloanele redenumite: `timp`, `apa_procent`,
  `gaz_ppm`, `stare` ...). Proiectul nu are nevoie de date externe, pentru că le produce senzorii.
- **Golire bază de date:** oprește serverul și șterge `date_senzori.db`; se recreează la pornire.

## Probleme frecvente

| Mesaj / simptom | Cauză probabilă |
|---|---|
| `Python was not found` | Python nu e instalat sau nu e în PATH – vezi instalarea |
| Pico: `Nu m-am putut conecta la Wi-Fi` | nume/parolă greșite sau rețea de 5 GHz |
| Pico: `ECONNABORTED` / „trimis: NU” | server oprit, IP greșit în `SERVER_URL`, firewall sau rețea care izolează dispozitivele (folosește hotspot de pe telefon) |
| Apă: valori fixe 0 % | firul S nu e pe GP27 sau lipsește GND |
| Temperatură goală / „Senzor negasit” | lipsește rezistența de 4,7 kΩ, firul de date nu e pe GP17 sau roșu/negru sunt inversate (sonda se încălzește – deconecteaz-o) |
| Temperatura 85 °C | valoare implicită la pornire / alimentare insuficientă – verifică firele |
| Gaz: ALARMĂ permanentă | `R0` necalibrat (a rămas 10.0) |
| Grafic lipsă pe pagină | fără internet – pune `chart.umd.min.js` în `server/static/` |
| Servomotorul tremură / placa se resetează | servomotorul trage mult curent – folosește alt port USB sau un cablu mai scurt; verifică GND-ul comun |
| Servomotorul nu se mișcă | firul de semnal nu e pe GP16 (pin fizic 21) sau `SERVO_ACTIV = False` |

## API

- `POST /api/date` – primește o măsurătoare (JSON) și o salvează
- `GET /api/date?limita=200` – ultimele măsurători (JSON)
- `GET /api/export.csv` – toate măsurătorile (CSV)
- `GET /api/fereastra` / `POST /api/fereastra` `{"mod": "auto" | "deschis" | "inchis"}` – modul ferestrei
- `GET /` – pagina web
