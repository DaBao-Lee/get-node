"""
SiteCrawler: scrapes V2Ray subscription links from web node-sharing sites
(yudou99, mibei77) and downloads the .txt and Clash Meta .yaml subscriptions.
"""

import os
import re
import time
from typing import List, Optional, Tuple
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from config import DEFAULT_HEADERS, MIBEI_BASE_URL, TIMEOUT_SECONDS, YUDOU_BASE_URL

# --- Type Definitions ---
# (Node Title, V2Ray/plain .txt URL, Clash Meta .yaml URL or None)
# NOTE: legacy 2-tuples (title, txt_url) are still accepted by process_results.
SubscriptionResult = Tuple[str, str, Optional[str]]


class SiteCrawler:
    """
    Manages the crawling, link extraction, and downloading of V2Ray
    subscription links from various web sources.
    """
    def __init__(self, output_directory: str = 'nodes_output'):
        """
        Initializes the SiteCrawler.

        Args:
            output_directory: The local directory where subscription files will be saved.
        """
        self.output_directory = output_directory
        self._setup_output_directory()
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def _setup_output_directory(self) -> None:
        """Ensures the output directory exists."""
        if not os.path.exists(self.output_directory):
            os.makedirs(self.output_directory)

    def _fetch_page_content(self, url: str) -> Optional[str]:
        """
        Fetches the raw text content of a given URL with a timeout.

        Args:
            url: The URL to fetch.

        Returns:
            The page content as a string, or None if fetching fails.
        """
        try:
            response = self.session.get(url, timeout=TIMEOUT_SECONDS)
            response.encoding = 'utf-8'
            return response.text
        except requests.RequestException as e:
            print(f"Error fetching page {url}: {type(e).__name__} - {e}")
            return None

    def _save_content(self, filename: str, content: str) -> bool:
        """
        Saves content to a file in the output directory.

        Args:
            filename: The desired filename (e.g., 'site_1_NodeTitle_v2ray.txt').
            content: The text content to write.

        Returns:
            True if saving was successful, False otherwise.
        """
        filepath = os.path.join(self.output_directory, filename)
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"✓ Saved: {filepath}")
            return True
        except IOError as e:
            print(f"✗ File save error for {filename}: {e}")
            return False

    def _is_relevant_link(self, link: str) -> bool:
        """
        Filters out irrelevant links and keeps only subscription files that
        belong to the supported sources (or are explicitly v2ray links).
        """
        low = link.lower()
        if 'v2ray' in low:
            return True
        return any(token in low for token in ('yudou', 'mibei', 'mm.'))

    def _extract_subscription_links(
        self, content_text: str, site_name: str
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Extracts BOTH subscription links from raw page content:
          * the plain `.txt` link   (V2Ray / 小火箭 / winxray / Clash-agnostic)
          * the Clash Meta `.yaml` link

        The source pages often render the two links inside a single text node
        with NO whitespace between them, e.g.::

            "https://hh.yudou226.top/.../xxx.txtClash Meta订阅链接...https://hh.yudou226.top/.../yyy.yaml"

        A naive ``https://\\S+\\.yaml`` regex would start at the first URL and
        swallow everything up to ``.yaml``, producing one garbage link. We avoid
        this by inserting a line break before every ``http`` occurrence first, so
        each URL sits on its own line and is matched independently.

        Args:
            content_text: The full text content of the page.
            site_name: The name of the site, used only for logging.

        Returns:
            A ``(txt_url, yaml_url)`` tuple; each element is ``None`` if not found.
        """
        # 1) Normalize: give every URL its own line so adjacent links never merge.
        normalized = re.sub(r'(?=https?://)', '\n', content_text)

        txt_url: Optional[str] = None
        yaml_url: Optional[str] = None

        for raw_line in normalized.splitlines():
            line = raw_line.strip()
            if not line.startswith('http'):
                continue

            # Non-greedy so we stop at the FIRST matching extension on this line.
            txt_match = re.match(r'(https?://\S*?\.txt)', line)
            yaml_match = re.match(r'(https?://\S*?\.ya?ml)', line)

            if txt_match and txt_url is None:
                candidate = txt_match.group(1)
                if self._is_relevant_link(candidate):
                    txt_url = candidate

            elif yaml_match and yaml_url is None:
                candidate = yaml_match.group(1)
                if self._is_relevant_link(candidate):
                    yaml_url = candidate

            if txt_url and yaml_url:
                break

        if not txt_url:
            print(f"    ✗ No .txt subscription link found ({site_name}).")
        if not yaml_url:
            print(f"    ✗ No .yaml subscription link found ({site_name}).")

        return txt_url, yaml_url

    def _extract_v2ray_links(self, content_text: str, site_name: str) -> Optional[str]:
        """
        Backward-compatible accessor: returns only the plain `.txt` link.

        Kept for any external callers; internally it now delegates to
        :meth:`_extract_subscription_links` so the two stay consistent.
        """
        txt_url, _ = self._extract_subscription_links(content_text, site_name)
        return txt_url

    def crawl_yudou789(self, limit: int = 2) -> List[SubscriptionResult]:
        """Crawls yudou99.com, extracts links, and processes results."""
        print("\n" + "="*50)
        print(f"Starting crawl for yudou99.com (Limit: {limit})")
        print("="*50)

        html = self._fetch_page_content(YUDOU_BASE_URL)
        if not html:
            return []

        soup = BeautifulSoup(html, 'html.parser')
        items = soup.find_all(class_='item-heading')
        results: List[SubscriptionResult] = []

        print(f"Found {len(items)} node listings.")

        nodes_to_process = items[:limit]

        for idx, item in enumerate(nodes_to_process, 1):
            a_tag = item.find('a')
            if not a_tag or not a_tag.get('href'):
                continue

            title = a_tag.get_text(strip=True)
            share_url = urljoin(YUDOU_BASE_URL, a_tag['href'])

            print(f"\n[{idx}] Title: {title}")
            print(f"    Visit: {share_url}")

            share_html = self._fetch_page_content(share_url)
            if not share_html:
                continue

            soup_share = BeautifulSoup(share_html, 'html.parser')
            hidden_content_tag = soup_share.find(class_='cl-hidden-content')

            content_text: Optional[str] = None

            if hidden_content_tag:
                # Logic: Latest two nodes (idx <= 2) require explicit extraction logic
                is_latest_two = (idx <= 2)

                if is_latest_two:
                    print("    [Unlock Required] Extracting hidden content...")
                else:
                    # Non-latest nodes: assume link is in public content
                    print("    [Direct Extract] Extracting links from public content...")
                content_text = hidden_content_tag.get_text(strip=True)
            else:
                print("    [No Hidden Content] Extracting links from main content...")
                content_text = soup_share.get_text(strip=True)

            # Extract BOTH the plain .txt link and the Clash Meta .yaml link.
            v2ray_url, yaml_url = self._extract_subscription_links(content_text, 'yudou99')

            if v2ray_url:
                print(f"    Found V2Ray URL: {v2ray_url}")
            else:
                print("    ✗ V2Ray link not found in the content.")

            if yaml_url:
                print(f"    Found Clash YAML URL: {yaml_url}")

            # Keep every successfully extracted link (txt and/or yaml).
            if v2ray_url or yaml_url:
                results.append((title, v2ray_url or '', yaml_url))

            time.sleep(1)

        return results

    def crawl_mibei77(self, limit: int = 2) -> List[SubscriptionResult]:
        """
        Crawls mibei77.com, extracts links, and processes results.

        The listing renders each post as ``<h2 class="item-heading"><a href>``
        (same shape as yudou789), so the entry point is the ``/category/jiedian``
        page and no title filtering is needed: everything there is a node post.

        The subscription links live in the detail page's ``.wp-posts-content``
        box and are already in plain text, so no unlocking/decryption step is
        needed.
        """
        print("\n" + "="*50)
        print("Starting crawl for mibei77.com")
        print("="*50)

        html = self._fetch_page_content(MIBEI_BASE_URL)
        if not html:
            return []

        soup = BeautifulSoup(html, 'html.parser')
        results: List[SubscriptionResult] = []

        node_posts: List[Tuple[str, str]] = []
        for heading in soup.find_all(class_='item-heading'):
            a_tag = heading.find('a', href=True)
            if not a_tag:
                continue
            title = a_tag.get_text(strip=True)
            share_url = urljoin(MIBEI_BASE_URL, a_tag['href'])
            if share_url not in (url for _, url in node_posts):
                node_posts.append((title, share_url))

        print(f"Found {len(node_posts)} node listings.")

        for idx, (title, share_url) in enumerate(node_posts[:limit], 1):
            print(f"\n[{idx}] Title: {title}")
            print(f"    Visit: {share_url}")

            share_html = self._fetch_page_content(share_url)
            if not share_html:
                continue

            soup_share = BeautifulSoup(share_html, 'html.parser')
            content_box = (
                soup_share.select_one('#ydUnlockedContent')
                or soup_share.select_one('.yd-unlocked-content')
                or soup_share.find(class_='theme-box wp-posts-content')
            )

            if content_box:
                content_text = content_box.get_text(' ', strip=True)

                # Extract BOTH the plain .txt link and the Clash Meta .yaml link.
                v2ray_url, yaml_url = self._extract_subscription_links(content_text, 'mibei77')

                if v2ray_url:
                    print(f"    Found V2Ray URL: {v2ray_url}")
                else:
                    print(f"    ✗ V2Ray link not found in the content.")

                if yaml_url:
                    print(f"    Found Clash YAML URL: {yaml_url}")

                if v2ray_url or yaml_url:
                    results.append((title, v2ray_url or '', yaml_url))
            else:
                print("    ✗ Content box not found.")

            time.sleep(1)

        return results

    def process_results(self, results: List[SubscriptionResult], site_name: str) -> int:
        """
        Processes the raw results by downloading the subscription file(s) for
        each node: the plain `.txt` link and, when available, the Clash Meta
        `.yaml` link.

        Backward compatible: accepts both legacy ``(title, txt_url)`` tuples and
        the extended ``(title, txt_url, yaml_url)`` tuples.

        Args:
            results: A list of result tuples returned by the crawler.
            site_name: The name of the site to use in the final filenames.

        Returns:
            The number of subscription files successfully downloaded.
        """
        if not results:
            print(f"\n✗ No results obtained from {site_name}.")
            return 0

        downloaded = 0
        print(f"\nStarting download process for {site_name} ({len(results)} nodes)...")
        print("-" * 50)

        for idx, entry in enumerate(results, 1):
            # Backward-compatible unpack: 2-tuple (legacy) or 3-tuple (with yaml).
            title = entry[0]
            txt_url: Optional[str] = entry[1] or None
            yaml_url: Optional[str] = entry[2] if len(entry) > 2 else None

            # Self-Documenting Naming: Clean the title for file system safety
            safe_title = re.sub(r'[^\w\u4e00-\u9fff-]', '_', title)[:50]

            print(f"\n[{idx}] Downloading: {title}")

            # --- 1) Plain .txt subscription (V2Ray / 小火箭 / winxray / Clash 通用) ---
            if txt_url:
                txt_filename = f"{site_name}_{idx}_{safe_title}_v2ray.txt"
                print(f"    Source (txt):  {txt_url}")
                downloaded += self._download_subscription(txt_url, txt_filename)
            else:
                print("    ✗ Skipped: no .txt subscription link.")

            # --- 2) Clash Meta subscription (.yaml) ---
            if yaml_url:
                yaml_filename = f"{site_name}_{idx}_{safe_title}_clash.yaml"
                print(f"    Source (yaml): {yaml_url}")
                downloaded += self._download_subscription(yaml_url, yaml_filename)
            else:
                print("    ✗ Skipped: no .yaml subscription link.")

            time.sleep(0.5)

        return downloaded

    def _download_subscription(self, url: str, filename: str) -> bool:
        """Handles the download operation for a single subscription link."""
        try:
            # Some subscription hosts stall on reused keep-alive connections.
            response = self.session.get(url, timeout=TIMEOUT_SECONDS,
                                        headers={'Connection': 'close'})
            response.encoding = 'utf-8'
            # Use the save method for consistency
            success = self._save_content(filename, response.text)
            return success
        except requests.RequestException as e:
            print(f"✗ Download failed for {url} ({filename}): {type(e).__name__}")
            return False
