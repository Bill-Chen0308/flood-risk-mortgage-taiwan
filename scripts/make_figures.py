"""報告用圖表（印刷版）：從 output/results_summary.json、output/tables/*.csv 與鄉鎮界重畫報告的圖 1–5 與附錄圖 B1、B2。

以報告中的實際寬度作圖（報告版面為 Letter、左右邊界 3.17 cm，文字寬 15.2 cm），字級 8–9.5 pt、300 dpi，
放進 Word 後不再縮放，印出來的字級就是這裡設定的字級。另存同名向量 PDF，供 PDF 版報告替換點陣圖。估計程式（04、04b、04c、05）存下的同名草圖會被本程式覆寫；
build_report.py 開頭會自動執行本程式。

  圖 1 fig0_framework.png              研究架構：研究問題、命題、模型與結果章節的對應（文字圖）
  圖 2 fig9_lgd_theory.png             零損失成數上限：三種房型的違約損失率（json：calibration；table7_calibration.csv）
  圖 3 fig1_flood_risk_map.png          各鄉鎮淹水潛勢地圖（data/processed/town_flood_risk.csv）
  圖 4 fig5_event_study_stacked.png     堆疊事件研究：授信條件（json：model_b_stacked.event）
  圖 5 fig8_two_prices.png              兩種價格與尾端曝險（table7_calibration.csv）
  圖 B1 fig6_exante_coefficients.png    事前定價係數（json：ext.exante），附錄
  圖 B2 fig7_price_event_study.png      堆疊事件研究：房價（json：prices.post_flood.event），附錄
"""
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
FIG = os.path.join(ROOT, 'output', 'figures')
TAB = os.path.join(ROOT, 'output', 'tables')
PROC = os.path.join(ROOT, 'data', 'processed')
CM = 1 / 2.54
DPI = 300
TEXT_W = 15.2  # 報告文字寬（cm）
# 各圖在報告中的寬、高（cm）；build_report.py 依此放圖，不再縮放
SIZE = {'fig0': (TEXT_W, 7.6), 'fig9': (TEXT_W, 5.0), 'fig1': (8.0, 8.2), 'fig6': (TEXT_W, 5.4), 'fig5': (TEXT_W, 9.4), 'fig7': (TEXT_W, 5.5), 'fig8': (TEXT_W, 5.5)}
# 報告中出現的順序（pdf_vector_figures.py 依此把 PDF 內的點陣圖換成向量圖）
REPORT_ORDER = ['fig0_framework', 'fig9_lgd_theory', 'fig1_flood_risk_map', 'fig5_event_study_stacked', 'fig8_two_prices',
                'fig6_exante_coefficients', 'fig7_price_event_study']
BLUE, RED, GREY, LIGHT = '#2F5496', '#C0504D', '#7F7F7F', '#BFBFBF'


def style():
    plt.rcParams.update({
        # 與正文一致：英數字 Times New Roman，中文（Times New Roman 沒有的字）自動改用標楷體（DFKai-SB）
        'font.family': ['Times New Roman', 'DFKai-SB'],
        'axes.unicode_minus': True,  # 負號用 −（U+2212），與正文相同
        'font.size': 9, 'axes.titlesize': 9.5, 'axes.labelsize': 9, 'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5,
        'legend.fontsize': 8.5, 'legend.frameon': False,
        'axes.linewidth': 0.6, 'xtick.major.width': 0.6, 'ytick.major.width': 0.6, 'xtick.major.size': 2.5,
        'ytick.major.size': 2.5, 'lines.linewidth': 1.0, 'axes.spines.top': False, 'axes.spines.right': False,
        'figure.dpi': DPI, 'savefig.dpi': DPI, 'pdf.fonttype': 42,  # PDF 內嵌 TrueType 字型（子集）
    })


def new(key, nrows=1, ncols=1, **kw):
    w, h = SIZE[key]
    return plt.subplots(nrows, ncols, figsize=(w * CM, h * CM), layout='constrained', **kw)


def save(fig, name):
    """PNG 放進 Word；同名 PDF（向量）供 pdf_vector_figures.py 替換 PDF 版報告中的圖。"""
    fig.savefig(os.path.join(FIG, name), dpi=DPI, metadata={'Software': None})
    fig.savefig(os.path.join(FIG, name[:-4] + '.pdf'), metadata={'Creator': None, 'Producer': None, 'CreationDate': None})
    plt.close(fig)


def fig1_map():
    import geopandas as gpd
    from shapely.geometry import box
    town = gpd.read_file('zip://' + os.path.join(ROOT, 'data', 'raw', 'gis', 'town_boundary.zip') + '!TOWN_MOI_1140318.shp').to_crs(3826)
    fr = pd.read_csv(os.path.join(PROC, 'town_flood_risk.csv'), dtype={'towncode': str})
    m = town.merge(fr, left_on='TOWNCODE', right_on='towncode')
    m = m[~m.COUNTYNAME.isin(['金門縣', '連江縣'])]  # 只畫臺灣本島與澎湖
    m['pct'] = m['share_d05_500'] * 100
    # 印在 8 cm 寬時 1 mm 約 5 km：邊界簡化到 80 m 肉眼看不出差別，向量 PDF 由約 9 MB 降到數百 KB
    # 縣市界先以原始邊界合併再簡化，避免簡化後的鄉鎮之間留下細縫、合併出虛線狀的內部界線
    county = m[['COUNTYNAME', 'geometry']].dissolve('COUNTYNAME')
    county['geometry'] = county.geometry.simplify(80, preserve_topology=True)
    m['geometry'] = m.geometry.simplify(80, preserve_topology=True)
    fig, ax = new('fig1')
    vmax = float(np.ceil(m['pct'].max() / 5) * 5)
    m.plot(column='pct', cmap='Blues', vmin=0, vmax=vmax, linewidth=0.15, edgecolor='#C8C8C8', ax=ax)
    county.boundary.plot(ax=ax, color='#808080', linewidth=0.35)
    # 高雄市旗津區包含東沙、南沙等遠方島嶼，固定顯示範圍為臺灣本島與澎湖
    xmin, ymin, xmax, ymax = gpd.GeoSeries([box(119.3, 21.85, 122.1, 25.35)], crs=4326).to_crs(3826).total_bounds
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_axis_off()
    sm = plt.cm.ScalarMappable(cmap='Blues', norm=plt.Normalize(0, vmax))
    cb = fig.colorbar(sm, ax=ax, shrink=0.75, aspect=22, pad=0.01)
    cb.set_label('淹水 0.5 公尺以上的面積比例（%）', fontsize=8.5)
    cb.ax.tick_params(labelsize=8, width=0.5, length=2)
    cb.outline.set_linewidth(0.5)
    save(fig, 'fig1_flood_risk_map.png')


def fig6_exante(S):
    res = S['ext']['exante']
    ys = {'ltv_weighted': '核貸成數（百分點）', 'appraisal_to_price': '鑑估成數（百分點）', 'rate_bp': '利率（基點）'}
    ex = {'land': '面積比例\n（原始指標）', 'hh': '戶數加權\n≥0.5 m', 'deep': '戶數加權\n≥1 m（深水）'}
    fig, axes = new('fig6', 1, 3, sharey=True)
    for ax, (y, ylab) in zip(axes, ys.items()):
        for k, e in enumerate(ex):
            for j, (v, col, lab) in enumerate([('e_l', BLUE, '透天厝'), ('e_a', RED, '公寓')]):
                c = res[f'{e}|所得、戶數 × 房型|{v}|{y}']
                yy = k + (j - 0.5) * 0.3
                ax.errorbar(c['b'], yy, xerr=[[c['b'] - c['lo_county']], [c['hi_county'] - c['b']]], fmt='o', color=col, ms=3.2,
                            elinewidth=0.9, capsize=1.8, capthick=0.8, label=lab if (k == 0 and ax is axes[0]) else None)
        ax.axvline(0, color=GREY, lw=0.6, zorder=0)
        ax.set_title(ylab)
        ax.set_yticks(range(3), list(ex.values()))
        ax.tick_params(axis='y', length=0)
        ax.spines['left'].set_visible(False)
    axes[0].invert_yaxis()
    fig.legend(loc='outside upper center', ncol=2, handletextpad=0.3, columnspacing=1.2)
    fig.supxlabel('淹水潛勢每高 1 個標準差的差距（相對電梯大廈）', fontsize=9)
    save(fig, 'fig6_exante_coefficients.png')


def _event(ax, d, title, ylabel=None):
    k, b, lo, hi = (np.array(d[x]) for x in ['k', 'b', 'lo', 'hi'])
    ax.axhline(0, color=GREY, lw=0.6)
    ax.axvline(-0.5, color=RED, ls='--', lw=0.7)
    ax.fill_between(k, lo, hi, color=BLUE, alpha=0.15, lw=0)
    ax.plot(k, b, 'o-', color=BLUE, ms=2.6, lw=0.9)
    ax.set_xticks(range(int(k.min()), int(k.max()) + 1, 2))
    ax.set_title(title)
    if ylabel:
        ax.set_ylabel(ylabel)


def fig5_stacked(S):
    ev = S['model_b_stacked']['event']
    titles = {'ltv_weighted': '核貸成數（百分點）', 'appraisal_to_price': '鑑估成數（百分點）', 'rate': '利率（百分點）',
              'ln_n': 'ln 新增筆數'}
    fig, axes = new('fig5', 2, 2)
    for ax, (y, lab) in zip(axes.ravel(), titles.items()):
        _event(ax, ev[y], lab)
    fig.supxlabel('相對事件季的季數（基準：事件前 5–8 季平均；虛線為事件發生）', fontsize=9)
    save(fig, 'fig5_event_study_stacked.png')


def fig7_prices(S):
    ev = S['prices']['post_flood']['event']
    fig, axes = new('fig7', 1, 2)
    for ax, (lab, d) in zip(axes, ev.items()):
        _event(ax, d, lab, '單價差異（%）')
    fig.supxlabel('相對事件季的季數（基準：事件前 5–8 季平均；虛線為事件發生）', fontsize=9)
    save(fig, 'fig7_price_event_study.png')


def fig8_two_prices():
    t = pd.read_csv(os.path.join(TAB, 'table7_calibration.csv'), encoding='utf-8-sig')
    t = t[t['建物類別'] != '合計'].head(3)
    lab = t['建物類別'].tolist()
    own = t['屋主預期淹水損失（百萬元／年）'].to_numpy()
    lend = t['放款機構預期損失增加（萬元／年）'].to_numpy() / 100
    deep = t['深水範圍內貸款（億元）'].to_numpy()
    above = t['其中成數高於上限（億元）'].to_numpy()
    xx = np.arange(len(lab))
    fig, axes = new('fig8', 1, 2)
    a = axes[0]
    a.bar(xx - 0.2, own, 0.38, color=BLUE, label='屋主預期淹水損失')
    a.bar(xx + 0.2, lend, 0.38, color=RED, label='放款機構預期損失增加')
    for i in xx:
        a.text(i - 0.2, own[i], f'{own[i]:.1f}', ha='center', va='bottom', fontsize=8)
        a.text(i + 0.2, lend[i], f'{lend[i]:.2f}', ha='center', va='bottom', fontsize=8, color=RED)
    a.set_xticks(xx, lab)
    a.set_ylabel('百萬元／年')
    a.set_ylim(0, own.max() * 1.18)
    a.set_title('兩種價格：每年預期淹水損失')
    a.legend(loc='upper right')
    b = axes[1]
    b.bar(xx, deep, 0.5, color=LIGHT, label='深水（≥1 m）範圍內貸款')
    b.bar(xx, above, 0.5, color=RED, label='其中成數高於零損失上限')
    for i in xx:
        b.text(i, deep[i], f'{deep[i]:.1f}', ha='center', va='bottom', fontsize=8)
        if above[i] >= 1:
            b.text(i, above[i] / 2, f'{above[i]:.1f}', ha='center', va='center', fontsize=8, color='white')
    b.set_xticks(xx, lab)
    b.set_ylabel('億元')
    b.set_ylim(0, deep.max() * 1.18)
    b.set_title('尾端曝險：深水區的 2025 年新增房貸')
    b.legend(loc='upper left')
    save(fig, 'fig8_two_prices.png')


def fig0_framework(S):
    """研究架構圖：每一列是一個研究問題，依序對應理論命題、實證模型與結果章節（座標單位為 cm）。"""
    from matplotlib.patches import FancyBboxPatch
    W, H = SIZE['fig0']
    fig = plt.figure(figsize=(W * CM, H * CM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_axis_off()
    cols = [(0.05, 3.3), (3.75, 3.0), (7.15, 6.1), (13.65, 1.5)]  # (左緣, 寬)
    heads = ['研究問題（1.1）', '理論命題（2.1）', '實證模型與資料（2.2、2.4）', '結果']
    fills = ['white', '#F2F2F2', '#DCE6F2', 'white']
    edges = [GREY, GREY, BLUE, GREY]
    n_pl = f'{S["prices"]["n_used"] / 1e4:.0f}'
    rows = [
        ['(1) 事前定價\n淹水潛勢較高的地區，\n房貸條件是否較差？', 'P1 利率較高\nP2 成數較低\nP3 透天厝反應最大',
         '模型一　三重差分（式 3）\n同鄉鎮同季，透天厝、公寓相對電梯大廈\n的條件差距 × 淹水潛勢\n資料：聯徵鄉鎮 × 房型 × 季，2009–2026', '3.2 節'],
        ['(2) 事後反應\n洪災後受災地區是否\n收緊或重新定價？', 'P4 洪災後\n更新淹水機率，\n重新定價',
         '模型二　堆疊差異中之差異（式 4）\n2021、2023、2024、2025 年四次洪災，\n受災相對未受災鄉鎮的事件前後變化\n資料：聯徵＋國科會淹水災點', '3.3 節'],
        ['(3) 擔保品價值\n房價本身是否反映\n淹水風險？', 'P1–P3 的前提：\n淹水風險使\n擔保品價值下降',
         f'模型三　房價的三種比較\n同鄉鎮房型比較、同房型一樓相對樓上、\n洪災前後的房價變化\n資料：實價登錄約 {n_pl} 萬筆', '3.4 節'],
        ['(4) 損失與承擔\n不加價是否理性？\n損失由誰承擔？', 'P5 成數低於\n零損失上限時，\n放款機構不加價',
         '理論校準與壓力測試\n2025 年實際成數代入式 (1)(2)，估算\n屋主與放款機構的預期損失與尾端曝險\n情境：擔保品折價、350／650 mm 降雨', '3.5 節'],
    ]

    def box(x, y, w, h, text, fc='white', ec=GREY, bold=False, size=7.5):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.12', fc=fc, ec=ec, lw=0.6))
        ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=size, linespacing=1.3,
                fontweight='bold' if bold else 'normal')

    def arrow(x0, x1, y0, y1=None):
        ax.annotate('', xy=(x1, y0 if y1 is None else y1), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle='-|>', lw=0.7, color=GREY, mutation_scale=7, shrinkA=0, shrinkB=0))

    top = H - 0.12
    for (x, w), h in zip(cols, heads):
        ax.text(x + w / 2, top - 0.22, h, ha='center', va='center', fontsize=8.5, fontweight='bold')
    rh, gap = 1.42, 0.16
    y = top - 0.5
    for r in rows:
        y -= rh
        for k, ((x, w), txt) in enumerate(zip(cols, r)):
            box(x, y, w, rh, txt, fills[k], edges[k], bold=(k == 3), size=8 if k == 3 else 7.5)
            if k < 3:
                arrow(x + w + 0.04, cols[k + 1][0] - 0.04, y + rh / 2)
        y -= gap
    bh = 0.62
    yb = 0.06
    box(cols[0][0], yb, cols[1][0] + cols[1][1] - cols[0][0], bh, '3.1 節　正向對照：同一設計能測到房型與所得的定價', 'white', GREY)
    box(cols[2][0], yb, cols[3][0] + cols[3][1] - cols[2][0], bh, '3.6 節　比較三個模型與校準　→　第 4 節　結論與政策建議', '#DCE6F2', BLUE)
    arrow(cols[3][0] + cols[3][1] / 2, cols[3][0] + cols[3][1] / 2, y + gap - 0.02, yb + bh + 0.02)
    save(fig, 'fig0_framework.png')


def fig9_lgd(S):
    """式 (1) 的違約損失率與核貸成數：淺水、深水兩種情境下三種房型的零損失上限，並標出 2025 年的平均成數。"""
    cal = S['calibration']
    c, dl = cal['base']['c'], cal['delta']
    t = pd.read_csv(os.path.join(TAB, 'table7_calibration.csv'), encoding='utf-8-sig').set_index('建物類別')
    types = [('透天厝', '05', BLUE, '-'), ('公寓', '01', RED, '--'), ('電梯大廈', '02', GREY, '-.')]
    th = np.linspace(50, 95, 451)
    fig, axes = new('fig9', 1, 2, sharey=True)
    for ax, s, title in zip(axes, [0, 1], ['淺水（0.5–1 公尺）', '深水（1 公尺以上）']):
        for name, code, col, ls in types:
            cap = (1 - c) * (1 - dl[code][s]) * 100
            ax.plot(th, np.maximum(0, 1 - cap / th) * 100, color=col, ls=ls, label=name)
            ltv = float(t.loc[name, '平均核貸成數 %'])
            ax.plot(ltv, max(0.0, 1 - cap / ltv) * 100, 'o', color=col, ms=3.4, zorder=3)
        ax.set_title(title)
        ax.set_xlim(50, 95)
        ax.set_xlabel('核貸成數 θ（%）')
    cap = (1 - c) * (1 - dl['05'][1]) * 100
    ltv = float(t.loc['透天厝', '平均核貸成數 %'])
    lgd = (1 - cap / ltv) * 100
    axes[1].annotate(f'透天厝平均成數 {ltv:.1f}%\nLGD = {lgd:.1f}%', xy=(ltv, lgd), xytext=(51, 23), fontsize=8,
                     arrowprops=dict(arrowstyle='-', lw=0.5, color=GREY))
    axes[1].annotate(f'零損失上限 {cap:.0f}%', xy=(cap, 0), xytext=(51, 11), fontsize=8,
                     arrowprops=dict(arrowstyle='-', lw=0.5, color=GREY))
    axes[0].set_ylabel('違約損失率 LGD（%）')
    axes[0].set_ylim(-1, 36)
    axes[0].legend(loc='upper left', handlelength=2.2)
    save(fig, 'fig9_lgd_theory.png')


def main():
    style()
    S = json.load(open(os.path.join(ROOT, 'output', 'results_summary.json'), encoding='utf-8'))
    fig0_framework(S)
    fig9_lgd(S)
    fig1_map()
    fig6_exante(S)
    fig5_stacked(S)
    fig7_prices(S)
    fig8_two_prices()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
    print('圖表已輸出至', os.path.abspath(FIG))
