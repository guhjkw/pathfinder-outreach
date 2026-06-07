"""
Pathfinder Outreach Agent — System Test
Runs 4 isolated checks. Does NOT send to real leads.
"""

import os
import sys
import requests
import resend
from bs4 import BeautifulSoup
from pyairtable import Api
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
AIRTABLE_TOKEN    = os.getenv("AIRTABLE_TOKEN", "")
AIRTABLE_BASE_ID  = os.getenv("AIRTABLE_BASE_ID", "")
TABLE_ECOMMERCE   = os.getenv("TABLE_ECOMMERCE", "")
RESEND_API_KEY    = os.getenv("RESEND_API_KEY", "")
FROM_EMAIL        = os.getenv("FROM_EMAIL", "")
FROM_NAME         = os.getenv("FROM_NAME", "")
CALENDLY_LINK     = os.getenv("CALENDLY_LINK", "")

results = {"Airtable": False, "Scraper": False, "Claude AI": False, "Resend": False}


# ── Test 1: Airtable ──────────────────────────────────────────────────────────
print("\n" + "─" * 50)
print("TEST 1 — Airtable Connection")
print("─" * 50)
try:
    api   = Api(AIRTABLE_TOKEN)
    table = api.table(AIRTABLE_BASE_ID, TABLE_ECOMMERCE)
    rows  = table.all(max_records=3)

    if not rows:
        print("⚠️  Connected but E-Commerce table has no records yet.")
        print("   Add some leads to Airtable, then re-run this test.")
        results["Airtable"] = True   # connection succeeded
    else:
        for r in rows:
            f = r.get("fields", {})
            name    = (f.get("Company name") or f.get("Company Name") or f.get("Name") or f.get("Business Name") or "—")
            email1  = f.get("Email 1", "—")
            website = f.get("Website", "—")
            print(f"  Company : {name}")
            print(f"  Email 1 : {email1}")
            print(f"  Website : {website}")
            print()
        results["Airtable"] = True
        print("✅ Airtable: Connected and reading records.")
except Exception as e:
    print(f"❌ Airtable FAILED: {e}")
    print("   Fix: check AIRTABLE_TOKEN and AIRTABLE_BASE_ID in .env")


# ── Test 2: Website Scraper ───────────────────────────────────────────────────
print("\n" + "─" * 50)
print("TEST 2 — Website Scraper")
print("─" * 50)
try:
    url = "https://pathfinderautomationsolutions.com"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    resp = requests.get(url, timeout=10, headers=headers)
    soup = BeautifulSoup(resp.text, "lxml")

    parts = []
    if soup.title and soup.title.string:
        parts.append(f"Title: {soup.title.string.strip()}")
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        parts.append(f"Meta: {meta['content'][:120].strip()}")
    h1 = soup.find("h1")
    if h1:
        parts.append(f"H1: {h1.get_text(strip=True)[:120]}")
    count = 0
    for p in soup.find_all("p"):
        text = p.get_text(separator=" ", strip=True)
        if len(text) > 50:
            parts.append(f"P: {text[:120]}")
            count += 1
            if count >= 2:
                break

    if parts:
        for part in parts:
            print(f"  {part}")
        results["Scraper"] = True
        print("\n✅ Scraper: Returning clean readable content.")
    else:
        print("⚠️  Page loaded but no extractable content found.")
        results["Scraper"] = True
except Exception as e:
    print(f"❌ Scraper FAILED: {e}")
    print("   Fix: check internet connection / lxml installation.")


# ── Test 3: Claude AI ─────────────────────────────────────────────────────────
print("\n" + "─" * 50)
print("TEST 3 — Claude AI Email Writer")
print("─" * 50)

if "PASTE_YOUR_NEW_KEY_HERE" in ANTHROPIC_API_KEY or not ANTHROPIC_API_KEY:
    print("⚠️  ANTHROPIC_API_KEY is still the placeholder.")
    print("   Fix: open .env and replace 'sk-ant-api03-PASTE_YOUR_NEW_KEY_HERE'")
    print("        with your real key from console.anthropic.com")
else:
    try:
        import anthropic

        claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

        fake_lead = {
            "company":     "Sunrise Bakery",
            "category":    "Food & Beverage",
            "description": "Artisan bakery in Austin Texas specialising in sourdough and custom cakes",
            "context":     "We bake fresh bread daily using traditional methods. Order online or visit us.",
            "table":       "E-Commerce",
        }

        # Subject
        subj_msg = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=50,
            messages=[{
                "role": "user",
                "content": (
                    f"Write one cold email subject line for {fake_lead['company']}.\n"
                    "Style: conversational, under 8 words, no punctuation at end, no exclamation marks, no emoji.\n"
                    "Return ONLY the subject line, nothing else."
                ),
            }],
        )
        subject = subj_msg.content[0].text.strip()

        # Body
        body_msg = claude.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            system=(
                "You are Taiwo from Pathfinder Automation Solutions, an AI automation agency. "
                "You write cold emails that feel genuinely personal and researched. "
                "Never sound like a template. Be direct, specific, and human."
            ),
            messages=[{
                "role": "user",
                "content": (
                    f"Write a short cold email to this business about automation.\n\n"
                    f"Company: {fake_lead['company']}\n"
                    f"Category: {fake_lead['category']}\n"
                    f"Description: {fake_lead['description']}\n"
                    f"Website content: {fake_lead['context']}\n\n"
                    f"Rules: 80-100 words, specific opener, one automation pain point, "
                    f"ask for 15-min call. End with:\n\n"
                    f"Best,\nTaiwo\nPathfinder Automation Solutions\n"
                    f"pathfinderautomationsolutions.com\n\n"
                    f"P.S. Book a free 15-min call: {CALENDLY_LINK}\n\n"
                    "Return ONLY the email body."
                ),
            }],
        )
        body = body_msg.content[0].text.strip()

        print(f"  Subject : {subject}")
        print(f"\n  Body:\n")
        for line in body.split("\n"):
            print(f"  {line}")

        results["Claude AI"] = True
        print("\n✅ Claude AI: Generating emails correctly.")
    except Exception as e:
        print(f"❌ Claude AI FAILED: {e}")
        print("   Fix: verify ANTHROPIC_API_KEY in .env is valid.")


# ── Test 4: Resend ────────────────────────────────────────────────────────────
print("\n" + "─" * 50)
print("TEST 4 — Resend Email Delivery")
print("─" * 50)
try:
    resend.api_key = RESEND_API_KEY

    params = {
        "from":     f"{FROM_NAME} <{FROM_EMAIL}>",
        "to":       ["Taiwo@pathfinderautomationsolutions.com"],
        "subject":  "Outreach Agent Test — ignore this",
        "html":     (
            '<div style="font-family:Arial,sans-serif;font-size:15px;'
            'line-height:1.6;color:#222;max-width:600px;">'
            "Agent is working correctly. Test complete."
            "</div>"
        ),
        "text":     "Agent is working correctly. Test complete.",
        "reply_to": "Taiwo@pathfinderautomationsolutions.com",
    }

    response = resend.Emails.send(params)
    print(f"  Response: {response}")
    results["Resend"] = True
    print("✅ Resend: Test email sent successfully.")
except Exception as e:
    print(f"❌ Resend FAILED: {e}")
    print("   Fix: check RESEND_API_KEY in .env")


# ── Summary ───────────────────────────────────────────────────────────────────
print("\n" + "━" * 25)
all_pass = all(results.values())

for service, passed in results.items():
    icon = "✅" if passed else "❌"
    print(f"{icon} {service}: {'Connected' if passed else 'FAILED'}")

print()
if all_pass:
    print("✅ ALL SYSTEMS READY")
    print("✅ Airtable: Connected")
    print("✅ Website scraper: Working")
    print("✅ Claude AI: Working")
    print("✅ Resend: Connected")
    print("Run python outreach.py to send today's 100 emails")
else:
    missing = [k for k, v in results.items() if not v]
    print(f"⚠️  Fix the failing tests above, then re-run: python test.py")
    print(f"   Failing: {', '.join(missing)}")
print("━" * 25 + "\n")
