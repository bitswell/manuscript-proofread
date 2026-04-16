# GitHub Device Flow Auth Proxy

Optional companion for `manuscript-proofread`. A minimal Cloudflare Worker that proxies GitHub's OAuth Device Flow endpoints, adding CORS headers so reviewers can sign into the editor without a Personal Access Token.

## Why this exists

GitHub's `/login/device/code` and `/login/oauth/access_token` endpoints don't support CORS. Browser JavaScript can't call them directly. This worker sits in between, forwarding requests and adding the CORS headers the editor needs.

If you skip this proxy, reviewers can still sign in by entering a Personal Access Token instead.

## Setup

### 1. Create a GitHub OAuth App

1. Go to <https://github.com/settings/developers>
2. **OAuth Apps** \u2192 **New OAuth App**
3. Fill in:
   - **Application name**: e.g. *Manuscript Review*
   - **Homepage URL**: your editor's URL (e.g. GitHub Pages preview URL)
   - **Authorization callback URL**: `https://github.com` (not used by device flow)
4. Click **Register application**
5. Copy the **Client ID** \u2014 you'll reference it from `proofread.toml` as `[github].client_id`
6. Scroll down and check **Enable Device Flow**, then **Update**

### 2. Deploy the worker

**Option A \u2014 Cloudflare dashboard (easiest)**

1. Sign up at <https://dash.cloudflare.com> (free)
2. **Workers & Pages** \u2192 **Create** \u2192 **Create Worker**
3. Name it (e.g. `manuscript-auth-proxy`)
4. Paste the contents of `worker.js` and click **Deploy**
5. Note the worker URL (e.g. `https://manuscript-auth-proxy.your-account.workers.dev`)

**Option B \u2014 Wrangler CLI**

```bash
cp wrangler.toml.example wrangler.toml
# (optional) edit `name` to claim a different *.workers.dev subdomain
npx wrangler deploy
```

### 3. Wire it into your editor

Add the proxy URL and client ID to your `proofread.toml`:

```toml
[github]
oauth_proxy = "https://manuscript-auth-proxy.your-account.workers.dev"
client_id   = "Iv1.xxxxxxxx"
```

These values are embedded in the generated `corrections.json` and read by the editor's runtime JS.

## How it works

```
Browser                    Cloudflare Worker              GitHub
  |                              |                          |
  |-- POST /login/device/code -->|                          |
  |                              |-- POST (same) ---------->|
  |                              |<-- device_code, user_code|
  |<-- (+ CORS headers) --------|                          |
  |                              |                          |
  | User visits github.com/login/device, enters user_code  |
  |                              |                          |
  |-- POST /login/oauth/        |                          |
  |   access_token (polling) --->|                          |
  |                              |-- POST (same) ---------->|
  |                              |<-- access_token ---------|
  |<-- (+ CORS headers) --------|                          |
```

## Security notes

- The worker only proxies two specific GitHub endpoints \u2014 nothing else.
- No secrets are stored in the worker (device flow doesn't need a client secret).
- The Client ID is public (same as any OAuth app).
- Access tokens are stored in the browser's `localStorage` and only sent to api.github.com.
