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

### Teil 2.1 · Aufgabe 1: Fehlgeschlagene Prüfungen

 **4/8 Prüfungen bestanden.** Vier scheiterten wegen lokalem Zustand:

- **Sitzung lesen:** Nur der erzeugende Pod besitzt `sitzungen/<id>.json`;
  der andere liefert HTTP 404.
- **Gleichzeitig bestätigen:** Zwar kamen `[200, 409]` zurück, aber der
  ablehnende Pod kannte die Sitzung nicht. Das belegt keine funktionierende Sperre.
- **Checkpoint lesen:** Werkzeugergebnisse waren nur auf dem ursprünglichen
  Pod vorhanden (`[1, None, 1, None, 1, None]`).
- **Buchung wiederholen:** Das lokale MCP-Dict enthält den belegten Slot;
  derselbe Name wird trotzdem als Fehler behandelt. Idempotenz fehlt.

Die Buchung war bei allen sechs Abfragen sichtbar, weil nur eine MCP-Replika
lief. Auch `memory.json` lag noch lokal.

### Teil 2.1 · Aufgabe 2: MCP-Sitzungen bei zwei Replikas

Bei drei von sechs Werkzeuglisten-Aufrufen erschien `Session termination
failed: 404`, obwohl alle mit Exitcode 0 endeten. Die Server-Logs zeigten
auch `404 Not Found` für Folgeanfragen auf `/mcp`.

Die zu `Mcp-Session-Id` gehörende Transportsitzung liegt im Arbeitsspeicher
des erzeugenden MCP-Prozesses. Eine neue Verbindung kann beim anderen Pod
landen, der diese Kennung nicht kennt. Das ist unabhängig vom Speicherort
der Buchungen. `stateless_http=True` beseitigt die podgebundene
Transportsitzung; Valkey macht zusätzlich die Buchungen gemeinsam verfügbar.

### Teil 2.3 · Aufgabe 1: Testvergleich und Änderungen

**4/8 → 8/8 Prüfungen bestanden.**

| Prüfung | Vorher | Nachher | Änderung bzw. Erklärung |
|---|---|---|---|
| Zwei API-Pods erreichbar | ✓ 13/17 Antworten | ✓ 18/12 Antworten | Service verteilt Verbindungen; bereits vorher erfolgreich. |
| Frage wartet auf Bestätigung | ✓ | ✓ | Orchestrator stoppt vor der Buchung; offene Aktion jetzt gemeinsam gespeichert. |
| Sitzung zehnmal lesen | ✗ 4 gefunden, 6 nicht gefunden | ✓ 10 gefunden | Beide Pods lesen denselben Valkey-Checkpoint. |
| Zwei gleichzeitige Bestätigungen | ✗ `[200, 409]`, zweiter Pod kannte Sitzung nicht | ✓ `[200, 409]`, Ablehnung wegen Sperre | Gemeinsamer Zustand und Valkey-Sperre statt zufälliger Ablehnung. |
| Werkzeugergebnis im Checkpoint | ✗ `[1, None, 1, None, 1, None]` | ✓ `[1, 1, 1, 1, 1, 1]` | Sperre schützt die Verarbeitung; beide Pods lesen dasselbe Ergebnis. |
| Buchung sichtbar | ✓ 6/6, eine MCP-Replika | ✓ 6/6, zwei MCP-Replikas | Buchungen jetzt in Valkey statt im lokalen Dict; MCP zustandslos. |
| Gleiche Buchung wiederholen | ✗ bereits belegt | ✓ erneut bestätigt | Idempotenz für gleichen Namen und Slot. |
| Anderen Namen ablehnen | ✓ | ✓ | Belegte Slots werden weiterhin nicht überschrieben; Vergabe jetzt atomar per `SET NX`. |

### Teil 2.3 · Aufgabe 2: Sperre und Ablauf nach 180 Sekunden

`SET sperre:<id> <token> NX EX 180` sperrt eine Sitzung atomar über alle
API-Pods. Ohne Sperre könnten zwei gleichzeitige Bestätigungen denselben
Checkpoint laden, die Aktion doppelt ausführen und Änderungen überschreiben.
Die zweite Anfrage erhält stattdessen HTTP 409.

Normalerweise gibt `finally` die Sperre frei; nach einem Pod-Absturz läuft
sie spätestens nach 180 s ab.

### Teil 2.3 · Aufgabe 3: Idempotenz und `tool_call_id`

Derselbe Name für denselben Raum, Tag und Slot bestätigt eine bestehende
Buchung erneut. Namen sind aber keine eindeutigen Auftragskennungen; unabhängige Aufträge können dieselben Angaben haben.

Eine bei Retries unveränderte `tool_call_id` würde den Auftrag identifizieren.
Sitzung und Werkzeug können die Kennung ergänzen, um Kollisionen zu vermeiden.

### Teil 2.3 · Aufgabe 4: Gemeinsames PVC mit `ReadWriteOnce`

Unser kind-Cluster hat einen Node: Beide API-Pods könnten dasselbe RWO-PVC
verwenden. `ReadWriteOnce` erlaubt Schreibzugriff von **einem Node**, auch
durch mehrere Pods darauf. Auf verschiedenen Nodes funktioniert das nicht
gleichzeitig; lokaler Speicher ist zudem nodegebunden.

Für ein gemeinsames Dateisystem über mehrere Nodes wäre `ReadWriteMany`
nötig. Auch dann bleiben Sperren für gleichzeitige Dateizugriffe erforderlich.
Valkey bietet stattdessen gemeinsamen Netzwerkzugriff und atomare Operationen.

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

## Teil 4 · Den eigenen Model Server messen

### Teil 4.1 · Messergebnisse

Wir haben auf einem **MacBook Pro mit Apple M3 und 8 GB RAM im Akkubetrieb** gemessen.
Neben Docker Desktop mit dem kind-Cluster und dem Terminal liefen NoMachine, OpenVPN, WhatsApp und Google Chrome.

Der Model Server verwendete Qwen2.5-3B-Instruct (Q4_K_M) mit vier CPU-Threads und vier Slots.
„Kurz“ bezeichnet die Standardfrage des Messskripts, „Agent“ die Mensa-Anfrage aus
`anfrage.json` mit System-Prompt, Memory und zehn Werkzeugbeschreibungen.
Pro Runde liefen eine oder vier Anfragen gleichzeitig. Die Temperatur betrug 0.
Den Warmlauf haben wir jeweils verworfen.

| Kennzahl | Kurz · 1 | Kurz · 4 parallel | Agent · 1 | Agent · 1 ohne Cache | Agent · 4 parallel |
|---|---:|---:|---:|---:|---:|
| Runden | 3 | 3 | 3 | 2 | 3 |
| Anfragen gesamt | 3 | 12 | 3 | 2 | 12 |
| TTFT p50 / p90 (s) | 0,586 / 0,692 | 1,748 / 2,379 | 1,082 / 1,197 | 19,756 / 20,101 | 3,542 / 59,177 |
| TPOT p50 / p90 (ms/Token) | 37,4 / 63,7 | 59,6 / 68,7 | 42,2 / 47,8 | 23,7 / 24,4 | 53,4 / 54,7 |
| **Gesamtdurchsatz (Token/s)** | **19,0** | **52,9** | **12,7** | **1,6** | **5,5** |
| Prompt-Token je Anfrage | 67 | 67–68 | 1708 | 1708 | 1708–1709 |
| Davon aus dem Cache | 32 | 0–32 | 1692 | 0 | 3–1692 |
| Prefill p50 (s) | 0,518 | 1,643 | 0,433 | 19,022 | 1,561 |

Bei den Prompt- und Cache-Token geben wir jeweils Minimum und Maximum pro Anfrage an.
Der Gesamtdurchsatz zählt die erzeugten Output-Token aller Anfragen pro Sekunde.

<details>
<summary>Messbefehle und Originalausgaben aller fünf Messungen</summary>

```text
python messen/messen.py
Server: http://localhost:8080   Modell: (nicht angegeben)
1 parallel x 3 Runden, max_tokens 128, Temperatur 0.0
Warmlauf (nicht gezählt): TTFT 5.911 s, 128 Token in 17.50 s
  Runde 1: 1 Anfrage(n), 128 Token in 5.26 s
  Runde 2: 1 Anfrage(n), 128 Token in 5.33 s
  Runde 3: 1 Anfrage(n), 128 Token in 9.64 s

Kennzahl                   p50       p90    Mittel       Max
TTFT [s]                 0.586     0.692     0.626     0.719
TPOT [ms/Token]           37.4      63.7      48.2      70.3
Gesamtzeit [s]            5.33      8.78      6.74      9.64
Output-Token               128       128       128       128
Token/s je Anfrage        24.0      24.3      20.5      24.3

Anfragen: 3   Output-Token: 384   Messzeit: 20.23 s
Gesamtdurchsatz: 19.0 Token/s
Token gezählt über: usage vom Server
Prompt-Token je Anfrage: 67 bis 67, davon aus dem Cache: 32 bis 32
Prefill auf dem Server (timings.prompt_ms) p50: 0.518 s


python messen/messen.py -n 4
Server: http://localhost:8080   Modell: (nicht angegeben)
4 parallel x 3 Runden, max_tokens 128, Temperatur 0.0
Warmlauf (nicht gezählt): TTFT 1.229 s, 128 Token in 6.28 s
  Runde 1: 4 Anfrage(n), 512 Token in 9.34 s
  Runde 2: 4 Anfrage(n), 512 Token in 10.40 s
  Runde 3: 4 Anfrage(n), 512 Token in 9.32 s

Kennzahl                   p50       p90    Mittel       Max
TTFT [s]                 1.748     2.379     1.935     2.380
TPOT [ms/Token]           59.6      68.7      61.0      68.7
Gesamtzeit [s]            9.34     10.40      9.69     10.40
Output-Token               128       128       128       128
Token/s je Anfrage        13.7      13.7      13.2      13.7

Anfragen: 12   Output-Token: 1536   Messzeit: 29.06 s
Gesamtdurchsatz: 52.9 Token/s
Token gezählt über: usage vom Server
Prompt-Token je Anfrage: 67 bis 68, davon aus dem Cache: 0 bis 32
Prefill auf dem Server (timings.prompt_ms) p50: 1.643 s

python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details
Server: http://localhost:8080   Modell: (nicht angegeben)
1 parallel x 3 Runden, max_tokens 64, Temperatur 0.0, Anfrage aus anfrage.json
Warmlauf (nicht gezählt): TTFT 23.051 s, 33 Token in 24.03 s
  Runde 1: 1 Anfrage(n), 33 Token in 2.71 s
  Runde 2: 1 Anfrage(n), 33 Token in 2.37 s
  Runde 3: 1 Anfrage(n), 33 Token in 2.69 s

Runde   TTFT s  TPOT ms  Gesamt s  Token  Token/s  Prompt  Cache
    1    0.961     49.3      2.71     33     12.2    1708   1692
    2    1.082     35.5      2.37     33     14.0    1708   1692
    3    1.225     42.2      2.69     33     12.3    1708   1692

Kennzahl                   p50       p90    Mittel       Max
TTFT [s]                 1.082     1.197     1.089     1.225
TPOT [ms/Token]           42.2      47.8      42.3      49.3
Gesamtzeit [s]            2.69      2.71      2.59      2.71
Output-Token                33        33        33        33
Token/s je Anfrage        12.3      13.6      12.8      14.0

Anfragen: 3   Output-Token: 99   Messzeit: 7.77 s
Gesamtdurchsatz: 12.7 Token/s
Token gezählt über: usage vom Server
Prompt-Token je Anfrage: 1708 bis 1708, davon aus dem Cache: 1692 bis 1692
Prefill auf dem Server (timings.prompt_ms) p50: 0.433 s


python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details --ohne-cache -r 2
Server: http://localhost:8080   Modell: (nicht angegeben)
1 parallel x 2 Runden, max_tokens 64, Temperatur 0.0, Anfrage aus anfrage.json, ohne Prompt-Cache
Warmlauf (nicht gezählt): TTFT 20.828 s, 33 Token in 21.65 s
  Runde 1: 1 Anfrage(n), 33 Token in 21.01 s
  Runde 2: 1 Anfrage(n), 33 Token in 20.19 s

Runde   TTFT s  TPOT ms  Gesamt s  Token  Token/s  Prompt  Cache
    1   20.187     22.9     21.01     33      1.6    1708      0
    2   19.325     24.6     20.19     33      1.6    1708      0

Kennzahl                   p50       p90    Mittel       Max
TTFT [s]                19.756    20.101    19.756    20.187
TPOT [ms/Token]           23.7      24.4      23.7      24.6
Gesamtzeit [s]           20.60     20.93     20.60     21.01
Output-Token                33        33        33        33
Token/s je Anfrage         1.6       1.6       1.6       1.6

Anfragen: 2   Output-Token: 66   Messzeit: 41.20 s
Gesamtdurchsatz: 1.6 Token/s
Token gezählt über: usage vom Server
Prompt-Token je Anfrage: 1708 bis 1708, davon aus dem Cache: 0 bis 0
Prefill auf dem Server (timings.prompt_ms) p50: 19.022 s


python messen/messen.py --anfrage anfrage.json --max-tokens 64 --details -n 4
Server: http://localhost:8080   Modell: (nicht angegeben)
4 parallel x 3 Runden, max_tokens 64, Temperatur 0.0, Anfrage aus anfrage.json
Warmlauf (nicht gezählt): TTFT 2.425 s, 33 Token in 3.52 s
  Runde 1: 4 Anfrage(n), 132 Token in 61.13 s
  Runde 2: 4 Anfrage(n), 132 Token in 5.09 s
  Runde 3: 4 Anfrage(n), 132 Token in 5.27 s

Runde   TTFT s  TPOT ms  Gesamt s  Token  Token/s  Prompt  Cache
    1   59.282     54.5     61.13     33      0.5    1708      3
    1   59.102     54.7     61.02     33      0.5    1708   1692
    1   59.185     54.8     61.09     33      0.5    1708      3
    1   59.103     54.7     61.03     33      0.5    1708      3
    2    3.212     53.4      5.09     33      6.5    1708   1692
    2    3.212     53.4      5.09     33      6.5    1708   1692
    2    3.211     53.4      5.09     33      6.5    1708   1692
    2    3.212     53.4      5.09     33      6.5    1708   1692
    3    3.542     48.5      5.26     33      6.3    1709   1692
    3    3.542     48.5      5.26     33      6.3    1709   1692
    3    3.541     48.5      5.26     33      6.3    1709   1692
    3    3.542     48.5      5.27     33      6.3    1709   1692

Kennzahl                   p50       p90    Mittel       Max
TTFT [s]                 3.542    59.177    21.974    59.282
TPOT [ms/Token]           53.4      54.7      52.2      54.8
Gesamtzeit [s]            5.26     61.08     23.81     61.13
Output-Token                33        33        33        33
Token/s je Anfrage         6.3       6.5       4.4       6.5

Anfragen: 12   Output-Token: 396   Messzeit: 71.49 s
Gesamtdurchsatz: 5.5 Token/s
Token gezählt über: usage vom Server
Prompt-Token je Anfrage: 1708 bis 1709, davon aus dem Cache: 3 bis 1692
Prefill auf dem Server (timings.prompt_ms) p50: 1.561 s
```

</details>


### Teil 4.2

Kurze Frage: Durch die parallele Verarbeitung steigen TTFT und TPOT, da sich vier Anfragen die verfügbaren CPU-Ressourcen teilen. Gleichzeitig steigt der Gesamtdurchsatz durch Continuous Batching um etwa 178 %.

Echte Anfrage: Auch hier steigen TTFT und TPOT. Allerdings sinkt der Gesamtdurchsatz um etwa 57 %, da der deutlich längere Prompt mit rund 1708 Token einen hohen Rechenaufwand beim Prefill verursacht. Besonders die erste Runde mit teilweise ungefülltem Prompt-Cache verlängert die gesamte Messzeit erheblich.

In der ersten Runde konnte nur einer der vier Slots den bereits gespeicherten Prompt-Anfang vollständig wiederverwenden. Die anderen drei mussten fast alle 1708 Prompt-Token im rechenintensiven Prefill neu verarbeiten. Ab der zweiten Runde konnten alle vier Slots jeweils 1692 Token aus dem Prompt-Cache übernehmen. Dadurch reduzierte sich der Rechenaufwand erheblich.

### Teil 4.3 – Prefill und Prompt-Cache

| Kennzahl                  | Mit Cache      | Ohne Cache   |
| ------------------------- | -------------- | ------------ |
| Prompt-Token              | 1708           | 1708         |
| Davon aus dem Cache       | 1692           | 0            |
| Prefill-Dauer (p50)       | 0,433 s        | 19,022 s     |
| Effektive Geschwindigkeit | 3944,6 Token/s | 89,8 Token/s |

Die Prefill-Geschwindigkeit ergibt sich aus Prompt-Token geteilt durch Prefill-Dauer.



Durch den Prompt-Cache ist der Prefill etwa **44-mal schneller**. Bei mehreren Modellaufrufen kann der Agent den bereits berechneten Prompt-Anfang wiederverwenden und spart dadurch Rechenzeit.



Ändert sich der System-Prompt durch neues Memory, müssen alle Token ab der ersten Abweichung neu berechnet werden. Dadurch steigen Prefill-Dauer und TTFT.

## Teil 5.4 Reflexion

### 5.4.1

Checkpoints, Memory und Buchungen liegen zentral in Valkey und bleiben beim Ausfall eines API- oder MCP-Pods erhalten. Bei einem Neustart von Valkey werden die Daten aus der AOF-Datei auf dem PVC wiederhergestellt. Der KV-Cache liegt im Arbeitsspeicher des Model Servers und geht bei dessen Neustart verloren. Die Modellgewichte bleiben auf einem separaten PVC erhalten und werden beim Neustart erneut geladen.

## 5.4.2

Valkey ist mit nur einer Replika ein Single Point of Failure. Bei einem Ausfall sind Checkpoints, Memory und Buchungen vorübergehend nicht verfügbar, bis Valkey neu gestartet und die Daten wiederhergestellt wurden. In Produktion würden wir mehrere Valkey-Replikas mit Sentinel einsetzen, um bei einem Ausfall automatisch auf eine andere Replika umzuschalten.

### 5.4.3

Geht nach einer erfolgreichen Buchung die Antwort durch einen Netzwerkfehler oder Pod-Ausfall verloren, weiß der Agent nicht, ob die Buchung durchgeführt wurde. Ein erneuter Versuch kann daher zu einer mehrfachen Ausführung führen. Stattdessen garantieren wir durch Idempotenz und atomare Buchungen mit SET NX, dass derselbe Slot höchstens einmal vergeben wird und wiederholte Buchungen mit demselben Namen erfolgreich bestätigt werden.

### 5.4.4

Die Campus-API würden wir anhand der Anzahl gleichzeitig bearbeiteter Anfragen pro Pod skalieren. Den Model Server würden wir anhand der Warteschlangenlänge (llamacpp:requests_deferred) skalieren. Die CPU-Auslastung ist dafür ungeeignet, da bereits eine einzelne Anfrage alle CPU-Kerne auslasten kann, obwohl noch keine Anfragen warten.