# Spike AI Agent

FastAPI backend that answers natural-language questions using two agents:

- Analytics Agent (GA4): queries Google Analytics 4 via the GA4 Data API.
- SEO Agent (Sheets): analyzes Screaming Frog crawl exports stored in Google Sheets.

It also supports mixed queries: GA4 first (to pick the most important pages), then SEO only on those selected pages.

## High-Level Design (HLD)


![High-Level Design](docs/assets/hld.png)

### End-to-end flow

1. Client (Postman/user) sends `POST /query` to the FastAPI backend.
2. Orchestrator classifies the intent using the LLM:
   - analytics → GA4 only
   - seo → SEO only
   - mixed → GA4 → select pages → SEO on those pages
3. Analytics Agent:
   - LLM turns the question into a GA4 reporting plan.
   - Plan is validated against the allowlist (`src/core/ga4_allowlist.py`).
   - GA4 Data API is called, then results are summarized into a short answer.
4. SEO Agent:
   - Loads Screaming Frog data from Google Sheets.
   - Applies filters/logic described by the question.
   - Returns findings and recommended actions.
5. Mixed flow:
   - GA4 results are used to pick a URL allowlist (e.g., top N pages).
   - SEO Agent runs only for those URLs.
   - Orchestrator returns a single unified answer.

## Quick Start

### 1) Install dependencies

```bash
pip install -r requirements.txt
```

### 2) Configure environment

Copy `.env.example` to `.env` and set values:

```bash
cp .env.example .env
```

Required (for LLM features):

- `LITELLM_BASE_URL`
- `LITELLM_API_KEY` (if your proxy requires it)
- `LLM_MODEL`

Required (for SEO sheet discovery):

- `GOOGLE_SHEETS_API_KEY`
- `GOOGLE_SHEETS_URL`

Required (for GA4 queries):

- `CREDENTIALS_PATH` (defaults to `credentials.json` in project root)
- You must provide a GA4 `propertyId` in the `/query` request body.

### 3) Run the server

```bash
python main.py
```

Or directly:

```bash
uvicorn main:app --host 0.0.0.0 --port 8080
```

Open API docs:

- Swagger: `http://localhost:8080/docs`
- Health: `http://localhost:8080/health`

## API

### POST /query

Request body:

```json
{
  "query": "...",
  "propertyId": "123456789" 
}
```

Examples:

SEO:

```json
{
  "query": "Which URLs do not use HTTPS and have title tags longer than 60 characters?"
}
```

GA4:

```json
{
  "query": "Give me daily page views for the last 14 days",
  "propertyId": "123456789"
}
```

Mixed:

```json
{
  "query": "From GA4, find the top 20% landing pages by page views in the last 30 days, then check in SEO data which of those pages have missing meta descriptions.",
  "propertyId": "123456789"
}
```

Response fields:

- `answer`: plain text by default.
- `data`: only present when the query explicitly asks for JSON/machine-readable output.

### GET /health

Returns service status.

## Project structure

```
spike_hackathon/
├── main.py
├── credentials.json
├── requirements.txt
├── readme.md
├── deploy.sh
├── docs/
│   └── assets/
│       └── README.txt
└── src/
    ├── agents/
    ├── api/
    ├── config/
    ├── core/
    ├── loaders/
    ├── orchestrator/
    └── utils/
```

## Notes / troubleshooting

- If SEO sheets aren’t listed, set `GOOGLE_SHEETS_API_KEY` and verify `GOOGLE_SHEETS_URL`.
- If GA4 queries fail, confirm `credentials.json` exists at `CREDENTIALS_PATH` and the service account has access to the GA4 property.