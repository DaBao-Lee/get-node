# 🌐 get-node

> 这是一个自动更新的免费代理订阅，适用于 v2rayN、v2rayNG、NekoBox、FlClash 和 Shadowrocket。脚本抓取公开的中文节点分享站点，并把最新一批节点合并去重为一份列表。

**订阅地址**，可粘贴到任何支持 base64 订阅的客户端：

```
https://raw.githubusercontent.com/DaBao-Lee/V2RayN-NodeShare/main/base64
```

该文件是标准订阅内容，由一整段 base64 字符串组成，解码后是按行排列的分享链接，包含 vless、trojan、ss 等协议。客户端会自动解码，你不需要手动逐条导入节点。

---

## 🀄 中文快速上手

1. 复制订阅地址 `https://raw.githubusercontent.com/DaBao-Lee/V2RayN-NodeShare/main/base64`。
2. 在 Windows 的 v2rayN 中打开订阅服务器地址，粘贴订阅地址并确定，然后进入服务器菜单执行全部测速，右键延迟最低的节点并设为活动服务器。
3. 在 Android 的 v2rayNG 或 NekoBox 中打开右上角订阅菜单，选择添加订阅，粘贴订阅地址并保存，下拉刷新后再执行一次测速。
4. 在 iOS 的 Shadowrocket 中打开添加订阅，保持默认类型并粘贴订阅地址即可。Stash 与 Clash 类客户端需要 YAML 配置，请使用本仓库 nodes_output 目录中最新的 clash 配置文件。
5. 使用规则模式或分应用代理，不要开启全局代理。让国内流量直连，只让需要代理的域名走节点，速度和兼容性都会更好。
6. 连不上时依次更新订阅、更换节点、更换协议，例如 hysteria2 不通时切换到 vless 或 trojan。免费节点失效是常态，并不代表你的网络有故障。

---

## 💻 客户端下载

| 平台 | 获取方式 |
|------|----------|
| 💻 Windows | <https://github.com/2dust/v2rayN/releases> |
| 🐧 Linux | <https://github.com/2dust/v2rayN/releases> |
| 📱 Android | <https://github.com/2dust/v2rayNG/releases> |
| 🍎 iOS | 在 App Store 搜索 Shadowrocket 或 Stash，通常需要非中国大陆地区的 Apple ID |
| 🖥 跨平台图形客户端 | <https://github.com/chen08209/FlClash/releases>，<https://github.com/hiddify/hiddify-next/releases> |

请只从官方仓库下载客户端。第三方修改版 v2rayN 是常见的恶意软件渠道，被篡改的客户端能读取你导入的每一个订阅。

---

## 💻 各客户端导入指南

| 客户端 | 平台 | 导入方法 |
|--------|------|----------|
| **v2rayN** | Windows | 进入订阅菜单添加订阅服务器，粘贴订阅地址，再进入服务器菜单执行测速 |
| **v2rayNG** | Android | 在订阅页面点击加号，粘贴订阅地址，刷新后执行测速 |
| **NekoBox / Hiddify** | Android、iOS、桌面端 | 在配置文件页面添加订阅地址 |
| **FlClash** | Android、桌面端 | 在配置页面添加远程配置并填入订阅地址 |
| **Shadowrocket** | iOS | 进入订阅页面添加订阅，粘贴订阅地址 |
| **Stash / Surge** | iOS | 需要 YAML 配置，请使用本仓库 nodes_output 目录中最新的 clash 配置文件 |
| **sing-box** | 全平台 | 使用指向同一地址的 url 订阅配置块，或逐条导入节点 |

导入后务必执行一次延迟测试，并选择延迟最低的可用节点。免费节点列表按来源顺序排列，并不按质量排序。

---

## ⚙️ 列表生成流程

```
get-node/
├── node_get.py               抓取、提取、下载、合并并生成 base64
├── nodes_output/             各来源当日原始订阅
│   ├── yudou789_1_..._v2ray.txt   与   yudou789_1_..._clash.yaml
│   └── mibei77_1_..._v2ray.txt    与   mibei77_1_..._clash.yaml
├── base64                    发布用的合并去重订阅
├── commit.sh / commit.bat    暂存改动、按时间戳提交并推送
└── README.md
```

`node_get.py` 按以下步骤运行。

1. 清理 nodes_output 目录中的 txt、yaml 和 yml 文件，避免把旧日期的结果混入本次运行。
2. 抓取 yudou99.com 和 mibei77.com 的列表页，并取每个站点最新的两篇文章。两个站点都用 h2.item-heading 中的 a 标签列出文章，订阅链接位于详情页正文，其中 yudou99 使用 cl-hidden-content 容器，mibei77 使用 wp-posts-content 容器或解锁后的内容容器。
3. 从每篇文章正文提取 txt 和 yaml 两种订阅链接。上游页面常把两个网址连在一起且中间没有空格，解析器会在每个 http 之前插入换行后再匹配，避免一条正则把两个链接吞成无效地址。
4. 将 txt 订阅下载为 V2Ray、Shadowrocket 和 NekoBox 通用格式，将 yaml 订阅下载为 Clash Meta 格式，全部保存到 nodes_output 目录。
5. 解码每个 txt 文件，按首次出现的顺序对分享链接去重，再将全部链接做 base64 编码并写入仓库根目录的 base64 文件。如果本次运行没有拿到任何节点，原有 base64 文件保持不变。
6. 使用 commit.sh 或 commit.bat 发布，脚本会暂存全部改动，以当前时间戳作为提交信息并完成推送。

本仓库没有配置 GitHub Actions，只有每次在本地重新运行抓取脚本后才会推送更新。

---

## 🔁 自行运行抓取脚本

```bash
pip install requests beautifulsoup4
python node_get.py
```

`node_get.py` 中可调整的项如下表。

| 名称 | 默认值 | 用途 |
|------|--------|------|
| `NodeCrawler` 的 `output_directory` | `nodes_output` | 原始订阅的保存目录 |
| `run` 与 `crawl_*` 的 `limit` | `2` | 每个来源抓取的最新文章数 |
| `BASE64_OUTPUT_FILE` | 仓库根目录的 `base64` | 发布订阅的输出路径 |
| `TIMEOUT_SECONDS` | `10` | 单次 HTTP 请求的超时秒数 |
| `clean_existing_nodes` | 在 `__main__` 中首先调用 | 删除上一次运行留下的文件 |
| `write_base64_subscription` | 在 `run` 的最后调用 | 只做合并与编码，不抓取页面 |

如果 nodes_output 目录中已经有文件，只想重新合并生成订阅，可以执行下面的命令。

```bash
python -c "import node_get; node_get.write_base64_subscription()"
```

---

## 📡 更多免费节点来源

建议多备几个来源，避免某个上游失效后直接断网。

| 提供者 | 网址 |
|--------|------|
| 🎯 85la | <https://www.85la.com/> |
| 🐣 xiaoqie | <https://lovetoshare.top/> |
| 🧠 kejiwangluo | <https://www.xinye.eu.org/> |
| 🐙 yudou99 | <https://www.yudou99.com/> |
| ⚡ runfacishan | <https://d.zrf.me/vless-base64> |
| 🌀 ripaojiedian | <https://raw.githubusercontent.com/ripaojiedian/freenode/main/sub> |

最后两条是可以直接粘贴使用的订阅地址，其余站点每天发布新文章。

---

## 🎥 YouTube 节点频道

以下创作者经常发布节点链接和使用教程，在抓取列表失效时可以作为补充。

| 频道 | 链接 |
|------|------|
| 🌊 Yudou | <https://www.youtube.com/@yudou> |
| 🚀 ZYFXS | <https://www.youtube.com/@ZYFXS> |
| ⚡ Kuaizui | <https://www.youtube.com/@kuaizui> |
| 🔐 SFZY666 | <https://www.youtube.com/@SFZY666> |
| 🧠 Andy_Web3 | <https://www.youtube.com/@Andy_Web3> |
| 🧭 Independent Thinking | <https://www.youtube.com/@独立思维-online> |
| 📦 Resource Sharing Hub | <https://www.youtube.com/@ziyuanfenxiangba> |

订阅链接通常放在视频简介中。

**推荐教程**

<https://www.youtube.com/watch?v=OOwRoP_SWzk>。这条教程演示如何用 Cloudflare Worker 生成自己的 VLESS 节点，从而不再依赖陌生人的出口服务器。

<https://www.youtube.com/watch?v=F02YldyO6sk>。这条教程手把手演示 v2rayN 在电脑和手机上的使用方法。

<https://www.youtube.com/watch?v=Axtc-pfua5w&pp=0gcJCfcAhR29_xXO>。这条教程介绍最新版 v2rayN 导入节点的四种方法以及节点分组。

<https://www.youtube.com/watch?v=M0xbnQTPCCc>。这条教程介绍新版 v2rayN 的功能优化。

---

## 🙌 支持本项目

- 给仓库点星标，让更多人能找到这份列表。
- Fork 仓库并按自己的计划运行抓取脚本，如果你新增了节点来源，欢迎提交 Pull Request。
- 当订阅连续一整天没有可用节点，或上游页面改版导致抓取失败时，请提交 Issue。
- 把本项目分享给需要的人。

---

*节点来自公开渠道，仅用于互通性测试和个人使用。抓取脚本与列表均按现状提供，不保证可用性、速度或任何特定用途的适用性。*
