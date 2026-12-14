"""產生競賽上傳用檔案，存於專案根目錄的「最終結果」資料夾。

依官方「研究成果上傳公告」（2026/11/30），由隊長登入競賽系統，填寫研究題目並上傳：
  1. 研究成果報告封面
  2. 研究成果報告正文（正文不可有任何可辨識身分之資訊，如隊伍名稱、隊長／隊員／指導教授姓名、學校名稱／系所／圖像）
  3. AI 使用聲明書
  4. 研究重現資料包（Replication Package）連結（非必要，須設定為可下載）
正文依官網 11/25 更新的「書面研究報告格式範本 - 正文」架構，第 6 節放研究重現資料包連結。

用法（在專案根目錄，04–05 跑完之後）：
  python scripts/make_submission.py --forbid 隊名 王小明 某某大學   # 不提供資料包連結（選填），第 6 節為說明文字
  python scripts/make_submission.py --url https://...         # 提供匿名資料包連結，第 6 節放連結並產生 04 zip
  python scripts/make_submission.py --url https://... --forbid 隊名 王小明 某某大學   # 另外檢查這些字串不在正文中

輸出：
  01_研究成果報告封面.docx      官方封面範本，已填研究主題與題目；團隊資料由團隊填寫後另存 PDF（已存在則不覆寫）
  02_研究成果報告正文.pdf       可直接上傳（每次重新產生）
  03_AI使用聲明書.docx          由團隊填寫團隊名稱與日期後另存 PDF（已存在則不覆寫）
  04_研究重現資料包_匿名版.zip   只在提供 --url 時產生：不含任何姓名或帳號的程式包，供上傳到可匿名分享的空間
  上傳清單.md                   上傳步驟與檢查結果
團隊把 01、03 填好並另存為同名 PDF 後，上傳清單會核對 PDF 是否已填寫、內容是否與 docx 一致。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pymupdf

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = os.path.join(ROOT, '最終結果')
PY = sys.executable
BODY, COVER, AI = '書面研究報告_淹水風險與房貸授信', '書面研究報告_封面', 'AI工具使用聲明書'
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
PACKAGE = ['README.md', 'LICENSE', 'requirements.txt', os.path.join('data', 'README_資料說明.md')]


def run(cmd, env=None):
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.exit(f'執行失敗：{" ".join(cmd)}\n{r.stdout}\n{r.stderr}')
    return r.stdout


def build(url):
    env = dict(os.environ, REPLICATION_URL=url or '', PYTHONIOENCODING='utf-8')
    run([PY, os.path.join('scripts', 'build_report.py')], env)
    run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join('scripts', 'export_pdf.ps1'),
         BODY + '.docx', COVER + '.docx', AI + '.docx'])
    run([PY, os.path.join('scripts', 'pdf_vector_figures.py'), BODY + '.pdf'])
    run([PY, os.path.join('scripts', 'clean_metadata.py')] + [n + e for n in (BODY, COVER, AI) for e in ('.docx', '.pdf')])


def package(path):
    """匿名版程式包：只含程式與說明，LICENSE 的著作權人改為 The authors。"""
    files = list(PACKAGE)
    sd = os.path.join(ROOT, 'scripts')
    files += [os.path.join('scripts', f) for f in sorted(os.listdir(sd)) if f.endswith(('.py', '.ps1'))]
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files:
            data = open(os.path.join(ROOT, f), 'rb').read()
            if f == 'LICENSE':
                data = re.sub(rb'Copyright \(c\) (\d{4}) .*', rb'Copyright (c) \1 The authors', data)
            z.writestr('replication_package/' + f.replace(os.sep, '/'), data)
    return files


def identity_strings():
    """執行時才讀取的身分字串：git 作者與信箱、remote 帳號、本機路徑。不寫死在程式裡，因為本程式也會放進匿名資料包。"""
    out = []
    for key in ('user.name', 'user.email'):
        r = subprocess.run(['git', 'config', key], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        v = r.stdout.strip()
        out += [v, v.split('@')[0]] if v else []
    r = subprocess.run(['git', 'remote', '-v'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    out += re.findall(r'//([^@/\s]+)@', r.stdout) + re.findall(r'github\.com[/:]([^/\s]+)/', r.stdout)
    out += [os.path.dirname(ROOT), os.path.expanduser('~')]
    return sorted({x for x in out if x and len(x) >= 4})


def scan_text(text, forbid):
    low = text.lower()
    return [w for w in forbid if w.lower() in low]


def check_body(pdf, forbid):
    d = pymupdf.open(pdf)
    text = ''.join(p.get_text() for p in d)
    links = [l['uri'] for p in d for l in p.get_links() if l.get('uri')]
    hits = scan_text(text + ' '.join(links), forbid) + sorted(set(EMAIL.findall(text)))
    meta = {k: v for k, v in d.metadata.items() if v and k not in ('format', 'encryption')}
    # 正文頁數：參考文獻之前的頁數（參考文獻與附錄不計）
    ref_page, ref_y = None, None
    for i, p in enumerate(d):
        r = p.search_for('5. 參考文獻')
        if r:
            ref_page, ref_y = i, r[0].y0
            break
    pages = (ref_page + (1 if ref_y > 120 else 0)) if ref_page is not None else len(d)
    return {'pages_total': len(d), 'pages_body': pages, 'hits': hits, 'meta': meta, 'links': links,
            'placeholder': '連結待補' in text}


def check_zip(path, forbid):
    hits = {}
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            t = z.read(n).decode('utf-8', 'replace')
            h = scan_text(t, forbid) + sorted(set(EMAIL.findall(t)))
            if h:
                hits[n] = h
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default=os.environ.get('REPLICATION_URL', ''), help='匿名研究重現資料包的連結')
    ap.add_argument('--forbid', nargs='*', default=[], help='另外檢查不可出現在正文的字串（隊名、姓名、學校等）')
    a = ap.parse_args()
    forbid = identity_strings() + a.forbid
    os.makedirs(OUT, exist_ok=True)
    print('產生報告、轉 PDF、換向量圖、清除中繼資料……', flush=True)
    build(a.url)

    shutil.copyfile(os.path.join(ROOT, BODY + '.pdf'), os.path.join(OUT, '02_研究成果報告正文.pdf'))
    kept = []
    for src, dst in [(COVER + '.docx', '01_研究成果報告封面.docx'), (AI + '.docx', '03_AI使用聲明書.docx')]:
        if os.path.exists(os.path.join(OUT, dst)):
            kept.append(dst)  # 團隊可能已填寫，不覆寫
        else:
            shutil.copyfile(os.path.join(ROOT, src), os.path.join(OUT, dst))
    zp = os.path.join(OUT, '04_研究重現資料包_匿名版.zip')
    if a.url:
        files = package(zp)
        zhits = check_zip(zp, forbid)
    else:
        files, zhits = [], []
        if os.path.exists(zp):
            os.remove(zp)  # 不提供連結時不需要資料包，避免與上傳檔案混淆（需要時加 --url 重新產生）

    body = check_body(os.path.join(OUT, '02_研究成果報告正文.pdf'), forbid)
    if a.url and 'github.com' in a.url.lower():
        body['hits'].append('連結是 GitHub 網址，帳號名稱可能可辨識身分')

    ok = not body['hits'] and not body['meta'] and not zhits and body['pages_body'] <= 12
    cover = filled_status('01_研究成果報告封面.docx', '01_研究成果報告封面.pdf',
                          '待團隊填寫團隊名稱、學校、成員姓名／科系／年級、指導教授後，於 Word「另存新檔」為同名 PDF 再上傳')
    aidecl = filled_status('03_AI使用聲明書.docx', '03_AI使用聲明書.pdf',
                           '待團隊填寫團隊名稱與日期後，另存同名 PDF 再上傳（官方範本沒有簽名欄）')
    ready = ok and cover[2] and aidecl[2]
    lines = [
        '# 前瞻金融研究競賽：研究成果上傳清單',
        '',
        '上傳期間：2026/12/1（二）～12/21（一）23:59，由隊長登入競賽系統「專區主頁／研究成果資料上傳」。',
        '',
        '## 系統欄位',
        '',
        f'- 研究題目：{_title()}',
        f'- 研究重現資料包連結（選填）：{a.url or "不提供，欄位留空"}',
        '',
        '## 上傳檔案',
        '',
        '| 上傳項目 | 檔案 | 狀態 |',
        '|---|---|---|',
        f'| 研究成果報告封面 | {cover[0]} | {cover[1]} |',
        f'| 研究成果報告正文 | 02_研究成果報告正文.pdf | 可直接上傳（第 6 節：{"匿名資料包連結" if a.url else "不另提供連結，說明可經由主辦單位索取程式"}；正文 {body["pages_body"]} 頁，全檔 {body["pages_total"]} 頁含參考文獻與附錄） |',
        f'| AI 使用聲明書 | {aidecl[0]} | {aidecl[1]} |',
    ] + ([f'| 研究重現資料包（選填） | 04_研究重現資料包_匿名版.zip | 已上傳至匿名空間，系統欄位填上方連結 |'] if a.url else []) + [
        '',
        '## 研究重現資料包連結（選填）',
        '',
        ('已提供匿名連結。' if a.url else '本次不提供。') +
        '正文不可出現可辨識身分的資訊，因此不使用掛在個人帳號下的 GitHub repo。若要提供，OSF 自 2026/11/16 起已不能新建專案（無法再建立匿名檢視連結），'
        '可改用 Zenodo（作者設為 Anonymous，以分享連結提供）或用名稱不含本名的帳號以 Google 雲端硬碟分享，再於專案根目錄執行：',
        '',
        '```',
        'python scripts/make_submission.py --url https://（匿名連結） --forbid （隊名） （成員姓名） （學校）',
        '```',
        '',
        '這會產生 04_研究重現資料包_匿名版.zip 並把連結放進正文第 6 節；已填寫的 01、03 不會被覆寫。',
        '',
        '## 自動檢查結果',
        '',
        f'- 三個上傳檔案：{"皆可直接上傳" if ready else "尚未全部可直接上傳（見上表）"}',
        f'- 正文頁數（不含參考文獻與附錄）：{body["pages_body"]} 頁（規定 8–12 頁）',
        f'- 正文 PDF 中繼資料：{"已清除" if not body["meta"] else body["meta"]}',
        f'- 正文可辨識身分字串（git 作者、信箱、帳號、本機路徑{"與 --forbid 字串" if a.forbid else ""}）：{"未發現" if not body["hits"] else "、".join(body["hits"])}',
    ] + ([f'- 資料包可辨識身分字串：{"未發現" if not zhits else zhits}',
          f'- 資料包內容：{len(files)} 個檔案（程式、README、LICENSE、requirements.txt、資料說明；不含原始資料）'] if a.url else []) + [
        f'- 正文內的連結：{"、".join(body["links"]) if body["links"] else "無"}',
        '',
        '團隊姓名、學校、隊名等字串只有在執行時以 --forbid 提供才會檢查；上傳前請再自行瀏覽正文一次。',
    ]
    if kept:
        lines += ['', f'注意：{"、".join(kept)} 已存在，未覆寫（保留團隊已填寫的內容）。']
    open(os.path.join(OUT, '上傳清單.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines[-14:]))
    print('\n全部檢查通過' if ok else '\n有項目需要處理，見上傳清單.md')
    print('三個上傳檔案皆可直接上傳' if ready else '尚未全部可直接上傳：' + '、'.join(
        x for x, c in [('封面 PDF', cover[2]), ('AI 聲明書 PDF', aidecl[2])] if not c))


def _docx_chunks(path):
    """docx 的文字切成短句（去空白），用來核對 PDF 是否由同一份 docx 另存。"""
    import docx
    d = docx.Document(path)
    texts = [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
    out = []
    for t in texts:
        for x in re.split(r'[。；，、：（）\n]', re.sub(r'\s+', '', t)):
            if len(x) >= 4 and not set(x) <= set('_＿'):
                out.append(x)
    return out


def filled_status(docx_name, pdf_name, todo):
    """團隊手填文件（封面、AI 聲明書）的上傳狀態：PDF 是否存在、是否還有空白欄位、內容是否與 docx 一致。"""
    dp, pp = os.path.join(OUT, docx_name), os.path.join(OUT, pdf_name)
    if not os.path.exists(pp):
        return docx_name, todo, False
    t = re.sub(r'\s+', '', ''.join(pg.get_text() for pg in pymupdf.open(pp)))
    if '____' in t or '＿＿＿' in t:
        return pdf_name, 'PDF 仍有未填寫的空白欄位，請填好 docx 後重新另存 PDF', False
    if os.path.exists(dp):
        miss = [x for x in _docx_chunks(dp) if x not in t]
        if miss:
            return pdf_name, f'PDF 與 {docx_name} 內容不同（例如「{miss[0]}」），docx 修改後請重新另存 PDF', False
    return pdf_name, '可直接上傳（已填寫，內容與 docx 一致）', True


def _title():
    src = open(os.path.join(ROOT, 'scripts', 'build_report.py'), encoding='utf-8').read()
    return re.search(r"^TITLE = '([^']+)'", src, re.M).group(1)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
