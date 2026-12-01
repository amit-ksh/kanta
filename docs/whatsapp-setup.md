# WhatsApp Cloud API: Setup Steps

Meta changes this UI often. If a screen doesn't match, follow the closest option in the dashboard. The concepts below stay the same.

## What you need
- A personal Facebook account (it's used to log in to Meta for Developers)
- A phone number to **receive** test messages (your own WhatsApp)
- Later, for production only: a separate number not already on WhatsApp. **Not needed for the hackathon**, because the test number Meta provides is enough.

## Step 1: Developer account
1. Go to **developers.facebook.com** and log in.
2. Click **Get Started**, verify your account (phone/email) and accept the terms.

## Step 2: Create the app
1. **My Apps → Create App**.
2. Choose the **use case "Connect with customers through WhatsApp"** (older UI: app type **Business**).
3. Name it (e.g. `freight-audit-dev`) and add your contact email.
4. When asked for a **Business portfolio**, create one (any name works; no verification is needed to use the test number).

## Step 3: Get the test number
1. In the app dashboard: **WhatsApp → API Setup** (sometimes "Quickstart").
2. Meta gives you a **test phone number**. Note down:
   - **Phone number ID**: used in the send URL
   - **WhatsApp Business Account ID (WABA ID)**
   - **Temporary access token**: expires after about 24 h, fine for day 1
3. Under **"To"**, **add your own WhatsApp number** as a recipient and verify it with the code. The test number can only message **up to 5 verified numbers**, which is fine for a demo. Add a second phone to play the "transporter" if you have one.
4. Click **Send message** to send the `hello_world` template. If it arrives on your phone, sending works.

## Step 4: Expose a webhook (local dev)
Meta needs a public **HTTPS** URL.
```bash
# Option A: Cloudflare tunnel (free, no account needed for quick tunnels)
cloudflared tunnel --url http://localhost:8000
# Option B: ngrok
ngrok http 8000
```
Copy the `https://…` URL.

## Step 5: Configure the webhook
1. **WhatsApp → Configuration → Webhook → Edit**.
2. **Callback URL:** `https://<your-tunnel>/webhooks/whatsapp`
3. **Verify token:** any secret string you choose. Put the same value in `.env` as `WA_VERIFY_TOKEN`.
4. Meta sends a `GET` with `hub.mode=subscribe`, `hub.verify_token` and `hub.challenge`. Our endpoint must return `hub.challenge` as plain text when the token matches.
5. Under **Webhook fields**, **subscribe to `messages`**.
6. Send a WhatsApp message from your phone to the test number. A `POST` should arrive at our endpoint.

## Step 6: Permanent token (do this on day 2, before the temporary token expires)
1. **business.facebook.com → Settings → Users → System users → Add** (role: Admin).
2. **Assign assets**: add your app with full control.
3. **Generate token**: select your app and the permissions **`whatsapp_business_messaging`** and **`whatsapp_business_management`**. Set expiry to "never" if offered.
4. Store it as `WA_ACCESS_TOKEN` in `.env`. **Never commit it.**
5. Also copy the **App secret** (App settings → Basic) into `WA_APP_SECRET`. We use it to verify the `X-Hub-Signature-256` header on incoming webhooks.

## Step 7: Facts our code relies on
- **Receiving media:** the webhook gives a `media id`, not the file. Call `GET https://graph.facebook.com/<version>/<media-id>` with the bearer token to get a short-lived URL, then download that URL **with the same bearer token**.
- **Voice notes** arrive as `audio` (usually OGG/Opus). Photos arrive as `image`, PDFs as `document`.
- **The 24-hour rule:** we can send free-form text only within 24 h of the user's last message. Outside that window we need a **pre-approved template**. For the demo, always reply inside 24 h, and create one template (e.g. `bill_audit_ready`, in Hindi and English) as a backup.
- **Sending:** `POST https://graph.facebook.com/<version>/<PHONE_NUMBER_ID>/messages` with JSON `{messaging_product:"whatsapp", to, type:"text", text:{body}}`. Use the API version shown in your dashboard.
- **Respond to webhooks fast** (return 200 straight away) and do the processing in the background. Otherwise Meta retries and we get duplicates. Store `wa_message_id` and ignore repeats.

## .env keys
```
WA_PHONE_NUMBER_ID=
WA_BUSINESS_ACCOUNT_ID=
WA_ACCESS_TOKEN=
WA_APP_SECRET=
WA_VERIFY_TOKEN=
WA_API_VERSION=        # copy from dashboard, e.g. v2x.0
```

## Checklist
- [ ] Developer account + app created
- [ ] Test number + my number verified as a recipient
- [ ] `hello_world` received on my phone
- [ ] Tunnel running, webhook verified, `messages` subscribed
- [ ] Incoming text + image + voice note reach `/webhooks/whatsapp`
- [ ] System-user permanent token in `.env`
- [ ] Backup template submitted for approval
