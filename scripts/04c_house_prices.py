"""以實價登錄估計淹水風險是否反映在房價（擔保品價值），作為理論模型中 δ 的市場證據。

必須在 04_estimate.py、fetch_plvr.py 之後執行；結果寫入 output/results_summary.json 的 prices 欄位。

資料：內政部實價登錄住宅買賣（fetch_plvr.py），2012Q3–2026Q3，單棟、住家用、排除非常規交易。
建物型態：透天厝、公寓（無電梯）、電梯大廈（華廈＋住宅大樓，對應聯徵的「電梯大廈」）。
被解釋變數：ln 單價（扣除車位，元／平方公尺）。

設計（與房貸分析平行）：
1. 事前資本化：ln p = θ_T·E_i·Landed + θ_A·E_i·Apt + 特徵 + 鄉鎮×季 FE + 縣市×房型×季 FE
   特徵：房型 × 屋齡級距、房型 × 樓層級距（固定效果），房型別 ln 面積斜率
2. 一樓設計：在有樓層的建物（公寓、電梯大廈）中，比較一樓與其他樓層，
   ln p = φ·E_i·1F + 1F × 所得、戶數 + 特徵 + 鄉鎮×房型×季 FE + 縣市×一樓×房型×季 FE
   一樓直接暴露於淹水，樓上不會；同一鄉鎮同一季同一房型內比較，排除地區需求的干擾
3. 洪災後價格：與模型 B' 相同的 2021／2023／2024／2025 年堆疊差異中之差異，
   被解釋變數為依特徵調整後的鄉鎮 × 房型 × 季平均 ln 單價（以交易筆數加權）

推論：鄉鎮群聚與縣市群聚；主要係數另做縣市層級野生群聚拔靴法。
輸出：output/tables/table14_house_prices.csv、output/figures/fig7_price_event_study.png
"""
import importlib.util
import json
import os
import sys
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf

warnings.filterwarnings('ignore')
plt.rcParams['font.family'] = ['Microsoft JhengHei', 'DejaVu Sans']  # 缺字（如 ≥）時改用 DejaVu Sans
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PROC = os.path.join(ROOT, 'data', 'processed')
TAB = os.path.join(ROOT, 'output', 'tables')
FIG = os.path.join(ROOT, 'output', 'figures')
CACHE = os.environ.get('PLVR_CACHE', os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'frontier-flood', 'plvr'))


def load_module(name, fn):
    s = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', fn))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


est = load_module('est', '04_estimate.py')
ext = load_module('ext', '04b_extensions.py')
MERGED_CITY = {'嘉義市': '10020', '新竹市': '10018'}
EXPO = {'hh': ('frhh_z', '戶數加權，≥0.5 m'), 'deep': ('frhh10_z', '戶數加權，≥1 m（深水）'), 'land': ('fr_z', '面積比例（原始指標）')}
OUT = {}
ROWS = []


def prep():
    d, _ = ext.prep()
    u = d.drop_duplicates('unit')[['unit', 'county', 'town', 'fr_z', 'frhh_z', 'frhh10_z', 'shallow_z', 'lninc_z', 'lnhh_z',
                                    'hh_total', 'hhshare_d05_500', 'hhshare_d10_500', 'share_d05_500'] +
                                   [c for c in d.columns if c.startswith('pts_rep_')]]
    p = pd.read_csv(os.path.join(CACHE, 'plvr_residential.csv.gz'), dtype={'type_code': str})
    p['type_code'] = p['type_code'].str.zfill(2).replace({'03': '02'})  # 華廈併入電梯大廈
    p['county'] = p['county'].str.replace('台', '臺')
    p['town'] = p['town'].str.replace('台', '臺').replace({'員林鎮': '員林市', '頭份鎮': '頭份市'})
    ty = p['county'].eq('桃園市') & ~p['town'].str.endswith('區')  # 桃園 2014 年升格前的舊名
    p.loc[ty, 'town'] = p.loc[ty, 'town'].str[:-1] + '區'
    p['town'] = np.where(p['county'].isin(MERGED_CITY), p['county'], p['town'])
    cw = pd.read_csv(os.path.join(PROC, 'town_crosswalk.csv'), dtype={'unit': str}).dropna(subset=['unit'])
    cw['town'] = np.where(cw['county'].isin(MERGED_CITY), cw['county'], cw['town'])
    p = p.merge(cw.drop_duplicates(['county', 'town'])[['county', 'town', 'unit']], on=['county', 'town'], how='left')
    OUT['n_raw'] = int(len(p))
    OUT['unmatched_share'] = float(p['unit'].isna().mean())
    p = p.dropna(subset=['unit']).merge(u.drop(columns=['county', 'town']), on='unit', how='inner')
    p = p[(p['year'] >= 2013) | ((p['year'] == 2012) & (p['quarter'] >= 3))]
    p['period'] = p['year'].astype(int).astype(str) + 'Q' + p['quarter'].astype(int).astype(str)
    p['t'] = (p['year'].astype(int) - 2009) * 4 + p['quarter'].astype(int) - 1
    p['lnp'] = np.log(p['unit_price'])
    p['lnarea'] = np.log(p['area_m2'])
    p['landed'] = (p['type_code'] == '05').astype(int)
    p['apt'] = (p['type_code'] == '01').astype(int)
    p['agebin'] = pd.cut(p['age'].clip(lower=0), [-1, 0, 5, 10, 20, 30, 40, 200], labels=False).fillna(-1).astype(int)
    p['flbin'] = np.select([p['landed'] == 1, p['floor'] == 1, p['floor'] <= 5, p['floor'] <= 10, p['floor'] > 10],
                           ['L', '1', '2-5', '6-10', '11+'], 'NA')
    p['g1'] = (p['floor'] == 1).astype(int)
    for m in ['landed', 'apt']:
        p[f'lnarea_{m}'] = p['lnarea'] * p[m]
    p['fe1'] = p['unit'] + '|' + p['period']
    p['fe2'] = p['county'] + '|' + p['type_code'] + '|' + p['period']
    p['fe3'] = p['type_code'] + '|' + p['agebin'].astype(str)
    p['fe4'] = p['type_code'] + '|' + p['flbin']
    # 排除單價極端值（各房型 × 縣市 × 年的第 1 與第 99 百分位之外）
    g = p.groupby(['type_code', 'county', 'year'])['lnp']
    p = p[(p['lnp'] >= g.transform(lambda s: s.quantile(0.01))) & (p['lnp'] <= g.transform(lambda s: s.quantile(0.99)))]
    OUT['n_used'] = int(len(p))
    OUT['n_units'] = int(p['unit'].nunique())
    OUT['n_by_type'] = p['type_code'].value_counts().to_dict()
    OUT['years'] = [int(p['year'].min()), int(p['year'].max())]
    return p, u


def add(block, lab, var, vl, c, extra=None):
    ROWS.append({'區塊': block, '設定': lab, '變數': vl, '係數（ln 單價）': round(c['b'], 5), '約當 %': round((np.exp(c['b']) - 1) * 100, 3),
                 '標準誤': round(c['se'], 5), 'p：鄉鎮群聚': round(c['p'], 4), 'p：縣市群聚': round(c.get('p_county', np.nan), 4),
                 'p：縣市野生群聚拔靴': round(c.get('p_wcb', np.nan), 4) if c.get('p_wcb') is not None else '', '觀察值': c['N'],
                 **(extra or {})})


def fit3(data, fml, var, fes, wcb_cols=None, weights=None):
    f = pf.feols(f'{fml} | {fes}', data=data, vcov={'CRV1': 'unit'}, weights=weights)
    c = est.coef(f, var)
    cc = est.coef(f.vcov({'CRV1': 'county'}), var)
    c.update({'p_county': cc['p'], 'lo_county': cc['lo'], 'hi_county': cc['hi']})
    if wcb_cols:
        ext.FE[:] = fes.split(' + ')
        yt, Xt, cl = ext.fwl(data, fml.split(' ~ ')[0], wcb_cols)
        c['p_wcb'] = ext.wcb_p(yt, Xt, cl, wcb_cols.index(var), B=4999)
        ext.FE[:] = ['fe1', 'fe2']
    return c


def capitalization(p):
    res = {}
    hed = ['lnarea', 'lnarea_landed', 'lnarea_apt']
    for ex, (z, zl) in EXPO.items():
        p['e_l'] = p[z] * p['landed']
        p['e_a'] = p[z] * p['apt']
        cols = ['e_l', 'e_a'] + hed
        fml = 'lnp ~ ' + ' + '.join(cols)
        for v, vl in [('e_l', '淹水潛勢 × 透天厝'), ('e_a', '淹水潛勢 × 公寓')]:
            c = fit3(p, fml, v, 'fe1 + fe2 + fe3 + fe4', wcb_cols=cols if ex != 'land' else None)
            res[f'{ex}|{v}'] = c
            add('1. 事前資本化（相對電梯大廈，每 1 SD）', zl, v, vl, c)
        print('  事前資本化：', zl, flush=True)
    # 深淺水競賽
    p['sh_l'], p['dp_l'] = p['shallow_z'] * p['landed'], p['frhh10_z'] * p['landed']
    p['sh_a'], p['dp_a'] = p['shallow_z'] * p['apt'], p['frhh10_z'] * p['apt']
    cols = ['sh_l', 'dp_l', 'sh_a', 'dp_a'] + hed
    for v, vl in [('sh_l', '淺水 × 透天厝'), ('dp_l', '深水 × 透天厝')]:
        c = fit3(p, 'lnp ~ ' + ' + '.join(cols), v, 'fe1 + fe2 + fe3 + fe4')
        res[f'race|{v}'] = c
        add('1. 事前資本化（相對電梯大廈，每 1 SD）', '深淺水同時放入', v, vl, c)
    # 鄉鎮間（同縣市同房型同季）：淹水潛勢的整體折價，控制所得與戶數
    p['ctp'] = p['county'] + '|' + p['type_code'] + '|' + p['period']
    for ex in ['hh', 'deep']:
        z, zl = EXPO[ex]
        c = fit3(p, f'lnp ~ {z} + lninc_z + lnhh_z + ' + ' + '.join(hed), z, 'ctp + fe3 + fe4')
        res[f'between|{ex}'] = c
        add('2. 鄉鎮間比較（同縣市同房型同季，控制所得、戶數）', zl, z, '淹水潛勢（所有房型）', c)
    OUT['capitalization'] = res


def ground_floor(p):
    s = p[(p['landed'] == 0) & p['floor'].notna() & (p['floor'] >= 1)].copy()
    s['fe1g'] = s['unit'] + '|' + s['type_code'] + '|' + s['period']
    s['fe2g'] = s['county'] + '|' + s['type_code'] + '|' + s['g1'].astype(str) + '|' + s['period']
    s['fl_fe'] = s['type_code'] + '|' + s['floor'].clip(upper=30).astype(int).astype(str)
    s['inc_g'] = s['lninc_z'] * s['g1']
    s['hh_g'] = s['lnhh_z'] * s['g1']
    res = {}
    for ex in ['hh', 'deep']:
        z, zl = EXPO[ex]
        s['e_g'] = s[z] * s['g1']
        cols = ['e_g', 'inc_g', 'hh_g', 'lnarea', 'lnarea_apt']
        c = fit3(s, 'lnp ~ ' + ' + '.join(cols), 'e_g', 'fe1g + fe2g + fe3 + fl_fe', wcb_cols=cols)
        res[ex] = c
        add('3. 一樓 vs 樓上（公寓、電梯大廈；同鄉鎮同房型同季）', zl, 'e_g', '淹水潛勢 × 一樓', c)
    s['sh_g'], s['dp_g'] = s['shallow_z'] * s['g1'], s['frhh10_z'] * s['g1']
    cols = ['sh_g', 'dp_g', 'inc_g', 'hh_g', 'lnarea', 'lnarea_apt']
    for v, vl in [('sh_g', '淺水 × 一樓'), ('dp_g', '深水 × 一樓')]:
        c = fit3(s, 'lnp ~ ' + ' + '.join(cols), v, 'fe1g + fe2g + fe3 + fl_fe')
        res[f'race|{v}'] = c
        add('3. 一樓 vs 樓上（公寓、電梯大廈；同鄉鎮同房型同季）', '深淺水同時放入', v, vl, c)
    OUT['ground_floor'] = res
    OUT['ground_floor_n'] = int(len(s))
    OUT['ground_floor_share_1f'] = float(s['g1'].mean())


def post_flood(p):
    # 依特徵調整：在各房型內以屋齡、樓層級距與面積迴歸（含縣市 × 季固定效果），取殘差平均到鄉鎮 × 房型 × 季
    p['cp'] = p['county'] + '|' + p['period']
    r = pf.feols('lnp ~ lnarea + lnarea_landed + lnarea_apt | fe3 + fe4 + cp', data=p, fixef_rm='none')
    p['adj'] = np.asarray(r.resid())  # 去除特徵與縣市 × 季水準後的殘差；縣市 × 季水準由疊加模型的固定效果吸收
    cells = p.groupby(['unit', 'county', 'type_code', 'period', 't'], as_index=False).agg(lnp_adj=('adj', 'mean'), n=('adj', 'size'))
    keep = ['unit', 'hh_total'] + [c for c in p.columns if c.startswith('pts_rep_')]
    cells = cells.merge(p.drop_duplicates('unit')[keep], on='unit', how='left')
    cells['landed'] = (cells['type_code'] == '05').astype(int)
    two = cells[cells['type_code'].isin(['02', '05'])]
    x = est.build_stacks(two)
    x['hlp'] = x['hit_s'] * x['landed'] * x['post_s']
    res = {}
    for lab, data in [('四次洪災疊加', x)] + [(f'{c} 年', x[x['stk'] == str(c)]) for c in est.COHORTS]:
        c = fit3(data, 'lnp_adj ~ hlp', 'hlp', 'ut_s + up_s + ctp_s', weights='n')
        nt = int(data[data.hit_s == 1].drop_duplicates(['stk', 'unit']).shape[0])
        res[lab] = {**c, 'n_treated': nt}
        add('4. 洪災後（受災 × 事件後 × 透天厝，相對電梯大廈）', lab, 'hlp', '受災 × 事件後 × 透天厝', c, {'受災鄉鎮數': nt})
    # 鄉鎮層級（所有房型）：受災 × 事件後
    allc = cells.assign(w=cells['lnp_adj'] * cells['n']).groupby(['unit', 'county', 'period', 't'], as_index=False)[['w', 'n']].sum()
    allc['lnp_adj'] = allc['w'] / allc['n']
    allc = allc.merge(cells.drop_duplicates('unit')[keep], on='unit', how='left')
    xq = est.build_stacks(allc)
    xq['hp'] = xq['hit_s'] * xq['post_s']
    for lab, data in [('四次洪災疊加', xq)] + [(f'{c} 年', xq[xq['stk'] == str(c)]) for c in est.COHORTS]:
        c = fit3(data, 'lnp_adj ~ hp', 'hp', 'u_s + cp_s', weights='n')
        nt = int(data[data.hit_s == 1].drop_duplicates(['stk', 'unit']).shape[0])
        res[f'town|{lab}'] = {**c, 'n_treated': nt}
        add('5. 洪災後（鄉鎮層級，所有房型：受災 × 事件後）', lab, 'hp', '受災 × 事件後', c, {'受災鄉鎮數': nt})
    # 事件研究圖
    x['rel_c'] = x['rel'].clip(lower=-5)
    x['hl'] = x['hit_s'] * x['landed']
    xq['rel_c'] = xq['rel'].clip(lower=-5)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    es = {}
    for ax, (lab, data, fml, fe) in zip(axes, [('透天厝相對電梯大廈（受災 − 對照）', x, 'lnp_adj ~ i(rel_c, hl, ref=-5)', 'ut_s + up_s + ctp_s'),
                                               ('鄉鎮層級，所有房型（受災 − 對照）', xq, 'lnp_adj ~ i(rel_c, hit_s, ref=-5)', 'u_s + cp_s')]):
        t = pf.feols(f'{fml} | {fe}', data=data, vcov={'CRV1': 'unit'}).tidy()
        ks = np.array([int(float(n.split('::')[1].split(':')[0])) for n in t.index])
        o = np.argsort(ks)
        b, lo, hi = [t[c].values[o] * 100 for c in ['Estimate', '2.5%', '97.5%']]
        ks = ks[o]
        es[lab] = {'k': ks.tolist(), 'b': b.tolist(), 'lo': lo.tolist(), 'hi': hi.tolist()}
        ax.axhline(0, color='grey', lw=0.8)
        ax.axvline(-0.5, color='#C0504D', ls='--', lw=0.8)
        ax.fill_between(ks, lo, hi, color='#2F5496', alpha=0.15)
        ax.plot(ks, b, 'o-', color='#2F5496', ms=3)
        ax.set_title(lab, fontsize=10)
        ax.set_xlabel('相對事件季的季數（基準：事件前 5–8 季）', fontsize=9)
        ax.set_ylabel('單價差異（%）', fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig7_price_event_study.png'), dpi=200)
    plt.close(fig)
    res['event'] = es
    OUT['post_flood'] = res


def implied_delta():
    """把每 1 SD 的資本化係數換算為「整戶位於淹水潛勢範圍」相對不在範圍內的價差（線性近似：係數 ÷ 戶數比例標準差）。"""
    sd = json.load(open(os.path.join(ROOT, 'output', 'results_summary.json'), encoding='utf-8'))['ext']['sd']
    out = {}
    for key, sdk in [('hh|e_l', 'hhshare_d05'), ('deep|e_l', 'hhshare_d10')]:
        c = OUT['capitalization'][key]
        out[key] = {'b_per_unit_share': c['b'] / sd[sdk], 'lo': c['lo_county'] / sd[sdk], 'hi': c['hi_county'] / sd[sdk]}
    g = OUT['ground_floor']
    for key, sdk in [('hh', 'hhshare_d05'), ('deep', 'hhshare_d10')]:
        out[f'1F|{key}'] = {'b_per_unit_share': g[key]['b'] / sd[sdk], 'lo': g[key]['lo_county'] / sd[sdk], 'hi': g[key]['hi_county'] / sd[sdk]}
    OUT['implied_delta'] = out


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p, _ = prep()
    print(f'實價登錄：{OUT["n_used"]:,} 筆，{OUT["n_units"]} 個鄉鎮，{OUT["years"]}；對應不到鄉鎮的比例 {OUT["unmatched_share"]:.4f}', flush=True)
    capitalization(p); print('事前資本化完成', flush=True)
    ground_floor(p); print('一樓設計完成', flush=True)
    post_flood(p); print('洪災後價格完成', flush=True)
    implied_delta()
    pd.DataFrame(ROWS).to_csv(os.path.join(TAB, 'table14_house_prices.csv'), index=False, encoding='utf-8-sig')
    sp = os.path.join(ROOT, 'output', 'results_summary.json')
    s = json.load(open(sp, encoding='utf-8'))
    s['prices'] = OUT
    json.dump(s, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    print(pd.DataFrame(ROWS).drop(columns=['標準誤']).to_string(index=False))


if __name__ == '__main__':
    main()
