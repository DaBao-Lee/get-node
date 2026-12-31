"""
GitHubNodeFetcher: fetches and parses node subscriptions hosted on GitHub raw,
with proxy resolution and retry handling.
"""

import base64
import os
import re
import subprocess
import time
from typing import List

import requests

import config
from config import (
    DEFAULT_HEADERS,
    GITHUB_MAX_ATTEMPTS,
    GITHUB_OUTPUT_FILENAME,
    GITHUB_RETRY_WAIT_SECONDS,
    GITHUB_SOURCE_URL,
    TIMEOUT_SECONDS,
)

NODE_LINK_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9+.\-]*://')


def decode_node_lines(content: str) -> List[str]:
    """
    Returns the plain node links (one per line) carried by a subscription body.

    GitHub subscriptions are usually a single base64 blob, but plain text
    subscriptions are also accepted.
    """
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if lines and all(NODE_LINK_RE.match(line) for line in lines):
        return lines

    try:
        decoded = base64.b64decode(''.join(lines), validate=True).decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return lines

    return [line.strip() for line in decoded.splitlines() if line.strip()]


def _get_gnome_system_proxy() -> dict:
    """
    Reads GNOME's manual desktop proxy settings via gsettings. Linux browsers
    honor these settings, but Python's requests only reads environment variables.
    """
    def get_setting(path: str, key: str) -> str:
        try:
            return subprocess.check_output(
                ['gsettings', 'get', path, key], text=True, timeout=2
            ).strip().strip("'")
        except (OSError, subprocess.SubprocessError):
            return ''

    if get_setting('org.gnome.system.proxy', 'mode') != 'manual':
        return {}

    proxies = {}
    for scheme in ('http', 'https'):
        host = get_setting(f'org.gnome.system.proxy.{scheme}', 'host')
        port = get_setting(f'org.gnome.system.proxy.{scheme}', 'port')
        if host and port.isdigit():
            proxies[scheme] = f'http://{host}:{port}'
    return proxies


def resolve_proxies(url: str) -> dict:
    """
    Returns the proxy mapping requests will use for ``url``, falling back to
    GNOME desktop proxy settings when no HTTPS proxy is set in the environment,
    and normalizing the ``socks://`` shorthand emitted by some proxy clients to
    ``socks5h://`` so requests/urllib3 can parse it. On Windows, getproxies()
    also reads the system proxy settings from the registry.
    """
    if config.PROXY_URL:
        proxy = config.PROXY_URL
        if proxy.startswith('socks://'):
            proxy = 'socks5h://' + proxy[len('socks://'):]
        return {'http': proxy, 'https': proxy, 'all': proxy}

    proxies = dict(requests.utils.get_environ_proxies(url))
    if not (proxies.get('https') or proxies.get('all')):
        proxies.update(_get_gnome_system_proxy())
    for scheme, value in proxies.items():
        if value.startswith('socks://'):
            proxies[scheme] = 'socks5h://' + value[len('socks://'):]
    return proxies


class GitHubNodeFetcher:
    """
    Downloads subscription content from GitHub raw and saves it to the output
    directory, parsing the body to validate it contains node links.
    """
    def __init__(self, output_directory: str = 'nodes_output'):
        self.output_directory = output_directory
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.last_attempts = 0
        self.last_node_count = 0

    def _save_content(self, filename: str, content: str) -> bool:
        """Saves content to a file in the output directory."""
        filepath = os.path.join(self.output_directory, filename)
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"✓ Saved: {filepath}")
            return True
        except IOError as e:
            print(f"✗ File save error for {filename}: {e}")
            return False

    def fetch(self, url: str = GITHUB_SOURCE_URL,
              filename: str = GITHUB_OUTPUT_FILENAME) -> bool:
        """
        Downloads a subscription directly from GitHub raw, retrying up to
        GITHUB_MAX_ATTEMPTS times with a GITHUB_RETRY_WAIT_SECONDS pause
        between failures.

        Args:
            url: The GitHub raw subscription URL.
            filename: Output filename inside the output directory.

        Returns:
            True when the subscription was saved, False otherwise.
        """
        self.last_attempts = 0
        self.last_node_count = 0
        proxies = resolve_proxies(url)
        active_proxy = proxies.get('https') or proxies.get('all') or 'none (direct)'
        print(f"\nFetching GitHub subscription: {url}")
        print(f"    Proxy: {active_proxy}")
        for attempt in range(1, GITHUB_MAX_ATTEMPTS + 1):
            try:
                response = self.session.get(url, timeout=TIMEOUT_SECONDS,
                                            headers={'Connection': 'close'},
                                            proxies=proxies)
                response.raise_for_status()
                response.encoding = 'utf-8'
                content = response.text
                if not content.strip():
                    raise ValueError("empty subscription content")
                self.last_attempts = attempt
                self.last_node_count = len(decode_node_lines(content))
                print(f"    Attempt {attempt}/{GITHUB_MAX_ATTEMPTS}: received {len(content)} chars")
                return self._save_content(filename, content)
            except (requests.RequestException, ValueError, ImportError) as e:
                print(f"    ✗ Attempt {attempt}/{GITHUB_MAX_ATTEMPTS} failed: "
                      f"{type(e).__name__} - {e}")
                if attempt < GITHUB_MAX_ATTEMPTS:
                    print(f"    Waiting {GITHUB_RETRY_WAIT_SECONDS}s before retry...")
                    time.sleep(GITHUB_RETRY_WAIT_SECONDS)

        if active_proxy == 'none (direct)':
            print("    ✗ No proxy detected for HTTPS: requests connects directly and may be reset.")
            print("      Set HTTPS_PROXY=http://127.0.0.1:<port> in the same terminal, or enable")
            print("      the system proxy of your proxy client (native Windows Python reads it).")
        else:
            print("    ✗ Proxy is configured; check that the proxy client is running, the HTTP")
            print("      port is correct, and raw.githubusercontent.com is routed through it.")
        return False
