# Aufgabe 4

## Teil 1

### Teil 1.1

Der Model Server verwendet einen Speicher-Request von `4Gi` und ein Limit von
`5Gi` sowie einen CPU-Request von `2` und ein CPU-Limit von `4`. Die Rechnung
und die Messwerte dazu stehen unten bei **Teil 1 · Aufgabe 2**.

/Users/timbrutscher/.zshrc:12: command not found: ng
(base) timbrutscher@MacBook-Pro-von-Tim CNAI % curl http://localhost:8080/health
{"status":"ok"}%
(base) timbrutscher@MacBook-Pro-von-Tim CNAI % curl http://localhost:8080/v1/models
{"error":{"message":"Invalid API Key","type":"authentication_error","code":401}}%
(base) timbrutscher@MacBook-Pro-von-Tim CNAI % curl http://localhost:8080/v1/models -H "Authorization: Bearer xxx"
{"models":[{"name":"qwen2.5-3b-q4","model":"qwen2.5-3b-q4","modified_at":"","size":"","digest":"","type":"model","description":"","tags":[""],"capabilities":["completion"],"parameters":"","details":{"parent_model":"","format":"gguf","family":"","families":[""],"parameter_size":"","quantization_level":""}}],"object":"list","data":[{"id":"qwen2.5-3b-q4","aliases":["qwen2.5-3b-q4"],"tags":[],"object":"model","architecture":{"input_modalities":["text"],"output_modalities":["text"]},"created":1796999298,"owned_by":"llamacpp","meta":{"vocab_type":2,"n_vocab":151936,"n_ctx":4096,"n_ctx_train":32768,"n_embd":2048,"n_params":3397103616,"size":2098976768,"ftype":"Q4_K - Medium"}}]}%

### Teil 1.3

python app/frag.py --sitzung kim --verlauf
  user      Ist O-108 am Freitag um 14 Uhr frei?
  assistant → raum_frei({"raum": "O-108", "datum": "2026-11-05"})
  tool      O-108 am 2026-11-05 (donnerstag): frei um 11:30, 15:45, 17:30. Belegt: 08:00 (Webapplikationen), 09:45 (Webapplikationen), 14:00 (Tutorium).
  assistant O-108 am Freitag um 14 Uhr ist belegt.
  user      Dann buch ihn mir für 14 Uhr, für die Lerngruppe Kim.
  assistant → raum_buchen({"raum": "O-108", "datum": "2026-11-05", "uhrzeit": "14:00", "name": "Kim"})
  tool      Fehler: O-108 ist am 2026-11-05 (donnerstag) um 14:00 bereits belegt (Tutorium). Freie Slots: 11:30, 15:45, 17:30.
  assistant O-108 am Freitag um 14 Uhr ist bereits belegt für ein Tutorium. Es sind die freien Slots 11:30, 15:45 und 17:30 verfügbar.
  Status fertig · gelesen von Pod campus-api-ff9d46cd8-7grkv

### Teil 1 · Aufgabe 1: Von Docker Compose zu Kubernetes

| Bisher in `compose.yaml` | Jetzt in Kubernetes | Veränderung |
|---|---|---|
| `ollama` | Deployment + Service `modell` | `llama-server` ersetzt Ollama und stellt die Modell-API bereit. |
| `modell-laden` | Job `modell-download` | Lädt einmalig die GGUF-Modelldatei herunter und ersetzt `ollama pull`. |
| `campus-mcp` | Deployment + Service `campus-mcp` | Der Werkzeugserver läuft dauerhaft und ist über einen internen Service erreichbar. |
| `app` | Deployment + Service `campus-api` | Aus dem einzeln gestarteten Kommandozeilenprogramm wird eine dauerhaft laufende HTTP-API. |
| Volume `ollama-modelle` | PVC `modelle` | Speichert die Modellgewichte dauerhaft, jetzt als GGUF-Datei. |
| Einstellungen aus `.env` / `environment` | ConfigMap `campus-config` | Enthält gemeinsame Einstellungen für App und MCP-Server. |
| API-Key aus `.env` (falls verwendet) | Secret `llm-key` | Der eigene Model Server verlangt jetzt einen API-Key; API und Model Server beziehen ihn getrennt von den normalen Einstellungen aus dem Secret. |
| Lokale Code-Einbindungen `./app:/app` und `./campus_mcp:/srv` | Entfallen | Der Code steckt jetzt in den gebauten Container-Images. |
| `depends_on` | Entfällt als Compose-Anweisung | Kubernetes gibt hier keine direkte Startreihenfolge vor; der Download muss abgeschlossen sein, und Probes prüfen die Bereitschaft der Dienste. |

### Teil 1 · Aufgabe 2: Requests und Limits des Model Servers

Wir verwenden Qwen2.5-3B-Instruct als GGUF-Datei in der Quantisierung Q4_K_M.
Die Datei im laufenden Pod ist **2.104.932.768 Bytes = 1,960 GiB** groß
(`stat -c %s /models/qwen2.5-3b-instruct-q4_k_m.gguf`). Die Dateigröße ist die
Ausgangsbasis für die Gewichte, aber noch nicht der gesamte RAM-Bedarf.

Laut [Modellkonfiguration von Qwen](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/config.json)
hat das Modell **36 Schichten**, **2 KV-Köpfe** und **16 Attention-Köpfe** bei
einer Hidden-Dimension von **2048**. Die Kopfdimension ist daher
`2048 / 16 = 128`. Für den KV-Cache zählen die 2 KV-Köpfe.
Der eingesetzte `llama-server` verwendet laut `--help` standardmäßig `f16`
für Keys und Values, also jeweils **2 Bytes pro Wert**. Die Q4-Quantisierung
der Gewichte bedeutet somit nicht, dass auch der KV-Cache 4 Bit verwendet.

Mit `--parallel 4 --ctx-size 16384` stehen insgesamt 16.384 Token zur Verfügung,
also 4.096 pro Slot. Das Startlog bestätigt `n_slots = 4, n_ctx_slot = 4096`.

```text
KV-Cache = 2 (Keys und Values) × Schichten × KV-Köpfe × Kopfdimension
           × Kontext-Token insgesamt × Bytes pro Wert
         = 2 × 36 × 2 × 128 × 16384 × 2
         = 603.979.776 Bytes
         = 576 MiB insgesamt (= 144 MiB pro Slot)
```

Die vier Slots sind in den 16.384 Token bereits enthalten und werden nicht
noch einmal mit vier multipliziert. Zusätzlich sind durch `--cache-ram 512`
bis zu **512 MiB für gespeicherte Prompt-Zustände** vorgesehen. Mit einer
anfänglichen Schätzung von etwa **1 GiB für Berechnungspuffer und sonstigen
Speicherbedarf** ergibt sich:

```text
1,960 GiB Gewichte + 0,5625 GiB KV-Cache + 0,5 GiB Prompt-Cache
+ ca. 1 GiB sonstiger Bedarf ≈ 4,02 GiB
```

Der **Request von 4 GiB** ist die beim Scheduling berücksichtigte
Speicheranforderung, keine Verbrauchsobergrenze. Das **Limit von 5 GiB** lässt
zusätzlichen Spielraum. Ob dieser ausreicht, wird anhand der Messung geprüft.
Der **CPU-Request von 2** berücksichtigt zwei CPU-Kerne beim Scheduling;
das **CPU-Limit von 4** passt zu `--threads 4` und lässt den Server bis zu vier
CPU-Kerne nutzen. Vier Slots bedeuten dabei nicht vier zusätzliche Kerne pro Slot.

#### Speicherverbrauch messen

Im aktivierten Übungsordner lesen wir die Werte mit folgenden Befehlen aus:

```bash
kubectl exec deployment/modell -- grep -E "^(anon|file) " /sys/fs/cgroup/memory.stat
kubectl exec deployment/modell -- cat /sys/fs/cgroup/memory.current
```

`anon` erfasst anonymen Speicher, unter anderem KV-Cache, Heap und
Berechnungspuffer. `file` erfasst dateibasierten Cache, insbesondere die
eingelesenen Modellgewichte. `memory.current` enthält zusätzlich weiteren
dem Container zugerechneten Speicher und ist deshalb etwas größer als
`anon + file`. Die Abfragen erfolgen nacheinander und können leicht abweichende
Zeitpunkte abbilden. Die Modell-Dateigröße darf nicht noch einmal zum
gemessenen Verbrauch addiert werden.

Für die Lastmessung verwenden wir eine echte erste Agentenanfrage mit
System-Prompt und Werkzeugbeschreibungen. In einem separaten Terminal läuft
`kubectl port-forward service/modell 18080:8080`; `LLM_API_KEY` ist als
Umgebungsvariable gesetzt.

```bash
kubectl exec deployment/campus-api -- python erste_anfrage.py "Was gibt es heute in der Mensa?" > anfrage.json
python3 messen/messen.py --url http://127.0.0.1:18080 \
  --modell qwen2.5-3b-q4 --anfrage anfrage.json \
  --max-tokens 64 --details --ohne-cache --kein-warmlauf -n 4 -r 2
```

Währenddessen werden die Speicherwerte ungefähr einmal pro Sekunde erfasst.
Der Lasttest umfasst vier parallele Anfragen in zwei Runden. Er prüft diesen
konkreten Anwendungsfall; volle 4.096 Token in jedem Slot und ein vollständig
gefüllter Prompt-Cache werden damit nicht garantiert erreicht.

### Teil 1 · Aufgabe 3

in Ausfall des Model Servers lässt sich durch einen Neustart der API-Pods nicht beheben. Eine solche Liveness-Prüfung würde unnötige Neustarts auslösen. Bei Readiness könnte derselbe Ausfall alle API-Replikas gleichzeitig aus dem Verkehr nehmen, obwohl beispielsweise das Lesen von Sitzungen weiterhin funktioniert. Fehler bei Modellanfragen werden stattdessen in der Anfragebehandlung mit HTTP 502 zurückgegeben.

## Teil 2

### Teil 2.1 · Aufgabe 1: Welche Prüfungen des Replika-Tests scheitern?

Der Test lief mit **zwei API-Replikas und einer MCP-Replika**, noch vor der
Valkey-Anbindung. Valkey war bereits gestartet, aber `REDIS_URL` war in der
ConfigMap noch auskommentiert. Deshalb verwendeten die Anwendungen weiterhin
ihren lokalen Zustand. Im hier dokumentierten Lauf aus Teil 2.1 bestanden
**4 von 8 Prüfungen** (Sitzung `replika-4997`).

| Prüfung | Beobachtung im Testlauf | Erklärung mit Speicherort des Zustands |
|---|---|---|
| Mindestens zwei API-Pods erreichbar | Bestanden: 17 Antworten von `campus-api-ff9d46cd8-k76xq`, 13 von `campus-api-ff9d46cd8-w87pj`. | Der Kubernetes-Service verteilt neue Verbindungen auf beide Pods. Dafür ist kein gemeinsamer Anwendungszustand erforderlich. |
| Buchungsfrage wartet auf Bestätigung | Bestanden: `wartet_auf_bestaetigung` auf Pod `k76xq`. | Dieser Pod speichert Verlauf und offene Aktion in seiner eigenen Datei `sitzungen/replika-4997.json`. Das funktioniert zunächst innerhalb einer Replika. |
| Sitzung auf jeder Replika lesbar | Fehlgeschlagen: viermal gefunden auf `k76xq`, sechsmal nicht gefunden auf `w87pj`. | Die JSON-Datei liegt im lokalen Container-Dateisystem von `k76xq`. `w87pj` hat ein eigenes Dateisystem und antwortet beim Lesen mit HTTP 404. Es gibt weder ein gemeinsames Sitzungs-PVC noch eine Speicherung in Valkey. |
| Genau eine von zwei gleichzeitigen Bestätigungen erfolgreich | Fehlgeschlagen trotz `[200, 409]`: Die 200 kam von `k76xq`; `w87pj` kannte die Sitzung gar nicht. | Ohne lokale Sitzungsdatei legt die API ein leeres Sitzungsobjekt mit Status `fertig` an und lehnt die Bestätigung ab. Außerdem ist die verteilte Sperre in `speicher.py` ohne `REDIS_URL` wirkungslos. Eine 409 wegen einer unbekannten Sitzung belegt daher keinen funktionierenden Schutz vor doppelter Ausführung. |
| Genau ein Werkzeugergebnis in jedem gelesenen Checkpoint | Fehlgeschlagen: `[1, None, 1, None, 1, None]` statt sechsmal `1`. | Auf dem ursprünglichen Pod liegt der aktualisierte Checkpoint mit einem Werkzeugergebnis; auf dem anderen Pod fehlt die Datei. `None` bedeutet nicht gefunden. |
| Buchung über `raum_frei` sichtbar | Bestanden: `6 von 6 Abfragen`. | Die erfolgreiche Bestätigung auf `k76xq` hat die Buchung im Python-Dict `buchungen` der einen MCP-Replika angelegt. Alle Abfragen erreichen diesen Prozess. Das belegt noch keine gemeinsame Speicherung für mehrere MCP-Replikas. |
| Wiederholtes `raum_buchen` mit denselben Argumenten erfolgreich | Fehlgeschlagen: Die Wiederholung meldete einen bereits belegten Slot. | Die Buchung liegt nach der Bestätigung bereits im lokalen Dict `buchungen`. Weitere Aufrufe liefern einen Fehler, auch wenn derselbe Name angegeben wurde. `raum_buchen` unterscheidet bisher nicht zwischen einer Wiederholung derselben Buchung und einer fremden Buchung; das Werkzeug ist noch nicht idempotent. |
| Buchung mit anderem Namen wird abgelehnt | Bestanden: Fehler wegen bereits belegtem Slot. | Die eine MCP-Replika findet die zuvor direkt angelegte Buchung in ihrem eigenen Dict und verhindert das Überschreiben durch einen anderen Namen. Das bestätigt nur die Prüfung innerhalb dieses Prozesses. |

Ausgabe aus Teil 2.1 (die beiden langen Buchungsantworten sind wie in der
Terminalausgabe abgeschnitten):

```text
✓ Pods hinter campus-api: {'campus-api-ff9d46cd8-w87pj': 13, 'campus-api-ff9d46cd8-k76xq': 17}
✓ Frage von Pod campus-api-ff9d46cd8-k76xq: Status wartet_auf_bestaetigung {'werkzeug': 'raum_buchen', 'argumente': '{"raum": "O-108", "datum": "2026-11-06", "uhrzeit": "08:00", "name": "Testgruppe 4997"}'}
✗ Sitzung lesen 10-mal: NICHT gefunden auf campus-api-ff9d46cd8-w87pj: 6, gefunden auf campus-api-ff9d46cd8-k76xq: 4
    Bestätigung [200] von Pod campus-api-ff9d46cd8-k76xq: Der Raum O-108 am 2026-11-06 (Freitag) um 08:00 Uhr wurde erfolgreich für die Testgruppe 4997 gebuch
    Bestätigung [409] von Pod campus-api-ff9d46cd8-w87pj: Die Sitzung wartet auf keine Bestätigung (Status fertig).
✗ Zwei gleichzeitige Bestätigungen: Statuscodes [200, 409] (erwartet [200, 409]), aber Pod campus-api-ff9d46cd8-w87pj kannte die Sitzung gar nicht
✗ Werkzeugergebnisse im Checkpoint, 6-mal gelesen: [1, None, 1, None, 1, None] (erwartet jedes Mal 1, None = nicht gefunden)
✓ Buchung in raum_frei sichtbar: 6 von 6 Abfragen
✗ raum_buchen zweimal mit denselben Argumenten: Fehler: O-108 ist am 2026-11-06 (freitag) um 08:00 bereits belegt (gebucht von Testgruppe
✓ raum_buchen mit anderem Namen: Fehler: O-108 ist am 2026-11-06 (freitag) um 08:00 bereits belegt (gebucht von Testgruppe

4 von 8 Prüfungen bestanden.
```

Die genaue Verteilung und damit einzelne Ergebnisse können bei einem neuen
Lauf anders ausfallen. Die Ursachen bleiben: Checkpoints in podlokalen
Dateien, keine aktive verteilte Sperre und Buchungen im Arbeitsspeicher eines
einzelnen MCP-Prozesses. Auch das Langzeit-Memory liegt noch als `memory.json`
lokal im API-Container; der Replika-Test prüft dieses jedoch nicht ausdrücklich.

### Teil 2.1 · Aufgabe 2: MCP-Sitzungen bei zwei Replikas

Wir haben den MCP-Server vorübergehend auf zwei Replikas skaliert und die
Werkzeugliste sechsmal aus einem API-Pod abgerufen. Alle sechs Aufrufe endeten
mit Exitcode 0; bei drei Aufrufen erschien trotzdem die Warnung:

```text
Session termination failed: 404
```

Die Server-Logs zeigten außerdem `404 Not Found` für `GET /mcp`, `POST /mcp`
und `DELETE /mcp`. Die Werkzeugliste kann also erfolgreich ausgegeben werden,
obwohl andere Anfragen derselben MCP-Sitzung fehlschlagen, beispielsweise beim
Beenden der Sitzung. Nach dem Experiment wurde der MCP-Server wieder auf
eine Replika skaliert.

Der `FastMCP`-Server vor der Umstellung verwendete zustandsbehaftetes Streamable HTTP.
Bei der Initialisierung erzeugt er eine Sitzungskennung, die der Client bei
weiteren Anfragen als Header `Mcp-Session-Id` mitsendet. Die zugehörige
Transportsitzung liegt **im Arbeitsspeicher genau des MCP-Prozesses, der sie
angelegt hat**. Sie wird nicht zwischen den Pods geteilt.

Der Kubernetes-Service verteilt neue TCP-Verbindungen auf die Replikas und
wertet `Mcp-Session-Id` nicht aus. Erreicht eine Folgeanfrage den anderen Pod,
kennt dieser die Sitzungskennung nicht und antwortet mit HTTP 404. Deshalb
tritt der Fehler abhängig von der Verteilung der Verbindungen auf.

Diese MCP-Transportsitzung ist vom Checkpoint einer Agenten-Unterhaltung und
vom Buchungs-Dict zu unterscheiden. Gemeinsame Buchungen in Valkey allein
beheben den MCP-Sitzungsfehler nicht. Für Teil 2.2 wird der Server deshalb mit
`FastMCP(..., stateless_http=True)` betrieben; Buchungen werden zusätzlich in
Valkey gespeichert. So benötigen Folgeanfragen keine podlokale
MCP-Transportsitzung mehr.

### Teil 2.2 · Umsetzung und Prüfung

- `app/sitzung.py` speichert und lädt Checkpoints als JSON unter
  `sitzung:<id>` in Valkey. Ohne `REDIS_URL` bleiben die lokalen JSON-Dateien erhalten.
- `app/memory.py` speichert und lädt die Faktenliste als JSON unter `memory`.
  Ohne `REDIS_URL` wird weiterhin `memory.json` verwendet.
- `campus_mcp/server.py` speichert Buchungen unter
  `buchung:<raum>:<datum>:<uhrzeit>`. `SET ... NX` vergibt einen freien Slot
  atomar. Wiederholungen mit demselben Namen bestätigen die Buchung;
  andere Namen und feste Lehrveranstaltungen werden abgelehnt.
- Der MCP-Server läuft mit `stateless_http=True`. `GET /health` prüft Valkey
  und liefert bei einem Verbindungsfehler HTTP 503. `POST /zuruecksetzen`
  löscht alle `buchung:*`-Schlüssel, aber keine Sitzungen oder Memory-Daten.

Für die Prüfung im Cluster wurde die Konfiguration aus Teil 2.3 aktiviert:
`REDIS_URL=redis://zustand:6379/0`, Images mit Tag `4.1`, jeweils zwei API-
und MCP-Replikas sowie HTTP-Probes auf `/health` beim MCP-Server.

**Validierung:** Fünf Integrationstests in `tests/test_zustand.py` bestehen
gegen eine separate, kurzlebige Valkey-Instanz. Sie prüfen Sitzungen und Memory,
20 konkurrierende Buchungsversuche, Idempotenz, ungültige Buchungen,
Health/Reset und den lokalen Fallback. Die Tests benötigen `TEST_REDIS_URL`
für eine eigene Testdatenbank, die dabei geleert wird.

### Teil 2.3 · Aufgabe 1: Vorher/Nachher und Änderungen je Prüfung

Vor der Umstellung bestanden **4/8 Prüfungen** (Ausgabe unter Teil 2.1).
Nach der Umstellung auf Valkey und zustandsloses MCP bestehen **8/8 Prüfungen**.
Die folgende Ausgabe stammt vom aktuellen Testjob mit Sitzung `replika-7354`:

```text
✓ Pods hinter campus-api: {'campus-api-6c8fb6b4c5-tzbcw': 18, 'campus-api-6c8fb6b4c5-krrdw': 12}
✓ Frage von Pod campus-api-6c8fb6b4c5-krrdw: Status wartet_auf_bestaetigung {'werkzeug': 'raum_buchen', 'argumente': '{"raum": "O-108", "datum": "2026-11-06", "uhrzeit": "09:45", "name": "Testgruppe 7354"}'}
✓ Sitzung lesen 10-mal: gefunden auf campus-api-6c8fb6b4c5-krrdw: 6, gefunden auf campus-api-6c8fb6b4c5-tzbcw: 4
    Bestätigung [409] von Pod campus-api-6c8fb6b4c5-krrdw: Die Sitzung wird gerade bearbeitet (Sperre). Später noch einmal versuchen.
    Bestätigung [200] von Pod campus-api-6c8fb6b4c5-krrdw: Der Raum O-108 am 2026-11-06 (Freitag) um 09:45 Uhr wurde erfolgreich für die Testgruppe 7354 gebuch
✓ Zwei gleichzeitige Bestätigungen: Statuscodes [200, 409] (erwartet [200, 409])
✓ Werkzeugergebnisse im Checkpoint, 6-mal gelesen: [1, 1, 1, 1, 1, 1] (erwartet jedes Mal 1, None = nicht gefunden)
✓ Buchung in raum_frei sichtbar: 6 von 6 Abfragen
✓ raum_buchen zweimal mit denselben Argumenten: O-108 am 2026-11-06 (freitag) um 09:45 erfolgreich für Testgruppe 7354 gebucht.
✓ raum_buchen mit anderem Namen: Fehler: O-108 ist am 2026-11-06 (freitag) um 09:45 bereits belegt (gebucht von Testgruppe

8 von 8 Prüfungen bestanden.
```

| Prüfung | Vorher → nachher | Welche Änderung erklärt das Ergebnis? |
|---|---|---|
| Zwei API-Pods erreichbar | Bestanden → bestanden | Beide API-Replikas laufen hinter demselben Service; diese Prüfung war bereits vor Valkey grün. |
| Buchungsfrage wartet auf Bestätigung | Bestanden → bestanden | Der Orchestrator hält weiterhin vor dem schreibenden Werkzeug an. Die offene Aktion wird jetzt im gemeinsamen Checkpoint gespeichert. |
| Jede Replika findet die Sitzung | Fehlgeschlagen → bestanden | `sitzung.laden()` und `speichern()` verwenden `sitzung:<id>` in Valkey statt podlokaler Dateien. Beide Pods lesen denselben Verlauf und Status. |
| Zwei gleichzeitige Bestätigungen | Fehlgeschlagen → bestanden | Die aktivierte Valkey-Sperre serialisiert Aktionen auf derselben Sitzung. Die zweite Anfrage erhält wegen der belegten Sperre HTTP 409; sie scheitert nicht mehr an einer unbekannten Sitzung. Im aktuellen Lauf erreichten beide Bestätigungen denselben Pod, die Sperre gilt aber ebenso zwischen verschiedenen Pods. |
| Genau ein Werkzeugergebnis im Checkpoint | Fehlgeschlagen → bestanden | Gemeinsamer Checkpoint und Sperre verhindern die gleichzeitige Verarbeitung derselben offenen Aktion. Nach der Bestätigung lesen beide Pods genau ein gespeichertes Werkzeugergebnis. |
| Buchung überall sichtbar | Bestanden → bestanden | Zuvor sah nur die eine MCP-Replika ihr lokales Dict. Jetzt lesen beide MCP-Replikas denselben `buchung:<raum>:<datum>:<uhrzeit>`-Schlüssel in Valkey; `stateless_http=True` verhindert zusätzlich podgebundene MCP-Sitzungsfehler. |
| Gleiche Buchung wiederholen | Fehlgeschlagen → bestanden | `raum_buchen` bestätigt eine vorhandene Buchung desselben Namens als Erfolg. `SET ... NX` verhindert, dass die Wiederholung den Slot erneut anlegt oder überschreibt. |
| Anderer Name wird abgelehnt | Bestanden → bestanden | Feste Belegungen werden weiterhin geprüft. Für neue Buchungen entscheidet Valkeys atomisches `SET ... NX`; ein bereits vorhandener anderer Besitzer wird nicht überschrieben. |

### Teil 2.3 · Aufgabe 2: Sperre pro Sitzung und Ablauf nach 180 Sekunden

`SET sperre:<id> <zufallstoken> NX EX 180` setzt eine Sperre atomar nur dann,
wenn für diese Sitzung noch keine existiert (`NX`). Sie gilt für alle API-Pods.
Die API hält sie beim Laden, Verarbeiten und Speichern der Sitzung. Eine
gleichzeitige zweite Aktion erhält HTTP 409 und kann später erneut versuchen.

Ohne Sperre könnten bei einem Doppelklick oder Retry beide Replikas denselben
Checkpoint mit Status `wartet_auf_bestaetigung` laden. Beide würden die offene
Aktion ausführen und danach ihre Version des Checkpoints speichern. Dadurch
könnten Nebenwirkungen doppelt ausgelöst und Änderungen gegenseitig
überschrieben werden. Die Idempotenz der Raumbuchung verhindert zwar eine
zweite Buchung desselben Slots, ersetzt aber keine Synchronisation des
gesamten Agentenverlaufs und anderer Werkzeuge.

Im Normalfall wird die Sperre im `finally`-Block freigegeben. Stirbt ein Pod,
wird dieser Block möglicherweise nicht ausgeführt. `EX 180` lässt die Sperre
deshalb nach 180 Sekunden automatisch verfallen, damit die Sitzung nicht
dauerhaft blockiert bleibt. Ein Lua-Skript löscht sie nur, wenn der gespeicherte
Zufallstoken noch zur eigenen Sperre gehört. So löscht ein verspäteter Prozess
keine inzwischen neu erworbene Sperre. Die aktuelle Sperre wird nicht verlängert:
Dauert eine Aktion länger als 180 Sekunden, kann trotz noch laufender Arbeit
eine andere Anfrage die Sperre erwerben. Für längere Aktionen wäre eine
kontrollierte Verlängerung erforderlich.

### Teil 2.3 · Aufgabe 3: Idempotenz über Name/Slot und `tool_call_id`

Die Regel „derselbe Name, derselbe Raum, dasselbe Datum und derselbe Slot“ ist
für Wiederholungen brauchbar: Geht beispielsweise die Antwort nach einer
erfolgreichen Buchung verloren, bestätigt ein erneuter Aufruf den vorhandenen
Eintrag als Erfolg. Der gewünschte Zustand besteht bereits; eine weitere
Buchung wird nicht erzeugt. Ein anderer Name erhält weiterhin einen Fehler.

Die Grenze ist, dass ein Name keine eindeutige Kennung eines Auftrags ist.
Zwei verschiedene Personen oder Aufträge können denselben Namen und Slot
verwenden. Der Server kann einen Retry nicht sicher von einem unabhängigen
Auftrag unterscheiden. Auch andere schreibende Werkzeuge lassen sich nicht
unbedingt über einen natürlichen Schlüssel wie einen Raum-Slot absichern.

Ein expliziter Idempotenzschlüssel aus der im Checkpoint gespeicherten
`tool_call_id` würde den konkreten Werkzeugauftrag identifizieren. Der
Orchestrator müsste ihn bei jedem Ausführungsversuch desselben Auftrags an
den Server weitergeben. Dieser speichert Schlüssel, Argumente und Ergebnis
gemeinsam mit der Buchung dauerhaft. Eine Wiederholung mit gleicher Kennung
liefert das gespeicherte Ergebnis zurück; dieselbe Kennung mit anderen
Argumenten wird abgelehnt. Ein neuer Auftrag erhält eine neue Kennung.
Die Kennung sollte bei Bedarf um Sitzung und Werkzeug ergänzt werden, um
Kollisionen zwischen unabhängigen Gesprächen zu vermeiden.

Entscheidend ist, dass Buchung und gespeichertes Ergebnis atomar zusammen
geschrieben werden, etwa per Valkey-Lua-Skript oder Transaktion. Sonst könnte
ein Absturz zwischen Nebenwirkung und Ergebnisablage erneut eine doppelte
Ausführung ermöglichen. Die derzeitige Implementierung verwendet die
Name/Slot-Regel; eine solche `tool_call_id`-basierte Speicherung ist hier die
beschriebene Erweiterung.

### Teil 2.3 · Aufgabe 4: Gemeinsames PVC mit `ReadWriteOnce`

Unser kind-Cluster hat einen Node. Beide API-Pods laufen auf diesem Node und
könnten deshalb dasselbe PVC für `sitzungen/` einhängen. `ReadWriteOnce` (RWO)
bedeutet Schreibzugriff von einem Node; mehrere Pods auf diesem Node dürfen
das Volume gemeinsam verwenden. RWO bedeutet also nicht „nur ein Pod“.
Siehe [Kubernetes-Dokumentation zu Volume-Zugriffsmodi](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes).

In einem Cluster mit mehreren Nodes könnten die Replikas auf unterschiedlichen
Nodes laufen. Ein RWO-Volume lässt sich dann nicht gleichzeitig von beiden
Nodes schreibend einhängen; je nach Speicheranbieter entstehen beispielsweise
Multi-Attach-Fehler. Bei nodegebundenem lokalem Speicher sind die Daten außerdem
nicht auf einem anderen Node verfügbar. Würden alle Replikas weiterhin auf
denselben Node gezwungen, wäre RWO auch in einem solchen Cluster möglich,
allerdings ohne Verteilung dieser Replikas über mehrere Nodes.

Für ein gemeinsames Dateisystem über mehrere Nodes wäre ein Speicher mit
`ReadWriteMany` nötig. Auch dann lösen gemeinsame Dateien allein keine
gleichzeitigen Schreibzugriffe: Sperren und sichere Checkpoint-Aktualisierungen
bleiben erforderlich. Mit Valkey greifen die API-Pods stattdessen über das
Netzwerk auf gemeinsame Schlüssel und atomare Operationen zu.

## Teil 3

### Teil 3.1 · Aufgabe 1: API- und Valkey-Pods löschen

| Versuch | Beobachtung | Erklärung und Nutzersicht |
|---|---|---|
| Beide API-Pods löschen | Neue Pods nach ca. 12 s bereit; Checkpoint unverändert; Bestätigung danach HTTP 200, Status `fertig`. | Sitzungen liegen in Valkey. Während beide API-Pods fehlen, gibt es eine kurze Unterbrechung; danach kann die Buchung bestätigt werden. |
| Valkey-Pod löschen | Sitzungen und bestehende Buchung unverändert; Bestätigung danach HTTP 200. `/bereit` kurz HTTP 503, `/health` weiter HTTP 200. | Valkey lädt die AOF-Datei vom erhaltenen PVC `zustand-daten`. Zustandsabhängige Aktionen fallen kurz aus, der API-Prozess lebt weiter. |

`kubectl get pods` zeigte jeweils neue Pod-Namen. Das Valkey-Startlog
bestätigte `DB loaded from append only file`. Der Schlüssel `memory` war
vorher nicht vorhanden.

### Teil 3.1 · Aufgabe 2: Bearbeitenden API-Pod hart löschen

| Zeitpunkt | Gemessene Reaktion |
|---|---|
| Pod hart gelöscht | Client-Verbindung abgebrochen: `RemoteDisconnected: Remote end closed connection without response`. |
| Checkpoint danach | Status `laeuft`; Frage, ein Modellaufruf und Mensa-Werkzeugergebnis vorhanden, abschließende Antwort fehlt. |
| Sofort neue Frage oder `--fortsetzen` | HTTP 409: `Die Sitzung wird gerade bearbeitet (Sperre).` Sperren-TTL noch 171 s. |
| 185 s nach dem Löschen | TTL `-2` (Schlüssel abgelaufen); `--fortsetzen` auf einer anderen Replika erfolgreich: HTTP 200, `fertig` nach 9,66 s. |

Der harte Abbruch verhindert die Freigabe im `finally`-Block. Die Sperre
bleibt deshalb bis zum Ablauf ihrer 180 s bestehen, gerechnet ab dem
Anfragestart. Danach kann eine andere Replika den letzten Checkpoint laden
und fortsetzen. Das gespeicherte Werkzeugergebnis wurde wiederverwendet;
nur die unterbrochene Modellberechnung musste wiederholt werden. Kubernetes
startet einen Ersatz-Pod, übernimmt aber nicht automatisch die offene Anfrage.

Die andere API-Replika blieb erreichbar. Der Beobachter sah durchgehend
HTTP 200 und nach 18,2 s erstmals den Ersatz-Pod. Kubernetes meldete
`Killing`, `SuccessfulCreate` und `Started`. Für die betroffene Person
bedeutet das: Verbindungsabbruch, vorübergehend gesperrte Sitzung und danach
gezieltes Fortsetzen mit `--fortsetzen`.

### Teil 3.1 · Beobachterprotokoll

Die `/health`-Abfrage lief alle 0,5 s; die Beobachtungsfenster überlappten teilweise.

| Beobachtungsfenster | Dauer | HTTP 200 | Verbindungsfehler |
|---|---:|---:|---:|
| Beide API-Pods ersetzen | 180 s | 335 | 15 |
| Valkey-Pod ersetzen | 180 s | 358 | 0 |
| Harter API-Ausfall und Wiederaufnahme | 300 s | 597 | 0 |

Die 15 Fehler traten auf, als beide API-Pods fehlten. Erfolgreiche
Health-Checks garantieren weder einen erreichbaren Zustandsspeicher noch
den Erfolg einer bereits laufenden Anfrage. Abschließend waren API/MCP
jeweils **2/2**, Modell/Valkey **1/1 bereit**.

### Teil 3.2 · Aufgabe 1: Start mit 1 GiB

 `kubectl get pods -l app=modell -w` zeigte den neuen Pod und seine Neustarts. `kubectl describe pod` bestätigte
bereits nach etwa neun Sekunden:

```text
Last State: Terminated
Reason:     OOMKilled
Exit Code:  137
```

Der alte Modell-Pod blieb `1/1 Running`, weil der neue seine Startup-Probe
nicht bestand. Beim RollingUpdate darf bei einer Replika kein verfügbarer
Pod entfallen (`maxUnavailable: 25%` wird auf 0 abgerundet). Eine echte
Agentenanfrage wurde deshalb weiterhin erfolgreich beantwortet: HTTP 200
nach 22,78 s. Der Rollout steckte fest.

### Teil 3.2 · Aufgabe 2: 2304 MiB unter Last

Der Speicher wurde während der Last ungefähr alle 1–2 Sekunden aus
`memory.stat` und `memory.current` erfasst:

| Messpunkt | `anon` | `file` | `memory.current` |
|---|---:|---:|---:|
| Nach dem Start | 1898,72 MiB | 396,20 MiB | 2303,52 MiB |
| Höchster gemessener `anon`-Wert vor OOM | 2211,53 MiB | 82,68 MiB | 2303,77 MiB |

Zuerst lief `messen.py --anfrage anfrage.json -n 4 --ohne-cache -r 2`.
Sieben der acht Messanfragen gelangen, eine endete mit Timeout; die Runden
dauerten rund 258 bzw. 217 s. Beim anschließenden Lauf mit
`-n 8 -r 1 --max-tokens 256` kam es **bereits im Warmlauf** zu
`OOMKilled` (Exitcode 137), nach insgesamt rund neun Minuten Pod-Laufzeit.
Die eigentliche Phase mit acht parallelen Anfragen wurde dadurch nicht erreicht.

Der Messclient meldete `RemoteDisconnected`, der Modellcontainer startete
neu. Eine während des Ausfalls gestellte Agentenfrage lieferte HTTP 502:
`APIConnectionError: Connection error.`

### Teil 3.2 · Aufgabe 3: Erklärung und Wiederherstellung

Eingelesene Seiten zählen zum dateibasierten Speicher. Zusätzlich brauchen KV-/Prompt-Cache und Rechenpuffer anonymen Speicher. Schon nach dem erfolgreichen Start waren dafür rund
1,85 GiB belegt.

Mit `2304Mi` konnte der Kernel zunächst Dateicache freigeben. Unter Last
wuchs `anon`, während `file` auf rund 83 MiB schrumpfte. Als weitere Speicheranforderungen nicht mehr durch Freigeben gedeckt werden konnten, griff der OOM-Killer ein.
Das erklärt den späteren Ausfall statt eines sofortigen Startfehlers.

Anschließend wurden die ursprünglichen Werte **Request `4Gi`, Limit `5Gi`**
wiederhergestellt und der Rollout abgeschlossen. API und MCP sind jeweils
**2/2**, Modell und Valkey **1/1 bereit**.

### Teil 3.3 · Neues Image während einer Anfrage ausrollen

| Zeit ab Beobachterstart | Beobachtung |
|---|---|
| Anfang | Die alten Pods antworteten mit Version `1.0`. |
| 12,7 s | Ein Health-Aufruf scheiterte mit `Connection refused`. |
| 13,7–23,2 s | Antworten wechselten zwischen `1.0` und `1.1`. |
| 18,3 s | Die laufende Frage wurde von einem alten Pod mit Version `1.0`, HTTP 200 und Status `fertig` beantwortet. |
| 24,2 s | Ein weiterer Health-Aufruf scheiterte mit `Connection refused`. |
| Ab 24,7 s | Nur noch erfolgreiche Antworten mit Version `1.1`. Beide neuen Pods wurden vom Beobachter gesehen. |

Die offene Anfrage überstand den Rollout. Es gab dennoch zwei kurze Fehler
bei neuen Health-Verbindungen während des Pod-Wechsels.
Insgesamt wurden **356 erfolgreiche Health-Abfragen und 2 Verbindungsfehler**
in 180 Sekunden gemessen.

| Einstellung in `60-campus-api.yaml` | Beitrag zum Verhalten |
|---|---|
| Readiness-Probe auf `/bereit` | Neue Pods werden erst für den Service bereit, wenn die API antwortet und Valkey erreichbar ist. |
| `maxSurge: 1` | Ein zusätzlicher Pod kann starten, bevor ein alter entfernt wird. |
| `maxUnavailable: 0` | Der Rollout plant kein Absenken unter die zwei verfügbaren Replikas; alte Pods werden erst bei bereitem Ersatz entfernt. |
| `terminationGracePeriodSeconds: 120` | Der alte Prozess erhält Zeit zum geordneten Beenden. Uvicorn konnte die laufende Anfrage innerhalb dieser Frist abschließen. |

Diese Einstellungen sichern Verfügbarkeit und laufende Anfragen ab,
verhindern aber nicht jeden kurzen Übergangsfehler beim Wechsel der
Service-Endpunkte.
