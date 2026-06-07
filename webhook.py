import os
from fastapi import FastAPI, Request
from pyairtable import Api
from datetime import date
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

AIRTABLE_TOKEN   = os.getenv("AIRTABLE_TOKEN")
AIRTABLE_BASE_ID = os.getenv("AIRTABLE_BASE_ID")
TABLE_ECOMMERCE  = os.getenv("TABLE_ECOMMERCE")
TABLE_SAAS       = os.getenv("TABLE_SAAS")
TABLE_AGENCIES   = os.getenv("TABLE_AGENCIES")

airtable = Api(AIRTABLE_TOKEN)

# Pre-build table references so we don't reconstruct per request
_tables = [
    (airtable.table(AIRTABLE_BASE_ID, TABLE_ECOMMERCE), "E-Commerce"),
    (airtable.table(AIRTABLE_BASE_ID, TABLE_SAAS),      "SaaS"),
    (airtable.table(AIRTABLE_BASE_ID, TABLE_AGENCIES),  "Digital Agencies"),
]


def find_record(record_id: str):
    """Return (table_obj, table_name, record) for the given Airtable record ID."""
    for table_obj, table_name in _tables:
        try:
            record = table_obj.get(record_id)
            if record:
                return table_obj, table_name, record
        except Exception:
            pass
    return None, None, None


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(request: Request):
    try:
        payload    = await request.json()
        event_type = payload.get("type", "")
        data       = payload.get("data", {})

        today = date.today().strftime("%Y-%m-%d")

        # Parse tags array → dict
        raw_tags   = data.get("tags", [])
        tags       = {t["name"]: t["value"] for t in raw_tags if isinstance(t, dict)}
        lead_id    = tags.get("lead_id", "")
        company    = tags.get("company", "Unknown")

        to_list    = data.get("to", [])
        email_addr = to_list[0] if to_list else data.get("email", "")

        # ── email.opened ───────────────────────────────────────────────────
        if event_type == "email.opened":
            if lead_id:
                table_obj, _, _ = find_record(lead_id)
                if table_obj:
                    table_obj.update(lead_id, {
                        "Email Opened":      True,
                        "Email Opened Date": today,
                        "Outreach Status":   "Opened",
                    })
            print(f"👁  [OPENED]    {company}")

        # ── email.clicked ──────────────────────────────────────────────────
        elif event_type == "email.clicked":
            if lead_id:
                table_obj, _, _ = find_record(lead_id)
                if table_obj:
                    table_obj.update(lead_id, {
                        "Link Clicked":    True,
                        "Outreach Status": "Clicked",
                    })
            print(f"🔗 [CLICKED]   {company}")

        # ── email.bounced ──────────────────────────────────────────────────
        elif event_type == "email.bounced":
            if lead_id:
                table_obj, _, _ = find_record(lead_id)
                if table_obj:
                    table_obj.update(lead_id, {"Outreach Status": "Bounced"})
            print(f"⚠️  [BOUNCED]   {email_addr}")

        # ── email.complained ───────────────────────────────────────────────
        elif event_type == "email.complained":
            if lead_id:
                table_obj, _, _ = find_record(lead_id)
                if table_obj:
                    table_obj.update(lead_id, {"Outreach Status": "Unsubscribed"})
            print(f"🚫 [COMPLAINT] {email_addr}")

    except Exception as e:
        print(f"Webhook error: {e}")

    return {"status": "ok"}


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
