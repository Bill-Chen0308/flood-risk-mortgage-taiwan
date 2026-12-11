"""把「近 5 年淹水災點資料」對應到鄉鎮市區，計算鄉鎮 × 年的淹水災點數。

資料來源：國家科學及技術委員會（國家災害防救科技中心彙整），近 5 年淹水災點資料
https://data.gov.tw/dataset/130016
欄位：year（年）、X_97／Y_97（TWD97 二度分帶，EPSG:3826）、source（通報來源）

說明：資料只有年份、沒有日期。通報來源分成兩類：
- reported：應變中心（EMIC）、水利署、新聞、輿情、公民回報等災情通報
- sensor：淹水感測器紀錄（都市路面感測器較多，會放大都市地區的次數）

輸出：data/processed/town_flood_points_year.csv
"""
import os
import ssl
import sys
import urllib.request

import geopandas as gpd
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
GIS = os.path.join(ROOT, 'data', 'raw', 'gis')
OUT = os.path.join(ROOT, 'data', 'processed')
URL = 'https://mas.nstc.gov.tw/OPENDATA/GetFile?format=csv&serialno=455&fileodr=1'
# 國科會開放資料網站只支援 TLS 1.0（ECDHE-RSA-AES256-SHA），Python 3.13 預設拒絕；降低安全等級才能連線，仍驗證憑證
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
CTX.set_ciphers('DEFAULT:@SECLEVEL=1')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    path = os.path.join(GIS, 'flood_points_5yr.csv')
    if not os.path.exists(path):
        req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=300, context=CTX) as r, open(path, 'wb') as fh:
            fh.write(r.read())
    pts = pd.read_csv(path, encoding='utf-8-sig')
    pts['group'] = (pts['source'] == '淹水感測').map({True: 'sensor', False: 'reported'})
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts['X_97'], pts['Y_97']), crs=3826)
    town = gpd.read_file('zip://' + os.path.join(GIS, 'town_boundary.zip') + '!TOWN_MOI_1140318.shp').to_crs(3826)
    j = gpd.sjoin(g, town[['TOWNCODE', 'COUNTYNAME', 'TOWNNAME', 'geometry']], how='left', predicate='within')
    miss = j['TOWNCODE'].isna().sum()
    print(f'災點 {len(pts)} 個；落在鄉鎮界線外（海上或座標錯誤）{miss} 個，予以排除', flush=True)
    j = j.dropna(subset=['TOWNCODE'])
    c = j.groupby(['TOWNCODE', 'year', 'group']).size().unstack(fill_value=0).reset_index()
    for col in ('reported', 'sensor'):
        if col not in c:
            c[col] = 0
    c = c.rename(columns={'TOWNCODE': 'towncode', 'reported': 'pts_reported', 'sensor': 'pts_sensor'})
    c['pts_all'] = c['pts_reported'] + c['pts_sensor']
    c.to_csv(os.path.join(OUT, 'town_flood_points_year.csv'), index=False, encoding='utf-8-sig')
    print('各年有通報災點的鄉鎮數：', c[c.pts_reported > 0].groupby('year').size().to_dict())
    print('各年通報災點數：', c.groupby('year')['pts_reported'].sum().to_dict())
    top = c[c.year == 2024].sort_values('pts_reported', ascending=False).head(10).merge(
        town[['TOWNCODE', 'COUNTYNAME', 'TOWNNAME']], left_on='towncode', right_on='TOWNCODE')
    print('2024 年通報災點最多的鄉鎮：')
    print(top[['COUNTYNAME', 'TOWNNAME', 'pts_reported', 'pts_sensor']].to_string(index=False))


if __name__ == '__main__':
    main()
