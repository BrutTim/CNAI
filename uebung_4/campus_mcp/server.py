"""Campus-Werkzeuge als MCP-Server.

Dieser Server läuft als eigener Container und bietet seine Werkzeuge über
das Model Context Protocol (MCP) an. Jeder MCP-Client kann sie nutzen:
unser Agent, aber genauso Claude Desktop, Cursor oder der MCP Inspector.

Transport: Streamable HTTP unter http://<host>:8000/mcp

Die Daten sind ausgedacht und liegen in belegung.json und speiseplan.json.
Buchungen liegen mit REDIS_URL gemeinsam in Valkey, ansonsten im Arbeitsspeicher.
"""

import json
import os
from datetime import date
from pathlib import Path

from mcp.server.fastmcp import FastMCP
import redis
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import PlainTextResponse

HIER = Path(__file__).parent
BELEGUNG = json.loads((HIER / "belegung.json").read_text(encoding="utf-8"))
SPEISEPLAN = json.loads((HIER / "speiseplan.json").read_text(encoding="utf-8"))

# Zeitfenster, in denen Seminarräume belegt oder gebucht werden können
SLOTS = ["08:00", "09:45", "11:30", "14:00", "15:45", "17:30"]
WOCHENTAGE = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]

# Buchungen von Studierenden: {(raum, datum, slot): name}
buchungen: dict[tuple[str, str, str], str] = {}

REDIS_URL = os.environ.get("REDIS_URL", "")
r = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=5) if REDIS_URL else None

mcp = FastMCP("campus", host="0.0.0.0", port=8000, stateless_http=True)


def _wochentag(datum: str) -> str:
    return WOCHENTAGE[date.fromisoformat(datum).weekday()]


def _belegt(raum: str, datum: str) -> dict[str, str]:
    """Alle belegten Slots eines Raums an einem Datum, mit Grund."""
    plan = BELEGUNG["raeume"].get(raum, {})
    belegt = dict(plan.get(_wochentag(datum), {}))
    if r is not None:
        prefix = f"buchung:{raum}:{datum}:"
        for schluessel in r.scan_iter(match=f"{prefix}*"):
            name = r.get(schluessel)
            if name is not None:
                belegt[schluessel[len(prefix):]] = f"gebucht von {name}"
        return belegt
    for (raumnummer, d, slot), name in buchungen.items():
        if raumnummer == raum and d == datum:
            belegt[slot] = f"gebucht von {name}"
    return belegt


@mcp.tool()
def raeume_auflisten() -> str:
    """Listet alle Seminarräume, die Studierende zum Lernen buchen können,
    mit Gebäude und Zahl der Plätze."""
    zeilen = [f"{r}: {info['plaetze']} Plätze, {info['ausstattung']}"
              for r, info in BELEGUNG["raeume"].items()]
    return "\n".join(zeilen)


@mcp.tool()
def raum_frei(raum: str, datum: str) -> str:
    """Zeigt, in welchen Zeitfenstern ein Seminarraum an einem Tag frei ist.

    raum: Raumnummer wie O-108 (Gebäude, Bindestrich, Nummer)
    datum: Datum im Format JJJJ-MM-TT, zum Beispiel 2026-11-05
    """
    raum = raum.strip().upper()
    if raum not in BELEGUNG["raeume"]:
        return f"Fehler: Raum {raum} gibt es nicht oder er ist nicht buchbar. Nutze raeume_auflisten."
    try:
        tag = _wochentag(datum)
    except ValueError:
        return f"Fehler: '{datum}' ist kein Datum im Format JJJJ-MM-TT."
    if tag in ("samstag", "sonntag"):
        return f"{raum} ist am {tag} geschlossen."
    belegt = _belegt(raum, datum)
    frei = [s for s in SLOTS if s not in belegt]
    return (f"{raum} am {datum} ({tag}): frei um {', '.join(frei) or 'keinem Slot'}. "
            f"Belegt: {', '.join(f'{s} ({g})' for s, g in sorted(belegt.items())) or 'nichts'}.")


@mcp.tool()
def raum_buchen(raum: str, datum: str, uhrzeit: str, name: str) -> str:
    """Bucht einen freien Seminarraum-Slot verbindlich für eine Person oder Lerngruppe.

    Nur verwenden, wenn die Person ausdrücklich eine Buchung möchte. Für reine
    Verfügbarkeitsfragen raum_frei verwenden. Dieses Werkzeug speichert keine
    Erinnerungen oder Wünsche für spätere Gespräche.

    raum: Buchbare Raumnummer, zum Beispiel O-108; siehe raeume_auflisten.
    datum: Datum im Format JJJJ-MM-TT, zum Beispiel 2026-11-06. Relative Angaben
        wie heute oder Freitag zuerst anhand von heute() in ein Datum umrechnen.
    uhrzeit: Einer der Slots 08:00, 09:45, 11:30, 14:00, 15:45 oder 17:30.
    name: Nicht leerer Name der Person oder Lerngruppe, zum Beispiel Kim.

    Fehlende Angaben erfragen, nicht erfinden. Buchungen sind nur montags bis
    freitags möglich. Derselbe Name für denselben Raum, Tag und Slot bestätigt
    eine vorhandene Buchung erneut, ohne eine zweite anzulegen (idempotent).
    Buchungen anderer Namen und feste Belegungen werden nicht überschrieben.
    Gibt eine Buchungsbestätigung oder eine Fehlermeldung mit Korrekturhinweisen zurück.
    """
    raum = raum.strip().upper()
    uhrzeit = uhrzeit.strip()
    name = name.strip()
    if raum not in BELEGUNG["raeume"]:
        return f"Fehler: Raum {raum} gibt es nicht oder er ist nicht buchbar. Nutze raeume_auflisten."

    try:
        if date.fromisoformat(datum).isoformat() != datum:
            raise ValueError("Datum muss im Format JJJJ-MM-TT sein")
        tag = _wochentag(datum)
    except ValueError:
        return f"Fehler: '{datum}' ist kein Datum im Format JJJJ-MM-TT."

    if tag in ("samstag", "sonntag"):
        return f"Fehler: {raum} ist am {tag} geschlossen. Wähle einen Tag von Montag bis Freitag."

    if uhrzeit not in SLOTS:
        return f"Fehler: '{uhrzeit}' ist kein gültiger Slot. Gültige Slots: {', '.join(SLOTS)}."

    if not name:
        return "Fehler: Gib einen Namen für die Person oder Lerngruppe an."

    # Feste Lehrveranstaltungen dürfen auch bei gleichem Namen nicht gebucht werden.
    if uhrzeit not in BELEGUNG["raeume"][raum].get(tag, {}):
        if r is not None:
            schluessel = f"buchung:{raum}:{datum}:{uhrzeit}"
            # Nur SET NX entscheidet über die Vergabe, kein getrenntes GET + SET.
            angelegt = r.set(schluessel, name, nx=True)
            besitzer = name if angelegt else r.get(schluessel)
        else:
            besitzer = buchungen.setdefault((raum, datum, uhrzeit), name)
        if besitzer == name:
            return f"{raum} am {datum} ({tag}) um {uhrzeit} erfolgreich für {name} gebucht."

    belegt = _belegt(raum, datum)
    frei = [slot for slot in SLOTS if slot not in belegt]
    alternative = f"Freie Slots: {', '.join(frei)}." if frei else "An diesem Tag sind keine Slots mehr frei."
    return (f"Fehler: {raum} ist am {datum} ({tag}) um {uhrzeit} bereits belegt "
            f"({belegt.get(uhrzeit, 'gleichzeitige Änderung')}). {alternative}")


@mcp.tool()
def mensa_speiseplan(datum: str) -> str:
    """Speiseplan der Mensa (Gebäude M) für einen Tag, mit Preisen für Studierende.

    datum: Datum im Format JJJJ-MM-TT, zum Beispiel 2026-11-05
    """
    try:
        tag = _wochentag(datum)
    except ValueError:
        return f"Fehler: '{datum}' ist kein Datum im Format JJJJ-MM-TT."
    gerichte = SPEISEPLAN.get(tag)
    if not gerichte:
        return f"Am {tag} ({datum}) hat die Mensa geschlossen."
    return f"Mensa am {tag}, {datum}:\n" + "\n".join(f"- {g}" for g in gerichte)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    try:
        if r is not None:
            await run_in_threadpool(r.ping)
        return PlainTextResponse("ok")
    except redis.RedisError:
        return PlainTextResponse("Valkey nicht erreichbar", status_code=503)


def _buchungen_loeschen() -> None:
    if r is not None:
        for schluessel in r.scan_iter(match="buchung:*"):
            r.delete(schluessel)
    buchungen.clear()


@mcp.custom_route("/zuruecksetzen", methods=["POST"])
async def zuruecksetzen(request: Request) -> PlainTextResponse:
    """Kein Werkzeug, nur für messen.py: alle Buchungen löschen,
    damit jede Messung mit derselben Raumbelegung startet."""
    await run_in_threadpool(_buchungen_loeschen)
    return PlainTextResponse("ok")


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
