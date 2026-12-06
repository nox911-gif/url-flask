#!/usr/bin/env python3
"""IP logger — Flask + dashboard. Vercel-ready (no public/)."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, request, redirect, jsonify, abort

app = Flask(__name__)
BASE_DIR = Path(__file__).parent

REDIRECT_URL = "https://t.me/Grh_shr7"
DASHBOARD_TOKEN = "nox_secret_2026"
LOG_FILE = Path("/tmp/visitors.jsonl")
TIMEOUT = 4


def get_client_ip() -> str:
    try:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            ip = fwd.split(",")[0].strip()
            if ip:
                return ip
        return request.remote_addr or "unknown"
    except Exception:
        return "unknown"


def parse_ua(ua: str) -> dict:
    ua = ua or ""
    d = {"os": "unknown", "browser": "unknown", "device_type": "desktop"}

    if "Windows NT" in ua:
        d["os"] = "Windows"
    elif "Mac OS X" in ua and "iPhone" not in ua and "iPad" not in ua:
        d["os"] = "macOS"
    elif "Android" in ua:
        d["os"] = "Android"
        d["device_type"] = "mobile"
    elif "iPhone" in ua:
        d["os"] = "iOS"
        d["device_type"] = "mobile"
    elif "iPad" in ua:
        d["os"] = "iPadOS"
        d["device_type"] = "tablet"
    elif "Linux" in ua:
        d["os"] = "Linux"

    if "Edg/" in ua:
        d["browser"] = "Edge"
    elif "OPR/" in ua or "Opera" in ua:
        d["browser"] = "Opera"
    elif "Chrome/" in ua and "Edg" not in ua:
        d["browser"] = "Chrome"
    elif "Firefox/" in ua:
        d["browser"] = "Firefox"
    elif "Safari/" in ua and "Chrome" not in ua:
        d["browser"] = "Safari"

    if re.search(r"iPad|Tablet", ua):
        d["device_type"] = "tablet"
    elif re.search(r"Mobile|Android|iPhone", ua) and d["device_type"] == "desktop":
        d["device_type"] = "mobile"

    return d


def geo_lookup(ip: str) -> dict:
    try:
        r = requests.get(f"https://ipwho.is/{ip}", timeout=TIMEOUT)
        if r.status_code == 200:
            j = r.json()
            if j.get("success"):
                return {
                    "country": j.get("country"),
                    "city": j.get("city"),
                    "isp": (j.get("connection") or {}).get("isp"),
                }
    except Exception:
        pass

    try:
        r = requests.get(
            f"http://ip-api.com/json/{ip}?fields=status,country,city,isp",
            timeout=TIMEOUT,
        )
        if r.status_code == 200:
            j = r.json()
            if j.get("status") == "success":
                return {
                    "country": j.get("country"),
                    "city": j.get("city"),
                    "isp": j.get("isp"),
                }
    except Exception:
        pass

    return {"country": None, "city": None, "isp": None}


def record(entry: dict) -> None:
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"[!] record: {e}")


def read_log() -> list:
    if not LOG_FILE.exists():
        return []
    out = []
    try:
        for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except Exception as e:
        print(f"[!] read_log: {e}")
    return out


@app.route("/")
def index():
    try:
        ip = get_client_ip()

        if (
            ip.startswith("127.")
            or ip == "::1"
            or ip == "::ffff:127."
            or ip == "unknown"
        ):
            try:
                ip = (
                    requests.get("https://api.ipify.org?format=json",
                                 timeout=TIMEOUT)
                    .json()
                    .get("ip", ip)
                )
            except Exception:
                pass

        geo = geo_lookup(ip)
        dev = parse_ua(request.headers.get("User-Agent", ""))

        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "ip": ip[:64],
            "country": (geo.get("country") or "")[:80],
            "city": (geo.get("city") or "")[:80],
            "isp": (geo.get("isp") or "")[:120],
            "os": dev["os"],
            "browser": dev["browser"],
            "device_type": dev["device_type"],
            "ua": request.headers.get("User-Agent", "")[:300],
            "lang": request.headers.get("Accept-Language", "")[:50],
            "referer": request.headers.get("Referer", "")[:200],
        }
        record(entry)
        print(
            f"[+] {ip} | {dev['os']}/{dev['browser']}/{dev['device_type']} "
            f"| {geo.get('country')}/{geo.get('city')}"
        )
    except Exception as e:
        print(f"[!] index: {e}")

    return redirect(REDIRECT_URL, code=302)


@app.route("/dashboard")
def dashboard():
    if request.args.get("token") != DASHBOARD_TOKEN:
        abort(403)
    trap = request.url_root.rstrip("/") + "/"
    try:
        html = (BASE_DIR / "index.html").read_text(encoding="utf-8")
        html = html.replace("{{TRAP_URL}}", trap).replace(
            "{{TOKEN}}", DASHBOARD_TOKEN
        )
        return html
    except Exception as e:
        return f"dashboard error: {e}", 500


@app.route("/api/visits")
def api_visits():
    if request.args.get("token") != DASHBOARD_TOKEN:
        return jsonify({"error": "forbidden"}), 403
    visits = read_log()
    return jsonify(
        {
            "count": len(visits),
            "unique_ips": len({v.get("ip") for v in visits if v.get("ip")}),
            "countries": len(
                {v.get("country") for v in visits if v.get("country")}
            ),
            "mobile": sum(
                1
                for v in visits
                if v.get("device_type") in ("mobile", "tablet")
            ),
            "visits": visits[-100:],
        }
    )


@app.route("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "log_file": str(LOG_FILE),
            "trap_redirect": REDIRECT_URL,
        }
    )


if __name__ == "__main__":
    print("=" * 60)
    print(f"  رابط الفخ:     http://127.0.0.1:8080/")
    print(
        f"  لوحة التحكم:   http://127.0.0.1:8080/dashboard"
        f"?token={DASHBOARD_TOKEN}"
    )
    print(f"  فحص الصحة:     http://127.0.0.1:8080/health")
    print(f"  السجل:         {LOG_FILE}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=8080, debug=True)
