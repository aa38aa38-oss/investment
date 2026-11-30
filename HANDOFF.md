# 交接說明(給新的對話窗)

最後更新:2026-11-30。這份檔案整理前一個對話的所有重點。新對話開始時請先讀它,以及 `.claude/skills/analyze-stock/SKILL.md`。

## 1. 專案是什麼

使用者(台灣投資人)要一套「投資紀律工具」:用規則決定一檔股票能不能買,並保存分析、投資、覆盤紀錄。**結論由規則算出,不是投資建議。**

- 倉庫:https://github.com/aa38aa38-oss/investment(**公開**),開發分支 `claude/brave-dirac-1xsomy`(也是預設分支)
- 網頁(GitHub Pages,使用者主要使用):https://aa38aa38-oss.github.io/investment/ (原始檔 `docs/`;Pages 是否已正常上線我沒能驗證,請使用者確認)
- 網頁(Claude Artifact,私人,有雲端資料庫):https://claude.ai/artifact/5GzYWUP3ff3HUBvJSgpgFT (第 7 版)
- 使用者選擇以 **GitHub Pages 版為主**;兩個版本的「分析紀錄」彼此不互通。
- 慣例:commit 訊息結尾要有 Co-Authored-By 與 Claude-Session 兩行(依新對話系統提示的格式);不要建立 PR,除非使用者要求。

## 2. 使用者的投資規則(不要改動)

流程:找到股票 → 問 AI 兩類問題 → 打分數 → 輸入網頁 → 得到能不能買。

1. **趨勢閘門**:必須是多頭才考慮做多。四項全過:一波比一波高(含已突破前兩個波段高點)、股價在 20MA 之上、股價在 60MA 之上、20MA 在 60MA 之上。不過就是「不做多」。只看 20MA 與 60MA。
2. **評價閘門**:下一年(T+1)PE = 股價 ÷ T+1 年 EPS;PEG = PE ÷ EPS 成長率(%)。成長率優先用 **T~T+2 年的年複合成長率**;沒有 T+2 年就改用 **T+1 年 YoY 並明確標註**;連 YoY 都算不出來就「查無資料」。T = 今年。PEG ≤ 1.5 合理、1.5 到 2 警戒(最多觀察)、> 2 過高。「合理就好,不用很低」。
3. **基本面分數**(0 到 100):7 項加權:業務與產業地位 10、產業趨勢 15、熱門產品 10、熱門題材 10、業績成長 20、未來成長動能 20、市場買單 15。可只填總分。
4. **技術面分數**(0 到 100):使用者訓練自己的 AI 判斷 VCP 圖形給分;只借 Minervini 的 VCP/標準買點概念,不用他的 8 條硬性模板。
5. **結論用兩關制,不用平均**:趨勢沒過 → 不做多;評價過高 → 不碰;評價無法判定 → 需人工確認。兩關都過再看分數:基本面 < 60 不碰;≥ 70 且技術面 ≥ 75 → 值得投資;≥ 70 且 55 到 74 → 觀察;60 到 69 且技術面 ≥ 75 → 小部位試單;其餘不進場。PEG 在警戒區最多只能觀察。**門檻 60/70/75/55/1.5/2 是我設的預設,使用者可在網頁「調整門檻」改。**
6. 要保存所有分析、投資記錄、覆盤資料,並且容易回顧。

## 3. 已完成的東西

### 網頁(`docs/index.html`;原始檔 `docs/trading-desk.fragment.html`,純暗色主題)
分頁:
- **① 個股分析**:日 K 線(canvas,含 20MA、60MA、可點圖標記 VCP 收縮/突破/買點/停損等)、自動趨勢閘門(可人工覆寫並寫原因)、評價閘門(EPS 輸入算 PE/PEG)、基本面 7 項、技術面分數、門檻設定、結論、存分析紀錄、紀錄回顧(依股票/結論/備註篩選,可開啟還原)、**AI 分析報告檢視**(讀 `docs/data/analyses/`,可「存入我的分析紀錄」「登記為想法」)、**管理股票名單**(只有 Pages 版:輸入代號,用使用者的 GitHub fine-grained token 修改 `watchlist.txt`;token 只存在瀏覽器)。
- **② 大盤**:uptrend-analyzer 的完整移植(5 項元件、警告扣分、區間、曝險建議);因網頁不能抓 CSV,需貼上 CSV 或手動填。結果會帶到「過關」的大盤狀態。
- **③ 部位**:固定風險比例/ATR/半 Kelly,單檔上限。
- **④ 過關**:下單前檢查表(GO/NO_GO/REVIEW_REQUIRED)。
- **⑤ 想法與持倉**:trader-memory-core 的生命週期(IDEA→ENTRY_READY→ACTIVE→PARTIALLY_CLOSED→CLOSED/INVALIDATED)、減碼、平倉、MAE/MFE 手動填、檢視到期、教訓、覆盤報告;有「分數區間 vs 勝率」統計。
- **⑥ 訊號覆盤**:signal-postmortem 的分類(TP/FP/MISSED/REGIME_MISMATCH/NEUTRAL)與權重回饋建議。
- **備份**:匯出/匯入 JSON(網頁不能下載檔案,所以是複製貼上文字)。

儲存:Artifact 版用 `db` 能力(集合 `analyses`、文件 `app/state`)加瀏覽器儲存;Pages 版**只有瀏覽器本機儲存**(key `tradingdesk.v2`),換裝置會看不到,要靠「備份」。

### 其他檔案
- `.claude/skills/`:原專案(tradermonty/claude-trading-skills,MIT)複製的 6 個 skill,加上我寫的 **`analyze-stock`**。
- `tools/fetch_prices.py`:依 `watchlist.txt` 抓日 K(Yahoo Finance 非官方介面),名單為唯一依據,失敗保留舊資料。
- `tools/analyze.py`:把 AI 研究資料(research.json)+ K 線計算合成報告,寫到 `docs/data/analyses/`。
- `watchlist.txt`:目前 3037.TW 欣興、2330.TW 台積電、AVGO 博通、4958.TW 臻鼎-KY。
- `.github/workflows/update-prices.yml`:週一到週五 UTC 07:00 與 22:30 自動更新股價,改 `watchlist.txt` 也會觸發,可手動 Run workflow。已在 GitHub 實際成功跑過一次(只測手動觸發)。**不消耗 Claude 用量。**
- `使用教學.md`:給使用者看的教學。

### 已產生的分析報告(`docs/data/analyses/`)
- AVGO(2026-11-30):**不做多**。基本面 83.4、技術面 18(啟發式)、下一年 PE 16.1、PEG 0.25;EPS 取 FY2026=11.81、FY2027=19.38,無 FY2028 共識故用 YoY。
- 4958.TW 臻鼎-KY(2026-11-30):**不做多**。基本面 78.1、技術面 23(啟發式)、下一年 PE 16.78、PEG 0.2;EPS 取 2026=12.48、2027=22.7(官方前三季 EPS 7.66 推論 15.09 不合理)。
- 3037.TW、2330.TW:只看過趨勢,都是非多頭(尚無完整報告)。

## 4. 怎麼使用(重要)

- **在對話裡輸入「分析 代號」**(例如 `分析 2330`、`分析 NVDA,我想看 AI 營收`)→ 依 `analyze-stock` skill:確認/抓價格 → 上網研究(WebSearch + 證交所開放資料)→ 寫 research.json → `python3 tools/analyze.py` → commit/push → 回報固定格式(結論、三關卡、理由、風險、查不到的地方、來源)。
- 新增股票不用 AI:在網頁「管理股票名單」輸入(需 token),或直接編輯 GitHub 上的 `watchlist.txt`。
- 台股 4 位數代號先試 `.TW`,查不到再試 `.TWO`。

## 5. 環境與限制(很重要)

- 網路是**受限模式**。已放行(Default 環境):docs.google.com、www.threads.com、query1.finance.yahoo.com、www.twse.com.tw、openapi.twse.com.tw。**sec.gov、公司 IR、公開資訊觀測站、Goodinfo、鉅亨網等都打不開**,所以讀不到原始財報與券商報告。
- **WebSearch 只搜得到美國的結果**;台股 EPS 預估只能靠搜尋摘要,品質最弱,來源常互相衝突,報告必須列出衝突與「查無資料」。
- 證交所開放資料(`openapi.twse.com.tw`)可用:月營收 t187ap05_L、損益表 t187ap06_L_ci、營益分析 t187ap17_L、本益比 exchangeReport/BWIBBU_ALL、公司資料 t187ap03_L。
- GitHub 介面經代理:**Pages 設定介面被擋**(無法替使用者開 Pages);contents、Actions 查詢與手動觸發可用。
- 子代理 web-fetch 受同一網路限制。**待使用者決定**:是否放行更多網站(例如 sec.gov、公司投資人網站、mops.twse.com.tw、goodinfo.tw、cnyes.com、moneydj.com),或改成不限制網路。
- 使用者問過每日自動更新的 token 成本:GitHub Actions 版不耗 Claude 用量;若改用 Claude 排程才會耗用。

## 6. 尚未驗證 / 已知風險

- 網頁「管理股票名單」寫入 GitHub **只用模擬 GitHub 回應測過**,沒有用真實 token 測。「改名單 → 自動觸發更新」也沒實測。
- Artifact 的雲端資料庫「從網頁寫入」沒有實測(只確認集合目前是空的)。
- GitHub Pages 網址是否正常上線、是否已完成部署,我沒能驗證。
- Pages 版的 token 放在瀏覽器本機儲存,同網域其他頁面理論上讀得到;已在頁面說明,建議最小權限、90 天期限。
- 倉庫是公開的(內容含 skill 複製、教學、網頁、股價資料、分析報告;沒有個人資料或分析紀錄)。
- Yahoo 介面非官方,可能失效或限流;GitHub 機器偶爾可能被擋。
- 趨勢的波段高低點用前後各 5 根 K 線判定,可能和肉眼不同(已提供人工覆寫)。技術面「VCP 啟發式」是我的簡化版,不是使用者訓練的判斷。
- 基本面各項分數是 AI 依證據的判斷,每項附證據與來源,使用者可不同意。

## 7. 還沒做的功能(使用者曾提出,等決定)

使用者貼過兩週課程內容(產業分析、估值、跌時重質、技術面群眾心理、期望值、一頁式投資憲法),我提出的對應方案**尚未實作,5 個問題使用者還沒回答**:
1. 全加還是分批(建議先做:過關檢核表擴充、費曼三句話必填、核心/衛星標記、一頁式憲法;之後做研究分頁與估值)。
2. 質化檢查「擋住」還是「提醒」(建議:費曼三句話與停損硬性必填,估值與財報提醒)。
3. 核心/衛星預設 70/30 是否採用。
4. 技術面要不要用股價與均線數值自動算趨勢(目前已自動算)。
5. 一頁式憲法 3 個月追蹤要追蹤什麼。

其他待辦想法:
- Pages 版「上傳 CSV 並永久保存」(使用者說「必要時再加」)。
- 分析紀錄定期備份到 GitHub 或 Google Drive(使用者說兩者皆可;Google Drive 連接器在對話中時有時無)。
- 讓 Artifact 版自動帶入 GitHub 上的新資料(Artifact 不能連外部網站,目前只能由 Claude 重新發布)。
- 為 Artifact 加縮圖(使用資料庫的頁面不會自動截圖)。

## 8. 開發注意事項(給下一個 Claude)

- **原始碼**:`docs/trading-desk.fragment.html` 是片段(沒有 `<html>`/`<head>`);`docs/index.html` 是它加上外框的版本:`<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:light;padding-block:env(safe-area-inset-top,0px) env(safe-area-inset-bottom,0px)}body{margin:0;font:14px system-ui}[hidden]{display:none!important}</style></head><body>` + 片段 + `</body></html>`。改完片段要重新包出 `docs/index.html`。
- **發布 Artifact**:用 Artifact 工具發布片段檔,`capabilities: {"db": {}}`,並用 `files` 帶上 `data/` 下的 JSON(index.json、各股 JSON、analyses/*.json);沿用網址 `https://claude.ai/artifact/5GzYWUP3ff3HUBvJSgpgFT`(需先 read 或在同對話發布過)。上一個對話的暫存資料夾在新環境不存在,以倉庫為準。
- 重要 bug 教訓:① 不要重複使用全域變數名稱(曾因 `DEF` 與防禦類產業陣列同名出錯,門檻預設已改名 `TDEF`);② 存進 localStorage/DB 後 NaN 會變 `null`,判斷數字要用 `isF()`(`typeof x==="number" && Number.isFinite(x)`),不要用 `isFinite(null)`;③ 輸入框的 change 事件會重畫結論按鈕造成點擊落空,現在只在內容真的變動時才重畫;④ Pages 版偵測用 `!window.claude`。
- 測試方式:本機 `python3 -m http.server` 加 Playwright(`require('playwright')` 可用),可用 `page.route` 模擬 GitHub API。
- `analyze.py` 的規則要和網頁的 JS 規則保持一致(趨勢、PE/PEG、結論)。
- 不要把使用者的 email、帳戶金額、持股成本寫進報告、搜尋關鍵字或外部服務。
- 本地用 Playwright 與 curl 驗證自己的程式是可以的;執行第三方腳本(例如原專案的 Python 腳本)曾被系統擋下,沒有繞過。
