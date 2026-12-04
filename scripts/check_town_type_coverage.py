"""檢查 jcic_town_type_flow.csv 的完整性與可用樣本。

用法：py scripts/check_town_type_coverage.py
"""
import csv
import collections
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'raw')
rows = list(csv.DictReader(open(os.path.join(BASE, 'jcic_town_type_flow.csv'), encoding='utf-8-sig')))
log = list(csv.DictReader(open(os.path.join(BASE, 'jcic_fetch_log.csv'), encoding='utf-8-sig')))

status = collections.Counter(r['status'] for r in log)
print(f'查詢紀錄：{len(log)} 筆；狀態 {dict(status)}')
errs = [r for r in log if r['status'] == 'error']
latest = {}
for r in log:
    latest[(r['city_code'], r['town_code'], r['type_code'])] = r['status']
still_err = [k for k, v in latest.items() if v == 'error']
print(f'目前仍失敗的組合：{len(still_err)}（重新執行抓取程式會自動補抓）')

dups = collections.Counter((r['city_code'], r['town_code'], r['type_code'], r['period']) for r in rows)
print(f'資料列：{len(rows)}；重複列：{sum(v - 1 for v in dups.values() if v > 1)}')
# 網站對「有房貸但不到 10 筆」的季別會回傳「．．．」，該季沒有任何房貸則不出現
masked = [r for r in rows if not r['n'].isdigit()]
rows = [r for r in rows if r['n'].isdigit()]
print(f'其中遮蔽列（．．．，1–9 筆）：{len(masked)}；有揭露數值的列：{len(rows)}；最小樣本數：{min(int(r["n"]) for r in rows)}')
miss = collections.Counter(c for r in rows for c in ('ltv_weighted', 'rate', 'appraisal_to_price') if not r[c].replace('.', '').isdigit())
print(f'有揭露但個別欄位缺值（－）：{dict(miss)}')
periods = sorted({r['period'] for r in rows})
nP = len(periods)
print(f'期間：{periods[0]}–{periods[-1]}，共 {nP} 季')

towns_all = {(r['city_code'], r['town_code']) for r in log}
print(f'查詢過的鄉鎮：{len(towns_all)}')
by_type = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    by_type[r['type']][(r['city_code'], r['town_code'])] += 1
print('\n各建物類別：出現過的鄉鎮數／70 季都有的鄉鎮數／≥60 季的鄉鎮數／總列數')
for t, cnt in by_type.items():
    print(f'  {t}：{len(cnt)}／{sum(1 for v in cnt.values() if v == nP)}／{sum(1 for v in cnt.values() if v >= 60)}／{sum(cnt.values())}')

cell = collections.defaultdict(set)
for r in rows:
    cell[(r['city_code'], r['town_code'], r['period'])].add(r['type'])
both = [k for k, v in cell.items() if '透天厝' in v and '電梯大廈' in v]
town_both = collections.Counter((k[0], k[1]) for k in both)
print(f'\n同一鄉鎮同一季同時有透天厝與電梯大廈的資料格：{len(both)}')
print(f'  有這種資料格的鄉鎮：{len(town_both)}；≥60 季同時都有的鄉鎮：{sum(1 for v in town_both.values() if v >= 60)}；70 季都有：{sum(1 for v in town_both.values() if v == nP)}')
