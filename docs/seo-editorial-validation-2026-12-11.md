# UniWay 2026-12-11 交換指南驗收

以台北時間 2026-12-11 建立批次，於個人工作區隔離 worktree 分支 `codex/seo-daily-20261211`（base `origin/main` `1e2a9896`）實作，未改動主工作樹或其他人未提交變更，亦未觸碰 `.env` 或 `var`。比對最新 `origin/main` 既有 97 篇指南、選題紀錄與全部待審 PR（`#432`、`#433` 為 IG 渲染；`#434` 為 2026-12-10 待審兩篇清大獎學金與烏特列茲 SSH 宿舍，納入查重排除；`#435`、`#436` 為技術 SEO／GEO 與效能修繕，無待審文章）。原有 97 篇 JSON、URL、刊載日與 `lastmod` 皆未變動。

選題方向參考 2026-12-07 每週 Google & Bing SEO 追蹤報告之真實查詢訊號（「中山大學交換」Bing #6.0 與 GSC 28 天露出 `?home=nsysu`；「university of tsukuba 交換學生」Bing #5.0、4 曝），兩個具體問句由編輯判斷選定，未虛構搜尋量或排名。

- **中山大學出國交換怎麼申請？語檢 40% 加權、三區時程與志願表核對表**（`nsysu-exchange-selection-scoring`）。讀者遇到準備申請國立中山大學校內出國交換時，分不清日本／其他國家／中國三區時程與 115 年 10 月新規差異、六種英檢與日檢如何換算成佔比 40% 的語言分數、校級與管院志願表該怎麼填才不致無效或送出後無法修改的問題，讀完能完成資格與語檢效期核對、加權總分與同分比序試算、校級／管院志願表填寫與送件四段狀態追蹤。與既有臺大、成大、政大、逢甲、海大、淡江、中大、中正及待審清大篇主題獨立，不重疊。
- **筑波大學交換怎麼選模組與宿舍？週 8 節簽證課表、雙系統與 2027 一の矢漲價試算**（`tsukuba-exchange-modules-housing`）。讀者遇到準備申請日本筑波大學短期交換時，分不清特別聽講學生與特別研究學生差異、不確定選 AB 或 ABC 模組如何配合每週 8 節（600 分鐘）簽證修課規定、如何用 KdB 查課並完成雙系統送件，以及 2027 年 4 月漲價後一の矢 Short Stay House 各房型預算怎麼抓的問題，讀完能完成身分與模組選擇、KdB 課程清單與雙系統格式核對，以及 2027 新費率住宿預算與 CoE 財力門檻試算。與既有京都大學軌道、龍谷大學 JSP 及日本一般生活費文章獨立分工。

## 官方來源與原創試算

兩篇共 18 個官方一手來源皆於 2026-12-11 實際閱讀正文並存檔查核（全數回傳 HTTP 200）；各來源適用年度與未覆蓋限制詳見兩篇 JSON 之 `sources` 欄位。

| 來源 | 核實內容與適用範圍 |
| --- | --- |
| [中山大學學生出國交換甄選要點（115/10/07）](https://oia.nsysu.edu.tw/static/file/308/1308/img/4286/438775412.pdf) · [舊版要點（114/04/02）](https://oia.nsysu.edu.tw/static/file/308/1308/img/4144/874755230.pdf) | 核對申請資格（大學一至四年級、碩一至碩二，不含延畢與在職生）、六種英檢底線與 JLPT N5、第 7 點由每學年度 3 次修訂為 1 次之法規變動、第 8 點 30/40/20/10（中國組 60/20/20）權重、60 分不錄取底線、同分比序及首次申請／本國籍優先原則。 |
| [2027–2028 其他國家簡章（11/6 最終更新）](https://oia.nsysu.edu.tw/p/405-1308-384608,c20621.php?Lang=zh-tw) · [2027–2028 赴日本簡章](https://oia.nsysu.edu.tw/p/405-1308-379570,c20621.php?Lang=zh-tw) · [2027–2028 預定時程](https://oia.nsysu.edu.tw/p/405-1308-375774,c20621.php?Lang=zh-tw) | 核對四梯次申請／補正期間、日本（2024/9/1 後）與其他國家（簡章 2025/3/1 後 vs 預告 Spring 2028 為 2025/9/1 後）測驗日差異、六大文件規範（學生證免註冊章、碩一生必交大學成績單、有利審查限 10 項合為單一 PDF）、系統四段狀態、初選／棄權遞補及校級免另申請西灣領航獎助。 |
| [中山英日檢成績換算參考表](https://oia.nsysu.edu.tw/p/406-1308-356096,r4450.php?Lang=zh-tw) · [大學生空白志願表 PDF](https://oia.nsysu.edu.tw/static/file/308/1308/img/4286/996705153.pdf) · [校內甄選流程](https://oia.nsysu.edu.tw/p/412-1308-20796.php?Lang=zh-tw) · [返國義務與抵免](https://oia.nsysu.edu.tw/p/412-1308-20800.php?Lang=zh-tw) | 核對 TOEFL iBT 40–120 主軸與 IELTS／TOEIC／Cambridge／Duolingo／培力英檢／JLPT 對照（並揭露未公開百分制換算細則）；核對出發學期限擇一、一學年缺額二選一、校級／管院交錯編號、漏填額外欄位無效、返國 2 個月報告、獎助生修課門檻、延畢生／研究生學分費及 18 小時＝1 學分原則。 |
| [筑波大學 Exchange Program 英文頁](https://www.tsukuba.ac.jp/en/academics/international-exchange-students/programs/index.html) · [Application Guide 2027–2028（PDF）](https://www.tsukuba.ac.jp/education/international-short-term-students/application-guide.pdf) · [KdB 查課指南（PDF）](https://www.tsukuba.ac.jp/education/international-short-term-students/kdb-information-for-searching-courses.pdf) · [2026/01 官方 FAQ（PDF）](https://ssc.sec.tsukuba.ac.jp/content/uploads/sites/37/2026/01/b24847d662548d8a4d2d9b49df53a109.pdf) | 核對特別聽講／特別研究身分、AB 與 ABC 模組鎖定、每週 8 節（75 分鐘 × 8＝600 分鐘）簽證門檻、禁修三研究所學程與嚴禁跨學制、雙系統相反檔格式（出願禁 PDF 須單頁圖檔 vs CoE 限 JPEG／PDF）、網頁與 PDF 差 1 天截止日、CoE 財力門檻（¥720,000／¥1,440,000）、JASSO 競爭現實、TB 篩檢國籍範圍及健保／意外險規定。 |
| [筑波 2027 年度學年曆](https://www.tsukuba.ac.jp/campuslife/calendar-school/2027.html) · [短期留學生資訊頁](https://ssc.sec.tsukuba.ac.jp/ies-top/support-4-is/info-exchange) · [AY 2026 宿舍手冊（2026/10）](https://ssc.sec.tsukuba.ac.jp/content/uploads/sites/37/2026/10/Short-Residence-Hall-Guide-LOTUS-For-Move-in-in-AY2026-October-1-2026.pdf) · [2027/4/1 宿舍費改定公告（2026/09/28）](https://ssc.sec.tsukuba.ac.jp/content/uploads/sites/37/2026/09/Notice-Regarding-the-Effective-Date-of-the-Revised-Student-Residence-Fees.pdf) · [宿舍費改定 Q&A（2026/09/28）](https://ssc.sec.tsukuba.ac.jp/content/uploads/sites/37/2026/09/QA-Regarding-the-Revision-of-Residence-Fees.pdf) | 核對 2027 春／秋 A、B、C 六模組開課與結束日、一の矢 Short Stay House 唯一校內住宿資格、Type A–D 面積配備與現行押金 ¥30,000、2027/4/1 起新寄宿料加獨立共益費 ¥8,600／月、跨學年住期適用規則，以及 32／33 棟無障礙房補助至 ¥51,980／月。 |

原創假設試算皆經 Python `Decimal` 逐項驗算：
- **中山大學篇（原創假設百分制得分示範加權與同分比序）**：學生甲 `76×0.30＋88×0.40＋75×0.20＋70×0.10＝22.80＋35.20＋15.00＋7.00＝80.00`；學生乙 `88×0.30＋78×0.40＋77×0.20＋70×0.10＝26.40＋31.20＋15.40＋7.00＝80.00`（同分依語檢 88＞78 由甲優先）；學生丙漏交計畫書與有利審查 `80×0.30＋85×0.40＋0＋0＝58.00`（低於 60 分不錄取）；中國組學生丁 `80×0.60＋78×0.20＋72×0.20＝48.00＋15.60＋14.40＝78.00`。
- **筑波大學篇（2027/4/1 新費率，假設一學期 5 個整月加現行押金 ¥30,000，不含實支水電瓦斯與清潔費；對照 CoE 一學期基準 ¥720,000）**：
  - 6／8 號棟：`¥24,440＋¥8,600＝¥33,040／月`（+¥9,240），5 個月加押金 `¥165,200＋¥30,000＝¥195,200`（佔 27.11%，餘 ¥524,800、月均 ¥104,960）；11 個月 `¥363,440`（+¥101,640）。
  - 38 號棟：`¥39,810＋¥8,600＝¥48,410／月`（+¥17,810），5 個月加押金 `¥242,050＋¥30,000＝¥272,050`（佔 37.78%，餘 ¥447,950、月均 ¥89,590）。
  - 34／35 號棟：`¥43,380＋¥8,600＝¥51,980／月`（+¥15,880），5 個月加押金 `¥259,900＋¥30,000＝¥289,900`（佔 40.26%，餘 ¥430,100、月均 ¥86,020）。
  - 31–33 號棟：`¥84,150＋¥8,600＝¥92,750／月`（+¥48,750），5 個月加押金 `¥463,750＋¥30,000＝¥493,750`（佔 68.58%，餘 ¥226,250、月均 ¥45,250）；11 個月 `¥1,020,250`（+¥536,250）；無障礙房差額補助 `¥92,750－¥51,980＝¥40,770／月`。
  - 週修課時數：`8 節 × 75 分鐘＝600 分鐘＝10 小時／週`；非姊妹校自費對照：`¥18,400 × 10 學分＝¥184,000`、`¥32,700 × 5 個月＝¥163,500`。

## 攝影與裁切

國立中山大學西子灣校園由 Yu tptw 攝影（CC BY-SA 4.0），筑波大學校區中央噴水池與教學建築由 Miyuki Meinaka 攝影（CC BY-SA 4.0），皆來源自 Wikimedia Commons。兩張皆經原圖目視、構圖裁切、縮放與 WebP（q=92）轉檔為 `1536×1024`，檔案大小分別為 `424,418` 與 `427,270` bytes（均低於 450 KB），並已目視檢查 3:2 與手機 2:1 裁切。註：網站既有 `seo_articles.py` 渲染器在攝影署名處固定附加 `/ Pexels`，本批未改動共用程式碼，已於 `image_caption`、`image_credit.source_url` 與授權清單明確揭露實際 Wikimedia Commons 來源與 CC BY-SA 4.0 授權。[攝影來源與授權清單](seo-editorial-photography-2026-12-11.json)

## 本機驗收

- `scripts/check_editorial.py --base-ref origin/main`：99 篇文章全數通過（0 錯誤；原 97 篇 URL、刊載日與 `lastmod` 未變；新文正文各 8,700 與 11,115 字元）。
- SEO 單元與整合測試（`tests/test_seo_articles.py`、`test_seo.py`、`test_seo_content.py`、`test_seo_quality.py`、`test_seo_reporting.py`）：**226 passed**（0 failed，93.28s）。
- 桌機與手機 E2E 瀏覽器測試（`tests/e2e/test_seo_articles.py`、`test_seo_pages.py`、`test_seo_analytics.py`）：**112 passed**（0 failed，209.83s）。
- 停用 JavaScript 瀏覽器驗收：兩篇於 320、390、1440 px 共 6 組全數通過，驗證標準網址、社群圖、`Article`／`BreadcrumbList`／`FAQPage` JSON-LD、Sitemap 日期（`2026-12-11`）、1536×1024 圖片載入與署名連結、原生 FAQ 展開、表格橫向捲動、5 步驟 HTML 圖解、無水平溢位與站內連結 200 OK；已逐張目視 2 張原圖、2 組裁切對照與 8 張頁面截圖。[無 JavaScript 驗收](seo-editorial-browser-2026-12-11.json) · [截圖](seo-editorial-previews/2026-12-11)
- 套件重建與外部載入驗證：以 `uv build --wheel` 透過隔離短路徑（`subst` 虛擬磁碟）建置 wheel（`2,536,993,916` bytes），逐位元核對 **743** 檔（含 99 篇 JSON、99 張 WebP、61 份 CSS 與全部字型），兩篇皆自專案目錄外之解壓位置成功載入並完成渲染，驗證後已卸載虛擬磁碟並移除暫存建置目錄。
- 本機額外檢查 `scripts/export_openapi.py --check` 仍回報既有主分支之 OpenAPI 規格差異（exit code 1；本批未修改任何 API 路由或規格，未更動 `official_data`）。
