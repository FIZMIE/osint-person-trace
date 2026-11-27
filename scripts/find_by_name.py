#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""find_by_name.py — 在已解析语料里定位指定姓名，抽取邻近的身份字段

不只是 grep：会把姓名前后窗口里的
身份证号、手机号、学号、班级、性别 一起抽出来，
方便判断这条命中是不是目标本人。

用法:
    python find_by_name.py --names 张三,张某某 --text osint/text
    python find_by_name.py --names 张三 --pages pages.jsonl
"""
import argparse
import glob
import json
import os
import re
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ID_CARD = re.compile(r'(?<!\d)(\d{17}[\dXx])(?!\d)')
PHONE = re.compile(r'(?<!\d)(1[3-9]\d{9})(?!\d)')
STUDENT_ID = re.compile(r'(?<!\d)(2[0-6]\d{10})(?!\d)')
CLASS = re.compile(r'((?:19|20|21|22|23|24|25|26)级[\u4e00-\u9fa5（）()A-Za-z0-9]{1,18}?班)')
DORM = re.compile(r'([\u4e00-\u9fa5]{2,4}苑[A-Za-z]?栋?\d{2,4})')


def load_corpus(text_dir='', pages_files=None):
    items = []
    if text_dir:
        for p in glob.glob(os.path.join(text_dir, '*.txt')):
            try:
                items.append((p, open(p, encoding='utf-8').read()))
            except Exception:
                pass
    for pf in (pages_files or []):
        if not os.path.exists(pf):
            continue
        for line in open(pf, encoding='utf-8'):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            items.append((rec.get('url', pf),
                          rec.get('title', '') + ' || ' + rec.get('body', '')))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', required=True, help='逗号分隔')
    ap.add_argument('--text', default='')
    ap.add_argument('--pages', default='', help='pages.jsonl 逗号分隔')
    ap.add_argument('--window', type=int, default=180)
    ap.add_argument('--max-occ', type=int, default=6)
    args = ap.parse_args()

    names = [n.strip() for n in args.names.split(',') if n.strip()]
    pages = [p.strip() for p in args.pages.split(',') if p.strip()]
    corpus = load_corpus(args.text, pages)
    print(f'语料 {len(corpus)} 份\n')

    for name in names:
        print('=' * 68)
        print(f'### {name}')
        total = 0
        for src, text in corpus:
            for m in re.finditer(re.escape(name), text):
                total += 1
                if total > args.max_occ:
                    break
                w = args.window
                seg = text[max(0, m.start() - w):m.end() + w]
                print(f'\n[{src}]')
                print('  ', seg.replace('\n', ' ')[:420])
                found = {
                    '身份证': ID_CARD.findall(seg),
                    '手机号': PHONE.findall(seg),
                    '学号': STUDENT_ID.findall(seg),
                    '班级': list(set(CLASS.findall(seg))),
                    '宿舍': list(set(DORM.findall(seg))),
                }
                for k, v in found.items():
                    if v:
                        print(f'   >>> {k}: {v[:4]}')
            if total > args.max_occ:
                break
        print(f'\n  共 {total} 处')


if __name__ == '__main__':
    main()
