# Monitorizarea mediului intr-o incinta urbana - Raspberry Pi Pico 2 W (MicroPython)
# Senzori: temperatura DS18B20 + prezenta/nivelul apei (scurgeri, condens, inundatie) + gaze inflamabile/fum MQ-2
# Actionare: servomotor SG90 care deschide/inchide fereastra (automat la gaz/caldura sau manual din pagina web)
# Datele sunt trimise prin Wi-Fi catre serverul web (Flask).
#
# Conectare senzor apa:  +  -> 3V3(OUT) (pin 36), -  -> GND,  S -> GP27 / ADC1 (pin 32)
# Conectare MQ-2:        VCC -> VBUS (pin 40), GND -> GND, AO -> R1 10k -> GP26 (pin 31), GP26 -> R2 20k -> GND
# Conectare servo SG90:  maro -> GND, rosu -> VBUS (pin 40), portocaliu (semnal) -> GP16 (pin 21)
# Conectare DS18B20:     rosu -> 3V3(OUT) (pin 36), negru -> GND, galben/alb (date) -> GP17 (pin 22)
#                        + rezistenta 4,7 kOhm intre firul de date si 3V3 (pull-up)
#
# Pasi:
#  1. Completeaza config.py (WIFI_NUME, WIFI_PAROLA, SERVER_URL) si, mai jos, R0 si RL.
#  2. Ruleaza o data cu TEST_APA = True ca sa vezi valorile senzorului de apa
#     (uscat / cateva picaturi / in apa) si ajusteaza APA_PRAG_DETECTIE si APA_PRAG_INUNDATIE.
#  3. Pune TEST_APA = False, porneste serverul pe laptop (python app.py) si ruleaza programul.

from machine import ADC, Pin, PWM
import time
import network
import onewire
import ds18x20

try:
    import requests
except ImportError:
    import urequests as requests

# ---------------- Setari Wi-Fi si server ----------------
# Datele personale (retea, parola, IP) stau in config.py, care NU se pune pe GitHub.
# Copiaza config_exemplu.py ca config.py, completeaza-l si salveaza-l pe Pico langa main.py.
try:
    from config import WIFI_NUME, WIFI_PAROLA, SERVER_URL
except ImportError:
    WIFI_NUME = "alex"
    WIFI_PAROLA = "teodora2"
    SERVER_URL = "http://192.168.1.100:5000/api/date"
    print("ATENTIE: lipseste config.py pe placa - folosesc valorile implicite.")
DISPOZITIV = "pico1"

# ---------------- Moduri de lucru ----------------
TEST_APA = False          # True = afiseaza doar valorile senzorului de apa (pentru stabilirea pragurilor)
TEST_TEMP = False         # True = afiseaza doar temperatura (pentru verificarea DS18B20)
CALIBRARE = False         # True = calibreaza MQ-2 in aer curat (afiseaza R0)

# ---------------- Senzor de apa ----------------
PIN_APA = 27              # GP27 = ADC1
APA_PRAG_DETECTIE = 5     # % peste care se considera ca exista apa (scurgere)
APA_PRAG_INUNDATIE = 40   # % peste care se considera inundatie
APA_ESANTIOANE = 20

# ---------------- Senzor gaz MQ-2 ----------------
MQ2_ACTIV = True          # pune False daca nu ai MQ-2 conectat
R0 = 0.59               # kOhm - valoarea ta de la calibrare
RL = 1.0                  # kOhm - rezistenta de sarcina de pe modul ("102" = 1.0, "103" = 10.0)
PIN_GAZ = 26              # GP26 = ADC0
R1 = 10.0                 # kOhm, rezistenta de sus a divizorului
R2 = 20.0                 # kOhm, rezistenta de jos a divizorului
VCC_SENZOR = 5.0          # V, alimentarea MQ-2 (VBUS)
V_REF = 3.3
GAZ_ESANTIOANE = 200
PREINCALZIRE_S = 60       # secunde de preincalzire MQ-2 la pornire (pune 120 pentru masuratorile finale)
A_CURBA = 574.25          # curba MQ-2 pentru GPL (aproximare din fisa tehnica)
B_CURBA = -2.222
RAPORT_AER_CURAT = 9.83   # Rs/R0 in aer curat (fisa tehnica MQ-2)
GAZ_PRAG_ATENTIE = 100    # ppm GPL-echivalent
GAZ_PRAG_ALARMA = 500

# ---------------- Senzor temperatura DS18B20 ----------------
TEMP_ACTIV = True         # pune False daca nu ai DS18B20 conectat
PIN_TEMP = 17             # GP17
TEMP_MIN = 16.0           # grade C - sub aceasta valoare: ATENTIE (prea frig)
TEMP_MAX = 28.0           # grade C - peste aceasta valoare: ATENTIE (prea cald); in modul automat se deschide fereastra
TEMP_ALARMA = 45.0        # grade C - peste aceasta valoare: ALARMA (temperatura anormala, posibil incendiu)
TEMP_CORECTIE = 0.0       # corectie optionala fata de un termometru de referinta

# ---------------- Actionare: fereastra (servomotor SG90) ----------------
SERVO_ACTIV = False       # pune True cand ai conectat servomotorul (starea ferestrei apare oricum pe pagina)
PIN_SERVO = 16            # GP16
UNGHI_INCHIS = 0          # grade - pozitia "fereastra inchisa"
UNGHI_DESCHIS = 90        # grade - pozitia "fereastra deschisa"
INCHIDERE_DUPA_S = 30     # in modul automat: inchide fereastra dupa atatea secunde fara motiv de aerisire

INTERVAL_S = 5            # secunde intre masuratori

# ---------------- Hardware ----------------
adc_apa = ADC(Pin(PIN_APA))
adc_gaz = ADC(Pin(PIN_GAZ)) if MQ2_ACTIV else None
led = Pin("LED", Pin.OUT)
senzor_temp = None
if TEMP_ACTIV:
    senzor_temp = ds18x20.DS18X20(onewire.OneWire(Pin(PIN_TEMP)))
rom_temp = None           # adresa senzorului pe magistrala 1-Wire (gasita la prima citire)

servo = None
if SERVO_ACTIV:
    servo = PWM(Pin(PIN_SERVO))
    servo.freq(50)            # servomotoarele folosesc impulsuri la 50 Hz (perioada 20 ms)

wlan = network.WLAN(network.STA_IF)

NIVEL = {"NORMAL": 0, "ATENTIE": 1, "ALARMA": 2}   # pentru starea generala


# ---------------- Senzor apa ----------------
def citeste_apa():
    """Returneaza (procent 0-100, stare)."""
    total = 0
    for _ in range(APA_ESANTIOANE):
        total += adc_apa.read_u16()
        time.sleep_ms(2)
    procent = (total / APA_ESANTIOANE) * 100 / 65535
    if procent < APA_PRAG_DETECTIE:
        return procent, "NORMAL", "Uscat"
    if procent < APA_PRAG_INUNDATIE:
        return procent, "ATENTIE", "Apa detectata - posibila scurgere"
    return procent, "ALARMA", "Inundatie - opreste apa si verifica sursa"


# ---------------- Senzor gaz ----------------
def citeste_tensiune_gaz():
    total = 0
    for _ in range(GAZ_ESANTIOANE):
        total += adc_gaz.read_u16()
        time.sleep_ms(2)
    v_pin = (total / GAZ_ESANTIOANE) * V_REF / 65535
    return v_pin * (R1 + R2) / R2


def calculeaza_rs(v_out):
    if v_out < 0.01:
        v_out = 0.01
    return RL * (VCC_SENZOR - v_out) / v_out


def citeste_gaz():
    """Returneaza dict cu valorile gazului sau None daca MQ-2 nu e activ."""
    if not MQ2_ACTIV:
        return None
    v = citeste_tensiune_gaz()
    rs = calculeaza_rs(v)
    raport = rs / R0
    ppm = A_CURBA * (raport ** B_CURBA)
    if ppm < GAZ_PRAG_ATENTIE:
        nivel, text = "NORMAL", "Normal"
    elif ppm < GAZ_PRAG_ALARMA:
        nivel, text = "ATENTIE", "Gaz/fum detectat"
    else:
        nivel, text = "ALARMA", "Nivel ridicat de gaz/fum - aeriseste"
    return {"v": v, "rs": rs, "raport": raport, "ppm": ppm, "nivel": nivel, "text": text}


# ---------------- Senzor temperatura ----------------
def citeste_temperatura():
    """Returneaza (temperatura, nivel, text) sau (None, 'NORMAL', None) daca senzorul lipseste/nu raspunde."""
    global rom_temp
    if senzor_temp is None:
        return None, "NORMAL", None
    try:
        if rom_temp is None:
            gasiti = senzor_temp.scan()
            if not gasiti:
                return None, "NORMAL", "Senzor negasit"
            rom_temp = gasiti[0]
        senzor_temp.convert_temp()
        time.sleep_ms(750)                     # DS18B20 are nevoie de ~750 ms pentru o masuratoare
        t = senzor_temp.read_temp(rom_temp) + TEMP_CORECTIE
    except Exception:
        rom_temp = None                        # se reincearca gasirea senzorului la urmatoarea citire
        return None, "NORMAL", "Eroare la citire"
    if t >= TEMP_ALARMA:
        return t, "ALARMA", "Temperatura anormal de ridicata"
    if t > TEMP_MAX:
        return t, "ATENTIE", "Prea cald"
    if t < TEMP_MIN:
        return t, "ATENTIE", "Prea frig"
    return t, "NORMAL", "Confortabil"


# ---------------- Actionare fereastra ----------------
def seteaza_unghi(unghi):
    """SG90: impuls de 0,5 ms = 0 grade ... 2,5 ms = 180 grade."""
    if servo is None:
        return
    unghi = max(0, min(180, unghi))
    servo.duty_ns(int(500_000 + unghi * 2_000_000 / 180))


def motiv_aerisire(gaz_nivel, temperatura):
    """In modul automat fereastra se deschide la gaz/fum sau cand e prea cald.
    La temperatura de ALARMA (posibil incendiu) NU se deschide: aerul proaspat ar intretine focul."""
    if temperatura is not None and temperatura >= TEMP_ALARMA:
        return False
    if gaz_nivel in ("ATENTIE", "ALARMA"):
        return True
    if temperatura is not None and temperatura > TEMP_MAX:
        return True
    return False


def decide_fereastra(mod, aerisire, deschisa, secunde_fara_motiv):
    """Decizia: True = fereastra trebuie sa fie deschisa.
    mod: 'auto' / 'deschis' / 'inchis' (ales din pagina web)."""
    if mod == "deschis":
        return True
    if mod == "inchis":
        return False
    # mod automat: deschide cand exista un motiv de aerisire, inchide dupa INCHIDERE_DUPA_S secunde fara motiv
    if aerisire:
        return True
    if deschisa and secunde_fara_motiv < INCHIDERE_DUPA_S:
        return True
    return False


# ---------------- Wi-Fi ----------------
def conecteaza_wifi(timeout_s=20):
    if wlan.isconnected():
        return True
    wlan.active(True)
    print("Conectare la Wi-Fi '{}'...".format(WIFI_NUME))
    wlan.connect(WIFI_NUME, WIFI_PAROLA)
    for _ in range(timeout_s):
        if wlan.isconnected():
            print("Conectat. IP Pico:", wlan.ifconfig()[0])
            return True
        led.toggle()
        time.sleep(1)
    led.off()
    print("Nu m-am putut conecta la Wi-Fi (verifica numele si parola; reteaua trebuie sa fie de 2.4 GHz).")
    return False


def trimite(date):
    """Trimite masuratoarea. Returneaza (ok, mod_fereastra) - modul vine in raspunsul serverului."""
    if not conecteaza_wifi():
        return False, None
    try:
        r = requests.post(SERVER_URL, json=date)
        ok = r.status_code == 201
        mod = None
        if ok:
            try:
                mod = r.json().get("fereastra_mod")
            except Exception:
                pass
        r.close()
        return ok, mod
    except Exception as e:
        print("  Nu am putut trimite datele la server:", e)
        return False, None


# ---------------- Moduri de lucru ----------------
def test_apa():
    print("TEST senzor apa: noteaza valorile pentru uscat / cateva picaturi / in apa. Ctrl+C pentru oprire.")
    while True:
        procent, nivel, text = citeste_apa()
        print("apa: {:5.1f} %   (raw {:5d})   {}".format(procent, int(procent * 655.35), text))
        time.sleep(1)


def test_temp():
    print("TEST DS18B20: tine sonda in mana sau in apa calda/rece. Ctrl+C pentru oprire.")
    if senzor_temp is not None:
        print("senzori gasiti pe 1-Wire:", senzor_temp.scan())
    while True:
        t, nivel, text = citeste_temperatura()
        print("temperatura:", "-" if t is None else "{:.2f} C".format(t), "  ", text)
        time.sleep(1)


def preincalzire():
    if not MQ2_ACTIV:
        return
    print("Preincalzire MQ-2 {} s...".format(PREINCALZIRE_S))
    for s in range(PREINCALZIRE_S, 0, -1):
        led.toggle()
        if s % 10 == 0:
            print("  mai sunt {} s".format(s))
        time.sleep(1)
    led.off()


def calibrare(numar=30):
    print("CALIBRARE MQ-2: tine senzorul in aer curat.")
    valori = []
    for i in range(numar):
        rs = calculeaza_rs(citeste_tensiune_gaz())
        valori.append(rs)
        print("  {}/{}  Rs = {:.2f} kOhm".format(i + 1, numar, rs))
        time.sleep(2)
    rs_mediu = sum(valori) / len(valori)
    r0 = rs_mediu / RAPORT_AER_CURAT
    print("\n>>> R0 = {:.2f}  (copiaza in cod: R0 = {:.2f} si pune CALIBRARE = False)".format(r0, r0))


def monitorizare():
    conecteaza_wifi()
    mod = "auto"                 # pana la primul raspuns de la server (si daca serverul nu raspunde)
    deschisa = False
    seteaza_unghi(UNGHI_INCHIS)
    ultimul_motiv = time.time() - INCHIDERE_DUPA_S
    print("Monitorizare pornita. Ctrl+C pentru oprire.\n")
    print(" temp[C]  apa[%]  gaz[ppm]  fereastra  mod      trimis  stare")
    while True:
        temp, temp_nivel, temp_text = citeste_temperatura()
        apa_procent, apa_nivel, apa_text = citeste_apa()
        gaz = citeste_gaz()
        gaz_nivel = gaz["nivel"] if gaz else "NORMAL"

        # starea generala = cea mai grava dintre senzori
        nivel = "NORMAL"
        for n in (temp_nivel, apa_nivel, gaz_nivel):
            if NIVEL[n] > NIVEL[nivel]:
                nivel = n
        led.value(0 if nivel == "NORMAL" else 1)

        # decizie + actionare fereastra
        aerisire = motiv_aerisire(gaz_nivel, temp)
        if aerisire:
            ultimul_motiv = time.time()
        elif temp_nivel == "ALARMA":
            ultimul_motiv = time.time() - INCHIDERE_DUPA_S   # la temperatura de alarma: inchide imediat (mod automat)
        noua = decide_fereastra(mod, aerisire, deschisa, time.time() - ultimul_motiv)
        if noua != deschisa:
            deschisa = noua
            seteaza_unghi(UNGHI_DESCHIS if deschisa else UNGHI_INCHIS)
            print("  -> fereastra {}".format("DESCHISA" if deschisa else "INCHISA"))

        date = {
            "dispozitiv": DISPOZITIV,
            "stare": nivel,
            "temperatura": round(temp, 1) if temp is not None else None,
            "temp_stare": temp_text,
            "apa_procent": round(apa_procent, 1),
            "apa_stare": apa_text,
            "gaz_v": round(gaz["v"], 3) if gaz else None,
            "gaz_rs": round(gaz["rs"], 3) if gaz else None,
            "gaz_raport": round(gaz["raport"], 3) if gaz else None,
            "gaz_ppm": round(gaz["ppm"], 1) if gaz else None,
            "gaz_stare": gaz["text"] if gaz else None,
            "fereastra": "deschisa" if deschisa else "inchisa",
            "fereastra_mod": mod,
        }
        ok, mod_server = trimite(date)
        print("{:>8}  {:6.1f}  {:8}  {:>9}  {:7}  {:>6}  {}".format(
            "{:.1f}".format(temp) if temp is not None else "-", apa_procent, "{:.0f}".format(gaz["ppm"]) if gaz else "-",
            "deschisa" if deschisa else "inchisa", mod, "da" if ok else "NU", nivel))

        # comanda primita din pagina web: se aplica imediat
        if mod_server in ("auto", "deschis", "inchis") and mod_server != mod:
            mod = mod_server
            print("  comanda din pagina web: mod", mod)
            noua = decide_fereastra(mod, aerisire, deschisa, time.time() - ultimul_motiv)
            if noua != deschisa:
                deschisa = noua
                seteaza_unghi(UNGHI_DESCHIS if deschisa else UNGHI_INCHIS)
                print("  -> fereastra {}".format("DESCHISA" if deschisa else "INCHISA"))
        time.sleep(INTERVAL_S)


if TEST_APA:
    test_apa()
elif TEST_TEMP:
    test_temp()
elif CALIBRARE:
    preincalzire()
    calibrare()
else:
    preincalzire()
    monitorizare()
