"""
Diagnostic helper: fetches the target page and reports the real HTML
structure so we can pick correct CSS selectors.

Run:  python inspect_page.py
Then paste the output back so the config can be fixed.
"""

import requests
from bs4 import BeautifulSoup
from collections import Counter

URL = "https://flaglersheriff.com/news/"
HEADERS = {"User-Agent": "CountyDataBot/1.0 (contact: youremail@example.com)"}

resp = requests.get(URL, headers=HEADERS, timeout=30)
resp.raise_for_status()
soup = BeautifulSoup(resp.text, "html.parser")

print("=" * 60)
print("STATUS:", resp.status_code, "| HTML length:", len(resp.text))
print("=" * 60)

# 1. Count tags that usually wrap repeating posts
print("\n--- Candidate container tags ---")
for tag in ["article", "li", "div"]:
    print(f"  <{tag}>: {len(soup.find_all(tag))}")

# 2. Look for links that point at /news/<slug>/ (these are the headlines)
print("\n--- Sample /news/ article links (first 10) ---")
news_links = []
for a in soup.find_all("a", href=True):
    href = a["href"]
    text = a.get_text(strip=True)
    if "/news/" in href and href.rstrip("/") != URL.rstrip("/") and text:
        news_links.append((text[:70], href))
seen = set()
for text, href in news_links:
    if href in seen:
        continue
    seen.add(href)
    print(f"  '{text}'  ->  {href}")
    if len(seen) >= 10:
        break

# 3. For the first news link, walk up to find its repeating container + classes
print("\n--- Structure around the first headline ---")
first = None
for a in soup.find_all("a", href=True):
    if "/news/" in a["href"] and a.get_text(strip=True) and a["href"].rstrip("/") != URL.rstrip("/"):
        first = a
        break

if first:
    node = first
    for level in range(6):
        classes = node.get("class", []) if hasattr(node, "get") else []
        name = getattr(node, "name", "?")
        print(f"  level {level}: <{name} class={classes}>")
        if node.parent is None:
            break
        node = node.parent
else:
    print("  No /news/ headline links found at all.")
    print("  -> Page is likely JavaScript-rendered. Use scraper_selenium.py.")

print("\n--- Common class names on div/article/li (top 15) ---")
cls_counter = Counter()
for el in soup.find_all(["div", "article", "li"]):
    for c in el.get("class", []):
        cls_counter[c] += 1
for cls, n in cls_counter.most_common(15):
    print(f"  {n:4d}  .{cls}")
