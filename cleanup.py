import requests
from datetime import date
from pyairtable import Api

RESEND_API_KEY = "re_ax8Vo989_7E2JvJEio6qBECorVpNGMP3o"
AIRTABLE_TOKEN = "patx5tZjjwgzWRmAf.a2ca36ac25dcd2ed8720f3255bfb726f33cf9aea184dbed69c8cf5ac1c75f616"
AIRTABLE_BASE_ID = "appBfPwJIsyrmm9xt"
TABLES = {
    "E-Commerce": "tblD60TtKoZbRQBgr",
    "SaaS":       "tblIEEJxtxgc6VrjJ",
    "Agencies":   "tblhT7yLoc5hOdgum",
}
TODAY = date.today().strftime("%Y-%m-%d")
HEADERS = {"Authorization": f"Bearer {RESEND_API_KEY}"}


def fetch_emails():
    batch1 = requests.get("https://api.resend.com/emails", headers=HEADERS,
                          params={"limit": 100, "offset": 0}, timeout=30).json()
    batch2 = requests.get("https://api.resend.com/emails", headers=HEADERS,
                          params={"limit": 100, "offset": 100}, timeout=30).json()
    batch3 = requests.get("https://api.resend.com/emails", headers=HEADERS,
                          params={"limit": 100, "offset": 200}, timeout=30).json()

    emails = []
    for batch in (batch1, batch2, batch3):
        records = batch if isinstance(batch, list) else batch.get("data", [])
        for r in records:
            to = r.get("to", [])
            if isinstance(to, list):
                emails.extend(addr.strip().lower() for addr in to if addr)
            elif isinstance(to, str):
                emails.append(to.strip().lower())

    return list(dict.fromkeys(emails))  # deduplicate


def build_index(airtable):
    index = {}
    for table_name, table_id in TABLES.items():
        table_obj = airtable.table(AIRTABLE_BASE_ID, table_id)
        for record in table_obj.all():
            fields = record["fields"]
            company = next((fields.get(k, "").strip() for k in
                            ("Company name", "Company Name", "Name", "Business Name", "Company")
                            if fields.get(k, "").strip()), "Unknown")
            for i in range(1, 5):
                email = fields.get(f"Email {i}", "").strip().lower()
                if email and email not in index:
                    index[email] = (table_obj, record["id"], company)
    return index


def main():
    print("Fetching emails from Resend...")
    emails = fetch_emails()
    print(f"Found {len(emails)} unique sent addresses\n")

    print("Loading Airtable records...")
    airtable = Api(AIRTABLE_TOKEN)
    index = build_index(airtable)
    print(f"Indexed {len(index)} email addresses from Airtable\n")

    marked = 0
    not_found = []

    for email in emails:
        if email in index:
            table_obj, record_id, company = index[email]
            table_obj.update(record_id, {"Outreach Status": "Emailed", "Email Sent Date": TODAY})
            print(f"✅ Marked: {company} ({email})")
            marked += 1
        else:
            print(f"⚠️  Not found: {email}")
            not_found.append(email)

    print(f"\n{'━' * 40}")
    print(f"Total sent emails from Resend:    {len(emails)}")
    print(f"Successfully marked in Airtable:  {marked}")
    print(f"Not found in Airtable:            {len(not_found)}")
    print(f"{'━' * 40}")


if __name__ == "__main__":
    main()
