# 資料說明

## raw/jcic_town_type_flow.csv

聯徵中心「住宅貸款統計查詢網」的鄉鎮市區 × 建物類別 × 季房貸統計，由 `scripts/fetch_jcic_town_type.py` 抓取。

- **來源：** 財團法人金融聯合徵信中心，住宅貸款統計查詢網，https://member.jcic.org.tw/main_member/MorgageQuery.aspx （引用時請註明來源，網站規定不得做為商業使用）
- **查詢條件：** 資料性質＝流量（該季新增房貸）；統計值＝平均數；期間 2009Q1–2026Q2；建物類別＝公寓、電梯大廈、別墅、透天厝；其他條件不區分
- **揭露原則：** 該季有房貸但不到 10 筆時，所有數值欄位都是「．．．」（遮蔽）；該季完全沒有房貸則不會出現。個別欄位缺值顯示為「－」（利率 4 列、鑑估成數 38 列）。分析前請把這兩種符號轉成缺值
- **抓取日期：** 2026/11/23，見 `fetched_at` 欄位

### 抓取結果摘要（2026/11/23）

- 查詢 365 個鄉鎮市區 × 4 種建物類別＝1,460 組，全部成功（285 組完全沒有資料）
- 共 45,449 列，其中 20,836 列遮蔽、24,613 列有數值；無重複列
- 有數值的鄉鎮數：透天厝 257、電梯大廈 216、公寓 180、別墅 28（別墅資料太少，不建議用於主要分析）
- 同一鄉鎮同一季同時有透天厝與電梯大廈數值的資料格：6,288 格，分布在 188 個鄉鎮；其中 62 個鄉鎮有 60 季以上、42 個鄉鎮 70 季都有
- 與官方表五（鄉鎮市區別流量，所有建物類別合計）對照：四種建物類別的筆數合計，中位數約占表五總筆數的 87%（其餘為套房、樓中樓、其他）。只有台中市西區、南區在 2009–2017 年有 22 格合計超過表五，可能是兩區的地址歸屬口徑不同，使用時要注意

| 欄位 | 說明 |
|---|---|
| city_code, city | 縣市代碼與名稱（查詢網的代碼） |
| town_code, town | 鄉鎮市區代碼與名稱（目前的行政區名稱） |
| type_code, type | 建物類別代碼與名稱：01 公寓、02 電梯大廈、04 別墅、05 透天厝 |
| period | 季別，例如 2024Q3 |
| stat | 統計值（平均數） |
| n | 樣本數（該季新增房貸筆數） |
| credit_balance_k | 平均授信餘額（千元） |
| line_of_credit_k | 平均授信額度（千元） |
| appraisal_k | 平均鑑估值（千元） |
| ltv_mean, ltv_median, ltv_weighted | 核貸成數（%）：算術平均、中位數、加權平均 |
| rate | 平均貸款利率（%） |
| floor_area_m2 | 平均建物面積（平方公尺） |
| appraisal_to_price | 鑑估成數（%）＝鑑估值 ÷ 買賣契約價格 |

## raw/jcic_fetch_log.csv

每次查詢的紀錄（狀態 ok／empty／error）。`empty` 代表該鄉鎮該建物類別所有季別都不到 10 筆；`error` 的組合在重新執行抓取程式時會自動補抓。

## raw/gis/（2026/11/23 下載）

| 檔案 | 來源 |
|---|---|
| town_boundary.zip | 內政部國土測繪中心，鄉鎮市區界線（TWD97 經緯度），https://data.gov.tw/dataset/7441 |
| flood_350mm_24hr.zip、flood_500mm_24hr.zip、flood_650mm_24hr.zip | 經濟部水利署，第三代淹水潛勢圖（全臺合併檔），https://data.gov.tw/dataset/25766 |
| flood_points_5yr.csv | 國家科學及技術委員會，近 5 年淹水災點資料（2021–2025），https://data.gov.tw/dataset/130016 |
| village_boundary.zip（2026/12/04 下載） | 內政部國土測繪中心，村里界圖（TWD97 經緯度），版次 1151126，https://data.gov.tw/dataset/7438 |

另有 raw/jcic_table05_town_flow.ods：聯徵「購置住宅貸款統計資訊」表五（鄉鎮市區別流量，所有建物類別合計）。

raw/village_households_11510.csv（2026/12/04 下載）：內政部戶政司，村里戶數、單一年齡人口（新增區域代碼），115 年 10 月，https://data.gov.tw/dataset/77132 。「區域別代碼」即村里界的 VILLCODE（7,781 個村里中 7,780 個對得上）。

以上 gis 圖資與戶數資料皆採政府資料開放授權條款第 1 版。

raw/income_village_108.csv、income_village_112.csv（2026/12/04 下載）：財政部財政資訊中心，綜合所得稅所得總額全國各縣市鄉鎮村里統計分析表（108、112 年度，單位千元），https://data.gov.tw/dataset/103066 。由 `scripts/fetch_income.py` 下載並整理為 processed/town_income.csv（各鄉鎮「合計」列的中位數與平均數；新竹市、嘉義市以納稅單位加權平均各區中位數）。

實價登錄（2026/12/04 下載）：內政部地政司，不動產成交案件實際資訊資料供應系統，季資料 101S2–115S3，https://plvr.land.moi.gov.tw/DownloadOpenData （政府資料開放授權條款第 1 版）。由 `scripts/fetch_plvr.py` 下載；原始壓縮檔（每季約 20 MB）與篩選後的住宅買賣明細 plvr_residential.csv.gz（約 200 萬筆）放在 OneDrive 以外的快取資料夾 `%LOCALAPPDATA%/frontier-flood/plvr`（可用環境變數 PLVR_CACHE 指定），不放進專案資料夾。篩選條件見程式說明。

未使用的資料：TCCIP 網格化觀測日雨量須於「氣候變遷資料商店」填寫申請表、限申請計畫使用，不符合本研究「只用公開資料、不需申請」的原則，因此本研究不建立以實際降雨為基礎的淹水衝擊。

## processed/（由程式產生）

| 檔案 | 內容 |
|---|---|
| town_flood_risk.csv | 各鄉鎮在 350／500／650 mm 情境下，淹水深度 ≥0.3／0.5／1.0 公尺的面積與比例。兩種指標：`share_dXX_S`＝淹水面積 ÷ 鄉鎮面積；`hhshare_dXX_S`＝戶數加權（Σ 村里戶數 × 村里淹水面積比例 ÷ 鄉鎮戶數，即住在淹水潛勢範圍內的戶數比例）；`hh_dXX_S` 為淹水範圍內推估戶數、`hh_total` 為鄉鎮總戶數 |
| village_flood_risk.csv | 各村里的面積、戶數、淹水面積（`vkm2_`）、淹水面積比例（`vshare_`）與淹水範圍內推估戶數（`hh_`） |
| town_flood_points_year.csv | 各鄉鎮 × 年的淹水災點數（reported＝災情通報、sensor＝感測器） |
| town_crosswalk.csv | 聯徵鄉鎮名稱與分析單位代碼對照（嘉義市、新竹市各合併為一個單位） |
| panel_town_type_quarter.csv | 分析主面板：鄉鎮 × 建物類別 × 季，含淹水潛勢與災點 |
| panel_town_quarter.csv | 鄉鎮 × 季（表五），用於鄉鎮層級事件研究 |

## 完整重現步驟

環境：Python 3.13，套件版本見專案根目錄 requirements.txt（`pip install -r requirements.txt`）。

```
py scripts/fetch_jcic_town_type.py      # 約 1–2 小時，已有資料可跳過
python scripts/01_build_flood_risk.py
python scripts/02_build_flood_events.py
python scripts/03_build_panel.py
python scripts/fetch_income.py          # 綜所稅村里所得（需先有 03 產生的 town_crosswalk.csv）
python scripts/fetch_plvr.py            # 實價登錄，約 5 分鐘
python scripts/04_estimate.py           # 輸出 output/tables、output/figures、output/results_summary.json（會重寫整個 json）
python scripts/04b_extensions.py        # 正向對照、縣市層級推論、深淺水、學習檢定、所得異質性 → table11–13、fig6（json 的 ext）
python scripts/04c_house_prices.py      # 實價登錄房價 → table14、fig7（json 的 prices）
python scripts/04d_event_placebo.py     # 假事件檢定 → table18（json 的 placebo）
python scripts/05_calibrate_theory.py   # 兩種價格、壓力測試、鄉鎮指標 → table7、8、15–17、fig8（json 的 calibration）
python scripts/build_report.py          # 先執行 make_figures.py 以印刷尺寸重畫報告用圖，再產生報告與 AI 工具使用聲明書（.docx）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_pdf.ps1 "書面研究報告_淹水風險與房貸授信.docx" "AI工具使用聲明書.docx"
python scripts/pdf_vector_figures.py 書面研究報告_淹水風險與房貸授信.pdf
python scripts/clean_metadata.py 書面研究報告_淹水風險與房貸授信.docx 書面研究報告_淹水風險與房貸授信.pdf AI工具使用聲明書.docx AI工具使用聲明書.pdf
```
04 會重寫 results_summary.json，所以 04b、04c、04d、05 必須依序在 04 之後執行。
報告用的圖由 make_figures.py 依報告實際寬度（文字寬 15.2 cm）、8–9.5 pt 字級畫成 300 dpi PNG 與向量 PDF；估計程式存下的同名圖只是草圖，會被覆寫。
Word 2010 轉 PDF 最多保留約 200 dpi，所以 pdf_vector_figures.py 會把 PDF 中的圖原位換成向量圖（不影響排版）。
clean_metadata.py 要最後執行（Word 轉檔會重新寫入作者與產生程式）；它只清除隱藏字元與作者等中繼資料，不改動內容。

註：01 的村里層級切割約需 18 分鐘。延伸分析的輸出：
- table9_exposure_measure.csv：比較兩種淹水潛勢指標（模型一）
- table10_stacked_did.csv、fig5_event_study_stacked.png：2021、2023、2024、2025 年四次洪災的堆疊三重差分（模型二的多事件版本）。災點資料只有年份，事件季別一律設為第三季；受災組＝該年通報災點 ≥10 且事件窗（前 8 季至後 7 季）內沒有其他重大洪災，對照組＝該年 0 個災點且事件窗內沒有重大洪災。2022 年受災鄉鎮集中於臺北市、幾乎沒有透天厝資料，不列為事件

## 重新抓取或補抓

```
py scripts/fetch_jcic_town_type.py
py scripts/check_town_type_coverage.py
```
