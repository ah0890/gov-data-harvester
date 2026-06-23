"""
County Website Scraper
----------------------
A configurable, polite web scraper that pulls specific data from a county
website on a daily basis and saves it to CSV.

Edit config.yaml to point at your target page and the fields you want.
"""

import csv
import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
import yaml
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "scraper.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("county_scraper")


def load_config(path: Path = BASE_DIR / "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def can_fetch(url: str, user_agent: str) -> bool:
    """Respect robots.txt before scraping."""
    try:
        parsed = requests.utils.urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.read()
        allowed = rp.can_fetch(user_agent, url)
        if not allowed:
            log.warning("robots.txt disallows scraping %s", url)
        return allowed
    except Exception as e:
        log.warning("Could not read robots.txt (%s). Proceeding cautiously.", e)
        return True


def fetch(url: str, cfg: dict) -> str:
    headers = {"User-Agent": cfg["scraper"]["user_agent"]}
    retries = cfg["scraper"].get("retries", 3)
    delay = cfg["scraper"].get("retry_delay", 5)

    for attempt in range(1, retries + 1):
        try:
            log.info("Fetching %s (attempt %d/%d)", url, attempt, retries)
            resp = requests.get(
                url, headers=headers, timeout=cfg["scraper"].get("timeout", 30)
            )
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as e:
            log.error("Request failed: %s", e)
            if attempt < retries:
                time.sleep(delay)
            else:
                raise
    return ""


def parse(html: str, cfg: dict) -> list[dict]:
    """Dispatch to the configured parsing strategy."""
    selectors = cfg["selectors"]
    strategy = selectors.get("strategy", "rows")
    if strategy == "link_pattern":
        return parse_by_link_pattern(html, cfg)
    return parse_by_rows(html, cfg)


def parse_by_link_pattern(html: str, cfg: dict) -> list[dict]:
    """
    Theme-independent strategy: find every <a> whose href matches a regex,
    treat each as one record, and pull the title (link text) plus an optional
    summary from a nearby element. Robust when CSS classes are unknown.
    """
    import re

    soup = BeautifulSoup(html, "html.parser")
    sel = cfg["selectors"]
    pattern = re.compile(sel["link_pattern"])
    base = cfg["target"]["url"]
    summary_css = sel.get("summary_css")  # optional, relative to a container

    records = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        title = a.get_text(strip=True)
        if not title or not pattern.search(href):
            continue
        abs_href = urljoin(base, href)
        if abs_href in seen:
            continue
        seen.add(abs_href)

        summary = ""
        if summary_css:
            # search the link's parent container for a summary element
            container = a.find_parent(["article", "div", "li"]) or a.parent
            if container:
                s = container.select_one(summary_css)
                if s:
                    summary = s.get_text(strip=True)

        rec = {"title": title, "link": abs_href}
        if summary_css:
            rec["summary"] = summary
        records.append(rec)

    log.info("Found %d candidate rows", len(records))
    return records


def parse_by_rows(html: str, cfg: dict) -> list[dict]:
    """
    Generic parser driven by config.yaml.

    Strategy:
      - Select repeating "rows" with row_selector.
      - For each row, pull fields using per-field CSS selectors.
    """
    soup = BeautifulSoup(html, "html.parser")
    selectors = cfg["selectors"]
    rows = soup.select(selectors["row_selector"])
    log.info("Found %d candidate rows", len(rows))

    records = []
    for row in rows:
        record = {}
        for field, spec in selectors["fields"].items():
            css = spec["css"]
            attr = spec.get("attr")  # e.g. "href" for links; None = text
            el = row.select_one(css)
            if el is None:
                record[field] = ""
            elif attr:
                value = el.get(attr, "")
                if attr == "href":
                    value = urljoin(cfg["target"]["url"], value)
                record[field] = value.strip()
            else:
                record[field] = el.get_text(strip=True)
        # Skip completely empty rows
        if any(record.values()):
            records.append(record)

    return records


def _fieldnames(cfg: dict, records: list[dict]) -> list[str]:
    """Field order: explicit config fields, else keys from the records."""
    sel = cfg["selectors"]
    if sel.get("strategy") == "link_pattern":
        # Derive from the records (title, link, optional summary)
        names = []
        for r in records:
            for k in r.keys():
                if k not in names and k != "scraped_at":
                    names.append(k)
        return names
    return list(sel["fields"].keys())


def save_csv(records: list[dict], cfg: dict) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    out_path = DATA_DIR / f"{cfg['output']['filename_prefix']}_{today}.csv"

    if not records:
        log.warning("No records to save.")
        return out_path

    fieldnames = _fieldnames(cfg, records)
    # add scrape timestamp
    fieldnames_with_meta = fieldnames + ["scraped_at"]
    scraped_at = datetime.now().isoformat(timespec="seconds")

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames_with_meta)
        writer.writeheader()
        for r in records:
            r["scraped_at"] = scraped_at
            writer.writerow(r)

    log.info("Saved %d records -> %s", len(records), out_path)
    return out_path


def append_master(records: list[dict], cfg: dict) -> None:
    """Append to a cumulative master CSV, de-duplicating on a key field."""
    if not records:
        return
    master = DATA_DIR / f"{cfg['output']['filename_prefix']}_master.csv"
    key = cfg["output"].get("dedupe_key")
    fieldnames = _fieldnames(cfg, records) + ["scraped_at"]

    existing_keys = set()
    if master.exists() and key:
        with open(master, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing_keys.add(row.get(key, ""))

    new_file = not master.exists()
    added = 0
    with open(master, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if new_file:
            writer.writeheader()
        for r in records:
            if key and r.get(key, "") in existing_keys:
                continue
            writer.writerow(r)
            if key:
                existing_keys.add(r.get(key, ""))
            added += 1

    log.info("Appended %d new unique records to master", added)


def build_page_urls(cfg: dict) -> list[str]:
    """Return the list of page URLs to scrape, honoring pagination config."""
    urls = [cfg["target"]["url"]]
    pag = cfg["target"].get("pagination", {})
    if pag.get("enabled"):
        start = pag.get("start_page", 2)
        count = pag.get("pages", 1)
        # pages counts total including page 1; extra pages = count - 1
        for p in range(start, start + max(0, count - 1)):
            urls.append(pag["pattern"].format(page=p))
    return urls


def run() -> None:
    cfg = load_config()
    ua = cfg["scraper"]["user_agent"]
    respect = cfg["scraper"].get("respect_robots", True)

    page_urls = build_page_urls(cfg)
    log.info("Scraping %d page(s)", len(page_urls))

    all_records: list[dict] = []
    delay = cfg["target"].get("pagination", {}).get("delay_between", 2)

    for i, url in enumerate(page_urls):
        if respect and not can_fetch(url, ua):
            log.warning("Skipping (robots.txt disallows): %s", url)
            continue
        try:
            html = fetch(url, cfg)
        except Exception as e:
            log.error("Skipping page due to error: %s (%s)", url, e)
            continue
        recs = parse(html, cfg)
        all_records.extend(recs)
        if i < len(page_urls) - 1:
            time.sleep(delay)

    log.info("Total records across all pages: %d", len(all_records))
    save_csv(all_records, cfg)
    append_master(all_records, cfg)
    log.info("Run complete.")


if __name__ == "__main__":
    run()
