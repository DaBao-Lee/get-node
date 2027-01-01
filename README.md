# 🌐 get-node

> An auto-updating free proxy subscription for v2rayN, v2rayNG, NekoBox, FlClash, and Shadowrocket. The script scrapes public Chinese node-sharing sites and merges the latest batch of nodes into a single deduplicated list.

**Subscription URL**, paste into any client that supports base64 subscriptions:

```
https://raw.githubusercontent.com/DaBao-Lee/V2RayN-NodeShare/main/base64
```

This file is a standard subscription consisting of one base64 string; decoding it yields share links one per line, including vless, trojan, ss, and other protocols. Clients decode it automatically — you do not need to import nodes one by one manually.

---

## Quick Start

1. Copy the subscription URL `https://raw.githubusercontent.com/DaBao-Lee/V2RayN-NodeShare/main/base64`.
2. In v2rayN on Windows, open the subscription server settings, paste the URL and confirm, then go to the Servers menu and run a speed test on all servers; right-click the node with the lowest latency and set it as the active server.
3. In v2rayNG or NekoBox on Android, open the subscription menu in the top right, choose Add Subscription, paste the URL and save, then pull to refresh and run a speed test.
4. In Shadowrocket on iOS, choose Add Subscription, leave the type at its default and paste the URL. Stash and Clash-style clients require a YAML config; use the latest clash config file in the `nodes_output` directory of this repository.
5. Use rule mode or per-app proxying rather than global mode. Let domestic traffic go direct and only route the required domains through the node for better speed and compatibility.
6. If you cannot connect, update the subscription, switch nodes, and switch protocols in order — for example, if hysteria2 does not work, try vless or trojan. Free nodes going dead is normal and does not mean your network is broken.

---

## 💻 Client Downloads

| Platform | Where to get it |
|----------|-----------------|
| 💻 Windows | <https://github.com/2dust/v2rayN/releases> |
| 🐧 Linux | <https://github.com/2dust/v2rayN/releases> |
| 📱 Android | <https://github.com/2dust/v2rayNG/releases> |
| 🍎 iOS | Search for Shadowrocket or Stash in the App Store; usually requires a non-Mainland-China Apple ID |
| 🖥 Cross-platform GUI clients | <https://github.com/chen08209/FlClash/releases>, <https://github.com/hiddify/hiddify-next/releases> |

Only download clients from official repositories. Third-party modified builds of v2rayN are a common malware vector — a tampered client can read every subscription you import.

---

## 💻 Import Guides by Client

| Client | Platform | How to import |
|--------|----------|---------------|
| **v2rayN** | Windows | Add a subscription server from the subscription menu, paste the URL, then run a speed test from the Servers menu |
| **v2rayNG** | Android | Tap the plus sign on the subscription page, paste the URL, refresh and run a speed test |
| **NekoBox / Hiddify** | Android, iOS, desktop | Add the subscription URL on the profiles page |
| **FlClash** | Android, desktop | Add a remote config on the config page and enter the subscription URL |
| **Shadowrocket** | iOS | Add a subscription on the subscription page and paste the URL |
| **Stash / Surge** | iOS | Requires a YAML config; use the latest clash config file in the `nodes_output` directory of this repository |
| **sing-box** | All platforms | Use a `url` subscription block pointing to the same URL, or import nodes one by one |

After importing, always run a latency test and pick the lowest-latency working node. The free node list is ordered by source, not by quality.

---

## ⚙️ How the List Is Generated

```
get-node/
├── main.py                    entry point: orchestrates sources and generates base64
├── config.py                  debug-friendly settings (limits, URLs, source switches)
├── nodes_output/              raw subscriptions from each source for the current day
│   ├── yudou789_1_..._v2ray.txt    and   yudou789_1_..._clash.yaml
│   ├── mibei77_1_..._v2ray.txt     and   mibei77_1_..._clash.yaml
│   ├── kooker.jp.txt              GitHub-hosted subscription
│   └── qilan.txt                  share links parsed from the qilan API
├── base64                     merged and IP-deduplicated subscription for publishing
├── commit.sh / commit.bat     local-only helper scripts (gitignored)
├── .env                       local-only QILAN_COOKIE (gitignored, not committed)
├── scripts/                   auxiliary modules
│   ├── site_crawler.py            scrapes yudou99/mibei77 and downloads .txt/.yaml subscriptions
│   ├── github_parser.py           fetches and parses the GitHub-hosted subscription
│   └── qilan_parser.py            fetches node info from the qilan API and extracts share links
└── README.md
```

`main.py` calls `scripts/site_crawler.py`, `scripts/github_parser.py` and `scripts/qilan_parser.py` and runs through the following steps.

1. Prints the startup configuration (proxy detection, qilan cookie status, per-source limits and URLs), then checks whether `nodes_output` already has both a `.txt` and a `.yaml`/`.yml` subscription modified today (ignoring `kooker.jp.txt` and `qilan.txt`). If so, site crawling is skipped and only the refreshing GitHub and qilan subscriptions are fetched; otherwise old `.txt`, `.yaml` and `.yml` files are removed before a fresh crawl, so the latest posts of a new day are always picked up. Detailed crawl logs are hidden by default; each source reports success/failure, retries and node counts, followed by a summary.
2. Scrapes the listing pages of yudou99.com and mibei77.com and takes the two latest posts from each site. Both sites list posts as `a` tags inside `h2.item-heading`; subscription links live in the detail page body — yudou99 uses the `cl-hidden-content` container, while mibei77 uses `wp-posts-content` or the unlocked content container.
3. Extracts both `txt` and `yaml` subscription links from each post body. Upstream pages often concatenate the two URLs with no space between them, so the parser inserts a newline before each `http` before matching, preventing a single regex from swallowing both links into one invalid URL.
4. Downloads the `txt` subscriptions in the common V2Ray / Shadowrocket / NekoBox format and the `yaml` subscriptions in Clash Meta format, saving all of them to `nodes_output`.
5. Fetches the GitHub-hosted subscription from `kooker/FreeSubsCheck` into `nodes_output/kooker.jp.txt`, retrying up to `GITHUB_MAX_ATTEMPTS` attempts with a 5-second wait between failures.
6. Requests the qilan node API with the `limit` query parameter from `config.QILAN_LIMIT` and the session cookie from `config.QILAN_COOKIE`, trying a direct connection first and falling back to the configured proxy only when direct fetching fails. Extracts share links from the returned node entries, base64-encodes them and saves the blob to `nodes_output/qilan.txt`. Without the cookie the API returns empty `link` fields and caps results at 50; no file is written when no links are available.
7. Decodes every `txt` file from the three sources (website crawl, GitHub, qilan), deduplicates by server IP/host in order of first appearance across all of them, then base64-encodes the merged links and writes the result to `base64` in the repository root. If the run yields no nodes, the existing `base64` file is left unchanged.
8. Publishes using `commit.sh` or `commit.bat`, which stages all changes, commits with the current timestamp as the message, and pushes. Both helper scripts are ignored by `.gitignore` and kept local only.

GitHub Actions is not configured for this repository; updates are only pushed after manually rerunning the scraper locally.

---

## 🔁 Running the Scraper Yourself

```bash
pip install requests beautifulsoup4
python main.py
```

Most debug-friendly settings live in `config.py`:

| Name | Default | Purpose |
|------|---------|---------|
| `OUTPUT_DIRECTORY` | `nodes_output` | Directory where raw subscriptions are saved |
| `SITE_CRAWL_LIMIT` | `2` | Website crawl limit: number of latest posts fetched per site; site crawling is skipped only if both `.txt` and `.yaml` files were already downloaded today |
| `QILAN_LIMIT` | `100` | Qilan API `limit` query parameter: number of node entries requested (unrelated to `SITE_CRAWL_LIMIT`) |
| `QILAN_API_URL` | `qilan.de/api/nodes?...&limit={limit}&...` | Qilan API URL template; `{limit}` is replaced by `QILAN_LIMIT` |
| `QILAN_OUTPUT_FILENAME` | `qilan.txt` | Filename for share links parsed from the qilan API |
| `QILAN_COOKIE` | empty (loaded from `.env` or `QILAN_COOKIE` env var) | Cookie sent to qilan so share links and `limit` > 50 are returned; `.env` is gitignored |
| `TIMEOUT_SECONDS` | `10` | Timeout in seconds for each HTTP request |
| `GITHUB_SOURCE_URL` | `kooker/FreeSubsCheck` raw `base64.txt` | GitHub subscription URL |
| `GITHUB_MAX_ATTEMPTS` | `2` | Maximum attempts for the GitHub subscription |
| `GITHUB_RETRY_WAIT_SECONDS` | `5` | Wait in seconds between GitHub retry attempts |
| `PROXY_URL` | `None` | Explicit proxy for GitHub and qilan; `None` uses environment / GNOME system proxy |
| `ENABLE_SITE_CRAWL` / `ENABLE_GITHUB` / `ENABLE_QILAN` | `True` | Debug switches to skip any individual source |
| `VERBOSE` | `False` | Show full detailed crawl logs instead of the concise status lines |

`BASE64_OUTPUT_FILE` in `main.py` (`base64` in the repository root) is the output path of the published subscription.

Note: qilan requires a valid session cookie to return share links and more than 50 entries. Put it in the gitignored `.env` file as `QILAN_COOKIE=...` (or set the `QILAN_COOKIE` environment variable, which takes precedence); when the cookie expires, update `.env`. `QilanParser` skips entries without a link.

GitHub respects `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` environment variables, falls back to GNOME desktop proxy settings (`org.gnome.system.proxy`) on Linux or the system proxy from the registry on Windows, and normalizes `socks://` to `socks5h://` automatically. Set `PROXY_URL` in `config.py` to force a specific proxy; qilan only uses these proxy settings as a fallback after a direct request fails. Check the proxy line in the startup configuration; if no proxy is detected and GitHub raw is blocked, set `HTTPS_PROXY=http://127.0.0.1:<port>` in the same terminal.

If `nodes_output` already contains files and you only want to regenerate the merged subscription, run:

```bash
python -c "import main; main.write_base64_subscription()"
```

---

## 📡 More Free Node Sources

It is a good idea to keep several sources on hand so a single upstream failure does not leave you without a connection.

| Provider | URL |
|----------|-----|
| 🎯 85la | <https://www.85la.com/> |
| 🐣 xiaoqie | <https://lovetoshare.top/> |
| 🧠 kejiwangluo | <https://www.xinye.eu.org/> |
| 🐙 yudou99 | <https://www.yudou99.com/> |
| ⚡ runfacishan | <https://d.zrf.me/vless-base64> |
| 🌀 ripaojiedian | <https://raw.githubusercontent.com/ripaojiedian/freenode/main/sub> |

The last two are subscription URLs you can paste directly; the other sites publish new posts daily.

---

## 🎥 YouTube Node Channels

The following creators regularly post node links and tutorials, and can serve as a fallback when scraped lists stop working.

| Channel | Link |
|---------|------|
| 🌊 Yudou | <https://www.youtube.com/@yudou> |
| 🚀 ZYFXS | <https://www.youtube.com/@ZYFXS> |
| ⚡ Kuaizui | <https://www.youtube.com/@kuaizui> |
| 🔐 SFZY666 | <https://www.youtube.com/@SFZY666> |
| 🧠 Andy_Web3 | <https://www.youtube.com/@Andy_Web3> |
| 🧭 Independent Thinking | <https://www.youtube.com/@独立思维-online> |
| 📦 Resource Sharing Hub | <https://www.youtube.com/@ziyuanfenxiangba> |

Subscription links are usually in the video descriptions.

**Recommended tutorials**

<https://www.youtube.com/watch?v=OOwRoP_SWzk> — demonstrates how to generate your own VLESS nodes with a Cloudflare Worker, so you no longer rely on strangers' exit servers.

<https://www.youtube.com/watch?v=F02YldyO6sk> — a step-by-step guide to using v2rayN on both desktop and mobile.

<https://www.youtube.com/watch?v=Axtc-pfua5w&pp=0gcJCfcAhR29_xXO> — covers four ways to import nodes in the latest v2rayN, plus node grouping.

<https://www.youtube.com/watch?v=M0xbnQTPCCc> — introduces the improvements in the new version of v2rayN.

---

## 🙌 Support This Project

- Star the repository so more people can find this list.
- Fork it and run the scraper on your own schedule; Pull Requests adding new node sources are welcome.
- Open an Issue if there are no working nodes for a full day, or if an upstream page redesign breaks scraping.
- Share this project with anyone who needs it.

---

*Nodes come from public sources and are intended only for interoperability testing and personal use. Both the scraper and the list are provided as-is, with no guarantee of availability, speed, or fitness for any particular purpose.*
