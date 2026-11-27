#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""parse_attachment.py — 单文件解析器（下载 + 解析 + 落盘）

设计要点：**每个文件跑在独立子进程里**，因为 RapidOCR 在大 PDF 上会卡死，
且多线程共享 onnxruntime 引擎会死锁。父进程用 subprocess timeout 强杀。

用法:
    python parse_attachment.py <url> <out.txt>
    python parse_attachment.py --local <本地文件> <out.txt>

支持: .pdf（文字层优先，扫描件走 OCR）、.xlsx、.xls、.docx、.txt/.csv
"""
import hashlib
import os
import ssl
import sys
import urllib.request

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

CACHE = 'osint/files'
MAX_PDF_PAGES = 4          # 只读前几页，避免超大 PDF 拖死
SKIP_PDF_BYTES = 6 * 1024 * 1024


def download(url, ref=''):
    if url.startswith('/'):
        base = ref.split('/', 3)[:3]
        url = '/'.join(base) + url if base else url
    name = url.rsplit('/', 1)[-1].split('?')[0]
    ext = os.path.splitext(name)[1].lower()
    h = hashlib.md5(url.encode()).hexdigest()[:12]
    os.makedirs(CACHE, exist_ok=True)
    fn = os.path.join(CACHE, f'{h}{ext}')
    if not os.path.exists(fn) or os.path.getsize(fn) == 0:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        data = urllib.request.urlopen(req, timeout=90, context=CTX).read()
        with open(fn, 'wb') as f:
            f.write(data)
    return fn, ext


def parse_pdf(fn):
    from pypdf import PdfReader
    rd = PdfReader(fn)
    pages = rd.pages[:MAX_PDF_PAGES]
    txt = '\n'.join((p.extract_text() or '') for p in pages)
    if len(txt.strip()) > 60:            # 有文字层，直接用
        return txt
    from rapidocr_onnxruntime import RapidOCR
    eng = RapidOCR()
    parts = []
    for i, pg in enumerate(pages):
        try:
            for img in pg.images:
                res, _ = eng(img.data)
                if res:
                    parts.append(' '.join(x[1] for x in res))
        except Exception as e:
            parts.append(f'[img err {i} {e}]')
    return '\n'.join(parts)


def parse_xlsx(fn):
    from openpyxl import load_workbook
    out = []
    wb = load_workbook(fn, data_only=True, read_only=True)
    for ws in wb.worksheets:
        out.append(f'### sheet {ws.title}')
        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c not in (None, '')]
            if cells:
                out.append(' | '.join(cells))
    return '\n'.join(out)


def parse_xls(fn):
    import xlrd
    out = []
    book = xlrd.open_workbook(fn)
    for ws in book.sheets():
        out.append(f'### sheet {ws.name}')
        for r in range(ws.nrows):
            cells = [str(c.value).strip() for c in ws.row(r)
                     if str(c.value).strip() not in ('', 'None')]
            if cells:
                out.append(' | '.join(cells))
    return '\n'.join(out)


def parse_docx(fn):
    from docx import Document
    d = Document(fn)
    out = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                out.append(' | '.join(cells))
    return '\n'.join(out)


def parse_plain(fn):
    raw = open(fn, 'rb').read()
    for enc in ('utf-8', 'gb18030', 'utf-16'):
        try:
            return raw.decode(enc)
        except Exception:
            pass
    return raw.decode('utf-8', 'ignore')


def main():
    args = [a for a in sys.argv[1:] if a != '--local']
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    src, out = args[0], args[1]

    if '--local' in sys.argv:
        fn, ext = src, os.path.splitext(src)[1].lower()
    else:
        fn, ext = download(src)

    if ext == '.pdf' and os.path.getsize(fn) > SKIP_PDF_BYTES:
        print('SKIP_BIG')
        return

    if ext == '.pdf':
        text = parse_pdf(fn)
    elif ext == '.xlsx':
        text = parse_xlsx(fn)
    elif ext == '.xls':
        text = parse_xls(fn)
    elif ext == '.docx':
        text = parse_docx(fn)
    else:
        text = parse_plain(fn)

    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'[SRC] {src}\n\n{text}')
    print(f'OK {len(text)}')


if __name__ == '__main__':
    main()
