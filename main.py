"""
Entry point for the node crawler: orchestrates website scraping, GitHub
subscription fetching, and generation of the merged base64 subscription.
"""

import base64
import io
import json
import os
import sys
import time
from contextlib import contextmanager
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


def has_recent_subscriptions(output_directory: str, days: int = 2) -> bool:
    """
    Returns True when nodes_output already contains both a `.txt` and a
    `.yaml`/`.yml` subscription modified within ``days`` days.

    The GitHub subscription is excluded because it refreshes on every run
    and would otherwise make stale site files look fresh.
    """
    if not os.path.isdir(output_directory):
        return False

    cutoff = time.time() - days * 86400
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

        if mtime >= cutoff:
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
    print("爬取配置")
    print("=" * 60)
    print("[环境探测]")
    print(f"  代理        : {'✓ ' + proxy if proxy else '✗ 未检测到代理（GitHub / qilan 可能直连失败）'}")
    print(f"  qilan Cookie: {'✓ 已提供' if cookie_ok else '✗ 未提供（qilan 无法返回分享链接）'}")
    print("\n[爬取方式]")
    print(f"  网站抓取  : {'启用' if config.ENABLE_SITE_CRAWL else '关闭'}")
    print(f"    站点    : yudou99 ({YUDOU_BASE_URL}), mibei77 ({MIBEI_BASE_URL})")
    print(f"    limit   : {limit} 篇/站；缓存新鲜窗口 {limit} 天")
    print(f"  GitHub    : {'启用' if config.ENABLE_GITHUB else '关闭'}")
    print(f"    地址    : {config.GITHUB_SOURCE_URL}")
    print(f"    输出    : {config.GITHUB_OUTPUT_FILENAME}；最大重试 {config.GITHUB_MAX_ATTEMPTS} 次"
          f"（间隔 {config.GITHUB_RETRY_WAIT_SECONDS} 秒）")
    print(f"  qilan API : {'启用' if config.ENABLE_QILAN else '关闭'}")
    print(f"    地址    : {qilan_parser.url}")
    print(f"    limit   : {config.QILAN_LIMIT}；"
          f"输出 {config.QILAN_OUTPUT_FILENAME} (base64)")
    print("\n[输出]")
    print(f"  目录      : {os.path.abspath(output_directory)}")
    print(f"  合并订阅  : {BASE64_OUTPUT_FILE}")
    print("=" * 60)
    print("开始爬取...\n")


def main(limit: Optional[int] = None,
         output_directory: str = DEFAULT_OUTPUT_DIRECTORY) -> None:
    """
    Executes the full crawling workflow.

    Args:
        limit: The number of latest posts to crawl from each site, and the
            freshness window in days for skipping site crawling; defaults to
            ``config.SITE_CRAWL_LIMIT``.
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
        summary['site'] = ('关闭', 0, 0, 0, '否')
        print("[1/4] 网站抓取: - 已关闭")
    elif has_recent_subscriptions(output_directory, days=limit):
        cached_files = len([
            n for n in os.listdir(output_directory)
            if n.startswith(('yudou789_', 'mibei77_'))
            and n.endswith(('.txt', '.yaml', '.yml'))
        ]) if os.path.isdir(output_directory) else 0
        summary['site'] = ('跳过缓存', count_txt_nodes(output_directory, 'yudou789_'),
                           count_txt_nodes(output_directory, 'mibei77_'), cached_files, '否')
        print(f"[1/4] 网站抓取: ⏭ 跳过（{limit} 天内已有站点订阅文件）| 重试: 否")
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
        summary['site'] = ('成功' if ok else '失败', yudou_nodes, mibei_nodes,
                           yudou_files + mibei_files, '否')
        print(f"[1/4] 网站抓取: {'✓ 成功' if ok else '✗ 失败'} | 重试: 否 | "
              f"节点: yudou99 {yudou_nodes}, mibei77 {mibei_nodes} "
              f"({yudou_files + mibei_files} 个订阅文件)")

    # 2. GitHub subscription (with retries and wait)
    if config.ENABLE_GITHUB:
        with quiet():
            github_ok = github_fetcher.fetch()
        retries = max(0, github_fetcher.last_attempts - 1)
        summary['github'] = ('成功' if github_ok else '失败',
                             github_fetcher.last_node_count, retries)
        print(f"[2/4] GitHub订阅: {'✓ 成功' if github_ok else '✗ 失败'} | "
              f"重试: {retries} 次 | 节点: {github_fetcher.last_node_count}")
    else:
        summary['github'] = ('关闭', 0, 0)
        print("[2/4] GitHub订阅: - 已关闭")

    # 3. Qilan API
    if config.ENABLE_QILAN:
        with quiet():
            qilan_ok = qilan_parser.run()
        summary['qilan'] = ('成功' if qilan_ok else '失败', qilan_parser.last_link_count, 0)
        print(f"[3/4] qilan API : {'✓ 成功' if qilan_ok else '✗ 失败'} | "
              f"重试: 0 次 | 节点: {qilan_parser.last_link_count}")
    else:
        summary['qilan'] = ('关闭', 0, 0)
        print("[3/4] qilan API : - 已关闭")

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
    print(f"[4/4] 去重合并  : {'✓ 完成' if target_path else '✗ 无节点'} | "
          f"原始 {raw_nodes} → 去重后 {merged_nodes} 个节点 ({txt_count} 个订阅文件)")

    site_status, yudou_nodes, mibei_nodes, site_files, site_retries = summary['site']
    gh_status, gh_nodes, gh_retries = summary['github']
    qilan_status, qilan_nodes, qilan_retries = summary['qilan']
    print("\n" + "=" * 60)
    print("爬取汇总")
    print("=" * 60)
    print(f"  网站抓取  : {site_status}（重试 {site_retries}） | "
          f"yudou99 {yudou_nodes}, mibei77 {mibei_nodes} | {site_files} 个文件")
    print(f"  GitHub    : {gh_status}（重试 {gh_retries} 次） | {gh_nodes} 个节点")
    print(f"  qilan API : {qilan_status}（重试 {qilan_retries} 次） | {qilan_nodes} 个节点")
    print("  " + "-" * 56)
    print(f"  去重合并  : {raw_nodes} → {merged_nodes} 个节点（去重 {raw_nodes - merged_nodes} 个）")
    print(f"  订阅输出  : {target_path or BASE64_OUTPUT_FILE}")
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
