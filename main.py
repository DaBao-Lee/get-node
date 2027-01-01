"""
Entry point for the node crawler: orchestrates website scraping, GitHub
subscription fetching, and generation of the merged base64 subscription.
"""

import base64
import io
import json
import os
import sys
from contextlib import contextmanager
from datetime import datetime
from typing import List, Optional

import config
from scripts.github_parser import GitHubNodeFetcher, decode_node_lines, resolve_proxies
from scripts.qilan_parser import QilanParser
from scripts.site_crawler import SiteCrawler, MIBEI_BASE_URL, YUDOU_BASE_URL

# --- Configuration Constants ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE64_OUTPUT_FILE = os.path.join(SCRIPT_DIR, "base64")
DEFAULT_OUTPUT_DIRECTORY = config.OUTPUT_DIRECTORY


def clean_existing_nodes(output_directory: str) -> List[str]:
    """
    Deletes all existing subscription files (.txt and .yaml/.yml) within the
    specified output directory.

    Args:
        output_directory: The directory to clean.

    Returns:
        A list of filenames that were successfully deleted.
    """
    deleted_files: List[str] = []
    if not os.path.isdir(output_directory):
        print(f"Directory does not exist: {output_directory}")
        return deleted_files

    print(f"--- Starting cleanup in: {output_directory} ---")

    # Both the plain .txt subscriptions and the Clash Meta .yaml subscriptions
    # are produced by this crawler, so both must be cleared before a fresh run.
    cleanup_extensions = (".txt", ".yaml", ".yml")

    for filename in os.listdir(output_directory):
        if filename.endswith(cleanup_extensions):
            filepath = os.path.join(output_directory, filename)
            try:
                os.remove(filepath)
                print(f"✓ Deleted file: {filename}")
                deleted_files.append(filename)
            except OSError as e:
                print(f"✗ Error deleting file {filename}: {e}")

    print("--- Cleanup complete ---")
    return deleted_files


def extract_node_ip(line: str) -> Optional[str]:
    """
    Returns the server address (IP or hostname) of a share link, used as the
    deduplication key. Returns None when the link cannot be parsed.
    """
    if '://' not in line:
        return None
    scheme, rest = line.split('://', 1)

    if scheme.lower() == 'vmess':
        try:
            padded = rest + '=' * (-len(rest) % 4)
            data = json.loads(base64.b64decode(padded).decode('utf-8'))
            address = data.get('add')
        except (ValueError, UnicodeDecodeError):
            return None
    else:
        # User info may contain '@' in rare cases; the host follows the last '@'.
        hostport = rest.rsplit('@', 1)[-1] if '@' in rest else rest
        hostport = hostport.split('?', 1)[0].split('#', 1)[0].split('/', 1)[0]
        if hostport.startswith('['):
            address = hostport[1:].split(']', 1)[0]
        else:
            address = hostport.rsplit(':', 1)[0]

    if not address:
        return None
    return address.strip().strip('[]').lower()


def has_today_subscriptions(output_directory: str) -> bool:
    """
    Returns True when nodes_output already contains both a `.txt` and a
    `.yaml`/`.yml` subscription modified today (local calendar date).

    The GitHub and qilan subscriptions are excluded because they refresh on
    every run and would otherwise make stale site files look fresh. Checking
    today's date instead of a rolling multi-day window ensures the latest
    posts of a new day are always crawled, while repeated runs on the same
    day still skip site crawling.
    """
    if not os.path.isdir(output_directory):
        return False

    today = datetime.now().date()
    has_txt = False
    has_yaml = False

    excluded = {config.GITHUB_OUTPUT_FILENAME, config.QILAN_OUTPUT_FILENAME}
    for filename in os.listdir(output_directory):
        if filename in excluded:
            continue
        if filename.endswith('.txt'):
            is_yaml = False
        elif filename.endswith(('.yaml', '.yml')):
            is_yaml = True
        else:
            continue

        try:
            mtime = os.path.getmtime(os.path.join(output_directory, filename))
        except OSError:
            continue

        if datetime.fromtimestamp(mtime).date() == today:
            if is_yaml:
                has_yaml = True
            else:
                has_txt = True
        if has_txt and has_yaml:
            return True

    return False


def write_base64_subscription(output_directory: str = 'nodes_output',
                              target_path: str = BASE64_OUTPUT_FILE) -> Optional[str]:
    """
    Merges every `.txt` subscription in the output directory into one
    base64-encoded blob, deduplicated by server IP/host, and writes it to the
    repository root ``base64`` file.

    Args:
        output_directory: Directory holding the downloaded ``.txt`` subscriptions.
        target_path: Destination file for the merged base64 subscription.

    Returns:
        The ``target_path`` on success, or ``None`` when there were no nodes.
    """
    if not os.path.isdir(output_directory):
        print(f"Directory does not exist: {output_directory}")
        return None

    txt_files = sorted(
        os.path.join(output_directory, name)
        for name in os.listdir(output_directory)
        if name.endswith('.txt')
    )

    node_lines: List[str] = []
    seen = set()

    for filepath in txt_files:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
        except IOError as e:
            print(f"✗ Failed to read {filepath}: {e}")
            continue

        before = len(node_lines)
        for line in decode_node_lines(content):
            # Same IP/host with a different port, protocol or remark counts as a duplicate.
            key = extract_node_ip(line) or line
            if key not in seen:
                seen.add(key)
                node_lines.append(line)
        print(f"✓ {os.path.basename(filepath)}: {len(node_lines) - before} new nodes")

    if not node_lines:
        print("✗ No nodes found, base64 subscription was not updated.")
        return None

    encoded = base64.b64encode('\n'.join(node_lines).encode('utf-8')).decode('ascii')
    try:
        with open(target_path, 'w', encoding='utf-8') as f:
            f.write(encoded)
    except IOError as e:
        print(f"✗ Failed to write {target_path}: {e}")
        return None

    print(f"\n✅ Base64 subscription saved: {target_path} "
          f"({len(node_lines)} nodes from {len(txt_files)} files)")
    return target_path


@contextmanager
def quiet():
    """Suppresses detailed crawler logs unless config.VERBOSE is enabled."""
    if config.VERBOSE:
        yield
        return
    captured = io.StringIO()
    original = sys.stdout
    sys.stdout = captured
    try:
        yield
    finally:
        sys.stdout = original


def count_txt_nodes(output_directory: str, prefix: str = '') -> int:
    """Counts node links inside the matching ``.txt`` files of a directory."""
    if not os.path.isdir(output_directory):
        return 0
    total = 0
    for name in os.listdir(output_directory):
        if name.startswith(prefix) and name.endswith('.txt'):
            try:
                with open(os.path.join(output_directory, name), encoding='utf-8') as f:
                    total += len(decode_node_lines(f.read()))
            except IOError:
                continue
    return total


def print_startup_info(qilan_parser: QilanParser,
                       output_directory: str,
                       limit: int) -> None:
    """Shows environment probes and per-source configuration before crawling."""
    proxies = resolve_proxies(config.GITHUB_SOURCE_URL)
    proxy = proxies.get('https') or proxies.get('all') or ''
    cookie_ok = bool(config.QILAN_COOKIE)

    print("\n" + "=" * 60)
    print("Crawl Configuration")
    print("=" * 60)
    print("[Environment]")
    print(f"  Proxy        : {'✓ ' + proxy if proxy else '✗ none detected (GitHub may fail on direct connection; qilan tries direct first)'}")
    print(f"  qilan Cookie : {'✓ provided' if cookie_ok else '✗ missing (qilan will not return share links)'}")
    print("\n[Sources]")
    print(f"  Website crawl : {'enabled' if config.ENABLE_SITE_CRAWL else 'disabled'}")
    print(f"    Sites       : yudou99 ({YUDOU_BASE_URL}), mibei77 ({MIBEI_BASE_URL})")
    print(f"    Limit       : {limit} posts/site; skip if already crawled today")
    print(f"  GitHub        : {'enabled' if config.ENABLE_GITHUB else 'disabled'}")
    print(f"    URL         : {config.GITHUB_SOURCE_URL}")
    print(f"    Output      : {config.GITHUB_OUTPUT_FILENAME}; max {config.GITHUB_MAX_ATTEMPTS} attempts"
          f" (wait {config.GITHUB_RETRY_WAIT_SECONDS}s between failures)")
    print(f"  qilan API     : {'enabled' if config.ENABLE_QILAN else 'disabled'}")
    print(f"    URL         : {qilan_parser.url}")
    print(f"    Limit       : {config.QILAN_LIMIT}; output {config.QILAN_OUTPUT_FILENAME} (base64)")
    print("\n[Output]")
    print(f"  Directory    : {os.path.abspath(output_directory)}")
    print(f"  Subscription : {BASE64_OUTPUT_FILE}")
    print("=" * 60)
    print("Starting crawl...\n")


def main(limit: Optional[int] = None,
         output_directory: str = DEFAULT_OUTPUT_DIRECTORY) -> None:
    """
    Executes the full crawling workflow.

    Args:
        limit: The number of latest posts to crawl from each site; defaults
            to ``config.SITE_CRAWL_LIMIT``.
        output_directory: The local directory where subscription files are saved.
    """
    if limit is None:
        limit = config.SITE_CRAWL_LIMIT

    crawler = SiteCrawler(output_directory)
    github_fetcher = GitHubNodeFetcher(output_directory)
    qilan_parser = QilanParser(output_directory)
    print_startup_info(qilan_parser, output_directory, limit)

    summary = {}

    # 1. Website crawling (yudou99 / mibei77)
    if not config.ENABLE_SITE_CRAWL:
        summary['site'] = ('disabled', 0, 0, 0, 0)
        print("[1/4] Website crawl: - disabled")
    elif has_today_subscriptions(output_directory):
        cached_files = len([
            n for n in os.listdir(output_directory)
            if n.startswith(('yudou789_', 'mibei77_'))
            and n.endswith(('.txt', '.yaml', '.yml'))
        ]) if os.path.isdir(output_directory) else 0
        summary['site'] = ('skipped', count_txt_nodes(output_directory, 'yudou789_'),
                           count_txt_nodes(output_directory, 'mibei77_'), cached_files, 0)
        print(f"[1/4] Website crawl: ⏭ skipped (site files already crawled today) | retries: 0")
    else:
        with quiet():
            clean_existing_nodes(output_directory)
            yudou_results = crawler.crawl_yudou789(limit=limit)
            yudou_files = crawler.process_results(yudou_results, 'yudou789')
            mibei_results = crawler.crawl_mibei77(limit=limit)
            mibei_files = crawler.process_results(mibei_results, 'mibei77')
        yudou_nodes = count_txt_nodes(output_directory, 'yudou789_')
        mibei_nodes = count_txt_nodes(output_directory, 'mibei77_')
        ok = (yudou_files + mibei_files) > 0
        summary['site'] = ('OK' if ok else 'FAILED', yudou_nodes, mibei_nodes,
                           yudou_files + mibei_files, 0)
        print(f"[1/4] Website crawl: {'✓ OK' if ok else '✗ FAILED'} | retries: 0 | "
              f"nodes: yudou99 {yudou_nodes}, mibei77 {mibei_nodes} "
              f"({yudou_files + mibei_files} subscription files)")

    # 2. GitHub subscription (with retries and wait)
    if config.ENABLE_GITHUB:
        with quiet():
            github_ok = github_fetcher.fetch()
        retries = max(0, github_fetcher.last_attempts - 1)
        summary['github'] = ('OK' if github_ok else 'FAILED',
                             github_fetcher.last_node_count, retries)
        print(f"[2/4] GitHub       : {'✓ OK' if github_ok else '✗ FAILED'} | "
              f"retries: {retries} | nodes: {github_fetcher.last_node_count}")
    else:
        summary['github'] = ('disabled', 0, 0)
        print("[2/4] GitHub       : - disabled")

    # 3. Qilan API
    if config.ENABLE_QILAN:
        with quiet():
            qilan_ok = qilan_parser.run()
        summary['qilan'] = ('OK' if qilan_ok else 'FAILED', qilan_parser.last_link_count, 0)
        print(f"[3/4] qilan API    : {'✓ OK' if qilan_ok else '✗ FAILED'} | "
              f"retries: 0 | nodes: {qilan_parser.last_link_count}")
    else:
        summary['qilan'] = ('disabled', 0, 0)
        print("[3/4] qilan API    : - disabled")

    # 4. Deduplicate and merge the three sources' .txt subscriptions
    with quiet():
        target_path = write_base64_subscription(output_directory)
    raw_nodes = count_txt_nodes(output_directory)
    txt_count = len([n for n in os.listdir(output_directory) if n.endswith('.txt')]) \
        if os.path.isdir(output_directory) else 0
    try:
        with open(target_path, encoding='utf-8') as f:
            merged_nodes = len(decode_node_lines(f.read()))
    except (IOError, TypeError):
        merged_nodes = 0
    print(f"[4/4] Merge & dedup: {'✓ done' if target_path else '✗ no nodes'} | "
          f"raw {raw_nodes} → {merged_nodes} unique nodes ({txt_count} txt files)")

    site_status, yudou_nodes, mibei_nodes, site_files, site_retries = summary['site']
    gh_status, gh_nodes, gh_retries = summary['github']
    qilan_status, qilan_nodes, qilan_retries = summary['qilan']
    print("\n" + "=" * 60)
    print("Crawl Summary")
    print("=" * 60)
    print(f"  Website crawl : {site_status} (retries: {site_retries}) | "
          f"yudou99 {yudou_nodes}, mibei77 {mibei_nodes} | {site_files} files")
    print(f"  GitHub        : {gh_status} (retries: {gh_retries}) | {gh_nodes} nodes")
    print(f"  qilan API     : {qilan_status} (retries: {qilan_retries}) | {qilan_nodes} nodes")
    print("  " + "-" * 56)
    print(f"  Merged        : {raw_nodes} → {merged_nodes} nodes "
          f"({raw_nodes - merged_nodes} duplicates removed)")
    print(f"  Subscription  : {target_path or BASE64_OUTPUT_FILE}")
    print("=" * 60)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠ User interrupted the process.")
    except Exception as e:
        print(f"\n✗ Critical Error during execution: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
