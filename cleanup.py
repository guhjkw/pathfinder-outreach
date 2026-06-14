import os
import requests
from datetime import date
from pyairtable import Api
from dotenv import load_dotenv

load_dotenv()

RESEND_API_KEY   = os.getenv("RESEND_API_KEY")
AIRTABLE_TOKEN   = os.getenv("AIRTABLE_TOKEN")
AIRTABLE_BASE_ID = os.getenv("AIRTABLE_BASE_ID")
TABLES = {
    "E-Commerce": os.getenv("TABLE_ECOMMERCE"),
    "SaaS":       os.getenv("TABLE_SAAS"),
    "Agencies":   os.getenv("TABLE_AGENCIES"),
}
TODAY   = date.today().strftime("%Y-%m-%d")
HEADERS = {"Authorization": f"Bearer {RESEND_API_KEY}"}


def fetch_all_sent_emails() -> list[str]:
    """
    Pages through GET /emails with limit=100 until a page returns fewer
    than 100 results or we hit 10 pages (1 000-email hard stop).
    Returns a deduplicated list of lowercase recipient addresses.
    """
    all_emails: list[str] = []
    MAX_PAGES = 10
    LIMIT     = 100

    for page in range(MAX_PAGES):
        offset = page * LIMIT
        print(f"  Fetching Resend page {page + 1} (offset={offset})...")
        try:
            resp = requests.get(
                "https://api.resend.com/emails",
                headers=HEADERS,
                params={"limit": LIMIT, "offset": offset},
                timeout=30,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as e:
            print(f"  ❌ Resend API error on page {page + 1}: {e}")
            break

        records = payload if isinstance(payload, list) else payload.get("data", [])

        for r in records:
            to = r.get("to", [])
            if isinstance(to, list):
                all_emails.extend(addr.strip().lower() for addr in to if addr)
            elif isinstance(to, str):
                all_emails.append(to.strip().lower())

        print(f"     Got {len(records)} emails on this page (running total: {len(all_emails)})")

        if len(records) < LIMIT:
            print("  Reached end of Resend history.")
            break
    else:
        print(f"  ⚠️  Hit {MAX_PAGES}-page safety limit — stopping pagination.")

    # Deduplicate, preserve order
    return list(dict.fromkeys(all_emails))


def build_airtable_index(airtable: Api) -> dict:
    """
    Returns a dict mapping lowercase email → (table_obj, record_id, company, current_status)
    for every record across all three tables.
    """
    index: dict = {}
    for table_name, table_id in TABLES.items():
        if not table_id:
            print(f"  ⚠️  No table ID configured for {table_name} — skipping.")
            continue
        table_obj = airtable.table(AIRTABLE_BASE_ID, table_id)
        records   = table_obj.all()
        print(f"  {table_name}: {len(records)} records loaded")
        for record in records:
            fields  = record["fields"]
            company = next(
                (fields.get(k, "").strip()
                 for k in ("Company name", "Company Name", "Name", "Business Name", "Company")
                 if fields.get(k, "").strip()),
                "Unknown",
            )
            current_status = fields.get("Outreach Status", "").strip()
            for i in range(1, 5):
                email = fields.get(f"Email {i}", "").strip().lower()
                if email and email not in index:
                    index[email] = (table_obj, record["id"], company, current_status)
    return index


def main():
    print("=" * 60)
    print("CLEANUP: marking Resend-confirmed sends in Airtable")
    print("=" * 60)

    # ── Step 1: fetch all sent emails from Resend ─────────────────────────────
    print("\nFetching all sent emails from Resend...")
    sent_emails = fetch_all_sent_emails()
    print(f"\nTotal unique addresses sent to: {len(sent_emails)}\n")

    # ── Step 2: build Airtable index ──────────────────────────────────────────
    print("Loading Airtable records across all tables...")
    airtable = Api(AIRTABLE_TOKEN)
    index    = build_airtable_index(airtable)
    print(f"Total email addresses indexed from Airtable: {len(index)}\n")

    # ── Step 3: match and update ──────────────────────────────────────────────
    print("-" * 60)
    updated_count   = 0
    skipped_count   = 0
    not_found: list = []
    verify_failed: list = []

    for email in sent_emails:
        if email not in index:
            not_found.append(email)
            continue

        table_obj, record_id, company, current_status = index[email]

        if current_status == "Emailed":
            print(f"⏭  Already emailed: {company} ({email})")
            skipped_count += 1
            continue

        # ── Update ────────────────────────────────────────────────────────────
        try:
            table_obj.update(record_id, {
                "Outreach Status": "Emailed",
                "Email Sent Date": TODAY,
            })
        except Exception as e:
            sep = "=" * 60
            print()
            print(sep)
            print(f"❌❌❌ AIRTABLE UPDATE FAILED: {company} ({email})")
            print(f"    ERROR: {e}")
            print(sep)
            print()
            verify_failed.append((company, email, str(e)))
            continue

        # ── Verify update persisted ───────────────────────────────────────────
        try:
            refreshed       = table_obj.get(record_id)
            after_status    = refreshed["fields"].get("Outreach Status", "")
            after_date      = refreshed["fields"].get("Email Sent Date", "")
            persisted = (after_status == "Emailed" and after_date == TODAY)
        except Exception as e:
            print(f"  ⚠️  Could not verify {company}: {e}")
            persisted = False

        if persisted:
            print(f"✅ Marked: {company} - VERIFIED ({email})")
            updated_count += 1
        else:
            print(f"❌ UPDATE DID NOT PERSIST: {company} ({email})")
            print(f"   After read → Outreach Status={repr(after_status)}, Email Sent Date={repr(after_date)}")
            verify_failed.append((company, email, "update did not persist after read-back"))

    # ── Step 4: summary ───────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Total unique emails from Resend:  {len(sent_emails)}")
    print(f"Found in Airtable:                {len(sent_emails) - len(not_found)}")
    print(f"Already marked (skipped):         {skipped_count}")
    print(f"Updated and verified:             {updated_count}")
    print(f"Verification failed:              {len(verify_failed)}")
    print(f"Not found in Airtable:            {len(not_found)}")

    if verify_failed:
        print()
        print("❌ VERIFICATION FAILURES:")
        for company, email, reason in verify_failed:
            print(f"  {company} ({email}): {reason}")

    if not_found:
        print()
        print("⚠️  ADDRESSES NOT IN AIRTABLE:")
        for addr in not_found:
            print(f"  {addr}")

    print("=" * 60)


if __name__ == "__main__":
    main()
