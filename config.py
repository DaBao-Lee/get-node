"""
Debug-friendly settings for the node crawler.

The two limits are independent:
- SITE_CRAWL_LIMIT: number of latest posts crawled from each website
  (yudou99 / mibei77). Site crawling is skipped only when both .txt and .yaml
  files were already downloaded today, so a new day's posts are never missed.
- QILAN_LIMIT: value of the `limit` query parameter sent to the qilan API,
  i.e. how many qilan node entries to request. It has nothing to do with the
  website crawl limit.
"""

import os

OUTPUT_DIRECTORY = 'nodes_output'
TIMEOUT_SECONDS = 10
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}
# Explicit proxy for GitHub and qilan (e.g. 'http://127.0.0.1:10808').
# None = detect from environment variables / GNOME system proxy settings.
PROXY_URL = None

# Website crawling (see scripts/site_crawler.py)
SITE_CRAWL_LIMIT = 2
YUDOU_BASE_URL = "https://www.yudou99.com/"
MIBEI_BASE_URL = "https://www.mibei77.com/category/jiedian"

# GitHub subscription (see scripts/github_parser.py)
GITHUB_SOURCE_URL = "https://raw.githubusercontent.com/kooker/FreeSubsCheck/main/base64.txt"
GITHUB_OUTPUT_FILENAME = "kooker.jp.txt"
GITHUB_MAX_ATTEMPTS = 2
GITHUB_RETRY_WAIT_SECONDS = 5

# Qilan API (see scripts/qilan_parser.py)
# `{limit}` is replaced by QILAN_LIMIT when building the request URL.
QILAN_LIMIT = 100
QILAN_API_URL = (
    "https://www.qilan.de/api/nodes?page=1&limit={limit}&q=&protocol=&region="
    "&status=online&ip_type=&features=&min_score=0&max_score=101"
    "&sort=score_desc&verified=1&exportable="
)
QILAN_OUTPUT_FILENAME = "qilan.txt"

# Session cookie required for qilan to return share links and honor limit > 50.
# Read from the gitignored .env file next to config.py, or from the QILAN_COOKIE
# environment variable (which takes precedence). Keep this default empty.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path: str) -> dict:
    """Loads simple KEY=VALUE pairs from a .env file (no extra dependency)."""
    values = {}
    if not os.path.isfile(path):
        return values
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


QILAN_COOKIE = os.environ.get('QILAN_COOKIE') or _load_dotenv(
    os.path.join(SCRIPT_DIR, '.env')
).get('QILAN_COOKIE', '')

# Debug switches: turn off any source or show full crawl logs without deleting code.
ENABLE_SITE_CRAWL = True
ENABLE_GITHUB = True
ENABLE_QILAN = True
VERBOSE = False
