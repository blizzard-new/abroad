# UniWay 2026-12-12 交換指南驗收

以台北時間 2026-12-12 建立批次，於個人工作區隔離 worktree 分支 `codex/seo-daily-20261212`（base `origin/main` `f1ef72f5`）實作，未改動主工作樹或其他人未提交變更，亦未觸碰 `.env` 或 `var`。比對最新 `origin/main` 既有 97 篇指南、選題紀錄與全部待審 PR（`#434` 為 2026-12-10 待審清大獎學金與烏特列茲 SSH 宿舍、`#437` 為 2026-12-11 待審中山大學甄選加權與筑波大學模組宿舍，均納入查重排除；`#435`、`#436`、`#438` 為技術 SEO／GEO、效能與辦公室事實同步，無新增文章）。原有 97 篇 JSON、URL、刊載日與 `lastmod` 皆未變動。

選題方向參考 2026-12-07 每週 Google & Bing SEO 追蹤報告之真實查詢訊號（「北科大 日本合作學校」Bing #10.0、3 曝；「延世大學 台大」Bing #9.0、1 曝），兩個具體問句由編輯判斷選定，未虛構搜尋量或排名。

- **北科大出國交換怎麼申請？日本合作校限定、10 志願補件與學海加分核對表**（`ntut-exchange-japan-partners-application`）。讀者遇到準備申請國立臺北科技大學校級出國交換（特別是查詢日本合作學校與補助資格）時，分不清網頁與簡章／辦法對 70 分門檻、12/10 與 12/11 截止及一學期／一學年補助基準的差異、搞不清日本合作校的學院限定／千葉設計學院專屬通道／芝浦 3 萬日圓申請費，以及 10 志願、4 週前補件／限一次轉校與學海書審 70 分起算加分如何計算的問題，讀完能完成合作校資格篩選、12 月／6 月正規與 4 週前補件排程、學海 70%/30% 與校內補助擇一試算，以及出國前離校、開學 2 週課表報備與返國核銷檢查。與既有臺大、成大、政大、逢甲、海大、淡江、中央、中正及待審清大、中山篇主題獨立。
- **延世大學交換選課怎麼投 Mileage？72 點競標、BIZ／KLI 禁區與新村宿舍檢查表**（`yonsei-exchange-mileage-courses-housing`）。讀者遇到準備申請或已獲提名赴韓國延世大學 SAY（Study Abroad at Yonsei）交換時，分不清台灣非 OECD 國籍 D-2 認證與紙本郵寄規定、不懂 Round 1 的 72／60 點 Mileage 三順位排序與三種名額標記、容易誤觸 BIZ 4 門上限／UIC 松島禁區／KLI 加退選鎖定而遭自動退課，以及不了解新村 SK Global House 與 I-House 先搶先贏時程、TB 檢查報告與費用差額的問題，讀完能完成台灣學生文件認證核對、Round 1 配點試算與 Round 2／加退選／Approval Form 救援，以及 2027 春季宿舍與成績單費用評估。與既有韓國費用、梨花、韓南及維也納選課篇主題獨立。

## 官方來源與原創試算

兩篇共 27 個官方一手來源（北科大 15 筆、延世大學 12 筆）及 2 筆 Wikimedia Commons 照片授權頁皆於 2026-12-12 實際閱讀正文並存檔查核，全數回傳 HTTP 200；各來源適用年度與未覆蓋限制詳見兩篇 JSON 之 `sources` 欄位。

| 來源 | 核實內容與適用範圍 |
| --- | --- |
| [北科大 Step1 校內徵選](https://oia.ntut.edu.tw/p/412-1032-9238.php?Lang=zh-tw) · [學校列表](https://oia.ntut.edu.tw/p/412-1032-9243.php?Lang=zh-tw) · [115 學年度媒合公告（2026.08.25 PDF）](https://oia.ntut.edu.tw/var/file/32/1032/img/201490897.pdf) · [設計學院千葉大學公告（2023 版）](https://dc.ntut.edu.tw/p/404-1014-125392.php?Lang=zh-tw) | 核對申請平台送出後收信上傳指定連結（不收紙本與直寄信箱）、12/1–12/11 與 6/1–6/14 期程、4 週前補申請與限一次轉校、日本區 25 筆條目之學院／學制／名額限制、千葉大學限設計學院送院辦、芝浦工業大學 30,000 日圓申請費及部分歐美韓雙邊繳費備註。 |
| [赴外研修計畫甄選簡章（113.12.25 PDF）](https://oia.ntut.edu.tw/var/file/32/1032/img/169590471.pdf) · [相關須知](https://oia.ntut.edu.tw/p/412-1032-9409-1.php) · [事前規劃](https://oia.ntut.edu.tw/p/412-1032-9237-1.php) · [相關補助](https://oia.ntut.edu.tw/p/412-1032-9313.php?Lang=zh-tw) · [出國研修獎學金發放辦法（114.11.20 PDF）](https://oia.ntut.edu.tw/var/file/32/1032/img/869917322.pdf) · [國際服務時數累計表 PDF](https://oia.ntut.edu.tw/var/file/32/1032/img/3026/232750394.pdf) | 核對並揭露網頁與 PDF 對 70 分門檻、12/10 與 12/11 截止及校內補助一學期（114.11.20 修正）／一學年基準差異；核對 10 志願鎖定、修業上限 2 次共 2 學期不得延長、學海與校內補助擇一、九語種基本／進階門檻、書面 70 分起算＋5/5/10/1 加分（佔 70%）＋面試（佔 30%）。 |
| [Step2 薦外申請](https://oia.ntut.edu.tw/p/412-1032-9239.php?Lang=zh-tw) · [Step3 出國前後應繳資料](https://oia.ntut.edu.tw/p/412-1032-9240.php?Lang=zh-tw) · [行政契約書 PDF](https://oia.ntut.edu.tw/var/file/32/1032/img/2223/612686621.pdf) · [轉換交換校聲明書 PDF](https://oia.ntut.edu.tw/var/file/32/1032/img/2223/448352473.pdf) · [錄取資格放棄聲明書 PDF](https://oia.ntut.edu.tw/var/file/32/1032/img/2223/699066742.pdf) | 核對 2–3 月／8–9 月提名、入學許可前先選課後退選、逾北科學雜費兩倍退費條款、出國前 1 個月 1MB 離校 PDF 與役男申請、開學後 2 週 Email 報備三單位、至少修讀通過 2 門課、返國 2 週內結案（心得 2,000／3,000 字、藍字成績單、5 張人物合影 zip、4 個出入境章或搭機證明、臺銀匯率表）與 1 個月內 D3 學分抵免。 |
| [延世 SAY 交換生官網](https://oia.yonsei.ac.kr/inbound.php?mid=m03_03) · [課程頁](https://oia.yonsei.ac.kr/inbound.php?mid=m03_06) · [2027 春季行事曆](https://oia.yonsei.ac.kr/inbound.php?mid=m03_05) · [學術規範頁](https://oia.yonsei.ac.kr/inbound.php?mid=m03_07) · [成績單申請頁](https://oia.yonsei.ac.kr/inbound.php?mid=m03_10) | 核對春秋提名與送件截止日、CGPA 2.5（僅 4.0 制）、2 年內英／韓檢門檻（不收 TOEFL ITP／MyBest）、非 OECD 國籍 D-2 簽證者成績單驗證與郵寄正本、大學部 9–18／碩士 9–15 學分、1/3 缺席自動 F、評鑑查成績與三種成績單費用（₩0／₩3,000／₩60,000＋₩1,000），並揭露行事曆頁 July 9／July 7 標示差異。 |
| [2026 秋季 SAY 學術手冊（July 2026，38 頁 PDF）](https://oia.yonsei.ac.kr/downloadfile.php?mid=m05_03&ucnt=1&uid=10947) · [2026/8/4 選課提醒](https://oia.yonsei.ac.kr/inbound.php?mid=m03_01&cmid=m05_03&act=view&uid=10947) · [2026/8/11 R1 結束公告](https://oia.yonsei.ac.kr/inbound.php?mid=m03_01&cmid=m05_03&act=view&uid=10951) · [2026/8/14 Approval Form 公告](https://oia.yonsei.ac.kr/inbound.php?mid=m03_01&cmid=m05_03&act=view&uid=10954) | 核對 72／60 點 Mileage 競標三順位（投點→主修相關度→申請總門數）、單科 1–36 點、一律由 Undergraduate Course Enrollment 入口選課、`Y(n)`／`Y`／`N` 三類名額與 `Capacity − Major Capacity`、R2 先搶先贏與候補清空、BIZ 4 門 12 學分自動退課、UIC 11 個禁修學門與松島禁區、KLI 分班禁動、Approval Form 三信箱分流、英 5／韓 10 停開、Relative Curve 比例與 LearnUs 實際播放時數規定。 |
| [2027 春季宿舍 OIA 公告（2026-11-20）](https://oia.yonsei.ac.kr/inbound.php?mid=m03_01&cmid=m05_03&act=view&uid=11032) · [2027 春季宿舍申請簡章 PDF](https://oia.yonsei.ac.kr/downloadfile.php?mid=m05_03&ucnt=1&uid=11032) · [生活館 2027 春季時程頁（2026-11-19）](https://dorm.yonsei.ac.kr/board/?mode=V&idx=9180&id=schedule_en&p=1) | 核對 2026/12/8–12/15 先搶先贏申請、12/18 放榜、2027/1/7 繳費、1/11 候補、1/20–1/24 室友、2/19 全額退費死線、2/21–6/21（120 晚）住期、三房型定價（₩3,108,000／₩2,112,000／₩1,740,000）及 2026/12/21 後 TB 檢查報告規範。 |

原創假設試算皆經 Python `Decimal` 逐項驗算（存於本機 `day12-evidence/math-verify.json`）：
- **北科大篇（原創假設學海飛颺書面 70%＋面試 30% 與退費門檻）**：
  - 書面滿分上限：`70 + 5 + 5 + 10 + 1 = 91` 分。
  - 學生甲：`70 + 5 + 5 + 4 + 1 = 85`；總分 `85×0.70 + 84×0.30 = 59.50 + 25.20 = 84.70` 分。
  - 學生乙：`70 + 5 + 0 + 10 + 0 = 85`；總分 `85×0.70 + 84×0.30 = 59.50 + 25.20 = 84.70` 分。
  - 學生丙：`70 + 0 + 5 + 0 + 1 = 76`；總分 `76×0.70 + 90×0.30 = 53.20 + 27.00 = 80.20` 分（落後甲、乙 `4.50` 分）。
  - 兩倍學雜費退費示例：假設北科學雜費 `28,000` 元，兩倍門檻 `56,000` 元，對方假設學費 `140,000 > 56,000`。
- **延世大學篇（原創假設 Mileage 配點、名額、出勤與 2027 春季宿舍 120 晚試算）**：
  - 策略 A：`30 + 20 + 14 + 8 = 72` 點、`3 × 4 = 12` 學分；策略 B：`28 + 16 + 12 + 12 + 4 = 72` 點、`3 + 3 + 3 + 6 + 3 = 18` 學分；策略 C（碩士）：`24 + 18 + 12 + 6 = 60` 點、`3 × 4 = 12` 學分。
  - 非本系席次示例：`60 − 45 = 15` 席；3 學分 16 週（48 小時）出勤 1/3 門檻：`48 ÷ 3 = 16` 小時。
  - 2027 春季宿舍（2027/2/21–2027/6/21，共 120 晚）：SK 單人房 `₩3,108,000 ÷ 120 = ₩25,900／晚`；SK 雙人房 `₩2,112,000 ÷ 120 = ₩17,600／晚`（省 `₩996,000`、`32.05%`）；I-House 雙人房 `₩1,740,000 ÷ 120 = ₩14,500／晚`（較 SK 單人房省 `₩1,368,000`、`44.02%`，較 SK 雙人房省 `₩372,000`）。
  - 成績單費用：DHL 首份 `₩60,000`、2 份 `₩61,000`、3 份 `₩62,000`；電子直寄 `₩3,000` 較 DHL 首份省 `₩57,000`。

## 攝影與裁切

國立臺北科技大學紅樓由 lienyuan lee 攝影（CC BY 3.0），延世大學新村校區安德伍德館由 Tungdangthanh 攝影（CC BY-SA 4.0），皆來源自 Wikimedia Commons。兩張皆經原圖目視、保留 3:2 比例縮放並轉檔為 `1536×1024` WebP，檔案大小分別為 `415,304` bytes（q=80）與 `391,230` bytes（q=88，均低於 450 KB），並已目視檢查 3:2 與手機中央 2:1 裁切。註：網站既有 `seo_articles.py` 渲染器在攝影署名處固定附加 `/ Pexels`，本批未改動共用程式碼，已於 `image_caption`、`image_credit.source_url` 與授權清單明確揭露實際 Wikimedia Commons 來源與 CC 授權。[攝影來源與授權清單](seo-editorial-photography-2026-12-12.json)

## 本機驗收

- 初次目視 `yonsei-steps.jpg` 時發現兩篇正文殘留 Markdown 反引號字元（北科大 2 處、延世 47 處，因 `seo_articles.py` 採純文字跳脫渲染），已全數清除為自然標點後重新執行全項自動化與截圖驗收並再次逐張目視確認。
- `scripts/check_editorial.py --base-ref origin/main`：99 篇文章全數通過（0 錯誤；原 97 篇 URL、刊載日與 `lastmod` 未變；新文正文各 13,807 與 16,922 字元）。
- SEO 單元與整合測試（`tests/test_seo_articles.py`、`test_seo.py`、`test_seo_content.py`、`test_seo_quality.py`、`test_seo_reporting.py`）：**226 passed**（0 failed，67.07s）。
- 桌機與手機 E2E 瀏覽器測試（`tests/e2e/test_seo_articles.py`、`test_seo_pages.py`、`test_seo_analytics.py`）：**112 passed**（0 failed，188.89s）。
- 停用 JavaScript 瀏覽器驗收：兩篇於 320、390、1440 px 共 6 組全數通過，驗證標準網址、社群圖、`Article`／`BreadcrumbList`／`FAQPage` JSON-LD、Sitemap 日期（`2026-12-12`）、1536×1024 圖片載入與署名連結、原生 FAQ 展開、表格橫向捲動、5 步驟 HTML 圖解、無水平溢位與站內連結 200 OK；已逐張目視 2 張原圖、2 組裁切對照與 8 張更新後頁面截圖。[無 JavaScript 驗收](seo-editorial-browser-2026-12-12.json) · [截圖](seo-editorial-previews/2026-12-12)
- 套件重建與外部載入驗證：以 `uv build --wheel` 透過隔離短路徑（`subst` 虛擬磁碟 `W:` 與 `X:`）建置 wheel（`2,536,957,001` bytes），逐位元核對 **743** 檔（含 99 篇 JSON、99 張 WebP、61 份 CSS 與全部字型），兩篇皆自專案目錄外之解壓位置成功載入並完成渲染，驗證後已卸載虛擬磁碟並移除暫存建置目錄（初次解壓因 Windows 暫存路徑逾 260 字元觸發字型檔路徑上限，改掛短虛擬磁碟 `X:` 後一次完整通過）。
- 本機額外檢查 `scripts/export_openapi.py --check` 仍回報既有主分支之 OpenAPI 規格差異（exit code 1；本批未修改任何 API 路由或規格，未更動 `official_data`）。
