"""建立鄉鎮市區層級的淹水潛勢指標。

資料來源（皆為政府開放資料，政府資料開放授權條款第 1 版）：
- 經濟部水利署，第三代淹水潛勢圖（全臺合併檔，定量降雨 24 小時 350／500／650 mm）
  https://gic.wra.gov.tw/gis/gic/API/Google/DownLoad.aspx?fname=flood_500mm_24hr&filetype=SHP
- 內政部國土測繪中心，鄉鎮市區界線（TWD97 經緯度）
  https://data.gov.tw/dataset/7441
- 內政部國土測繪中心，村里界圖（TWD97 經緯度）
  https://data.gov.tw/dataset/7438
- 內政部戶政司，村里戶數、單一年齡人口（新增區域代碼），115 年 10 月
  https://data.gov.tw/dataset/77132

淹水深度分級（Class）：1＝0.3–0.5 m、2＝0.5–1 m、3＝1–2 m、4＝2–3 m、5＝>3 m。
（使用 Class 欄位，不用 flood_dept 文字欄位，因為合併檔中金門、連江的文字標籤有誤。）

兩種淹水潛勢指標：
- share_dXX_S：淹水面積 ÷ 鄉鎮總面積（原始指標；分母含山地與農地，大面積鄉鎮會被稀釋）
- hhshare_dXX_S：戶數加權指標＝Σ_村里 戶數 × 村里淹水面積比例 ÷ 鄉鎮總戶數，
  即「住在淹水潛勢範圍內的戶數比例」（假設村里內住戶均勻分布）
  另輸出 hh_dXX_S（淹水範圍內的推估戶數）與 hh_total（鄉鎮總戶數），供合併分析單位時加總。

輸出：data/processed/town_flood_risk.csv、data/processed/village_flood_risk.csv
"""
import os
import ssl
import sys
import urllib.request
import zipfile

import geopandas as gpd
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RAW = os.path.join(ROOT, 'data', 'raw')
GIS = os.path.join(RAW, 'gis')
OUT = os.path.join(ROOT, 'data', 'processed')
SCENARIOS = [350, 500, 650]
TOWN_URL = ('https://www.tgos.tw/tgos/VirtualDir/Product/3fe61d4a-ca23-4f45-8aca-4a536f40f290/'
            '%E9%84%89(%E9%8E%AE%E3%80%81%E5%B8%82%E3%80%81%E5%8D%80)%E7%95%8C%E7%B7%9A1140318.zip')
FLOOD_URL = 'https://gic.wra.gov.tw/gis/gic/API/Google/DownLoad.aspx?fname=flood_{s}mm_24hr&filetype=SHP'
VILL_URL = ('https://www.tgos.tw/tgos/VirtualDir/Product/a04697c8-64db-450a-a105-3eb471c45abd/'
            '%E6%9D%91%E9%87%8C%E7%95%8C_TWD97%E7%B6%93%E7%B7%AF%E5%BA%A6.zip')
HH_FILE = 'village_households_11510.csv'
HH_URL = ('https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/2C7688CB-B505-4D00-B11C-66C4D31B024F/'
          'resource/DB9911DB-8C0A-40AB-8BD1-78A184EDD6FB/download')
# Python 3.13 預設開啟 VERIFY_X509_STRICT，部分政府網站憑證缺少 Subject Key Identifier 會被拒；
# 只關閉嚴格格式檢查，仍驗證憑證鏈與主機名稱
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
DEPTH = {'d03': [1, 2, 3, 4, 5], 'd05': [2, 3, 4, 5], 'd10': [3, 4, 5]}


def fetch(url, path):
    if not os.path.exists(path):
        print('下載', os.path.basename(path), flush=True)
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=600, context=CTX) as r, open(path, 'wb') as fh:
            fh.write(r.read())


def by_class(f, key):
    """切割後的淹水圖層 → 各區域在三種深度門檻下的淹水面積（km²）。"""
    f = f.copy()
    f['a'] = f.geometry.area / 1e6
    g = f.groupby([key, 'Class'])['a'].sum().unstack(fill_value=0)
    for k in range(1, 6):
        if k not in g.columns:
            g[k] = 0.0
    return pd.DataFrame({k: g[v].sum(axis=1) for k, v in DEPTH.items()})


def load_villages():
    """村里界 + 戶數。村里界版本會每年更新，shp 檔名由壓縮檔內容判斷。"""
    zp = os.path.join(GIS, 'village_boundary.zip')
    shp = next(n for n in zipfile.ZipFile(zp).namelist() if n.upper().startswith('VILLAGE_NLSC') and n.lower().endswith('.shp'))
    v = gpd.read_file(f'zip://{zp}!{shp}').to_crs(3826)
    v = v[v['VILLCODE'].astype(str).str.fullmatch(r'\d{11}')]
    v = v.dissolve(by='VILLCODE', as_index=False, aggfunc='first')
    v['v_area_km2'] = v.geometry.area / 1e6
    hh = pd.read_csv(os.path.join(RAW, HH_FILE), encoding='utf-8-sig', usecols=['區域別代碼', '戶數'], dtype=str)
    hh = hh.rename(columns={'區域別代碼': 'VILLCODE', '戶數': 'hh'})
    hh['hh'] = pd.to_numeric(hh['hh'].str.replace(',', ''), errors='coerce')
    v = v.merge(hh, on='VILLCODE', how='left')
    n_hh = hh['hh'].sum()
    print(f'村里界 {len(v)} 個（{shp}）；戶數資料 {len(hh)} 個村里、{n_hh:,.0f} 戶；'
          f'對應到村里界的戶數 {v["hh"].sum() / n_hh:.2%}，無戶數的村里 {v["hh"].isna().sum()} 個', flush=True)
    v['hh'] = v['hh'].fillna(0.0)
    return v[['VILLCODE', 'COUNTYNAME', 'TOWNNAME', 'VILLNAME', 'v_area_km2', 'hh', 'geometry']]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(GIS, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    fetch(TOWN_URL, os.path.join(GIS, 'town_boundary.zip'))
    fetch(VILL_URL, os.path.join(GIS, 'village_boundary.zip'))
    fetch(HH_URL, os.path.join(RAW, HH_FILE))
    for s in SCENARIOS:
        fetch(FLOOD_URL.format(s=s), os.path.join(GIS, f'flood_{s}mm_24hr.zip'))

    town = gpd.read_file('zip://' + os.path.join(GIS, 'town_boundary.zip') + '!TOWN_MOI_1140318.shp').to_crs(3826)
    town['area_km2'] = town.geometry.area / 1e6
    df = town[['TOWNCODE', 'COUNTYNAME', 'TOWNNAME', 'area_km2']].rename(
        columns={'TOWNCODE': 'towncode', 'COUNTYNAME': 'county', 'TOWNNAME': 'town'})

    vill = load_villages()
    # 村里歸屬的鄉鎮：以村里代表點落在哪個鄉鎮界線內判斷（不依賴代碼格式）
    pt = vill[['VILLCODE', 'geometry']].copy()
    pt['geometry'] = pt.geometry.representative_point()
    pt = gpd.sjoin(pt, town[['TOWNCODE', 'geometry']], how='left', predicate='within')
    vill = vill.merge(pt[['VILLCODE', 'TOWNCODE']].drop_duplicates('VILLCODE'), on='VILLCODE', how='left')
    vout = vill.drop(columns='geometry').rename(columns={'TOWNCODE': 'towncode'})

    for s in SCENARIOS:
        f = gpd.read_file('zip://' + os.path.join(GIS, f'flood_{s}mm_24hr.zip') + f'!Flood_{s}mm_24HR/Flood_{s}mm_24HR.shp').to_crs(3826)
        f = f[['Class', 'geometry']]
        # (a) 原始指標：以鄉鎮界線切割，避免圖層超出鄉鎮範圍
        ft = gpd.overlay(f, town[['TOWNCODE', 'geometry']], how='intersection', keep_geom_type=True)
        g = by_class(ft, 'TOWNCODE')
        res = pd.DataFrame({'towncode': g.index, **{f'km2_{k}_{s}': g[k].values for k in DEPTH}})
        df = df.merge(res, on='towncode', how='left')
        # (b) 村里層級淹水面積比例
        fv = gpd.overlay(f, vill[['VILLCODE', 'geometry']], how='intersection', keep_geom_type=True)
        gv = by_class(fv, 'VILLCODE')
        gv.columns = [f'vkm2_{k}_{s}' for k in DEPTH]
        vout = vout.merge(gv, left_on='VILLCODE', right_index=True, how='left')
        print(f'{s}mm：有淹水潛勢的鄉鎮 {len(res)} 個、村里 {len(gv)} 個', flush=True)

    vk = [c for c in vout.columns if c.startswith('vkm2_')]
    vout[vk] = vout[vk].fillna(0.0)
    for c in vk:
        vout['vshare' + c[4:]] = (vout[c] / vout['v_area_km2']).clip(upper=1.0)
        vout['hh' + c[4:]] = vout['hh'] * vout['vshare' + c[4:]]
    vout.to_csv(os.path.join(OUT, 'village_flood_risk.csv'), index=False, encoding='utf-8-sig')
    print(f'輸出 {len(vout)} 個村里 → data/processed/village_flood_risk.csv；未對應到鄉鎮的村里 {vout.towncode.isna().sum()} 個')

    hhc = [c for c in vout.columns if c.startswith('hh_')]
    th = vout.groupby('towncode')[['hh'] + hhc].sum().rename(columns={'hh': 'hh_total'})
    df = df.merge(th, left_on='towncode', right_index=True, how='left')

    km = [c for c in df.columns if c.startswith('km2_')]
    df[km + ['hh_total'] + hhc] = df[km + ['hh_total'] + hhc].fillna(0.0)
    for c in km:
        df['share' + c[3:]] = df[c] / df['area_km2']
    for c in hhc:
        df['hhshare' + c[2:]] = df[c] / df['hh_total'].where(df['hh_total'] > 0)
    df.to_csv(os.path.join(OUT, 'town_flood_risk.csv'), index=False, encoding='utf-8-sig')
    print('輸出', len(df), '個鄉鎮 → data/processed/town_flood_risk.csv')
    print(df[[c for c in df.columns if c.startswith(('share_d05', 'hhshare_d05'))]].describe().round(4).to_string())
    print('兩種指標的相關（500mm、≥0.5m）：Pearson', round(df['share_d05_500'].corr(df['hhshare_d05_500']), 3),
          '，Spearman', round(df['share_d05_500'].corr(df['hhshare_d05_500'], method='spearman'), 3))


if __name__ == '__main__':
    main()
