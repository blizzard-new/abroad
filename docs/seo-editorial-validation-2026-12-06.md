# UniWay 2026-12-06 交換指南驗收

以台北時間 2026-12-06 建立批次。比對主分支 79 篇文章、選題紀錄和待審 #414–#424 的變更清單，其中 #417–#424 的 16 篇交換指南均視為已選。以專案既有 Search Console 摘要作為母校及合作校方向的背景，兩個具體問句採編輯判斷。

- **臺大出國交換能保留宿舍嗎？出國退宿與返臺申請檢查表**。讀者遇到出國後還想回臺大宿舍的問題，讀完能核對行前住宿資格保留、退宿與返臺重新申請。臺大志願篇處理出國甄選，住宿總覽及韓南待審篇處理海外住宿，柏林待審篇處理當地宿舍離境交接。
- **慕尼黑工大交換怎麼買交通月票？學生優惠、首月與退訂**。讀者遇到註冊前後如何購票的問題，讀完能判斷在學驗證、首月選票與離開前的訂閱終止。德國費用篇處理整體預算，通勤篇處理住宿選址，本篇把慕尼黑與加興校區的出行需求換成具體票種與日期。

## 官方來源與示例

以下官方正文於 2026-12-06 查核。文章 JSON 的來源欄列出版本、支持範圍及限制。

| 來源 | 核實內容 |
| --- | --- |
| [臺大交換 FAQ 第 7 題](https://studyabroad.ntu.edu.tw/exchange-student/faq/) · [115-2 簡章附則第 9 頁](https://studyabroad.ntu.edu.tw/wp-content/uploads/2026/01/115-2-Selection-Guidelines_CH.pdf#page=10) | 支持行前保留或退宿、免抽籤重申請、延畢限制、住宿費和無原床位保留。 |
| [臺大行前說明](https://studyabroad.ntu.edu.tw/exchange-student/pre-departure-instructions/) · [學務處住宿服務](https://osa.ntu.edu.tw/services/accommodation) | 核對校內、BOT 及退宿入口。校方公開說明不足以判定個別 BOT 合約或各舍期限，文章請讀者向住宿窗口核實。 |
| [TUM 交換行前準備](https://www.global.tum.de/en/global/exchangestudents/general-information-for-international-students/preparing-your-stay/) · [TUM 校區交通](https://www.tum.de/studium/im-studium/mobilitaet-im-studium) | 支持學期費、交通票和校區適用範圍。TUM 頁與 MVG 新公告所列價格適用不同年度。 |
| [MVV 巴伐利亞優惠票](https://www.mvv-muenchen.de/tickets-abos-preise/bayerisches-ermaessigungsticket) · [MVV 一般德國月票](https://www.mvv-muenchen.de/tickets-abos-preise/deutschland-ticket) · [MVG 下單說明](https://www.mvg.de/abos-tickets/abos/ermaessigungsticket.html) | 核對區域交通與長途列車、學生證與當期在學證明的差異、各售票方的處理方式。未登入或購票，當月班次與出票日由讀者查詢。 |
| [MVG 2027 調價](https://www.mvg.de/news/tarifwechsel) · [MVG 客戶入口與到期說明](https://www.mvg.de/kundenportal/hilfe-kundenportal/verwaltung-kuendigung.html) | 2027 年 1 月起優惠票 €46.80、一般票 €66.80，查核 MVG 月中全額與取消時間。個案訂閱以票券合約及實際生效日為準。 |

臺大範例為假設返臺早三晚，示範短住銜接。TUM 範例為假設三個完整月與兩個零星搭乘月份。以十進位驗算 €46.80 × 3＝€140.40，€66.80 × 3＝€200.40，差 €60.00；€140.40＋€26＋€14＝€180.40。零星票價為示例輸入。

## 攝影與裁切

臺大女生第四宿舍由 Solomon203 攝影，加興研究中心地鐵站由 Vuxi 攝影。兩張衍生圖均沿用 CC BY-SA 4.0，裁切、縮放並轉檔為 1536 × 1024 WebP，個別為 400,526 與 393,520 bytes。已查看兩張原照片，以及 3:2、2:1 預覽。[攝影來源和授權](seo-editorial-photography-2026-12-06.json)

## 本機驗收

- 81 篇通過文章檢查。
- 208 項 SEO 單元與整合測試通過。直接收集測試遇到既有循環匯入，先載入網站應用程式再執行相同測試檔案。
- 94 項桌機、手機和分析事件瀏覽器測試通過。
- 兩篇各於 320、390、1440 px 通過停用 JavaScript 驗收，核對標準網址、社群圖、結構化資料、Sitemap 日期、圖片、FAQ、目錄、步驟、表格橫捲與站內連結。逐張目視兩張原圖、兩張裁切對照及八張頁面截圖。[無 JavaScript 驗收](seo-editorial-browser-2026-12-06.json) · [截圖](seo-editorial-previews/2026-12-06)
- 重新建置 wheel 安裝套件，逐位元比對 706 檔，包含 81 篇文章、81 張 WebP、60 份樣式表與本批所需字型。兩篇從專案目錄外的套件解壓位置載入並完成渲染。
- 本機 OpenAPI 規格檢查提示產生結果和已提交規格不同。同一主分支版本的 12/5 基準已重現差異，修正見 [PR #414](https://github.com/blizzard-new/abroad/pull/414)。
