# Pathfinder Outreach Agent

Automated cold-email system: reads leads from Airtable → scrapes their site → 
generates a personalised email with Claude → sends via Resend → logs everything.

---

## SECTION 1 — FIRST TIME SETUP

```bash
cd ~/pathfinder/outreach-agent
pip install -r requirements.txt
```

Then open `.env` and replace the placeholder Anthropic key:

```
ANTHROPIC_API_KEY=sk-ant-api03-PASTE_YOUR_NEW_KEY_HERE
```

Get your key at: https://console.anthropic.com/settings/keys

Run the test suite to confirm everything is wired up:

```bash
python test.py
```

---

## SECTION 2 — AIRTABLE FIELDS TO ADD MANUALLY

Add these fields to **all 3 tables** (E-Commerce, SaaS Startups, Digital Agencies):

| Field Name        | Field Type    | Notes                                                      |
|-------------------|---------------|------------------------------------------------------------|
| Outreach Status   | Single select | Options: New, Emailed, Opened, Clicked, Replied, Booked, Closed, Bounced, Unsubscribed |
| Email Sent Date   | Date          | ISO format                                                 |
| Email Opened      | Checkbox      |                                                            |
| Email Opened Date | Date          | ISO format                                                 |
| Email Used        | Single line   | Which of Email 1–4 was actually sent to                    |
| Link Clicked      | Checkbox      |                                                            |

Also confirm these fields exist (the script reads them):

- `Company Name` (or `Name`) — business name
- `Email 1`, `Email 2`, `Email 3`, `Email 4` — email addresses
- `Website` — full URL including https://
- `Description` — fallback if no website
- `Category` or `Industry` — used to pick the right automation angle

---

## SECTION 3 — SEND TODAY'S EMAILS

```bash
cd ~/pathfinder/outreach-agent
python outreach.py
```

The script will:
1. Fetch leads from all 3 tables (skipping Emailed / Bounced / Unsubscribed)
2. Scrape each website, generate a personalised email with Claude
3. Send via Resend, update Airtable, write to `sent_log.txt`
4. Wait 45–75 seconds between each send
5. Stop after 100 successful sends (configurable via `DAILY_LIMIT` in `.env`)

---

## SECTION 4 — GITHUB ACTIONS SETUP (FREE AUTO-SCHEDULE — RECOMMENDED)

GitHub Actions runs `outreach.py` automatically every weekday at 10 AM EST,
completely free. No server, no Railway account, no Mac needs to be on.

### Step 1 — Create a GitHub account

Go to [github.com](https://github.com) and sign up (free).

### Step 2 — Create a new private repository

- Click **+** (top right) → **New repository**
- Name: `pathfinder-outreach`
- Set to **Private** (keeps your code and lead data hidden)
- Do NOT initialise with a README
- Click **Create repository**

### Step 3 — Push this folder to GitHub

```bash
cd ~/pathfinder/outreach-agent
git init
git add .
git commit -m "initial setup"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/pathfinder-outreach.git
git push -u origin main
```

Replace `YOUR_USERNAME` with your actual GitHub username.

> `.env` is in `.gitignore` and will NOT be pushed — your keys stay local.

### Step 4 — Add your secrets to GitHub

In your GitHub repo → **Settings** → **Secrets and variables** → **Actions**
→ **New repository secret** — add each one:

| Secret name | Value (copy from your .env) |
|---|---|
| `ANTHROPIC_API_KEY` | your Anthropic key |
| `AIRTABLE_TOKEN` | your Airtable token |
| `AIRTABLE_BASE_ID` | `appBfPwJIsyrmm9xt` |
| `TABLE_ECOMMERCE` | `tblD60TtKoZbRQBgr` |
| `TABLE_SAAS` | `tblIEEJxtxgc6VrjJ` |
| `TABLE_AGENCIES` | `tblhT7yLoc5hOdgum` |
| `RESEND_API_KEY` | your Resend key |
| `FROM_EMAIL` | `Taiwo@pathfinderautomationsolutions.com` |
| `FROM_NAME` | `Taiwo \| Pathfinder Automation` |
| `REPLY_TO` | `Taiwo@pathfinderautomationsolutions.com` |
| `CALENDLY_LINK` | your Calendly URL |
| `DAILY_LIMIT` | `100` |

### Step 5 — Confirm the workflow is active

- Click the **Actions** tab in your repo
- You'll see **Daily Email Outreach** listed
- It runs automatically **Monday–Friday at 10 AM EST**
- To trigger it immediately: click **Run workflow** → **Run workflow**

### Step 6 — Download the log after each run

- Actions tab → click any completed run
- Scroll down to **Artifacts**
- Click `sent-log-N` to download `sent_log.txt`
- Shows every email sent, skipped, or failed with timestamps

---

## SECTION 4b — DEPLOY OUTREACH AGENT TO RAILWAY (ALTERNATIVE)

Railway will run `outreach.py` automatically every weekday at 10 AM EST.
No Mac needs to be on. No cron tab. Just deploy once and it runs forever.

### DEPLOY TO RAILWAY

**Step 1:** Go to [railway.app](https://railway.app) and create a free account.

**Step 2:** Install the Railway CLI:
```bash
npm install -g @railway/cli
```

**Step 3:** Deploy from your terminal:
```bash
cd ~/pathfinder/outreach-agent
railway login
railway init
railway up
```

**Step 4:** In the Railway dashboard, open your project → **Variables** → add every
variable from your `.env` file (one by one):
```
ANTHROPIC_API_KEY=...
AIRTABLE_TOKEN=...
AIRTABLE_BASE_ID=...
TABLE_ECOMMERCE=...
TABLE_SAAS=...
TABLE_AGENCIES=...
RESEND_API_KEY=...
FROM_EMAIL=...
FROM_NAME=...
REPLY_TO=...
CALENDLY_LINK=...
DAILY_LIMIT=100
```

**Step 5:** The cron schedule `0 14 * * 1-5` in `railway.json` means:
- Runs at **14:00 UTC = 10:00 AM EST** (UTC-4 in summer / EDT)
- **Monday through Friday only**
- Automatically skips weekends

**Step 6:** Check it ran — Railway dashboard → your project → **Deployments** tab.
Each run appears as a new deployment with full logs. You'll see the
`✅ [1/100] Company — email@domain.com` output in the logs.

> **Note on time zones:** EST is UTC-5 in winter (Nov–Mar), so update the cron
> to `0 15 * * 1-5` during those months if you want a strict 10 AM send.

---

## SECTION 5 — DEPLOY WEBHOOK TO RAILWAY (REAL-TIME TRACKING)

The webhook server (`webhook.py`) keeps Airtable updated in real-time when
leads open, click, bounce, or unsubscribe. Deploy it as a **separate Railway service**.

### Deploy steps

1. Push this folder to a GitHub repo (or use Railway CLI directly)
2. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub**
3. Select the repo and the `outreach-agent` folder as the root
4. Set your **start command** in Railway:
   ```
   uvicorn webhook:app --host 0.0.0.0 --port 8000
   ```
5. Add all environment variables from your `.env` file into the Railway dashboard
   (Settings → Variables → paste each key/value)
6. Copy your Railway public URL (e.g. `https://outreach-agent-production.up.railway.app`)

### Wire up Resend webhooks

1. Open [Resend dashboard](https://resend.com/webhooks) → **Webhooks** → **Add Endpoint**
2. Paste your Railway URL + `/webhook`:
   `https://your-app.up.railway.app/webhook`
3. Select these events:
   - `email.opened`
   - `email.clicked`
   - `email.bounced`
   - `email.complained`
4. Save — Resend will start sending events immediately

### Test the webhook locally (optional)

```bash
uvicorn webhook:app --host 0.0.0.0 --port 8000
# Then use ngrok to expose it: ngrok http 8000
```

---

## SECTION 6 — MAC SCHEDULE (only if your Mac is always on)

Use this **instead of Railway** if you don't want to deploy — your Mac must stay
on and awake at 10 AM EST on weekdays.

Open Terminal and edit your crontab:
```bash
crontab -e
```

Add this single line (press `i` to insert in vim, then `Esc :wq` to save):
```
0 14 * * 1-5 cd ~/pathfinder/outreach-agent && /usr/bin/python3 outreach.py >> cron_log.txt 2>&1
```

What this does:
- `0 14 * * 1-5` — runs at 14:00 UTC (10 AM EST) Monday–Friday
- Output is appended to `cron_log.txt` so you can review it later
- `2>&1` captures both normal output and errors

Verify it was saved:
```bash
crontab -l
```

> **Tip:** Railway is recommended over Mac cron — it runs in the cloud, never
> misses a send because your laptop was closed, and gives you clean logs.

---

## SECTION 5 — AIRTABLE DASHBOARD

### Kanban view (track pipeline stage)

1. In Airtable, open any of your 3 tables
2. Click **+ Add a view** → **Kanban**
3. Set **Group by** → `Outreach Status`
4. You'll see cards move through: New → Emailed → Opened → Clicked → Replied → Booked

### Summary stats (build an Interface)

1. Click **Interfaces** (top nav) → **New Interface**
2. Add a **Number** element for each metric:
   - Total Emailed: `COUNT` where `Outreach Status = Emailed`
   - Open Rate: `Emailed Opened = true` / Total Emailed × 100
   - Click Rate: `Link Clicked = true` / Total Emailed × 100
   - Reply Rate: `Outreach Status = Replied` / Total Emailed × 100
3. Add a **Grid** element filtered to `Outreach Status = Booked` for hot leads

---

## FILE OVERVIEW

```
outreach-agent/
├── .github/
│   └── workflows/
│       └── send_emails.yml   # GitHub Actions — runs Mon-Fri 10 AM EST (free)
├── .env                      # API keys — never committed (in .gitignore)
├── .gitignore                # Excludes .env, logs, pycache from git
├── requirements.txt          # Python dependencies
├── runtime.txt               # Tells Railway to use Python 3.11
├── Procfile                  # Tells Railway how to run the worker
├── railway.json              # Railway cron schedule (alternative to GH Actions)
├── outreach.py               # Main send script
├── webhook.py                # FastAPI server — real-time Airtable updates
├── test.py                   # System health checks
├── sent_log.txt              # Auto-created on first run
└── README.md                 # This file
```

---

## TROUBLESHOOTING

| Error | Fix |
|-------|-----|
| `Airtable read error` | Check `AIRTABLE_TOKEN` and table IDs in `.env` |
| `Claude AI FAILED` | Replace placeholder `ANTHROPIC_API_KEY` in `.env` |
| `Resend FAILED` | Check `RESEND_API_KEY` — verify domain is verified in Resend |
| `lxml not found` | Run `pip install lxml` |
| Emails not updating Airtable | Add the 6 fields listed in Section 2 to your tables |
| Webhook not firing | Check Railway logs and confirm the Resend webhook URL ends in `/webhook` |
