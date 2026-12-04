"""延伸分析：正向對照、縣市層級推論、深淺水競賽、學習檢定、所得異質性。

必須在 04_estimate.py 之後執行（沿用 04 的資料整理，結果寫入 output/results_summary.json 的 ext 欄位）。

1. 正向對照（同一設計是否測得到「放款機構一定會定價」的差異）
   (a) 同鄉鎮同季：透天厝、公寓相對電梯大廈的授信條件差距（鄉鎮 × 季固定效果）
   (b) 同縣市同季的鄉鎮間比較（表五，所有房型合計）：所得（108 年綜所稅中位數）的定價，並列淹水潛勢
2. 事前定價的完整版本（加入公寓）：y = θ_T·E_i·Landed_b + θ_A·E_i·Apt_b [+ 鄉鎮特性 × 房型] + 鄉鎮×季 FE + 縣市×房型×季 FE
   三種淹水指標：面積比例（原始）、戶數加權（≥0.5 m）、戶數加權（≥1 m，深水）
3. 推論：鄉鎮群聚、縣市群聚、縣市層級野生群聚拔靴法（限制型 WCR、Webb 六點權重、9,999 次）、
   縣市內隨機化推論（把淹水指標在同縣市的鄉鎮間隨機重新分配，1,000 次）。
   固定效果皆巢狀於縣市內，先以 Frisch–Waugh–Lovell 定理消去，再於縣市層級重抽。
4. 深淺水競賽：淺水（0.5–1 m）與深水（≥1 m）家戶比例同時放入
5. 學習檢定（理論命題 P4）：2024Q3 以後，淹水潛勢的定價斜率是否改變（控制 2024 年本身的受災）；假事件 2022Q3
6. 所得異質性：低所得與高所得鄉鎮分開估計

輸出：output/tables/table11_positive_controls.csv、table12_exante_inference.csv、table13_depth_learning_income.csv、
     output/figures/fig6_exante_coefficients.png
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
from pyfixest.estimation import demean

warnings.filterwarnings('ignore')
plt.rcParams['font.family'] = ['Microsoft JhengHei', 'DejaVu Sans']  # 缺字（如 ≥）時改用 DejaVu Sans
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PROC = os.path.join(ROOT, 'data', 'processed')
TAB = os.path.join(ROOT, 'output', 'tables')
FIG = os.path.join(ROOT, 'output', 'figures')
spec = importlib.util.spec_from_file_location('est', os.path.join(ROOT, 'scripts', '04_estimate.py'))
est = importlib.util.module_from_spec(spec)
spec.loader.exec_module(est)

Y3 = {'ltv_weighted': '核貸成數（百分點）', 'appraisal_to_price': '鑑估成數（百分點）', 'rate_bp': '利率（基點）'}
EXPO = {'land': ('fr_z', '面積比例（原始指標）'), 'hh': ('frhh_z', '戶數加權，≥0.5 m'), 'deep': ('frhh10_z', '戶數加權，≥1 m（深水）')}
FE = ['fe1', 'fe2']  # 鄉鎮×季、縣市×房型×季
B_WCB, R_RI = 9999, 1000
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])
OUT = {}


def zs(s, u):
    return (s - u.mean()) / u.std()


def prep():
    d, q = est.load()
    inc = pd.read_csv(os.path.join(PROC, 'town_income.csv'), dtype={'unit': str})[['unit', 'inc_med_108']]
    d = d.merge(inc, on='unit', how='left')
    q = q.merge(inc, on='unit', how='left')
    u = d.drop_duplicates('unit')
    d['lninc_z'] = zs(np.log(d['inc_med_108']), np.log(u['inc_med_108']))
    d['lnhh_z'] = zs(np.log(d['hh_total']), np.log(u['hh_total']))
    sh = d['hhshare_d05_500'] - d['hhshare_d10_500']
    d['shallow_z'] = zs(sh, u['hhshare_d05_500'] - u['hhshare_d10_500'])
    d['low_inc'] = (d['inc_med_108'] < u['inc_med_108'].median()).astype(int)
    d['rate_bp'] = d['rate'] * 100
    d['fe1'] = d['unit'] + '|' + d['period']
    d['fe2'] = d['county'] + '|' + d['type_code'] + '|' + d['period']
    q['rate_bp'] = q['rate'] * 100
    q['lninc'] = np.log(q['inc_med_108'])
    q['lnhh'] = np.log(q['hh_total'])
    for src, z in [('share_d05_500', 'fr_z'), ('hhshare_d05_500', 'frhh_z'), ('hhshare_d10_500', 'frhh10_z')]:
        q[z] = zs(q[src], u[src])
    OUT['inc_median_108_k'] = float(u['inc_med_108'].median())
    OUT['sd'] = {k: float(u[c].std()) for k, c in [('share_d05', 'share_d05_500'), ('hhshare_d05', 'hhshare_d05_500'),
                                                    ('hhshare_d10', 'hhshare_d10_500')]}
    return d, q


def coef(fit, name):
    return est.coef(fit, name)


# ---------- Frisch–Waugh–Lovell 與縣市層級推論 ----------
def codes(df, cols):
    return np.column_stack([pd.factorize(df[c])[0] for c in cols]).astype(np.uint64)


def dm(arr, fl):
    arr = np.asarray(arr, dtype=float)
    if arr.ndim == 1:
        arr = arr[:, None]
    r, ok = demean(arr, fl, np.ones(arr.shape[0]))
    if not ok:
        raise RuntimeError('demean 未收斂')
    return r


def cr_t(yt, Xt, cl, j):
    XtXi = np.linalg.inv(Xt.T @ Xt)
    b = XtXi @ (Xt.T @ yt)
    e = yt - Xt @ b
    S = np.zeros((cl.max() + 1, Xt.shape[1]))
    np.add.at(S, cl, Xt * e[:, None])
    V = XtXi @ (S.T @ S) @ XtXi
    return b, b[j] / np.sqrt(V[j, j])


def wcb_p(yt, Xt, cl, j, B=B_WCB, seed=20261204):
    """限制型野生群聚拔靴法（H0: β_j = 0），Webb 權重；所有運算在群聚層級進行。"""
    G, k = cl.max() + 1, Xt.shape[1]
    XtXi = np.linalg.inv(Xt.T @ Xt)
    _, t_obs = cr_t(yt, Xt, cl, j)
    keep = [i for i in range(k) if i != j]
    if keep:
        Xr = Xt[:, keep]
        br = np.linalg.solve(Xr.T @ Xr, Xr.T @ yt)
        fit_r = Xr @ br
    else:
        fit_r = np.zeros_like(yt)
    ur = yt - fit_r
    C = np.zeros((G, k)); np.add.at(C, cl, Xt * ur[:, None])
    F = np.zeros((G, k)); np.add.at(F, cl, Xt * fit_r[:, None])
    M = np.zeros((G, k, k))
    for g in range(G):
        Xg = Xt[cl == g]
        M[g] = Xg.T @ Xg
    W = np.random.default_rng(seed).choice(WEBB, size=(B, G))
    bstar = (F.sum(0)[None, :] + W @ C) @ XtXi
    Sstar = F[None] + W[:, :, None] * C[None] - np.einsum('gkl,bl->bgk', M, bstar)
    se = np.sqrt(((Sstar @ XtXi[j]) ** 2).sum(1))
    return float(np.mean(np.abs(bstar[:, j] / se) >= abs(t_obs)))


def ri_p(x, zcol, perm_cols, fixed_cols, ycols, j_names, R=R_RI, seed=7):
    """縣市內隨機化推論：重新分配鄉鎮的淹水指標 zcol，重建 perm_cols（= z × 房型），其他變數固定。"""
    fl = codes(x, FE)
    Yt = dm(x[ycols].values, fl)
    Ft = dm(x[fixed_cols].values, fl) if fixed_cols else np.zeros((len(x), 0))
    names = perm_cols + fixed_cols
    idx = [names.index(n) for n in j_names]

    def est_b(z_row):
        P = np.column_stack([z_row * x[m].values for m in [PERM_TYPE[c] for c in perm_cols]])
        Xt = np.column_stack([dm(P, fl), Ft])
        return np.linalg.lstsq(Xt, Yt, rcond=None)[0][idx]  # (len(j), ny)

    u = x.drop_duplicates('unit')[['unit', 'county', zcol]].reset_index(drop=True)
    b0 = est_b(x[zcol].values)
    rng = np.random.default_rng(seed)
    pos = x['unit'].map(dict(zip(u['unit'], range(len(u))))).values
    groups = [np.where(u['county'].values == c)[0] for c in u['county'].unique()]
    draws = []
    for _ in range(R):
        zp = u[zcol].values.copy()
        for g in groups:
            zp[g] = zp[rng.permutation(g)]
        draws.append(est_b(zp[pos]))
    draws = np.array(draws)
    return (np.abs(draws) >= np.abs(b0)[None]).mean(0), b0  # (len(j), ny)


PERM_TYPE = {}


def fwl(x, y, cols):
    fl = codes(x, FE)
    yt = dm(x[y].values, fl)[:, 0]
    Xt = dm(x[cols].values, fl)
    cl = pd.factorize(x['county'])[0]
    return yt, Xt, cl


def fmt(v, nd=3):
    return '' if v is None or v != v else round(float(v), nd)


# ---------- 1. 正向對照 ----------
def positive_controls(d, q):
    rows, res = [], {}
    x = d[(d.masked == 0) & d.type_code.isin(['01', '02', '05'])].copy()
    for y, lab in Y3.items():
        f = pf.feols(f'{y} ~ landed + apt | fe1', data=x, vcov={'CRV1': 'county'})
        for v, vl in [('landed', '透天厝 − 電梯大廈'), ('apt', '公寓 − 電梯大廈')]:
            c = coef(f, v)
            res[f'type_gap_{v}_{y}'] = c
            rows.append({'區塊': '(a) 同鄉鎮同季的建物類別差距', '變數': vl, '被解釋變數': lab, '係數': fmt(c['b']), '標準誤': fmt(c['se']),
                         'p 值（縣市群聚）': fmt(c['p'], 4), '觀察值': c['N']})
    qq = q.dropna(subset=['lninc', 'fr_z'])
    for y, lab in [('ltv_weighted', '核貸成數（百分點）'), ('rate_bp', '利率（基點）')]:
        for ex, (z, zl) in EXPO.items():
            f = pf.feols(f'{y} ~ lninc + {z} + lnhh | county^period', data=qq, vcov={'CRV1': 'unit'})
            fc = pf.feols(f'{y} ~ lninc + {z} + lnhh | county^period', data=qq, vcov={'CRV1': 'county'})
            ci, cz = coef(f, 'lninc'), coef(f, z)
            res[f'town_{ex}_{y}'] = {'income': ci, 'flood': cz, 'income_p_county': coef(fc, 'lninc')['p'], 'flood_p_county': coef(fc, z)['p']}
            if ex == 'land':
                rows.append({'區塊': '(b) 同縣市同季的鄉鎮間比較（表五）', '變數': '所得每高 10%', '被解釋變數': lab,
                             '係數': fmt(ci['b'] * np.log(1.1)), '標準誤': fmt(ci['se'] * np.log(1.1)), 'p 值（鄉鎮群聚）': fmt(ci['p'], 4),
                             'p 值（縣市群聚）': fmt(coef(fc, 'lninc')['p'], 4), '觀察值': ci['N']})
            rows.append({'區塊': '(b) 同縣市同季的鄉鎮間比較（表五）', '變數': f'淹水潛勢每高 1 SD：{zl}', '被解釋變數': lab,
                         '係數': fmt(cz['b']), '標準誤': fmt(cz['se']), 'p 值（鄉鎮群聚）': fmt(cz['p'], 4),
                         'p 值（縣市群聚）': fmt(coef(fc, z)['p'], 4), '觀察值': cz['N']})
    pd.DataFrame(rows).to_csv(os.path.join(TAB, 'table11_positive_controls.csv'), index=False, encoding='utf-8-sig')
    OUT['positive_controls'] = res


# ---------- 2–3. 事前定價（三種房型）與縣市層級推論 ----------
def exante(d):
    x = d[(d.masked == 0) & d.type_code.isin(['01', '02', '05'])].dropna(subset=list(Y3) + ['lninc_z']).copy()
    ctrl = []
    for v in ['lninc_z', 'lnhh_z']:
        for m in ['landed', 'apt']:
            x[f'{v}_{m}'] = x[v] * x[m]
            ctrl.append(f'{v}_{m}')
    PERM_TYPE.update({'e_l': 'landed', 'e_a': 'apt'})
    rows, res = [], {}
    for ex, (z, zl) in EXPO.items():
        x['e_l'] = x[z] * x['landed']
        x['e_a'] = x[z] * x['apt']
        for cv, cl_lab in [([], '無'), (ctrl, '所得、戶數 × 房型')]:
            cols = ['e_l', 'e_a'] + cv
            ri, _ = ri_p(x, z, ['e_l', 'e_a'], cv, list(Y3), ['e_l', 'e_a'])
            for yi, (y, ylab) in enumerate(Y3.items()):
                rhs = ' + '.join(cols)
                f = pf.feols(f'{y} ~ {rhs} | fe1 + fe2', data=x, vcov={'CRV1': 'unit'})
                fc = pf.feols(f'{y} ~ {rhs} | fe1 + fe2', data=x, vcov={'CRV1': 'county'})
                yt, Xt, cl = fwl(x, y, cols)
                for j, (v, vl) in enumerate([('e_l', '透天厝'), ('e_a', '公寓')]):
                    c = coef(f, v)
                    bf, _ = cr_t(yt, Xt, cl, j)
                    assert abs(bf[j] - c['b']) < 1e-6 * max(1, abs(c['b'])), (bf[j], c['b'])
                    c.update({'p_county': coef(fc, v)['p'], 'p_wcb': wcb_p(yt, Xt, cl, j), 'p_ri': float(ri[j, yi]),
                              'lo_county': coef(fc, v)['lo'], 'hi_county': coef(fc, v)['hi']})
                    res[f'{ex}|{cl_lab}|{v}|{y}'] = c
                    rows.append({'淹水指標': zl, '鄉鎮特性控制': cl_lab, '房型（相對電梯大廈）': vl, '被解釋變數': ylab,
                                 '係數（每 1 SD）': fmt(c['b']), '標準誤（鄉鎮群聚）': fmt(c['se']), 'p：鄉鎮群聚': fmt(c['p'], 4),
                                 'p：縣市群聚': fmt(c['p_county'], 4), 'p：縣市野生群聚拔靴': fmt(c['p_wcb'], 4),
                                 'p：縣市內隨機化': fmt(c['p_ri'], 4), '觀察值': c['N']})
        print('  事前定價完成：', zl, flush=True)
    t = pd.DataFrame(rows)
    t.to_csv(os.path.join(TAB, 'table12_exante_inference.csv'), index=False, encoding='utf-8-sig')
    ps = t[['p：縣市野生群聚拔靴']].values.ravel().astype(float)
    OUT['exante'] = res
    OUT['exante_n_tests'] = int(len(ps))
    OUT['exante_n_wcb_p05'] = int((ps < 0.05).sum())
    # 偽發現率（Benjamini–Hochberg）：最小調整後 p 值
    o = np.sort(ps)
    adj = np.minimum.accumulate((o * len(o) / np.arange(1, len(o) + 1))[::-1])[::-1]
    OUT['exante_bh_min_q'] = float(adj.min())
    # 係數圖
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6))
    for ax, (y, ylab) in zip(axes, Y3.items()):
        for k, (ex, (z, zl)) in enumerate(EXPO.items()):
            for m, (v, col) in enumerate([('e_l', '#2F5496'), ('e_a', '#C0504D')]):
                c = res[f'{ex}|所得、戶數 × 房型|{v}|{y}']
                yy = k + (m - 0.5) * 0.25
                ax.errorbar(c['b'], yy, xerr=[[c['b'] - c['lo_county']], [c['hi_county'] - c['b']]], fmt='o', color=col, ms=4,
                            capsize=2, label=('透天厝' if v == 'e_l' else '公寓') if k == 0 else None)
        ax.axvline(0, color='grey', lw=0.8)
        ax.set_yticks(range(3))
        ax.set_yticklabels([zl for _, (z, zl) in EXPO.items()] if y == 'ltv_weighted' else [''] * 3, fontsize=8)
        ax.set_title(ylab, fontsize=10)
        ax.invert_yaxis()
    axes[0].legend(fontsize=8, loc='lower left')
    fig.text(0.5, 0.01, '淹水潛勢每高 1 個標準差的差距（相對電梯大廈；95% 信賴區間以縣市為群聚）', ha='center', fontsize=9)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(os.path.join(FIG, 'fig6_exante_coefficients.png'), dpi=200)
    plt.close(fig)
    return x


# ---------- 4–6. 深淺水競賽、學習檢定、所得異質性 ----------
def depth_learning_income(d):
    rows, res = [], {}

    def run(block, lab, data, cols, targets, ys=Y3):
        out = {}
        for y, ylab in ys.items():
            dd = data.dropna(subset=[y])
            rhs = ' + '.join(cols)
            f = pf.feols(f'{y} ~ {rhs} | fe1 + fe2', data=dd, vcov={'CRV1': 'unit'})
            fc = pf.feols(f'{y} ~ {rhs} | fe1 + fe2', data=dd, vcov={'CRV1': 'county'})
            yt, Xt, cl = fwl(dd, y, cols)
            for v, vl in targets:
                c = coef(f, v)
                c.update({'p_county': coef(fc, v)['p'], 'p_wcb': wcb_p(yt, Xt, cl, cols.index(v))})
                out[f'{v}|{y}'] = c
                rows.append({'區塊': block, '設定': lab, '變數': vl, '被解釋變數': ylab, '係數': fmt(c['b']), '標準誤': fmt(c['se']),
                             'p：鄉鎮群聚': fmt(c['p'], 4), 'p：縣市群聚': fmt(c['p_county'], 4), 'p：縣市野生群聚拔靴': fmt(c['p_wcb'], 4),
                             '觀察值': c['N']})
        res[f'{block}|{lab}'] = out

    x = d[(d.masked == 0) & d.type_code.isin(['01', '02', '05'])].copy()
    for z, m in [('shallow_z', 'sh'), ('frhh10_z', 'dp')]:
        x[f'{m}_l'] = x[z] * x['landed']
        x[f'{m}_a'] = x[z] * x['apt']
    run('1. 深淺水競賽（兩者同時放入）', '戶數加權，500 mm', x, ['sh_l', 'dp_l', 'sh_a', 'dp_a'],
        [('sh_l', '淺水 0.5–1 m × 透天厝'), ('dp_l', '深水 ≥1 m × 透天厝'), ('sh_a', '淺水 × 公寓'), ('dp_a', '深水 × 公寓')])
    print('  深淺水競賽完成', flush=True)

    # 學習檢定（透天厝 vs 電梯大廈，與模型一相同）
    b = d[(d.masked == 0) & d.type_code.isin(['02', '05'])].copy()
    for z, zl in [('frhh_z', '戶數加權 ≥0.5 m'), ('frhh10_z', '戶數加權 ≥1 m')]:
        for lab, lo, hi, et, hit_year, sub in [('真實事件 2024Q3（2019Q1–2026Q2）', est.START_T, est.LAST_T, est.EVENT_T, 2024, None),
                                              ('假事件 2022Q3（2019Q1–2024Q2）', est.START_T, est.EVENT_T - 1, est.FAKE_T, 2022, None),
                                              ('2024 年零災點鄉鎮（2019Q1–2026Q2）', est.START_T, est.LAST_T, est.EVENT_T, None, 'nohit')]:
            s = b[(b.t >= lo) & (b.t <= hi)].copy()
            if sub == 'nohit':
                s = s[s['pts_rep_2024'] == 0]
            post = (s['t'] >= et).astype(int)
            s['e_l'] = s[z] * s['landed']
            s['e_lp'] = s['e_l'] * post
            cols = ['e_l', 'e_lp']
            if hit_year:
                s['h_lp'] = (s[f'pts_rep_{hit_year}'] >= est.HIT_K).astype(int) * s['landed'] * post
                cols.append('h_lp')
            run('2. 學習檢定：淹水潛勢 × 透天厝 × 事件後', f'{zl}｜{lab}', s, cols, [('e_lp', '斜率變動（事件後 − 事件前）')])
    print('  學習檢定完成', flush=True)

    # 所得異質性
    for lab, sub in [('低所得鄉鎮（108 年中位數低於全國鄉鎮中位數）', 1), ('高所得鄉鎮', 0)]:
        s = b[b['low_inc'] == sub].copy()
        for z, zl in [('frhh_z', '≥0.5 m'), ('frhh10_z', '≥1 m')]:
            s['e_l'] = s[z] * s['landed']
            run('3. 所得異質性：戶數加權淹水潛勢 × 透天厝', f'{lab}｜{zl}', s, ['e_l'], [('e_l', '淹水潛勢 × 透天厝')])
    print('  所得異質性完成', flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(TAB, 'table13_depth_learning_income.csv'), index=False, encoding='utf-8-sig')
    OUT['depth_learning_income'] = res


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    d, q = prep()
    positive_controls(d, q); print('正向對照完成', flush=True)
    exante(d); print('事前定價與縣市層級推論完成', flush=True)
    depth_learning_income(d); print('深淺水、學習檢定、所得異質性完成', flush=True)
    sp = os.path.join(ROOT, 'output', 'results_summary.json')
    s = json.load(open(sp, encoding='utf-8'))
    s['ext'] = OUT
    json.dump(s, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    print('輸出完成：table11–13、fig6、results_summary.json［ext］')


if __name__ == '__main__':
    main()
