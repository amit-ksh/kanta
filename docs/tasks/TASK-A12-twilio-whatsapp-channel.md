# Task A12: Twilio WhatsApp sandbox channel

**Agent:** Claude Sonnet. Owns `apps/api/**` and `docs/whatsapp-setup.md`. No `git add`/commit. Never print or edit the root `.env` (check only presence/length; never print tokens). Don't touch ports 8000–8060, 3000, or 8090/3090 (the user's live servers). If you need a server, use 8099. Don't run `demo_reset.py`, don't run migrations against the dev DB, and don't write to the dev DB. Tests use their own DB (`tests/conftest.py`).

**Why:** the Meta business portfolio is locked (error 131031), so we're adding the Twilio WhatsApp sandbox as a second live channel. Keep the Meta Cloud channel working; don't remove it.

## Build
1. **Settings** in `app/config.py`:
   - `twilio_account_sid`, `twilio_auth_token`, `twilio_whatsapp_from` (e.g. `whatsapp:+14155238886`).
   - `twilio_webhook_url`: optional; the exact public URL Twilio posts to, used for signature validation behind ngrok.
   - `wa_provider`: `"meta" | "twilio"`, default `"meta"`.
2. **`app/channels/twilio.py`: `TwilioWhatsAppChannel`**, implementing the `Channel` protocol in `channels/base.py`. Use plain `httpx`, the same way `channels/whatsapp.py` does; don't add the twilio SDK.
   - `send_text`:
     - POST `https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json` with basic auth and form fields `From`, `To=whatsapp:+<digits>` and `Body`.
     - Add `StatusCallback` = the status URL (step 4), derived from `twilio_webhook_url` when it's set.
     - Return the message `sid`, which is stored as `wa_message_id`.
     - Twilio's body limit is 1600 characters. Split longer bodies safely.
   - `parse_inbound(form: dict)`: turn Twilio's form fields into `InboundMessage`, matching the fields the Meta parser fills.
     - `From=whatsapp:+91...` → digits-only phone, which keeps `WA_TEST_SENDER_MAP` and the transporter lookup working.
     - `MessageSid` is the id. `Body` is the text. `ProfileName` is the name if the model has a field for it.
     - `NumMedia`, `MediaUrl{i}` and `MediaContentType{i}` become one InboundMessage per media item, using the same kinds as Meta: image, document (pdf/xlsx), audio (ogg/amr/mpeg). The media id is the URL.
     - Check exactly how the Meta parser shapes multi-part messages and mirror it.
   - `download_media(media_id)`: GET the media URL with basic auth, following redirects. Return `(bytes, content_type)`.
3. **Router `app/routers/twilio.py`** at `POST /webhooks/twilio`, which reads `application/x-www-form-urlencoded` data.
   - **Validate `X-Twilio-Signature`:** HMAC-SHA1 of the full URL plus the sorted POST params concatenated as key+value, base64-encoded, keyed with the auth token.
   - Use `twilio_webhook_url` when set; otherwise use the request URL, honouring `X-Forwarded-Proto`/`Host`.
   - Return 403 on a mismatch. Skip the check with a warning only if the auth token is empty, the same way the Meta router does.
   - Dedupe on `InboundEvent.wa_message_id`, then run `receive_inbound` in the background. Mirror `routers/whatsapp.py`.
   - Reply with empty TwiML (`<Response/>`, `text/xml`) so Twilio doesn't send its own auto-reply.
   - Register the router in `main.py`.
4. **Status callback** at `POST /webhooks/twilio/status`, signature-checked. Map `MessageStatus` to the existing `apply_status` logic in `routers/whatsapp.py`: `failed`/`undelivered` → failed, carrying `ErrorCode`/`ErrorMessage`; `delivered`; `read`. Reuse or extract that function; don't duplicate it.
5. **Picking the channel:**
   - Inbound messages from Twilio must be stored with a distinct channel name, e.g. `message.channel == "twilio"`. Check what the Meta path stores and where `channel` is set.
   - The outbound dispatch in `pipeline/steps/act.py` (line ~80) and `ingest.py` (line ~62) must pick `TwilioWhatsAppChannel` for `"twilio"`. Add a small factory `channels.get_channel(name)` and use it in all three places (ingest, act, routers).
   - Approval and confirmation messages sent later must go back through the channel the bill arrived on.
6. **Docs:** add a "Twilio sandbox (fallback)" section to `docs/whatsapp-setup.md`:
   - Console → Messaging → Try it out → WhatsApp sandbox.
   - Join with `join <code>`.
   - Set "When a message comes in" to `https://<ngrok>/webhooks/twilio` (POST) and the status callback to `/webhooks/twilio/status`.
   - List the env lines.
   - Note that sandbox sessions expire after 72h, and free-form replies are allowed for 24h after the user's last message.

## Tests (`tests/test_a12_twilio.py`, with mocked httpx)
- Parsing a text message, an image with a caption, a PDF and an audio file, plus multiple media in one webhook.
- Phone normalisation together with `WA_TEST_SENDER_MAP`.
- Signature: valid → 200 with TwiML; invalid → 403.
- `send_text` posts the right form, returns the sid, and splits a body over 1600 characters.
- Status `undelivered` with error 63016 → `delivery_failed`; `delivered` → `delivered_at`.
- Dispatch for a `"twilio"` message uses the Twilio channel.
- The existing Meta tests stay green.

## Checks
`cd apps/api && uv run ruff check . && uv run pytest -q` must pass. If a migration is needed, which it shouldn't be, write it but don't apply it; tell the supervisor.

## Final report
For each item, give what changed, the files, and the tests with counts. Include the exact `.env` lines the user adds (placeholders only), the two webhook URLs, and anything left open.
