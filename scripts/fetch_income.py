"""下載財政部財政資訊中心「綜稅所得總額各縣市鄉鎮村里統計分析表」，整理成分析單位層級的所得。

來源：財政部財政資訊中心，綜合所得稅所得總額全國各縣市鄉鎮村里統計分析表（政府資料開放授權條款第 1 版）
  https://data.gov.tw/dataset/103066
  檔案：https://www.fia.gov.tw/WEB/fia/ias/ias{年}/{年}_165-9.csv（單位：千元）

使用 108 年度（2019，早於 2021 年以後的洪災事件，避免所得受洪災影響）各鄉鎮「合計」列的中位數與平均數；
112 年度（2023，最新）另存備用。新竹市、嘉義市在聯徵資料中不分區，以納稅單位加權平均各區的中位數（近似值）。

輸出：data/raw/income_village_{108,112}.csv、data/processed/town_income.csv
"""
import os
import ssl
import sys
import urllib.request

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RAW = os.path.join(ROOT, 'data', 'raw')
OUT = os.path.join(ROOT, 'data', 'processed')
URL = 'https://www.fia.gov.tw/WEB/fia/ias/ias{y}/{y}_165-9.csv'
YEARS = [108, 112]
MERGED_CITY = {'嘉義市': '10020', '新竹市': '10018'}
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT  # 只關閉嚴格格式檢查，仍驗證憑證鏈與主機名稱


def load(y):
    p = os.path.join(RAW, f'income_village_{y}.csv')
    if not os.path.exists(p):
        req = urllib.request.Request(URL.format(y=y), headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=300, context=CTX) as r, open(p, 'wb') as fh:
            fh.write(r.read())
    d = pd.read_csv(p, encoding='utf-8-sig', dtype=str)
    d.columns = ['area', 'village', 'units', 'total', 'mean', 'median', 'q1', 'q3', 'sd', 'cv']
    d = d[d['village'].str.strip() == '合計'].copy()
    d['area'] = d['area'].str.strip().str.replace('台', '臺')
    d['county'] = d['area'].str[:3]
    d['town'] = d['area'].str[3:]
    for c in ['units', 'total', 'mean', 'median', 'q1', 'q3']:
        d[c] = pd.to_numeric(d[c].str.replace(',', ''), errors='coerce')
    d['town'] = np.where(d['county'].isin(MERGED_CITY), d['county'], d['town'])
    g = d.groupby(['county', 'town']).apply(lambda x: pd.Series({
        f'inc_med_{y}': np.average(x['median'], weights=x['units']), f'inc_mean_{y}': x['total'].sum() / x['units'].sum(),
        f'tax_units_{y}': x['units'].sum()}), include_groups=False).reset_index()
    return g


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    g = None
    for y in YEARS:
        x = load(y)
        g = x if g is None else g.merge(x, on=['county', 'town'], how='outer')
    cw = pd.read_csv(os.path.join(OUT, 'town_crosswalk.csv'), dtype={'unit': str}).dropna(subset=['unit'])
    cw['town'] = np.where(cw['county'].isin(MERGED_CITY), cw['county'], cw['town'])
    cw = cw.drop_duplicates('unit')
    m = cw[['unit', 'county', 'town']].merge(g, on=['county', 'town'], how='left')
    print(f'聯徵分析單位 {len(m)} 個，對應不到所得的 {m["inc_med_108"].isna().sum()} 個：',
          m.loc[m['inc_med_108'].isna(), ['county', 'town']].values.tolist()[:20])
    m.to_csv(os.path.join(OUT, 'town_income.csv'), index=False, encoding='utf-8-sig')
    print(m[['inc_med_108', 'inc_mean_108', 'inc_med_112']].describe().round(1).to_string())


if __name__ == '__main__':
    main()
