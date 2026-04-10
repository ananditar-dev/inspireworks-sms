"""
InspireWorks — SMS Customer Support Demo
Plivo SMS API: two-way SMS with keyword branching
"""

import os, uuid, logging
from datetime import datetime
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import plivo
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("sms")

client = plivo.RestClient(
    auth_id=os.getenv("PLIVO_AUTH_ID"),
    auth_token=os.getenv("PLIVO_AUTH_TOKEN")
)
PLIVO_NUMBER = os.getenv("PLIVO_NUMBER")   # Your SMS-enabled Plivo number

app = FastAPI(title="InspireWorks SMS Demo")
app.mount("/static", StaticFiles(directory="static"), name="static")

# ── Session store: phone → { ref_id, status, history } ──
sessions: dict = {}
sms_log: list  = []


# ── Helper: send SMS + log it ─────────────────────────────────────────────────
def send_sms(to: str, body: str, direction: str = "outbound") -> dict:
    try:
        response = client.messages.create(
            src=PLIVO_NUMBER,
            dst=to,
            text=body
        )
        entry = {
            "ts":        datetime.utcnow().isoformat(),
            "direction": direction,
            "to":        to,
            "from_":     PLIVO_NUMBER,
            "body":      body,
            "uuid":      getattr(response, "message_uuid", ["—"])[0] if hasattr(response, "message_uuid") else "—",
            "status":    "sent",
        }
        sms_log.append(entry)
        log.info(f"[SMS ↑] To={to} | {body[:60]}")
        return entry
    except Exception as e:
        log.error(f"SMS send error: {e}")
        return {"status": "error", "error": str(e)}


# ── Dashboard ─────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return Path("static/index.html").read_text()


# ── 1. SEND INITIAL SUPPORT SMS ───────────────────────────────────────────────
@app.post("/send")
async def send_initial(request: Request):
    body   = await request.json()
    phone  = body.get("phone", "").strip()
    issue  = body.get("issue", "your recent inquiry").strip()

    if not phone:
        return JSONResponse({"error": "Phone number is required"}, status_code=400)
    if not phone.startswith("+"):
        return JSONResponse({"error": "Phone must include country code e.g. +91..."}, status_code=400)

    # Generate reference ID
    ref_id = "IW-" + uuid.uuid4().hex[:6].upper()

    # Store session
    sessions[phone] = {
        "ref_id":    ref_id,
        "phone":     phone,
        "issue":     issue,
        "status":    "open",
        "started_at": datetime.utcnow().isoformat(),
        "history":   [],
    }

    # Send initial SMS
    msg = (
        f"Hi! We've received your support request regarding '{issue}'. "
        f"Your reference ID is {ref_id}.\n\n"
        f"Reply with:\n"
        f"1 - Ticket status\n"
        f"2 - Request a callback\n"
        f"3 - Close this request"
    )
    result = send_sms(phone, msg)
    sessions[phone]["history"].append({"direction": "out", "body": msg, "ts": datetime.utcnow().isoformat()})

    log.info(f"[Session] {ref_id} opened for {phone}")
    return JSONResponse({"ref_id": ref_id, "phone": phone, "status": "sent", "message_uuid": result.get("uuid")})


# ── 2. INBOUND WEBHOOK — Plivo calls this when customer replies ───────────────
@app.post("/inbound")
async def inbound(request: Request):
    form    = dict(await request.form())
    from_   = form.get("From", "")
    to_     = form.get("To", "")
    body    = form.get("Text", "").strip()
    msg_uuid = form.get("MessageUUID", "—")

    log.info(f"[SMS ↓] From={from_} | Text='{body}' | UUID={msg_uuid}")

    # Log inbound
    sms_log.append({
        "ts":        datetime.utcnow().isoformat(),
        "direction": "inbound",
        "from_":     from_,
        "to":        to_,
        "body":      body,
        "uuid":      msg_uuid,
        "status":    "received",
    })

    session = sessions.get(from_)
    ref_id  = session["ref_id"] if session else "N/A"
    sessions[from_]["history"].append({"direction": "in", "body": body, "ts": datetime.utcnow().isoformat()}) if session else None

    # ── Keyword branching ──
    keyword = body.strip()

    if keyword == "1":
        reply = (
            f"[{ref_id}] Your request is currently being reviewed by our support team. "
            f"We'll update you within 24 hours."
        )

    elif keyword == "2":
        reply = (
            f"[{ref_id}] A callback has been requested. "
            f"Our team will contact you shortly on this number."
        )

    elif keyword == "3":
        reply = (
            f"[{ref_id}] Your support request has been marked for closure. "
            f"Reply HELP if this was a mistake."
        )
        if session:
            sessions[from_]["status"] = "closed"

    elif keyword.upper() == "HELP" and session and session.get("status") == "closed":
        reply = (
            f"[{ref_id}] No problem! Your request has been reopened. "
            f"Reply 1 for status, 2 for callback, or 3 to close again."
        )
        sessions[from_]["status"] = "open"

    else:
        # ── Invalid reply ──
        reply = (
            f"Invalid response. "
            f"Reply 1 for status, 2 for callback, or 3 to close your request."
        )

    send_sms(from_, reply, direction="outbound")
    if session:
        sessions[from_]["history"].append({"direction": "out", "body": reply, "ts": datetime.utcnow().isoformat()})

    return PlainTextResponse("", status_code=200)


# ── 3. GET SESSION STATE ──────────────────────────────────────────────────────
@app.get("/session/{phone}")
async def get_session(phone: str):
    s = sessions.get(phone) or sessions.get("+" + phone)
    if not s:
        return JSONResponse({"error": "Session not found"}, status_code=404)
    return JSONResponse(s)


# ── 4. LOGS + HEALTH ─────────────────────────────────────────────────────────
@app.get("/logs")
async def get_logs():
    return JSONResponse({"total": len(sms_log), "messages": sms_log})

@app.get("/sessions")
async def get_sessions():
    return JSONResponse({"total": len(sessions), "sessions": list(sessions.values())})

@app.get("/health")
async def health():
    return {"status": "ok", "active_sessions": len(sessions), "sms_sent": len([m for m in sms_log if m["direction"] == "outbound"])}
