# 示例 2：从县教育局捞派位花名册

> 目标：拿到某县 2024 年小升初的派位花名册，用于姓名匹配。
> 虚构目标：`http://www.example.gov.cn`

这是整套方法里**产出最高的一步**——一份文件同时给出姓名、毕业小学、监护人。

---

## 第 1 步：过 WAF

政府站通常挂 HWWAF，裸请求返回 418：

```
HTTP 418
The access is blocked.
```

**必须先 warm-up**：

```python
import http.cookiejar, ssl, urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cj),
    urllib.request.HTTPSHandler(context=ctx))

opener.open(urllib.request.Request(
    'http://www.example.gov.cn/',
    headers={'User-Agent': 'Mozilla/5.0 ...'}))
# cookie 里会多出 HWWAFSESTIME / HWWAFSESID / 一个 UUID
```

`gov_download.py` 已经把这一步做进去了：

```bash
python scripts/gov_download.py list \
  --url "http://www.example.gov.cn/cms/sitemanage/index.shtml?siteId=xxxx" \
  --pages 5
```

运行时会先打印 cookie：

```
[warmup] http://www.example.gov.cn cookies=['HWWAFSESTIME', 'HWWAFSESID', '86af207a-...']
[1] 2026-11-20  关于...的通知  /cms/infopublic/publicInfo.shtml?id=...&siteId=...
```

---

## 第 2 步：找对目录

政府 CMS 有两类目录：

```
1. 栏目列表
   /cms/sitemanage/index.shtml?siteId={SID}&page={N}

2. 法定主动公开
   /cms/infopublic/index.shtml?directoryId={DID}&leafInfoDirectoryPageEnable=true&siteId={SID}&page={N}
```

`SID` 和 `DID` 从首页导航链接里抓。

**要翻的栏目**：

```
义务教育 · 招生管理 · 通知公告 · 法定主动公开内容
```

---

## 第 3 步：按日期筛

小升初的公示集中在每年 **6–8 月**。

```python
ROW = re.compile(
    r'<A href="([^"]+)"[^>]*>([^<]{4,95})</A>\s*<SPAN>([\d-]{8,10})</SPAN>',
    re.I)

for page in range(1, 16):
    html = fetch(f'{BASE}?page={page}')
    for href, title, date in ROW.findall(html):
        if date.startswith('2024-0') and date[5:7] in ('06', '07', '08'):
            print(date, title)
```

**注意 `<A>` 和 `<SPAN>` 是大写的**，小写正则匹配不到。

示例输出：

```
2024-06-18  2024年{某县一中}七年级随机派位前混编分组花名册（公示）
2024-06-18  2024年{某中学}七年级随机派位前混编分组花名册（公示）
2024-06-25  2024年{某县一中}七年级随机派位录取名单（公示）
2024-06-25  2024年{某中学}七年级随机派位录取名单（公示）
```

**注意这里没有第二中学的名单**——不是漏抓，是压根没上传。这类"部分校公示"是常态，见 `docs/data-sources.md`。

---

## 第 4 步：下附件

```bash
python scripts/gov_download.py grab \
  --url "http://www.example.gov.cn/cms/infopublic/index.shtml?directoryId=xxx&leafInfoDirectoryPageEnable=true&siteId=xxx" \
  --pages 20 \
  --date-from 2024-06-01 \
  --date-to 2024-09-01 \
  --keyword 花名册,派位,录取 \
  --out gov/
```

输出：

```
  DL 2024年...花名册公示.pdf 424960B
  DL 2024年...录取名单.pdf 128512B
```

**附件路径陷阱**：正文页是 `/cms/html/{unit}/{date}/{id}.html`，但附件真实路径是 `/cms/pages/{pageId}/attachments/{文件名}`。直接用正文 URL 拼附件名会 404。

正确做法：

```python
atts = re.findall(r'(?:href|src)="([^"]*(?:/cms/pages/)[^"]*)"', page_html)
```

---

## 第 5 步：解析 + 匹配

```bash
# 解析
python scripts/parse_attachment.py --local gov/花名册.xls gov/花名册.txt

# 或者直接传 URL
python scripts/parse_attachment.py \
  "http://www.example.gov.cn/cms/pages/xxx/attachments/花名册.xls" \
  corpus/roster.txt
```

文件结构通常长这样：

```
组别 | 学校 | 学生姓名 | 性别 | 测试号 | 监护人姓名 | 资格认定条件 | 第一 | 第二 | 第三 | 第四
18   | 某小学 | 张三    | 男   | 600000  | 李四       | 某小区X幢XXX | 一中 | 二中 | 三中 | 四中
```

**2024 年这一版比往年多了「性别、监护人、住址」三列**——不同年份列数不同，解析时不要假设固定结构。

匹配：

```python
from pypinyin import lazy_pinyin, Style
import xlrd

def initials(name):
    return ''.join((lazy_pinyin(c, style=Style.FIRST_LETTER, errors='ignore') or ['?'])[0].upper()
                   for c in name)

book = xlrd.open_workbook('gov/花名册.xls')
ws = book.sheets()[0]
for r in range(ws.nrows):
    cells = [str(c.value).strip() for c in ws.row(r)]
    for c in cells:
        if 2 <= len(c) <= 4 and all('\u4e00' <= ch <= '\u9fa5' for ch in c):
            if initials(c) == 'CMJ':
                print(' | '.join([x for x in cells if x]))
            break
```

---

## 第 6 步：读志愿表

花名册的**志愿栏是关键**，能还原升学决策：

```
第一志愿 一中   → 随机派位未中
第二志愿 二中   → 录取
```

由此可推断：

- 走的是**派位通道**（所以出现在这份表里）
- 未进入第一志愿学校
- 实际就读第二志愿

**反过来说：如果一个人不在这份表里，说明他没走派位通道**——可能是直录（施教区内直接升）或随迁子女，这两类不产生公开名单。

---

## 常见问题

**Q：翻了所有页还是没有目标校的名单？**
很可能本来就没公示。政策只要求"热点校"公示，普通校和民办校通常不公示。

**Q：418 挡住怎么办？**
① warm-up 拿 cookie；② 带完整浏览器头（Referer 必带）；③ 降速到 0.25s/请求。

**Q：附件下载下来是空的？**
可能返回了 WAF 拦截页。检查文件头几个字节是不是 `%PDF` 或 `PK`（zip/xlsx）。

**Q：Excel 打不开？**
`.xls` 和 `.xlsx` 是两套库。`xlrd>=2.0` 只支持 `.xls`，`.xlsx` 要用 `openpyxl`。`parse_attachment.py` 已自动分派。

**Q：PDF 是扫描件，提取不到文字？**
走 OCR 回退。但先确认——很多"扫描件"其实是文字版，只是 `pypdf` 默认提取失败，试试 `pdfminer.six`。
