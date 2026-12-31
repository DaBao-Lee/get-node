"""
QilanParser: fetches node information from the qilan API, extracts share links
and saves them as a plain-text subscription to be merged into ``base64``.
"""

import base64
import os
from typing import List, Optional

import requests

import config
from scripts.github_parser import decode_node_lines, resolve_proxies


class QilanParser:
    """
    Requests the qilan node API with a configurable ``limit`` query parameter
    through the configured proxy, parses the returned node entries, and writes
    their share links as a base64 blob to ``nodes_output/qilan.txt``.
    """

    def __init__(
        self,
        output_directory: Optional[str] = None,
        limit: Optional[int] = None,
        api_url: Optional[str] = None,
        filename: Optional[str] = None,
    ):
        self.output_directory = output_directory or config.OUTPUT_DIRECTORY
        self.limit = config.QILAN_LIMIT if limit is None else limit
        self.api_url = api_url or config.QILAN_API_URL
        self.filename = filename or config.QILAN_OUTPUT_FILENAME
        self.session = requests.Session()
        self.session.headers.update(config.DEFAULT_HEADERS)
        if config.QILAN_COOKIE:
            self.session.headers['Cookie'] = config.QILAN_COOKIE
        self.last_link_count = 0

    @property
    def url(self) -> str:
        """Builds the API URL with the configured ``limit`` query parameter."""
        return self.api_url.format(limit=self.limit) if '{limit}' in self.api_url else self.api_url

    def fetch(self) -> List[str]:
        """
        Fetches node entries and returns their share links (one per line).

        Only the ``link`` field of each entry carries a usable share link; the
        public API currently leaves it empty (share links require login), so
        entries without a link are skipped.
        """
        url = self.url
        print(f"\nFetching qilan nodes: {url}")
        proxies = resolve_proxies(url)
        active_proxy = proxies.get('https') or proxies.get('all') or 'none (direct)'
        print(f"    Proxy: {active_proxy}")
        print(f"    Cookie: {'enabled' if self.session.headers.get('Cookie') else 'none'}")
        if active_proxy == 'none (direct)':
            print("    ✗ No proxy configured for qilan; set PROXY_URL in config.py or HTTPS_PROXY.")
        try:
            response = self.session.get(
                url, timeout=config.TIMEOUT_SECONDS,
                headers={'Connection': 'close'}, proxies=proxies
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as e:
            print(f"    ✗ Request failed: {type(e).__name__} - {e}")
            return []

        entries = payload.get('data') if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            print(f"    ✗ Unexpected response shape: {type(payload).__name__}")
            return []

        links: List[str] = []
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            raw_link = str(entry.get('link') or '').strip()
            if not raw_link:
                continue
            for line in decode_node_lines(raw_link):
                if line and line not in seen:
                    seen.add(line)
                    links.append(line)

        self.last_link_count = len(links)
        print(f"    Received {len(entries)} node entries, extracted {len(links)} share links")
        if not links:
            print("    ✗ No share links found in the qilan response.")
        return links

    def save(self, links: List[str]) -> bool:
        """Base64-encodes the share links and writes the blob to the output directory."""
        if not links:
            return False
        encoded = base64.b64encode('\n'.join(links).encode('utf-8')).decode('ascii')
        filepath = os.path.join(self.output_directory, self.filename)
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(encoded)
            print(f"✓ Saved: {filepath} ({len(links)} links, base64)")
            return True
        except IOError as e:
            print(f"✗ File save error for {self.filename}: {e}")
            return False

    def run(self) -> bool:
        """Fetches and saves qilan nodes; returns True when links were saved."""
        return self.save(self.fetch())


def fetch_qilan_nodes(output_directory: Optional[str] = None,
                      limit: Optional[int] = None) -> bool:
    """Convenience wrapper for :meth:`QilanParser.run`."""
    return QilanParser(output_directory=output_directory, limit=limit).run()
