#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""batch_files.py — 批量解析附件（子进程隔离 + 超时强杀）

用法:
    python batch_files.py --pages pages.jsonl --texts osint/text --timeout 70
    python batch_files.py --urls urls.txt --texts osint/text

对每个附件启动一个 parse_attachment.py 子进程，超时直接 kill。
这样单个坏文件不会拖死整批。
"""
import argparse
import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
PARSER = os.path.join(HERE, 'parse_attachment.py')


def collect(pages_file=None, urls_file=None):
    seen, out = set(), []
    if pages_file and os.path.exists(pages_file):
        for line in open(pages_file, encoding='utf-8'):
            rec = json.loads(line)
            for a in rec.get('atts', []):
                if a not in seen:
                    seen.add(a)
                    out.append(a)
    if urls_file and os.path.exists(urls_file):
        for line in open(urls_file, encoding='utf-8'):
            u = line.strip()
            if u and u not in seen:
                seen.add(u)
                out.append(u)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pages', default='pages.jsonl')
    ap.add_argument('--urls', default='')
    ap.add_argument('--texts', default='osint/text')
    ap.add_argument('--timeout', type=int, default=70)
    ap.add_argument('--threads', type=int, default=8)
    args = ap.parse_args()

    urls = collect(args.pages, args.urls or None)
    os.makedirs(args.texts, exist_ok=True)
    print(f'待处理 {len(urls)} 个附件')

    q = queue.Queue()
    for u in urls:
        q.put(u)
    lock = threading.Lock()
    stat = {'ok': 0, 'fail': 0, 'timeout': 0, 'skip': 0}

    def worker():
        while True:
            try:
                url = q.get_nowait()
            except queue.Empty:
                return
            h = hashlib.md5(url.encode()).hexdigest()[:12]
            out = os.path.join(args.texts, f'{h}.txt')
            if os.path.exists(out) and os.path.getsize(out) > 120:
                with lock:
                    stat['skip'] += 1
                continue
            try:
                r = subprocess.run([sys.executable, PARSER, url, out],
                                   capture_output=True, timeout=args.timeout)
                with lock:
                    if r.returncode == 0:
                        stat['ok'] += 1
                    else:
                        stat['fail'] += 1
            except subprocess.TimeoutExpired:
                with lock:
                    stat['timeout'] += 1
            except Exception:
                with lock:
                    stat['fail'] += 1

    t0 = time.time()
    ths = [threading.Thread(target=worker, daemon=True) for _ in range(args.threads)]
    for t in ths:
        t.start()
    while any(t.is_alive() for t in ths):
        time.sleep(8)
        print(f'[{time.time()-t0:.0f}s] {stat} left={q.qsize()}')
    print('DONE', stat)


if __name__ == '__main__':
    main()
