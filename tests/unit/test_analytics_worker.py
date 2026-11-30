import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/cisco_sdwan"))
import analytics


class WorkerTests(unittest.TestCase):
    def test_hourly_outputs_and_breach(self):
        series = {}
        for transport, loss in [("mpls", 0.2), ("internet", 5)]:
            path = ("branch", "hub", transport, transport)
            for metric in analytics.METRICS:
                samples = dict.fromkeys(range(8), 0.2)
                if metric == "loss_percentage":
                    samples[7] = loss
                series[path, metric] = samples
        writer = Mock()
        db = Mock()
        interface = {(("branch", "Gig1"), "rx_kbps"): dict.fromkeys(range(8), 300)}
        with patch.object(analytics, "series", side_effect=[interface, series]), patch.object(analytics, "trace") as trace:
            analytics.collect(Mock(), writer, db, 7, "test", dict(zip(analytics.METRICS, (1, 150, 30))),
                              {"branch": ["500", "1"]})
        lines = [p.to_line_protocol() for p in writer.write.call_args.kwargs["record"]]
        self.assertTrue(any("rx_kbps=300" in line for line in lines))
        self.assertTrue(any("degraded=1i" in line for line in lines))
        self.assertTrue(any("source_service=mpls preferred=1i" in line for line in lines))
        trace.assert_called_once_with(db, "500", "1", 7)

    def test_trace_attempt_survives_ambiguous_failure(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE attempts(site TEXT,vpn TEXT,hour INTEGER,PRIMARY KEY(site,vpn,hour))")
        with patch.object(analytics, "get_vmanage_credentials", return_value={"host":"manager","port":443}), \
             patch.object(analytics, "VManageAuth") as auth, patch.object(analytics.requests, "post") as post:
            auth.authentication.return_value = {"Cookie":"test"}
            post.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                analytics.trace(db, "500", "1", 7)
            analytics.trace(db, "500", "1", 7)
            post.assert_called_once()
