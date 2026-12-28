# ex15 — hint 2: Which API/tool

In the Pyroscope UI (2.4.2) select the service `pixelforge`, type `process_cpu` → `cpu`
and enter a selector with the tag in the query field, e.g.
`{service_name="pixelforge",mode="cpu",version="v1-regressed"}`; the
**Top Table** view, sorted by Self. Two queries = two versions. Always add
`mode`, otherwise the query can mix cpu and wall samples. If a query returns
nothing, check the `version` value, `mode` and the time window, and wait about
20 s after the traffic.

API: `GET http://127.0.0.1:4040/pyroscope/render?query=…&from=…&until=…&format=json`
(`from`/`until` in milliseconds; use the same range for both versions); the
response contains `flamebearer.names`/`levels`/`numTicks`. A response with
`numTicks` 0 means no samples, not a share of zero.
