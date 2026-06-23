# County Website Scraper

A configurable Python scraper that pulls specific data from a county website
on a daily basis, saves dated CSV snapshots, and maintains a de-duplicated
master file. Polite by default (custom User-Agent, robots.txt check, retries).

## Live demo target (works out of the box)
`config.yaml` is pre-configured to scrape a **real Florida county page**:
the Flagler County Sheriff's Office News Releases
(https://flaglersheriff.com/news/). It's a public, structured WordPress
listing, so `python scraper.py` works immediately and pulls each release's
title, link, and summary across the first 3 pages.

Swap `target.url` and `selectors` in `config.yaml` to point at any other
county page (permits, agendas, code cases, etc.) — no code changes needed.

## What you get
- `scraper.py` — main scraper (for normal HTML pages)
- `scraper_selenium.py` — fallback for JavaScript-rendered pages
- `config.yaml` — point it at any page + define fields, **no code changes**
- `requirements.txt` — dependencies
- `data/` — output CSVs (dated + master)
- `logs/` — run logs

## 1. Setup (VS Code)
Open the folder in VS Code, then in the terminal:

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

## 2. Configure
Open `config.yaml` and set:
1. `target.url` — the page you want to scrape.
2. `selectors.row_selector` — CSS selector for each repeating record.
3. `selectors.fields` — the columns you want and their CSS selectors.

### How to find selectors (30 seconds)
- Open the county page in Chrome.
- Right-click a record → **Inspect**.
- Right-click the element in DevTools → **Copy → Copy selector**.
- Generalize it (e.g. `tr:nth-child(2)` → `tbody tr` to grab all rows).

Put `scraper.user_agent` to a real contact email — gov sites often block anonymous bots.

## 3. Run
```bash
python scraper.py
```
Output lands in `data/county_data_YYYY-MM-DD.csv` and `data/county_data_master.csv`.

**If you get 0 rows**, the site is likely JavaScript-rendered. Run:
```bash
pip install selenium webdriver-manager
python scraper_selenium.py
```

## 4. Run it daily (automatically)

### Windows — Task Scheduler
1. Open **Task Scheduler → Create Basic Task**.
2. Trigger: **Daily**, pick a time.
3. Action: **Start a program**.
   - Program: `C:\path\to\venv\Scripts\python.exe`
   - Arguments: `C:\path\to\county_scraper\scraper.py`
   - Start in: `C:\path\to\county_scraper`

### macOS / Linux — cron
```bash
crontab -e
# Run every day at 8:00 AM:
0 8 * * * cd /path/to/county_scraper && ./venv/bin/python scraper.py
```

## Notes on doing this responsibly
- Public records are generally fine to collect, but check the site's Terms of Use.
- Keep `respect_robots: true` and a real User-Agent.
- Don't hammer the server — this runs once daily by design.
