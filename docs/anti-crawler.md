# 反爬现状（2026 年实测）

> 一句话：**能爬的是政府和学校的 CMS，不能爬的是社交平台。**

这份清单来自 2026 年 11 月的实测，覆盖国内外主流平台与政务站点。每一条都标注了当时的实际响应，避免后来者重复踩坑。

---

## 一、可爬

### 1.1 政府 CMS（需过 WAF）

**现象**：裸请求返回 `HTTP 418`

```
The access is blocked.
Sorry, your request has been intercepted because it appears to be an attack.
Event ID / False alarm ID
```

这是**华为云 HWWAF** 的默认拦截页。

**绕过方法**：先访问首页，让 WAF 下发 cookie，再带完整浏览器头访问。

```python
import http.cookiejar, urllib.request

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cj),
    urllib.request.HTTPSHandler(context=ctx))

# 1) 首页 warm-up —— 这一步不能省
opener.open(Request('http://www.{county}.gov.cn/'))
# cookie 里会多出：HWWAFSESTIME / HWWAFSESID / 一个 UUID

# 2) 后续请求
headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Accept-Encoding': 'gzip, deflate',
    'Referer': 'http://www.{county}.gov.cn/',
    'Upgrade-Insecure-Requests': '1',
}
```

**注意**：

- `Accept-Encoding` 必须是 `gzip, deflate`，不能是 `identity`（附件下载除外）
- 下载二进制附件时用 `Accept-Encoding: identity` + `Accept: */*`
- 请求间隔 ≥ 0.25s，过快会重新触发拦截

### 1.2 学校官网（ThinkPHP）

**无任何反爬**。直接遍历 `article_detail/{id}` 即可。

唯一坑点：无效 ID 返回 **500** 而不是 404，需要靠状态码区分。

### 1.3 部分高校二级学院站点

同上，多为同一套 CMS 模板。

---

## 二、不可爬

### 2.1 快手 ⛔

**2024 年之后全面签名化。**

| 尝试 | 结果 |
|---|---|
| `GET /profile/{kwaiId}` | HTTP 200，但返回 35 万字符的空 SPA 壳，0 条用户数据 |
| `POST /graphql` + `visionSearchUser` | HTTP 400，缺 `__NS_sig3` 签名 |
| 带 `did` / `kpf` / `kpn` cookie | 仍 400 |
| 移动 UA / 微信 UA | 302 到官网首页 |
| `/u/{id}`、`/short-video/{id}` | 空壳 |
| 搜索引擎收录 | 无 |

**结论**：没有 JS 运行时环境无法生成签名，纯 HTTP 无解。别在这上面耗时间。

### 2.2 抖音 ⛔

同类签名机制（`X-Bogus` / `a_bogus`），未登录拿不到用户数据。

### 2.3 微信公众号文章 ⛔

**环境验证墙。**

返回 HTML 长度约 17KB，但正文提取出来只有 100–200 字符，实际是验证页。

**替代方案**：
- 搜索引擎的快照
- 其他站点的转载（今日头条、搜狐、网易号常有全文）
- 政府网站的同一文件原件（最可靠）

### 2.4 今日头条 ⛔

返回 200，但正文由 JS 渲染，HTML 里没有内容。

### 2.5 招聘网站简历 ⛔

页面本身可访问，但联系方式锁在会员墙后：

```
联系方式
企业登录后查看联系方式   [登录] [注册]
```

不过简历正文通常公开：年龄、学历、毕业学校、现居地、工作经历——这些已经够用。

### 2.6 QQ 空间 ⛔

权限控制严格。好友可见 / 部分可见 / 仅自己可见，非好友无法绕过。

---

## 三、边界情况

### 3.1 教务系统：连不上 + 有防护

实测某高职院校青果教务系统（`58.23.x.x:8088`）：

| 测试 | 结果 |
|---|---|
| TCP connect | 超时 |
| HTTP GET | 超时 |
| 旧 jwweb 入口 | 超时 |
| 旧域名 | DNS 解析失败 |

**推断**：只允许校园网段访问，或已下线。

即便能连上，青果系统通常还有：图片验证码、同 IP 失败 5 次锁定 30 分钟。

### 3.2 搜索引擎

| 引擎 | 可用性 |
|---|---|
| Bing（cn） | ✅ 可直接抓 |
| 百度 | ✅ 但返回内容含大量 CSS，需清洗 |
| Google | ❌ 需要代理 |

### 3.3 站内 WAF 差异

同一个 CMS 模板，不同县市的防护等级可能不同：

- 有的裸请求就能通
- 有的必须 warm-up
- 有的会对高频请求二次拦截

**策略**：先用最简单的方式试，失败再加 cookie 和头部，最后才降速。

---

## 四、通用建议

1. **优先爬 CMS，别碰社交平台**——政府和学校的公示才是信息密度最高的地方
2. **warm-up 是常态**，不是例外
3. **附件用 `identity` 编码**，页面用 `gzip`
4. **并发别太高**，30 线程已经是上限，再高容易被限流
5. **失败率高的站点先采样**，探测 ID 命中分布，别盲扫
6. **遇到 418 / 403，先看是不是 WAF**，别急着换 IP

---

## 五、如果一定要拿社交平台数据

只有一条路：**在真实浏览器里操作**。

- Playwright / Puppeteer 驱动真实 Chromium
- 手动登录一次，保存 `storageState`
- 由页面内 JS 自己生成签名

代价：慢、需维护、有账号风险。**对 OSINT 场景通常不划算**——同样的时间花在政务公开数据上，产出高一个数量级。
