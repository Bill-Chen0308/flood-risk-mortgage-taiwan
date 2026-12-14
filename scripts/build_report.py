"""產生競賽格式的書面研究報告（docx）與 AI 工具使用聲明書，再以 Word 轉存 PDF（見 export_pdf.ps1）。

所有數字由 output/results_summary.json 與 output/tables/*.csv 讀入，重跑分析後重新執行本程式即可更新報告。
輸出：書面研究報告_淹水風險與房貸授信.docx、AI工具使用聲明書.docx（專案根目錄）
"""
import json
import math
import os
import sys

import pandas as pd
from docx.shared import Pt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report_docx import Report  # noqa: E402
import make_figures  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TAB = os.path.join(ROOT, 'output', 'tables')
FIG = os.path.join(ROOT, 'output', 'figures')
TPL = os.path.join(ROOT, '競賽文件', '書面研究報告格式範本-正文.docx')
TITLE = '淹水風險有被定價嗎？台灣房貸授信條件與洪災衝擊之實證研究'
# 研究重現資料包的匿名連結：正文不得有可辨識身分的資訊，因此不寫入個人 GitHub 網址，改由環境變數提供；
# 未設定時第 6 節改為說明不另提供連結（資料包連結為選填項目）
REPLICATION_URL = os.environ.get('REPLICATION_URL', '').strip()
COVER_TPL = os.path.join(ROOT, '競賽文件', '書面研究報告格式範本-封面.docx')
TOPIC = '金融市場信用風險管理'  # 官網公布的研究主題名稱
S = json.load(open(os.path.join(ROOT, 'output', 'results_summary.json'), encoding='utf-8'))
E, C, P = S['ext'], S['calibration'], S['prices']


def t(name):
    return pd.read_csv(os.path.join(TAB, name), encoding='utf-8-sig')


def f(x, n=2, sign=False):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return '—'
    if round(x, n) == 0:
        x = 0.0  # 避免印出 −0.00
    s = f'{x:+.{n}f}' if sign else f'{x:.{n}f}'
    return s.replace('-', '−')


def pv(p):
    return '<0.001' if p < 0.001 else f'{p:.3f}'


def bp(c):
    """模型 B' 的利率單位是百分比，轉為基點。"""
    return {k: (v * 100 if k in ('b', 'se', 'lo', 'hi') else v) for k, v in c.items()}


def numbers():
    n = {}
    pc = E['positive_controls']
    n['gap_ltv'] = pc['type_gap_landed_ltv_weighted']['b']
    n['gap_app'] = pc['type_gap_landed_appraisal_to_price']['b']
    n['gap_rate'] = pc['type_gap_landed_rate_bp']['b']
    n['gap_apt_rate'] = pc['type_gap_apt_rate_bp']['b']
    inc = pc['town_land_rate_bp']
    n['inc10'] = inc['income']['b'] * math.log(1.1)
    n['inc10_p'] = inc['income_p_county']
    n['town_flood_rate'] = inc['flood']['b']
    n['town_flood_rate_p'] = inc['flood']['p']
    n['town_hh_rate'] = pc['town_hh_rate_bp']['flood']['b']
    n['town_hh_rate_pc'] = pc['town_hh_rate_bp']['flood_p_county']
    ex = E['exante']
    n['ex'] = ex
    n['n_tests'], n['n_p05'], n['bh'] = E['exante_n_tests'], E['exante_n_wcb_p05'], E['exante_bh_min_q']
    n['sd_hh'] = E['sd']['hhshare_d05'] * 100
    n['sd_deep'] = E['sd']['hhshare_d10'] * 100
    st = S['model_b_stacked']
    n['stk'] = st
    cal = C['table']
    n['cal'] = {r['建物類別']: r for r in cal}
    return n


N = numbers()

# 正文圖表依出現順序編號；文中引用一律經 fg()／tb()，調整順序時不必逐一改字
FIGS = ['frame', 'lgd', 'map', 'event', 'two']
TABS = ['data', 'desc', 'exante', 'stack', 'price', 'compare']


def fg(k):
    return f'圖 {FIGS.index(k) + 1}'


def tb(k):
    return f'表 {TABS.index(k) + 1}'


def _pr(block, setting, var):
    tp = t('table14_house_prices.csv')
    x = tp[tp['區塊'].str.startswith(block) & (tp['設定'] == setting) & (tp['變數'] == var)]
    return x.iloc[0]


def price_texts():
    hh = _pr('1.', '戶數加權，≥0.5 m', '淹水潛勢 × 透天厝')
    dp = _pr('1.', '戶數加權，≥1 m（深水）', '淹水潛勢 × 透天厝')
    g1 = _pr('3.', '戶數加權，≥1 m（深水）', '淹水潛勢 × 一樓')
    bt = _pr('2.', '戶數加權，≥1 m（深水）', '淹水潛勢（所有房型）')
    bt5 = _pr('2.', '戶數加權，≥0.5 m', '淹水潛勢（所有房型）')
    pl = _pr('4.', '四次洪災疊加', '受災 × 事件後 × 透天厝')
    tw = _pr('5.', '四次洪災疊加', '受災 × 事件後')
    t21, t24, t25 = _pr('5.', '2021 年', '受災 × 事件後'), _pr('5.', '2024 年', '受災 × 事件後'), _pr('5.', '2025 年', '受災 × 事件後')
    imp = P['implied_delta']['1F|deep']
    txt = [
        f'模型三檢驗 P1–P3 的前提。鑑價通常以市場成交價為依據，若房價本身沒有反映淹水風險，授信條件也就難以反映。'
        f'{tb("price")} 以 {P["n_used"]:,} 筆實價登錄，在與模型一相同的設計下檢驗。同一鄉鎮同一季內，淹水曝險每高一個標準差，透天厝相對電梯大廈的單價差異為 '
        f'{f(hh["約當 %"], 1, True)}%（野生拔靴 p = {pv(float(hh["p：縣市野生群聚拔靴"]))}），深水指標為 {f(dp["約當 %"], 1, True)}%，沒有折價。'
        f'一樓相對樓上的設計直接比較同一房型中暴露與未暴露於淹水的單位：深水曝險每高一個標準差，一樓單價低 {f(-g1["約當 %"], 2)}%'
        f'（鄉鎮群聚 p = {pv(g1["p：鄉鎮群聚"])}，縣市群聚 p = {pv(g1["p：縣市群聚"])}），方向符合資本化但不顯著；換算為整戶位於深水範圍約 '
        f'{f(imp["b_per_unit_share"] * 100, 0)}%，與校準的 δ₂ 同一量級，但信賴區間（{f(imp["lo"] * 100, 0)}% 至 {f(imp["hi"] * 100, 0, True)}%）太寬，無法精確估計 δ。唯一顯著的是鄉鎮間比較：控制所得與戶數後，同縣市、同房型、同季內，深水家戶比例每高一個標準差的鄉鎮單價低 '
        f'{f(-bt["約當 %"], 1)}%（縣市群聚 p = {pv(bt["p：縣市群聚"])}）；但此設計無法排除深水鄉鎮的區位與公共設施差異，0.5 公尺以上的指標也沒有折價'
        f'（{f(bt5["約當 %"], 1, True)}%）。',
        f'洪災後的房價也沒有下跌（附錄圖 B2）。四次洪災疊加後，受災鄉鎮透天厝相對電梯大廈的單價變動 {f(pl["約當 %"], 1, True)}%（p = {pv(pl["p：鄉鎮群聚"])}）；'
        f'鄉鎮層級所有房型的單價反而相對上升 {f(tw["約當 %"], 1)}%（p = {pv(tw["p：鄉鎮群聚"])}），主要來自 2021 年（{f(t21["約當 %"], 1, True)}%）與 '
        f'2025 年（{f(t25["約當 %"], 1, True)}%）事件，且集中在事件後第 5 季以後，較可能反映同期區域房市的漲勢；2024 年凱米與康芮颱風後為 '
        f'{f(t24["約當 %"], 2, True)}%。房價與授信的結果一致：鑑估成數（鑑估值 ÷ 成交價）沒有反應，可能是因為成交價與鑑估值都沒有計入淹水風險。'
        f'若日後資訊揭露或保險制度改變，使市場開始反映淹水風險，既有擔保品的價值也須重新評估。',
    ]
    abstract = '同鄉鎮內的房價也沒有淹水折價。'
    concl = ('第三，模型三顯示，擔保品價值本身也幾乎沒有反映淹水風險：同鄉鎮內透天厝與一樓住宅沒有顯著的淹水折價，洪災後房價也未下跌，'
             '只有深水比例高的鄉鎮整體房價較低；鑑價以成交價為基礎，鑑估成數因此也沒有淹水折價。')
    return txt, abstract, concl


PRICE_TEXT, PRICE_ABSTRACT, PRICE_CONCLUSION = price_texts()


def exk(ex, v, y, ctrl='所得、戶數 × 房型'):
    return N['ex'][f'{ex}|{ctrl}|{v}|{y}']



# =====================================================================
def abstract(R):
    cal = N['cal']
    land = exk('land', 'e_l', 'ltv_weighted')
    R.heading(TITLE, 0)
    R.para('摘要', size=14, bold=True, align='center', indent=False)
    R.para(
        f'本研究只使用公開資料，結合聯徵中心 2009–2026 年鄉鎮×建物類別×季的新增房貸、以村里戶數加權的淹水潛勢、'
        f'2021–2025 年淹水災點與約 {P["n_used"] / 1e4:.0f} 萬筆實價登錄，檢驗淹水風險是否反映在房貸條件與擔保品價值。'
        f'同鄉鎮同季的三重差分能偵測到建物類別與所得的定價，但淹水潛勢每高一個標準差，透天厝核貸成數僅低約 {f(-land["b"], 2)} 個百分點、'
        f'利率差異不到 1 個基點；四次洪災後未見授信收縮或重新定價，{PRICE_ABSTRACT}'
        f'理論校準顯示，放款機構因淹水增加的預期損失每年約 {C["lender_total_wan"]:.0f} 萬元，屋主約 {C["owner_total_m"] / 100:.1f} 億元；'
        f'風險集中在深水區、成數高於零損失上限的透天厝貸款（約 {cal["透天厝"]["其中成數高於上限（億元）"]:.0f} 億元）。'
        f'據此建議聯徵中心按季發布鄉鎮淹水授信指標，金融機構將 1 公尺以上的淹水深度納入透天厝的鑑價與成數標準，'
        f'監理機關的氣候情境分析則聚焦深水、違約與房價下跌同時發生的尾端情境。', size=12)
    R.para('關鍵詞：實體氣候風險、房貸授信、擔保品價值、三重差分、堆疊差異中之差異、氣候壓力測試', size=12, indent=False)


# =====================================================================
def intro(R):
    R.heading('1. 問題定義', 1)
    R.heading('1.1 研究動機與問題', 2)
    R.para('台灣每年面臨颱風與豪雨威脅，2024 年凱米颱風（7 月下旬）與康芮颱風（10 月底）即在高雄、臺南等地造成大範圍淹水。'
           '洪災影響房貸信用風險的管道有二：一是借款人所得中斷與修繕支出，提高違約機率（PD）；二是房屋毀損與「易淹水」的區位標籤，'
           '降低擔保品價值並提高違約損失率（LGD）。聯徵中心在本競賽說明會指出，氣候的實體與轉型風險已實質影響還款能力，'
           '金管會亦要求本國銀行辦理氣候變遷情境分析；然而台灣的放款機構是否把淹水風險反映在授信條件上，目前缺乏全國性的實證證據。')
    R.para(f'本研究回答四個問題，依序對應第 3 節的三個實證模型與理論校準（研究架構見{fg("frame")}）：'
           '（1）事前定價：淹水潛勢較高的鄉鎮，房貸核貸成數、鑑估成數是否較低、利率是否較高？（模型一）'
           '（2）事後反應：洪災發生後，受災地區的授信是否收緊？未受災但同樣高風險的地區是否被重新定價？（模型二）'
           '（3）擔保品價值：房價本身是否已反映淹水風險？（模型三）'
           '（4）損失與承擔：若放款機構未對淹水加價，是否與理性決策一致？淹水損失由誰承擔，尾端風險落在何處？（理論校準）')
    R.figure(os.path.join(FIG, 'fig0_framework.png'), '研究架構：研究問題、理論命題、實證模型與結果的對應', width_cm=make_figures.SIZE['fig0'][0],
             label=fg('frame'))
    R.para('識別策略的核心是建物類別的差異：洪水對地面型的透天厝衝擊遠大於高樓層的電梯大廈。在同一鄉鎮、同一季內比較兩者，'
           '可以用「鄉鎮 × 季」固定效果吸收地方需求、景氣與災害的共同衝擊，只留下與擔保品受災程度相關的差異。三個實證模型都以這個比較為基礎。')
    R.para('本研究的貢獻有四。第一，全部使用政府開放資料與聯徵公開查詢統計，結果可完整重現（' + ('第 6 節、' if REPLICATION_URL else '') + '附錄 E）；淹水曝險以村里戶數加權，'
           '反映住宅實際所在位置。第二，以正向對照、縣市層級的野生群聚拔靴法、縣市內隨機化推論與多重檢定校正評估證據強度，'
           '降低空間相關造成誤判的可能。第三，以實價登錄檢驗擔保品價值是否反映淹水風險。第四，把理論模型代入實際資料，'
           '分別估算屋主與放款機構的預期損失，並據以設計聯徵中心可按季發布的鄉鎮淹水授信指標與壓力測試。')


def literature(R):
    R.heading('1.2 文獻回顧與本研究定位', 2)
    R.para('在不動產價格方面，Bernstein, Gustafson, and Lewis (2019) 發現暴露於海平面上升風險的房屋售價較低；'
           'Baldauf, Garlappi, and Yannelis (2020) 指出折價程度取決於當地居民對氣候變遷的信念；Bakkensen and Barrage (2022) 以信念異質性解釋'
           '沿海房價對淹水風險反應不足。洪災事件本身也會影響房價：Ortega and Taṣpınar (2018) 發現珊迪颶風後紐約洪水區房價出現持久折價，受損房屋則先大跌再部分回升；'
           'Atreya, Ferreira, and Kriesel (2013) 則發現洪災後的折價隨時間消退。')
    R.para('在房貸授信方面，Nguyen, Ongena, Qi, and Sila (2022) 發現美國海平面上升風險較高地區的長期房貸利率較高，短期貸款則否；'
           'Keys and Mulder (2020) 觀察到佛州高風險沿海地區的交易量相對下滑，房貸與現金購屋同步減少，作者歸因於買方需求轉弱。災後授信的結論分歧：Cortés and Strahan (2017) 發現跨市場經營的銀行在災後'
           '把資金移往受災地區；Garbarino and Guin (2021) 以英格蘭資料指出，'
           '洪災後放款機構的鑑價未反映當地房價下跌，也未調整利率或貸款金額；Gallagher and Hartley (2017) 發現卡崔娜颶風對家庭信用的衝擊輕微且短暫，屋主多以洪水保險理賠償還房貸。'
           '依 Stiglitz and Weiss (1981) 的信用配給理論，資訊不對稱下放款機構可能直接限制授信，而不是提高利率或擔保要求，因此本研究同時檢驗價格與非價格條件。')
    R.para('既有文獻多以美國或英國的個別貸款資料為主，且集中於海平面上升等長期風險。台灣的洪災以颱風豪雨為主，'
           '透天厝與高樓層住宅並存，適合檢驗擔保品受災程度這一管道。方法上，多事件的堆疊差異中之差異參考 Cengiz, Dube, Lindner, and Zipperer (2019)，'
           '以避免交錯處理時點造成的偏誤；少數群聚下的推論採 Cameron, Gelbach, and Miller (2008) 與 Webb (2023) 的野生群聚拔靴法。')


def method(R):
    R.heading('2. 執行方法與資料說明', 1)
    R.heading('2.1 理論架構', 2)
    R.para('放款機構承作房貸時，損失取決於兩件事：借款人是否違約，以及違約後處分房屋能收回多少。淹水同時影響兩者：所得中斷與修繕支出提高違約機率，'
           '房屋毀損則降低擔保品價值。不過，只要處分受損房屋的所得仍足以清償貸款，借款人即使違約，放款機構也沒有損失，淹水的損失便由屋主承擔。'
           '以下模型把這個想法寫成可檢驗的命題。')
    R.para('考慮一期房貸模型。借款人以價值 V 的房屋擔保借款 L = θV（θ 為核貸成數）。鄉鎮 i 每年發生淹水 0.5–1 公尺與 1 公尺以上（以下稱淺水與深水，s = 1, 2）'
           '的機率分別為 q₁、q₂；無淹水時違約機率為 π₀，淹水時為 π₁ > π₀；淹水使擔保品價值降為 (1 − δₛ)V，δₛ 依深度與建物類別而異；'
           '處分成本比例為 c，市場完全競爭。違約損失率與因淹水增加的預期損失為：', keep=True)
    R.equation('LGDₛ(θ) = max{0, 1 − (1 − c)(1 − δₛ)/θ}', 1)
    R.equation('ΔEL = Σₛ qₛ[π₁·LGDₛ(θ) − π₀·LGD₀(θ)]，　D = Σₛ qₛ δₛ', 2)
    lt, le = N['cal']['透天厝'], N['cal']['電梯大廈']
    lgd_t = (1 - lt['深水零損失成數上限 %'] / lt['平均核貸成數 %']) * 100
    R.para(f'ΔEL 是放款機構因淹水增加的預期損失，也就是完全競爭下的公平利率加價；D 是屋主每年的預期淹水損失，相當於完整洪水保險的公平保費。'
           f'式 (1) 的關鍵是零損失成數上限 θ̄ₛ = (1 − c)(1 − δₛ)：成數低於 θ̄ₛ 時，處分淹水後的房屋仍足以清償貸款，LGDₛ = 0。'
           f'以本文的校準參數為例（c = {C["base"]["c"] * 100:.0f}%，深水的 δ 透天厝 {C["delta"]["05"][1] * 100:.0f}%、電梯大廈 {C["delta"]["02"][1] * 100:.0f}%），'
           f'透天厝的 θ̄ 為 {lt["深水零損失成數上限 %"]:.0f}%，低於 2025 年透天厝 {lt["平均核貸成數 %"]:.1f}% 的平均成數，深水淹水又違約時，每 100 元貸款約損失 '
           f'{lgd_t:.0f} 元；電梯大廈的 θ̄ 為 {le["深水零損失成數上限 %"]:.1f}%，高於其 {le["平均核貸成數 %"]:.1f}% 的平均成數，淹水即使造成違約也沒有損失（{fg("lgd")}）。'
           f'因此屋主的預期損失 D 可能很大，放款機構的 ΔEL 卻很小。')
    R.figure(os.path.join(FIG, 'fig9_lgd_theory.png'), '零損失成數上限：淹水時三種建物類別的違約損失率', width_cm=make_figures.SIZE['fig9'][0], label=fg('lgd'),
             note=f'說明：依式 (1)，c = {C["base"]["c"] * 100:.0f}%；擔保品損失 δ（淺水／深水）透天厝 15%／30%、公寓 8%／15%、電梯大廈 2%／4%。'
                  f'圓點為 2025 年各房型新增房貸的平均核貸成數。')
    R.para('模型給出五個命題（證明見附錄 A）。P1：淹水機率越高，公平利率越高。P2：若放款機構以預期損失上限管理風險，最適成數隨淹水機率下降。'
           'P3：δ 越大，P1、P2 越強，因此透天厝強於公寓、公寓強於電梯大廈。P4：若放款機構以貝氏方式更新淹水機率，洪災後受災地區與條件相似的高風險地區'
           '都應重新定價。P5：成數低於 θ̄ₛ 時，即使屋主的預期損失 D 很大，放款機構的加價也趨近於零；加價只應出現在成數高於深水零損失上限的貸款，'
           '在本文參數下即深水區的透天厝。模型一檢驗 P1–P3，模型二檢驗 P4，P5 以深淺水比較與理論校準檢驗。P1–P3 另有一個前提：擔保品價值會因淹水風險而下降；'
           '若房價本身沒有反映淹水風險，以成交價為基礎的鑑價與成數也難以反映，模型三因此以實價登錄檢驗這個前提。')
    R.heading('2.2 實證模型', 2)
    R.para('三個模型的主要設計都比較淹水暴露程度不同的住宅（透天厝相對電梯大廈，或一樓相對樓上），差別在於淹水風險的來源與被解釋變數：模型一以長期的淹水潛勢衡量事前風險，'
           '模型二以實際發生的洪災衡量事後衝擊，模型三把被解釋變數由授信條件換成房價。')
    R.para('**模型一：事前定價（檢驗 P1–P3）。**令 Yᵢᵦₜ 為鄉鎮 i、建物類別 b、季 t 的核貸成數、鑑估成數（百分點）或利率（基點），'
           'Tᵦ、Aᵦ 為透天厝與公寓（對照組為電梯大廈），Eᵢ 為標準化的淹水曝險：', keep=True)
    R.equation('Yᵢᵦₜ = θ_T·Eᵢ·Tᵦ + θ_A·Eᵢ·Aᵦ + Xᵢ′Γᵦ + μᵢₜ + κ_c(i)ᵦₜ + εᵢᵦₜ', 3)
    R.para('μᵢₜ 為鄉鎮 × 季固定效果，吸收所有地方性衝擊；κ 為縣市 × 建物類別 × 季固定效果，吸收各縣市不同房型的共同趨勢'
           '（例如新青安貸款、央行選擇性信用管制）。Xᵢ′Γᵦ 為鄉鎮所得（108 年綜所稅中位數）與戶數取對數後與房型的交乘，以處理城鄉差異同時影響房型差距與淹水曝險的問題。'
           'θ_T 只由同一鄉鎮同一季內，透天厝與電梯大廈的條件差距是否隨淹水曝險變化來識別。'
           '正向對照有二：同一鄉鎮同一季內房型本身的差距，以及在同縣市同季的鄉鎮間比較中，所得的定價。')
    R.para('**模型二：洪災後的反應（檢驗 P4）。**以 2021、2023、2024、2025 年通報淹水災點 10 個以上、且事件窗內沒有其他重大洪災的鄉鎮為受災組，'
           '當年 0 個災點且事件窗內未受災者為對照組，各事件取事件前 8 季至事件後 7 季，堆疊後估計：', keep=True)
    R.equation('Yᵢᵦₜₑ = β·Hitᵢₑ·Postₜₑ·Tᵦ + αᵢᵦₑ + μᵢₜₑ + κ_c(i)ᵦₜₑ + εᵢᵦₜₑ', 4)
    R.para('所有固定效果均與事件 e 交乘，避免已受災單位成為後續事件的對照組。另檢驗未受災地區是否在洪災後被重新定價（學習檢定）：在式 (3) 加入 Eᵢ·Tᵦ·Post2024Q3，'
           '並控制各鄉鎮 2024 年本身的受災，以假事件 2022Q3 為安慰劑。')
    R.para('**模型三：擔保品價值（檢驗 P1–P3 的前提）。**以交易為單位，被解釋變數為扣除車位後的 ln 單價，在式 (3) 的固定效果之外，控制房型 × 屋齡級距、'
           '房型 × 樓層級距與房型別的面積斜率。另一設計只用有樓層的建物（公寓、電梯大廈），在同鄉鎮、同房型、同季內比較一樓與樓上：'
           '一樓直接暴露於淹水、樓上不會，因此 Eᵢ × 一樓 的係數衡量淹水風險的資本化，且不受鄉鎮整體需求的干擾。洪災後的房價則以與模型二相同的堆疊設計估計。')
    R.heading('2.3 統計推論與識別威脅', 2)
    R.para('淹水曝險在空間上高度相關，鄉鎮群聚標準誤可能低估不確定性。主要係數因此另報告：（1）以 22 個縣市為群聚的標準誤；'
           '（2）縣市層級野生群聚拔靴法（限制型、Webb 六點權重、9,999 次），因固定效果皆巢狀於縣市內，先以 Frisch–Waugh–Lovell 定理消去；'
           '（3）縣市內隨機化推論：把淹水曝險在同縣市的鄉鎮間隨機重新分配 1,000 次；並以 Benjamini and Hochberg (1995) 的方法控制多重檢定的偽發現率。'
           '其他威脅的處理：借款人組成以正向對照與鄉鎮特性控制檢驗；聯徵對不到 10 筆的資料格遮蔽數值，我們以「是否被遮蔽」為被解釋變數檢驗洪災是否改變樣本組成；'
           '淹水曝險的衡量誤差以面積比例、戶數加權與深水三種指標並列，並將深水與淺水指標同時放入迴歸，直接檢驗 P5。')


def data(R):
    R.heading('2.4 資料說明', 2)
    R.para(f'{tb("data")} 列出全部資料來源，皆可免申請下載；政府資料採政府資料開放授權條款第 1 版，聯徵資料依其網站規定註明來源、不做商業使用。')
    rows = [
        ['新增房貸條件', '財團法人金融聯合徵信中心，住宅貸款統計查詢網', '鄉鎮×建物類別×季，2009Q1–2026Q2'],
        ['鄉鎮房貸總量', '聯徵中心，購置住宅貸款統計資訊表五', '鄉鎮×季'],
        ['淹水潛勢', '經濟部水利署，第三代淹水潛勢圖（24 小時 350／500／650 mm）', '多邊形（深度 5 級）'],
        ['淹水災點', '國家科學及技術委員會，近 5 年淹水災點資料（data.gov.tw 130016）', '點位，2021–2025 年'],
        ['行政界線', '內政部國土測繪中心，鄉鎮市區界線、村里界圖', '多邊形'],
        ['村里戶數', '內政部戶政司，村里戶數、單一年齡人口（115 年 10 月）', '7,780 個村里'],
        ['所得', '財政部財政資訊中心，綜稅所得總額村里統計（108、112 年度）', '鄉鎮、村里'],
        ['房價', '內政部地政司，不動產成交案件實際資訊（實價登錄）季資料', f'交易，{P["years"][0]}–{P["years"][1]}'],
    ]
    R.table('資料來源', ['資料', '來源', '單位與期間'], rows, widths=[2.4, 9.0, 4.2], label=tb('data'),
            note='說明：未使用任何需申請或簽署保密協議的資料。TCCIP 網格化雨量須填寫申請表，不符合本研究的公開資料原則，故未納入。')
    R.para(f'房貸資料以程式查詢 365 個鄉鎮 × 4 種建物類別，共 45,449 列；不到 10 筆的資料格由聯徵遮蔽（20,836 列）。新竹市與嘉義市在查詢網上不分區，'
           f'合併為單一單位，分析樣本共 {S["n_units_panel"]} 個鄉鎮單位。欄位包括筆數、平均授信額度、核貸成數（加權平均）、平均利率、平均建物面積與鑑估成數'
           '（鑑估值 ÷ 買賣契約價格，衡量放款機構對擔保品的估價折扣）。別墅資料太少，不納入分析。')
    R.figure(os.path.join(FIG, 'fig1_flood_risk_map.png'), '各鄉鎮淹水潛勢（24 小時 500 mm，淹水 0.5 公尺以上的面積比例）', width_cm=make_figures.SIZE['fig1'][0],
             label=fg('map'))
    R.para(f'淹水曝險的原始指標為 500 mm 情境下淹水 0.5 公尺以上的面積占鄉鎮面積比例；但大面積的山地與農業鄉鎮會被稀釋，'
           f'因此本研究把淹水圖層與 7,780 個村里套疊，以村里戶數加權（假設村里內住戶均勻分布），得到「住在淹水潛勢範圍內的戶數比例」'
           f'（標準差 {N["sd_hh"]:.1f} 個百分點；1 公尺以上深水為 {N["sd_deep"]:.1f} 個百分點）。兩種指標的等級相關為 '
           f'{S["flood_corr_share_hhshare"]["spearman"]:.2f}，但部分山地鄉鎮的排名大幅變動。'
           f'房價資料取自實價登錄，篩選單棟、住家用並排除親友與特殊關係等非常規交易後，共 {P["n_used"]:,} 筆。')
    d = t('table1_descriptives.csv')
    rows = [[r['淹水潛勢'], r['建物類別'], f'{r["資料格數"]:,}', r['鄉鎮數'], f(r['核貸成數（%）'], 2), f(r['鑑估成數（%）'], 2),
             f(r['利率（%）'], 3), f(r['平均筆數'], 1)] for _, r in d.iterrows()]
    R.table('敘述統計（有揭露數值的資料格平均，2009Q1–2026Q2）', ['淹水潛勢', '建物類別', '資料格', '鄉鎮數', '核貸成數 %', '鑑估成數 %', '利率 %', '平均筆數'],
            rows, label=tb('desc'), widths=[2.5, 1.9, 1.6, 1.4, 2.0, 2.0, 1.6, 1.7], note='說明：高淹水潛勢指 500 mm 情境下淹水 0.5 公尺以上面積比例位於前 25% 的鄉鎮。資料來源：聯徵中心住宅貸款統計查詢網。')
    R.para(f'{tb("desc")} 顯示透天厝的核貸成數與鑑估成數普遍低於電梯大廈，代表放款機構確實依建物類別調整條件；但高淹水潛勢鄉鎮與其他鄉鎮之間，兩種房型的差距沒有明顯擴大。')


# =====================================================================
def bh_min(ps):
    """Benjamini–Hochberg 校正後的最小 p 值。"""
    ps = sorted(ps)
    m = len(ps)
    return min(1.0, min(ps[i] * m / (i + 1) for i in range(m)))


def placebo_text():
    pp = S['placebo']['pooled']['coef']
    real = N['stk']['pooled']['coef']['rate']['b'] * 100
    return (f'假事件檢定把四次洪災的事件季都提前 8 季，核貸成數、鑑估成數與新增筆數皆不顯著，2021 年與 2024 年單一事件的顯著結果也沒有出現在假事件中；'
            f'只有利率在假事件下為 {f(pp["rate"]["b"] * 100, 1, True)} 個基點（縣市層級野生群聚拔靴 p = {pv(pp["rate"]["p_wcb"])}，'
            f'五項條件經偽發現率校正後 p = {pv(bh_min([c["p_wcb"] for c in pp.values()]))}），與真實估計（{f(real, 1, True)} 個基點）方向相反，'
            '不影響授信未收緊的結論（附錄表 B5）。')


def results(R):
    R.heading('3. 分析結果與實務應用', 1)
    R.para('本節先以正向對照確認設計能偵測已知的定價（3.1），再依序報告模型一至模型三的結果（3.2–3.4），以理論校準解釋結果並估算尾端風險（3.5），'
           '最後比較三個模型與理論命題（3.6）。')
    R.heading('3.1 正向對照：建物類別與所得的定價', 2)
    R.para(f'淹水係數不顯著，也可能只是設計缺乏檢定力，因此先檢驗放款機構確定會定價的因子。同一鄉鎮同一季內，透天厝的核貸成數比電梯大廈低 {f(-N["gap_ltv"], 2)} 個百分點、'
           f'鑑估成數低 {f(-N["gap_app"], 2)}、利率高 {f(N["gap_rate"], 1)} 個基點（縣市群聚 p 均 < 0.001）；在同縣市同季的鄉鎮間比較中，所得每高 10%，'
           f'利率低 {f(-N["inc10"], 2)} 個基點（縣市群聚 p = {pv(N["inc10_p"])}）。兩種設計都能偵測到這些已知的定價差異。'
           f'相對地，鄉鎮間比較的淹水係數方向與風險定價相反（面積比例指標每高一個標準差，利率低 {f(-N["town_flood_rate"], 2)} 個基點），'
           f'較可能反映農業與沿海鄉鎮的放款結構，因此本研究以同鄉鎮同季的房型比較為主要設計（附錄表 B1）。')

    R.heading('3.2 模型一結果：事前定價的反應很小', 2)
    R.para('模型一檢驗 P1–P3：若放款機構對淹水定價，淹水潛勢越高，透天厝相對電梯大廈的成數應越低、利率應越高，且透天厝的反應應大於公寓。', keep=True)
    rows = []
    for ex, lab in [('land', '面積比例'), ('hh', '戶數加權 ≥0.5 m'), ('deep', '戶數加權 ≥1 m')]:
        for y, yl in [('ltv_weighted', '核貸成數'), ('appraisal_to_price', '鑑估成數'), ('rate_bp', '利率（基點）')]:
            c = exk(ex, 'e_l', y)
            rows.append([lab if y == 'ltv_weighted' else '', yl, f(c['b'], 3, True), pv(c['p']), pv(c['p_county']), pv(c['p_wcb']), pv(c['p_ri'])])
    R.table('淹水曝險與房貸授信條件：透天厝相對電梯大廈（每 1 個標準差）', ['淹水指標', '被解釋變數', '係數', 'p：鄉鎮', 'p：縣市', 'p：野生拔靴', 'p：隨機化'],
            rows, widths=[3.0, 2.6, 1.8, 1.7, 1.7, 2.0, 1.9], label=tb('exante'),
            note=f'說明：式 (3)，同時估計公寓（見附錄圖 B1），控制鄉鎮 × 季、縣市 × 建物類別 × 季固定效果與所得、戶數 × 房型；核貸成數與鑑估成數單位為百分點。'
                 f'p：鄉鎮／縣市為群聚標準誤；野生拔靴為縣市層級野生群聚拔靴法（9,999 次）；隨機化為縣市內重新分配曝險 1,000 次。'
                 f'不加鄉鎮特性的結果相近（附錄表 B2）。')
    l1 = exk('land', 'e_l', 'ltv_weighted')
    ltv = [-exk(e, 'e_l', 'ltv_weighted')['b'] for e in ['land', 'hh', 'deep']]
    rmax = max(exk(e, 'e_l', 'rate_bp')['hi'] for e in ['land', 'hh', 'deep'])
    R.para(f'{tb("exante")} 顯示，淹水曝險每高一個標準差，透天厝相對電梯大廈的核貸成數低 {f(min(ltv), 2)} 至 {f(max(ltv), 2)} 個百分點，'
           f'方向與 P2 一致；以原始指標衡量時，縣市層級野生拔靴法 p = {pv(l1["p_wcb"])}，但隨機化推論 p = {pv(l1["p_ri"])}，'
           f'戶數加權指標也不顯著。鑑估成數在三種指標下都在 ±0.15 個百分點以內；利率係數皆為正，但只有 0.4–0.6 個基點，在 5% 水準下皆不顯著，'
           f'95% 信賴區間上限不超過 {f(rmax, 1)} 個基點。綜合三種推論方法，{N["n_tests"]} 個檢定（三指標 × 三結果 × 兩房型 × 有無控制）中只有 {N["n_p05"]} 個'
           f'野生拔靴 p < 0.05，接近純屬偶然時的預期（{N["n_tests"] * 0.05:.1f} 個），經偽發現率校正後最小 q 值為 {N["bh"]:.2f}。'
           f'即使採用點估計，0.2 個百分點的成數差距相對於透天厝約 70% 的平均成數也很小。公寓的成數係數接近零，利率係數與透天厝相近，'
           f'看不到 P3 預測的房型梯度（附錄圖 B1）。')
    race = t('table13_depth_learning_income.csv')

    def g(block, var, y, setting=None):
        x = race[race['區塊'].str.startswith(block) & (race['變數'] == var) & (race['被解釋變數'] == y)]
        if setting:
            x = x[x['設定'].str.contains(setting, regex=False)]
        return x.iloc[0]
    sh, dp = g('1.', '淺水 0.5–1 m × 透天厝', '核貸成數（百分點）'), g('1.', '深水 ≥1 m × 透天厝', '核貸成數（百分點）')
    lr = g('2.', '斜率變動（事件後 − 事件前）', '核貸成數（百分點）', '≥0.5 m｜真實')
    lrr = g('2.', '斜率變動（事件後 − 事件前）', '利率（基點）', '≥0.5 m｜真實')
    hi_inc = g('3.', '淹水潛勢 × 透天厝', '核貸成數（百分點）', '高所得鄉鎮｜≥1 m')
    R.para(f'P5 預測放款機構只會對深水有所反應。將深水與淺水指標同時放入迴歸時，透天厝核貸成數的淺水係數為 {f(sh["係數"], 2, True)}、'
           f'深水為 {f(dp["係數"], 2, True)}（野生拔靴 p = {pv(dp["p：縣市野生群聚拔靴"])}），方向符合 P5 但不顯著；鑑估成數與利率則沒有一致的深度梯度。'
           f'依所得分組，深水曝險的成數折價集中在高所得鄉鎮（{f(hi_inc["係數"], 2, True)}，野生拔靴 p = {pv(hi_inc["p：縣市野生群聚拔靴"])}），'
           f'低所得鄉鎮的電梯大廈資料太少，估計不精確（附錄表 B3）。')

    R.heading('3.3 模型二結果：洪災後沒有收緊或重新定價', 2)
    R.para('模型二檢驗 P4：若洪災使放款機構上修淹水機率，受災鄉鎮的透天厝在事件後應出現成數下降、利率上升或新增筆數減少。', keep=True)
    st = N['stk']
    rows = []
    ys = [('ltv_weighted', 1), ('appraisal_to_price', 1), ('rate', 100), ('ln_n', 1)]

    def cell(c, k):
        return f'{f(c["b"] * k, 2, True)}\n({pv(c["p"])})'
    for lab, blk in [('四次洪災疊加', st['pooled']), ('假事件：提前 8 季', S['placebo']['pooled'])] + [(f'{y} 年', st['cohort'][y]) for y in ['2021', '2024']] + \
            [('排除 2024 年', st['robust']['排除 2024 年（只用其他三次洪災）']), ('2024 年事件季改為 Q4', st['robust']['2024 年事件季改為 2024Q4'])]:
        rows.append([lab, str(blk['n_treated'])] + [cell(blk['coef'][y], k) for y, k in ys])
    tl = st['town_level']
    rows.append(['鄉鎮層級（表五）', str(tl['n_treated']), '—', '—', cell(tl['coef']['rate'], 100), cell(tl['coef']['ln_n'], 1)])
    R.table('洪災後受災鄉鎮透天厝相對電梯大廈的授信條件（堆疊差異中之差異）', ['設定', '受災鄉鎮', '核貸成數', '鑑估成數', '利率（基點）', 'ln 新增筆數'],
            rows, widths=[3.6, 1.6, 2.4, 2.4, 2.4, 2.4], size=9, label=tb('stack'),
            note=f'說明：式 (4)，括號內為鄉鎮群聚 p 值；受災鄉鎮為「同一季兩種房型都有數值、且事件前後都有資料」者，對照鄉鎮 {st["pooled"]["n_control"]} 個。'
                 '假事件列把四次洪災的事件季都提前 8 季，事件窗完全落在真實洪災之前。鄉鎮層級列為所有房型合計的「受災 × 事件後」，控制鄉鎮 × 事件與縣市 × 季 × 事件固定效果。2021 年單獨看的鑑估成數變動逐一剔除鄉鎮後仍存在，'
                 '但 2024 年與疊加後皆無，視為事件異質性。')
    pooled = st['pooled']['coef']
    R.para(f'{tb("stack")} 顯示，四次洪災疊加後，受災鄉鎮透天厝相對電梯大廈的核貸成數變動 {f(pooled["ltv_weighted"]["b"], 2, True)} 個百分點、'
           f'利率 {f(pooled["rate"]["b"] * 100, 1, True)} 個基點、新增筆數 {f(pooled["ln_n"]["b"] * 100, 1, True)}%，皆不顯著；'
           f'排除 2024 年、改變事件季別或改用每千戶災點數的強度，結論不變。{placebo_text()}{fg("event")} 的事件研究顯示事件前各季係數在零附近，事件後也沒有持續性偏離；'
           f'遮蔽檢定顯示洪災沒有改變資料格是否被遮蔽（{f(S["masking_test"]["b"], 3, True)}，p = {pv(S["masking_test"]["p"])}）。'
           f'學習檢定方面，控制 2024 年本身的受災後，凱米與康芮颱風之後淹水曝險的成數斜率變動 {f(lr["係數"], 2, True)}（p = {pv(lr["p：縣市野生群聚拔靴"])}）、'
           f'利率斜率變動 {f(lrr["係數"], 2, True)} 個基點（p = {pv(lrr["p：縣市野生群聚拔靴"])}），未受災的高風險地區沒有被重新定價，'
           '與 Garbarino and Guin (2021) 發現洪災後鑑價與授信條件未調整的結果相近，不支持 P4 的信念更新。')
    R.figure(os.path.join(FIG, 'fig5_event_study_stacked.png'), '四次洪災前後受災鄉鎮透天厝相對電梯大廈的授信條件', width_cm=make_figures.SIZE['fig5'][0],
             label=fg('event'), note='說明：基準為事件前 5–8 季平均；陰影為 95% 信賴區間（鄉鎮群聚）。')
    prices(R)
    calibration(R)
    synthesis(R)


def prices(R):
    R.heading('3.4 模型三結果：房價幾乎沒有反映淹水風險', 2)
    for line in PRICE_TEXT:
        R.para(line)
    tp = t('table14_house_prices.csv')
    keep = [('1.', '戶數加權，≥0.5 m', '淹水潛勢 × 透天厝', '事前：透天厝相對電梯大廈', '戶數加權 ≥0.5 m'),
            ('1.', '戶數加權，≥1 m（深水）', '淹水潛勢 × 透天厝', '事前：透天厝相對電梯大廈', '戶數加權 ≥1 m'),
            ('3.', '戶數加權，≥1 m（深水）', '淹水潛勢 × 一樓', '事前：一樓相對樓上', '戶數加權 ≥1 m'),
            ('2.', '戶數加權，≥1 m（深水）', '淹水潛勢（所有房型）', '事前：鄉鎮間（同縣市）', '戶數加權 ≥1 m'),
            ('4.', '四次洪災疊加', '受災 × 事件後 × 透天厝', '洪災後：透天厝相對電梯大廈', '四次洪災疊加'),
            ('5.', '四次洪災疊加', '受災 × 事件後', '洪災後：鄉鎮層級', '四次洪災疊加')]
    rows = []
    for b, st_, v, d1, d2 in keep:
        r = _pr(b, st_, v)
        wcb = r['p：縣市野生群聚拔靴']
        rows.append([d1, d2, f(r['約當 %'], 2, True), pv(r['p：鄉鎮群聚']), pv(r['p：縣市群聚']),
                     pv(float(wcb)) if str(wcb) not in ('', 'nan') else '—', f'{int(r["觀察值"]):,}'])
    R.table('淹水風險與房價（實價登錄，ln 單價）', ['設計', '淹水指標', '約當 %', 'p：鄉鎮', 'p：縣市', 'p：野生拔靴', '觀察值'], rows,
            widths=[4.3, 2.9, 1.6, 1.5, 1.5, 1.7, 1.7], size=8.5, label=tb('price'),
            note='說明：事前設計為每 1 個標準差淹水曝險的單價差異（%）；洪災後設計為受災 × 事件後的單價變動（%），被解釋變數為依特徵調整後的鄉鎮 × 房型 × 季平均 ln 單價，'
                 '以交易筆數加權。一樓設計控制鄉鎮 × 房型 × 季、縣市 × 一樓 × 房型 × 季、房型 × 屋齡、房型 × 樓層固定效果與所得、戶數 × 一樓。')



def calibration(R):
    R.heading('3.5 理論校準：屋主與放款機構的預期損失', 2)
    cal = N['cal']
    R.para(f'理論校準檢驗 P5。為檢驗放款機構幾乎不加價是否與理性決策矛盾，我們把 2025 年 {C["n_cells"]} 個鄉鎮 × 建物類別資料格的實際核貸成數、利率與戶數加權淹水比例代入式 (1)(2)。'
           f'參數為：500 mm 事件年發生機率 λ = {C["base"]["lam"]}、π₀ = {C["base"]["pi0"] * 100:.1f}%、π₁ − π₀ = {C["base"]["dpi"] * 100:.0f} 個百分點、'
           f'c = {C["base"]["c"] * 100:.0f}%，擔保品損失 δ（0.5–1 公尺／1 公尺以上）透天厝 15%／30%、公寓 8%／15%、電梯大廈 2%／4%；'
           '違約機率與 δ 沒有公開的鄉鎮資料，全部做敏感度分析（附錄表 C2）。')
    ratio = C['owner_total_m'] * 100 / max(C['lender_total_wan'], 1e-9)
    R.para(f'{fg("two")} 顯示屋主與放款機構的預期損失相差約 {round(ratio, -2):,.0f} 倍：2025 年新增房貸所融資的房屋，每年預期淹水損失約 {C["owner_total_m"] / 100:.2f} 億元，'
           f'放款機構因淹水增加的預期信用損失只有約 {C["lender_total_wan"]:.1f} 萬元（各房型數字見附錄表 C1），與 P5 一致；理論隱含的利率加價（透天厝相對電梯大廈，每 1 個標準差）只有 {C["implied_gap_bp_per_sd"]:.3f} 個基點'
           f'（敏感度 {C["sens_gap_min"]:.3f}–{C["sens_gap_max"]:.2f}），與{tb("exante")} 的估計同一量級。在敏感度分析下，屋主損失介於 '
           f'{C["sens_owner_bn_range"][0]:.1f} 與 {C["sens_owner_bn_range"][1]:.1f} 億元，放款機構介於 {C["sens_lender_wan_range"][0]:.0f} 與 '
           f'{C["sens_lender_wan_range"][1]:.0f} 萬元，排序不變。由於只計入 500 mm 情境、未計入更常發生的較淺淹水，屋主損失應視為保守估計；'
           '淺水的擔保品損失多在成數緩衝之內，納入後主要增加屋主的損失，兩者差距只會更大。因此不加價並不違反理性定價，未被定價的是屋主的損失，由屋主自行承擔或在災後由政府紓困。')
    R.figure(os.path.join(FIG, 'fig8_two_prices.png'), '2025 年新增房貸：淹水損失由誰承擔，以及深水區的尾端曝險', width_cm=make_figures.SIZE['fig8'][0],
             label=fg('two'))
    lt = cal['透天厝']
    R.para(f'放款機構的尾端風險集中在深水區的透天厝：其零損失上限為 {lt["深水零損失成數上限 %"]:.0f}%，但平均成數為 {lt["平均核貸成數 %"]:.1f}%，'
           f'2025 年深水範圍內的透天厝貸款約 {lt["深水範圍內貸款（億元）"]:.1f} 億元，其中 {lt["其中成數高於上限（億元）"]:.1f} 億元高於上限；'
           f'若深度淹水與違約同時發生，這些貸款會有損失。')
    sc = t('table15_collateral_stress.csv')
    cl = t('table16_climate_scenario.csv')
    s30 = sc.iloc[2]
    s45 = sc.iloc[3]
    c650 = cl.iloc[2]
    c500 = cl.iloc[1]
    R.para(f'壓力測試的結果見附錄表 C3。對淹水範圍內的擔保品施加折價時，深水折價 30%（淺水 15%）時，{s30["淹水範圍內貸款（億元）"]:.0f} 億元的淹水範圍內貸款中'
           f'約 {s30["失去擔保合計（億元）"]:.1f} 億元失去擔保；折價 45% 時升至 {s45["失去擔保合計（億元）"]:.1f} 億元，深水區透天厝的成數升至 '
           f'{s45["透天厝深水區折價後平均成數 %"]:.0f}%。改以 650 mm 情境（降雨強度約高 30%）取代 500 mm：淹水範圍內貸款由 '
           f'{c500["淹水範圍內貸款（億元）"]:.0f} 億元增至 {c650["淹水範圍內貸款（億元）"]:.0f} 億元，深水區高於上限的貸款由 '
           f'{c500["深水區成數高於上限（億元）"]:.0f} 億元增至 {c650["深水區成數高於上限（億元）"]:.0f} 億元，放款機構的年預期損失約倍增，但仍遠小於屋主損失。')


def synthesis(R):
    R.heading('3.6 三個模型的比較與理論對照', 2)
    ltv = [exk(e, 'e_l', 'ltv_weighted')['b'] for e in ['land', 'hh', 'deep']]
    rate = [exk(e, 'e_l', 'rate_bp')['b'] for e in ['land', 'hh', 'deep']]
    st = N['stk']['pooled']['coef']
    hh = _pr('1.', '戶數加權，≥0.5 m', '淹水潛勢 × 透天厝')
    g1 = _pr('3.', '戶數加權，≥1 m（深水）', '淹水潛勢 × 一樓')
    bt = _pr('2.', '戶數加權，≥1 m（深水）', '淹水潛勢（所有房型）')
    lt = N['cal']['透天厝']
    rows = [
        ['模型一\n事前定價', '同鄉鎮同季，透天厝、公寓相對電梯大廈的條件差距是否隨淹水潛勢擴大', 'P1–P3',
         f'透天厝成數 {f(max(ltv), 2)} 至 {f(min(ltv), 2)} pp／SD，經隨機化與偽發現率校正後不顯著；'
         f'利率 {f(min(rate), 1, True)} 至 {f(max(rate), 1, True)} bp；無房型梯度', 'P1、P3 不支持；P2 微弱'],
        ['模型二\n洪災後反應', '四次洪災的受災相對未受災鄉鎮，透天厝相對電梯大廈在事件前後的變化', 'P4',
         f'成數 {f(st["ltv_weighted"]["b"], 2, True)} pp、利率 {f(st["rate"]["b"] * 100, 1, True)} bp、新增筆數 {f(st["ln_n"]["b"] * 100, 1, True)}%，'
         '皆不顯著；未受災高風險地區未被重新定價', 'P4 不支持'],
        ['模型三\n擔保品價值', '實價登錄單價：同鄉鎮房型比較、同房型一樓相對樓上、洪災前後', 'P1–P3 的前提',
         f'透天厝（{f(hh["約當 %"], 1, True)}%／SD）與一樓（{f(g1["約當 %"], 2, True)}%／SD）無顯著折價，洪災後未下跌；'
         f'僅鄉鎮間深水 {f(bt["約當 %"], 1, True)}%／SD', '房價大致未反映'],
        ['理論校準', '2025 年實際成數與淹水深度代入式 (1)(2)', 'P5',
         f'屋主 {C["owner_total_m"] / 100:.2f} 億元／年，放款機構 {C["lender_total_wan"]:.0f} 萬元／年；深水透天厝 {lt["其中成數高於上限（億元）"]:.1f} 億元高於上限',
         '與資料一致'],
    ]
    R.table('三個模型與理論校準的結果比較', ['模型', '比較方式', '檢驗', '主要結果', '判定'], rows, widths=[1.9, 4.0, 1.7, 5.6, 2.0], size=9,
            label=tb('compare'), note='說明：pp 為百分點，bp 為基點，SD 為淹水曝險的 1 個標準差。各列細節見第 3.2–3.5 節與附錄 B、C。')
    R.para('三個模型利用不同的變異來源，回答同一個問題的不同面向。模型一比較長期且可預見的淹水潛勢，若放款機構把淹水視為已知風險，差異應出現在這裡；'
           '模型二利用實際發生的洪災，檢驗醒目的災害是否促使放款機構更新判斷，即使事前沒有定價，事後仍可能收緊；模型三把被解釋變數換成房價，用來區分兩種解釋：'
           '若房價有折價而授信條件沒有，代表放款機構忽略了市場已知的風險；若兩者都沒有，代表擔保品市場本身就沒有反映淹水風險。'
           '實證結果顯示，三個模型的主要設計都沒有找到明顯的淹水定價，而正向對照顯示同樣的設計能測到房型與所得的定價，因此不顯著並非設計缺乏檢定力。'
           '理論校準說明了原因：在約七成的成數下，淹水造成的擔保品損失大多由屋主的自備款吸收，放款機構自身的預期損失很小，不加價並不違反理性定價；'
           '沒有被定價的是屋主的淹水損失與深水區透天厝的尾端風險，第 4 節的建議即針對這兩者。')


# =====================================================================
def conclusion(R):
    R.heading('4. 結論與具體建議', 1)
    cal = N['cal']
    R.para('本研究以全國公開授信統計與實價登錄檢驗台灣房貸市場的淹水風險定價，主要發現如下。第一，模型一顯示，同一設計能偵測到建物類別與所得的定價，'
           '但淹水風險的反應很小：透天厝核貸成數每標準差低約 0.2 個百分點，利率不到 1 個基點，且在縣市層級推論與多重檢定校正後不穩健。'
           '第二，模型二顯示，四次洪災後授信沒有收縮，未受災的高風險地區也沒有被重新定價。' + PRICE_CONCLUSION +
           f'第四，理論校準顯示，不加價符合放款機構自身的損失考量：在約七成的成數下，放款機構因淹水增加的預期損失每年僅約 {C["lender_total_wan"]:.0f} 萬元，'
           f'屋主則約 {C["owner_total_m"] / 100:.1f} 億元；放款機構的曝險集中在深水區、成數高於零損失上限的透天厝貸款（約 {cal["透天厝"]["其中成數高於上限（億元）"]:.0f} 億元）。')
    R.para('在政策與實務上，（1）聯徵中心可按季發布鄉鎮淹水授信指標，包括新增房貸位於淹水潛勢範圍的比例、所融資房屋的預期淹水損失（相當於屋主未投保的洪水保費），'
           '以及深水區成數高於零損失上限的貸款金額（附錄表 D1 為 2025 年的試算），全部只需公開圖資與聯徵既有統計。'
           '（2）金融機構可將淹水深度（特別是 1 公尺以上）明確納入透天厝的鑑價與成數標準；尾端曝險金額有限且集中，管理成本低。'
           '（3）監理機關的氣候情境分析可聚焦深度淹水、違約與房價下跌同時發生的尾端情境，並分別列示平均情境與尾端情境的損失；'
           '可要求揭露高淹水潛勢地區透天厝放款的成數分布。（4）屋主承擔幾乎全部的預期損失，可研議在高風險鄉鎮的房貸流程中揭露預期淹水損失或搭配洪水保險。')
    R.para('本研究有三項限制。第一，分析使用鄉鎮 × 建物類別 × 季的平均值而非個別貸款，不到 10 筆的資料格被遮蔽；遮蔽檢定未發現選樣問題，'
           '但平均值仍可能掩蓋貸款層級的差異。第二，淹水災點只有年份，事件季別為推定；為遵守公開資料原則，本研究未使用需申請的歷史淹水範圍與網格雨量，'
           '校準中的年發生機率、違約機率與 δ 皆為假設並做敏感度分析。第三，災後展延與紓困可能使違約延後出現；若能在聯徵中心的受控環境中取得違約率與'
           '貸款層級的成數分布，即可直接檢驗展延到期後的違約，並更精確地估計尾端曝險。')


REFS = [
    'Atreya, A., Ferreira, S., & Kriesel, W. (2013). Forgetting the flood? An analysis of the flood risk discount over time. Land Economics, 89(4), 577–596.',
    'Bakkensen, L. A., & Barrage, L. (2022). Going underwater? Flood risk belief heterogeneity and coastal home price dynamics. Review of Financial Studies, 35(8), 3666–3709.',
    'Baldauf, M., Garlappi, L., & Yannelis, C. (2020). Does climate change affect real estate prices? Only if you believe in it. Review of Financial Studies, 33(3), 1256–1295.',
    'Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: A practical and powerful approach to multiple testing. Journal of the Royal Statistical Society: Series B, 57(1), 289–300.',
    'Bernstein, A., Gustafson, M. T., & Lewis, R. (2019). Disaster on the horizon: The price effect of sea level rise. Journal of Financial Economics, 134(2), 253–272.',
    'Cameron, A. C., Gelbach, J. B., & Miller, D. L. (2008). Bootstrap-based improvements for inference with clustered errors. Review of Economics and Statistics, 90(3), 414–427.',
    'Cengiz, D., Dube, A., Lindner, A., & Zipperer, B. (2019). The effect of minimum wages on low-wage jobs. Quarterly Journal of Economics, 134(3), 1405–1454.',
    'Cortés, K. R., & Strahan, P. E. (2017). Tracing out capital flows: How financially integrated banks respond to natural disasters. Journal of Financial Economics, 125(1), 182–199.',
    'Gallagher, J., & Hartley, D. (2017). Household finance after a natural disaster: The case of Hurricane Katrina. American Economic Journal: Economic Policy, 9(3), 199–228.',
    'Garbarino, N., & Guin, B. (2021). High water, no marks? Biased lending after extreme weather. Journal of Financial Stability, 54, 100874.',
    'Keys, B. J., & Mulder, P. (2020). Neglected no more: Housing markets, mortgage lending, and sea level rise. NBER Working Paper No. 27930.',
    'Nguyen, D. D., Ongena, S., Qi, S., & Sila, V. (2022). Climate change risk and the cost of mortgage credit. Review of Finance, 26(6), 1509–1549.',
    'Ortega, F., & Taṣpınar, S. (2018). Rising sea levels and sinking property values: Hurricane Sandy and New York’s housing market. Journal of Urban Economics, 106, 81–100.',
    'Stiglitz, J. E., & Weiss, A. (1981). Credit rationing in markets with imperfect information. American Economic Review, 71(3), 393–410.',
    'Webb, M. D. (2023). Reworking wild bootstrap-based inference for clustered errors. Canadian Journal of Economics, 56(3), 839–858.',
    '財團法人金融聯合徵信中心（2026）。住宅貸款統計查詢網。https://member.jcic.org.tw/main_member/MorgageQuery.aspx',
    '財團法人金融聯合徵信中心（2026）。購置住宅貸款統計資訊（表五：鄉鎮市區別流量）。https://www.jcic.org.tw',
    '經濟部水利署（2022）。淹水潛勢圖（第三代，定量降雨 24 小時 350／500／650 mm）。https://data.gov.tw/dataset/25766',
    '國家科學及技術委員會（2026）。近 5 年淹水災點資料。https://data.gov.tw/dataset/130016',
    '內政部國土測繪中心（2025）。鄉鎮市區界線、村里界圖（TWD97 經緯度）。https://data.gov.tw/dataset/7441、https://data.gov.tw/dataset/7438',
    '內政部戶政司（2026）。村里戶數、單一年齡人口（新增區域代碼），115 年 10 月。https://data.gov.tw/dataset/77132',
    '財政部財政資訊中心（2021、2025）。綜合所得稅所得總額全國各縣市鄉鎮村里統計分析表（108、112 年度）。https://data.gov.tw/dataset/103066',
    '內政部地政司（2026）。不動產成交案件實際資訊資料供應系統。https://plvr.land.moi.gov.tw/DownloadOpenData',
]


def references(R):
    R.heading('5. 參考文獻', 1)
    for r in REFS:
        p = R.para(r, size=10.5, indent=False, space_after=2, line=1.0)
        p.paragraph_format.left_indent = Pt(21)
        p.paragraph_format.first_line_indent = Pt(-21)


AI_ROWS = [
    ['資料蒐集', '撰寫並執行程式查詢聯徵住宅貸款統計查詢網；下載水利署淹水潛勢圖、國科會淹水災點、內政部界線與村里戶數、財政部村里所得、實價登錄等公開資料並建立分析面板；交件前重新下載原始資料並與研究使用的檔案比對',
     'scripts/fetch_*.py、01–03；data/', '檢視重新下載的比對紀錄；隊員親自至原始網站抽查數值'],
    ['實證分析', '撰寫並執行固定效果迴歸、三重差分、堆疊差異中之差異、野生群聚拔靴法、隨機化推論、房價特徵迴歸、理論校準與壓力測試程式；交件前從頭重跑全部程式並比對結果',
     'scripts/04、04b、04c、04d、05；output/', '檢視重跑比對紀錄'],
    ['研究設計', '協助界定研究問題；提出理論模型、識別策略、變數定義與校準參數；參考團隊既有草稿提出延伸分析（如假事件檢定），並評估團隊成員的其他分析是否納入', '報告第 1–2 節、第 3.5 節', '團隊討論後決定採用、修訂或刪除，並能說明理由'],
    ['論文撰寫', '撰寫報告初稿、製作圖表、整理參考文獻；比對書目資料庫並對照原文核對文獻描述；依團隊意見修訂文字；排版、轉 PDF 與清除檔案中繼資料', '報告全文；scripts/build_report.py、make_figures.py 等排版與轉檔程式', '逐段審閱並修訂；隊員對照原文確認文獻描述'],
]
AI_TEXT = [
    f'本團隊之參賽作品「{TITLE}」於資料蒐集、實證分析、研究設計與論文撰寫階段，使用生成式 AI 工具 Claude（Anthropic 公司，透過 Claude Code 桌面應用程式使用），'
    '進行資料抓取與整理程式的撰寫及執行、計量分析與理論校準程式的撰寫及執行、圖表製作、研究設計建議、報告初稿撰寫、文字修訂、排版與轉檔，'
    '並協助交件前的查核（重跑程式比對結果、比對書目資料庫與文獻原文）。各項使用內容與團隊的審查方式如下表。',
]
AI_BULLETS = [
    '研究資料：所有研究資料均由程式自公開來源下載（聯徵中心、經濟部水利署、國家科學及技術委員會、內政部國土測繪中心、內政部戶政司、內政部地政司、財政部財政資訊中心），'
    '清理與合併步驟都寫在程式中；AI 工具未生成或虛構任何資料，也未在程式之外改動任何資料數值。全部結果可由書面報告附錄 E 所列程式重現，各資料的下載日期記載於程式所附的資料說明。',
    '參考文獻：學術文獻均經 AI 工具逐篇比對出版資料庫（Crossref）的書目資訊，確認為已出版之真實文獻，並排除已撤稿文獻；文獻描述經 AI 工具對照原文初步核對與修正後，再由團隊成員對照原文確認。',
    '研究判斷：研究設計、模型設定、校準參數與結果詮釋之初稿由 AI 工具提出；團隊成員逐項討論並理解其內容、假設與限制，最終採用與否由團隊自行判斷決定。',
]
AI_CLOSE = ('我們鄭重聲明，所有由 AI 輔助產出之內容，均已由團隊成員親自進行嚴謹的人工審視、事實查核與必要之修訂，確保未違反學術倫理規範。'
            '本團隊對最終繳交作品之原創性、數據真實性及全部內容，負擔完全且最終之責任。')


def ai_section(R, standalone=False):
    if standalone:
        R.para('AI工具使用聲明書', size=16, bold=True, align='center', indent=False, space_after=10)
    else:
        R.heading('8. AI 使用聲明書', 1)
    for x in AI_TEXT:
        R.para(x, size=12 if standalone else 11.5)
    R.table_l('', 'AI 工具使用內容與審查方式', ['階段', 'AI 協助的工作', '對應產出', '團隊審查方式'], AI_ROWS,
            widths=[1.8, 7.0, 3.6, 3.4], size=9.5)
    for b in AI_BULLETS:
        R.bullet(b, size=11.5)
    R.para(AI_CLOSE, size=11.5)
    R.para('團隊名稱：＿＿＿＿＿＿＿＿＿＿　日期：　　年　　月　　日', size=12, indent=False)  # 官方範本沒有簽名欄


def replication(R):
    R.heading('6. 分析結果重現資料包連結網址', 1)
    if not REPLICATION_URL:
        R.para('本研究不另提供資料包連結。所有資料皆可免申請自公開來源下載（資料來源見第 2.4 節與參考文獻），'
               '資料處理與估計程式的檔名、用途與執行順序列於附錄 E；如需完整程式，可經由主辦單位向本團隊索取。', size=12)
        return
    p = R.para('研究重現資料包：', size=12)
    R.hyperlink(p, REPLICATION_URL, size=12)
    R.para('資料包為匿名版，內容包含全部分析程式、README 與資料說明；所有資料皆由程式自公開來源自動下載，資料包不隨附原始資料。'
           '執行順序與環境見附錄 E 與資料包內的 README。', size=12)


def cover_doc(path):
    """以官方封面範本填入研究主題與研究題目；團隊名稱、成員、學校與指導教授留給團隊填寫。"""
    import docx
    d = docx.Document(COVER_TPL)
    for p in d.paragraphs:
        rs = p.runs
        if rs and rs[0].text == '研究主題':
            rs[1].text, rs[2].text, rs[3].text = '：', TOPIC, ''
        elif rs and rs[0].text == '研究題目':
            rs[1].text = '：' + TITLE
    d.save(path)


def cal_table(R):
    cal = N['cal']
    rows = []
    for k in ['透天厝', '公寓', '電梯大廈']:
        r = cal[k]
        rows.append([k, f(r['2025 年新增房貸（億元）'], 0), f(r['平均核貸成數 %'], 1), f(r['屋主預期淹水損失（百萬元／年）'], 1),
                     f(r['放款機構預期損失增加（萬元／年）'], 1), f(r['深水零損失成數上限 %'], 1), f(r['深水範圍內貸款（億元）'], 1),
                     f(r['其中成數高於上限（億元）'], 1)])
    tot = cal['合計']
    rows.append(['合計', f(tot['2025 年新增房貸（億元）'], 0), '', f(tot['屋主預期淹水損失（百萬元／年）'], 1),
                 f(tot['放款機構預期損失增加（萬元／年）'], 1), '', f(tot['深水範圍內貸款（億元）'], 1), f(tot['其中成數高於上限（億元）'], 1)])
    R.table('理論校準：2025 年新增房貸的兩種預期損失與尾端曝險', label='表 C1', header=['建物類別', '新增房貸（億元）', '平均成數 %', '屋主預期損失（百萬元／年）',
                                                     '放款機構預期損失（萬元／年）', '深水零損失上限 %', '深水範圍內貸款（億元）', '其中高於上限（億元）'],
            rows=rows, widths=[1.8, 1.8, 1.5, 2.3, 2.3, 1.8, 2.1, 2.0], size=8.5,
            note='說明：僅含 2025 年有揭露數值的資料格，貸款依鄉鎮內戶數分布於淹水範圍。屋主預期損失以房價（貸款 ÷ 成數）計；零損失上限 = (1 − c)(1 − δ₂)。')


def stress_table(R):
    sc = t('table15_collateral_stress.csv')
    cl = t('table16_climate_scenario.csv')
    rows = [[r['深水折價'] + '／' + r['淺水折價'], f(r['淹水範圍內貸款（億元）'], 0), f(r['失去擔保合計（億元）'], 1),
             f(r['透天厝：失去擔保（億元）'], 1), f(r['透天厝深水區折價後平均成數 %'], 0)] for _, r in sc.iterrows()]
    rows += [[r['淹水情境'], f(r['淹水範圍內貸款（億元）'], 0), f(r['深水區成數高於上限（億元）'], 1), '—',
              f'屋主 {r["屋主預期損失（億元／年）"]:.2f} 億／放款 {r["放款機構預期損失（萬元／年）"]:.0f} 萬'] for _, r in cl.iterrows()]
    R.table('擔保品折價與降雨情境壓力測試（2025 年新增房貸）', label='表 C3', header=['情境', '淹水範圍內貸款（億元）', '失去擔保／高於上限（億元）', '其中透天厝（億元）', '透天厝深水成數 %／年損失'],
            rows=rows, widths=[4.6, 2.6, 3.0, 2.3, 3.6], size=8.5,
            note='說明：上半部為擔保品折價（深水／淺水），失去擔保 = Σ max{0, L − (1 − c)(1 − h)V}；下半部以 350／650 mm 情境圖取代 500 mm，'
                 '欄 3 為深水區成數高於零損失上限的貸款，欄 5 為每年預期損失。折價比例為本研究自訂情境。')


# =====================================================================
def appendix(R):
    R.heading('附錄（不計入頁數）', 1)
    R.heading('附錄 A　命題證明概要', 2)
    R.para('令 ΔEL = Σₛ qₛ(π₁LGDₛ − π₀LGD₀)。因 π₁ > π₀ 且 LGDₛ ≥ LGD₀，∂ΔEL/∂qₛ ≥ 0，完全競爭下利率加價隨之上升（P1）。若以預期損失上限 k̄ 管理風險，'
           '∂EL/∂θ ≥ 0，由隱函數定理得 dθ*/dq ≤ 0（P2）。LGDₛ 隨 δₛ 遞增，故效果在擔保品受災程度大的房型較強（P3）。若 θ ≤ (1 − c)(1 − δₛ)，'
           '則 LGDₛ = LGD₀ = 0，ΔEL = 0，與 D = Σₛ qₛδₛ 的大小無關（P5）；淺水的 δ₁ 小於深水的 δ₂，故零損失上限在淺水較高，反應只應出現在深水。'
           'P4：若放款機構對 q 持 Beta 先驗，觀察到洪災後後驗平均上升，依 P1、P2，受災與條件相似地區的加價與成數都應調整。')
    R.heading('附錄 B　正向對照與穩健性', 2)
    pc = t('table11_positive_controls.csv')
    rows = [[r['區塊'][:3], r['變數'], r['被解釋變數'], f(r['係數'], 3, True), pv(r['p 值（縣市群聚）'])] for _, r in pc.iterrows()]
    R.table_l('表 B1', '正向對照', ['設計', '變數', '被解釋變數', '係數', 'p：縣市'], rows, widths=[1.2, 6.4, 3.6, 1.8, 1.8], size=8.5,
            note='說明：(a) 同鄉鎮同季的房型差距，鄉鎮 × 季固定效果；(b) 表五鄉鎮 × 季資料，縣市 × 季固定效果，控制所得、淹水曝險與 ln 戶數。')
    ei = t('table12_exante_inference.csv')
    ei = ei[(ei['鄉鎮特性控制'] == '無')]
    rows = [[r['淹水指標'], r['房型（相對電梯大廈）'], r['被解釋變數'], f(r['係數（每 1 SD）'], 3, True), pv(r['p：縣市群聚']),
             pv(r['p：縣市野生群聚拔靴']), pv(r['p：縣市內隨機化'])] for _, r in ei.iterrows()]
    R.table_l('表 B2', '事前定價：不加鄉鎮特性控制', ['淹水指標', '房型', '被解釋變數', '係數', 'p：縣市', 'p：野生拔靴', 'p：隨機化'], rows,
            widths=[3.6, 1.4, 3.0, 1.6, 1.5, 1.8, 1.7], size=8)
    R.figure(os.path.join(FIG, 'fig6_exante_coefficients.png'), '事前定價：透天厝與公寓相對電梯大廈的淹水係數（每 1 個標準差）',
             width_cm=make_figures.SIZE['fig6'][0], label='圖 B1', note='說明：式 (3) 含所得、戶數 × 房型；95% 信賴區間以縣市為群聚。')
    dl = t('table13_depth_learning_income.csv')
    rows = [[(r['區塊'].split('：')[0] if '：' in r['區塊'] else r['區塊']).replace('深淺水競賽（兩者同時放入）', '深淺水同時放入'), r['設定'], r['變數'], r['被解釋變數'], f(r['係數'], 3, True),
             pv(r['p：縣市野生群聚拔靴'])] for _, r in dl.iterrows()]
    R.table_l('表 B3', '深淺水比較、學習檢定與所得異質性', ['區塊', '設定', '變數', '被解釋變數', '係數', 'p：野生拔靴'], rows,
            widths=[2.2, 5.4, 3.2, 2.6, 1.4, 1.6], size=7.5)
    rob = pd.DataFrame(S['model_a_robust'])
    rob = rob[rob['被解釋變數'] == '核貸成數（%）']
    rows = [[r['設定'], f(r['係數'], 3, True), pv(r['p 值']), f'{int(r["觀察值"]):,}'] for _, r in rob.iterrows()]
    R.table_l('表 B4', '事前定價的其他穩健性：核貸成數', ['設定', '係數', 'p：鄉鎮', '觀察值'], rows, widths=[8.0, 2.0, 2.0, 2.0], size=8.5,
            note='說明：只比較透天厝與電梯大廈（模型一的原始版本），面積比例指標。')
    pl = S['placebo']
    ys = [('ltv_weighted', 1), ('appraisal_to_price', 1), ('rate', 100), ('ln_n', 1), ('ln_credit', 1)]
    rows = [[lab, str(blk['n_treated'])] + [f'{f(blk["coef"][y]["b"] * k, 2, True)} ({pv(blk["coef"][y]["p"])})' for y, k in ys]
            for lab, blk in [('四次洪災疊加', pl['pooled'])] + [(f'{y} 年', pl['cohort'][y]) for y in ['2021', '2023', '2024', '2025']]]
    rows.append(['疊加：縣市層級野生拔靴 p', ''] + [pv(pl['pooled']['coef'][y]['p_wcb']) for y, _ in ys])
    allp = [c['p'] for blk in [pl['pooled']] + list(pl['cohort'].values()) for c in blk['coef'].values()]
    R.table_l('表 B5', '假事件檢定：四次洪災的事件季都提前 8 季', ['設定', '受災鄉鎮', '核貸成數', '鑑估成數', '利率（基點）', 'ln 新增筆數', 'ln 平均授信額度'],
              rows, widths=[3.6, 1.4, 2.0, 2.0, 2.0, 2.0, 2.2], size=8,
              note=f'說明：設定同{tb("stack")}，括號內為鄉鎮群聚 p 值。假事件窗為真實事件前 16 季至前 1 季，並排除假事件窗內有其他重大洪災的鄉鎮。'
                   f'{len(allp)} 個檢定中，鄉鎮群聚 p < 0.05 的有 {sum(p < 0.05 for p in allp)} 個，純屬偶然時預期約 {0.05 * len(allp):.2f} 個。'
                   f'利率分開估計時，只有受災鄉鎮僅 {pl["cohort"]["2023"]["n_treated"]} 個的 2023 年接近顯著'
                   f'（{f(pl["cohort"]["2023"]["coef"]["rate"]["b"] * 100, 2, True)}，p = {pv(pl["cohort"]["2023"]["coef"]["rate"]["p"])}）；其餘三次介於 '
                   f'{f(min(pl["cohort"][y]["coef"]["rate"]["b"] * 100 for y in ["2021", "2024", "2025"]), 1, True)} 與 '
                   f'{f(max(pl["cohort"][y]["coef"]["rate"]["b"] * 100 for y in ["2021", "2024", "2025"]), 1, True)} 個基點，皆不顯著。')
    R.figure(os.path.join(FIG, 'fig7_price_event_study.png'), '四次洪災前後受災鄉鎮的房價（實價登錄）', width_cm=make_figures.SIZE['fig7'][0],
             label='圖 B2', note='說明：依特徵調整後的單價，基準為事件前 5–8 季平均；陰影為 95% 信賴區間（鄉鎮群聚）。')
    R.heading('附錄 C　理論校準的完整結果、敏感度分析與壓力測試', 2)
    cal_table(R)
    se = t('table8_calibration_sensitivity.csv')
    se = se[(se['處分成本 c'] == 0.10) & (se['δ 倍數'].isin([0.5, 1.0, 2.0])) & (se['π1−π0'].isin([0.005, 0.03]))]
    rows = [[r['λ（年發生機率）'], r['π1−π0'], r['δ 倍數'], f(r['理論隱含溢價 bp／SD（透天厝−電梯大廈）'], 3), f(r['屋主預期損失（億元／年）'], 2),
             f(r['放款機構預期損失（萬元／年）'], 1), f(r['深水區成數高於上限（億元）'], 1)] for _, r in se.iterrows()]
    R.table_l('表 C2', '理論校準的敏感度（c = 10%；完整版見 output/tables/table8）', ['λ', 'π₁ − π₀', 'δ 倍數', '理論加價 bp／SD', '屋主（億元／年）',
                                                                  '放款機構（萬元／年）', '高於上限（億元）'], rows,
            widths=[1.4, 1.6, 1.6, 2.6, 2.6, 2.8, 2.6], size=8.5)
    stress_table(R)
    R.heading('附錄 D　鄉鎮淹水授信指標（2025 年新增房貸，依屋主預期損失排序前 15 名）', 2)
    ti = t('table17_town_indicator.csv')
    rows = [[r['縣市'], r['鄉鎮市區'], f(r['2025 年新增房貸（億元）'], 1), f(r['淹水潛勢範圍內比例 %'], 1), f(r['屋主預期淹水損失（百萬元／年）'], 1),
             f(r['放款機構預期損失（萬元／年）'], 2), f(r['深水範圍內貸款（億元）'], 2), f(r['其中成數高於上限（億元）'], 2)] for _, r in ti.iterrows()]
    R.table_l('表 D1', '鄉鎮淹水授信指標', ['縣市', '鄉鎮', '新增房貸（億元）', '淹水範圍 %', '屋主損失（百萬元／年）', '放款機構（萬元／年）', '深水貸款（億元）', '高於上限（億元）'],
            rows, widths=[1.5, 1.6, 2.0, 1.8, 2.4, 2.3, 2.1, 2.1], size=8.5)
    R.heading('附錄 E　資料與程式（Replication package）', 2)
    R.para(('完整程式見第 6 節之研究重現資料包（MIT 授權）。所有資料皆由程式自公開來源自動下載，資料包不隨附原始資料。' if REPLICATION_URL else
            '完整程式以 MIT 授權釋出，可經由主辦單位索取（第 6 節）。所有資料皆由程式自公開來源自動下載。') +
           '程式皆在 scripts 資料夾，依序為：fetch_jcic_town_type.py（聯徵鄉鎮 × 建物類別房貸統計，約 1–2 小時）、01_build_flood_risk.py（淹水潛勢、村里戶數加權，約 18 分鐘）、'
           '02_build_flood_events.py（淹水災點對應鄉鎮）、03_build_panel.py（分析面板）、fetch_income.py（村里所得）、fetch_plvr.py（實價登錄）、'
           '04_estimate.py（模型一、模型二）、04b_extensions.py（正向對照、縣市層級推論、深淺水比較、學習檢定、所得異質性）、'
           '04c_house_prices.py（模型三，實價登錄房價）、04d_event_placebo.py（假事件檢定）、05_calibrate_theory.py（理論校準、壓力測試、鄉鎮指標）、build_report.py（本報告，並呼叫 make_figures.py 繪製報告用圖）。'
           '執行環境為 Python 3.13，套件版本列於程式所附的 requirements.txt（pandas、geopandas、pyfixest、statsmodels、matplotlib、python-docx、pymupdf）。'
           '資料來源與欄位定義見程式所附的 data/README_資料說明.md。', size=11)


def build():
    make_figures.main()  # 先以印刷尺寸重畫報告用圖
    R = Report(TPL)
    abstract(R)
    intro(R)
    literature(R)
    method(R)
    data(R)
    results(R)
    conclusion(R)
    references(R)
    replication(R)
    appendix(R)
    R.page_numbers(-1)
    out = os.path.join(ROOT, '書面研究報告_淹水風險與房貸授信.docx')  # 正文（不含封面，不得有可辨識身分的資訊）
    R.save(out)
    cover_doc(os.path.join(ROOT, '書面研究報告_封面.docx'))
    A = Report(os.path.join(ROOT, '競賽文件', 'AI工具使用聲明書範本.docx'))
    ai_section(A, standalone=True)
    A.save(os.path.join(ROOT, 'AI工具使用聲明書.docx'))
    print('輸出：', out)
    if not REPLICATION_URL:
        print('未設定 REPLICATION_URL：第 6 節為不另提供資料包連結的說明。')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    build()
