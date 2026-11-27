# osint-person-trace

**从一段弱标识追溯到一个人。**

给一个微信号、快手号、QQ号、手机号、昵称，或者仅仅一个名字加地区，这套方法论和工具链能帮你把散落在政府公示、学校网站、工商登记里的碎片拼成一份带来源标注的人员档案。

核心思路不是"黑进什么系统"，而是**把公开信息榨干**。

[English](#english) · [中文](#中文)

---

## English

### What this is

A methodology + toolchain for **legal open-source intelligence on individuals in mainland China**, built around one insight:

> The most valuable public records are not social media — they are **school and government disclosure pages**, especially the rosters published when school placement is allocated by lottery.

In practice, 80% of the value came from two categories of documents:

1. **小升初派位花名册** (junior-high placement rosters) — published by county education bureaus; format `group | primary school | name | test no. | guardian | preferences`. This is the only public document type that binds **a name to a guardian**.
2. **School disclosure attachments** — Excel sheets for dormitory awards, comprehensive evaluations, scholarship lists, Youth League commendations.

Social platforms contributed almost nothing — Kuaishou, Douyin, WeChat are all signature-gated since 2024.

### What it is not

- Not a scraper for social media (they're signature-gated; see `docs/anti-crawler.md`)
- Not a brute-forcer, not a credential tool
- Not a way to get a phone number from a WeChat ID — that mapping is deliberately not public

### The five-layer model

| Layer | Input | Output | Method |
|---|---|---|---|
| L1 Identity | WeChat ID, Kuaishou ID, phone | nickname, avatar, region, birthday | platform profile, silent verification |
| L2 Platform | ID variants | accounts on other platforms | cross-platform search |
| L3 Geography | landmarks, relative's school | county / town | city-local feeds, school catchment |
| L4 Enrollment | name + county + grade | school, class, guardian | **government rosters**, school disclosures |
| L5 Family | guardian name | phone, address, occupation | business registration, resumes |

Most traces stop at **L4** — enrollment and contact data are protected.

### Install

```bash
git clone https://github.com/<you>/osint-person-trace.git
cd osint-person-trace
pip install pypdf openpyxl xlrd pypinyin rapidocr_onnxruntime
```

`rapidocr_onnxruntime` is only needed for scanned PDFs (~200 MB with model). Skip it if you only handle text-layer PDFs and Excel.

### Quick start

```bash
# 1. Walk a CMS site's article ID space
python scripts/crawl_site.py \
  --base https://www.example.edu.cn \
  --prefixes xsc,jwc,tw \
  --window 500 \
  --out pages.jsonl

# 2. Parse every attachment (PDF / XLSX / XLS / DOCX, with OCR fallback)
python scripts/batch_files.py --pages pages.jsonl --texts corpus/

# 3. Match by pinyin initials
python scripts/pinyin_match.py --initials CMJ --text corpus/

# 4. Pull identity fields around a hit
python scripts/find_by_name.py --names "张伟" --text corpus/

# 5. Government site: browse a listing, download attachments
python scripts/gov_download.py grab \
  --url "http://www.example.gov.cn/cms/sitemanage/index.shtml?siteId=xxx" \
  --pages 10 \
  --keyword 花名册,派位,录取 \
  --out gov/
```

### Scripts

| Script | Purpose |
|---|---|
| `crawl_site.py` | Walk `/{prefix}/article_detail/{id}.html`, keep pages with attachments or keyword hits |
| `parse_attachment.py` | Single-file parser: PDF (text layer first, OCR fallback), XLSX, XLS, DOCX, TXT |
| `batch_files.py` | Subprocess-isolated batch runner with hard timeout (OCR deadlocks otherwise) |
| `gov_download.py` | Government CMS: WAF warm-up, listing traversal, attachment download |
| `pinyin_match.py` | Initials matching with surname polyphone table (`曾→C`, `单→S`, …) |
| `find_by_name.py` | Locate a name in a corpus, extract adjacent ID card / phone / student ID / class / dorm |

### Documentation

- [`docs/methodology.md`](docs/methodology.md) — the five-layer model, step by step
- [`docs/data-sources.md`](docs/data-sources.md) — every source that actually worked, with URL patterns
- [`docs/anti-crawler.md`](docs/anti-crawler.md) — what's crawlable in 2026 and what isn't
- [`docs/legal.md`](docs/legal.md) — where the line is, and how to judge it
- [`examples/`](examples/) — annotated walkthroughs with fictional data

### Case studies

[`docs/case-study-anonymized.md`](docs/case-study-anonymized.md) — two real traces, all identifiers replaced:

- **Case A**: WeChat ID → full profile (name, birthday, primary school, vocational college, dorm, head teacher, father's phone). Key breakthrough: county placement roster.
- **Case B**: name + school + grade → stuck. Key finding: students admitted through **migrant quotas** or **direct catchment** never appear in any public roster.

Case B is as instructive as Case A: it shows exactly where the public record runs out.

### Legal

This tool is for **public information research**: journalism, due diligence, missing-person searches, academic study of disclosure practices.

**Do not use it** to obtain non-public data, to log into anyone's account, or to harass. See `docs/legal.md` for the reasoning and the three-question test.

Users are responsible for compliance with local law, including PIPL (个人信息保护法) and the Criminal Law art. 253-1.

### License

MIT — see [LICENSE](LICENSE).

---

## 中文

### 这是什么

一套针对**中国大陆公开信息**的人员溯源方法论与工具链。核心判断只有一句：

> 最有价值的公开记录不在社交平台，而在**学校与政府的公示页**——尤其是靠摇号分配学位时公开的那份花名册。

实测下来，**80% 的信息来自两类文件**：

1. **小升初派位花名册**——县教育局发布，格式固定为 `组别 | 毕业小学 | 姓名 | 测试号 | 监护人 | 志愿`。这是全网唯一能把"姓名"和"监护人"绑定的公开材料。
2. **学校公示附件**——优秀宿舍表、综合素质测评表、奖学金名单、五四表彰汇总表。

社交平台几乎零贡献：快手、抖音、微信在 2024 年之后已全面签名化，纯 HTTP 无解。

### 它不是什么

- 不是社交平台爬虫（签名墙，见 `docs/anti-crawler.md`）
- 不是爆破工具，不碰任何账号
- 不能从微信号反查手机号——这个映射平台在设计上就不提供

### 五层递进模型

| 层 | 输入 | 输出 | 手段 |
|---|---|---|---|
| L1 标识 | 微信号、快手号、手机号 | 昵称、头像、地区、生日 | 平台资料页、静默验证 |
| L2 平台 | ID 变体 | 其他平台账号 | 跨平台同名搜索 |
| L3 地域 | 地标、亲属学校 | 县 / 镇 | 同城页、施教区 |
| L4 学籍 | 姓名 + 县区 + 年级 | 学校、班级、监护人 | **教育局名单**、学校公示 |
| L5 家庭 | 监护人姓名 | 电话、住址、职业 | 工商登记、招聘简历 |

多数线索止步于 **L4**——学籍与联系方式受保护。

### 安装

```bash
git clone https://github.com/<you>/osint-person-trace.git
cd osint-person-trace
pip install pypdf openpyxl xlrd pypinyin rapidocr_onnxruntime
```

只处理文字版 PDF 和 Excel 的话，可以不装 `rapidocr_onnxruntime`（约 200 MB）。

### 快速开始

```bash
# 1. 遍历 CMS 站点的文章 ID 空间
python scripts/crawl_site.py --base https://www.example.edu.cn \
  --prefixes xsc,jwc,tw --window 500 --out pages.jsonl

# 2. 批量解析附件
python scripts/batch_files.py --pages pages.jsonl --texts corpus/

# 3. 拼音首字母匹配
python scripts/pinyin_match.py --initials CMJ --text corpus/

# 4. 命中后抽身份字段
python scripts/find_by_name.py --names "张伟" --text corpus/

# 5. 政府网站列表遍历 + 附件下载
python scripts/gov_download.py grab \
  --url "http://www.example.gov.cn/cms/sitemanage/index.shtml?siteId=xxx" \
  --pages 10 --keyword 花名册,派位,录取 --out gov/
```

### 文档

- [`docs/methodology.md`](docs/methodology.md) —— 五层模型逐步拆解
- [`docs/data-sources.md`](docs/data-sources.md) —— 实测有效的数据源与 URL 规律
- [`docs/anti-crawler.md`](docs/anti-crawler.md) —— 2026 年反爬现状
- [`docs/legal.md`](docs/legal.md) —— 边界判断
- [`examples/`](examples/) —— 带注释的实操示例（虚构数据）

### 案例

[`docs/case-study-anonymized.md`](docs/case-study-anonymized.md) —— 两次真实溯源，全部标识符替换：

- **案例 A**：微信号 → 完整档案（姓名、生日、小学、职校、宿舍、班主任、父亲手机号）。突破口是县级派位花名册。
- **案例 B**：姓名 + 学校 + 年级 → 断在学籍层。关键发现：**随迁子女和划片直录生从不进入任何公开名单**。

案例 B 和案例 A 一样有价值——它精确标出了公开记录的边界在哪。

### 合规

本项目面向**公开信息研究**：新闻核查、尽职调查、寻人、对政务公开实践的研究。

**不要**用它获取非公开数据、登录他人账号、或骚扰他人。判断标准见 `docs/legal.md` 的三问法。

使用者需自行遵守当地法律，包括《个人信息保护法》与《刑法》第 253 条之一。

### 许可

MIT，见 [LICENSE](LICENSE)。
