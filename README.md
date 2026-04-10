# InspireWorks SMS Notification System
> Two-way SMS customer support demo built with Plivo SMS API + FastAPI

## Overview

InspireWorks is a demo SMS notification system that shows Plivo's SMS API capabilities:
- Sends an outbound SMS to a customer with a reference ID and keyword menu
- Handles inbound replies (1/2/3/HELP) with branching logic
- Logs full conversation history per session
- Live dashboard with chat bubble UI and SMS log table

---

## Architecture

```
Dashboard (localhost:8002)
      ↓  POST /send
 FastAPI App
      ↓  client.messages.create()
 Plivo API
      ↓  SMS delivered
 Customer's Phone
      ↓  Customer replies 1/2/3
 Plivo receives inbound SMS
      ↓  POST to message_url (ngrok → /inbound)
 FastAPI /inbound webhook
      ↓  keyword branching
 Auto-response SMS fired back to customer
```

---

## Prerequisites

- Python 3.9+
- A [Plivo account](https://console.plivo.com) with an SMS-enabled number
- [ngrok](https://ngrok.com) for exposing localhost to Plivo

---

## Setup

### 1. Clone & install dependencies

```bash
git clone https://github.com/YOUR_USERNAME/inspireworks-sms.git
cd inspireworks-sms
pip install -r requirements.txt
```

### 2. Configure environment variables

Create a `.env` file in the project root:

```env
PLIVO_AUTH_ID=your_auth_id_here
PLIVO_AUTH_TOKEN=your_auth_token_here
PLIVO_NUMBER=+1XXXXXXXXXX        # Your SMS-enabled Plivo number
BASE_URL=https://xxxx.ngrok-free.app  # Your ngrok public URL
```

Get your Auth ID and Token from [Plivo Console → Overview](https://console.plivo.com/dashboard/).

### 3. Start the server

```bash
uvicorn app:app --port 8002 --reload
```

### 4. Start ngrok

```bash
ngrok http 8002
```

Copy the HTTPS URL (e.g. `https://gleesome-mellowly-edwin.ngrok-free.dev`) and update `BASE_URL` in your `.env`.

### 5. Configure Plivo inbound webhook

1. Go to [Plivo Console](https://console.plivo.com) → **Build → Applications**
2. Create a new application or edit existing
3. Set **Message URL** to: `https://your-ngrok-url.ngrok-free.dev/inbound`
4. Set **Method** to: `POST`
5. Save and assign this application to your Plivo number under **Phone Numbers**

---

## Testing

### Send an outbound SMS

```bash
curl -X POST http://localhost:8002/send \
  -H "Content-Type: application/json" \
  -d '{"phone":"+1XXXXXXXXXX","issue":"order not delivered"}'
```

Response:
```json
{
  "ref_id": "IW-A3F291",
  "phone": "+1XXXXXXXXXX",
  "status": "sent",
  "message_uuid": "abc123..."
}
```

The customer receives:
```
Hi! We've received your support request regarding 'order not delivered'.
Your reference ID is IW-A3F291.

Reply with:
1 - Ticket status
2 - Request a callback
3 - Close this request
```

### Simulate inbound replies (without a real SMS)

```bash
# Reply "1" → Ticket status
curl -X POST http://localhost:8002/inbound \
  -d "From=%2B1XXXXXXXXXX&To=%2B1YYYYYYYYYY&Text=1"

# Reply "2" → Request callback
curl -X POST http://localhost:8002/inbound \
  -d "From=%2B1XXXXXXXXXX&To=%2B1YYYYYYYYYY&Text=2"

# Reply "3" → Close ticket
curl -X POST http://localhost:8002/inbound \
  -d "From=%2B1XXXXXXXXXX&To=%2B1YYYYYYYYYY&Text=3"

# Reply "HELP" → Reopen closed ticket
curl -X POST http://localhost:8002/inbound \
  -d "From=%2B1XXXXXXXXXX&To=%2B1YYYYYYYYYY&Text=HELP"
```

### Check session state

```bash
curl http://localhost:8002/session/+1XXXXXXXXXX
```

### View all sessions and SMS logs

```bash
curl http://localhost:8002/sessions
curl http://localhost:8002/logs
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/send` | Send initial support SMS to customer |
| `POST` | `/inbound` | Plivo webhook for inbound customer replies |
| `GET` | `/session/{phone}` | Get session state for a phone number |
| `GET` | `/sessions` | List all active sessions |
| `GET` | `/logs` | Full SMS log (all directions) |
| `GET` | `/health` | Health check |
| `GET` | `/` | Live dashboard UI |

---

## Keyword Branching Logic

| Customer Reply | Response |
|---------------|----------|
| `1` | Ticket status update |
| `2` | Callback request confirmed |
| `3` | Ticket closed |
| `HELP` | Reopens closed ticket |
| Anything else | Invalid reply message + menu shown again |

---

## Dashboard

Open `http://localhost:8002` in your browser:
- **Send SMS form** — trigger outbound messages
- **Session list** — all active sessions with status pills
- **Conversation view** — chat bubble UI per session
- **SMS log table** — full audit trail with direction, UUID, timestamps

---

## Project Structure

```
inspireworks-sms/
├── app.py              # FastAPI app — routes, session store, Plivo integration
├── static/
│   └── index.html      # Dashboard UI
├── requirements.txt    # Python dependencies
├── .env                # Environment variables (not committed)
└── README.md
```

---

## Edge Cases Handled

- **Invalid keyword** → graceful error + menu resent
- **Ticket reopened via HELP** → status flips back to open
- **Duplicate session** → overwrites with fresh ref ID
- **Empty issue description** → defaults to "your recent inquiry"
- **Plivo API failure** → caught, logged, doesn't crash server
- **No active session on inbound** → creates new session on the fly
