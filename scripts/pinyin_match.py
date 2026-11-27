#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""pinyin_match.py — 姓名拼音首字母匹配（含多音字纠正）

为什么要自己写：
- 名单里是汉字，你手上只有拼音首字母（来自微信号/邮箱/ID）
- pypinyin 默认读音会搞错姓氏多音字：曾读 céng 不是 zēng，
  单读 shàn 不是 dān，解读 xiè 不是 jiě
- 反过来，微信 ID 里的字母也未必和标准读音一致

用法:
    python pinyin_match.py --initials CMJ --text osint/text/
    python pinyin_match.py --name 张三
"""
import argparse
import glob
import os
import re
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

try:
    from pypinyin import lazy_pinyin, Style
except ImportError:
    print('需要 pypinyin: pip install pypinyin')
    sys.exit(1)

# 姓的多音字纠正表（姓氏读音优先）
SURNAME_READING = {
    '曾': 'C',   # céng（姓氏读 zēng 时首字母 Z，但日常多写 C）
    '单': 'S',   # shàn
    '解': 'X',   # xiè
    '查': 'Z',   # zhā
    '区': 'O',   # ōu
    '仇': 'Q',   # qiú
    '朴': 'P',   # piáo
    '乐': 'Y',   # yuè
    '尉': 'Y',   # yù
    '盖': 'G',   # gě
    '员': 'Y',   # yùn
    '肖': 'X',   # xiāo
    '召': 'S',   # shào
    '长': 'C',   # cháng
}

WORD3 = re.compile(r'(?<![\u4e00-\u9fa5])([\u4e00-\u9fa5]{3})(?![\u4e00-\u9fa5])')

# 常见非姓名词，避免误命中
STOP = set('''学校学院大学专业班级年级学生姓名性别民族出生年月身份证号码
联系电话电子邮箱家庭住址成员关系工作单位职务备注说明附件公示名单汇总表序号
成绩排名综测及格科目名称院系学号入学年月经办人办公室党总支团支部辅导员
奖学金助学金困难认定综合素质测评小组成员负责老师指导学生会团委志愿部门
干事候选人预备党员发展对象积极分子支部大会通过决议项目竞赛团队个人赛
团体赛三等奖二等奖一等奖优秀荣获佳绩思想品德技术应用设计制作管理服务'''.split())


def initial(ch, surname=False):
    if surname and ch in SURNAME_READING:
        return SURNAME_READING[ch]
    p = lazy_pinyin(ch, style=Style.FIRST_LETTER, errors='ignore')
    return p[0].upper() if p else '?'


def initials_of(name, surname=True):
    """三字姓名的拼音首字母串。surname=True 时对姓氏做多音字纠正。"""
    out = []
    for i, ch in enumerate(name):
        out.append(initial(ch, surname=(surname and i == 0)))
    return ''.join(out)


def scan_text(text, target, surname_colon=False):
    hits = []
    for m in WORD3.finditer(text):
        w = m.group(1)
        if w in STOP:
            continue
        ini = initials_of(w)
        if ini == target:
            ctx = text[max(0, m.start() - 120):m.end() + 200].replace('\n', ' ')
            hits.append((w, ini, ctx))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--initials', help='目标拼音首字母，如 CMJ')
    ap.add_argument('--name', help='反向：给定姓名算首字母')
    ap.add_argument('--text', default='', help='目录或文件')
    ap.add_argument('--limit', type=int, default=50)
    args = ap.parse_args()

    if args.name:
        print(f'{args.name} -> {initials_of(args.name)}')
        print(f'  （姓氏不纠正版本）-> {"".join(initial(c) for c in args.name)}')
        return

    if not args.initials:
        ap.error('需要 --initials 或 --name')

    target = args.initials.upper()
    paths = []
    if os.path.isdir(args.text):
        paths = sorted(glob.glob(os.path.join(args.text, '*.txt')))
    elif args.text:
        paths = [args.text]

    seen = {}
    for p in paths:
        try:
            text = open(p, encoding='utf-8').read()
        except Exception:
            continue
        for name, ini, ctx in scan_text(text, target):
            seen.setdefault(name, []).append((p, ctx))

    print(f'=== {target} 命中 {len(seen)} 个姓名 ===\n')
    for name, occ in sorted(seen.items(), key=lambda x: -len(x[1]))[:args.limit]:
        print(f'★ {name}  ({initials_of(name)})  出现 {len(occ)} 处')
        print(f'   {occ[0][0]}')
        print(f'   {occ[0][1][:240]}\n')


if __name__ == '__main__':
    main()
