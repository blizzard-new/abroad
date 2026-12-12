# UniWay 2026-12-10 交換指南驗收

以台北時間 2026-12-10 建立批次，於隔離工作區分支 `codex/seo-daily-20261210`（base `origin/main` `1e2a9896`）實作，未改動主工作樹或其他人未提交變更。比對最新 `main` 既有 97 篇指南、選題紀錄與全部待審 PR（`#432`、`#433` 均為 IG 視覺渲染改動，無待審文章）；12/6 以前之交換批次（含 `#422`–`#425`）皆已合併入 `main` 並納入查重排除。

選題方向參考 2026-12-07 每週 Google & Bing SEO 追蹤報告中的實際查詢訊號（「清華大學交換」Bing #5.0、「烏特列茲大學交換」Bing #5.0），兩個具體問題由編輯判斷選定，不虛構搜尋量或排名。

- **清華大學出國交換獎學金怎麼申請？A／B 類補助、GPA 門檻與自費選項核對表**（`nthu-exchange-scholarship-application`）。讀者遇到申請清大海外交換時，不確定是否符合 A／B 類獎學金門檻、該如何勾選自費備案與核對獲獎義務的問題，讀完能完成資格比對、補助上限與自費缺口試算、兩階段送件及獲獎後修課／返國檢核。既有 `exchange-scholarships` 與 `exchange-scholarship-obligations` 處理一般獎學金概覽與通用義務，本篇專攻清大校內雙門檻、A／B 類分級、自費雙邊複選、保證金與清大兩份法規條文差異。
- **烏特列茲大學交換宿舍 SSH 怎麼申請？抽籤、24 小時首付款與固定租期檢查表**（`utrecht-exchange-ssh-housing`）。讀者遇到赴荷蘭烏特列茲大學交換卻不了解無校有宿舍、SSH 保留房抽籤、24 小時大額首付款與固定租期限制的問題，讀完能完成雙邊登記與帳號狀態追蹤、21% 稅費與 28 天前取消試算，以及未中籤時的私人租屋備案與防詐查核。既有住宿文章涵蓋行前通用清單、臺大保留宿舍、韓國韓南宿舍、柏林退宿與法國 CAF，本篇獨立處理荷蘭 UU 與 SSH Short Stay 保留房機制。

## 官方來源與原創試算

以下官方一手正文皆於 2026-12-10 實際閱讀並存檔查核；完整適用年度與限制詳見兩篇 JSON 之 `sources` 欄位。

| 來源 | 核實內容與適用範圍 |
| --- | --- |
| [清大 2027 秋／2028 春海外交換公告](https://oga.site.nthu.edu.tw/p/405-1524-317252,c18680.php?Lang=zh-tw) · [2027 秋／2028 春申請簡章 PDF](https://oga.site.nthu.edu.tw/var/file/524/1524/img/254571745.pdf) | 核對一般交換 GPA 3.20／前 50% 與獎學金 GPA 3.40／前 20%、A 類 NT$15,000／月、B 類 NT$25,000 與 NT$30,000／月（最多 5 個月）、線上與紙本「願意自費」雙邊複選、修課計畫與志願數連動、10 志願規則及 NT$8,000 行政處理費。公告內文 113／114 學年度字樣差異已揭露。 |
| [清大出國交換生獎學金甄選辦法（113/12/18）](https://oga.site.nthu.edu.tw/var/file/524/1524/img/691364352.pdf) · [出國交換生甄選辦法（111/10/25）](https://oga.site.nthu.edu.tw/var/file/524/1524/img/4455/592809322.pdf) · [清寒出國交流獎學金要點（111/03/03）](https://oga.site.nthu.edu.tw/var/file/524/1524/img/4455/195144389.pdf) | 核對獲獎生大學部每學期至少 3 門經系所認定專業課及格（相對於一般生 3 門課）、出國前一個月與監護人簽約、一次性核發、提早返國比例歸還與返國一個月未繳件全額追繳、分階段棄權罰則（沒入保證金、學費 1/2 與全額），以及 113 年獎學金辦法與 111 年清寒要點在兼領規定上的條文差異（請讀者向承辦書面確認）。 |
| [清大外語能力標準表（2026.08.28）](https://oga.site.nthu.edu.tw/var/file/524/1524/img/214342577.pdf) · [海外交換計畫與常見問題專區](https://oga.site.nthu.edu.tw/p/412-1524-18680.php?Lang=zh-tw) | 核對 TOEFL iBT 79／新制 4、IELTS Academic 6.0、日／法／德／西／韓語門檻與不接受清單；核對前三志願人數顯示、4–6 週入帳、大學部修碩士課仍須滿 3 門專業課與大五下延畢限制。 |
| [UU Reserved Accommodation 總覽](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/ways-to-find-housing/uu-reserved-accommodation-programme) · [February 2027 梯次](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/ways-to-find-housing/uu-reserved-accommodation-programme/reserved-accommodation-february-2027) · [September 2027 梯次](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/ways-to-find-housing/uu-reserved-accommodation-programme/reserved-accommodation-september-2027) · [September 2026 梯次](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/ways-to-find-housing/uu-reserved-accommodation-programme/reserved-accommodation-september-2026) | 核對無校有宿舍、保留房三項資格、2027 年 2 月兩種固定租期（2027-02-04 至 07-06／08-16）、三類房型月租區間、€113 訂房費、€83 寢具組、21% 稅費、€2,500–€4,500 首付款、四波進場時間、不適用租屋補助、禁止重複訂房及 2027 年 9 月條款待 2027 年 4 月前更新。 |
| [UU Housing: What to expect](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/what-to-expect) · [Housing Budget](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/what-to-expect/housing-budget) · [Housing FAQ](https://www.uu.nl/en/education/exchange-students/arriving-and-living/housing/faq-and-contact-info) | 核對私人市場月租與前置費、2016 年起禁止向房客收仲介費、荷蘭租賃法一生限簽一次 Short Stay、錯過抽籤候補、周邊城鎮清單、停留逾 4 個月市政地址登記與 `studentservices@uu.nl` 免費防詐查核。 |
| [SSH Short Stay booking process](https://help.sshxl.nl/en/articles/375189-short-stay-booking-process) · [Rental payments](https://help.sshxl.nl/en/articles/368419-rental-payments-for-short-stay) · [Cancellation](https://help.sshxl.nl/en/articles/407877-short-stay-cancellation) | 核對 60 分鐘第一步確認（並對照 UU 舊頁 15 分鐘差異）、24 小時付款與可延長一次 24 小時、拒收國際電匯與可刷家人卡、6 個月以下 21% VAT、無押金可退、一學期生抵達前後一次結清餘款、28 天前取消扣 €106.50＋€113，以及開租後剩餘 3 個月以上尋找承接人條件。 |

原創假設試算皆經 Python `Decimal` 逐項驗算：
- **清大篇（假設交換 5 個月與假設自費總預算 NT$220,000）**：A 類 5 個月 `NT$15,000 × 5＝NT$75,000`（4 個月 `NT$60,000`），自籌差額 `NT$220,000－NT$75,000＝NT$145,000`；B 類 5 個月分別為 `NT$25,000 × 5＝NT$125,000` 與 `NT$30,000 × 5＝NT$150,000`；提早 2 個月返國比例差額 `NT$15,000 × 2＝NT$30,000`。
- **烏特列茲篇（假設單人房月租 €750.00、5 個整月基準，不含另計清潔費）**：5 個月總租金 `€750.00 × 5＝€3,750.00`，21% 稅費 `€3,750.00 × 0.21＝€787.50`，加訂房費 `€113.00` 與寢具組 `€83.00` 共 `€4,733.50`；預繳 3 個月加稅費與費用首付款 `€2,250.00＋€787.50＋€113.00＋€83.00＝€3,233.50`，餘款 2 個月 `€1,500.00`（合計 `€4,733.50`）；28 天前取消固定扣款 `€106.50＋€113.00＝€219.50`，預估退款 `€3,233.50－€219.50＝€3,014.00`。

## 攝影與裁切

清大旺宏館由 Yu tptw 攝影（CC BY-SA 4.0），烏特列茲科學園區 Casa Confetti 學生住宅由 Jeroen Komen 攝影（CC BY-SA 2.0）。兩張皆經實拍原圖目視、中央裁切、縮放與 WebP（q=94）轉檔為 `1536×1024`，檔案大小分別為 `300,656` 與 `410,658` bytes（均低於 450 KB），並已目視檢查 3:2 與手機 2:1 裁切。註：網站現有 `seo_articles.py` 渲染器在署名處固定附加 `/ Pexels` 後綴，本批不改動共用程式碼，已於 `image_caption`、`image_credit.source_url` 與授權清單明確揭露實際 Wikimedia Commons 來源與 CC 授權。[攝影來源和授權](seo-editorial-photography-2026-12-10.json)

## 本機驗收

- `scripts/check_editorial.py --base-ref origin/main`：99 篇文章全數通過（0 錯誤；原 97 篇 URL、刊載日與 `lastmod` 未變）。
- SEO 單元與整合測試（`tests/test_seo_articles.py`、`test_seo.py`、`test_seo_content.py`、`test_seo_quality.py`、`test_seo_reporting.py`）：**226 passed**（0 failed）。
- 桌機與手機 E2E 瀏覽器測試（`tests/e2e/test_seo_articles.py`、`test_seo_pages.py`、`test_seo_analytics.py`）：**112 passed**（0 failed）；修正烏特列茲篇單一異體字 `晩`→`晚` 後，另重跑編輯檢查（99 篇通過）、226 項 SEO 測試、6 組無 JS 驗收、兩篇新文手機 E2E＋無 JS 閱讀旅程與頁面／分析 E2E（15 passed）均通過。
- 停用 JavaScript 瀏覽器驗收：兩篇於 320、390、1440 px 共 6 組全數通過，驗證標準網址、社群圖、`Article`／`BreadcrumbList`／`FAQPage` JSON-LD、Sitemap 日期（`2026-12-10`）、1536×1024 圖片載入與署名連結、原生 FAQ 展開、表格橫向捲動、5 步驟 HTML 圖解、無水平溢位與站內連結 200 OK；已逐張目視 2 張原圖、2 組裁切對照與 8 張頁面截圖。[無 JavaScript 驗收](seo-editorial-browser-2026-12-10.json) · [截圖](seo-editorial-previews/2026-12-10)
- 套件重建與外部載入驗證：以 `uv build --wheel` 自隔離短路徑建置 wheel（`2,536,849,746` bytes），逐位元核對 **406** 檔（含 99 篇 JSON、99 張 WebP、61 份 CSS 與字型），兩篇皆自專案目錄外之解壓位置載入並完成渲染，驗證後已移除暫存建置目錄。
- 本機額外檢查 `scripts/export_openapi.py --check` 仍回報既有主分支之 OpenAPI 規格差異（本批未修改任何 API 路由或規格，未更動 `official_data`）。
