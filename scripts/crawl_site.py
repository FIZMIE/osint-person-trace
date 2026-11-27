#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""crawl_site.py — 遍历 ThinkPHP 类 CMS 站点的文章 ID 空间

用法:
    python crawl_site.py --base https://site.com --prefixes xsc,jwc,tw --out pages.jsonl

只保留含附件、或标题/正文命中关键词的文章，降低存储量。
"""
import argparse
import gzip
import json
import queue
import re
import ssl
import sys
import threading
import time
import urllib.request

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

ATT_RE = re.compile(r'href="([^"]+\.(?:pdf|xlsx?|docx?|txt|csv|zip|rar))"', re.I)
TITLE_RE = re.compile(r'<title>(.*?)</title>', re.S)
DATE_RE = re.compile(r'发布时间[：:]\s*(\d{4}-\d{2}-\d{2})')


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept-Encoding': 'gzip, deflate',
        'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    })
    r = urllib.request.urlopen(req, timeout=timeout, context=CTX)
    data = r.read()
    if r.headers.get('Content-Encoding') == 'gzip':
        data = gzip.decompress(data)
    return data.decode('utf-8', 'ignore')


def probe_max_id(base, prefix, sample=40):
    """从栏目首页反查该栏目真实最大文章 ID，避免盲猜。"""
    ids = set()
    for path in (f'/{prefix}/', f'/{prefix}/article/3.html'):
        try:
            html = fetch(base + path)
            ids.update(int(x) for x in
                       re.findall(rf'/{re.escape(prefix)}/article_detail/(\d+)\.html', html))
        except Exception:
            pass
    return max(ids) if ids else 0


def worker(q, out_fh, counters, lock, keep_keywords, date_from):
    while True:
        try:
            url = q.get_nowait()
        except queue.Empty:
            break
        try:
            html = fetch(url)
            title_m = TITLE_RE.search(html)
            title = re.sub(r'\s+', ' ', title_m.group(1)).strip() if title_m else ''
            body = re.sub(r'(?is)<(script|style).*?</\1>', '', html)
            text = re.sub(r'(?s)<[^>]+>', ' ', body)
            text = re.sub(r'\s+', ' ', text)
            date_m = DATE_RE.search(text)
            date = date_m.group(1) if date_m else ''
            if date_from and date and date < date_from:
                continue
            atts = list(dict.fromkeys(ATT_RE.findall(html)))
            hit = any(k in text[:3000] or k in title for k in keep_keywords)
            if not atts and not hit:
                continue
            rec = {'url': url, 'title': title, 'date': date,
                   'atts': atts, 'body': text[:4000]}
            with lock:
                counters['ok'] += 1
                counters['att'] += len(atts)
                out_fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
                out_fh.flush()
        except Exception:
            with lock:
                counters['fail'] += 1
        finally:
            q.task_done()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, help='站点根，如 https://www.example.edu.cn')
    ap.add_argument('--prefixes', required=True, help='栏目前缀，逗号分隔，如 xsc,jwc,tw')
    ap.add_argument('--out', default='pages.jsonl')
    ap.add_argument('--max-id', type=int, default=0, help='不指定则自动探测')
    ap.add_argument('--window', type=int, default=0,
                    help='只爬 max_id 往前 N 个 ID；0 表示 1..max_id 全量')
    ap.add_argument('--threads', type=int, default=30)
    ap.add_argument('--date-from', default='', help='只保留该日期之后的，如 2026-08-01')
    ap.add_argument('--keep', default='公示,名单,评优,奖学金,困难,宿舍,测评,录取',
                    help='正文/标题关键词，逗号分隔')
    args = ap.parse_args()

    keep = [k.strip() for k in args.keep.split(',') if k.strip()]
    prefixes = [p.strip() for p in args.prefixes.split(',') if p.strip()]

    q = queue.Queue()
    for p in prefixes:
        top = args.max_id or probe_max_id(args.base, p)
        if not top:
            print(f'[skip] {p}: 探测不到文章 ID')
            continue
        lo = max(1, top - args.window + 1) if args.window else 1
        print(f'[{p}] id {lo}..{top} ({top - lo + 1} 个)')
        for i in range(lo, top + 1):
            q.put(f'{args.base}/{p}/article_detail/{i}.html')

    total = q.qsize()
    print(f'待抓取 {total} 个 URL，{args.threads} 线程')

    counters = {'ok': 0, 'fail': 0, 'att': 0}
    lock = threading.Lock()
    fh = open(args.out, 'a', encoding='utf-8')
    t0 = time.time()

    threads = [threading.Thread(target=worker,
                                args=(q, fh, counters, lock, keep, args.date_from),
                                daemon=True) for _ in range(args.threads)]
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads):
        time.sleep(8)
        print(f'[{time.time()-t0:.0f}s] ok={counters["ok"]} '
              f'fail={counters["fail"]} att={counters["att"]} left={q.qsize()}')
    fh.close()
    print('DONE', counters)


if __name__ == '__main__':
    main()
