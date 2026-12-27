# ex13 — hint 3: Pseudocode / ready-made command

```python
async def fetch_batch(client, urls):
    async def _one(url):
        try:
            return await fetch_one(client, url)
        except httpx.HTTPError as exc:
            return {"url": url, "error": str(exc)}

    return list(await asyncio.gather(*(_one(url) for url in urls)))
```

Measuring a batch (8 URLs from `origin`):

```bash
URLS=$(curl -fsS 127.0.0.1:8041/ | grep -o 'href="[^"]*\.jpg"' | sed 's/href="//;s/"$//' \
  | head -8 | sed 's#^#"http://127.0.0.1:8041/#;s#$#"#' | paste -sd, -)
curl -fsS -o /dev/null -X POST 127.0.0.1:8040/images/fetch-batch \
  -H 'Content-Type: application/json' -d "{\"urls\":[$URLS]}" -w 'batch-8: %{time_total}s\n'
```

Full solution: `solutions/fetch_snippets.py`.
