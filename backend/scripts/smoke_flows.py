"""End-to-end smoke test of every workflow against a running dev server (DEMO_MODE).

    .venv/Scripts/python.exe scripts/smoke_flows.py            # server on :8000

Each check prints PASS/FAIL with a short reason; exit code = number of failures.
Uses only the demo accounts from `seed_demo`, and leaves the data consistent
(it bills what it fills and restores nothing it did not create).
"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000/api"
fails = 0


def call(method, path, role, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Demo-Role": role, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"")[:300].decode("utf-8", "replace")


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def rows(data):
    return data.get("results", data) if isinstance(data, dict) else data


# --- auth / roles
for role in ("patient", "doctor", "pharmacy", "admin"):
    s, me = call("GET", "/auth/me/", role)
    check(f"me as {role}", s == 200 and isinstance(me, dict) and me.get("role") == role, f"{s} {me.get('name') if isinstance(me, dict) else me}")

# --- triage L1 (no LLM needed)
s, t = call("POST", "/ai/triage/", "patient", {"messages": [{"role": "patient", "text": "crushing chest pain spreading to my left arm"}], "levelFloor": None})
check("triage red flag", s == 200 and t.get("level") == "RED" and t.get("layerUsed") == "L1", f"{s} {t.get('level') if isinstance(t, dict) else t}")
s, t = call("POST", "/ai/triage/", "patient", {"messages": [{"role": "patient", "text": "I have had a fever of 38.2 C for 2 days, no other problems, adult"}], "levelFloor": None})
check("triage decision tree", s == 200 and t.get("layerUsed") in ("L2", "L3", "fallback"), f"{s} {t.get('level')} via {t.get('layerUsed')}")

# --- risk models (real joblib models)
heart = {"age": 58, "sex": 1, "cp": 4, "trestbps": 150, "chol": 270, "fbs": 0, "restecg": 2, "thalach": 120,
         "exang": 1, "oldpeak": 2.5, "slope": 2, "ca": 2, "thal": 7}
s, p = call("POST", "/ai/predict/heart/", "patient", heart)
check("risk model heart", s == 200 and "risk_level" in json.dumps(p).replace("riskLevel", "risk_level"), f"{s} {json.dumps(p)[:140]}")

# --- pain report
s, pr = call("POST", "/pain-reports/", "patient", {"points": [{"x": 0.1, "y": 1.2, "z": 0.05, "region": "chest", "intensity": 6}], "note": "smoke test"})
check("pain report create", s == 201, f"{s} {str(pr)[:120]}")

# --- prescription -> pharmacy fill -> stock decrement -> bill
s, inv = call("GET", "/inventory/", "pharmacy")
items = rows(inv) if s == 200 else []
item = next((i for i in items if i.get("quantity", 0) >= 5), None)
check("inventory list", bool(item), f"{s} {len(items)} items")
s, pats = call("GET", "/patients/", "doctor")
patient = (rows(pats) or [None])[0] if s == 200 else None
check("doctor sees patients", bool(patient), f"{s}")
if item and patient:
    before = item["quantity"]
    s, rx = call("POST", "/prescriptions/", "doctor", {"patientName": patient["name"], "patientId": patient["id"], "medication": item["name"],
                                                       "inventoryItem": item["id"], "dosage": "1 tablet twice daily", "quantity": 2, "instructions": "smoke test"})
    check("doctor prescribes", s == 201, f"{s} {str(rx)[:160]}")
    if s == 201:
        s, f = call("POST", f"/prescriptions/{rx['id']}/fill/", "pharmacy", {})
        check("pharmacy fills", s == 200 and f.get("status") == "filled", f"{s} {str(f)[:120]}")
        s, after = call("GET", f"/inventory/{item['id']}/", "pharmacy")
        check("stock decremented", s == 200 and after.get("quantity") == before - 2, f"{before} -> {after.get('quantity') if isinstance(after, dict) else after}")
    s, sale = call("POST", "/sales/", "pharmacy", {"customerName": "Smoke Test", "gstPercent": 12, "items": [{"inventoryItem": item["id"], "quantity": 1}]})
    check("billing creates sale", s == 201 and float(sale.get("total", 0)) > 0, f"{s} total={sale.get('total') if isinstance(sale, dict) else sale}")

# --- admin verification queue
s, q = call("GET", "/admin/verifications/", "admin")
check("admin verification queue", s == 200, f"{s} {str(q)[:120]}")

# --- video
s, tok = call("POST", "/video/token/", "patient", {"channelName": "arogya-room-1"})
check("video token", s == 200 and bool(tok.get("token")), f"{s} stub={tok.get('stub') if isinstance(tok, dict) else tok}")

# --- AI chat (needs an LLM: Groq key or local Ollama)
s, c = call("POST", "/ai/chat/", "patient", {"prompt": "What should I eat when I have a cold?", "language": "en"})
canned = isinstance(c, dict) and c.get("reply", "").startswith("Thank you for your message")
check("AI chat uses a real model", s == 200 and not canned, f"{s} {'CANNED FALLBACK' if canned else str(c)[:100]}")

print(f"\n{fails} failure(s)")
sys.exit(fails)
