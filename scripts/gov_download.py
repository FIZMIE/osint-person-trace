#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""gov_download.py — 政府 CMS 站点：列表遍历 + 附件下载

关键点：
1. 政府站常挂 HWWAF，裸请求返回 418。**必须先 GET 首页拿 cookie**，
   再带完整浏览器头访问。
2. 列表页 HTML 用大写 <A>/<SPAN> 标签，正则要带 re.I。
3. 附件真实路径在 /cms/pages/.../attachments/，不能拿正文 URL 去拼。

用法:
    # 列出某栏目全部条目
    python gov_download.py list --url "http://www.x.gov.cn/cms/sitemanage/index.shtml?siteId=xxx" --pages 10

    # 按日期筛并下载附件
    python gov_download.py grab --url "..." --date-from 2026-06 --date-to 2026-07 --out osint/dl
"""
import argparse
import gzip
import http.cookiejar
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

cj = http.cookiejar.CookieJar()
OPENER = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cj),
    urllib.request.HTTPSHandler(context=CTX))

ROW = re.compile(r'<A href="([^"]+)"[^>]*>([^<]{4,95})</A>\s*<SPAN>([\d-]{8,10})</SPAN>', re.I)
ATT = re.compile(r'(?:href|src)="([^"]*(?:/cms/pages/)[^"]*)"', re.I)
DOC_EXT = ('.pdf', '.xls', '.xlsx', '.doc', '.docx', '.zip', '.rar')


def warmup(root):
    """访问首页，让 WAF 下发 cookie。不做这一步后续全是 418。"""
    try:
        fetch(root, binary=True)
        print(f'[warmup] {root} cookies={[c.name for c in cj]}')
    except Exception as e:
        print(f'[warmup] FAIL {e}')


def fetch(url, binary=False, referer='', timeout=30):
    headers = {
        'User-Agent': UA,
        'Accept': '*/*' if binary else 'text/html,application/xhtml+xml,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Accept-Encoding': 'identity' if binary else 'gzip, deflate',
    }
    if referer:
        headers['Referer'] = referer
    r = OPENER.open(urllib.request.Request(url, headers=headers), timeout=timeout)
    data = r.read()
    if not binary and r.headers.get('Content-Encoding') == 'gzip':
        data = gzip.decompress(data)
    return data if binary else data.decode('utf-8', 'ignore')


def iter_pages(url_tpl, max_pages):
    for p in range(1, max_pages + 1):
        url = url_tpl.format(p)
        try:
            html = fetch(url)
        except Exception as e:
            print(f'[p{p}] FAIL {e}')
            break
        rows = ROW.findall(html)
        if not rows:
            if p > 3:
                break
            continue
        print(f'[p{p}] {len(rows)} 条')
        for href, title, date in rows:
            yield date, re.sub(r'\s+', ' ', title).strip(), href
        time.sleep(0.3)


def cmd_list(args):
    for date, title, href in iter_pages(args.url, args.pages):
        print(f'{date}\t{title[:70]}\t{href}')


def cmd_grab(args):
    os.makedirs(args.out, exist_ok=True)
    root = '{uri.scheme}://{uri.netloc}'.format(uri=urllib.parse.urlparse(args.url))
    count = 0
    for date, title, href in iter_pages(args.url, args.pages):
        if args.date_from and date < args.date_from:
            continue
        if args.date_to and date > args.date_to:
            continue
        if args.keyword and not any(k in title for k in args.keyword.split(',')):
            continue
        page_url = href if href.startswith('http') else root + href
        try:
            html = fetch(page_url, referer=root + '/')
        except Exception as e:
            print(f'  page fail {page_url}: {e}')
            continue
        for a in dict.fromkeys(ATT.findall(html)):
            u = urllib.parse.unquote(a)
            if not u.lower().endswith(DOC_EXT):
                continue
            fn = os.path.join(args.out, u.rsplit('/', 1)[-1])
            if os.path.exists(fn) and os.path.getsize(fn) > 1000:
                continue
            try:
                data = fetch(root + urllib.parse.quote(a, safe='/:%'),
                             binary=True, referer=page_url)
                with open(fn, 'wb') as f:
                    f.write(data)
                count += 1
                print(f'  DL {os.path.basename(fn)} {len(data)}B')
            except Exception as e:
                print(f'  DL FAIL {a[:60]}: {e}')
    print(f'\n下载 {count} 个文件到 {args.out}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['list', 'grab'])
    ap.add_argument('--url', required=True, help='含 {0} 占位的列表页模板，或单页')
    ap.add_argument('--pages', type=int, default=10)
    ap.add_argument('--date-from', default='')
    ap.add_argument('--date-to', default='')
    ap.add_argument('--keyword', default='', help='标题关键词，逗号分隔')
    ap.add_argument('--out', default='osint/dl')
    args = ap.parse_args()

    if '{0}' not in args.url:
        sep = '&' if '?' in args.url else '?'
        args.url = args.url + sep + 'page={0}'

    root = '{uri.scheme}://{uri.netloc}'.format(uri=urllib.parse.urlparse(args.url))
    warmup(root)

    if args.cmd == 'list':
        cmd_list(args)
    else:
        cmd_grab(args)


if __name__ == '__main__':
    main()
