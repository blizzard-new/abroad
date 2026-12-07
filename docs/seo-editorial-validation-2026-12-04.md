# UniWay 2026-12-04 交換指南驗收

本批以台北時間 2026-12-04 為日期，比對主分支 `3663c9ed5` 的 79 篇文章、選題紀錄及 GitHub 待審 #414–#422 的變更清單，排除 #417–#422 的十二篇待審內容。專案既有 Search Console 摘要用於確認母校與合作校方向，兩個具體問句採編輯判斷。

## 讀者要完成的事

- **中央大學出國交換還要繳學費嗎？中大註冊與延修繳費核對表**。讀者遇到海外免學費與母校繳費同時出現，讀完能按學期與身分分開記兩校帳單，並知道何時追蹤延修後段費用。一般預算指南處理總開支；海大待審篇處理大四學籍與畢業時程。本篇處理中大繳費和折算分界。
- **京都大學交換選 KUINEP 還是 GEA？大學生志願與修課核對表**。讀者遇到京都大學有兩種校級修課途徑，讀完能依母校開放方案、授課語言與七門修課要求選志願，備妥可替換的課表。既有選校指南處理通用事實表；龍谷待審篇處理既定 JSP 的分班和結業。本篇處理申請前的途徑選擇。

## 官方來源與適用範圍

查核日期與網址也保存在文章各段的來源欄，以下均於 2026-12-04 實讀正文。

| 來源 | 支持的內容與限制 |
| --- | --- |
| [中大國際處 116 學年度第一梯申請公告](https://oia.ncu.edu.tw/p/406-1026-14582,r565.php?Lang=zh-tw) | 支持本梯海外學費免繳。各校另收的項目由接待校確認。 |
| [中大國際處 2027–2028 第一梯簡章](https://oia.ncu.edu.tw/static/file/26/1026/img/277/116exchangenotice.pdf) | 第 7 至 9 頁支持在學註冊、折算與延修生分段繳費。個人帳單、例外及開單時間另查。 |
| [中大教務處註冊組職掌](https://pdc.adm.ncu.edu.tw/p/412-1019-1703.php?Lang=zh-tw) | 支持註冊組為學雜費窗口，頁面未標修訂日。另試讀 115 學年度收費表的 PDF，下載連結無法由網頁工具核對，且年度與本文不同，未援引金額。 |
| [京都大學校級交換總覽](https://www.kyoto-u.ac.jp/en/education-campus/education-and-admissions/non-degree-programs/exchange-students) | 支持母校提名、校級協議及自 2020 年春入學起的大學生每期七門規則。母校名額與開放方案另查。 |
| [京都大學 KUINEP 簡章](https://www.kyoto-u.ac.jp/en/education-campus/education-and-admissions/non-degree-programs/exchange-students/kuinep)及[一般交換簡章](https://www.kyoto-u.ac.jp/en/education-campus/education-and-admissions/non-degree-programs/exchange-students/change-prog) | 比對 GPA、隸屬、英日語與研究生身分。大學生不得將研究科的條件直接套入 GEA 志願。 |
| [KUINEP 課程頁](https://www.kyoto-u.ac.jp/en/education-campus/education-and-admissions/non-degree-programs/exchange-students/kamoku)及 [ILAS 日語語言課](https://www.z.k.kyoto-u.ac.jp/introduction/education-center-for-japanese/japanese-language-classes/zenkyo-japanese/for-kokanryuugakusei/?locale=en) | 支持學部選課同意、醫學部限制及 2024 年秋起的四門八學分登記上限。最低修課量中的日語語言課仍最多兩門。當期開課和個案許可另查。 |

中大示例為假設。3＋3＋3＝9，低於 10。9＋1＝10，進入全額學雜費區間。京大試排 5＋2＝7，移除一門待准課後 4＋2＝6。第三門日語語言課即使能登記，計入下限的日語語言課仍只有兩門。

## 配圖

中大圖書館由 Mnb 拍攝，以 CC BY-SA 3.0 授權裁切版，295,312 bytes。京大時計台由 KATSURA Roen 拍攝，以 CC BY 3.0 授權，440,906 bytes。皆裁切及轉檔為 1536×1024 WebP，附替代文字、圖說、授權連結與原創 HTML 五步圖。[攝影來源與授權清單](seo-editorial-photography-2026-12-04.json)

## 本機驗收

- 81 篇文章通過 `scripts/check_editorial.py --base-ref origin/main`。庫存原有 79 篇的內容、網址與日期未改。
- SEO 單元與整合共 208 項通過。先載入應用入口再啟動測試以避開既有循環匯入，測試收集時有一條模組已載入警告。
- 94 項 Chromium 桌機與手機測試通過。Windows 以 UTF-8 模式讀取測試資料。
- 兩篇各於 320、390、1440 px 通過停用 JavaScript 的驗收。核對標題、canonical、社群圖片、Article／BreadcrumbList／FAQPage、Sitemap、目錄、FAQ、圖解、圖片、表格橫捲及站內連結。目視兩張原圖及十張預覽，含兩種裁切。[測試結果](seo-editorial-browser-2026-12-04.json) · [截圖](seo-editorial-previews/2026-12-04)
- 重建 wheel 安裝套件，在 checkout 外從套件載入兩篇。逐檔比對 239 檔，包括 81 份文章 JSON、81 張 WebP、60 份樣式表及字型等。[套件驗收](seo-editorial-package-2026-12-04.json)
- OpenAPI 規格比對在本批和純主分支皆報告文件與實際 API 規格有差異。規格修正在 [PR #414](https://github.com/blizzard-new/abroad/pull/414)。
