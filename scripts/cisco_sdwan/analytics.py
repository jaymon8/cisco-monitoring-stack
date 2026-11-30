"""Read completed hourly windows from InfluxDB and publish derived measurements."""
import json
import logging
import os
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite

import requests
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

from analytics_visibility import export_applications
from analytics_model import METRICS, rank_paths, summarize
from vmanage_auth import VManageAuth, get_vmanage_credentials

ROUTE = ("source_device", "destination_device", "source_service", "destination_service")
INTERFACE = ("device", "interface")
FLOORS = {"loss_percentage": 0.1, "latency": 1, "jitter": 1}


def series(client, bucket, measurement, tags, fields, stop):
    query = """
from(bucket:bucket) |> range(start:time(v:start), stop:time(v:stop))
 |> filter(fn:(r) => r._measurement == measurement)
 |> filter(fn:(r) => contains(value:r._field, set:FIELDS))
 |> group(columns:TAGS)
 |> aggregateWindow(every:1h, fn:mean, createEmpty:false, timeSrc:"_start")
""".replace("FIELDS", json.dumps(fields)).replace("TAGS", json.dumps([*tags, "_field"]))
    result = defaultdict(dict)
    params = dict(bucket=bucket, measurement=measurement, start=stop-25*3600*10**9, stop=stop)
    for r in client.query_api().query_stream(query, params=params):
        key = tuple(r.values[k] for k in tags)
        result[key, r.get_field()][int(r.get_time().timestamp()) // 3600] = r.get_value()
    return result


def trace(db, site, vpn, hour):
    # Reserve before POST so a timeout or restart cannot duplicate a live trace.
    with db:
        inserted = db.execute("INSERT OR IGNORE INTO attempts VALUES (?, ?, ?)", (site, vpn, hour))
    if not inserted.rowcount:
        return
    config = get_vmanage_credentials()
    headers = VManageAuth.authentication(config)
    try:
        url = f"https://{config['host']}:{config['port']}/dataservice/stream/device/nwpi/trace/start"
        response = requests.post(url, headers=headers, verify=os.getenv("REQUESTS_CA_BUNDLE") or True,
                                 timeout=20, json={"source-site": str(site), "vpn-id": str(vpn),
                                                   "duration": "1", "trace-name": f"sla-{site}-{vpn}-{hour}"})
        response.raise_for_status()
        body = response.json()
        if body.get("action") != "success" or body.get("trace-id") is None:
            raise ValueError("Manager did not acknowledge NWPI trace")
        logging.info("Started NWPI trace %s at site %s VPN %s", body["trace-id"], site, vpn)
    finally:
        VManageAuth.logout(config, headers["Cookie"])


def collect(client, writer, db, hour, bucket, limits, scopes):
    stop = (hour + 1) * 3600 * 10**9
    timestamp = datetime.fromtimestamp(stop / 1e9, timezone.utc)
    points = []
    predictions = defaultdict(dict)
    breaches = set()

    def point(name, tags, path):
        p = Point(name).time(timestamp)
        for tag, value in zip(tags, path):
            p.tag(tag, value)
        points.append(p)
        return p

    interfaces = series(client, bucket, "cisco_sdwan_interface", INTERFACE, ["rx_kbps", "tx_kbps"], stop)
    for (path, field), samples in interfaces.items():
        result = summarize(samples, hour, 1)
        if result:
            point("sdwan_capacity_forecast", INTERFACE, path).field(field, result[0])

    routes = series(client, bucket, "cisco_sdwan_approute", ROUTE, METRICS, stop)
    for (path, field), samples in routes.items():
        if samples.get(hour, -1) > limits[field] and path[0] in scopes:
            breaches.add(tuple(scopes[path[0]]))
        result = summarize(samples, hour, FLOORS[field])
        if result:
            forecast, deviation = result
            predictions[path[:2]].setdefault(path, {})[field] = forecast
            point("sdwan_path_anomaly", ROUTE, path).tag("metric", field).field(
                "score", deviation).field("degraded", int(deviation >= 3.5))
    for candidates in predictions.values():
        best = rank_paths(candidates, limits)
        for path in candidates:
            point("sdwan_path_recommendation", ROUTE, path).field("preferred", int(path == best))
    if points:
        writer.write(bucket=bucket, record=points)
    for site, vpn in sorted(breaches):
        try:
            trace(db, site, vpn, hour)
        except (Exception, SystemExit):
            logging.exception("Trace attempt failed for site %s VPN %s", site, vpn)


def main():
    logging.basicConfig(level=logging.INFO)
    limits = dict(zip(METRICS, (1., 150., 30.)))
    limits.update(json.loads(os.getenv("ANALYTICS_SLA_LIMITS", "{}")))
    if any(not isfinite(v) or v <= 0 for v in limits.values()):
        raise ValueError("SLA limits must be positive finite numbers")
    scopes = json.loads(os.getenv("ANALYTICS_TRACE_SCOPES", "{}"))
    if not isinstance(scopes, dict) or any(
        not isinstance(pair, list) or len(pair) != 2
        or not all(isinstance(x, str) and x.isdecimal() for x in pair)
        for pair in scopes.values()
    ):
        raise ValueError("Trace scopes must map source names to [site, vpn] digit strings")
    if scopes and os.getenv("VMANAGE_VERIFY_SSL", "").lower() != "true":
        raise ValueError("Set VMANAGE_VERIFY_SSL=true before enabling live traces")
    db = sqlite3.connect("/app/state/analytics.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS attempts(site TEXT,vpn TEXT,hour INTEGER,PRIMARY KEY(site,vpn,hour))")
    with InfluxDBClient(url=os.environ["INFLUXDB_URL"], token=os.environ["INFLUXDB_INIT_ADMIN_TOKEN"],
                        org=os.environ["INFLUXDB_INIT_ORG"]) as client:
        writer = client.write_api(write_options=SYNCHRONOUS)
        last = None
        dpi_hour = None
        dpi_retry = 0
        while True:
            hour = int(time.time() - 90) // 3600 - 1
            if hour != last:
                try:
                    collect(client, writer, db, hour, os.environ["INFLUXDB_INIT_BUCKET"], limits, scopes)
                    last = hour
                except Exception:
                    logging.exception("Analytics collection failed")
            if dpi_hour != hour and time.monotonic() >= dpi_retry:
                try:
                    export_applications(writer, os.environ["INFLUXDB_INIT_BUCKET"], hour)
                    dpi_hour = hour
                except (Exception, SystemExit):
                    logging.exception("DPI collection failed; retrying in five minutes")
                    dpi_retry = time.monotonic() + 300
            time.sleep(60)


if __name__ == "__main__":
    main()
