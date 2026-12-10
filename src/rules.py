import json
import os
import httpx

REMOTE_RULES_URLS = [
    f"https://raw.githubusercontent.com/enthec/webappanalyzer/main/src/technologies/{c}.json"
    for c in list("abcdefghijklmnopqrstuvwxyz") + ["_"]
]

CUSTOM_SHOPIFY_ANALYTICS_RULES = {
    "Shopify": {
        "headers": {"x-shopid": "", "x-sorting-hat-shopid": ""},
        "js": {"Shopify": "", "ShopifyAnalytics": ""},
        "scriptSrc": [r"cdn\.shopify\.com"],
        "cookies": {"_shopify_y": "", "_shopify_s": ""},
    },
    "Klaviyo": {
        "scriptSrc": [r"static\.klaviyo\.com", r"klaviyo\.com/onsite"],
        "js": {"_learnq": "", "klaviyo": ""},
        "cookies": {"__kla_id": ""},
    },
    "Triple Whale": {
        "scriptSrc": [r"triplewhale\.com", r"api\.triplewhale\.com"],
        "js": {"TriplePixel": "", "TriplePixelData": ""},
    },
    "Northbeam": {
        "scriptSrc": [r"northbeam\.io", r"j\.northbeam\.io"],
        "js": {"Northbeam": ""},
    },
    "Yotpo": {
        "scriptSrc": [r"staticw2\.yotpo\.com", r"cdn-widgetsrepository\.yotpo\.com"],
        "js": {"yotpo": ""},
    },
    "Judge.me": {
        "scriptSrc": [r"cdn\.judge\.me", r"judge\.me/widget"],
        "js": {"jdgm": ""},
    },
    "Loox": {
        "scriptSrc": [r"loox\.io/widget"],
        "js": {"LOOX": ""},
    },
    "Recharge": {
        "scriptSrc": [r"rechargecdn\.com", r"static\.rechargecdn\.com"],
        "js": {"ReCharge": ""},
    },
    "Gorgias": {
        "scriptSrc": [r"config\.gorgias\.chat", r"gorgias\.chat"],
        "js": {"GorgiasChat": ""},
    },
    "Privy": {
        "scriptSrc": [r"widget\.privy\.com"],
        "js": {"Privy": ""},
    },
    "Attentive": {
        "scriptSrc": [r"cdn\.attn\.tv"],
        "js": {"attentive": ""},
    },
    "Postscript": {
        "scriptSrc": [r"sdk\.postscript\.io"],
    },
    "Omnisend": {
        "scriptSrc": [r"omnisnippet1\.com", r"omnisend\.com"],
        "js": {"omnisend": ""},
    },
    "Hotjar": {
        "scriptSrc": [r"static\.hotjar\.com"],
        "js": {"hj": "", "_hjSettings": ""},
        "cookies": {"_hjSessionUser": ""},
    },
    "Microsoft Clarity": {
        "scriptSrc": [r"clarity\.ms/tag"],
        "js": {"clarity": ""},
        "cookies": {"_clck": "", "_clsk": ""},
    },
    "Segment": {
        "scriptSrc": [r"cdn\.segment\.com"],
        "js": {"analytics.VERSION": ""},
    },
    "Mixpanel": {
        "scriptSrc": [r"cdn\.mxpnl\.com"],
        "js": {"mixpanel": ""},
    },
    "Amplitude": {
        "scriptSrc": [r"cdn\.amplitude\.com"],
        "js": {"amplitude": ""},
    },
    "PostHog": {
        "scriptSrc": [r"posthog\.com", r"app\.posthog\.com"],
        "js": {"posthog": ""},
    },
    "Google Analytics 4": {
        "scriptSrc": [r"googletagmanager\.com/gtag/js\?id=G-"],
        "cookies": {"_ga_": ""},
    },
    "Google Tag Manager": {
        "scriptSrc": [r"googletagmanager\.com/gtm\.js"],
        "js": {"google_tag_manager": "", "dataLayer": ""},
    },
    "Meta Pixel": {
        "scriptSrc": [r"connect\.facebook\.net/.*/fbevents\.js"],
        "js": {"fbq": "", "_fbq": ""},
        "cookies": {"_fbp": ""},
    },
    "TikTok Pixel": {
        "scriptSrc": [r"analytics\.tiktok\.com"],
        "js": {"ttq": ""},
    },
}

async def load_fingerprints(cache_path: str = "data/fingerprints_cache.json") -> dict:
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            rules = json.load(f)
    else:
        rules = {}
        async with httpx.AsyncClient(timeout=20.0) as client:
            for url in REMOTE_RULES_URLS:
                try:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        rules.update(resp.json())
                except Exception:
                    continue
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(rules, f)

    for tech_name, custom_def in CUSTOM_SHOPIFY_ANALYTICS_RULES.items():
        if tech_name in rules:
            for k, v in custom_def.items():
                if isinstance(v, dict) and isinstance(rules[tech_name].get(k), dict):
                    rules[tech_name][k].update(v)
                elif isinstance(v, list):
                    existing = rules[tech_name].get(k, [])
                    if isinstance(existing, str):
                        existing = [existing]
                    rules[tech_name][k] = list(set(existing + v))
        else:
            rules[tech_name] = custom_def
    return rules
