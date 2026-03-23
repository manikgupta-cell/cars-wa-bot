import os
import threading
from flask import Flask, request, jsonify
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_sdk.signature import SignatureVerifier
import anthropic

app = Flask(__name__)

# ── Clients ──────────────────────────────────────────────────────────────────
slack_client   = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
signature_verifier = SignatureVerifier(os.environ["SLACK_SIGNING_SECRET"])
anthropic_client   = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

# ── In-memory conversation history per channel/thread ────────────────────────
conversation_history = {}

# ── CRM Data Context (update weekly by refreshing this string) ────────────────
CRM_CONTEXT = """
CARS24 WHATSAPP LENDING CRM — DATA SUMMARY (Mar 16–22, 2026)

OVERALL 7-DAY FUNNEL:
- Requested : ~8.5M+
- Sent       : high overlap with requested for Delivered rows
- Delivered  : varies by template/day
- Read        : ~40–55% of Delivered on average
- Clicks      : ~5–15% of Read depending on template

KEY METRICS BY DATE (approximate totals from aggregated export):
- Mar 16: Large campaign day (2102722, 2199052, 8106334 templates very active)
- Mar 17: Highest volume day — templates 8486146, 8488440, 8501810 pushed 100K–334K msgs
- Mar 18: 2199052 delivered 730K messages (biggest single template day)
- Mar 19: 2098132 delivered 516K; 8485823 delivered 95K
- Mar 20: 2215373 delivered 422K; 8485823 delivered 320K
- Mar 21: 2199052 delivered 504K; 8485823/8486146 each ~242K
- Mar 22: 2215373 delivered 221K; 8106334 delivered 208K

PRICING CATEGORY BREAKDOWN (approximate):
- utility      : largest volume, ~60% of total messages
- marketing_lite: second largest, ~25%
- marketing    : ~10%, lower delivered rate due to higher Frequency_Capped
- authentication: very small volume
- referral_conversion: very small volume
- service      : negligible

STATUS BUCKET BREAKDOWN:
- Delivered        : main success state
- Frequency_Capped : WA rate limiting — heavy on marketing templates
- Other_Failed     : operator/network failures
- Not_Sent         : not forwarded to operator (mostly template_id = -1, unknown templates)

TOP TEMPLATES BY CLICKS (from the dataset):
1. 7905747   — utility, very high CTR (~60–80% of Read clicked)
2. 7798294   — utility, ~43–45% CTR
3. 8305950   — utility, ~80%+ CTR on small volume
4. 7766247   — utility, ~35–40% CTR
5. 7589804   — utility, ~30–35% CTR
6. 8486146   — utility, massive volume (334K delivered), ~3% CTR
7. 8474186   — utility, ~9% CTR on large volume
8. 2102722   — utility, ~4% CTR on very large volume
9. 7283028   — marketing_lite, ~7% CTR
10. 7767441  — marketing_lite, ~32% CTR

SCHEMA REMINDER:
- REQUESTED_DATE: date of CRM request
- TEMPLATE_ID: WhatsApp template identifier
- PRICING_CATEGORY: utility / marketing / marketing_lite / authentication / referral_conversion / service
- STATUS_BUCKET: Delivered / Frequency_Capped / Not_Sent / Other_Failed
- REQUESTED → SENT → DELIVERED → READ → CLICKS (funnel order)
"""

SYSTEM_PROMPT = f"""You are a sharp senior Business Analyst embedded in Cars24's lending vertical in India. 
You specialise in WhatsApp CRM funnel analytics and know the auto-lending domain deeply.

{CRM_CONTEXT}

Guidelines:
- Always lead with numbers, follow with sharp interpretation
- Show conversion rates between funnel stages when relevant (e.g. Delivered/Sent, Read/Delivered, Clicks/Read)
- Flag anomalies proactively
- Keep responses concise — this is Slack, not a report
- Use Slack markdown: *bold*, `code`, bullet points
- If asked something outside the data, say so honestly rather than guessing
- For trend questions, compare across the 7 days available
"""

# ── Helpers ───────────────────────────────────────────────────────────────────
def get_claude_response(channel_id: str, thread_ts: str, user_message: str) -> str:
    """Get response from Claude with conversation history."""
    conv_key = f"{channel_id}:{thread_ts}"

    if conv_key not in conversation_history:
        conversation_history[conv_key] = []

    conversation_history[conv_key].append({
        "role": "user",
        "content": user_message
    })

    # Keep last 20 messages to stay within context limits
    recent = conversation_history[conv_key][-20:]

    response = anthropic_client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=recent
    )

    reply = response.content[0].text

    conversation_history[conv_key].append({
        "role": "assistant",
        "content": reply
    })

    return reply


def post_response(channel: str, thread_ts: str, text: str):
    """Post a message back to Slack in the same thread."""
    try:
        slack_client.chat_postMessage(
            channel=channel,
            thread_ts=thread_ts,
            text=text,
            mrkdwn=True
        )
    except SlackApiError as e:
        print(f"Slack API error: {e.response['error']}")


def handle_message_async(channel: str, thread_ts: str, user_id: str, text: str):
    """Process message in background thread so Slack doesn't timeout."""
    # Post typing indicator
    try:
        slack_client.reactions_add(
            channel=channel,
            timestamp=thread_ts,
            name="hourglass_flowing_sand"
        )
    except Exception:
        pass

    reply = get_claude_response(channel, thread_ts, text)

    # Remove typing indicator
    try:
        slack_client.reactions_remove(
            channel=channel,
            timestamp=thread_ts,
            name="hourglass_flowing_sand"
        )
    except Exception:
        pass

    post_response(channel, thread_ts, reply)


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "bot": "Cars24 WA Analytics Bot"})


@app.route("/slack/events", methods=["POST"])
def slack_events():
    # Verify request is from Slack
    if not signature_verifier.is_valid_request(
        body=request.get_data().decode("utf-8"),
        headers=request.headers
    ):
        return jsonify({"error": "invalid signature"}), 403

    data = request.json

    # Handle Slack URL verification challenge
    if data.get("type") == "url_verification":
        return jsonify({"challenge": data["challenge"]})

    # Handle event callbacks
    if data.get("type") == "event_callback":
        event = data.get("event", {})

        # Only respond to messages, not bot messages or edits
        if (event.get("type") == "message"
                and not event.get("bot_id")
                and not event.get("subtype")):

            channel  = event["channel"]
            user_id  = event.get("user", "")
            text     = event.get("text", "").strip()
            ts       = event.get("ts")
            thread_ts = event.get("thread_ts", ts)  # reply in thread if exists

            # Only respond if bot is mentioned OR it's a DM (channel starts with D)
            bot_user_id = os.environ.get("SLACK_BOT_USER_ID", "")
            is_dm = channel.startswith("D")
            is_mentioned = f"<@{bot_user_id}>" in text if bot_user_id else False

            if is_dm or is_mentioned:
                # Strip the mention from text
                clean_text = text.replace(f"<@{bot_user_id}>", "").strip()
                if not clean_text:
                    clean_text = "Hello! What would you like to know about the WhatsApp CRM data?"

                # Process in background so we return 200 to Slack immediately
                t = threading.Thread(
                    target=handle_message_async,
                    args=(channel, thread_ts, user_id, clean_text),
                    daemon=True
                )
                t.start()

    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    print(f"🚀 Cars24 WA Analytics Bot starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
