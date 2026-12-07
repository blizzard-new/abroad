# 2026-11-29 交換學生指南驗收

批次日期採 Asia/Taipei，隔離分支為 `codex/seo-daily-20261129`，基準為 `3663c9ed56c0795c5aface05987a4c16458fa48a`。

| 文章 | 讀者的問題與做法 |
| --- | --- |
| [日本交換 JASSO 獎學金可以兼領嗎？月額換算與申報表](../src/exchange_info/editorial/japan-exchange-jasso-scholarship-stacking.json) | 讀者拿到或正在申請多筆赴日交換補助，讀完可逐筆分類、算出待確認的其他補助月額，並把金額、用途與期間交兩校和資助方核對。 |
| [柏林交換生宿舍怎麼退宿？解約、交鑰匙與押金退還](../src/exchange_info/editorial/berlin-exchange-dorm-move-out.json) | 讀者在返台前要完成柏林宿舍交接，讀完可依自己的租約與辦公日安排搬空及交鑰匙，並準備押金結算與收款資料。 |

## 選題與查重

比對最新主分支 79 篇文章、選題紀錄及待審 PR #414–#417 的說明與變更檔案。#417 的成大交換與日本國保視為已選。開始前沒有 11/29 同日分支或 PR。兩題採編輯判斷，沒有這兩個問題專屬的 Search Console 數據。

- 獎助總覽與日本預算篇涵蓋補助查找、申請入口及整體現金需求。本篇的讀者已找到多筆補助，需核對月額口徑、排除項、另一資助方的兼領條款與申報方式。待審工具中的獎助篩選器屬發現入口。
- 住宿清單包含選房、入住及退房概覽，返國清單處理校內文件與全部離境事項。本篇提供特定管理機構的合約及交鑰匙程序、押金與跨境收款安排，並與柏林住址、廣播費、垃圾分類等生活指南分工。

## 來源與適用範圍

- [日本學生支援機構 2026-06-22 日文制度頁](https://www.jasso.go.jp/ryugaku/scholarship_j/ukeire.html) 核讀資格、其他資助的月額上限與排除、明列禁止兼領項目、計畫採択和學生審核。採択清單按年度列出，本次未據以認定個人獎項。2024 年版英文制度頁缺少日文更新版的詳細兼領說明，正文以日文版為據。逐項換算、闖關條件及待確認資料依學生適用的校方通知。
- [京都大學校級交換 FAQ](https://www.kyoto-u.ac.jp/en/education-campus/faq/2-4) 第 9 題與 [KUINEP 指南](https://www.kyoto-u.ac.jp/en/education-campus/education-and-admissions/non-degree-programs/exchange-students/kuinep) 的 Financial aid 段，支持母校窗口、名額限制與例示方案。兩頁未見修訂日期，均於 2026-11-29 核讀。未宣稱當期個人名額或截止日。
- [studierendenWERK BERLIN 退宿 FAQ](https://www.stw.berlin/en/housing/faq/was-muss-ich-beim-auszug-beachten.html) 核讀提前通知、入口備援、驗房、08:00 退宿與工作日例外。另核讀 [Potsdamer Straße 宿舍住戶資訊](https://www.stw.berlin/en/housing/residences/mitte/residence-potsdamer-stra%C3%9Fe/wohnheiminfos-potsdamer.html) 的押金、扣款耗時及非歐盟收款欄位。兩頁未見修訂日期，均於 2026-11-29 核讀。八週是此宿舍所列最早可匯出時間，學生依本人的合約及宿舍確認。

## 試算與攝影

- JASSO 三組均為假設。程式以 Decimal 驗算每月 30,000 日圓加上 160,000、200,000、220,000 各除以 4，結果為 70,000、80,000、85,000 日圓。A 情境 50,000 日圓純渡航專款假設經承辦確認後單獨列示。C 情境超出 5,000 日圓。
- 退宿情境驗算 2027-07-30 是週五、07-31 是週六，07-31 加 8 週為 09-25，07-30 至 08-01 相差兩晚。週五可交接的前提是該日為宿舍工作日。
- [Pexels License](https://www.pexels.com/license/) 允許使用及裁切。JASSO 篇採 Arina Krasnikova 的桌面筆記場景，柏林篇採 Jakub Zerdzicki 的住宅鑰匙場景。兩圖均有署名、來源、替代文字，依序是 96,546 和 34,062 bytes，同為 1536×1024 WebP。兩篇各有一張由網站渲染的原創 HTML 步驟圖。

[攝影紀錄](seo-editorial-photography-2026-11-29.json) · [畫面與裁切](seo-editorial-previews/2026-11-29/) · [無 JavaScript 驗收](seo-editorial-browser-2026-11-29.json)

## 驗收結果

| 檢查 | 結果 |
| --- | --- |
| `scripts/check_editorial.py --base-ref origin/main` | 81 篇、0 錯誤。原有 79 篇文章未改動。 |
| SEO 單元、整合與靜態資產版本 | 210 項通過。 |
| 專案桌機與手機瀏覽器測試 | 94 項通過。 |
| 停用 JavaScript 的單篇驗收 | 兩篇各測 320、390、1440 px，共 6 組通過。核對單一主標題、標準網址、社群圖、Article／Breadcrumb／FAQ 結構化資料、Sitemap、目錄、FAQ、照片、表格橫捲與相關路由。 |
| 人工目視 | 兩張原始攝影與 10 張驗收帶圖，其中包括桌機、手機、表格、步驟圖及兩種裁切。 |
| 套件重建與外部載入 | 重建的 wheel 包含 81 篇 JSON、81 張 WebP、60 份 CSS 等 249 個指定檔案，與定稿逐檔位元組相符。從工作目錄外的解包路徑載入 81 篇並渲染本批兩篇。 |

Windows 自動換行轉換使首輪靜態版本檢查失敗。在隔離工作區按 Git 索引雜湊復原既有靜態檔位元組後，通過 `scripts/update_static_versions.py --check`，再完整重跑單元測試。初次文章結構檢查也發現兩張步驟圖漏填圖說，補齊後重跑通過。

首輪套件使用較早的文章副本，位元組核對拒絕通過，更新暫存來源後從定稿重建驗證。
