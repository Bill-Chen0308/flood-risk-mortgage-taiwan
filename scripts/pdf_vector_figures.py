"""把 Word 轉出的 PDF 報告中的圖，原位換成 make_figures.py 產生的向量版圖。

Word 2010 轉 PDF 時，圖片最高只保留約 200 dpi，放大檢視時圖中文字會略顯模糊；向量圖則不論放大多少都清晰。
位置與尺寸完全沿用 Word 的版面，不影響頁數與排版。圖的順序依 make_figures.REPORT_ORDER，並以長寬比核對。

用法（在 export_pdf.ps1 之後、clean_metadata.py 之前執行）：
  python scripts/pdf_vector_figures.py 書面研究報告_淹水風險與房貸授信.pdf
"""
import os
import sys
import tempfile

import pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_figures  # noqa: E402


def replace(path):
    d = pymupdf.open(path)
    found = []
    for page in d:
        for img in page.get_images(full=True):
            xref, w, h = img[0], img[2], img[3]
            for r in page.get_image_rects(xref):
                found.append((page.number, r.y0, xref, r, w / h))
    found.sort(key=lambda x: (x[0], x[1]))
    names = make_figures.REPORT_ORDER
    if len(found) != len(names):
        raise SystemExit(f'PDF 內有 {len(found)} 張圖，但 REPORT_ORDER 列了 {len(names)} 張，請先核對。')
    for (pno, _, xref, rect, asp), name in zip(found, names):
        src = pymupdf.open(os.path.join(make_figures.FIG, name + '.pdf'))
        sasp = src[0].rect.width / src[0].rect.height
        if abs(sasp / asp - 1) > 0.01:
            raise SystemExit(f'第 {pno + 1} 頁的圖長寬比 {asp:.3f} 與 {name}.pdf 的 {sasp:.3f} 不符，請先核對圖的順序。')
        page = d[pno]
        page.delete_image(xref)
        page.show_pdf_page(rect, src, 0)
        print(f'  第 {pno + 1} 頁：{name} → 向量圖')
    fd, tmp = tempfile.mkstemp(suffix='.pdf', dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    d.save(tmp, garbage=3, deflate=True)
    d.close()
    os.replace(tmp, path)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for f in sys.argv[1:]:
        print(f)
        replace(f)
