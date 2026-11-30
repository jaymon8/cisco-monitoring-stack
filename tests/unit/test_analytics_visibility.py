import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/cisco_sdwan"))
from analytics_visibility import application_points, health_points


class VisibilityTests(unittest.TestCase):
    def test_ha_and_unknown(self):
        inventory = {"a":{"site-id":0,"reachability":"reachable"},
                     "b":{"site-id":0,"reachability":"unreachable"},
                     "c":{"site-id":2}}
        responses = {"a":{"data":[{"local-color":"mpls","state":"down"},
                                    {"local-color":"mpls","state":"up"}]}}
        points = health_points(inventory, responses, datetime.now(timezone.utc))
        lines = "\n".join(p.to_line_protocol() for p in points)
        for expected in ["site=0 edges=2i,overlay_up=1i,reachable=1i", "site=2 edges=1i,overlay_up=-1i,reachable=-1i",
                         "sessions=2i,sessions_up=1i,up=1i", "device=b,site=0 bfd_rows=-1i"]:
            self.assertIn(expected, lines)

    def test_window_paging_and_unknown_color(self):
        device = {"system-ip":"a","site-id":7,"device-type":"vedge"}
        row = dict(vdevice_name="a", application="voice", source_ip="client", octets=99, entry_time=0)
        get = Mock(side_effect=[{"data":[device]},
                   {"data":[row],"pageInfo":{"scrollId":"next","hasMoreData":True}},
                   {"data":[row,dict(row,entry_time=3600000)],"pageInfo":{"hasMoreData":False}}])
        lines = "\n".join(p.to_line_protocol() for p in application_points(get, 0))
        self.assertIn("application=voice,color=unknown,device=a,site=7 bytes=198i", lines)
        self.assertIn('site=7 bytes=198i,client="client"', lines)
        self.assertEqual(get.call_args.args[1], {"scrollId":"next"})

    def test_partial_page_fails(self):
        get = Mock(side_effect=[{"data":[]},{"data":[],"pageInfo":{"hasMoreData":True}}])
        with self.assertRaises(ValueError):
            application_points(get, 0)
