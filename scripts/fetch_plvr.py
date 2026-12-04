"""下載內政部不動產交易實價查詢服務網的季資料，整理成住宅買賣明細。

來源：內政部地政司，不動產成交案件實際資訊資料供應系統（政府資料開放授權條款第 1 版）
  https://plvr.land.moi.gov.tw/DownloadOpenData
  季檔：https://plvr.land.moi.gov.tw/DownloadSeason?season=113S3&type=zip&fileName=lvr_landcsv.zip

原始壓縮檔每季約 20 MB，存放在 OneDrive 以外的快取資料夾（預設 %LOCALAPPDATA%/frontier-flood/plvr，
可用環境變數 PLVR_CACHE 指定），只把篩選後的住宅買賣明細寫入快取資料夾的 plvr_residential.csv.gz。

篩選條件（不動產買賣 a 檔）：
- 交易標的含建物（房地、房地＋車位、建物）
- 建物型態為透天厝、公寓（5 樓含以下無電梯）、華廈（10 層含以下有電梯）、住宅大樓（11 層含以上有電梯）
- 主要用途含「住」
- 排除備註含親友、員工、二親等、特殊關係、瑕疵、凶宅、毛胚、政府機關、法拍等非常規交易
- 單價（扣除車位）介於每坪 1 萬至 500 萬元
"""
import io
import os
import re
import ssl
import sys
import urllib.request
import zipfile

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CACHE = os.environ.get('PLVR_CACHE', os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'frontier-flood', 'plvr'))
URL = 'https://plvr.land.moi.gov.tw/DownloadSeason?season={s}&type=zip&fileName=lvr_landcsv.zip'
SEASONS = [f'{y}S{q}' for y in range(101, 116) for q in range(1, 5)]
# Python 3.13 預設開啟 VERIFY_X509_STRICT，內政部憑證缺少 Subject Key Identifier 會被拒；
# 只關閉這個嚴格檢查，仍驗證憑證鏈與主機名稱。
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
COUNTY = {'a': '臺北市', 'b': '臺中市', 'c': '基隆市', 'd': '臺南市', 'e': '高雄市', 'f': '新北市', 'g': '宜蘭縣',
          'h': '桃園市', 'i': '嘉義市', 'j': '新竹縣', 'k': '苗栗縣', 'm': '南投縣', 'n': '彰化縣', 'o': '新竹市',
          'p': '雲林縣', 'q': '嘉義縣', 't': '屏東縣', 'u': '花蓮縣', 'v': '臺東縣', 'x': '澎湖縣'}
TYPES = {'透天厝': '05', '公寓': '01', '華廈': '03', '住宅大樓': '02'}
BAD = '親友|員工|二親等|特殊關係|關係人|瑕疵|凶宅|毛胚|政府機關|法拍|拍賣|債權|地上權|預售|含增建|未登記|夾層|共有|持分'
NUMS = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
USE = ['鄉鎮市區', '交易標的', '交易年月日', '交易筆棟數', '移轉層次', '總樓層數', '建物型態', '主要用途', '建築完成年月',
       '建物移轉總面積平方公尺', '總價元', '車位移轉總面積平方公尺', '車位總價元', '備註', '編號']


def cn_num(s):
    """「二十三層」→ 23；「地下一層」→ -1；無法判斷時回傳 NaN。"""
    if not isinstance(s, str):
        return np.nan
    s = s.strip().replace('層', '')
    if s.isdigit():
        return int(s)
    neg = s.startswith('地下')
    s = s.replace('地下', '')
    if not s or any(ch not in NUMS and ch not in '十' for ch in s):
        return np.nan
    if '十' in s:
        a, _, b = s.partition('十')
        v = (NUMS.get(a, 1) if a else 1) * 10 + (NUMS.get(b, 0) if b else 0)
    else:
        v = NUMS[s]
    return -v if neg else v


def lowest_floor(s):
    """移轉層次可能是「一層，二層」或「全」：取最低的地上樓層；全棟或無法判斷為 NaN。"""
    if not isinstance(s, str):
        return np.nan
    v = [cn_num(p) for p in re.split('[，,、]', s) if '層' in p]
    v = [x for x in v if x == x and x > 0]
    return min(v) if v else np.nan


def roc_date(s):
    s = pd.to_numeric(s, errors='coerce')
    y = s // 10000 + 1911
    m = (s // 100) % 100
    return y, m


def parse(raw, county):
    try:
        txt = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        txt = raw.decode('cp950', errors='replace')  # 早期檔案為 Big5
    d = pd.read_csv(io.StringIO(txt), dtype=str)
    d.columns = [re.sub(r'[()（）\s]', '', c) for c in d.columns]  # 早期欄名「車位移轉總面積(平方公尺)」
    d = d[[c for c in d.columns if c in USE]]
    for c in USE:
        if c not in d.columns:
            d[c] = np.nan
    d = d[~d['鄉鎮市區'].fillna('').str.startswith('The villages')]  # 第二列英文欄名
    d = d[d['交易標的'].str.contains('建物', na=False) & d['建物型態'].fillna('').str.match('|'.join(TYPES))]
    d = d[d['主要用途'].str.contains('住', na=False) & ~d['備註'].fillna('').str.contains(BAD)]
    nb = d['交易筆棟數'].str.extract(r'建物(\d+)')[0].astype(float)
    d = d[nb == 1]
    y, m = roc_date(d['交易年月日'])
    by, _ = roc_date(d['建築完成年月'].str[:7].where(d['建築完成年月'].str.len() >= 7, d['建築完成年月'].str[:5] + '01'))
    num = lambda c: pd.to_numeric(d[c], errors='coerce')  # noqa: E731
    area = num('建物移轉總面積平方公尺') - num('車位移轉總面積平方公尺').fillna(0)
    price = num('總價元') - num('車位總價元').fillna(0)
    out = pd.DataFrame({
        'county': county, 'town': d['鄉鎮市區'].str.strip().str.replace('台', '臺'),
        'year': y, 'quarter': (m - 1) // 3 + 1,
        'type_code': d['建物型態'].map(lambda s: next(v for k, v in TYPES.items() if s.startswith(k))),
        'floor': d['移轉層次'].map(lowest_floor), 'n_floors': d['總樓層數'].map(cn_num),
        'age': y - by, 'area_m2': area, 'price': price, 'id': d['編號']})
    out['unit_price'] = out['price'] / out['area_m2']  # 元／平方公尺
    ping = out['unit_price'] * 3.30579
    ok = out['area_m2'].between(15, 1000) & ping.between(1e4, 5e6) & out['year'].between(2012, 2026) & out['quarter'].between(1, 4)
    return out[ok]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(CACHE, exist_ok=True)
    parts = []
    for s in SEASONS:
        zp = os.path.join(CACHE, f'{s}.zip')
        if not os.path.exists(zp):
            try:
                req = urllib.request.Request(URL.format(s=s), headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=600, context=CTX) as r:
                    b = r.read()
                if not b.startswith(b'PK'):
                    print(s, '尚未發布或下載失敗，略過', flush=True)
                    continue
                with open(zp, 'wb') as fh:
                    fh.write(b)
            except Exception as e:  # noqa: BLE001
                print(s, '下載失敗：', e, flush=True)
                continue
        z = zipfile.ZipFile(zp)
        n0 = 0
        for k, county in COUNTY.items():
            name = f'{k}_lvr_land_a.csv'
            if name in z.namelist():
                p = parse(z.read(name), county)
                p['season'] = s
                parts.append(p)
                n0 += len(p)
        print(s, f'{n0:,} 筆', flush=True)
    d = pd.concat(parts, ignore_index=True)
    n = len(d)
    d = d.drop_duplicates('id', keep='last')
    print(f'合計 {n:,} 筆，依編號去除重複後 {len(d):,} 筆', flush=True)
    d.to_csv(os.path.join(CACHE, 'plvr_residential.csv.gz'), index=False, encoding='utf-8')
    print('輸出', os.path.join(CACHE, 'plvr_residential.csv.gz'))


if __name__ == '__main__':
    main()
