"""堆疊事件研究的假事件安慰劑檢定：把 2021、2023、2024、2025 四次洪災的事件季都提前 8 季（兩年），
其餘設定與 04_estimate.py 的 model_b_stacked 完全相同。

做法：
- 事件 c 的假事件季 = 真實事件季 − 8；假事件窗為 [假事件季 − 8, 假事件季 + 7]，
  也就是真實事件前 16 季到前 1 季，完全不含真實洪災本身。
- 受災組與對照組沿用真實設計的定義（c 年通報災點 ≥10 ／ 0，且真實事件窗內沒有其他重大洪災），
  並另外排除「假事件窗內有其他年份重大洪災（≥10）」的鄉鎮，避免把真實洪災誤當成假事件的效果。
- 若受災鄉鎮在洪災前兩年就已經和對照鄉鎮走勢不同，假事件也會得到顯著係數；
  因此假事件係數不顯著，才支持真實事件的估計反映洪災本身。

必須在 04_estimate.py 之後執行；結果寫入 output/tables/table18_event_placebo.csv 與
output/results_summary.json 的 placebo 欄位。
"""
import importlib.util
import json
import os
import sys

import pandas as pd
import pyfixest as pf

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
spec = importlib.util.spec_from_file_location('est', os.path.join(ROOT, 'scripts', '04_estimate.py'))
est = importlib.util.module_from_spec(spec)
spec.loader.exec_module(est)
spec_x = importlib.util.spec_from_file_location('ext', os.path.join(ROOT, 'scripts', '04b_extensions.py'))
ext = importlib.util.module_from_spec(spec_x)
spec_x.loader.exec_module(ext)  # 借用 04b 的 FWL 與縣市層級野生群聚拔靴法

SHIFT = 8  # 提前 8 季（兩年）
FE = '| ut_s + up_s + ctp_s'
FE_COLS = ['ut_s', 'up_s', 'ctp_s']  # 皆巢狀於縣市內，可先以 FWL 消去再做縣市層級拔靴


def wcb(data, y, var='hlp'):
    dd = data.dropna(subset=[y])
    fl = ext.codes(dd, FE_COLS)
    yt = ext.dm(dd[y].values, fl)[:, 0]
    Xt = ext.dm(dd[[var]].values, fl)
    cl = pd.factorize(dd['county'])[0]
    return ext.wcb_p(yt, Xt, cl, 0)


def placebo_stacks(df, shift=SHIFT, cohorts=est.COHORTS):
    et = {y: (y - 2009) * 4 + 2 for y in est.PTS_YEARS}  # 真實事件季（第三季）
    u = df.drop_duplicates('unit').set_index('unit')
    out = []
    for c in cohorts:
        # 真實事件窗的乾淨條件（與 build_stacks 相同）
        lo, hi = et[c] - est.PRE_Q, min(et[c] + est.POST_Q, est.LAST_T)
        other = [y for y in est.PTS_YEARS if y != c and lo <= et[y] <= hi]
        # 假事件窗內的其他真實洪災也要排除
        fake = et[c] - shift
        plo, phi = fake - est.PRE_Q, fake + est.POST_Q
        other += [y for y in est.PTS_YEARS if y != c and plo <= et[y] <= phi and y not in other]
        clean = (u[[f'pts_rep_{y}' for y in other]] < est.HIT_K).all(axis=1) if other else pd.Series(True, index=u.index)
        tr = u.index[(u[f'pts_rep_{c}'] >= est.HIT_K) & clean]
        ct = u.index[(u[f'pts_rep_{c}'] == 0) & clean]
        s = df[df.unit.isin(tr.union(ct)) & (df.t >= plo) & (df.t <= phi)].copy()
        s['stk'] = str(c)
        s['hit_s'] = s.unit.isin(tr).astype(int)
        s['rel'] = s['t'] - fake
        s['post_s'] = (s['rel'] >= 0).astype(int)
        out.append(s)
    x = pd.concat(out, ignore_index=True)
    x['u_s'] = x['unit'] + '|' + x['stk']
    x['p_s'] = x['period'] + '|' + x['stk']
    x['up_s'] = x['unit'] + '|' + x['p_s']
    x['cp_s'] = x['county'] + '|' + x['p_s']
    x['ut_s'] = x['u_s'] + '|' + x['type_code']
    x['ctp_s'] = x['cp_s'] + '|' + x['type_code']
    return x


def main():
    d, _ = est.load()
    base = d[d.type_code.isin(['02', '05']) & (d.masked == 0)]
    x = placebo_stacks(base)
    x['hlp'] = x['hit_s'] * x['landed'] * x['post_s']
    rows, res = [], {}

    def add(lab, data, boot=False):
        nt, nc = est.n_ident(data)
        r = {}
        for y in est.OUTCOMES:
            c = est.coef(pf.feols(f'{y} ~ hlp {FE}', data=data, vcov={'CRV1': 'unit'}), 'hlp')
            c['p_county'] = est.coef(pf.feols(f'{y} ~ hlp {FE}', data=data, vcov={'CRV1': 'county'}), 'hlp')['p']
            if boot:
                c['p_wcb'] = wcb(data, y)
            r[y] = c
            rows.append({'設定': lab, '被解釋變數': est.OUTCOMES[y], '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                         'p 值（鄉鎮群聚）': round(c['p'], 4), 'p 值（縣市群聚）': round(c['p_county'], 4),
                         'p 值（縣市野生群聚拔靴）': round(c['p_wcb'], 4) if boot else '', '觀察值': c['N'],
                         '可識別受災鄉鎮': nt, '可識別對照鄉鎮': nc})
        return {'coef': r, 'n_treated': nt, 'n_control': nc}

    # 對照：真實事件的疊加估計（與 04 的 model_b_stacked 相同），同樣補上縣市層級野生群聚拔靴法
    xr = est.build_stacks(base)
    xr['hlp'] = xr['hit_s'] * xr['landed'] * xr['post_s']
    res['real_pooled'] = add('真實事件：四次洪災疊加', xr, boot=True)
    res['pooled'] = add('假事件（提前 8 季）：四次洪災疊加', x, boot=True)
    res['cohort'] = {str(c): add(f'假事件（提前 8 季）：{c} 年', x[x['stk'] == str(c)]) for c in est.COHORTS}
    res['shift_q'] = SHIFT
    pd.DataFrame(rows).to_csv(os.path.join(est.TAB, 'table18_event_placebo.csv'), index=False, encoding='utf-8-sig')
    sp = os.path.join(ROOT, 'output', 'results_summary.json')
    s = json.load(open(sp, encoding='utf-8'))
    s['placebo'] = res
    json.dump(s, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
