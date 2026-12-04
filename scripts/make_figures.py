"""報告用圖表（印刷版）：從 output/results_summary.json、output/tables/*.csv 與鄉鎮界重畫報告的圖 1–5。

以報告中的實際寬度作圖（報告版面為 Letter、左右邊界 3.17 cm，文字寬 15.2 cm），字級 8–9.5 pt、300 dpi，
放進 Word 後不再縮放，印出來的字級就是這裡設定的字級。另存同名向量 PDF，供 PDF 版報告替換點陣圖。估計程式（04、04b、04c、05）存下的同名草圖會被本程式覆寫；
build_report.py 開頭會自動執行本程式。

  圖 1 fig1_flood_risk_map.png          各鄉鎮淹水潛勢地圖（data/processed/town_flood_risk.csv）
  圖 2 fig6_exante_coefficients.png     事前定價係數（json：ext.exante）
  圖 3 fig5_event_study_stacked.png     堆疊事件研究：授信條件（json：model_b_stacked.event）
  圖 4 fig7_price_event_study.png       堆疊事件研究：房價（json：prices.post_flood.event）
  圖 5 fig8_two_prices.png              兩種價格與尾端曝險（table7_calibration.csv）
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
SIZE = {'fig1': (8.0, 8.2), 'fig6': (TEXT_W, 5.4), 'fig5': (TEXT_W, 9.4), 'fig7': (TEXT_W, 5.5), 'fig8': (TEXT_W, 5.5)}
# 報告中出現的順序（pdf_vector_figures.py 依此把 PDF 內的點陣圖換成向量圖）
REPORT_ORDER = ['fig1_flood_risk_map', 'fig6_exante_coefficients', 'fig5_event_study_stacked', 'fig7_price_event_study',
                'fig8_two_prices']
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


def main():
    style()
    S = json.load(open(os.path.join(ROOT, 'output', 'results_summary.json'), encoding='utf-8'))
    fig1_map()
    fig6_exante(S)
    fig5_stacked(S)
    fig7_prices(S)
    fig8_two_prices()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
    print('圖表已輸出至', os.path.abspath(FIG))
