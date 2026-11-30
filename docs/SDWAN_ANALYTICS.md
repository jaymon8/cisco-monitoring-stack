# SD-WAN analytics

The analytics Compose service reads the collectors' InfluxDB bucket and writes hourly results to the same bucket. Set INFLUXDB_URL=http://influxdb:8086 in the collector environment when using Compose. Run `docker compose up -d --build` and open **Device Overview → SD-WAN Analytics** in Grafana. Forecasts require the latest completed hour plus six historical hours within the preceding day.

* Bandwidth forecasts estimate next-hour mean RX and TX kbps using a linear trend over up to 25 hourly observations. The timestamp is when the forecast period starts.
* Tunnel anomaly scores compare each completed hour with the previous hours' median and median absolute deviation. Scores of 3.5 or more flag degradation. The input is the existing collector's rolling one-hour measurements, so short spikes may be smoothed.
* For each directional device pair the worker ranks observed transport combinations by their worst predicted metric relative to its configured limit. A preferred path meets all three limits. This is an advisory based on observed telemetry. Check application policy, reachability and transport eligibility before acting.
* NWPI traces use **measured** hourly SLA breaches. To enable them, map the collector's lowercase source device name to the source site ID and service VPN. Each configured site/VPN gets at most one one-minute trace attempt per completed hour across restarts. The trace covers the configured site and VPN. Manager records trace details and the worker logs the trace ID. Failed or ambiguous POSTs are logged and suppressed for that hour.

Optional .env settings (example values):

```dotenv
ANALYTICS_SLA_LIMITS='{"loss_percentage":1,"latency":150,"jitter":30}'
ANALYTICS_TRACE_SCOPES='{"branch-a":["500","1"]}'
VMANAGE_VERIFY_SSL=true
```

Loss is percent; latency and jitter are milliseconds. Limits are local thresholds, independent of Cisco application policy. Without the trace mapping, collection and recommendations run passively. Live traces require Manager NWPI support, Device Monitoring write permission and a trusted certificate. For an internal CA, mount the CA bundle in the analytics container and set REQUESTS_CA_BUNDLE to its container path. [Cisco NWPI API](https://developer.cisco.com/docs/sdwan/trace-start/)

## Site, circuit and application review

Open **Device Overview → SD-WAN Sites and Applications**. Select a site or compare the fleet over a Grafana time range.

| Cisco feature | Fork coverage |
|---|---|
| Sites | Inventory reachability, lowest sampled reachability, redundant edges grouped by local site, and per-edge BFD collection coverage. Manager reachability and BFD overlay availability have separate panels. Any reachable edge makes a site reachable. Any observed up BFD session across those edges makes its overlay available. Unknown samples and gaps are excluded from percentages. |
| Circuits | BFD availability by edge and local transport color, session counts and application bytes when DPI supplies a local color. Any up session makes the observed transport up. Physical carrier uptime needs independent telemetry. |
| Applications and clients | Hourly byte totals by application, site, device and available color. The dashboard ranks apps over the selected period and retains the ten busiest observed source addresses per site per hour. A flow observed at both edges can contribute twice. |
| Application experience and SaaS | Tunnel VQoE measures path quality. General per-application QoE, Webex call quality and Microsoft 365 experience require application-specific data. |
| Predictive analytics and diagnostics | Next-hour forecasts, advisory rankings, anomaly scores and scoped NWPI triggers. Cisco's cloud-trained recommendations, application-policy automation and incident correlation remain gaps. |
| Reporting | Interactive Grafana history. Scheduled PDF and CSV delivery remains a gap. |

Enable DPI statistics in Manager and on the relevant edges. Collectors need permission to read inventory, BFD and DPI. DPI processing reads the most recently completed UTC hour, follows bulk API pagination and publishes only complete results. Successful empty hours record a zero application count. Failed collections leave a gap and retry within the hour. Missed hours during extended downtime are not backfilled. BFD coverage distinguishes an empty response from a failed poll. A disappeared transport has no samples until it is seen again.

[Cisco Analytics feature comparison](https://www.cisco.com/c/en/us/solutions/collateral/enterprise-networks/sd-wan-analytics/nb-06-vanalytics-ds-cte-en.html) · [Manager bulk API](https://developer.cisco.com/docs/sdwan/20-14/bulk-api/) · [Cisco BFD session schema](https://developer.cisco.com/docs/sdwan/create-bfd-sessions/)
