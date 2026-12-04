"""交件前清除檔案的隱藏字元與中繼資料（metadata）。

做法比照 guillaumemeyer/watermarks-remover 的 Layer A（不可見 Unicode 字元）與檔案中繼資料清除，
但只用標準函式庫與 pymupdf 自行實作，不下載或執行該專案的程式；不做 Layer B（以 LLM 改寫文字）。

  .docx：刪除正文中的不可見／格式控制字元；清空作者、最後修改者、描述、修訂次數等核心屬性；
         移除範本殘留的自訂屬性（GrammarlyDocumentId）；移除內嵌 PNG 的文字區塊（Software 等）。
  .pdf ：清空作者、建立程式、產生程式等資訊欄位，並刪除 XMP。

刻意保留：全形空白 U+3000（中文排版用，例如「表 1　標題」與簽名欄）、numbering.xml 中項目符號字型的私用區字元。

用法（在專案根目錄）：
  python scripts/clean_metadata.py 書面研究報告_淹水風險與房貸授信.docx 書面研究報告_淹水風險與房貸授信.pdf AI工具使用聲明書.docx AI工具使用聲明書.pdf
"""
import datetime as dt
import os
import re
import struct
import sys
import tempfile
import unicodedata
import zipfile
import zlib

# ---- 不可見字元（與 watermarks-remover 的 STRIP_CODEPOINTS 相同範圍）----
STRIP = set([0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, *range(0x180B, 0x1810), *range(0x200B, 0x2010),
             *range(0x202A, 0x202F), *range(0x2060, 0x2065), *range(0x2066, 0x2070), 0xFEFF, *range(0xFE00, 0xFE10),
             0x3164, 0xFFA0, *range(0xFFF9, 0xFFFC)])
# 看起來像一般空白的字元 → 換成 U+0020（不含 U+3000，見上方說明）
SPACES = set([0x00A0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F])


def _bad(ch):
    o = ord(ch)
    if o in STRIP:
        return True
    if 0xE0000 <= o <= 0xE0FFF:                      # 標籤字元、變體選擇符補充
        return True
    if 0xFDD0 <= o <= 0xFDEF or (o & 0xFFFE) == 0xFFFE:  # 非字元
        return True
    if 0xE000 <= o <= 0xF8FF or o >= 0xF0000:        # 私用區
        return True
    return unicodedata.category(ch) == 'Cf'


def clean_text(s):
    out, n = [], 0
    for ch in s:
        if ord(ch) in SPACES:
            out.append(' ')
            n += 1
        elif _bad(ch):
            n += 1
        else:
            out.append(ch)
    return ''.join(out), n


# ---- PNG：只保留影像必要區塊，刪除 tEXt/iTXt/zTXt/tIME/eXIf 等文字與時間資訊 ----
PNG_KEEP = {b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS', b'gAMA', b'cHRM', b'sRGB', b'iCCP', b'sBIT', b'pHYs', b'bKGD'}


def clean_png(b):
    sig = b'\x89PNG\r\n\x1a\n'
    if not b.startswith(sig):
        return b, 0
    pos, out, dropped = 8, [sig], 0
    while pos < len(b):
        ln, typ = struct.unpack('>I4s', b[pos:pos + 8])
        chunk = b[pos:pos + 12 + ln]
        if typ in PNG_KEEP:
            out.append(chunk)
        else:
            dropped += 1
        pos += 12 + ln
    return b''.join(out), dropped


def core_xml():
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return ("<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n"
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title></dc:title><dc:subject></dc:subject><dc:creator></dc:creator><cp:keywords></cp:keywords>'
            '<dc:description></dc:description><cp:lastModifiedBy></cp:lastModifiedBy><cp:revision>1</cp:revision>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>').encode('utf-8')


TEXT_PARTS = re.compile(r'^word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$')


def clean_docx(path):
    zin = zipfile.ZipFile(path)
    names = zin.namelist()
    drop = {n for n in names if n == 'docProps/custom.xml'}
    report = {'隱藏字元': 0, '移除 PNG 區塊': 0, '移除部件': sorted(drop)}
    fd, tmp = tempfile.mkstemp(suffix='.docx', dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for n in names:
            if n in drop:
                continue
            b = zin.read(n)
            if TEXT_PARTS.match(n):
                s, k = clean_text(b.decode('utf-8'))
                report['隱藏字元'] += k
                b = s.encode('utf-8')
            elif n == 'docProps/core.xml':
                b = core_xml()
            elif n == 'docProps/app.xml':
                s = b.decode('utf-8')
                s = re.sub(r'<TotalTime>\d+</TotalTime>', '<TotalTime>0</TotalTime>', s)
                s = re.sub(r'<(Company|Manager)>[^<]*</\1>', r'<\1></\1>', s)
                b = s.encode('utf-8')
            elif n == '_rels/.rels' and drop:
                b = re.sub(rb'<Relationship [^>]*Target="docProps/custom\.xml"\s*/>', b'', b)
            elif n == '[Content_Types].xml' and drop:
                b = re.sub(rb'<Override [^>]*PartName="/docProps/custom\.xml"[^>]*/>', b'', b)
            elif n.startswith('word/media/') and n.lower().endswith('.png'):
                b, k = clean_png(b)
                report['移除 PNG 區塊'] += k
            zout.writestr(zin.getinfo(n), b)
    zin.close()
    os.replace(tmp, path)
    return report


def clean_pdf(path):
    import pymupdf
    d = pymupdf.open(path)
    n_pages = d.page_count
    hidden = sum(_bad(c) or ord(c) in SPACES for p in d for c in p.get_text())
    d.set_metadata({'title': '', 'author': '', 'subject': '', 'keywords': '', 'creator': '', 'producer': '',
                    'creationDate': '', 'modDate': ''})
    d.del_xml_metadata()
    fd, tmp = tempfile.mkstemp(suffix='.pdf', dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    d.save(tmp, garbage=3, deflate=True)
    d.close()
    os.replace(tmp, path)
    d = pymupdf.open(path)
    assert d.page_count == n_pages
    meta = {k: v for k, v in d.metadata.items() if v and k not in ('format', 'encryption')}
    d.close()
    return {'頁數': n_pages, '正文隱藏字元（PDF 內僅檢查）': hidden, '剩餘資訊欄位': meta or '無'}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for f in sys.argv[1:]:
        if f.lower().endswith('.docx'):
            print(f, clean_docx(f))
        elif f.lower().endswith('.pdf'):
            print(f, clean_pdf(f))
        else:
            print(f, '略過（只處理 .docx／.pdf）')
