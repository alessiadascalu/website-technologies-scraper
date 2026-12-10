import asyncio
import json
import os
from datetime import datetime, timezone
import pandas as pd
from playwright.async_api import async_playwright
from tqdm.asyncio import tqdm

from rules import load_fingerprints
from fetcher import fetch_domain_signals
from detector import TechnologyDetector

INPUT_FILE = "data/domains.parquet"
OUTPUT_JSON = "output/detected_technologies.json"
OUTPUT_CSV = "output/detected_technologies.csv"
OUTPUT_PARQUET = "output/detected_technologies.parquet"
CONCURRENCY = 10

async def process_domain(domain: str, semaphore: asyncio.Semaphore, browser, detector: TechnologyDetector) -> dict:
    async with semaphore:
        signals = await fetch_domain_signals(domain, browser)
        technologies = detector.detect(signals)
        return {
            "domain": domain,
            "final_url": signals["final_url"],
            "status": signals["status"],
            "error": signals["error"],
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "technologies_count": len(technologies),
            "technologies": technologies,
        }

async def main():
    os.makedirs("output", exist_ok=True)
    df_domains = pd.read_parquet(INPUT_FILE)
    col = "root_domain" if "root_domain" in df_domains.columns else df_domains.columns[0]
    domains = df_domains[col].dropna().astype(str).str.strip().unique().tolist()
    print(f"[*] Loaded {len(domains)} unique domains from {INPUT_FILE}")

    print("[*] Loading technology fingerprints...")
    rules = await load_fingerprints()
    detector = TechnologyDetector(rules)
    print(f"[*] Compiled {len(detector.compiled_rules)} technology detection rules.")

    semaphore = asyncio.Semaphore(CONCURRENCY)
    results = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        tasks = [process_domain(d, semaphore, browser, detector) for d in domains]
        for coro in tqdm.as_completed(tasks, total=len(tasks), desc="Scanning domains"):
            res = await coro
            results.append(res)
        await browser.close()

    order_map = {d: i for i, d in enumerate(domains)}
    results.sort(key=lambda r: order_map.get(r["domain"], 999999))

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    rows = []
    unique_techs = set()
    for r in results:
        tech_names = [t["name"] for t in r["technologies"]]
        unique_techs.update(tech_names)
        proofs_summary = [
            f"{t['name']} ({t['proofs'][0]['type']}: {t['proofs'][0]['evidence']})"
            for t in r["technologies"]
            if t["proofs"]
        ]
        rows.append(
            {
                "domain": r["domain"],
                "final_url": r["final_url"],
                "status": r["status"],
                "technologies_count": r["technologies_count"],
                "technologies": " | ".join(tech_names),
                "proofs_summary": " ; ".join(proofs_summary),
            }
        )

    df_out = pd.DataFrame(rows)
    df_out.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    df_out.to_parquet(OUTPUT_PARQUET, index=False)

    successful = sum(1 for r in results if r["status"] != "error")
    print("\n================ SUMMARY ================")
    print(f"Domains processed:          {len(results)}")
    print(f"Domains reachable:          {successful}")
    print(f"Unique technologies found:  {len(unique_techs)}")
    print(f"Saved JSON:                 {OUTPUT_JSON}")
    print(f"Saved CSV:                  {OUTPUT_CSV}")
    print(f"Saved Parquet:              {OUTPUT_PARQUET}")
    print("=========================================")

if __name__ == "__main__":
    asyncio.run(main())
