# Sentry Analytics — Phishing Detector Dashboard

React + Vite + Tailwind analytics dashboard for the phishing-detector project.
Polls the live detection API every 8 seconds for stats and recent activity,
and includes a live URL-checker panel that calls `/check-url` directly and
renders the model's real per-request explanation (local feature contributions).

## Features

- Dark UI matching the redesigned Chrome extension
- KPI cards: total checked, phishing caught, legit passed, avg. confidence
- Verdict distribution donut chart (recharts)
- Global model feature-importance panel (from `explain.py` output)
- **Live explainer**: type any URL, get a real verdict + confidence + the
  model's actual per-request reasoning back from the deployed API
- Recently checked URLs table, auto-refreshing
- Connection status indicator (live / offline / connecting)

## Setup

```bash
npm install
cp .env.example .env
```

Edit `.env` if your API Gateway URL is different from the default:

```
VITE_API_BASE_URL=https://4vlf3std78.execute-api.us-east-2.amazonaws.com/Prod
```

## Run locally

```bash
npm run dev
```

Opens at `http://localhost:5173`.

## Build for production

```bash
npm run build
```

Outputs static files to `dist/` — deploy that folder to S3 + CloudFront,
Vercel, Netlify, or GitHub Pages. No server needed; it's a static SPA that
talks to your API Gateway URL directly (CORS is already open on the API).

## Updating feature importance

`src/components/FeatureImportance.jsx` has the global feature-importance
values hardcoded from the model's last `explain.py` run. After any retrain,
run:

```bash
cd ../../model
python explain.py
```

and copy the new "Global feature importance" numbers into that file.

## Project structure

```
src/
  App.jsx                    — page layout
  useDetectionApi.js         — polling hook for /stats and /recent
  utils.js                   — timeAgo formatter
  components/
    Header.jsx                — brand + connection status
    MetricCard.jsx             — KPI card
    VerdictDonut.jsx           — phishing/legit donut chart
    FeatureImportance.jsx      — static global importance bars
    ExplainUrl.jsx              — live /check-url explainer
    DetectionHistory.jsx        — recent detections table
```
