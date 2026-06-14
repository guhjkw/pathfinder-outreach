import os
import re
import time
import random
import requests
import anthropic
import resend
from datetime import date
from bs4 import BeautifulSoup
from pyairtable import Api
from dotenv import load_dotenv

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
AIRTABLE_TOKEN    = os.getenv("AIRTABLE_TOKEN")
AIRTABLE_BASE_ID  = os.getenv("AIRTABLE_BASE_ID")
TABLE_ECOMMERCE   = os.getenv("TABLE_ECOMMERCE")
TABLE_SAAS        = os.getenv("TABLE_SAAS")
TABLE_AGENCIES    = os.getenv("TABLE_AGENCIES")
RESEND_API_KEY    = os.getenv("RESEND_API_KEY")
FROM_EMAIL        = os.getenv("FROM_EMAIL")
FROM_NAME         = os.getenv("FROM_NAME")
REPLY_TO          = os.getenv("REPLY_TO")
CALENDLY_LINK     = os.getenv("CALENDLY_LINK")
DAILY_LIMIT       = int(os.getenv("DAILY_LIMIT", "100"))

resend.api_key = RESEND_API_KEY
claude    = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
airtable  = Api(AIRTABLE_TOKEN)
LOG_FILE  = "sent_log.txt"

# ── Helpers ───────────────────────────────────────────────────────────────────

def clean_tag(value: str) -> str:
    return re.sub(r'[^a-zA-Z0-9_-]', '-', str(value))[:50]

def log(table_name: str, company: str, email: str, status: str, subject: str = ""):
    ts   = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] | {table_name} | {company} | {email} | {status}"
    if subject:
        line += f" | Subject: {subject}"
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_company_name(fields: dict) -> str:
    for key in ("Company name", "Company Name", "Name", "Business Name", "Company"):
        val = fields.get(key, "").strip()
        if val:
            return val
    return "Unknown Company"


def get_first_email(fields: dict) -> str:
    for i in range(1, 5):
        email = fields.get(f"Email {i}", "").strip()
        if email:
            return email
    return ""


def scrape_website(url: str) -> str:
    """Return up to 800 chars of readable content from a URL, or empty string on failure."""
    if not url:
        return ""
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }
        resp = requests.get(url.strip(), timeout=10, headers=headers)
        soup = BeautifulSoup(resp.text, "lxml")

        parts = []

        # <title>
        if soup.title and soup.title.string:
            parts.append(soup.title.string.strip())

        # <meta name="description">
        meta = soup.find("meta", attrs={"name": "description"})
        if meta and meta.get("content"):
            parts.append(meta["content"].strip())

        # First <h1>
        h1 = soup.find("h1")
        if h1:
            text = h1.get_text(separator=" ", strip=True)
            if text:
                parts.append(text)

        # First 3 <p> tags with >50 chars
        count = 0
        for p in soup.find_all("p"):
            text = p.get_text(separator=" ", strip=True)
            if len(text) > 50:
                parts.append(text)
                count += 1
                if count >= 3:
                    break

        content = " | ".join(parts)
        return content[:800]
    except Exception:
        return ""


def _closing_cta(company_name: str, table_name: str) -> str:
    if table_name == "E-Commerce":
        return f"Would it be worth a quick conversation about where this could fit for {company_name}?"
    elif table_name == "SaaS":
        return f"Is this something worth exploring for {company_name} this quarter?"
    else:  # Digital Agencies
        return f"Open to a quick chat about what this could look like for {company_name}?"


def generate_email_body(
    company_name: str,
    category: str,
    description: str,
    scraped_content: str,
    table_name: str,
) -> str:
    context = scraped_content or description or "No website content available."
    cta = _closing_cta(company_name, table_name)

    system_prompt = (
        "You are Taiwo from Pathfinder Automation Solutions, an AI automation agency. "
        "You write cold emails that feel genuinely personal and researched. "
        "Never sound like a template. Be direct, specific, and human. "
        "You have actually looked at their website before writing."
    )

    user_prompt = f"""Write a short cold email to this business about how automation could help them.

Company name: {company_name}
Industry category: {category}
What they do: {description}
Website content: {context}
Lead source table: {table_name}

STRICT RULES:
- Body must be 80-100 words maximum
- First sentence references something SPECIFIC from their website or description, not a generic opener
- Name ONE specific automation that solves a real pain in their exact type of business:
  * E-Commerce: order follow-ups, abandoned cart, review requests, inventory alerts
  * SaaS: trial conversion, onboarding sequences, churn alerts, customer check-ins
  * Digital Agency: client reporting, proposal follow-ups, lead gen outreach, project updates
- Never use: excited, leverage, synergy, cutting-edge, game-changing, revolutionary, innovative, seamless
- Never say AI more than once
- Sound like a human who spent 5 minutes on their website, not a robot
- NO links, NO URLs, NO P.S. line anywhere in the email
- Close with EXACTLY this (copy it character for character, no additions):

{cta}

Best,
Taiwo
Pathfinder Automation Solutions

Return ONLY the email body text, nothing else."""

    message = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=400,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return message.content[0].text.strip()


def generate_subject(company_name: str) -> str:
    user_prompt = f"""Write one cold email subject line for {company_name}.
Style: conversational, under 8 words, no punctuation at end, no exclamation marks, no emoji.
Good examples:
- Quick question for {company_name}
- Noticed something about {company_name}
- {company_name} — 15 mins this week?
- Something that might help {company_name}
- For the team at {company_name}
Return ONLY the subject line, nothing else."""

    message = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=50,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return message.content[0].text.strip()


def send_email(
    email_address: str,
    subject: str,
    body: str,
    record_id: str,
    table_name: str,
    company_name: str,
) -> bool:
    html_body = body.replace("\n", "<br>")
    html = (
        '<div style="font-family:Arial,sans-serif;font-size:15px;'
        'line-height:1.6;color:#222;max-width:600px;">'
        + html_body
        + "</div>"
    )

    params = {
        "from": f"{FROM_NAME} <{FROM_EMAIL}>",
        "to": [email_address],
        "subject": subject,
        "html": html,
        "text": body,
        "reply_to": REPLY_TO,
        "tags": [
            {"name": "lead_id",    "value": str(record_id)},
            {"name": "table_name", "value": table_name},
            {"name": "company",    "value": clean_tag(company_name)},
        ],
    }

    resend.Emails.send(params)
    return True


def update_airtable_sent(table_obj, record_id: str) -> bool:
    today = date.today().strftime("%Y-%m-%d")
    table_obj.update(record_id, {
        "Outreach Status": "Emailed",
        "Email Sent Date": today,
    })
    refreshed    = table_obj.get(record_id)
    after_status = refreshed["fields"].get("Outreach Status", "")
    after_date   = refreshed["fields"].get("Email Sent Date", "")
    return after_status == "Emailed" and after_date == today


def fetch_leads(table_obj, table_name: str) -> list:
    formula = (
        "NOT(OR("
        "{Outreach Status}='Emailed',"
        "{Outreach Status}='Bounced',"
        "{Outreach Status}='Unsubscribed'"
        "))"
    )
    try:
        return table_obj.all(formula=formula)
    except Exception:
        # Fallback: fetch all and let Python filter
        return table_obj.all()


def is_already_emailed(table_obj, record_id: str) -> bool:
    """Live Airtable lookup — returns True if this record is already Emailed."""
    try:
        record = table_obj.get(record_id)
        status = record.get("fields", {}).get("Outreach Status", "").strip()
        return status == "Emailed"
    except Exception:
        return False


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    table_configs = [
        (airtable.table(AIRTABLE_BASE_ID, TABLE_ECOMMERCE), "E-Commerce"),
        (airtable.table(AIRTABLE_BASE_ID, TABLE_SAAS),      "SaaS"),
        (airtable.table(AIRTABLE_BASE_ID, TABLE_AGENCIES),  "Digital Agencies"),
    ]

    # ── Fetch all leads ────────────────────────────────────────────────────────
    all_leads = []
    for table_obj, table_name in table_configs:
        try:
            records = fetch_leads(table_obj, table_name)
            all_leads.extend((r, table_obj, table_name) for r in records)
            print(f"📋 {table_name}: {len(records)} leads fetched")
        except Exception as e:
            print(f"❌ Airtable read error for {table_name}: {e}")
            print("   Fix: check your AIRTABLE_TOKEN and table IDs in .env")
            return

    print(f"\n📊 Total leads to process: {len(all_leads)}")
    print(f"🎯 Daily limit: {DAILY_LIMIT}\n")

    sent   = 0
    failed = 0

    for record, table_obj, table_name in all_leads:
        if sent >= DAILY_LIMIT:
            break

        fields     = record.get("fields", {})
        record_id  = record["id"]

        # ── Guard: skip already-processed statuses (in-memory) ────────────
        status = fields.get("Outreach Status", "").strip()
        if status in ("Emailed", "Bounced", "Unsubscribed"):
            continue

        # ── Guard: live Airtable check to prevent duplicates ───────────────
        if is_already_emailed(table_obj, record_id):
            company_name = get_company_name(fields)
            print(f"⏭  Already emailed: {company_name}")
            continue

        # ── Find email ─────────────────────────────────────────────────────
        email_address = get_first_email(fields)
        if not email_address:
            continue

        company_name = get_company_name(fields)
        description  = (
            fields.get("Description", "")
            or fields.get("Notes", "")
            or ""
        ).strip()
        category = (
            fields.get("Category", "")
            or fields.get("Industry", "")
            or table_name
        ).strip()

        # ── Scrape website ─────────────────────────────────────────────────
        website = fields.get("Website", "").strip()
        scraped_content = scrape_website(website) if website else ""
        if not scraped_content:
            scraped_content = description   # fallback

        # ── Generate email with Claude ─────────────────────────────────────
        try:
            body    = generate_email_body(company_name, category, description, scraped_content, table_name)
            subject = generate_subject(company_name)
        except Exception as e:
            failed += 1
            msg = f"FAILED | Claude error: {e}"
            log(table_name, company_name, email_address, msg)
            print(f"❌ [{sent + failed}/{DAILY_LIMIT}] {company_name} — FAILED: Claude error")
            continue

        # ── Send via Resend ────────────────────────────────────────────────
        try:
            send_email(email_address, subject, body, record_id, table_name, company_name)
            sent += 1
            log(table_name, company_name, email_address, "SENT", subject)
            print(f"✅ [{sent}/{DAILY_LIMIT}] {company_name} — {email_address}")
        except Exception as e:
            failed += 1
            msg = f"FAILED | Resend error: {e}"
            log(table_name, company_name, email_address, msg)
            print(f"❌ [{sent + failed}/{DAILY_LIMIT}] {company_name} — FAILED: {e}")
            continue   # do NOT update Airtable on send failure

        # ── Update Airtable ────────────────────────────────────────────────
        try:
            persisted = update_airtable_sent(table_obj, record_id)
            if persisted:
                today_str = date.today().strftime("%Y-%m-%d")
                print(f"✅ AIRTABLE SUCCESS: {company_name} (record={record_id}) — Emailed / {today_str}")
                log(table_name, company_name, email_address, "Airtable update OK")
            else:
                print(f"❌ AIRTABLE FAILURE: {company_name} (record={record_id}) — update did not persist after read-back")
                log(table_name, company_name, email_address, "AIRTABLE FAILURE: update did not persist after read-back")
        except Exception as e:
            err = str(e)
            print(f"❌ AIRTABLE FAILURE: {company_name} (record={record_id}) — ERROR: {err}")
            log(table_name, company_name, email_address, f"AIRTABLE FAILURE: {err}")

        # ── Rate limit ─────────────────────────────────────────────────────
        if sent < DAILY_LIMIT:
            wait = random.randint(45, 75)
            time.sleep(wait)

    # ── Summary ────────────────────────────────────────────────────────────────
    print(f"\n{'━' * 25}")
    print(f"✅ DONE — {sent} emails sent today")
    print(f"✅ Successful: {sent}")
    print(f"❌ Failed: {failed}")
    print(f"📋 Full log: {LOG_FILE}")
    print(f"{'━' * 25}")


if __name__ == "__main__":
    main()
