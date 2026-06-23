"""
Optional: Selenium-based scraper for JavaScript-rendered county sites.

Many county portals load records via JavaScript/AJAX, so plain `requests`
returns an empty page. If scraper.py returns 0 rows, use this instead.

Setup:
    pip install selenium webdriver-manager
    (Chrome must be installed on your machine.)

It reads the SAME config.yaml, then hands the rendered HTML to the same
parser in scraper.py, so your selectors stay identical.
"""

import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from scraper import load_config, parse, save_csv, append_master, log


def fetch_rendered(url: str, cfg: dict) -> str:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"user-agent={cfg['scraper']['user_agent']}")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=options
    )
    try:
        log.info("Loading (rendered) %s", url)
        driver.get(url)
        # Give JS time to populate. Tune as needed or replace with explicit waits.
        time.sleep(cfg["scraper"].get("js_wait", 6))
        return driver.page_source
    finally:
        driver.quit()


def run() -> None:
    cfg = load_config()
    html = fetch_rendered(cfg["target"]["url"], cfg)
    records = parse(html, cfg)
    save_csv(records, cfg)
    append_master(records, cfg)
    log.info("Rendered run complete.")


if __name__ == "__main__":
    run()
