# 示例 1：爬一所高职院校的全部公示

> 目标：把某高职院校官网所有栏目 2024 年之后的文章和附件抓下来，建立可检索的语料库。
> 虚构目标：`https://www.example.edu.cn`

---

## 第 1 步：摸清站点结构

先看首页导航，找出所有栏目前缀。

```bash
curl -s https://www.example.edu.cn/ | grep -oE '/[a-z]{2,14}/article_detail/[0-9]+' | sort -u
```

典型输出：

```
/xsc/article_detail/486
/jwc/article_detail/750
/tw/article_detail/880
/rmtxy/article_detail/6458
```

`xsc` = 学生处，`jwc` = 教务处，`tw` = 团委，`rmtxy` = 某二级学院。

更省事的办法：直接看首页 HTML 里的导航链接。

```python
import re, urllib.request
html = urllib.request.urlopen('https://www.example.edu.cn/').read().decode('utf-8', 'ignore')
prefixes = sorted(set(re.findall(r'/([a-z]{2,14})/article_detail/\d+\.html', html)))
print(prefixes)
```

---

## 第 2 步：探测每个栏目的 ID 上限

**不要盲猜。** 无效 ID 会返回 500，扫全量会浪费大量请求。

```python
import re, urllib.request

def probe_max(base, prefix):
    ids = set()
    for path in (f'/{prefix}/', f'/{prefix}/article/3.html'):
        try:
            h = urllib.request.urlopen(base + path, timeout=15).read().decode('utf-8', 'ignore')
            ids.update(int(x) for x in
                       re.findall(rf'/{prefix}/article_detail/(\d+)\.html', h))
        except Exception:
            pass
    return max(ids) if ids else 0

for p in ['xsc', 'jwc', 'tw', 'rmtxy']:
    print(p, probe_max('https://www.example.edu.cn', p))
```

示例输出：

```
xsc     510
jwc     753
tw      979
rmtxy   6515
```

**注意 `rmtxy` 是 6515，不是 6500 也不是 7000**——差一点就全 500。

---

## 第 3 步：只扫最近的

除非要历史全量，否则只扫 max_id 往前 500 个：

```bash
python scripts/crawl_site.py \
  --base https://www.example.edu.cn \
  --prefixes xsc,jwc,tw,rmtxy \
  --window 500 \
  --date-from 2024-09-01 \
  --keep 公示,名单,评优,奖学金,宿舍,测评 \
  --out pages.jsonl
```

参数说明：

| 参数 | 作用 |
|---|---|
| `--window 500` | 只爬 max_id 往前 500 个 ID |
| `--date-from` | 按发布日期过滤，老文章直接丢 |
| `--keep` | 标题或正文命中关键词才保留 |
| `--threads 30` | 并发数，别超过 30 |

运行时会打印进度：

```
[xsc] id 11..510 (500 个)
[jwc] id 254..753 (500 个)
待抓取 2000 个 URL，30 线程
[8s] ok=52 fail=180 att=12 left=1768
[16s] ok=110 fail=390 att=28 left=1400
...
DONE {'ok': 340, 'fail': 1660, 'att': 96}
```

`fail` 高是正常的——大部分 ID 不存在。

---

## 第 4 步：解析附件

`pages.jsonl` 里每条记录的 `atts` 字段是附件 URL 列表。

```bash
python scripts/batch_files.py --pages pages.jsonl --texts corpus/ --threads 8
```

输出到 `corpus/` 下，每个附件一个 `.txt`：

```
corpus/
├─ 3e1bc2d5352c.txt     ← 优秀宿舍表
├─ 7d30b77c7776.txt     ← 综合测评表
└─ ...
```

**为什么要子进程隔离**：`rapidocr_onnxruntime` 在大 PDF 上会卡死（实测 >5 分钟无响应），且多线程共享引擎会死锁。脚本给每个文件单独起进程，超时直接 kill。

---

## 第 5 步：检索

### 按拼音找

```bash
python scripts/pinyin_match.py --initials CMJ --text corpus/
```

输出：

```
★ 张三 py=CMJ  出现 23 处
   /corpus/xxx.txt
   男生公寓F栋211 | 张三 | 李四、王五 | 张老师
★ 李四 py=CMJ  出现 9 处
```

### 按姓名找，自动抽字段

```bash
python scripts/find_by_name.py --names "张三" --text corpus/
```

输出：

```
[posint/text/3e1bc2d5352c.txt]
   男生公寓F栋211 | 张三 | 李四、王五 | 张老师
   >>> 宿舍: ['男生公寓F栋211']
```

脚本会自动把姓名前后的身份证号、手机号、学号、班级、宿舍一起抽出来——不用再手动看上下文。

---

## 常见问题

**Q：全 500 怎么办？**
ID 超出范围。重新探测 max_id。

**Q：附件 404？**
URL 拼错了。正文页在 `/cms/html/...`，附件的真实路径在 `/cms/pages/...`，必须从 HTML 里提取。

**Q：OCR 太慢？**
- 只处理前几页（`parse_attachment.py` 里 `MAX_PDF_PAGES = 4`）
- 跳过超过 6MB 的 PDF（多半是培养方案，不是名单）
- 优先处理 `.xlsx`——绝大部分名单是 Excel，解析是毫秒级的

**Q：要处理几千个文件？**
按标题关键词预筛。带"名单 / 公示 / 评优 / 宿舍 / 测评"的优先，其他往后放。
