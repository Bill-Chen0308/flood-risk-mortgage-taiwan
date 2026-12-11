"""抓取聯徵「住宅貸款統計查詢網」的鄉鎮市區 × 建物類別 × 季 房貸統計（流量，平均數）。

資料來源：財團法人金融聯合徵信中心，住宅貸款統計查詢網
https://member.jcic.org.tw/main_member/MorgageQuery.aspx
（引用時請註明資料來源；網站規定不得做為商業使用。）

用法（在專案資料夾執行）：
    py scripts/fetch_jcic_town_type.py              # 全部縣市、預設 4 種建物類別
    py scripts/fetch_jcic_town_type.py --cities D   # 只抓台南市（測試用）
    py scripts/fetch_jcic_town_type.py --limit 3    # 每個縣市只抓前 3 個鄉鎮（測試用）

輸出：
    data/raw/jcic_town_type_flow.csv   每列 = 鄉鎮 × 建物類別 × 季
    data/raw/jcic_fetch_log.csv        每次查詢的紀錄，可中斷後續抓（已成功的組合會跳過）

注意：
- 樣本數不到 10 筆的資料格，網站不揭露，該季直接不會出現在結果中。
- 每次查詢之間會暫停數秒，避免造成網站負擔；全部抓完約需 1–2 小時。
- 只使用 Python 標準函式庫。
"""
import argparse
import csv
import html
import http.cookiejar
import os
import random
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

URL = 'https://member.jcic.org.tw/main_member/MorgageQuery.aspx'

# Python 3.13 預設開啟 VERIFY_X509_STRICT，部分政府網站憑證缺少 Subject Key Identifier 會被拒；
# 只關閉嚴格格式檢查，仍驗證憑證鏈與主機名稱
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
P = 'ctl00$ContentPlaceHolder1$'
DEFAULT_TYPES = ['01', '02', '04', '05']  # 公寓、電梯大廈、別墅、透天厝
FIELDS = {
    'MG_COUNT': 'n',
    'MG_CREDIT_BALANCE': 'credit_balance_k',
    'MG_LINE_OF_CREDIT': 'line_of_credit_k',
    'MG_APPRAISAL': 'appraisal_k',
    'MG_LOAN_TO_VALUE': 'ltv_mean',
    'MG_MED_PERCENT': 'ltv_median',
    'MG_WEI_PERCENT': 'ltv_weighted',
    'MG_LENDING_RATE': 'rate',
    'MG_FLOOR_AREA': 'floor_area_m2',
    'MG_APPRAISAL_TO_PRICE': 'appraisal_to_price',
}
OUT_COLS = ['city_code', 'city', 'town_code', 'town', 'type_code', 'type', 'period', 'stat'] + list(FIELDS.values()) + ['fetched_at']
LOG_COLS = ['city_code', 'city', 'town_code', 'town', 'type_code', 'type', 'status', 'records', 'fetched_at', 'message']


class Client:
    def __init__(self, delay):
        self.delay = delay
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                                  urllib.request.HTTPSHandler(context=CTX))
        self.opener.addheaders = [('User-Agent', 'Mozilla/5.0 (academic research; student competition data collection)')]
        self.last = 0.0

    def _wait(self):
        gap = self.delay + random.uniform(0, self.delay * 0.5)
        sleep = self.last + gap - time.time()
        if sleep > 0:
            time.sleep(sleep)
        self.last = time.time()

    def request(self, data=None, tries=4):
        for k in range(tries):
            self._wait()
            try:
                body = urllib.parse.urlencode(data).encode() if data is not None else None
                return self.opener.open(URL, body, timeout=90).read().decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001 - retry any network error
                if k == tries - 1:
                    raise
                time.sleep(10 * (k + 1))
                print(f'  重試 {k + 1}: {e}', flush=True)


def form_fields(page):
    form = re.search(r'<form[^>]*>(.*)</form>', page, re.S).group(1)
    f = {}
    for m in re.finditer(r'<input[^>]+>', form):
        t = m.group(0)
        name = re.search(r'name="([^"]+)"', t)
        typ = re.search(r'type="([^"]+)"', t)
        if not name or (typ and typ.group(1) in ('submit', 'button', 'image', 'checkbox', 'radio')):
            continue
        val = re.search(r'value="([^"]*)"', t)
        f[html.unescape(name.group(1))] = html.unescape(val.group(1)) if val else ''
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', form, re.S):
        sel = re.search(r'<option[^>]*selected="selected"[^>]*value="([^"]*)"', m.group(2)) or re.search(r'<option[^>]*value="([^"]*)"', m.group(2))
        f[html.unescape(m.group(1))] = html.unescape(sel.group(1)) if sel else ''
    return f


def options(page, field):
    m = re.search(r'name="' + re.escape(P + field) + r'"[^>]*>(.*?)</select>', page, re.S)
    return [(v, html.unescape(t).strip()) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)</option>', m.group(1))]


def parse_rows(page):
    count = re.search(r'recordcount">\s*共\s*(\d+)', page)
    rows = []
    for part in page.split('gvPaging_lblItemIndex_')[1:]:
        per = re.search(r'>(\d{4}Q\d)</td>', part)
        stat = re.search(r'>(\d{4}Q\d)</td>\s*<td[^>]*>([^<]*)</td>', part)
        vals = {k: v.strip() for k, _, v in re.findall(r'gvPaging_(MG_[A-Z_]+?)_(\d+)">([^<]*)</span>', part)}
        if not per:
            continue
        row = {'period': per.group(1), 'stat': stat.group(2).strip() if stat else ''}
        for k, col in FIELDS.items():
            row[col] = vals.get(k, '').replace(',', '').replace('%', '')
        rows.append(row)
    return (int(count.group(1)) if count else None), rows


def load_done(log_path):
    done = set()
    if os.path.exists(log_path):
        with open(log_path, encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r['status'] in ('ok', 'empty'):
                    done.add((r['city_code'], r['town_code'], r['type_code']))
    return done


def append(path, cols, rows):
    new = not os.path.exists(path)
    with open(path, 'a', encoding='utf-8-sig' if new else 'utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        if new:
            w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'raw'))
    ap.add_argument('--cities', default='', help='縣市代碼，逗號分隔，例如 D,E；預設全部')
    ap.add_argument('--types', default=','.join(DEFAULT_TYPES), help='建物類別代碼，逗號分隔')
    ap.add_argument('--limit', type=int, default=0, help='每個縣市最多抓幾個鄉鎮（測試用）')
    ap.add_argument('--delay', type=float, default=2.0, help='兩次請求之間至少暫停幾秒')
    a = ap.parse_args()

    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(a.out_dir, exist_ok=True)
    out_path = os.path.join(a.out_dir, 'jcic_town_type_flow.csv')
    log_path = os.path.join(a.out_dir, 'jcic_fetch_log.csv')
    done = load_done(log_path)

    debug_dir = os.path.join(a.out_dir, '_debug')
    debug_saved = 0

    c = Client(a.delay)
    p0 = c.request()
    periods = [v for v, _ in options(p0, 'F_DATA_PERIOD_S')]

    def open_city(city_code):
        """重新建立連線並切換到指定縣市，回傳 (表單欄位, 該縣市頁面)。"""
        nonlocal c
        for k in range(6):
            try:
                c = Client(a.delay)
                first = c.request()
                page = c.request({**form_fields(first), '__EVENTTARGET': P + 'F_BUILDING_CITY', P + 'F_BUILDING_CITY': city_code})
                fields = form_fields(page)
                options(page, 'F_BUILDING_COUNTY')
                return fields, page
            except Exception as e:  # noqa: BLE001 - 網站偶爾回傳空白頁
                print(f'  切換縣市 {city_code} 失敗，{20 * (k + 1)} 秒後重試（{k + 1}）：{e}', flush=True)
                time.sleep(20 * (k + 1))
        raise RuntimeError(f'切換縣市 {city_code} 連續失敗')
    cities = [(v, t) for v, t in options(p0, 'F_BUILDING_CITY') if v != '00000']
    types = dict(options(p0, 'F_BUILDING_CLASS'))
    want_types = [t for t in a.types.split(',') if t in types]
    if a.cities:
        keep = set(a.cities.split(','))
        cities = [x for x in cities if x[0] in keep]
    print(f'期間 {periods[0]}–{periods[-1]}；縣市 {len(cities)} 個；建物類別 {[types[t] for t in want_types]}；已完成 {len(done)} 組', flush=True)

    fails_in_row = 0
    total_rows = 0
    for city_code, city in cities:
        f1, p1 = open_city(city_code)
        towns = [(v, t) for v, t in options(p1, 'F_BUILDING_COUNTY') if v != '0000000']
        if a.limit:
            towns = towns[:a.limit]
        print(f'[{city}] {len(towns)} 個鄉鎮', flush=True)
        for town_code, town in towns:
            for tcode in want_types:
                key = (city_code, town_code, tcode)
                if key in done:
                    continue
                params = {'__EVENTTARGET': '', P + 'F_DATA_TYPE': '1', P + 'F_BUILDING_CITY': city_code,
                          P + 'F_BUILDING_COUNTY': town_code, P + 'F_BUILDING_CLASS': tcode,
                          P + 'F_DATA_PERIOD_S': periods[0], P + 'F_DATA_PERIOD_E': periods[-1],
                          P + 'F_STATISTICS': '1', P + 'bt_Query': '查詢'}
                now = datetime.now().isoformat(timespec='seconds')
                log = {'city_code': city_code, 'city': city, 'town_code': town_code, 'town': town,
                       'type_code': tcode, 'type': types[tcode], 'fetched_at': now, 'message': ''}
                try:
                    for attempt in range(3):
                        page = c.request({**f1, **params})
                        count, rows = parse_rows(page)
                        if count is not None and count == len(rows):
                            break
                        if debug_saved < 5:
                            os.makedirs(debug_dir, exist_ok=True)
                            with open(os.path.join(debug_dir, f'fail_{city_code}_{town_code}_{tcode}_{attempt}.html'), 'w', encoding='utf-8') as fh:
                                fh.write(page)
                            debug_saved += 1
                        print(f'  {town} {types[tcode]}: 沒有結果區塊，重新連線後重試（{attempt + 1}）', flush=True)
                        time.sleep(15 * (attempt + 1))
                        f1, _ = open_city(city_code)
                    else:
                        raise RuntimeError('重新連線後仍找不到結果區塊' if count is None else f'筆數不符：網站 {count}，解析 {len(rows)}')
                    for r in rows:
                        r.update({'city_code': city_code, 'city': city, 'town_code': town_code, 'town': town,
                                  'type_code': tcode, 'type': types[tcode], 'fetched_at': now})
                    if rows:
                        append(out_path, OUT_COLS, rows)
                    log.update(status='ok' if rows else 'empty', records=len(rows))
                    total_rows += len(rows)
                    fails_in_row = 0
                    print(f'  {town} {types[tcode]}: {len(rows)} 季', flush=True)
                except Exception as e:  # noqa: BLE001
                    fails_in_row += 1
                    log.update(status='error', records=0, message=str(e)[:200])
                    print(f'  {town} {types[tcode]}: 失敗 {e}', flush=True)
                append(log_path, LOG_COLS, [log])
                if fails_in_row >= 10:
                    print('連續 10 次失敗，先停止。稍後重新執行會從中斷處繼續。', flush=True)
                    return 1
    print(f'完成，本次新增 {total_rows} 列', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
