# Spike AI Agent

Production-ready AI backend for answering natural-language questions about:
- **Web Analytics (GA4)** - Tier 1 Agent
- **SEO Audits (Screaming Frog exports)** - Tier 2 Agent

## Features

### Analytics Agent (GA4)
- Natural language queries for Google Analytics 4 data
- Supports metrics: users, sessions, pageviews, bounce rate, etc.
- Supports dimensions: date, page path, source, device, country, etc.
- Date range filtering and comparisons
- LLM-powered query parsing and result explanation

### SEO Agent
- Analyzes Screaming Frog SEO crawl data from Google Sheets
- Supports filtering by URL, status codes, title tags, meta descriptions
- Dynamic sheet discovery and column matching
- LLM-powered analysis and recommendations

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Copy `.env.example` to `.env` and update:
```bash
cp .env.example .env
```

Required settings:
- `LITELLM_API_KEY` - Your LiteLLM API key
- `LITELLM_BASE_URL` - LiteLLM proxy URL
- `GOOGLE_SHEETS_URL` - Google Sheets URL for SEO data

### 3. Add GA4 Credentials (for Analytics Agent)
Place your Google service account `credentials.json` in the project root.

### 4. Run the Server
```bash
python main.py
```

Or with uvicorn:
```bash
uvicorn main:app --host 0.0.0.0 --port 8080
```

## API Endpoints

### POST /query
Main query endpoint for both agents.

**SEO Query Example:**
```json
{
  "query": "Which URLs do not use HTTPS and have title tags longer than 60 characters?"
}
```

**Analytics Query Example:**
```json
{
  "query": "Give me daily page views for the last 14 days",
  "propertyId": "123456789"
}
```

### GET /health
Health check endpoint.

### GET /agents
List available agents and their capabilities.

### GET /sheets
List available SEO data sheets.

## Project Structure

```
SEO/
├── main.py                 # FastAPI application entry point
├── credentials.json        # GA4 service account credentials
├── requirements.txt        # Python dependencies
├── .env                    # Environment configuration
└── src/
    ├── agents/
    │   ├── analytics_agent.py  # GA4 Analytics Agent
    │   ├── seo_agent.py        # SEO Analysis Agent
    │   └── base_agent.py       # Base agent classes
    ├── api/
    │   ├── routes.py           # API endpoints
    │   └── models.py           # Pydantic models
    ├── config/
    │   └── settings.py         # Configuration management
    ├── core/
    │   ├── ga4_allowlist.py    # Valid GA4 metrics/dimensions
    │   ├── ga4_credentials.py  # GA4 credentials handler
    │   └── ga4_parser.py       # Query to GA4 plan parser
    ├── loaders/
    │   └── sheets_loader.py    # Google Sheets loader
    ├── orchestrator/
    │   └── orchestrator.py     # Query routing
    └── utils/
        ├── llm_client.py       # LLM client
        └── logger.py           # Logging utilities
```

## Agent Routing

The orchestrator automatically routes queries based on:

1. **Analytics Agent** is selected when:
   - `propertyId` is provided in the request
   - Query contains analytics keywords (views, users, sessions, traffic, etc.)

2. **SEO Agent** is selected when:
   - Query contains SEO keywords (title, meta, https, 404, crawl, etc.)
   - No `propertyId` is provided

## License

MIT