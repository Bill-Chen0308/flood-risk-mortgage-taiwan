"""估計研究設計中的實證模型，輸出表格、圖形與結果摘要。

輸入：data/processed/panel_town_type_quarter.csv、panel_town_quarter.csv
輸出：output/tables/*.csv、output/figures/*.png、output/results_summary.json

模型對應研究設計：
- 模型 A（H1 事前定價）：y = θ·FloodRisk_i·Landed_b + 鄉鎮×季 FE + 縣市×房型×季 FE
- 模型 B（H2/H4 洪災衝擊，三重差分）：y = β·Hit_i·Post_t·Landed_b + 鄉鎮×房型 FE + 鄉鎮×季 FE + 縣市×房型×季 FE
- 模型 C（H3 重新定價）：在模型 B 中加入「未受災高潛勢鄉鎮 × Post × Landed」
- 模型 D（H5 韌性）：鄉鎮層級（表五）事件研究，y = Σ β_k·Hit_i·1{t−2024Q3=k} + 鄉鎮 FE + 縣市×季 FE
- 模型 B'（多事件疊加）：2021、2023、2024、2025 年四次洪災各自建立事件窗（事件前 8 季至後 7 季），
  以「堆疊差異中之差異」（stacked DiD）合併估計，固定效果皆與事件堆疊交乘；輸出 table10、fig5
- 延伸：簡易氣候壓力測試
洪災事件：2024 年（凱米、康芮颱風等），通報淹水災點 ≥10 個的鄉鎮為受災組，0 個為對照組，事件季別設為 2024Q3。
災點資料只有年份，多事件版本一律把事件季別設為颱風集中的第三季，並以 2024Q4 做穩健性。
"""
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
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PROC = os.path.join(ROOT, 'data', 'processed')
TAB = os.path.join(ROOT, 'output', 'tables')
FIG = os.path.join(ROOT, 'output', 'figures')
plt.rcParams['font.sans-serif'] = ['Microsoft JhengHei', 'Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['font.size'] = 10

EVENT_T = (2024 - 2009) * 4 + 2   # 2024Q3
FAKE_T = (2022 - 2009) * 4 + 2    # 2022Q3（安慰劑）
START_T = (2019 - 2009) * 4       # 2019Q1
HIT_K = 10
LAST_T = (2026 - 2009) * 4 + 1    # 2026Q2（資料最後一季）
PTS_YEARS = [2021, 2022, 2023, 2024, 2025]
COHORTS = [2021, 2023, 2024, 2025]  # 2022 年受災鄉鎮集中於臺北市，幾乎沒有透天厝資料，不列為事件
PRE_Q, POST_Q = 8, 7              # 疊加事件窗：事件前 8 季至事件後 7 季
OUTCOMES = {'ltv_weighted': '核貸成數（%）', 'appraisal_to_price': '鑑估成數（%）', 'rate': '利率（%）',
            'ln_n': 'ln 新增筆數', 'ln_credit': 'ln 平均授信額度'}
SUMMARY = {}


def coef(fit, name):
    t = fit.tidy()
    r = t.loc[name]
    return {'b': float(r['Estimate']), 'se': float(r['Std. Error']), 'p': float(r['Pr(>|t|)']),
            'lo': float(r['2.5%']), 'hi': float(r['97.5%']), 'N': int(fit._N)}


def stars(p):
    return '***' if p < 0.01 else '**' if p < 0.05 else '*' if p < 0.1 else ''


def fmt_table(rows, path):
    pd.DataFrame(rows).to_csv(path, index=False, encoding='utf-8-sig')


def load():
    d = pd.read_csv(os.path.join(PROC, 'panel_town_type_quarter.csv'), dtype={'unit': str, 'type_code': str})
    d['type_code'] = d['type_code'].str.zfill(2)
    u = d.drop_duplicates('unit')
    mu, sd = u['share_d05_500'].mean(), u['share_d05_500'].std()
    d['fr_z'] = (d['share_d05_500'] - mu) / sd
    d['fr650_z'] = (d['share_d05_650'] - mu) / sd
    d['fr350_z'] = (d['share_d05_350'] - u['share_d05_350'].mean()) / u['share_d05_350'].std()
    d['fr03_z'] = (d['share_d03_500'] - u['share_d03_500'].mean()) / u['share_d03_500'].std()
    p75 = u['share_d05_500'].quantile(0.75)
    d['highrisk'] = (d['share_d05_500'] >= p75).astype(int)
    d['landed'] = (d['type_code'] == '05').astype(int)
    d['apt'] = (d['type_code'] == '01').astype(int)
    d['hit'] = (d['pts_rep_2024'] >= HIT_K).astype(int)
    d['ctrl'] = (d['pts_rep_2024'] == 0).astype(int)
    d['post'] = (d['t'] >= EVENT_T).astype(int)
    d['period_s'] = d['period']
    SUMMARY['flood_sd_share_d05_500'] = float(sd)
    SUMMARY['flood_p75_share_d05_500'] = float(p75)
    # 戶數加權淹水潛勢（01 產生）：住在淹水潛勢範圍內的戶數比例，各自以分析單位間的平均與標準差標準化
    for src, z in [('hhshare_d05_500', 'frhh_z'), ('hhshare_d05_650', 'frhh650_z'),
                   ('hhshare_d05_350', 'frhh350_z'), ('hhshare_d03_500', 'frhh03_z'), ('hhshare_d10_500', 'frhh10_z')]:
        d[z] = (d[src] - u[src].mean()) / u[src].std()
    hp75 = u['hhshare_d05_500'].quantile(0.75)
    d['highrisk_hh'] = (d['hhshare_d05_500'] >= hp75).astype(int)
    SUMMARY['flood_sd_hhshare_d05_500'] = float(u['hhshare_d05_500'].std())
    SUMMARY['flood_mean_hhshare_d05_500'] = float(u['hhshare_d05_500'].mean())
    SUMMARY['flood_p75_hhshare_d05_500'] = float(hp75)
    SUMMARY['flood_corr_share_hhshare'] = {
        'pearson': float(u['share_d05_500'].corr(u['hhshare_d05_500'])),
        'spearman': float(u['share_d05_500'].corr(u['hhshare_d05_500'], method='spearman')),
        'highrisk_overlap': int(((u['share_d05_500'] >= p75) & (u['hhshare_d05_500'] >= hp75)).sum()),
        'highrisk_n': int((u['share_d05_500'] >= p75).sum()), 'highrisk_hh_n': int((u['hhshare_d05_500'] >= hp75).sum())}
    q = pd.read_csv(os.path.join(PROC, 'panel_town_quarter.csv'), dtype={'unit': str})
    q['hit'] = (q['pts_rep_2024'] >= HIT_K).astype(int)
    q['ctrl'] = (q['pts_rep_2024'] == 0).astype(int)
    q['post'] = (q['t'] >= EVENT_T).astype(int)
    return d, q


def descriptives(d):
    x = d[(d.masked == 0) & d.type_code.isin(['02', '05'])]
    rows = []
    for (hr, ty), g in x.groupby(['highrisk', 'type']):
        rows.append({'淹水潛勢': '高（前 25%）' if hr else '其他', '建物類別': ty, '資料格數': len(g), '鄉鎮數': g.unit.nunique(),
                     **{lab: round(g[v].mean(), 3) for v, lab in OUTCOMES.items()}, '平均筆數': round(g['n'].mean(), 1)})
    fmt_table(rows, os.path.join(TAB, 'table1_descriptives.csv'))
    u = d.drop_duplicates('unit')
    SUMMARY['n_units_panel'] = int(d.unit.nunique())
    SUMMARY['n_cells_landed_elev'] = int(len(x))
    SUMMARY['n_units_hit2024'] = int(u.hit.sum())
    SUMMARY['n_units_ctrl2024'] = int(u.ctrl.sum())
    return rows


def model_a(d):
    """H1：事前定價（2009Q1–2026Q2 全期間）。"""
    x = d[(d.masked == 0) & d.type_code.isin(['02', '05'])].copy()
    x['fr_l'] = x['fr_z'] * x['landed']
    x['hr_l'] = x['highrisk'] * x['landed']
    x['fr650_l'] = x['fr650_z'] * x['landed']
    x['fr350_l'] = x['fr350_z'] * x['landed']
    x['fr03_l'] = x['fr03_z'] * x['landed']
    rows, res = [], {}
    for y in OUTCOMES:
        f = pf.feols(f'{y} ~ fr_l | unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'unit'})
        c = coef(f, 'fr_l')
        res[y] = c
        rows.append({'被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4), '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4),
                     '顯著性': stars(c['p']), '觀察值': c['N']})
    fmt_table(rows, os.path.join(TAB, 'table2_exante_pricing.csv'))
    SUMMARY['model_a'] = res
    # 穩健性：不同淹水定義、加權、控制面積、2009–2018 與 2019–2026 分期
    rob = []
    specs = [('主要設定（500mm，≥0.5m，標準化）', 'fr_l', x, None, ''),
             ('高潛勢虛擬變數（前 25%）', 'hr_l', x, None, ''),
             ('650mm 情境', 'fr650_l', x, None, ''),
             ('350mm 情境', 'fr350_l', x, None, ''),
             ('淹水深度 ≥0.3m', 'fr03_l', x, None, ''),
             ('以筆數加權', 'fr_l', x, 'n', ''),
             ('控制 ln 建物面積 × 房型', 'fr_l', x, None, ' + ln_area:landed'),
             ('2009–2018', 'fr_l', x[x.year <= 2018], None, ''),
             ('2019–2026', 'fr_l', x[x.year >= 2019], None, ''),
             ('排除台中市西區、南區', 'fr_l', x[~((x.county == '臺中市') & x.town.isin(['西區', '南區']))], None, '')]
    for lab, var, data, w, extra in specs:
        for y in ['ltv_weighted', 'appraisal_to_price', 'rate']:
            f = pf.feols(f'{y} ~ {var}{extra} | unit:period_s + county:type_code:period_s', data=data, vcov={'CRV1': 'unit'}, weights=w)
            c = coef(f, var)
            rob.append({'設定': lab, '被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                        'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '觀察值': c['N']})
    fmt_table(rob, os.path.join(TAB, 'table5_robustness_exante.csv'))
    SUMMARY['model_a_robust'] = rob
    # 以縣市為群聚單位（22 群）的標準誤
    cty = {}
    for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']:
        f = pf.feols(f'{y} ~ fr_l | unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'county'})
        cty[y] = coef(f, 'fr_l')
    SUMMARY['model_a_county_cluster'] = cty
    model_a_hh(x)
    return rows


def model_a_hh(x):
    """H1 改用戶數加權淹水潛勢：比較兩種指標，並做與原始指標相同的穩健性檢定。輸出 table9。"""
    fe = '| unit:period_s + county:type_code:period_s'
    for z in ['frhh_z', 'frhh650_z', 'frhh350_z', 'frhh03_z', 'frhh10_z', 'highrisk_hh']:
        x[z.replace('_z', '') + '_l'] = x[z] * x['landed']
    rows, res = [], {}
    # 1. 兩種指標並列（五個被解釋變數，鄉鎮與縣市群聚標準誤）
    for var, lab in [('fr_l', '原始：淹水面積 ÷ 鄉鎮面積'), ('frhh_l', '戶數加權：淹水範圍內戶數 ÷ 鄉鎮戶數')]:
        for y in OUTCOMES:
            c = coef(pf.feols(f'{y} ~ {var} {fe}', data=x, vcov={'CRV1': 'unit'}), var)
            cc = coef(pf.feols(f'{y} ~ {var} {fe}', data=x, vcov={'CRV1': 'county'}), var)
            if var == 'frhh_l':
                res[y] = {**c, 'p_county': cc['p'], 'se_county': cc['se']}
            rows.append({'區塊': '1. 指標比較（500mm，≥0.5m，標準化）', '設定': lab, '被解釋變數': OUTCOMES[y],
                         '係數': round(c['b'], 4), '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4), '顯著性': stars(c['p']),
                         '縣市群聚 p 值': round(cc['p'], 4), '觀察值': c['N']})
    SUMMARY['model_a_hh'] = res
    # 2. 同時放入兩種指標（哪一個才是銀行看的風險）
    race = {}
    for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']:
        f = pf.feols(f'{y} ~ fr_l + frhh_l {fe}', data=x, vcov={'CRV1': 'unit'})
        race[y] = {'area': coef(f, 'fr_l'), 'hh': coef(f, 'frhh_l')}
        for k, lab in [('area', '原始指標'), ('hh', '戶數加權指標')]:
            c = race[y][k]
            rows.append({'區塊': '2. 兩種指標同時放入', '設定': lab, '被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4),
                         '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '縣市群聚 p 值': '', '觀察值': c['N']})
    SUMMARY['model_a_hh_horserace'] = race
    # 3. 戶數加權指標的穩健性（與 table5 相同的設定）
    rob = {}
    specs = [('高潛勢虛擬變數（前 25%）', 'highrisk_hh_l', x, None, ''),
             ('650mm 情境', 'frhh650_l', x, None, ''),
             ('350mm 情境', 'frhh350_l', x, None, ''),
             ('淹水深度 ≥0.3m', 'frhh03_l', x, None, ''),
             ('淹水深度 ≥1.0m', 'frhh10_l', x, None, ''),
             ('以筆數加權', 'frhh_l', x, 'n', ''),
             ('控制 ln 建物面積 × 房型', 'frhh_l', x, None, ' + ln_area:landed'),
             ('2009–2018', 'frhh_l', x[x.year <= 2018], None, ''),
             ('2019–2026', 'frhh_l', x[x.year >= 2019], None, ''),
             ('排除台中市西區、南區', 'frhh_l', x[~((x.county == '臺中市') & x.town.isin(['西區', '南區']))], None, '')]
    for lab, var, data, w, extra in specs:
        rob[lab] = {}
        for y in ['ltv_weighted', 'appraisal_to_price', 'rate']:
            c = coef(pf.feols(f'{y} ~ {var}{extra} {fe}', data=data, vcov={'CRV1': 'unit'}, weights=w), var)
            rob[lab][y] = c
            rows.append({'區塊': '3. 戶數加權指標的穩健性', '設定': lab, '被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4),
                         '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '縣市群聚 p 值': '', '觀察值': c['N']})
    SUMMARY['model_a_hh_robust'] = rob
    fmt_table(rows, os.path.join(TAB, 'table9_exposure_measure.csv'))


def event_sample(d, types=('02', '05')):
    x = d[(d.masked == 0) & d.type_code.isin(types) & (d.t >= START_T) & ((d.hit == 1) | (d.ctrl == 1))].copy()
    x['hlp'] = x['hit'] * x['landed'] * x['post']
    return x


def model_b(d):
    """H2：2024 洪災的三重差分。"""
    x = event_sample(d)
    rows, res = [], {}
    for y in OUTCOMES:
        f = pf.feols(f'{y} ~ hlp | unit:type_code + unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'unit'})
        c = coef(f, 'hlp')
        res[y] = c
        rows.append({'被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4), '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4),
                     '顯著性': stars(c['p']), '觀察值': c['N']})
    SUMMARY['model_b'] = res
    SUMMARY['model_b_units'] = {'hit': int(x[x.hit == 1].unit.nunique()), 'ctrl': int(x[x.ctrl == 1].unit.nunique())}
    # 安慰劑：假設事件發生在 2022Q3，只用 2024Q2 以前資料
    z = x[x.t < EVENT_T].copy()
    z['hlp_fake'] = z['hit'] * z['landed'] * (z['t'] >= FAKE_T).astype(int)
    plc = {}
    for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']:
        f = pf.feols(f'{y} ~ hlp_fake | unit:type_code + unit:period_s + county:type_code:period_s', data=z, vcov={'CRV1': 'unit'})
        plc[y] = coef(f, 'hlp_fake')
        rows.append({'被解釋變數': OUTCOMES[y] + '（安慰劑：2022Q3）', '係數': round(plc[y]['b'], 4), '標準誤': round(plc[y]['se'], 4),
                     'p 值': round(plc[y]['p'], 4), '顯著性': stars(plc[y]['p']), '觀察值': plc[y]['N']})
    SUMMARY['model_b_placebo'] = plc
    # 隨機化推論：在縣市內隨機重排受災鄉鎮，重估 LTV 係數
    rng = np.random.default_rng(20261123)
    units = x.drop_duplicates('unit')[['unit', 'county', 'hit']]
    draws = []
    for _ in range(300):
        perm = units.copy()
        perm['hit_p'] = perm.groupby('county')['hit'].transform(lambda s: rng.permutation(s.values))
        xx = x.merge(perm[['unit', 'hit_p']], on='unit')
        xx['hlp_p'] = xx['hit_p'] * xx['landed'] * xx['post']
        if xx['hlp_p'].sum() == 0:
            continue
        f = pf.feols('ltv_weighted ~ hlp_p | unit:type_code + unit:period_s + county:type_code:period_s', data=xx, vcov='iid')
        draws.append(float(f.coef()['hlp_p']))
    b0 = res['ltv_weighted']['b']
    SUMMARY['model_b_ri_ltv_p'] = float(np.mean(np.abs(draws) >= abs(b0))) if draws else None
    SUMMARY['model_b_ri_reps'] = len(draws)
    # H4：加入公寓
    xa = event_sample(d, types=('01', '02', '05'))
    xa['hap'] = xa['hit'] * xa['apt'] * xa['post']
    h4 = {}
    for y in ['ltv_weighted', 'appraisal_to_price', 'rate']:
        f = pf.feols(f'{y} ~ hlp + hap | unit:type_code + unit:period_s + county:type_code:period_s', data=xa, vcov={'CRV1': 'unit'})
        h4[y] = {'landed': coef(f, 'hlp'), 'apartment': coef(f, 'hap')}
        for k, lab in [('landed', '透天厝'), ('apartment', '公寓')]:
            c = h4[y][k]
            rows.append({'被解釋變數': f'{OUTCOMES[y]}（H4：{lab} vs 電梯大廈）', '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                         'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '觀察值': c['N']})
    SUMMARY['model_b_h4'] = h4
    # 穩健性：不同受災門檻、連續受災強度（所有鄉鎮）、納入感測器災點
    rb = {}
    base = d[(d.masked == 0) & d.type_code.isin(['02', '05']) & (d.t >= START_T)].copy()
    for lab, K in [('門檻 ≥5', 5), ('門檻 ≥20', 20)]:
        z = base[(base.pts_rep_2024 >= K) | (base.pts_rep_2024 == 0)].copy()
        z['v'] = (z.pts_rep_2024 >= K).astype(int) * z.landed * z.post
        # 三重差分要靠「同一季兩種房型都有數值、且同縣市有對照鄉鎮」的受災鄉鎮來識別
        both = z.groupby(['unit', 'period'])['type_code'].transform('nunique') == 2
        ctrl_cty = set(z.loc[z.pts_rep_2024 == 0, 'county'])
        n_id = z[both & (z.v > 0) & z.county.isin(ctrl_cty)].unit.nunique()
        SUMMARY[f'model_b_identifying_units_K{K}'] = int(n_id)
        if n_id < 10:
            rows.append({'被解釋變數': f'（穩健性：{lab}）', '係數': '無法估計', '標準誤': '', 'p 值': '',
                         '顯著性': f'可識別的受災鄉鎮只有 {n_id} 個', '觀察值': len(z)})
            continue
        res_k = {y: coef(pf.feols(f'{y} ~ v | unit:type_code + unit:period_s + county:type_code:period_s', data=z, vcov={'CRV1': 'unit'}), 'v')
                 for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']}
        if any(c['se'] < 1e-6 or not np.isfinite(c['se']) for c in res_k.values()):
            # 標準誤為 0 代表處理變異幾乎被固定效果吸收，係數沒有意義
            rows.append({'被解釋變數': f'（穩健性：{lab}）', '係數': '無法估計', '標準誤': '', 'p 值': '',
                         '顯著性': '處理變異被固定效果吸收（標準誤為 0）', '觀察值': len(z)})
            continue
        rb[lab] = res_k
    z = base.copy()
    z['v'] = np.log1p(z.pts_rep_2024) * z.landed * z.post
    rb['連續強度 ln(1+災點數)，所有鄉鎮'] = {y: coef(pf.feols(f'{y} ~ v | unit:type_code + unit:period_s + county:type_code:period_s', data=z, vcov={'CRV1': 'unit'}), 'v')
                                   for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']}
    z = base.copy()
    tot = z.pts_rep_2024 + z.pts_sen_2024
    z = z[(tot >= HIT_K) | (tot == 0)]
    z['v'] = ((z.pts_rep_2024 + z.pts_sen_2024) >= HIT_K).astype(int) * z.landed * z.post
    rb['含感測器災點'] = {y: coef(pf.feols(f'{y} ~ v | unit:type_code + unit:period_s + county:type_code:period_s', data=z, vcov={'CRV1': 'unit'}), 'v')
                    for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']}
    for lab, r in rb.items():
        for y, c in r.items():
            rows.append({'被解釋變數': f'{OUTCOMES[y]}（穩健性：{lab}）', '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                         'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '觀察值': c['N']})
    SUMMARY['model_b_robust'] = rb
    fmt_table(rows, os.path.join(TAB, 'table3_flood_shock_tripleDiD.csv'))
    # 事件研究圖
    x['rel'] = (x['t'] - EVENT_T).clip(lower=-9)
    x['hl'] = x['hit'] * x['landed']
    fig, axes = plt.subplots(2, 2, figsize=(9, 6))
    es = {}
    for ax, y in zip(axes.ravel(), ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']):
        f = pf.feols(f'{y} ~ i(rel, hl, ref=-9) | unit:type_code + unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'unit'})
        t = f.tidy()
        ks, bs, lo, hi = [], [], [], []
        for name, r in t.iterrows():
            k = int(float(name.split('::')[1].split(':')[0]))
            if k == -9:
                continue
            ks.append(k); bs.append(r['Estimate']); lo.append(r['2.5%']); hi.append(r['97.5%'])
        pass  # 基準期為 2019Q1–2022Q2（rel ≤ −9）的平均
        o = np.argsort(ks)
        ks, bs, lo, hi = np.array(ks)[o], np.array(bs)[o], np.array(lo)[o], np.array(hi)[o]
        es[y] = {'k': ks.tolist(), 'b': bs.tolist(), 'lo': lo.tolist(), 'hi': hi.tolist()}
        ax.axhline(0, color='grey', lw=0.8)
        ax.axvline(-0.5, color='#C0504D', ls='--', lw=0.8)
        ax.fill_between(ks, lo, hi, color='#2F5496', alpha=0.15)
        ax.plot(ks, bs, 'o-', color='#2F5496', ms=3)
        ax.set_title(OUTCOMES[y], fontsize=11)
        ax.set_xlabel('相對 2024Q3 的季數（基準：2019Q1–2022Q2 平均）', fontsize=9); ax.set_xticks(range(-8, 8, 2))
    pass  # 圖標題由報告圖說提供
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig2_event_study_tripleDiD.png'), dpi=200)
    plt.close(fig)
    SUMMARY['model_b_event'] = es
    return rows


def model_c(d):
    """H3：未受災但高潛勢鄉鎮的重新定價。"""
    # 使用所有鄉鎮：受災＝2024 年通報災點 ≥10；其餘（0–9 個）皆視為未受災
    x = d[(d.masked == 0) & d.type_code.isin(['02', '05']) & (d.t >= START_T)].copy()
    x['hlp'] = x['hit'] * x['landed'] * x['post']
    x['nlp'] = x['highrisk'] * (1 - x['hit']) * x['landed'] * x['post']
    rows, res = [], {}
    for y in ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']:
        f = pf.feols(f'{y} ~ hlp + nlp | unit:type_code + unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'unit'})
        res[y] = {'hit': coef(f, 'hlp'), 'highrisk_nohit': coef(f, 'nlp')}
        for k, lab in [('hit', '受災鄉鎮'), ('highrisk_nohit', '未受災高潛勢鄉鎮')]:
            c = res[y][k]
            rows.append({'被解釋變數': OUTCOMES[y], '組別': lab, '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                         'p 值': round(c['p'], 4), '顯著性': stars(c['p']), '觀察值': c['N']})
    fmt_table(rows, os.path.join(TAB, 'table4_repricing.csv'))
    SUMMARY['model_c'] = res
    SUMMARY['model_c_units_highrisk_nohit'] = int(x[(x.highrisk == 1) & (x.hit == 0)].unit.nunique())
    return rows


def model_d(q):
    """H5：鄉鎮層級事件研究（表五，所有房型合計）。"""
    x = q[(q.t >= START_T) & ((q.hit == 1) | (q.ctrl == 1))].copy()
    x['rel'] = (x['t'] - EVENT_T).clip(lower=-9)
    res = {}
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2))
    for ax, (y, lab) in zip(axes, [('ln_n', 'ln 新增筆數'), ('ltv_weighted', '核貸成數（%）'), ('rate', '利率（%）')]):
        f = pf.feols(f'{y} ~ i(rel, hit, ref=-9) | unit + county:period', data=x, vcov={'CRV1': 'unit'})
        t = f.tidy()
        ks, bs, lo, hi, ps = [], [], [], [], []
        for name, r in t.iterrows():
            k = int(float(name.split('::')[1].split(':')[0]))
            if k == -9:
                continue
            ks.append(k); bs.append(r['Estimate']); lo.append(r['2.5%']); hi.append(r['97.5%']); ps.append(r['Pr(>|t|)'])
        o = np.argsort(ks)
        res[y] = {'k': np.array(ks)[o].tolist(), 'b': np.array(bs)[o].tolist(), 'lo': np.array(lo)[o].tolist(),
                  'hi': np.array(hi)[o].tolist(), 'p': np.array(ps)[o].tolist()}
        f2 = pf.feols(f'{y} ~ hp | unit + county:period', data=x.assign(hp=x.hit * x.post), vcov={'CRV1': 'unit'})
        res[y]['did'] = coef(f2, 'hp')
        kk = np.array(res[y]['k']); bb = np.array(res[y]['b']); ll = np.array(res[y]['lo']); hh = np.array(res[y]['hi'])
        o = np.argsort(kk)
        ax.axhline(0, color='grey', lw=0.8); ax.axvline(-0.5, color='#C0504D', ls='--', lw=0.8)
        ax.fill_between(kk[o], ll[o], hh[o], color='#548235', alpha=0.15)
        ax.plot(kk[o], bb[o], 'o-', color='#548235', ms=3)
        ax.set_title(lab, fontsize=11); ax.set_xlabel('相對 2024Q3 的季數（基準：2019Q1–2022Q2 平均）', fontsize=9); ax.set_xticks(range(-8, 8, 2))
    pass  # 圖標題由報告圖說提供
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig3_event_study_town.png'), dpi=200)
    plt.close(fig)
    post = [(k, b, p) for k, b, p in zip(res['ln_n']['k'], res['ln_n']['b'], res['ln_n']['p']) if k >= 0]
    SUMMARY['model_d'] = res
    SUMMARY['model_d_units'] = {'hit': int(x[x.hit == 1].unit.nunique()), 'ctrl': int(x[x.ctrl == 1].unit.nunique())}
    SUMMARY['model_d_ln_n_post'] = post


def masking_test(d):
    """資料遮蔽是否因洪災改變（以是否被遮蔽為被解釋變數）。"""
    x = d[d.type_code.isin(['02', '05']) & (d.t >= START_T) & ((d.hit == 1) | (d.ctrl == 1))].copy()
    x['hlp'] = x['hit'] * x['landed'] * x['post']
    f = pf.feols('masked ~ hlp | unit:type_code + unit:period_s + county:type_code:period_s', data=x, vcov={'CRV1': 'unit'})
    SUMMARY['masking_test'] = coef(f, 'hlp')


def build_stacks(df, event_t=None, cohorts=COHORTS):
    """依事件年建立疊加樣本。

    事件 c 的事件窗為 [c 的事件季 − 8, c 的事件季 + 7]（不超過 2026Q2）。
    受災組：c 年通報災點 ≥10，且事件窗內沒有其他年份的重大洪災（≥10）；
    對照組：c 年通報災點為 0，且事件窗內沒有其他年份的重大洪災。
    """
    et = {y: (y - 2009) * 4 + 2 for y in PTS_YEARS}  # 第三季
    et.update(event_t or {})
    u = df.drop_duplicates('unit').set_index('unit')
    out = []
    for c in cohorts:
        lo, hi = et[c] - PRE_Q, min(et[c] + POST_Q, LAST_T)
        other = [y for y in PTS_YEARS if y != c and lo <= et[y] <= hi]
        clean = (u[[f'pts_rep_{y}' for y in other]] < HIT_K).all(axis=1)
        tr = u.index[(u[f'pts_rep_{c}'] >= HIT_K) & clean]
        ct = u.index[(u[f'pts_rep_{c}'] == 0) & clean]
        s = df[df.unit.isin(tr.union(ct)) & (df.t >= lo) & (df.t <= hi)].copy()
        s['stk'] = str(c)
        s['hit_s'] = s.unit.isin(tr).astype(int)
        s['rel'] = s['t'] - et[c]
        s['post_s'] = (s['rel'] >= 0).astype(int)
        # 受災強度：每千戶通報災點數（處理都市地區通報密度較高的問題）
        s['dose'] = np.log1p(s[f'pts_rep_{c}'] / s['hh_total'] * 1000)
        out.append(s)
    x = pd.concat(out, ignore_index=True)
    x['u_s'] = x['unit'] + '|' + x['stk']
    x['p_s'] = x['period'] + '|' + x['stk']
    x['up_s'] = x['unit'] + '|' + x['p_s']
    x['cp_s'] = x['county'] + '|' + x['p_s']
    if 'type_code' in x:
        x['ut_s'] = x['u_s'] + '|' + x['type_code']
        x['ctp_s'] = x['cp_s'] + '|' + x['type_code']
    return x


def n_ident(x):
    """可識別的受災／對照鄉鎮數：同一季兩種房型都有數值，且事件前後都有這種季別（以鄉鎮 × 事件計）。"""
    b = x.groupby(['stk', 'unit', 'period'])['type_code'].transform('nunique') == 2
    g = x[b].groupby(['stk', 'unit']).agg(pre=('post_s', 'min'), post=('post_s', 'max'), hit=('hit_s', 'first'))
    g = g[(g.pre == 0) & (g.post == 1)]
    return int(g.hit.sum()), int((g.hit == 0).sum())


def model_b_stacked(d, q):
    """模型 B'：2021、2023、2024、2025 年洪災的堆疊三重差分，輸出 table10、fig5。"""
    fe = '| ut_s + up_s + ctp_s'
    types = d.type_code.isin(['02', '05'])
    base = d[types & (d.masked == 0)]
    x = build_stacks(base)
    x['hlp'] = x['hit_s'] * x['landed'] * x['post_s']
    rows = []

    def add(block, lab, data, var='hlp', ys=OUTCOMES, county=False):
        nt, nc = n_ident(data)
        res = {}
        for y in ys:
            c = coef(pf.feols(f'{y} ~ {var} {fe}', data=data, vcov={'CRV1': 'unit'}), var)
            if county:
                c['p_county'] = coef(pf.feols(f'{y} ~ {var} {fe}', data=data, vcov={'CRV1': 'county'}), var)['p']
            res[y] = c
            rows.append({'區塊': block, '設定': lab, '被解釋變數': OUTCOMES[y], '係數': round(c['b'], 4), '標準誤': round(c['se'], 4),
                         'p 值': round(c['p'], 4), '顯著性': stars(c['p']),
                         '縣市群聚 p 值': round(c['p_county'], 4) if county else '', '觀察值': c['N'],
                         '可識別受災鄉鎮': nt, '可識別對照鄉鎮': nc})
        return {'coef': res, 'n_treated': nt, 'n_control': nc}

    out = {'pooled': add('1. 四次洪災疊加', '2021、2023、2024、2025 疊加', x, county=True)}
    # 各事件分開估計
    out['cohort'] = {}
    for c in COHORTS:
        out['cohort'][str(c)] = add('2. 各事件分開估計', f'{c} 年', x[x['stk'] == str(c)])
    # 穩健性
    rob = {}
    rob['排除 2024 年（只用其他三次洪災）'] = add('3. 穩健性', '排除 2024 年（只用其他三次洪災）', x[x['stk'] != '2024'])
    x4 = build_stacks(base, event_t={2024: (2024 - 2009) * 4 + 3})
    x4['hlp'] = x4['hit_s'] * x4['landed'] * x4['post_s']
    rob['2024 年事件季改為 2024Q4'] = add('3. 穩健性', '2024 年事件季改為 2024Q4', x4)
    x['dl'] = x['dose'] * x['landed'] * x['post_s']
    rob['受災強度：ln(1 + 每千戶災點數)'] = add('3. 穩健性', '受災強度：ln(1 + 每千戶災點數)', x, var='dl')
    out['robust'] = rob

    # 事件研究圖（基準：事件前 5–8 季平均）
    x['rel_c'] = x['rel'].clip(lower=-5)
    x['hl'] = x['hit_s'] * x['landed']
    fig, axes = plt.subplots(2, 2, figsize=(9, 6))
    es = {}
    for ax, y in zip(axes.ravel(), ['ltv_weighted', 'appraisal_to_price', 'rate', 'ln_n']):
        t = pf.feols(f'{y} ~ i(rel_c, hl, ref=-5) {fe}', data=x, vcov={'CRV1': 'unit'}).tidy()
        ks, bs, lo, hi, ps = [], [], [], [], []
        for name, r in t.iterrows():
            ks.append(int(float(name.split('::')[1].split(':')[0])))
            bs.append(r['Estimate']); lo.append(r['2.5%']); hi.append(r['97.5%']); ps.append(r['Pr(>|t|)'])
        o = np.argsort(ks)
        ks, bs, lo, hi, ps = [np.array(v)[o] for v in (ks, bs, lo, hi, ps)]
        es[y] = {'k': ks.tolist(), 'b': bs.tolist(), 'lo': lo.tolist(), 'hi': hi.tolist(), 'p': ps.tolist()}
        ax.axhline(0, color='grey', lw=0.8)
        ax.axvline(-0.5, color='#C0504D', ls='--', lw=0.8)
        ax.fill_between(ks, lo, hi, color='#2F5496', alpha=0.15)
        ax.plot(ks, bs, 'o-', color='#2F5496', ms=3)
        ax.set_title(OUTCOMES[y], fontsize=11)
        ax.set_xlabel('相對事件季的季數（基準：事件前 5–8 季平均）', fontsize=9)
        ax.set_xticks(range(-4, 8, 2))
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig5_event_study_stacked.png'), dpi=200)
    plt.close(fig)
    out['event'] = es

    # 鄉鎮層級（表五，所有房型合計；H5 韌性）
    xq = build_stacks(q)
    xq['hp'] = xq['hit_s'] * xq['post_s']
    dq = {}
    nt_q = int(xq[xq.hit_s == 1].drop_duplicates(['stk', 'unit']).shape[0])
    nc_q = int(xq[xq.hit_s == 0].drop_duplicates(['stk', 'unit']).shape[0])
    for y in ['ln_n', 'ltv_weighted', 'rate']:
        c = coef(pf.feols(f'{y} ~ hp | u_s + cp_s', data=xq, vcov={'CRV1': 'unit'}), 'hp')
        dq[y] = c
        rows.append({'區塊': '4. 鄉鎮層級（表五，所有房型合計）', '設定': '四次洪災疊加：Hit × Post', '被解釋變數': OUTCOMES[y],
                     '係數': round(c['b'], 4), '標準誤': round(c['se'], 4), 'p 值': round(c['p'], 4), '顯著性': stars(c['p']),
                     '縣市群聚 p 值': '', '觀察值': c['N'], '可識別受災鄉鎮': nt_q, '可識別對照鄉鎮': nc_q})
    out['town_level'] = {'coef': dq, 'n_treated': nt_q, 'n_control': nc_q}
    fmt_table(rows, os.path.join(TAB, 'table10_stacked_did.csv'))
    SUMMARY['model_b_stacked'] = out


def stress_test(d):
    """簡易壓力測試：若 24 小時 650mm 的淹水範圍成為新的常態（取代 500mm），透天厝核貸成數的變化。"""
    theta = SUMMARY['model_a']['ltv_weighted']['b']
    se = SUMMARY['model_a']['ltv_weighted']['se']
    x = d[(d.masked == 0) & (d.type_code == '05') & (d.year == 2025)].copy()
    x['amount'] = x['n'] * x['line_of_credit_k'] / 1e6  # 十億元
    u = x.groupby(['unit', 'county'], as_index=False).agg(amount=('amount', 'sum'), ltv=('ltv_weighted', 'mean'),
                                                          dz=('fr650_z', 'first'), z=('fr_z', 'first'))
    u['dz'] = u['dz'] - u['z']
    u['d_ltv'] = theta * u['dz']
    u['d_credit'] = u['amount'] * u['d_ltv'] / u['ltv']
    c = u.groupby('county').agg(amount=('amount', 'sum'), d_credit=('d_credit', 'sum'))
    c['d_ltv_w'] = u.assign(w=u.d_ltv * u.amount).groupby('county')['w'].sum() / c['amount']
    c = c.sort_values('d_ltv_w')
    c.round(4).to_csv(os.path.join(TAB, 'table6_stress_test.csv'), encoding='utf-8-sig')
    tot_amt = u.amount.sum()
    SUMMARY['stress'] = {'theta': theta, 'theta_se': se, 'landed_amount_2025_bn': float(tot_amt),
                         'avg_d_ltv_pp': float((u.d_ltv * u.amount).sum() / tot_amt), 'd_credit_bn': float(u.d_credit.sum()),
                         'd_credit_pct': float(u.d_credit.sum() / tot_amt * 100)}
    fig, ax = plt.subplots(figsize=(7, 5))
    cc = c[c.amount > 0]
    ax.barh(cc.index, cc['d_ltv_w'], color='#2F5496')
    ax.set_xlabel('透天厝平均核貸成數變化（百分點）')
    pass
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig4_stress_test.png'), dpi=200)
    plt.close(fig)
    # 曝險：2025 年新增房貸（所有房型，表五）位於高淹水潛勢鄉鎮的比例
    q = pd.read_csv(os.path.join(PROC, 'panel_town_quarter.csv'), dtype={'unit': str})
    q = q[q.year == 2025]
    q['amount'] = q['n'] * q['line_of_credit_k'] / 1e6
    hr = q['share_d05_500'] >= SUMMARY['flood_p75_share_d05_500']
    SUMMARY['exposure_2025_highrisk_share'] = float(q.loc[hr, 'amount'].sum() / q['amount'].sum())


def flood_map():
    import geopandas as gpd
    town = gpd.read_file('zip://' + os.path.join(ROOT, 'data', 'raw', 'gis', 'town_boundary.zip') + '!TOWN_MOI_1140318.shp').to_crs(3826)
    fr = pd.read_csv(os.path.join(PROC, 'town_flood_risk.csv'), dtype={'towncode': str})
    m = town.merge(fr, left_on='TOWNCODE', right_on='towncode')
    m = m[~m.COUNTYNAME.isin(['金門縣', '連江縣'])]  # 只畫臺灣本島與澎湖
    fig, ax = plt.subplots(figsize=(5.5, 7.5))
    m.plot(column='share_d05_500', cmap='Blues', linewidth=0.1, edgecolor='#BBBBBB', ax=ax, legend=True,
           legend_kwds={'label': '淹水深度 0.5 公尺以上的面積比例', 'shrink': 0.6})
    # 高雄市旗津區包含東沙、南沙等遠方島嶼，固定顯示範圍為臺灣本島與澎湖
    from shapely.geometry import box
    xmin, ymin, xmax, ymax = gpd.GeoSeries([box(119.3, 21.85, 122.1, 25.35)], crs=4326).to_crs(3826).total_bounds
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_axis_off()
    pass
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig1_flood_risk_map.png'), dpi=200, bbox_inches='tight')
    plt.close(fig)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(TAB, exist_ok=True)
    os.makedirs(FIG, exist_ok=True)
    d, q = load()
    descriptives(d); print('敘述統計完成', flush=True)
    model_a(d); print('模型 A 完成', flush=True)
    model_b(d); print('模型 B 完成', flush=True)
    model_c(d); print('模型 C 完成', flush=True)
    model_d(q); print('模型 D 完成', flush=True)
    masking_test(d)
    model_b_stacked(d, q); print('多事件疊加完成', flush=True)
    stress_test(d); print('壓力測試完成', flush=True)
    flood_map(); print('地圖完成', flush=True)
    with open(os.path.join(ROOT, 'output', 'results_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(SUMMARY, fh, ensure_ascii=False, indent=1, default=float)
    print('輸出完成：output/tables、output/figures、output/results_summary.json')


if __name__ == '__main__':
    main()
