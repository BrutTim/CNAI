"""Integrationstests: TEST_REDIS_URL muss auf eine eigene, leere Testdatenbank zeigen.

Ausfuehrung mit den App-Abhaengigkeiten: python tests/test_zustand.py
Die Testdatenbank wird vor und nach jedem Test geleert.
"""

import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "campus_mcp")]
os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]

import memory
import server
import sitzung
from speicher import verbindung


class ZustandTest(unittest.TestCase):
    def setUp(self):
        self.r = verbindung()
        self.r.ping()
        self.r.flushdb()

    def tearDown(self):
        self.r.flushdb()

    def test_sitzung_und_memory_ohne_lokale_dateien(self):
        with tempfile.TemporaryDirectory() as ordner, \
                patch.object(sitzung, "ORDNER", Path(ordner) / "nicht-angelegt"), \
                patch.object(memory, "DATEI", Path(ordner) / "memory.json"):
            self.assertIsNone(sitzung.laden("unbekannt"))
            s = sitzung.Sitzung("test", status="wartet_auf_bestaetigung",
                                offene_aktion={"name": "Gruppe Müller"})
            sitzung.speichern(s)
            self.assertEqual(sitzung.laden("test"), s)
            self.assertFalse(sitzung.ORDNER.exists())
            self.assertEqual(memory.laden(), [])
            fakten = [{"fakt": "Ich esse vegetarisch.", "erstellt": "2026-11-03"}]
            memory.speichern(fakten)
            self.assertEqual(memory.laden(), fakten)
            memory.speichern([])
            self.assertEqual(memory.laden(), [])
            self.assertFalse(memory.DATEI.exists())

    def test_konkurrierende_buchungen_und_idempotenz(self):
        namen = [f"Gruppe {i}" for i in range(20)]
        with ThreadPoolExecutor(max_workers=10) as pool:
            ergebnisse = list(pool.map(
                lambda name: server.raum_buchen("O-108", "2026-11-06", "08:00", name), namen))
        gewinner = [name for name, ergebnis in zip(namen, ergebnisse)
                    if not ergebnis.startswith("Fehler")]
        self.assertEqual(len(gewinner), 1)
        name = gewinner[0]
        self.assertEqual(self.r.get("buchung:O-108:2026-11-06:08:00"), name)
        for _ in range(2):
            self.assertFalse(server.raum_buchen("O-108", "2026-11-06", "08:00", name)
                             .startswith("Fehler"))
        self.assertIn(name, server.raum_frei("O-108", "2026-11-06"))
        self.assertEqual(len(list(self.r.scan_iter("buchung:*"))), 1)
        self.assertTrue(server.raum_buchen("O-108", "2026-11-06", "08:00", "Andere")
                        .startswith("Fehler"))

    def test_feste_belegung_und_ungueltige_argumente(self):
        for args in [("O-108", "2026-11-03", "09:45", "Cloud-native AI"),
                     ("O-108", "2026-11-07", "08:00", "Test"),
                     ("O-108", "2026-11-06", "08:01", "Test"),
                     ("O-108", "kein-datum", "08:00", "Test"),
                     ("O-108", "2026-11-06", "08:00", " "),
                     ("unbekannt", "2026-11-06", "08:00", "Test")]:
            with self.subTest(args=args):
                self.assertTrue(server.raum_buchen(*args).startswith("Fehler"))
        self.assertEqual(list(self.r.scan_iter("buchung:*")), [])

    def test_health_und_reset_loeschen_nur_buchungen(self):
        self.assertEqual(asyncio.run(server.health(None)).status_code, 200)
        self.r.set("sitzung:test", "behalten")
        self.r.set("memory", "[]")
        server.raum_buchen("O-108", "2026-11-06", "08:00", "Test")
        self.assertEqual(asyncio.run(server.zuruecksetzen(None)).status_code, 200)
        self.assertEqual(list(self.r.scan_iter("buchung:*")), [])
        self.assertEqual(self.r.get("sitzung:test"), "behalten")
        self.assertEqual(self.r.get("memory"), "[]")
        with patch.object(server.r, "ping", side_effect=server.redis.ConnectionError):
            self.assertEqual(asyncio.run(server.health(None)).status_code, 503)

    def test_lokaler_fallback(self):
        with tempfile.TemporaryDirectory() as ordner, \
                patch.object(sitzung, "verbindung", return_value=None), \
                patch.object(memory, "verbindung", return_value=None), \
                patch.object(sitzung, "ORDNER", Path(ordner) / "sitzungen"), \
                patch.object(memory, "DATEI", Path(ordner) / "memory.json"), \
                patch.object(server, "r", None), patch.object(server, "buchungen", {}):
            s = sitzung.Sitzung("lokal", antwort="Hallo Müller")
            self.assertIsNone(sitzung.laden(s.id))
            self.assertEqual(sitzung.speichern(s), sitzung.pfad(s.id))
            self.assertEqual(sitzung.laden(s.id), s)
            memory.speichern([{"fakt": "Test"}])
            self.assertEqual(memory.laden(), [{"fakt": "Test"}])
            for _ in range(2):
                self.assertFalse(server.raum_buchen("O-108", "2026-11-06", "08:00", "Test")
                                 .startswith("Fehler"))
            self.assertTrue(server.raum_buchen("O-108", "2026-11-06", "08:00", "Andere")
                            .startswith("Fehler"))
            self.assertEqual(asyncio.run(server.health(None)).status_code, 200)
            asyncio.run(server.zuruecksetzen(None))
            self.assertEqual(server.buchungen, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
