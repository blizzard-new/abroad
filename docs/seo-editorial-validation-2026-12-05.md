# UniWay 2026-12-05 交換指南驗收

以台北時間 2026-12-05 為批次日期。主分支 79 篇及待審 #414–#423 的變更清單均已比對，排除 #417–#423 共 14 篇已選指南。專案紀錄中的 Search Console 摘要用於排定母校與合作校方向，兩個具體問句採編輯判斷，未使用個別問句的搜尋量或排名。

- **中正大學可以交換第二次嗎？重申請資格與剩餘名額核對表**。讀者遇到曾經交換、想再申請的問題，讀完能整理第一次的紀錄，判斷是否需要確認協議餘額，並把剩餘名額、當梯資格與提名進度分開追蹤。。申請總覽處理首次申請。臺大指南處理同梯分發，淡江待審指南處理公告改期。本文聚焦已有赴外紀錄時如何釐清再申請例外。
- **維也納大學交換怎麼選課？u:space 配點、候補與第一堂課**。讀者遇到在 u:space 送出登記卻還沒拿到課位的問題，讀完能配點、判讀候補和替代班，並排好第一堂課與備用課。。既有換課指南處理抵免與異動，京大待審篇處理入校前選交換途徑，龍谷待審篇處理 JSP 分班及結業。本文以維也納大學在登記至開課之間的課位分發、替代班期限及首堂保位為主。

## 官方來源

以下正文於 2026-12-05 查核。查核日、版本及適用範圍另保存於各篇來源欄。

| 來源 | 核實的內容與限制 |
| --- | --- |
| [中正大學出國修讀實施要點](https://oia.ccu.edu.tw/p/450-1008-16304,c0.php?Lang=zh-tw) · [法規入口](https://oia.ccu.edu.tw/p/412-1008-1588.php?Lang=en) | 民國 103 年 5 月 5 日修正通過版。第五、七、十點支持校內核定後提名、一次／至多一年及當年度餘額例外，並載未如期赴外的註銷與通知。既往個案計次與可用席次需校方認定。 |
| [中正大學校內甄選要點](https://oia.ccu.edu.tw/var/file/8/1008/img/926/202012301149385m26.pdf) | 支持交換名額、申請期限依協議及國際處公告。校名出現在合作清單不能用來推得空額。 |
| [中正大學 2027 春季招募](https://oia.ccu.edu.tw/p/406-1008-93586,r1714.php?Lang=zh-tw) · [校內初審公告](https://oia.ccu.edu.tw/p/406-1008-96864,r1714.php?Lang=zh-tw) | 使用已截止梯次示範學籍、雙成績門檻與線上及紙本收件。初審公告正文指向接待校最終通知。未開啟個人名單。 |
| [維也納大學交換排課說明](https://international.univie.ac.at/en/information-for-incoming-exchange-students/exchange-semester-at-the-university-of-vienna/basic-information-for-preparing-your-timetable) · [Erasmus+ 與非歐盟交換選課手冊](https://international.univie.ac.at/fileadmin/user_upload/d_ie/2_Student_Mobility/Incoming/Erasmus_Studienaufenthalte/USPACE_Anleitung_english.pdf) | 支持課程類型、各課登記期、分配點數或排序、文字狀態、首堂出席、退選及考試登記。手冊示意畫面較舊，當期系所規則優先。 |
| [維也納大學交換學期總覽](https://international.univie.ac.at/en/information-for-incoming-exchange-students/exchange-semester-at-the-university-of-vienna) | 支持提名領域及跨領域的登記、抵達後確認與原則例外。數位研修協議段標註 Erasmus+，依實際計畫使用。 |

選課原創試算為假設。600＋250＋150＝1,000 點，由三門課共用。平行班排序另外示範，未推算分發機率。中正的敘事情境及可填文字同為編輯示例。

## 配圖

中正寧靜湖由 Mearchan 攝影，維也納大學主樓由 C.Stadler/Bwag 攝影。兩張均以 CC BY-SA 4.0 授權裁切版本，大小為 395,194、443,002 bytes，皆為 1536×1024 WebP。已查看原圖、3:2 與 2:1 裁切，圖說標示修改方式。[照片授權與原檔核對](seo-editorial-photography-2026-12-05.json)

## 本機驗收

- 81 篇通過文章檢查。Windows 原始字元編碼造成第一次讀取 UTF-8 失敗，以 UTF-8 模式重跑通過。
- 208 項 SEO 單元與整合測試通過。由應用入口先行載入以避開循環匯入，pytest 有一條模組已載入警告。
- 94 項 Chromium 桌機與手機瀏覽器測試通過。首輪因 Windows 字元編碼無法讀取測試資料，啟用 UTF-8 後重跑。
- 各篇於 320、390、1440 px 通過停用 JavaScript 驗收，確認標題、目錄、原生 FAQ、步驟圖、圖片、表格橫捲、站內連結、標準網址、社群圖、結構化資料及 Sitemap。逐張目視兩張原圖及十張預覽。[檢查結果](seo-editorial-browser-2026-12-05.json) · [截圖](seo-editorial-previews/2026-12-05)
- 重建 Python 安裝套件。239 個內容檔與來源逐位元組相符，包含 81 篇文章、81 張 WebP 與 60 個 CSS 檔。從專案目錄外載入並渲染兩篇。
- 本批與同一版純主分支的 OpenAPI 規格比對皆重現既有差異。[規格修正 PR #414](https://github.com/blizzard-new/abroad/pull/414)
