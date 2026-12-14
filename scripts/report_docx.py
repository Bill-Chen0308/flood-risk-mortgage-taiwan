"""書面研究報告排版工具：以競賽「書面研究報告格式範本-正文.docx」為底（版面、邊界、標楷體），
提供標題、段落、方程式、表格、圖片、頁碼等函式，供 build_report.py 使用。"""
import copy
import os

import docx
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = '標楷體'
LATIN = 'Times New Roman'


def _font(run, size=12, bold=False, italic=False, color=None):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = LATIN
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts')
        rpr.append(rf)
    rf.set(qn('w:eastAsia'), FONT)
    rf.set(qn('w:ascii'), LATIN)
    rf.set(qn('w:hAnsi'), LATIN)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


class Report:
    def __init__(self, template):
        self.doc = docx.Document(template)
        body = self.doc.element.body
        for el in list(body):
            if el.tag != qn('w:sectPr'):
                body.remove(el)
        self.tab_no = 0
        self.fig_no = 0

    # ---- 文字 ----
    def para(self, text='', size=12, bold=False, align=None, indent=True, space_after=3, line=1.15, keep=False):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_after = Pt(space_after)
        pf.space_before = Pt(0)
        pf.line_spacing = line
        if indent:
            pf.first_line_indent = Pt(size * 2)
        if align == 'center':
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == 'justify' or align is None:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if keep:
            pf.keep_with_next = True
        self.rich(p, text, size, bold)
        return p

    def rich(self, p, text, size=12, bold=False):
        """**粗體** 標記。"""
        parts = text.split('**')
        for i, t in enumerate(parts):
            if t:
                _font(p.add_run(t), size, bold or (i % 2 == 1))
        return p

    def hyperlink(self, p, url, text=None, size=12):
        """在段落 p 末端加上可點擊的外部連結（Word 與轉出的 PDF 都可點）。"""
        from docx.opc.constants import RELATIONSHIP_TYPE
        r_id = p.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
        h = OxmlElement('w:hyperlink')
        h.set(qn('r:id'), r_id)
        run = p.add_run(text or url)
        _font(run, size, color='0563C1')
        run.font.underline = True
        h.append(run._r)
        p._p.append(h)
        return p

    def heading(self, text, level=1):
        size = {0: 16, 1: 14, 2: 12.5}[level]
        p = self.para(text, size=size, bold=True, indent=False, space_after=4, align='center' if level == 0 else 'left')
        p.paragraph_format.space_before = Pt(8 if level == 1 else 4)
        p.paragraph_format.keep_with_next = True
        if level != 0:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        return p

    def bullet(self, text, size=12):
        p = self.para('', size=size, indent=False, space_after=2)
        p.paragraph_format.left_indent = Pt(size * 1.5)
        p.paragraph_format.first_line_indent = Pt(-size)
        self.rich(p, '• ' + text, size)
        return p

    def equation(self, text, no=None, size=11.5):
        p = self.para('', size=size, indent=False, space_after=3, align='center')
        _font(p.add_run(text), size, italic=False)
        if no:
            _font(p.add_run(f'    ({no})'), size)
        return p

    def note(self, text, size=9.5):
        p = self.para(text, size=size, indent=False, space_after=6, line=1.0)
        return p

    def page_break(self):
        p = self.doc.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)

    # ---- 表格 ----
    def table(self, title, header, rows, note=None, widths=None, size=9.5, first_col_left=True, label=None):
        if label is None:
            self.tab_no += 1
            label = f'表 {self.tab_no}'
        cap = self.para(f'{label}　{title}' if label else title, size=10.5, bold=True, indent=False, align='center', space_after=2, keep=True)
        cap.paragraph_format.space_before = Pt(4)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.style = self.doc.styles['Table Grid'] if 'Table Grid' in [s.name for s in self.doc.styles] else None
        for i, row in enumerate([header] + rows):
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.text = ''
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (j == 0 and first_col_left) else WD_ALIGN_PARAGRAPH.CENTER
                _font(p.add_run(str(v)), size, bold=(i == 0))
                self._cell_margin(c)
        self._borders(t)
        if widths:
            for j, w in enumerate(widths):
                for r in t.rows:
                    r.cells[j].width = Cm(w)
        for r in t.rows:
            trpr = r._tr.get_or_add_trPr()
            cs = OxmlElement('w:cantSplit')
            trpr.append(cs)
        if note:
            self.note(note)
        else:
            self.para('', size=4, indent=False, space_after=0)
        return t

    def table_l(self, label, *args, **kw):
        """指定編號的表格（附錄用 表 B1 等；空字串表示不編號）。"""
        return self.table(*args, label=label, **kw)

    @staticmethod
    def _cell_margin(cell):
        tcpr = cell._tc.get_or_add_tcPr()
        mar = OxmlElement('w:tcMar')
        for side in ['top', 'bottom']:
            e = OxmlElement(f'w:{side}')
            e.set(qn('w:w'), '15')
            e.set(qn('w:type'), 'dxa')
            mar.append(e)
        for side in ['left', 'right']:
            e = OxmlElement(f'w:{side}')
            e.set(qn('w:w'), '60')
            e.set(qn('w:type'), 'dxa')
            mar.append(e)
        tcpr.append(mar)

    @staticmethod
    def _borders(t):
        """三線表：上下粗線、表頭下細線，無直線。"""
        tbl = t._tbl
        tblpr = tbl.tblPr
        b = OxmlElement('w:tblBorders')
        for side, sz in [('top', '12'), ('bottom', '12'), ('left', '0'), ('right', '0'), ('insideH', '0'), ('insideV', '0')]:
            e = OxmlElement(f'w:{side}')
            e.set(qn('w:val'), 'single' if sz != '0' else 'nil')
            if sz != '0':
                e.set(qn('w:sz'), sz)
                e.set(qn('w:color'), '000000')
            b.append(e)
        tblpr.append(b)
        for c in t.rows[0].cells:
            tcpr = c._tc.get_or_add_tcPr()
            tb = OxmlElement('w:tcBorders')
            e = OxmlElement('w:bottom')
            e.set(qn('w:val'), 'single')
            e.set(qn('w:sz'), '6')
            e.set(qn('w:color'), '000000')
            tb.append(e)
            tcpr.append(tb)

    # ---- 圖 ----
    def figure(self, path, title, width_cm=15.0, note=None, label=None):
        if label is None:
            self.fig_no += 1
            label = f'圖 {self.fig_no}'
        cap = self.para(f'{label}　{title}', size=10.5, bold=True, indent=False, align='center', space_after=2, keep=True)
        cap.paragraph_format.space_before = Pt(4)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = bool(note)
        p.add_run().add_picture(path, width=Cm(width_cm))
        if note:
            self.note(note)

    # ---- 頁碼 ----
    def page_numbers(self, section_index=-1):
        sec = self.doc.sections[section_index]
        sec.footer.is_linked_to_previous = False
        p = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run()
        for tag, txt in [('begin', None), (None, 'PAGE'), ('end', None)]:
            if tag:
                e = OxmlElement('w:fldChar')
                e.set(qn('w:fldCharType'), tag)
                r._r.append(e)
            else:
                e = OxmlElement('w:instrText')
                e.set(qn('xml:space'), 'preserve')
                e.text = txt
                r._r.append(e)
        _font(r, 10)

    def new_section(self, restart_at=None):
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        if restart_at is not None:
            pg = OxmlElement('w:pgNumType')
            pg.set(qn('w:start'), str(restart_at))
            sec._sectPr.append(pg)
        return sec

    def save(self, path):
        self.doc.save(path)
