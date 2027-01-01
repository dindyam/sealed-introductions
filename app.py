import json
import os
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from box_client import connector_status, upload_packet
from matcher import public_card, rank_matches, redact, reveal_allowed

ROOT = Path(__file__).resolve().parent
SEED_PATH = ROOT / "seed.json"
STATE_PATH = ROOT / "data" / "state.json"
PACKET_DIR = ROOT / "data" / "packets"
MAX_BODY_BYTES = 16384
MAX_CARDS = 100
MAX_AUDIT = 200
STATE_LOCK = threading.Lock()


def reset_allowed():
    return os.environ.get("ALLOW_SEED_RESET", "").strip().lower() in ("1", "true", "yes")


def post_guard_ok(headers):
    content_type = str(headers.get("Content-Type", "")).split(";")[0].strip().lower()
    if content_type != "application/json":
        return False
    if str(headers.get("X-Sealed-Request", "")) != "1":
        return False
    origin = str(headers.get("Origin", "")).strip()
    host = str(headers.get("Host", "")).strip()
    if origin and host:
        origin_host = urlparse(origin).netloc
        if origin_host != host:
            return False
    return True


def load_seed():
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    state = load_seed()
    save_state(state)
    return state


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = STATE_PATH.with_suffix(".tmp")
    temp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temp_path.replace(STATE_PATH)


def audit(state, event, detail):
    entries = state.setdefault("audit", [])
    entries.append({"time": int(time.time()), "event": event, "detail": redact(detail)})
    del entries[:-MAX_AUDIT]


def desk_counts(state):
    cards = state["cards"]
    matches = rank_matches(cards)
    return {
        "wants": sum(1 for card in cards if card["side"] == "want"),
        "offers": sum(1 for card in cards if card["side"] == "offer"),
        "strong_matches": sum(1 for match in matches if match["score"] >= 70),
        "sealed_packets": len(state.get("packets", [])),
        "connector": connector_status(),
    }


def opportunity_desk(state):
    matches = rank_matches(state["cards"])
    lanes = {}
    for card in state["cards"]:
        lane = lanes.setdefault(redact(card["category"]).strip().lower() or "general", {
            "category": redact(card["category"]),
            "wants": 0,
            "offers": 0,
            "strong_matches": 0,
            "best_score": 0,
            "next_action": "Add the missing side before any introduction.",
        })
        lane["wants" if card["side"] == "want" else "offers"] += 1
    for match in matches:
        key = match["want"]["category"].strip().lower()
        lane = lanes.get(key)
        if lane is None:
            continue
        lane["best_score"] = max(lane["best_score"], match["score"])
        if match["score"] >= 70 and match["want"]["category"].strip().lower() == match["offer"]["category"].strip().lower():
            lane["strong_matches"] += 1
    for lane in lanes.values():
        if lane["strong_matches"]:
            lane["next_action"] = "Open the strongest pair in the sealed room and check consent and terms."
        elif lane["wants"] and lane["offers"]:
            lane["next_action"] = "Review missing proof before asking either side for consent."
    return sorted(lanes.values(), key=lambda item: (item["best_score"], item["strong_matches"]), reverse=True)


def packet_summary(match, want, offer):
    lines = [
        "Sealed Introductions, exportable packet summary",
        "Future of Work opportunity desk",
        "Score, " + str(match["score"]) + " of 100",
        "Category, " + redact(want["category"]),
        "Place, " + redact(want["place"]) + " and " + redact(offer["place"]),
        "Want summary, " + redact(want["summary"]),
        "Offer summary, " + redact(offer["summary"]),
        "Why it fits, " + " ".join(match["reasons"]),
        "Missing proof, " + (" ".join(match["missing"]) or "none"),
        "Consent record, side one yes, side two yes, terms checked",
        "Privacy, names and contacts are not included in this export.",
        "Next step, the human makes the introduction after this packet.",
    ]
    return "\n".join(lines) + "\n"


def find_card(state, card_id):
    for card in state["cards"]:
        if card["id"] == card_id:
            return card
    return None


def packet_text(match, want, offer):
    lines = [
        "Sealed Introductions packet",
        "Score, " + str(match["score"]) + " of 100",
        "Want summary, " + redact(want["summary"]),
        "Offer summary, " + redact(offer["summary"]),
        "Reasons, " + " ".join(match["reasons"]),
        "Missing proof, " + (" ".join(match["missing"]) or "none"),
        "Consent, both sides yes, terms checked",
        "Names and contacts move only through the human after this packet.",
    ]
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, content_type):
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("bad length")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("body too large")
        raw = self.rfile.read(length) if length else b"{}"
        payload = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        return payload

    def do_GET(self):
        with STATE_LOCK:
            self.handle_get()

    def handle_get(self):
        route = urlparse(self.path).path
        state = load_state()
        if route == "/":
            self.send_file(ROOT / "static" / "index.html", "text/html; charset=utf-8")
        elif route == "/static/style.css":
            self.send_file(ROOT / "static" / "style.css", "text/css; charset=utf-8")
        elif route == "/static/app.js":
            self.send_file(ROOT / "static" / "app.js", "application/javascript; charset=utf-8")
        elif route == "/api/health":
            self.send_json({"ok": True, "app": "Sealed Introductions", "time": int(time.time())})
        elif route == "/api/connector_status":
            self.send_json(connector_status())
        elif route == "/api/state":
            self.send_json(
                {
                    "desk": desk_counts(state),
                    "opportunity_desk": opportunity_desk(state),
                    "cards": [public_card(card) for card in state["cards"]],
                    "matches": rank_matches(state["cards"]),
                    "packets": state.get("packets", []),
                    "audit": state.get("audit", [])[-30:],
                }
            )
        elif route == "/api/audit":
            self.send_json({"audit": state.get("audit", [])})
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        with STATE_LOCK:
            self.handle_post()

    def handle_post(self):
        route = urlparse(self.path).path
        if not post_guard_ok(self.headers):
            self.send_json({"error": "request guard refused"}, 403)
            return
        state = load_state()
        try:
            payload = self.read_json()
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            self.send_json({"error": "bad request"}, 400)
            return

        if route == "/api/reset_seed":
            if not reset_allowed():
                self.send_json({"ok": False, "error": "Reset is locked in this deployment."}, 403)
                return
            state = load_seed()
            audit(state, "reset seed", "Seed data restored, fictional cards only.")
            save_state(state)
            self.send_json({"ok": True, "desk": desk_counts(state)})
            return

        if route == "/api/cards":
            side = str(payload.get("side", "")).strip().lower()
            if side not in ("want", "offer"):
                self.send_json({"error": "side must be want or offer"}, 400)
                return
            if len(state["cards"]) >= MAX_CARDS:
                self.send_json({"error": "card limit reached for this demo"}, 429)
                return
            card = {
                "id": side + "_" + uuid.uuid4().hex[:8],
                "side": side,
                "category": redact(payload.get("category", "general"))[:80],
                "place": redact(payload.get("place", "anywhere"))[:80],
                "budget": redact(payload.get("budget", "medium"))[:20],
                "timeline": redact(payload.get("timeline", "soon"))[:20],
                "language": redact(payload.get("language", "English"))[:40],
                "summary": redact(payload.get("summary", ""))[:500],
                "private_name": str(payload.get("private_name", "Sealed person"))[:80],
                "private_contact": str(payload.get("private_contact", "sealed contact"))[:120],
                "trust": redact(payload.get("trust", ""))[:300],
            }
            state["cards"].append(card)
            audit(state, "card added", side + " card added in " + card["category"] + ".")
            save_state(state)
            self.send_json({"ok": True, "card": public_card(card), "desk": desk_counts(state)})
            return

        if route == "/api/export_summary":
            want = find_card(state, str(payload.get("want_id", "")))
            offer = find_card(state, str(payload.get("offer_id", "")))
            if not want or not offer or want["side"] != "want" or offer["side"] != "offer":
                self.send_json({"error": "pair not found"}, 404)
                return
            if not reveal_allowed(payload.get("consent_one"), payload.get("consent_two"), payload.get("terms")):
                audit(state, "export refused", "Consent or terms incomplete, packet summary not exported.")
                save_state(state)
                self.send_json({"ok": False, "error": "Export refused, both consent switches and the terms switch must be on."}, 403)
                return
            match = next((item for item in rank_matches(state["cards"]) if item["want_id"] == want["id"] and item["offer_id"] == offer["id"]), None)
            if match is None:
                self.send_json({"error": "pair not found"}, 404)
                return
            audit(state, "packet summary exported", "Masked summary exported, score " + str(match["score"]) + ".")
            save_state(state)
            self.send_json({
                "ok": True,
                "filename": "sealed-introduction-summary.txt",
                "summary": packet_summary(match, want, offer),
            })
            return

        if route == "/api/packet":
            want = find_card(state, str(payload.get("want_id", "")))
            offer = find_card(state, str(payload.get("offer_id", "")))
            if not want or not offer or want["side"] != "want" or offer["side"] != "offer":
                self.send_json({"error": "pair not found"}, 404)
                return
            allowed = reveal_allowed(
                payload.get("consent_one"),
                payload.get("consent_two"),
                payload.get("terms"),
            )
            if not allowed:
                audit(state, "reveal refused", "Consent or terms incomplete, packet not filed.")
                save_state(state)
                self.send_json(
                    {"ok": False, "error": "Reveal refused, both consent switches and the terms switch must be on."},
                    403,
                )
                return
            pair_key = want["id"] + ":" + offer["id"]
            for packet in state.get("packets", []):
                if packet["pair_key"] == pair_key:
                    audit(state, "duplicate packet guard", "Same pair already filed, second packet refused.")
                    save_state(state)
                    self.send_json(
                        {"ok": False, "error": "Duplicate packet guard, this pair is already filed.", "packet": packet},
                        409,
                    )
                    return
            match = None
            for item in rank_matches(state["cards"]):
                if item["want_id"] == want["id"] and item["offer_id"] == offer["id"]:
                    match = item
                    break
            if match is None:
                self.send_json({"error": "pair not found"}, 404)
                return
            text = packet_text(match, want, offer)
            safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", pair_key)
            result = upload_packet(text, "sealed_packet_" + safe_name + ".txt", PACKET_DIR)
            packet = {
                "pair_key": pair_key,
                "want_id": want["id"],
                "offer_id": offer["id"],
                "score": match["score"],
                "label": result["label"],
                "mode": result["mode"],
                "file_id": result.get("file_id", ""),
                "preview": text,
                "time": int(time.time()),
            }
            if not result["ok"]:
                audit(state, "packet failed", result.get("error", "Box upload failed."))
                save_state(state)
                self.send_json({"ok": False, "error": "Box upload failed, no packet claimed.", "packet": packet}, 502)
                return
            state.setdefault("packets", []).append(packet)
            audit(state, "packet filed", result["label"] + ", score " + str(match["score"]) + ".")
            save_state(state)
            self.send_json({"ok": True, "packet": packet, "desk": desk_counts(state)})
            return

        self.send_json({"error": "not found"}, 404)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("Sealed Introductions listening on port " + str(port))
    server.serve_forever()


if __name__ == "__main__":
    main()
