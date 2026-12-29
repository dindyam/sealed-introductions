import json
import os
import re
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


def gateway_url():
    return os.environ.get("BOX_GATEWAY_URL") or os.environ.get("SPRITES_BOX_GATEWAY_URL") or ""


def gateway_allowed(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "https" and parsed.netloc:
        return True
    if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1", "sprite.internal"):
        return True
    return False


def safe_filename(filename):
    name = Path(str(filename or "packet.txt")).name
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    return name[:120] or "packet.txt"


def connector_status():
    url = gateway_url()
    if url and not gateway_allowed(url):
        return {
            "connector": "Box",
            "configured": False,
            "mode": "gateway blocked",
            "detail": "Box gateway URL is not allowed, use https or local http for lab work.",
        }
    if url:
        return {
            "connector": "Box",
            "configured": True,
            "mode": "gateway",
            "detail": "Box gateway URL is set in the environment, credential stays with the connector.",
        }
    return {
        "connector": "Box",
        "configured": False,
        "mode": "local fallback",
        "detail": "Box gateway URL is not set yet, packets save locally and are labeled local packet saved.",
    }


def upload_packet(packet_text, filename, local_dir):
    filename = safe_filename(filename)
    url = gateway_url()
    if url and not gateway_allowed(url):
        return {
            "ok": False,
            "mode": "gateway blocked",
            "label": "Box upload failed",
            "file_id": "",
            "error": "Box gateway URL is not allowed.",
        }
    if not url:
        local_dir = Path(local_dir)
        local_dir.mkdir(parents=True, exist_ok=True)
        path = local_dir / filename
        path.write_text(packet_text, encoding="utf-8")
        return {
            "ok": True,
            "mode": "local fallback",
            "label": "local packet saved",
            "file_id": "",
            "path": str(path),
        }

    boundary = "sealed" + uuid.uuid4().hex
    attributes = json.dumps({"name": filename, "parent": {"id": "0"}})
    body = b""
    body += ("--" + boundary + "\r\n").encode()
    body += b'Content-Disposition: form-data; name="attributes"\r\n\r\n'
    body += attributes.encode() + b"\r\n"
    body += ("--" + boundary + "\r\n").encode()
    body += ('Content-Disposition: form-data; name="file"; filename="' + filename + '"\r\n').encode()
    body += b"Content-Type: text/plain\r\n\r\n"
    body += packet_text.encode("utf-8") + b"\r\n"
    body += ("--" + boundary + "--\r\n").encode()

    endpoint = url.rstrip("/") + "/upload/files/content"
    request = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read().decode("utf-8", "replace")
    except Exception:
        return {
            "ok": False,
            "mode": "gateway",
            "label": "Box upload failed",
            "file_id": "",
            "error": "Box gateway request failed.",
        }

    file_id = ""
    try:
        parsed = json.loads(payload)
        entries = parsed.get("entries") or []
        if entries:
            file_id = str(entries[0].get("id", ""))
        file_id = file_id or str(parsed.get("id", ""))
    except json.JSONDecodeError:
        file_id = ""

    if not file_id:
        return {
            "ok": False,
            "mode": "gateway",
            "label": "Box upload failed",
            "file_id": "",
            "error": "Box gateway response had no file id, no packet claimed.",
        }
    return {
        "ok": True,
        "mode": "gateway",
        "label": "Box packet filed",
        "file_id": file_id,
    }
