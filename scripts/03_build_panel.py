"""合併房貸資料、淹水潛勢與淹水災點，建立分析用面板。

輸入：
- data/raw/jcic_town_type_flow.csv（scripts/fetch_jcic_town_type.py）
- data/raw/jcic_table05_town_flow.ods（聯徵「購置住宅貸款統計資訊」表五，鄉鎮市區別流量；若不存在會自動下載）
- data/processed/town_flood_risk.csv（scripts/01_build_flood_risk.py）
- data/processed/town_flood_points_year.csv（scripts/02_build_flood_events.py）

輸出：
- data/processed/panel_town_type_quarter.csv   鄉鎮 × 建物類別 × 季
- data/processed/panel_town_quarter.csv        鄉鎮 × 季（表五，所有建物類別合計）
- data/processed/town_crosswalk.csv            聯徵鄉鎮名稱與內政部鄉鎮代碼對照
"""
import os
import re
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RAW = os.path.join(ROOT, 'data', 'raw')
OUT = os.path.join(ROOT, 'data', 'processed')
LAST_PERIOD = '2026Q2'  # 樣本最後一季；之後網站新增的季別不納入，使重跑結果與報告一致
T05_URL = 'https://www.jcic.org.tw/main_ch/fileRename/fileRename.aspx?uid=217&kid=2&fid=551'

# Python 3.13 預設開啟 VERIFY_X509_STRICT，部分政府網站憑證缺少 Subject Key Identifier 會被拒；
# 只關閉嚴格格式檢查，仍驗證憑證鏈與主機名稱
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
# 聯徵把嘉義市、新竹市視為單一行政區；內政部界線分成數個區，合併成同一單位
MERGED_CITY = {'嘉義市': '10020', '新竹市': '10018'}
NUM = ['n', 'credit_balance_k', 'line_of_credit_k', 'appraisal_k', 'ltv_mean', 'ltv_median',
       'ltv_weighted', 'rate', 'floor_area_m2', 'appraisal_to_price']


def norm(s):
    return str(s).strip().replace('台', '臺')


def read_ods_first_table(path):
    T = '{urn:oasis:names:tc:opendocument:xmlns:table:1.0}'
    X = '{urn:oasis:names:tc:opendocument:xmlns:text:1.0}'
    root = ET.fromstring(zipfile.ZipFile(path).read('content.xml'))
    tb = next(root.iter(T + 'table'))
    rows = []
    for r in tb.iter(T + 'table-row'):
        vals = []
        for c in r:
            if c.tag not in (T + 'table-cell', T + 'covered-table-cell'):
                continue
            rep = int(c.get(T + 'number-columns-repeated', '1'))
            vals.extend([' '.join(''.join(p.itertext()).strip() for p in c.iter(X + 'p')).strip()] * min(rep, 50))
        while vals and vals[-1] == '':
            vals.pop()
        if vals:
            rows.append(vals)
    i = next(k for k, r in enumerate(rows) if r and r[0] == '期別')
    return pd.DataFrame([r[:len(rows[i])] for r in rows[i + 1:] if len(r) >= len(rows[i])], columns=rows[i])


def to_num(s):
    return pd.to_numeric(s.astype(str).str.replace(',', '').str.replace('%', '').str.strip(), errors='coerce')


def qindex(period):
    y, q = period.str[:4].astype(int), period.str[-1].astype(int)
    return (y - 2009) * 4 + (q - 1)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(OUT, exist_ok=True)

    # 1. 淹水潛勢：建立分析單位（嘉義市、新竹市合併）
    fr = pd.read_csv(os.path.join(OUT, 'town_flood_risk.csv'), dtype={'towncode': str})
    fr['county'] = fr['county'].map(norm)
    fr['town'] = fr['town'].map(norm)
    fr['unit'] = np.where(fr['county'].isin(MERGED_CITY), fr['county'].map(MERGED_CITY), fr['towncode'])
    fr['unit_town'] = np.where(fr['county'].isin(MERGED_CITY), fr['county'], fr['town'])
    km = [c for c in fr.columns if c.startswith('km2_')]
    hh = [c for c in fr.columns if c.startswith('hh_d')]  # 淹水範圍內推估戶數（01 產生）
    unit = fr.groupby(['unit', 'county', 'unit_town'], as_index=False)[['area_km2', 'hh_total'] + km + hh].sum()
    for c in km:
        unit['share' + c[3:]] = unit[c] / unit['area_km2']
    for c in hh:
        unit['hhshare' + c[2:]] = unit[c] / unit['hh_total']  # 戶數加權淹水潛勢
    unit = unit.rename(columns={'unit_town': 'town'})

    # 2. 淹水災點（鄉鎮 × 年）→ 分析單位 × 年
    pts = pd.read_csv(os.path.join(OUT, 'town_flood_points_year.csv'), dtype={'towncode': str})
    pts = pts.merge(fr[['towncode', 'unit']], on='towncode', how='left')
    pts = pts.groupby(['unit', 'year'], as_index=False)[['pts_reported', 'pts_sensor', 'pts_all']].sum()
    wide = pts.pivot(index='unit', columns='year', values='pts_reported').fillna(0)
    wide.columns = [f'pts_rep_{y}' for y in wide.columns]
    wide_s = pts.pivot(index='unit', columns='year', values='pts_sensor').fillna(0)
    wide_s.columns = [f'pts_sen_{y}' for y in wide_s.columns]
    unit = unit.merge(wide, left_on='unit', right_index=True, how='left').merge(wide_s, left_on='unit', right_index=True, how='left')
    unit[[c for c in unit.columns if c.startswith('pts_')]] = unit[[c for c in unit.columns if c.startswith('pts_')]].fillna(0)

    # 3. 鄉鎮 × 建物類別 × 季
    d = pd.read_csv(os.path.join(RAW, 'jcic_town_type_flow.csv'), encoding='utf-8-sig', dtype=str)
    d = d[d['period'] <= LAST_PERIOD]
    for c in NUM:
        d[c] = pd.to_numeric(d[c], errors='coerce')  # 「．．．」「－」→ 缺值
    d['county'] = d['city'].map(norm)
    d['town'] = d['town'].map(norm)
    keys = d[['county', 'town']].drop_duplicates().merge(unit[['unit', 'county', 'town']], on=['county', 'town'], how='left')
    miss = keys[keys['unit'].isna()]
    print(f'聯徵鄉鎮 {len(keys)} 個，對應不到內政部代碼 {len(miss)} 個：', miss[['county', 'town']].values.tolist())
    keys.to_csv(os.path.join(OUT, 'town_crosswalk.csv'), index=False, encoding='utf-8-sig')
    d = d.merge(keys, on=['county', 'town'], how='inner').dropna(subset=['unit'])
    d['t'] = qindex(d['period'])
    d['year'] = d['period'].str[:4].astype(int)
    d['masked'] = d['n'].isna().astype(int)
    d['ln_n'] = np.log(d['n'])
    d['ln_credit'] = np.log(d['line_of_credit_k'])
    d['ln_area'] = np.log(d['floor_area_m2'])
    d = d.merge(unit.drop(columns=['county', 'town']), on='unit', how='left')
    cols = ['unit', 'county', 'town', 'type_code', 'type', 'period', 't', 'year', 'masked'] + NUM + ['ln_n', 'ln_credit', 'ln_area'] + \
           [c for c in unit.columns if c.startswith(('share_', 'hhshare_', 'pts_', 'area_km2', 'hh_total'))]
    d[cols].to_csv(os.path.join(OUT, 'panel_town_type_quarter.csv'), index=False, encoding='utf-8-sig')
    print(f'鄉鎮 × 建物類別 × 季：{len(d)} 列（有數值 {int((1 - d.masked).sum())} 列）', flush=True)

    # 4. 表五：鄉鎮 × 季（所有建物類別合計）
    t05 = os.path.join(RAW, 'jcic_table05_town_flow.ods')
    if not os.path.exists(t05):
        req = urllib.request.Request(T05_URL, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=300, context=CTX) as r, open(t05, 'wb') as fh:
            fh.write(r.read())
    t = read_ods_first_table(t05)
    t.columns = ['period', 'county', 'town', 'n', 'credit_balance_k', 'line_of_credit_k', 'appraisal_k',
                 'ltv_mean', 'ltv_median', 'ltv_weighted', 'rate', 'floor_area_m2']
    t = t[t['period'] <= LAST_PERIOD]
    for c in t.columns[3:]:
        t[c] = to_num(t[c])
    t['county'] = t['county'].map(norm).replace({'桃園縣': '桃園市'})
    t['town'] = t['town'].map(norm)
    # 桃園升格前的舊名（○○市／鎮／鄉）改為現行的「○○區」
    is_ty = t['county'].eq('桃園市') & ~t['town'].str.endswith('區')
    t.loc[is_ty, 'town'] = t.loc[is_ty, 'town'].str[:-1] + '區'
    # 2015 年升格為縣轄市的舊名
    t['town'] = t['town'].replace({'員林鎮': '員林市', '頭份鎮': '頭份市'})
    # 嘉義市、新竹市各區合併為單一單位（以筆數加權平均）
    t['county_unit_town'] = np.where(t['county'].isin(MERGED_CITY), t['county'], t['town'])
    t = t.merge(unit[['unit', 'county', 'town']].rename(columns={'town': 'county_unit_town'}), on=['county', 'county_unit_town'], how='left')
    print(f'表五對應不到代碼的列：{t["unit"].isna().sum()}，鄉鎮：{sorted(set(map(tuple, t.loc[t.unit.isna(), ["county", "town"]].values.tolist())))[:10]}')
    t = t.dropna(subset=['unit'])
    w = t['n']
    agg = t.assign(**{c + '_w': t[c] * w for c in ['line_of_credit_k', 'ltv_weighted', 'rate', 'appraisal_k']}) \
        .groupby(['unit', 'period'], as_index=False).agg(n=('n', 'sum'), **{c + '_w': (c + '_w', 'sum') for c in ['line_of_credit_k', 'ltv_weighted', 'rate', 'appraisal_k']})
    for c in ['line_of_credit_k', 'ltv_weighted', 'rate', 'appraisal_k']:
        agg[c] = agg[c + '_w'] / agg['n']
    agg = agg.drop(columns=[c for c in agg.columns if c.endswith('_w')])
    agg['t'] = qindex(agg['period'])
    agg['year'] = agg['period'].str[:4].astype(int)
    agg['ln_n'] = np.log(agg['n'])
    agg['ln_credit'] = np.log(agg['line_of_credit_k'])
    agg = agg.merge(unit, on='unit', how='left')
    agg.to_csv(os.path.join(OUT, 'panel_town_quarter.csv'), index=False, encoding='utf-8-sig')
    print(f'鄉鎮 × 季（表五）：{len(agg)} 列，{agg.unit.nunique()} 個單位', flush=True)


if __name__ == '__main__':
    main()
