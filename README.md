# NIHO GAMES

Telegram Mini App MVP: FastAPI + PostgreSQL + vanilla HTML/CSS/JS.

## Features
- Telegram Mini App `initData` HMAC validation and expiring JWT sessions.
- PostgreSQL persistence for users, point transactions, game challenges and ad events.
- Playable Snake, Memory Match and Quiz games.
- Server-issued Quiz challenges; quiz answers and point awards are validated server-side.
- Points wallet, transaction history and leaderboard.
- Admin dashboard protected by `ADMIN_TOKEN`.
- AdsGram rewarded-ad client integration with a fail-closed server reward flow.

## Important security notes
1. Set a long random `JWT_SECRET`, `ADMIN_TOKEN`, and `ADSGRAM_CALLBACK_SECRET`.
2. The frontend never decides how many points to award.
3. The Quiz answer is held server-side and each challenge can be rewarded once.
4. Snake and Memory are playable, but do not award points in this MVP because client-reported scores/pairs are not proof of fair play.
5. AdsGram's browser `show()` result is not treated as a trusted server receipt. The callback route uses a secret callback URL plus a pending-ad record and one-time transaction. AdsGram's published Reward URL documentation describes a GET callback with a Telegram user ID, but does not document a cryptographic callback signature. Treat the secret URL as a bearer credential, protect it, and confirm this setup with AdsGram before production. If a signed callback or IP verification is available to your account, add it before enabling real rewards.
6. Do not use the development login in production. `DEV_AUTH_ENABLED=false` by default.
7. HTTPS is required for Telegram Mini Apps and production credentials.

## Run with Docker
1. Copy `.env.example` to `.env` and set all secrets and your bot token.
2. `docker compose up --build`
3. Open `http://localhost:8000` for local browser UI. For Telegram, deploy behind HTTPS and configure the Mini App URL with BotFather.
4. Visit `/docs` for the API docs.

## AdsGram setup
- Create a Reward ad block for your Telegram Mini App in the AdsGram publisher dashboard.
- Set `ADSGRAM_BLOCK_ID` in `.env`.
- Set the Reward URL to:
  `https://YOUR_DOMAIN/api/ads/adsgram-callback?token=YOUR_ADSGRAM_CALLBACK_SECRET&userid=[userId]`
- Set the same long random value in Render as `ADSGRAM_CALLBACK_SECRET`. Keep it private.
- The backend creates a pending ad session before opening the Reward block. AdsGram calls the Reward URL after its reward event; the server matches the Telegram user ID and credits the pending session once.
- The frontend `show()` result is only used for display and polling. It does not add points.
- The app waits up to 30 seconds for the callback. If AdsGram's callback is delayed, the UI reports that the reward is pending; the user can refresh and the server balance will update when the callback arrives.
- Test with AdsGram debug mode only for UI/SDK behavior: AdsGram documents that debug impressions do not send Reward URL requests, so debug mode will not credit points. Confirm a real rewarded test callback before launch.

## Admin
Open `/admin.html`, enter the `ADMIN_TOKEN` configured in `.env`.
Admin API routes are protected by `X-Admin-Token`.

## Development without Telegram
For local testing only, set `DEV_AUTH_ENABLED=true`. The UI will show a local demo login.
Never enable this on a public production deployment.

## Project structure
- `app/main.py`: API routes
- `app/security.py`: Telegram initData validation and JWT
- `app/models.py`: SQLAlchemy models
- `app/static/`: Mini App frontend and admin page
- `docker-compose.yml`: API + PostgreSQL

## Added wallet and engagement features

- Daily login reward: 3 points, once per UTC calendar day (server-enforced unique claim).
- Points redemption requests: minimum 100 points. Points are reserved immediately; users can view request status.
- Admin redemption review: approve or reject. Rejection automatically refunds the reserved points and writes a refund transaction.
- Number Puzzle practice game (no points awarded).
- Admin dashboard now includes pending redemption requests and user point adjustments.

### Important points-only policy

This build does not convert points to cash, collect bank/mobile-money credentials, or initiate payouts. An approved redemption means an administrator has approved the points request; the actual reward fulfillment must be arranged manually under your published rules. Do not advertise cash withdrawal unless you implement and legally review a real payout provider and exchange-rate policy.

### Database update

The backend creates the new `withdrawal_requests` and `daily_claims` tables on startup with SQLAlchemy `create_all`. Existing user, transaction, and game records are retained.

## Deploy to Render.com (recommended)

This repository includes `render.yaml` (Render Blueprint) and a Render-compatible Dockerfile. The Blueprint creates a Docker web service and a PostgreSQL database in Frankfurt, connects them using the database internal connection string, generates JWT/admin/callback secrets, and sets `/api/health` as the health check.

1. Extract the ZIP. Open the `niho_games_v2` folder (the folder containing `render.yaml` and `Dockerfile`).
2. Create a GitHub repository and upload the **contents** of this folder to the repository root. Do not upload the ZIP as a single file and do not put the project inside an extra nested folder. Keep `.env` out of GitHub.
3. In Render, choose **New + → Blueprint**, connect the GitHub repository, and deploy the Blueprint. Render reads `render.yaml`.
4. When prompted for `BOT_TOKEN`, paste the token from BotFather. `ADSGRAM_BLOCK_ID` can be left blank until AdsGram publisher setup is complete.
5. Wait for both the Postgres database and web service to finish provisioning. Open the web service URL ending in `onrender.com`; test `/api/health`, `/docs`, and `/admin.html`.
6. In the web service's **Environment** page, find the generated `ADMIN_TOKEN`. Use that value to sign in to `/admin.html`. Never publish it or put it in frontend JavaScript.
7. In Telegram BotFather, configure the Mini App URL to the HTTPS Render URL after deployment.

### Render environment variables

The Blueprint creates `DATABASE_URL`, `JWT_SECRET`, `ADMIN_TOKEN`, and `ADSGRAM_CALLBACK_SECRET` automatically. Set `BOT_TOKEN` to your real Telegram bot token. Set `ADSGRAM_BLOCK_ID` after creating your rewarded-ad block. Keep `DEV_AUTH_ENABLED=false` in production. Never commit `.env` or expose secrets in client-side code.

### Important free-plan limitations

Render's free web services spin down after 15 minutes without traffic and can take about a minute to wake up. Free Render Postgres databases expire 30 days after creation and have limited storage/backups. This is suitable for testing, not a reliable production game with persistent user balances. Upgrade the database to a paid plan before storing real users' points/rewards, and consider a paid always-on web service for a smoother experience. See Render's current free-plan documentation before choosing a plan.

### If deploy fails

- Open the web service **Logs** and inspect the first Python/Docker error.
- Confirm the GitHub repository root contains `Dockerfile`, `render.yaml`, `requirements.txt`, and `app/`.
- Confirm the Postgres database and web service are in the same region.
- Confirm `DATABASE_URL` is populated from the Render database.
- Confirm `/api/health` returns JSON with `status: ok`.
