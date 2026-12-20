#!/usr/bin/env python3
"""Avvisa via ntfy quando il livello idrometrico di Sarna (Lamone) supera le soglie.

API non documentata ufficialmente: e' la stessa chiamata usata dalla mappa di
Allerta Meteo Emilia-Romagna. Potrebbe cambiare senza preavviso.
"""
import json, os, sys, time, urllib.parse, urllib.request

STATION = os.environ.get("STATION_NAME", "Sarna").lower()
TOPIC = os.environ["NTFY_TOPIC"]
S1 = float(os.environ.get("SOGLIA_1", "2.0"))  # gialla
S2 = float(os.environ.get("SOGLIA_2", "3.5"))  # arancione
S3 = float(os.environ.get("SOGLIA_3", "4.5"))  # rossa
STATE_FILE = os.environ.get("STATE_FILE", "state/state.json")
SLOT_MS = 30 * 60 * 1000
BASE = "https://allertameteo.regione.emilia-romagna.it/o/api/allerta/get-sensor-values-no-time"


def fetch(slot_ms):
    q = urllib.parse.urlencode({
        "variabile": "254,0,0/1,-,-,-/B13215",
        "time": slot_ms, "ts": slot_ms,
        "latestAvailableTimeIsKnown": "false",
    }, safe=",/-")
    req = urllib.request.Request(f"{BASE}?{q}", headers={"User-Agent": "sarna-alert/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def current_level():
    slot = int(time.time() * 1000) // SLOT_MS * SLOT_MS
    for back in range(4):  # se lo slot e' vuoto, prova i precedenti
        data = fetch(slot - back * SLOT_MS)
        for st in data:
            if isinstance(st, dict) and STATION in str(st.get("nomestaz", "")).lower():
                if st.get("value") is not None:
                    return float(st["value"]), st.get("nomestaz"), slot - back * SLOT_MS
    return None


def notify(title, msg, priority="default", tags="ocean"):
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}", data=msg.encode("utf-8"),
        headers={"Title": title, "Priority": priority, "Tags": tags,
                 "Click": "https://allertameteo.regione.emilia-romagna.it/livello-idrometrico"})
    urllib.request.urlopen(req, timeout=30).read()


def main():
    if os.environ.get("TEST") == "true":
        notify("Test Sarna", "Notifica di prova: tutto funziona.")
        return
    res = current_level()
    if res is None:
        print("Nessun dato per la stazione", STATION)
        sys.exit(1)
    level, name, slot = res
    stato = 3 if level >= S3 else 2 if level >= S2 else 1 if level >= S1 else 0
    print(f"{name}: {level:.2f} m -> livello {stato}")

    try:
        with open(STATE_FILE) as f:
            prev = json.load(f).get("stato", 0)
    except Exception:
        prev = 0

    if stato > prev:
        nomi = {1: "GIALLA", 2: "ARANCIONE", 3: "ROSSA"}
        notify(f"{name}: soglia {nomi[stato]}",
               f"Livello {level:.2f} m (soglie {S1}/{S2}/{S3}).",
               priority={1: "high", 2: "urgent", 3: "urgent"}[stato],
               tags="warning" if stato == 1 else "rotating_light")
    elif prev > 0 and stato == 0:
        notify(f"{name}: rientrato", f"Livello {level:.2f} m, sotto la soglia gialla.", tags="white_check_mark")

    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump({"stato": stato, "level": level, "slot": slot}, f)


if __name__ == "__main__":
    main()
