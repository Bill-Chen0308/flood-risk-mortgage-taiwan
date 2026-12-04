"""把實際資料代入理論模型（研究計畫第 3.1 節）：兩種價格、尾端曝險、擔保品折價與氣候情境壓力測試、鄉鎮淹水授信指標。

必須在 04、04b、04c 之後執行（讀取 results_summary.json；結果寫入 calibration 欄位）。

理論模型：
  LGD_s(θ) = max{0, 1 − (1 − c)(1 − δ_s)/θ}
  放款機構因淹水增加的預期損失（占貸款）：ΔEL = Σ_s q_s [π1·LGD_s − π0·LGD_0]
  屋主每年預期淹水損失（占房價，即完整洪水保險的公平保費）：D = Σ_s q_s δ_s
  公平利率 1 + r* = [1 + ρ − Σ_s q_s π_s (1 − LGD_s)] / (1 − PD)，以觀察到的利率 r0 反推資金成本 ρ
狀態 s：0＝無淹水；1＝淹水 0.5–1 公尺；2＝淹水 1 公尺以上。
q_1 = λ·(h05 − h10)，q_2 = λ·h10：h 為鄉鎮內住在 500 mm 淹水潛勢範圍內的戶數比例（戶數加權，主要設定），
λ＝24 小時 500 mm 事件的年發生機率（假設）。

資料（2025 年，有揭露數值的鄉鎮 × 建物類別）：θ＝加權平均核貸成數、r0＝平均利率、貸款金額＝筆數 × 平均授信額度，
房價＝貸款金額 ÷ θ。

輸出：output/tables/table7_calibration.csv（兩種價格與尾端曝險）、table8_calibration_sensitivity.csv、
     table15_collateral_stress.csv、table16_climate_scenario.csv、table17_town_indicator.csv、
     output/figures/fig8_two_prices.png
修正（2026-12-04）：標準化改用全部分析單位（與模型一相同），高潛勢門檻改讀 results_summary.json，不再寫死；
淹水機率改以戶數加權比例計算（面積比例版本列為敏感度）。
"""
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PROC = os.path.join(ROOT, 'data', 'processed')
TAB = os.path.join(ROOT, 'output', 'tables')
FIG = os.path.join(ROOT, 'output', 'figures')
plt.rcParams['font.sans-serif'] = ['Microsoft JhengHei', 'Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['font.family'] = ['Microsoft JhengHei', 'DejaVu Sans']  # 缺字（如 ≥）時改用 DejaVu Sans

BASE = {'lam': 0.02, 'pi0': 0.002, 'dpi': 0.01, 'c': 0.10, 'dmult': 1.0, 'measure': 'hh', 'scen': 500}
# 擔保品價值損失比例 δ（建物毀損＋區位折價）；假設值，見研究計畫表 9，並做 ×0.5／×2 的敏感度分析
DELTA = {'05': (0.15, 0.30), '01': (0.08, 0.15), '02': (0.02, 0.04)}  # (0.5–1m, ≥1m)
TYPES = [('05', '透天厝'), ('01', '公寓'), ('02', '電梯大廈')]
HAIRCUTS = [0.10, 0.20, 0.30, 0.45]


def cell_data():
    full = pd.read_csv(os.path.join(PROC, 'panel_town_type_quarter.csv'), dtype={'unit': str, 'type_code': str})
    full['type_code'] = full['type_code'].str.zfill(2)
    u = full.drop_duplicates('unit')
    d = full[(full.masked == 0) & (full.year == 2025) & full.type_code.isin(['01', '02', '05'])].copy()
    d['amt'] = d['n'] * d['line_of_credit_k']
    flood = [c for c in d.columns if c.startswith(('share_d', 'hhshare_d'))]
    g = d.groupby(['unit', 'county', 'town', 'type_code'])
    out = g.apply(lambda x: pd.Series({
        'theta': np.average(x['ltv_weighted'], weights=x['n']) / 100,
        'r0': np.average(x['rate'].fillna(x['rate'].mean()), weights=x['n']) / 100,
        'amount': x['amt'].sum() / 1e5,  # 億元
        'loans': x['n'].sum(),
        **{c: x[c].iloc[0] for c in flood}}), include_groups=False).reset_index()
    out['value'] = out['amount'] / out['theta']  # 房價（億元）
    # 與模型一相同：以全部分析單位標準化
    out['fr_z'] = (out['share_d05_500'] - u['share_d05_500'].mean()) / u['share_d05_500'].std()
    out['frhh_z'] = (out['hhshare_d05_500'] - u['hhshare_d05_500'].mean()) / u['hhshare_d05_500'].std()
    return out


def shares(df, P):
    pre = 'hhshare' if P['measure'] == 'hh' else 'share'
    h05 = df[f'{pre}_d05_{P["scen"]}'].clip(0, 1)
    h10 = df[f'{pre}_d10_{P["scen"]}'].clip(0, 1)
    return (h05 - h10).clip(lower=0), h10


def theory(df, P):
    lam, pi0, pi1, c = P['lam'], P['pi0'], P['pi0'] + P['dpi'], P['c']
    d1 = df['type_code'].map(lambda t: DELTA[t][0] * P['dmult']).clip(upper=0.95)
    d2 = df['type_code'].map(lambda t: DELTA[t][1] * P['dmult']).clip(upper=0.95)
    th = df['theta']
    lgd = lambda dl: np.maximum(0, 1 - (1 - c) * (1 - dl) / th)  # noqa: E731
    s1, s2 = shares(df, P)
    q1, q2 = lam * s1, lam * s2
    q0 = 1 - q1 - q2
    lgd0, lgd1, lgd2 = lgd(0.0), lgd(d1), lgd(d2)
    rho = (1 + df['r0']) * (1 - pi0) - 1 + pi0 * (1 - lgd0)
    pd_ = q0 * pi0 + (q1 + q2) * pi1
    num = 1 + rho - (q0 * pi0 * (1 - lgd0) + q1 * pi1 * (1 - lgd1) + q2 * pi1 * (1 - lgd2))
    r_star = num / (1 - pd_) - 1
    out = df.copy()
    out['premium_bp'] = (r_star - df['r0']) * 1e4
    out['lender_el'] = q1 * (pi1 * lgd1 - pi0 * lgd0) + q2 * (pi1 * lgd2 - pi0 * lgd0)  # 占貸款
    out['owner_el'] = q1 * d1 + q2 * d2                                                  # 占房價
    out['lender_el_amt'] = out['lender_el'] * df['amount'] * 1e4   # 萬元／年
    out['owner_el_amt'] = out['owner_el'] * out['value'] * 100     # 百萬元／年
    out['theta_cap_deep'] = (1 - c) * (1 - d2)
    out['above_cap'] = (th > out['theta_cap_deep']).astype(int)
    out['amt_deep'] = df['amount'] * s2                          # 深水範圍內的貸款（億元）
    out['amt_deep_above'] = out['amt_deep'] * out['above_cap']
    out['amt_zone'] = df['amount'] * (s1 + s2)
    return out


def implied_gap(t):
    """理論隱含的「透天厝相對電梯大廈、每 1 SD 淹水潛勢」利率溢價（bp），對照實證模型一。"""
    x = t[t.type_code.isin(['02', '05'])].copy()
    x['landed'] = (x.type_code == '05').astype(int)
    x['fr_l'] = x['frhh_z'] * x['landed']
    return float(pf.feols('premium_bp ~ fr_l + frhh_z + landed', data=x, vcov='hetero').coef()['fr_l'])


def by_type(t, hr_thr):
    rows = []
    for code, lab in TYPES:
        x = t[t.type_code == code]
        w = x['amount']
        hr = x['hhshare_d05_500'] >= hr_thr
        rows.append({
            '建物類別': lab, '鄉鎮數': len(x), '2025 年新增房貸（億元）': round(w.sum(), 1),
            '平均核貸成數 %': round(np.average(x.theta, weights=w) * 100, 2),
            '屋主預期淹水損失（bp／年，占房價）': round(np.average(x.owner_el, weights=x.value) * 1e4, 3),
            '屋主預期淹水損失（百萬元／年）': round(x.owner_el_amt.sum(), 1),
            '放款機構預期損失增加（bp／年，占貸款）': round(np.average(x.lender_el, weights=w) * 1e4, 4),
            '放款機構預期損失增加（萬元／年）': round(x.lender_el_amt.sum(), 1),
            '理論公平利率加價 bp（高潛勢鄉鎮）': round(np.average(x.premium_bp[hr], weights=w[hr]), 4) if hr.any() else None,
            '深水零損失成數上限 %': round(x.theta_cap_deep.iloc[0] * 100, 1),
            '深水範圍內貸款（億元）': round(x.amt_deep.sum(), 1),
            '其中成數高於上限（億元）': round(x.amt_deep_above.sum(), 1),
        })
    tot = {'建物類別': '合計', '2025 年新增房貸（億元）': round(t.amount.sum(), 1),
           '屋主預期淹水損失（百萬元／年）': round(t.owner_el_amt.sum(), 1),
           '放款機構預期損失增加（萬元／年）': round(t.lender_el_amt.sum(), 1),
           '深水範圍內貸款（億元）': round(t.amt_deep.sum(), 1), '其中成數高於上限（億元）': round(t.amt_deep_above.sum(), 1)}
    return rows + [tot]


def collateral_stress(df, P):
    """擔保品折價情境：淹水潛勢範圍內的擔保品價值下跌 h（深水）與 h/2（淺水），計算失去擔保的金額。"""
    s1, s2 = shares(df, P)
    rows = []
    for h in HAIRCUTS:
        out = {'深水折價': f'{h:.0%}', '淺水折價': f'{h / 2:.0%}'}
        tot_unc = 0.0
        for code, lab in TYPES:
            m = df.type_code == code
            th = df.loc[m, 'theta']
            unc = lambda hh: np.maximum(0, 1 - (1 - P['c']) * (1 - hh) / th)  # noqa: E731  每元貸款失去擔保的比例
            amt = df.loc[m, 'amount']
            u = (amt * s1[m] * unc(h / 2) + amt * s2[m] * unc(h)).sum()
            out[f'{lab}：失去擔保（億元）'] = round(u, 2)
            tot_unc += u
        zone = (df['amount'] * (s1 + s2)).sum()
        out['淹水範圍內貸款（億元）'] = round(zone, 1)
        out['失去擔保合計（億元）'] = round(tot_unc, 2)
        out['若淹水範圍內借款人違約率升至 π1：損失（億元）'] = round(tot_unc * (P['pi0'] + P['dpi']), 3)
        lt = df[df.type_code == '05']
        out['透天厝深水區折價後平均成數 %'] = round(np.average(lt.theta / (1 - h), weights=lt.amount * shares(lt, P)[1] + 1e-12) * 100, 1)
        rows.append(out)
    return rows


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sp = os.path.join(ROOT, 'output', 'results_summary.json')
    s = json.load(open(sp, encoding='utf-8'))
    hr_thr = s['flood_p75_hhshare_d05_500']
    df = cell_data()
    t = theory(df, BASE)
    rows = by_type(t, hr_thr)
    pd.DataFrame(rows).to_csv(os.path.join(TAB, 'table7_calibration.csv'), index=False, encoding='utf-8-sig')
    gap0 = implied_gap(t)

    sens = []
    for lam in [0.01, 0.02, 0.05]:
        for dpi in [0.005, 0.01, 0.03]:
            for dm in [0.5, 1.0, 2.0]:
                for c in [0.10, 0.20]:
                    P = {**BASE, 'lam': lam, 'dpi': dpi, 'dmult': dm, 'c': c}
                    tt = theory(df, P)
                    land = tt[tt.type_code == '05']
                    sens.append({'λ（年發生機率）': lam, 'π1−π0': dpi, 'δ 倍數': dm, '處分成本 c': c,
                                 '理論隱含溢價 bp／SD（透天厝−電梯大廈）': round(implied_gap(tt), 4),
                                 '屋主預期損失（億元／年）': round(tt.owner_el_amt.sum() / 100, 2),
                                 '放款機構預期損失（萬元／年）': round(tt.lender_el_amt.sum(), 1),
                                 '透天厝放款機構預期損失 bp': round(np.average(land.lender_el, weights=land.amount) * 1e4, 4),
                                 '深水區成數高於上限（億元）': round(tt.amt_deep_above.sum(), 1)})
    sens = pd.DataFrame(sens)
    sens.to_csv(os.path.join(TAB, 'table8_calibration_sensitivity.csv'), index=False, encoding='utf-8-sig')
    # 指標敏感度：改用面積比例
    t_land = theory(df, {**BASE, 'measure': 'land'})

    stress = collateral_stress(df, BASE)
    pd.DataFrame(stress).to_csv(os.path.join(TAB, 'table15_collateral_stress.csv'), index=False, encoding='utf-8-sig')

    clim = []
    for scen, lab in [(350, '24 小時 350 mm'), (500, '24 小時 500 mm（基準）'), (650, '24 小時 650 mm（降雨強度約 +30%）')]:
        tt = theory(df, {**BASE, 'scen': scen})
        s1, s2 = shares(df, {**BASE, 'scen': scen})
        clim.append({'淹水情境': lab, '淹水範圍內貸款（億元）': round((df.amount * (s1 + s2)).sum(), 1),
                     '深水範圍內貸款（億元）': round((df.amount * s2).sum(), 1),
                     '屋主預期損失（億元／年）': round(tt.owner_el_amt.sum() / 100, 2),
                     '放款機構預期損失（萬元／年）': round(tt.lender_el_amt.sum(), 1),
                     '深水區成數高於上限（億元）': round(tt.amt_deep_above.sum(), 1)})
    pd.DataFrame(clim).to_csv(os.path.join(TAB, 'table16_climate_scenario.csv'), index=False, encoding='utf-8-sig')

    # 鄉鎮淹水授信指標（2025 年）
    town = t.groupby(['unit', 'county', 'town'], as_index=False).agg(
        amount=('amount', 'sum'), zone=('amt_zone', 'sum'), owner=('owner_el_amt', 'sum'), lender=('lender_el_amt', 'sum'),
        deep=('amt_deep', 'sum'), deep_above=('amt_deep_above', 'sum'))
    town['zone_share'] = town['zone'] / town['amount']
    town = town.sort_values('owner', ascending=False)
    ind = town.head(15)
    ind = pd.DataFrame({'縣市': ind['county'], '鄉鎮市區': ind['town'], '2025 年新增房貸（億元）': ind['amount'].round(1),
                        '淹水潛勢範圍內比例 %': (ind['zone_share'] * 100).round(1),
                        '屋主預期淹水損失（百萬元／年）': ind['owner'].round(1), '放款機構預期損失（萬元／年）': ind['lender'].round(2),
                        '深水範圍內貸款（億元）': ind['deep'].round(2), '其中成數高於上限（億元）': ind['deep_above'].round(2)})
    ind.to_csv(os.path.join(TAB, 'table17_town_indicator.csv'), index=False, encoding='utf-8-sig')

    # 圖 8：兩種價格（依建物類別）與尾端曝險
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.6))
    lab = [r['建物類別'] for r in rows[:3]]
    own = [r['屋主預期淹水損失（百萬元／年）'] for r in rows[:3]]
    lend = [r['放款機構預期損失增加（萬元／年）'] / 100 for r in rows[:3]]
    xx = np.arange(3)
    axes[0].bar(xx - 0.2, own, 0.4, color='#2F5496', label='屋主預期淹水損失')
    axes[0].bar(xx + 0.2, lend, 0.4, color='#C0504D', label='放款機構預期損失增加')
    axes[0].set_xticks(xx, lab)
    axes[0].set_ylabel('百萬元／年（2025 年新增房貸）')
    axes[0].legend(fontsize=8)
    for i, v in enumerate(lend):
        axes[0].text(i + 0.2, v, f'{v:.2f}', ha='center', va='bottom', fontsize=8)
    deep = [r['深水範圍內貸款（億元）'] for r in rows[:3]]
    above = [r['其中成數高於上限（億元）'] for r in rows[:3]]
    axes[1].bar(xx, deep, 0.5, color='#BFBFBF', label='深水（≥1 m）範圍內貸款')
    axes[1].bar(xx, above, 0.5, color='#C0504D', label='其中成數高於零損失上限')
    axes[1].set_xticks(xx, lab)
    axes[1].set_ylabel('億元')
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig8_two_prices.png'), dpi=200)
    plt.close(fig)

    land = t[t.type_code == '05']
    hr_land = land[land.hhshare_d05_500 >= hr_thr]
    s['calibration'] = {
        'base': BASE, 'delta': DELTA, 'table': rows, 'implied_gap_bp_per_sd': gap0,
        'sens_gap_min': float(sens.iloc[:, 4].min()), 'sens_gap_max': float(sens.iloc[:, 4].max()),
        'sens_owner_bn_range': [float(sens['屋主預期損失（億元／年）'].min()), float(sens['屋主預期損失（億元／年）'].max())],
        'sens_lender_wan_range': [float(sens['放款機構預期損失（萬元／年）'].min()), float(sens['放款機構預期損失（萬元／年）'].max())],
        'owner_total_m': float(t.owner_el_amt.sum()), 'lender_total_wan': float(t.lender_el_amt.sum()),
        'owner_total_m_landshare': float(t_land.owner_el_amt.sum()), 'lender_total_wan_landshare': float(t_land.lender_el_amt.sum()),
        'landed_highrisk_obs_ltv': float(np.average(hr_land.theta, weights=hr_land.amount) * 100),
        'landed_deep_obs_ltv': float(np.average(land.theta, weights=land.amount * land.hhshare_d10_500 + 1e-12) * 100),
        'stress': stress, 'climate': clim, 'n_cells': int(len(t)), 'hr_threshold_hhshare': hr_thr}
    json.dump(s, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    pd.set_option('display.width', 250)
    print(pd.DataFrame(rows).to_string(index=False))
    print('理論隱含溢價（bp／SD，透天厝−電梯大廈）：', round(gap0, 4))
    print(pd.DataFrame(stress).to_string(index=False))
    print(pd.DataFrame(clim).to_string(index=False))
    print(ind.to_string(index=False))
    print('敏感度：屋主', s['calibration']['sens_owner_bn_range'], '億元；放款機構', s['calibration']['sens_lender_wan_range'], '萬元')
    print('面積比例版本：屋主', round(t_land.owner_el_amt.sum(), 1), '百萬元；放款機構', round(t_land.lender_el_amt.sum(), 1), '萬元')


if __name__ == '__main__':
    main()
