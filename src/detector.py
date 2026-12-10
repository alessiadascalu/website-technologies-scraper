import re
from typing import Any

def _normalize_patterns(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, str)]
    if isinstance(raw, dict):
        return list(raw.keys())
    return []

def _clean_wappalyzer_regex(pattern: str) -> str:
    return pattern.split(r"\;")[0]

class TechnologyDetector:
    def __init__(self, rules: dict):
        self.compiled_rules = self._compile_rules(rules)

    def _compile_rules(self, rules: dict) -> dict:
        compiled = {}
        for tech_name, spec in rules.items():
            if not isinstance(spec, dict):
                continue
            entry = {
                "headers": {},
                "cookies": {},
                "meta": {},
                "scripts": [],
                "html": [],
                "js": [],
                "implies": _normalize_patterns(spec.get("implies")),
            }

            if isinstance(spec.get("headers"), dict):
                for h_name, pat in spec["headers"].items():
                    clean_pat = _clean_wappalyzer_regex(pat) if isinstance(pat, str) else ""
                    try:
                        entry["headers"][h_name.lower()] = re.compile(clean_pat, re.I) if clean_pat else None
                    except re.error:
                        continue

            if isinstance(spec.get("cookies"), dict):
                for c_name, pat in spec["cookies"].items():
                    clean_pat = _clean_wappalyzer_regex(pat) if isinstance(pat, str) else ""
                    try:
                        entry["cookies"][c_name] = re.compile(clean_pat, re.I) if clean_pat else None
                    except re.error:
                        continue

            if isinstance(spec.get("meta"), dict):
                for m_name, pat in spec["meta"].items():
                    for p in _normalize_patterns(pat):
                        clean_pat = _clean_wappalyzer_regex(p)
                        try:
                            entry["meta"].setdefault(m_name.lower(), []).append(re.compile(clean_pat, re.I))
                        except re.error:
                            continue

            for key in ("scriptSrc", "scripts", "url"):
                for p in _normalize_patterns(spec.get(key)):
                    clean_pat = _clean_wappalyzer_regex(p)
                    if not clean_pat:
                        continue
                    try:
                        entry["scripts"].append(re.compile(clean_pat, re.I))
                    except re.error:
                        continue

            for p in _normalize_patterns(spec.get("html")):
                clean_pat = _clean_wappalyzer_regex(p)
                if len(clean_pat) < 6:
                    continue
                try:
                    entry["html"].append(re.compile(clean_pat, re.I))
                except re.error:
                    continue

            if isinstance(spec.get("js"), dict):
                for js_path in spec["js"].keys():
                    root_var = js_path.split(".")[0].strip()
                    if root_var:
                        entry["js"].append((js_path, root_var))

            if any([entry["headers"], entry["cookies"], entry["meta"], entry["scripts"], entry["html"], entry["js"]]):
                compiled[tech_name] = entry
        return compiled

    def detect(self, signals: dict) -> list[dict]:
        if signals["status"] == "error" and not signals["html"]:
            return []

        detected: dict[str, dict] = {}
        js_set = set(signals.get("js_globals", []))
        html_snippet = signals.get("html", "")[:250_000]

        def add_proof(tech: str, proof_type: str, evidence: str, weight: int):
            if tech not in detected:
                detected[tech] = {"name": tech, "confidence": 0, "proofs": []}
            if not any(p["type"] == proof_type and p["evidence"] == evidence for p in detected[tech]["proofs"]):
                detected[tech]["proofs"].append({"type": proof_type, "evidence": evidence[:200]})
                detected[tech]["confidence"] = min(100, detected[tech]["confidence"] + weight)

        for tech_name, rule in self.compiled_rules.items():
            for h_name, regex in rule["headers"].items():
                if h_name in signals["headers"]:
                    val = signals["headers"][h_name]
                    if regex is None or regex.search(val):
                        add_proof(tech_name, "http_header", f"{h_name}: {val}", 90)

            for c_name, regex in rule["cookies"].items():
                for actual_cookie, c_val in signals["cookies"].items():
                    if actual_cookie == c_name or actual_cookie.startswith(c_name):
                        if regex is None or regex.search(c_val):
                            add_proof(tech_name, "cookie", f"{actual_cookie}={c_val[:40]}", 85)

            for full_path, root_var in rule["js"]:
                if root_var in js_set:
                    add_proof(tech_name, "js_global", f"window.{full_path} exists", 95)

            for m_name, regex_list in rule["meta"].items():
                if m_name in signals["meta"]:
                    m_val = signals["meta"][m_name]
                    for rx in regex_list:
                        if rx.search(m_val):
                            add_proof(tech_name, "meta_tag", f'meta[name="{m_name}"]="{m_val}"', 90)
                            break

            if rule["scripts"]:
                for url in signals["scripts"]:
                    matched = False
                    for rx in rule["scripts"]:
                        if rx.search(url):
                            add_proof(tech_name, "script_or_network_url", url, 90)
                            matched = True
                            break
                    if matched:
                        break

            if rule["html"] and html_snippet:
                for rx in rule["html"]:
                    m = rx.search(html_snippet)
                    if m:
                        add_proof(tech_name, "html_pattern", m.group(0).strip(), 70)
                        break

        for tech_name in list(detected.keys()):
            rule = self.compiled_rules.get(tech_name, {})
            for implied in rule.get("implies", []):
                clean_implied = implied.split(r"\;")[0].strip()
                if clean_implied and clean_implied not in detected:
                    add_proof(clean_implied, "implied_by", f"Implied by {tech_name}", 80)

        return sorted(detected.values(), key=lambda x: (-x["confidence"], x["name"]))
