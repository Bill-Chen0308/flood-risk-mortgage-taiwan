# 淹水風險有被定價嗎？台灣房貸授信條件與洪災衝擊之實證研究

前瞻金融研究競賽（財團法人金融聯合徵信中心「金融市場信用風險管理」主題）書面研究報告的 replication package。
本研究**只使用公開資料**，所有資料都由程式自動從公開來源下載，本 repository 不隨附任何原始資料。

## 研究問題與方法

- **問題：** 放款機構是否把淹水風險反映在房貸授信條件（核貸成數、鑑估成數、利率）與擔保品價值上？洪災發生後是否重新定價？
- **事前定價：** 同一鄉鎮、同一季內，比較透天厝與公寓相對電梯大廈的授信條件如何隨淹水曝險變動（三重差分，鄉鎮 × 季與縣市 × 房型 × 季固定效果）。淹水曝險以村里戶數加權。
- **洪災後反應：** 2021、2023、2024、2025 年四次洪災的堆疊差異中之差異（Cengiz et al., 2019）。
- **推論：** 鄉鎮與縣市群聚標準誤、縣市層級野生群聚拔靴法（WCR、Webb 權重）、縣市內隨機化推論、Benjamini–Hochberg 多重檢定校正，並以房型與所得做正向對照。
- **擔保品價值：** 實價登錄約 198 萬筆住宅交易的特徵價格迴歸、一樓相對樓上設計與洪災前後比較。
- **理論校準：** 將放款機構的預期信用損失與屋主的預期淹水損失分開計算，並做擔保品折價與 350／650 mm 降雨情境壓力測試。

## 資料來源（全部免申請）

| 資料 | 來源 | 下載程式 |
|---|---|---|
| 鄉鎮 × 建物類別 × 季房貸統計（2009Q1–2026Q2） | 財團法人金融聯合徵信中心，住宅貸款統計查詢網 | `fetch_jcic_town_type.py` |
| 鄉鎮市區別新增房貸（表五） | 財團法人金融聯合徵信中心，購置住宅貸款統計資訊 | `03_build_panel.py` |
| 第三代淹水潛勢圖（24 小時 350／500／650 mm） | 經濟部水利署（data.gov.tw 25766） | `01_build_flood_risk.py` |
| 鄉鎮市區界、村里界 | 內政部國土測繪中心（data.gov.tw 7441、7438） | `01_build_flood_risk.py` |
| 村里戶數 | 內政部戶政司（data.gov.tw 77132） | `01_build_flood_risk.py` |
| 近 5 年淹水災點（2021–2025） | 國家科學及技術委員會（data.gov.tw 130016） | `02_build_flood_events.py` |
| 村里綜合所得稅所得總額（108、112 年度） | 財政部財政資訊中心（data.gov.tw 103066） | `fetch_income.py` |
| 不動產成交案件實際資訊（實價登錄，101S2–115S3） | 內政部地政司 | `fetch_plvr.py` |

政府開放資料採政府資料開放授權條款第 1 版。聯徵中心住宅貸款統計查詢網規定引用時須註明來源、不得做為商業使用，因此本 repository 不散布該資料，請自行以程式查詢。
各資料的欄位定義、下載日期與處理方式見 [`data/README_資料說明.md`](data/README_資料說明.md)。

## 執行環境

- Python 3.13：`pip install -r requirements.txt`
- 最後的 PDF 轉檔（`export_pdf.ps1`）需要 Windows 與 Microsoft Word；報告與圖使用 Times New Roman 與標楷體。
- `build_report.py` 以競賽官網下載專區的「書面研究報告格式範本-正文.docx」「書面研究報告格式範本-封面.docx」與「AI工具使用聲明書範本.docx」為底，請放在專案根目錄的 `競賽文件/`（本 repository 不隨附競賽文件）。正文章節依官網 2026/11/25 更新的正文範本。

## 執行步驟

在專案根目錄依序執行：

```
python scripts/fetch_jcic_town_type.py   # 聯徵查詢網，約 1–2 小時
python scripts/01_build_flood_risk.py    # 淹水潛勢與村里戶數加權，約 18 分鐘
python scripts/02_build_flood_events.py  # 淹水災點對應鄉鎮
python scripts/03_build_panel.py         # 分析面板
python scripts/fetch_income.py           # 村里所得（需先有 03 產生的 town_crosswalk.csv）
python scripts/fetch_plvr.py             # 實價登錄，約 5 分鐘（快取在 %LOCALAPPDATA%/frontier-flood/plvr，可用 PLVR_CACHE 指定）
python scripts/04_estimate.py            # 模型一、模型二（堆疊差異中之差異）（會重寫 output/results_summary.json）
python scripts/04b_extensions.py         # 正向對照、縣市層級推論、深淺水、學習檢定、所得異質性
python scripts/04c_house_prices.py       # 模型三：實價登錄房價，約 8 分鐘
python scripts/04d_event_placebo.py      # 假事件檢定（事件季提前 8 季），約 1 分鐘
python scripts/05_calibrate_theory.py    # 理論校準、壓力測試、鄉鎮淹水授信指標
python scripts/make_submission.py --forbid （隊名） （姓名）  # 產生正文、封面、AI 使用聲明書，存於「最終結果」；加 --url （匿名連結）才放連結並產生匿名資料包
```

`make_submission.py` 依序執行 `build_report.py`（繪圖並產生正文、封面與 AI 使用聲明書 .docx）、`export_pdf.ps1`（Word 轉 PDF）、
`pdf_vector_figures.py`（圖換成向量圖）與 `clean_metadata.py`（清除中繼資料），再把上傳檔案、上傳清單（有 `--url` 時另含匿名資料包）存到 `最終結果/`，
並檢查正文頁數與正文中是否出現可辨識身分的字串（競賽規定正文不得有隊名、姓名、學校等資訊）。

04 會重寫整個 `results_summary.json`，所以 04b、04c、04d、05 必須在 04 之後依序執行。
結果輸出在 `output/tables`（表 1–18 的 CSV）、`output/figures` 與 `output/results_summary.json`；報告中的每個數字都由 `build_report.py` 從這些檔案讀入。

| 程式 | 用途 |
|---|---|
| `check_town_type_coverage.py` | 檢查聯徵查詢結果的涵蓋情形 |
| `make_figures.py` | 依報告實際尺寸（文字寬 15.2 cm）重畫報告用圖，輸出 300 dpi PNG 與向量 PDF |
| `report_docx.py` | 報告排版工具（標題、段落、三線表、圖、頁碼） |
| `pdf_vector_figures.py` | 把 Word 轉出的 PDF 中的圖原位換成向量圖 |
| `clean_metadata.py` | 清除交件檔案的隱藏字元與作者等中繼資料 |
| `make_submission.py` | 產生上傳檔案與匿名資料包，並檢查頁數與匿名規定 |

## AI 工具使用

本研究使用生成式 AI 工具 Claude（Anthropic）協助撰寫資料抓取、計量分析與報告排版程式，以及研究設計與報告初稿；使用內容與團隊的審查方式見另行繳交的「AI 使用聲明書」。

## 授權

程式碼採 [MIT License](LICENSE)。資料的授權依各資料來源的規定。
