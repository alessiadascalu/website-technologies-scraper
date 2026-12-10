# Website Technologies Scraper & Proof Engine

A multi-layered web technology detection pipeline built to identify frameworks, CMS platforms, analytics tools, and e-commerce plugins across websites—complete with **verifiable evidence (`proofs`)** and **confidence scoring** for each detection.

---

## 1. Problem Framing & Approach

The goal is to help a sales and growth team identify which technologies (especially competing Shopify analytics, marketing automation, and tracking tools) are installed on target websites, and provide concrete proof for why each technology was flagged.

### Why a Single-Layer Scraper Fails
A naive HTTP scraper (`requests` + regex on raw HTML) misses a large portion of modern web stacks and e-commerce apps because:
1. **Dynamic Injection:** Analytics pixels, tag managers, and Shopify apps (e.g., Klaviyo, Triple Whale, Hotjar, Segment) are loaded asynchronously via JavaScript or Google Tag Manager after initial DOM load.
2. **Runtime State:** Many libraries expose signatures only in `window.*` global objects, runtime cookies, or outgoing XHR/Fetch beacons rather than static `<script>` tags.
3. **False Positives:** Naive keyword matching on raw HTML triggers false detections when brand names appear in plain text or blog copy.

### Two-Tier Hybrid Architecture
To balance speed, resilience, and detection depth, the pipeline combines two collection layers and a deterministic proof-based rule engine:

1. **Tier 1 — Fast Async HTTP Probe (`httpx`):**
   - Resolves redirects (`https://`, `https://www.`, `http://`), captures raw response headers (`Server`, `X-Powered-By`, `X-ShopId`, `CF-Ray`, `Set-Cookie`), and stores baseline HTML as a fallback if headless rendering is blocked or times out.
2. **Tier 2 — Headless Browser Runtime Inspection (`Playwright / Chromium`):**
   - Renders each page with non-essential assets (`image`, `media`, `font`) aborted at the network layer for throughput.
   - Intercepts all outgoing network requests (`page.on("request")`) to capture third-party analytics endpoints and CDN scripts.
   - Evaluates active `window` global variables, runtime cookies, and post-load DOM (`<meta>`, `<script>`, `<link>`).
3. **Rule Engine & Evidence Aggregator (`detector.py` & `rules.py`):**
   - Combines **7,009 compiled fingerprints** (derived from the open-source Wappalyzer/Enthec dataset) with **custom high-precision rules** tailored to Shopify & e-commerce analytics competitors (Klaviyo, Triple Whale, Northbeam, Yotpo, Judge.me, Loox, Recharge, Gorgias, Privy, Attentive, Postscript, Omnisend, Hotjar, Microsoft Clarity, Segment, Mixpanel, Amplitude, PostHog, GA4, Meta Pixel, TikTok Pixel).
   - Every match records structured evidence (`http_header`, `cookie`, `js_global`, `meta_tag`, `script_or_network_url`, `html_pattern`, or `implied_by`) and computes an additive confidence score (`0–100`).

---

## 2. Results Summary (200-Domain Benchmark)

Running the pipeline against the provided 200-domain dataset (`data/domains.parquet`):

| Metric | Value |
| :--- | :--- |
| **Input Domains** | 200 |
| **Reachable Domains** | 186 (93.0%) |
| **Compiled Detection Rules** | 7,009 |
| **Unique Technologies Detected** | **386** (80.9% of the 477 reference benchmark) |
| **Execution Time** | ~6 min 22 sec (concurrency = 10 on local machine) |

### Gap Analysis (386 vs. 477 Reference Technologies)
- **Unreachable / Parked / Expired Domains (14 domains):** DNS failures, connection resets, or expired certificates prevented inspection.
- **Anti-Bot / WAF Challenges:** Certain domains serve Cloudflare/Akamai interstitial challenges to default headless Chromium contexts, exposing only edge/CDN headers rather than full application bundles.
- **Deep JS Property Inspection & Subpage Crawling:** Checking nested `window` paths (e.g., `window.Shopify.Analytics.replayQueue`) and crawling one internal product/checkout page on e-commerce domains would surface additional app-specific scripts not loaded on the homepage.

---

## 3. Repository Structure

- `README.md` — Architecture, results analysis & debate topics
- `requirements.txt` — Python dependencies
- `data/domains.parquet` — Input dataset (200 root domains)
- `src/rules.py` — Fingerprint loader + custom Shopify/Analytics rules
- `src/fetcher.py` — Hybrid HTTP + Playwright signal collector
- `src/detector.py` — Regex compiler, proof generator & implication resolver
- `src/main.py` — Async orchestrator & multi-format exporter
- `output/detected_technologies.json` — Full per-domain output with detailed proof arrays
- `output/detected_technologies.csv` — Tabular summary for quick inspection
- `output/detected_technologies.parquet` — Columnar output for analytical pipelines

---

## 4. How to Run

1. `python3 -m venv venv && source venv/bin/activate`
2. `pip install -r requirements.txt`
3. `playwright install chromium`
4. `python src/main.py`

---

## 5. Debate Topics

### 5.1 What were the main issues with the current implementation and how would you tackle them?
1. **WAF & Headless Browser Detection:** Default Playwright instances can be fingerprinted via TLS/JA3 signatures, `navigator.webdriver`, or datacenter IP reputation, resulting in challenge pages instead of real content.
   - *Fix:* Integrate TLS-impersonating HTTP clients (`curl_cffi`) for Tier 1, apply stealth patches (`playwright-stealth`), rotate residential proxies on `403/429/503` responses, and detect challenge pages explicitly so they are retried rather than marked as empty sites.
2. **Lazy-Loaded Scripts & Consent Gates:** Many analytics and marketing pixels only fire after user interaction (scroll/mouse movement) or after accepting a GDPR cookie banner.
   - *Fix:* Inject a lightweight post-load interaction script that scrolls down the viewport and clicks common consent selectors (`Accept all`, `#onetrust-accept-btn-handler`, etc.) before capturing network requests and `window` globals.
3. **Shallow `window` Inspection:** Currently, `js_global` checks top-level keys of `window` (`Object.getOwnPropertyNames(window)`). Nested namespaces (e.g., `window.ga.q` or `window.Shopify.theme`) are reduced to their root object.
   - *Fix:* Pass the exact list of target dot-paths into `page.evaluate()` and safely traverse them in browser context to verify nested properties and extract version strings.
4. **Homepage-Only Bias:** On e-commerce stores, checkout/cart or product-page apps (reviews, upsells, subscription widgets) often load only on `/products/*` or `/cart`.
   - *Fix:* When a store platform (e.g., Shopify, WooCommerce) is detected on the homepage, enqueue one internal product URL for a secondary lightweight scan.

### 5.2 How would you scale this solution for millions of domains crawled in a timely manner (1–2 months)?
- **Throughput Target:** Crawling 10 million domains in 45 days requires ~222,000 domains/day (~2.6 domains/sec sustained, or ~10–15 domains/sec peak with retries).
- **Decoupled Producer-Consumer Pipeline:**
  1. **Frontier & Queue (Kafka / AWS SQS):** Partition domains by eTLD+1 with per-domain and per-ASN rate limiting to avoid overwhelming shared hosting providers.
  2. **Tiered Worker Pools (Cost & Compute Optimization):**
     - *Pool A — Lightweight HTTP Workers (Go or Python `asyncio` + `curl_cffi`):* Process 100% of domains at minimal memory/CPU cost (~10 MB/worker). Static sites and obvious non-targets are resolved here.
     - *Pool B — Headless Browser Workers (Kubernetes / AWS ECS Spot Instances running Playwright):* Only domains that require JS rendering (SPA shells, obfuscated scripts, or confirmed e-commerce candidates) are routed to Chromium workers, reducing browser compute costs by ~60–70%.
  3. **Rule Engine Optimization:** Replace linear regex iteration per domain with an **Aho-Corasick multi-pattern automaton** for literal pre-filtering across HTML/URLs, running full regex evaluation only on candidate rules.
  4. **Storage & Serving:** Write raw scan events in partitioned **Apache Parquet** files on object storage (S3/GCS) for batch analytics (Spark/DuckDB), while upserting latest tech profiles into **PostgreSQL / Elasticsearch** for sales querying.

### 5.3 How would you discover new technologies in the future?
1. **Out-of-Vocabulary (OOV) Third-Party Domain Mining:** Log all external script/XHR domains (`<script src>`, `fetch`, `XMLHttpRequest`) that do not match any known fingerprint. Group them by registrable domain (`eTLD+1`) and compute co-occurrence frequency across Shopify stores. When an unknown domain (e.g., `cdn.new-analytics-tool.io`) crosses a prevalence threshold (e.g., >50 stores), flag it for review.
2. **Window Global Differential Clustering:** Compare `Object.getOwnPropertyNames(window)` against a baseline Chromium global whitelist. Non-standard global variables appearing across multiple independent domains automatically surface new SDKs.
3. **App Store & Changelog Ingestion:** Periodically crawl public app directories (Shopify App Store, Chrome Web Store, npm) to extract newly published app names, CDN hostnames, and script patterns.
4. **LLM-Assisted Signature Generation:** Feed unknown script URLs, HTTP headers, and small JS bundle headers from OOV clusters to an LLM pipeline to draft candidate Wappalyzer-compatible JSON rules, followed by automated precision validation against a labeled holdout set before production deployment.
