# Cars24 WhatsApp Analytics — Slack Bot

A Slack bot that lets your team chat with an AI analyst about WhatsApp CRM funnel data.

---

## How it works

- Team member mentions the bot or DMs it: `@WA Analytics what was yesterday's funnel?`
- Bot responds in-thread with numbers, conversion rates, and insights
- Conversation memory is maintained per thread

---

## Setup (one time, ~20 minutes)

### Step 1 — Get your Anthropic API Key
1. Go to https://console.anthropic.com
2. Create an API key
3. Save it — you'll need it in Step 4

---

### Step 2 — Configure your Slack App

Go to https://api.slack.com/apps → open your Cars24 app

**Add Bot Scopes** (OAuth & Permissions → Bot Token Scopes):
- `chat:write`
- `reactions:write`
- `reactions:read`
- `channels:history`
- `groups:history`
- `im:history`
- `app_mentions:read`

**Enable Event Subscriptions** (Event Subscriptions → Enable Events):
- Subscribe to bot events:
  - `message.channels`
  - `message.groups`
  - `message.im`
  - `app_mention`
- Request URL: `https://YOUR-DEPLOYED-URL/slack/events`
  *(fill this in after Step 3)*

**Reinstall the app** to your workspace after adding scopes.

**Collect these values:**
- Bot Token: Settings → OAuth & Permissions → Bot User OAuth Token (`xoxb-...`)
- Signing Secret: Settings → Basic Information → Signing Secret
- Bot User ID: can be found in App Home or by running `/who @yourbot` in Slack

---

### Step 3 — Deploy to Railway (free)

1. Create account at https://railway.app
2. Click **New Project → Deploy from GitHub repo**
   - Push this folder to a GitHub repo first, OR
   - Use **Railway CLI**: `railway login && railway init && railway up`
3. Railway will detect the `Procfile` and deploy automatically
4. Copy your deployment URL (e.g. `https://cars24-wa-bot.up.railway.app`)

**Alternative — run locally for testing:**
```bash
pip install -r requirements.txt
cp .env.example .env
# fill in .env with your values
python app.py
# use ngrok to expose: ngrok http 3000
```

---

### Step 4 — Set Environment Variables

In Railway dashboard → your project → Variables, add:

| Variable | Value |
|---|---|
| `SLACK_BOT_TOKEN` | `xoxb-your-token` |
| `SLACK_SIGNING_SECRET` | from Slack app settings |
| `SLACK_BOT_USER_ID` | `U0XXXXXXXXX` |
| `ANTHROPIC_API_KEY` | `sk-ant-your-key` |

---

### Step 5 — Connect Slack to your deployment

1. Go back to your Slack App → Event Subscriptions
2. Paste your Railway URL + `/slack/events` as the Request URL
3. Slack will send a verification challenge — the bot handles it automatically
4. Save changes and reinstall app

---

## Usage

**In any channel where the bot is invited:**
```
@WA Analytics what was the full funnel last week?
@WA Analytics which template had the best CTR?
@WA Analytics compare utility vs marketing performance
@WA Analytics why are so many messages frequency capped?
```

**In a DM with the bot** (no mention needed):
```
Show me day-wise trend
Top 5 templates by read rate
```

---

## Updating the data (weekly refresh)

1. Run the Snowflake query (last 7 days version)
2. Open `app.py`
3. Replace the `CRM_CONTEXT` string with the new summary
4. Push to GitHub → Railway auto-redeploys in ~1 minute

A future version can connect directly to Snowflake to auto-refresh daily.

---

## Cost estimate

- Railway free tier: 500 hours/month (enough for always-on)
- Anthropic API: ~$0.003 per conversation (~3 messages)
- 100 conversations/month ≈ $0.30

---

## Questions?

Built by your internal analytics team. For issues, check Railway logs or ping the team.
