# Daily Brief Dashboard — 0xfix

A self-hosted market intelligence dashboard that aggregates crypto + equity snapshots, news sentiment, and macro signals into a single daily brief.

![Dashboard Preview](./preview.png)

## Features

- **Real-time Market Snapshot**: Live crypto & equity prices via yFinance
- **Daily Brief Generation**: Auto-generated market summary with key insights
- **Beautiful UI**: Dark-themed responsive design with Tailwind CSS
- **Cached Data**: Smart caching (5 min) to avoid rate limits
- **Self-hosted**: Run locally on your own server

## Quick Start

```bash
# Install dependencies
pip3 install yfinance

# Start server
python3 server.py

# Open browser
http://localhost:8765
```

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | Dashboard UI |
| `GET /api/snapshot` | Market data snapshot (cached) |

## Project Structure

```
dashboard/
├── index.html          # Frontend UI
├── server.py           # Python HTTP server + API
├── crypto_history_cache.json    # Crypto data cache
└── ticker_snapshot_cache.json   # Equity data cache
```

## Requirements

- Python 3.8+
- yfinance
- Modern web browser

## License

MIT — by 0xfix
