import httpx
from bs4 import BeautifulSoup
from playwright.async_api import Browser

async def fetch_domain_signals(domain: str, browser: Browser, timeout_ms: int = 22000) -> dict:
    signals = {
        "domain": domain,
        "final_url": None,
        "status": "error",
        "error": None,
        "headers": {},
        "cookies": {},
        "html": "",
        "meta": {},
        "scripts": [],
        "network_urls": [],
        "js_globals": [],
    }

    urls_to_try = [f"https://{domain}", f"https://www.{domain}", f"http://{domain}"]
    http_html = ""
    working_url = None

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=10.0,
        verify=False,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
    ) as client:
        for url in urls_to_try:
            try:
                resp = await client.get(url)
                if resp.status_code < 500:
                    working_url = str(resp.url)
                    signals["final_url"] = working_url
                    signals["headers"] = {k.lower(): v for k, v in resp.headers.items()}
                    http_html = resp.text
                    for c_name, c_val in resp.cookies.items():
                        signals["cookies"][c_name] = c_val
                    break
            except Exception:
                continue

    context = await browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1366, "height": 768},
        ignore_https_errors=True,
    )
    page = await context.new_page()

    await page.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in {"image", "media", "font"}
        else route.continue_(),
    )

    network_urls = set()
    page.on("request", lambda req: network_urls.add(req.url))

    target_url = working_url or urls_to_try[0]
    try:
        response = await page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
        await page.wait_for_timeout(2500)

        if response:
            signals["final_url"] = page.url
            resp_headers = await response.all_headers()
            signals["headers"].update({k.lower(): v for k, v in resp_headers.items()})

        rendered_html = await page.content()
        signals["html"] = rendered_html if len(rendered_html) >= len(http_html) else http_html

        for cookie in await context.cookies():
            signals["cookies"][cookie["name"]] = cookie["value"]

        js_globals = await page.evaluate(
            """() => {
                const found = [];
                for (const key of Object.getOwnPropertyNames(window)) {
                    try {
                        if (window[key] !== null && window[key] !== undefined) {
                            found.push(key);
                        }
                    } catch (e) {}
                }
                return found;
            }"""
        )
        signals["js_globals"] = js_globals
        signals["status"] = "success"

    except Exception as e:
        if http_html:
            signals["html"] = http_html
            signals["status"] = "partial_http_only"
        else:
            signals["error"] = str(e)[:150]
    finally:
        await context.close()

    if signals["html"]:
        soup = BeautifulSoup(signals["html"], "lxml")
        for meta in soup.find_all("meta"):
            name = (meta.get("name") or meta.get("property") or "").lower().strip()
            content = (meta.get("content") or "").strip()
            if name and content:
                signals["meta"][name] = content

        script_srcs = set(network_urls)
        for tag in soup.find_all(["script", "link"]):
            src = tag.get("src") or tag.get("href")
            if src:
                script_srcs.add(src)
        signals["scripts"] = list(script_srcs)
        signals["network_urls"] = list(network_urls)

    return signals
