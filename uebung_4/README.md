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