"""Site reachability, transport observations and hourly application accounting."""
import logging
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests
from influxdb_client import Point
from vmanage_auth import VERIFY_SSL, VManageAuth, get_vmanage_credentials


def edges(rows):
    return {r["system-ip"]: r for r in rows if r.get("system-ip") and
            str(r.get("device-type", "")).lower() in {"vedge", "cedge"}}


def observed_state(states):
    if 1 in states:
        return 1
    return 0 if states and all(state == 0 for state in states) else -1


def health_points(inventory, responses, timestamp):
    """Aggregate redundant edges before calculating the site's observed state."""
    sites = defaultdict(list)
    overlay = defaultdict(list)
    points = []
    for ip, device in inventory.items():
        site_id = device.get("site-id")
        site = str(site_id) if site_id is not None else "unknown"
        state = str(device.get("reachability", "")).lower()
        if site != "unknown":
            sites[site].append({"reachable": 1, "unreachable": 0}.get(state, -1))
        response = responses.get(ip) or {}
        rows = response.get("data") if not response.get("error") else None
        colors = defaultdict(list)
        for row in rows or []:
            if row.get("local-color"):
                colors[row["local-color"]].append({"up": 1, "down": 0}.get(row.get("state"), -1))
        p = Point("sdwan_edge_observation").tag("site", site).tag("device", ip).time(timestamp)
        points.append(p.field("bfd_rows", len(rows) if isinstance(rows, list) else -1))
        observed = [state for states in colors.values() for state in states]
        if site != "unknown":
            overlay[site].append(observed_state(observed))
        for color, states in colors.items():
            p = Point("sdwan_transport_health").tag("site", site).tag("device", ip).tag("color", color)
            status = observed_state(states)
            points.append(p.time(timestamp).field("up", status).field("sessions", len(states))
                          .field("sessions_up", states.count(1)))
    for site, states in sites.items():
        status = observed_state(states)
        points.append(Point("sdwan_site_health").tag("site", site).time(timestamp)
                      .field("reachable", status).field("edges", len(states))
                      .field("overlay_up", observed_state(overlay[site])))
    return points


def application_points(get, hour):
    inventory = edges(get("/device", {})["data"])
    start = datetime.fromtimestamp(hour * 3600, timezone.utc)
    end = datetime.fromtimestamp((hour + 1) * 3600, timezone.utc)
    params = {"startDate": start.strftime("%Y-%m-%dT%H:%M:%S"),
              "endDate": end.strftime("%Y-%m-%dT%H:%M:%S"), "count": 1000}
    usage = Counter()
    clients = defaultdict(Counter)
    while True:
        page = get("/data/device/statistics/dpistatistics", params)
        rows = page["data"]
        for row in rows:
            stamp = int(row["entry_time"])
            if not hour * 3600000 <= stamp < (hour + 1) * 3600000:
                continue
            size = row.get("octets")
            if size is None or int(size) < 0:
                continue
            ip = row.get("vdevice_name") or row.get("local_system_ip") or "unknown"
            site = str(inventory.get(ip, {}).get("site-id", "unknown"))
            app = row.get("application") or "unknown"
            color = row.get("local_color") or "unknown"
            usage[site, ip, color, app] += int(size)
            source = row.get("source_ip") or row.get("src_ip")
            if source:
                clients[site][source] += int(size)
        info = page["pageInfo"]
        more = info.get("hasMoreData", info.get("moreEntries"))
        if more is False:
            break
        if more is not True or not rows or not info.get("scrollId"):
            raise ValueError("Incomplete DPI bulk response")
        params = {"scrollId": info["scrollId"]}
    points = []
    for (site, ip, color, app), size in usage.items():
        points.append(Point("sdwan_application_usage").tag("site", site).tag("device", ip)
                      .tag("color", color).tag("application", app).field("bytes", size).time(start))
    for site, counts in clients.items():
        for rank, (client, size) in enumerate(counts.most_common(10), 1):
            points.append(Point("sdwan_top_clients").tag("site", site).tag("rank", str(rank))
                          .field("client", client).field("bytes", size).time(start))
    points.append(Point("sdwan_dpi_collection").field("application_series", len(usage)).time(start))
    return points


def export_applications(writer, bucket, hour):
    config = get_vmanage_credentials()
    headers = VManageAuth.authentication(config)
    try:
        with requests.Session() as session:
            session.headers.update(headers)
            session.verify = os.getenv("REQUESTS_CA_BUNDLE") or VERIFY_SSL
            base = f"https://{config['host']}:{config['port']}/dataservice"

            def get(path, params):
                response = session.get(base + path, params=params, timeout=60)
                response.raise_for_status()
                return response.json()

            points = application_points(get, hour)
            writer.write(bucket=bucket, record=points)
            logging.info("Wrote DPI summary for UTC hour %s", hour)
    finally:
        VManageAuth.logout(config, headers["Cookie"])
