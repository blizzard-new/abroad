"""Core data aggregation, conversion formulas, schemas, and .ics generation for Wave 1 SEO tools & data pages.

All school, quota, language threshold, and deadline figures are strictly derived from UniWay's
existing verified/sourced repositories without fabricating unannounced values.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from html import escape
from time import monotonic
from typing import Any, Literal
from urllib.parse import quote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from .cost_estimates import fx_reference
from .destination_tips import canonical_country
from .models import (
    ApplicationPeriodDateStatus,
    ApplicationPeriodItem,
    ApplicationPeriodStatus,
    CatalogueSourceStatus,
    PartnerUniversity,
)
from .school_identity import school_identity_key
from .university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile, resolve_university
from .verified_window_deadlines import (
    CATALOG_LAST_CHECKED_AT,
    get_verified_school_window_card,
)

TAIPEI_TZ = ZoneInfo("Asia/Taipei")

MANDATORY_DISCLAIMER = "實際資格、名額與期限以各校最新官方公告為準。"

# Strictly enforced forbidden phrases from Shared/uniway/共同規則.md
FORBIDDEN_TERMS: tuple[str, ...] = (
    "保證錄取",
    "保證上",
    "一定上",
    "穩上",
    "100%錄取",
    "百分百錄取",
    "官方授權",
    "官方合作",
    "學校指定",
    "最便宜",
    "全台唯一",
    "讓我們",
    "總而言之",
    "綜上所述",
    "總的來說",
    "總結來說",
    "簡而言之",
    "一言以蔽之",
    "值得一提的是",
    "值得注意的是",
    "需要注意的是",
    "不可否認",
    "毋庸置疑",
    "毫無疑問",
    "眾所周知",
    "在當今社會",
    "在當今時代",
    "與此同時",
    "深入探討",
    "全面解析",
    "深度解析",
    "賦能",
    "希望這篇",
    "希望對你有幫助",
)


@dataclass(frozen=True)
class PageMetaSpec:
    path: str
    slug: str
    kind: Literal["tool_hub", "tool", "data_hub", "data"]
    short_title: str
    title: str
    h1: str
    description: str
    core_conclusion: str  # Must be 40-60 chars


WAVE1_SPECS: dict[str, PageMetaSpec] = {
    "/tools": PageMetaSpec(
        path="/tools",
        slug="tools",
        kind="tool_hub",
        short_title="交換免費工具總覽",
        title="交換學生免費實用工具箱｜19 款免登入學分、GPA、語檢、預算、匯款與時程試算｜UniWay",
        h1="交換學生免費工具箱",
        description="免登入一站使用 19 款交換學生免費工具，涵蓋歐洲 ECTS 學分、台灣大學 GPA 與巴伐利亞公式、語檢對照全台 80 校門檻、12 國預算、住宿費跨國匯款比價、姊妹校 PK 與 .ics 倒推時程，瀏覽器即時運算不留個資，實際規定以各校官方公告為準。",
        core_conclusion="免登入整合 19 款交換工具，涵蓋學分、GPA、語檢、預算、住宿匯款與時程試算，實際規定以各校最新官方公告為準。",
    ),
    "/tools/ects-credit-converter": PageMetaSpec(
        path="/tools/ects-credit-converter",
        slug="ects-credit-converter",
        kind="tool",
        short_title="ECTS 學分換算器",
        title="ECTS 學分換算器（2026）｜歐洲 ECTS 折算台灣學分公式與對照表｜UniWay",
        h1="歐洲 ECTS 學分換算器",
        description="ECTS 學分怎麼換算台灣學分？常見標準為 2 ECTS 折算 1 台灣學分（歐洲一學期 30 ECTS ≈ 15 學分）。免登入即時對照台灣、美國與日本単位、25–30 小時學習量與最低修課緩衝，支援一鍵複製結果，實際抵免以各校最新官方公告為準。",
        core_conclusion="歐洲 ECTS 學分多以 2:1 折算台灣學分，一學期 30 ECTS 約 15 學分，實際抵免以各校最新官方公告為準。",
    ),
    "/tools/gpa-converter": PageMetaSpec(
        path="/tools/gpa-converter",
        slug="gpa-converter",
        kind="tool",
        short_title="台灣大學 GPA 換算器",
        title="台灣大學 GPA 換算器｜百分制 ↔ 4.0 ↔ 4.3 與德國巴伐利亞公式試算｜UniWay",
        h1="台灣大學 GPA 換算器",
        description="免登入即時換算台灣各大學百分制、4.3 制與 4.0 制 GPA，內建德國交換必備巴伐利亞公式（1.0 最優至 4.0 及格，截斷取小數第一位）與多科目學分加權精算表，附常見等第對照與一鍵分享結果，實際採計標準以各校最新官方公告為準。",
        core_conclusion="出國交換常需將台灣百分制或 4.3 制換算為 4.0 制與德國巴伐利亞公式分數，實際採計標準以各校最新官方公告為準。",
    ),
    "/tools/language-score-converter": PageMetaSpec(
        path="/tools/language-score-converter",
        slug="language-score-converter",
        kind="tool",
        short_title="語言檢定換算與選校查詢",
        title="語言檢定分數換算器｜IELTS・TOEFL・TOEIC・CEFR・JLPT 對照與合作校查詢｜UniWay",
        h1="語言檢定換算與選校查詢",
        description="免登入對照 IELTS 雅思、TOEFL iBT 托福、TOEIC 多益、CEFR 分級與日檢 JLPT N1–N5，連動全台 80 所台灣母校資料庫即時統計明確列載達標之海外合作校數量與清單，不推論未公告標準，實際資格以各校官方公告為準。",
        core_conclusion="提供雅思、托福、多益、CEFR 與日檢分數對照，並連動 80 校資料庫篩選合作校門檻，實際資格以各校最新官方公告為準。",
    ),
    "/tools/exchange-budget-calculator": PageMetaSpec(
        path="/tools/exchange-budget-calculator",
        slug="exchange-budget-calculator",
        kind="tool",
        short_title="交換學生預算試算器",
        title="交換學生一學期預算試算器｜12 國費用模板與 ±10% 匯率波動情境｜UniWay",
        h1="交換學生預算試算器",
        description="免登入套用日、韓、德、法、英、美、荷、捷、星、澳、加、西 12 國模板，分列一學期住宿、伙食、交通、機票簽證醫保與獎學金折抵，即時計算 ±10% 匯率波動對淨自備款影響與緊急預備金建議，支援一鍵複製明細，實際收費以各校官方公告為準。",
        core_conclusion="交換學生預算應分列月生活費、機票簽證保險與正負 10% 匯率波動緩衝並扣除補助，實際收費標準以各校最新官方公告為準。",
    ),
    "/tools/timeline-generator": PageMetaSpec(
        path="/tools/timeline-generator",
        slug="timeline-generator",
        kind="tool",
        short_title="交換申請倒推時程產生器",
        title="交換學生申請倒推時程表產生器｜全台 80 校截止日連動與 .ics 行事曆下載｜UniWay",
        h1="交換申請倒推時程產生器",
        description="免登入連動全台 80 所台灣母校截止日紀錄與出發學期，自動倒推語檢應考、選校盤點、教授推薦信、讀書計畫、歷年成績單、校內送件與姊妹校網報等 8 個準備節點，支援下載標準 .ics 行事曆與一鍵複製時程文字，實際期限以各校官方公告為準。",
        core_conclusion="選定母校與出發學期即可自動倒推語檢、推薦信、讀書計畫與校內送件節點並匯出行事曆，實際截止期限以各校最新官方公告為準。",
    ),
    "/tools/partner-compare": PageMetaSpec(
        path="/tools/partner-compare",
        slug="partner-compare",
        kind="tool",
        short_title="姊妹校並排 PK 比較器",
        title="海外姊妹校並排 PK 比較器｜語言門檻、名額狀態、學期與生活費對照｜UniWay",
        h1="海外姊妹校並排 PK 比較器",
        description="免登入從全台 80 校真實合作資料庫挑選 2 至 3 所海外姊妹校並排 PK 語言檢定門檻、當期名額狀態、可申請學制、研修學期、當地月生活費參考與官方來源連結，支援下載 PNG 比較圖卡與一鍵複製摘要，實際資格與名額以各校最新官方公告為準。",
        core_conclusion="免登入並排比較二至三所海外姊妹校之語言門檻、名額狀態、學期與生活費參考，實際資格與名額以各校最新官方公告為準。",
    ),
    "/tools/military-service-exit-checker": PageMetaSpec(
        path="/tools/military-service-exit-checker",
        slug="military-service-exit-checker",
        kind="tool",
        short_title="役男出境交換檢查器",
        title="台灣男生役男出境交換時程與文件檢查器｜專案核准 vs 短期出境對照｜UniWay",
        h1="役男出境交換時程與文件檢查器",
        description="免登入輸入台灣男生役齡身分與出返國日期，即時核算境外停留天數並判定適用 4 個月內線上短期出境或學校推薦出國交換專案核准程序，自動列出必備申請文件、母校造冊倒推節點與 .ics 行事曆下載，實際規定以內政部役政司與各校最新官方公告為準。",
        core_conclusion="依出返國日期區分四個月內短期出境與學校推薦交換專案核准程序及必備文件，實際規定以內政部役政司與各校最新官方公告為準。",
    ),
    "/tools/scholarship-finder": PageMetaSpec(
        path="/tools/scholarship-finder",
        slug="scholarship-finder",
        kind="tool",
        short_title="交換獎學金快速篩選器",
        title="交換學生獎學金與補助資格篩選器｜學海飛颺、學海惜珠、JASSO 與各國補助｜UniWay",
        h1="交換獎學金與補助資格篩選器",
        description="免登入依中華民國國籍與學籍身分、交換目的地及期程，即時篩選教育部學海飛颺、學海惜珠、日本 JASSO、台灣交流協會、韓國 GKS、德國 DAAD、歐盟 Erasmus+ 與全台 80 校校內交換補助資格與兼領提醒，實際以官方公告為準。",
        core_conclusion="依學籍身分、交換地區與期程快速篩選教育部學海系列、外國政府與校內補助方案，實際資格與金額以各校最新官方公告為準。",
    ),
    "/data": PageMetaSpec(
        path="/data",
        slug="data",
        kind="data_hub",
        short_title="台灣交換公開數據總覽",
        title="台灣大學生出國交換公開數據中心｜全台 80 校合作規模與截止日統計｜UniWay",
        h1="台灣交換公開數據總覽",
        description="免登入查閱 8 份年度台灣交換學生公開數據報告，由全台 80 所公私立大學官方簡章自動彙整逾 5,000 所去重海外合作大學、117 國分布、12 國學期預算、語言門檻分數段與校內截止日，每筆附來源與 JSON 公開 API，實際以各校官方公告為準。",
        core_conclusion="公開數據頁自動彙整全台 80 所大學海外合作校規模、國家分布與校內截止日，實際資格、名額與期限以各校最新官方公告為準。",
    ),
    "/data/taiwan-exchange-overview": PageMetaSpec(
        path="/data/taiwan-exchange-overview",
        slug="taiwan-exchange-overview",
        kind="data",
        short_title="全台 80 校交換資源總覽表",
        title="全台 80 所大學交換資源總覽表｜各校海外姊妹校數、國家數與語檢門檻統計｜UniWay",
        h1="全台 80 所大學交換資源總覽",
        description="免登入並排比較全台 80 所公私立大學出國交換資源總覽表，完整統計各校海外合作校去重頁面數、涵蓋國家地區數與托福、雅思、多益、日檢門檻列載分布，支援關鍵字搜尋、公私立篩選排序與國際處官方來源查核，實際資格與名額以各校最新官方公告為準。",
        core_conclusion="由資料庫自動統計全台 80 所大學海外合作校數、涵蓋國家與語檢門檻分布，實際資格、名額與期限以各校最新官方公告為準。",
    ),
    "/data/deadlines": PageMetaSpec(
        path="/data/deadlines",
        slug="deadlines",
        kind="data",
        short_title="全台 80 校交換截止日總表",
        title="全台 80 校交換學生校內申請截止日行事曆總表｜依月份與學校查詢｜UniWay",
        h1="全台 80 校交換申請截止日總表",
        description="免登入查詢全台 80 所公私立大學出國交換校內甄選截止日行事曆總表，完整整理 1 至 12 月收件高峰分布、受理中與待確認狀態、梯次資訊與國際處官方簡章連結，支援依月份狀態即時篩選並一鍵帶入倒推時程表，實際申請期限以各校最新官方公告為準。",
        core_conclusion="彙整全台 80 所大學校級交換線上申請期限、送件狀態與國際處官方簡章連結，實際資格、名額與期限以各校最新官方公告為準。",
    ),
    "/data/language-requirements": PageMetaSpec(
        path="/data/language-requirements",
        slug="language-requirements",
        kind="data",
        short_title="交換語言門檻大調查",
        title="台灣交換學生語言門檻大調查｜多益・雅思・托福・日檢各分數段可申請校數｜UniWay",
        h1="交換語言門檻各分數段統計",
        description="免登入查閱全台 80 所大學海外合作校真實語言門檻大調查，完整統計多益 750／800／860、雅思 6.0／6.5、托福 79／88、CEFR 與日檢 N2／N1 各分數段明確達標頁數與去重外校數，不推論未公告標準，實際以各校官方公告為準。",
        core_conclusion="統計全台 80 所大學海外合作校於多益、雅思、托福、CEFR 與日檢各分數段列載校數，實際資格以各校最新官方公告為準。",
    ),
    "/data/top-partner-universities": PageMetaSpec(
        path="/data/top-partner-universities",
        slug="top-partner-universities",
        kind="data",
        short_title="全台締約海外名校 Top 50",
        title="全台最多台灣大學簽約的海外名校 Top 50｜跨校合作排行與母校連結｜UniWay",
        h1="全台締約最多海外姊妹校 Top 50",
        description="免登入查閱全台 80 所公私立大學跨校歸併排行，揭曉最多台灣大學締約之海外姊妹校 Top 50 名單、跨校共同締約總數、當期列載校數、國家與校名即時篩選，以及各台灣母校合作方案與國際處官方來源直達連結，實際資格與名額以各校最新官方公告為準。",
        core_conclusion="依全台 80 所大學公開名單統計締約校數最多之海外大學 Top 50 排行，實際資格與名額以各校最新官方公告為準。",
    ),
    "/tools/test-validity-checker": PageMetaSpec(
        path="/tools/test-validity-checker",
        slug="test-validity-checker",
        kind="tool",
        short_title="語檢成績效期檢查器",
        title="語言檢定成績效期檢查器｜托福・雅思・多益 2 年效期與提名日比對｜UniWay",
        h1="語言檢定成績效期檢查器",
        description="免登入輸入托福 TOEFL iBT、雅思 IELTS、多益 TOEIC 或日檢考試日期，連動全台 80 校校內收件日自動比對母校截止與海外姊妹校提名網報之 2 年成績效期，並試算官方成績單寄送緩衝天數，提早避開過期風險，實際以各校官方公告為準。",
        core_conclusion="依考試日期自動比對母校校內截止日與姊妹校提名日之兩年效期及寄送緩衝，實際規定以各校最新官方公告為準。",
    ),
    "/tools/eligibility-matcher": PageMetaSpec(
        path="/tools/eligibility-matcher",
        slug="eligibility-matcher",
        kind="tool",
        short_title="30 秒交換選校雷達",
        title="30 秒交換選校雷達｜母校＋語檢＋GPA＋預算＋洲別免登入即時篩選｜UniWay",
        h1="30 秒交換選校雷達",
        description="免登入選擇就讀之台灣母校並輸入語言檢定分數、GPA、學期預算上限與目標洲別，30 秒從全台 80 校真實合作校資料庫篩選出明確列載達標之海外姊妹校與五大洲分布統計，並支援一鍵帶入並排 PK 比較與複製摘要，實際資格與名額以各校最新官方公告為準。",
        core_conclusion="結合就讀母校、語言檢定成績、GPA、預算上限與洲別即時篩選資料庫合作校，實際資格與名額以各校最新官方公告為準。",
    ),
    "/tools/reverse-partner-search": PageMetaSpec(
        path="/tools/reverse-partner-search",
        slug="reverse-partner-search",
        kind="tool",
        short_title="海外名校反查器",
        title="海外名校反查器｜輸入國外大學反查台灣哪些大學有簽交換與門檻｜UniWay",
        h1="海外姊妹校締約母校反查器",
        description="免登入輸入早稻田、慕尼黑工大、延世、烏特勒支等中英文海外大學校名，即時反查全台 80 所公私立大學中哪幾所台灣母校列載交換合作、當期名額狀態、語言檢定門檻與跨校門檻總表，並附各母校官方簡章直達連結，實際資格與名額以各校最新官方公告為準。",
        core_conclusion="輸入海外大學名稱即可反查全台 80 所大學中哪些台灣母校列載合作關係與門檻，實際資格與名額以各校最新官方公告為準。",
    ),
    "/tools/preference-ranker": PageMetaSpec(
        path="/tools/preference-ranker",
        slug="preference-ranker",
        kind="tool",
        short_title="志願序風險檢查器",
        title="交換學生志願序風險配比檢查器｜夢幻・落點・保底排序與零名額提醒｜UniWay",
        h1="交換志願序風險配比檢查器",
        description="免登入從全台 80 校真實名單排入母校 5 組海外交換志願並標記夢幻衝刺、務實落點與保底安心層級，即時偵測零名額、未開放、待確認、缺少保底與志願倒掛等配比風險，支援上下調整排序、複製志願清單與分享組合連結，實際名額以各校最新官方公告為準。",
        core_conclusion="依夢幻、落點與保底層級檢視交換志願序排序，即時標示零名額、待確認與高門檻集中風險，實際名額以各校最新官方公告為準。",
    ),
    "/tools/fx-budget-planner": PageMetaSpec(
        path="/tools/fx-budget-planner",
        slug="fx-budget-planner",
        kind="tool",
        short_title="外幣分批換匯計算機",
        title="外幣換匯分批成本與交換資金缺口計算機｜日圓・歐元・美元批次均價｜UniWay",
        h1="外幣換匯分批成本與資金缺口計算機",
        description="免登入記錄已分批換入的日圓 JPY、歐元 EUR、美元 USD、韓元 KRW 或英鎊 GBP 金額與成交匯率，自動核算持有外幣加權均價、尚缺資金缺口與 -5% 至 +10% 匯率變動下補齊所需台幣總成本，實際牌告匯率以各銀行官方公告為準。",
        core_conclusion="彙算已換外幣批次均價與尚缺交換資金之台幣需求，並試算匯率波動對總自備款影響，實際收費標準以各校最新官方公告為準。",
    ),
    "/tools/housing-remittance-calculator": PageMetaSpec(
        path="/tools/housing-remittance-calculator",
        slug="housing-remittance-calculator",
        kind="tool",
        short_title="住宿費跨國匯款試算器",
        title="交換學生住宿費如何付？跨國匯款管道與手續費總成本試算｜UniWay",
        h1="交換學生住宿費繳費管道與跨國匯款試算器",
        description="免登入比較交換學生住宿費 4 種付款方式：銀行電匯 SWIFT、海外刷卡、Flywire 類平台與落地現金，即時試算手續費、匯差與實付台幣總成本，對照一次繳清與分月繳差額並附押金防詐 5 項檢查表，實際匯率與費率以各銀行及學校最新官方公告為準。",
        core_conclusion="免登入比較銀行電匯、海外刷卡、第三方繳費平台與落地現金四管道手續費與匯差，實付費率以各銀行公告為準。",
    ),
    "/tools/deadline-timezone-converter": PageMetaSpec(
        path="/tools/deadline-timezone-converter",
        slug="deadline-timezone-converter",
        kind="tool",
        short_title="跨時區截止時間換算器",
        title="海外交換截止時間跨時區＋夏令時間換算器｜歐美日韓轉台灣時間｜UniWay",
        h1="海外截止時間跨時區與夏令時間換算器",
        description="免登入輸入海外姊妹校網報、提名或宿舍申請截止時間，自動套用歐洲、英國、美加、日韓與澳洲 IANA 冬夏令時間（DST）規則換算精準台灣時間（UTC+8），並標示提前 24 小時安全送件線避開時差錯過，實際申請期限以各校最新官方公告為準。",
        core_conclusion="自動依海外姊妹校時區與冬夏令時間規則換算正確台灣截止時刻，並標示安全送件緩衝時間，實際期限以各校最新官方公告為準。",
    ),
    "/tools/application-checklist": PageMetaSpec(
        path="/tools/application-checklist",
        slug="application-checklist",
        kind="tool",
        short_title="申請與行前核對清單",
        title="交換學生申請文件與行前必備核對清單產生器｜依國家與階段列印 PDF｜UniWay",
        h1="交換申請文件與行前必備核對清單",
        description="免登入依日、韓、德、法、英、美、荷等交換目的地國家、校內甄選／姊妹校網報／簽證行前三階段申請進度與在學役男身分，動態產出申請文件與行前必備核對清單，支援瀏覽器本機暫存勾選進度與一鍵列印存成 PDF，實際應繳文件以各校最新官方公告為準。",
        core_conclusion="依交換目的地國家與申請階段整理校內甄選、姊妹校網報及簽證行前必備文件清單並支援列印，實際規定以各校最新官方公告為準。",
    ),
    "/tools/study-plan-checker": PageMetaSpec(
        path="/tools/study-plan-checker",
        slug="study-plan-checker",
        kind="tool",
        short_title="英文讀書計畫體檢器",
        title="交換學生英文讀書計畫（Study Plan）結構與字數體檢器｜四大要素檢查｜UniWay",
        h1="英文讀書計畫結構與字數體檢器",
        description="免登入且草稿僅於本機瀏覽器運算絕不留存，貼上英文或中文交換讀書計畫（Study Plan）即時檢查字數上限、段落配置、英文平均句長可讀性，以及交換動機、目標選課對應、學術背景與返國抵免規劃四大核心要素，實際格式要求以各校最新官方公告為準。",
        core_conclusion="即時統計英文讀書計畫字數、段落數與動機、課程對應、學術背景及返國規劃四大結構要素，實際格式以各校最新官方公告為準。",
    ),
    "/tools/fact-sheet-worksheet": PageMetaSpec(
        path="/tools/fact-sheet-worksheet",
        slug="fact-sheet-worksheet",
        kind="tool",
        short_title="Fact Sheet 重點整理表",
        title="海外姊妹校 Fact Sheet 互動重點整理表｜12 項必讀欄位對照與匯出｜UniWay",
        h1="姊妹校 Fact Sheet 互動重點整理表",
        description="免登入依提名截止日、語言單科門檻、學院選課限制、最低 ECTS 學分、強制醫保與宿舍登記等 12 項關鍵欄位逐一整理兩所海外姊妹校 Fact Sheet 簡章，支援一鍵匯出 Markdown 表格與列印核對，實際規定以各校官方公告為準。",
        core_conclusion="提供姊妹校簡章十二項關鍵欄位互動填寫與多校並排對照匯出，協助逐項核對門檻與期限，實際規定以各校最新官方公告為準。",
    ),
    "/tools/email-template-generator": PageMetaSpec(
        path="/tools/email-template-generator",
        slug="email-template-generator",
        kind="tool",
        short_title="推薦信與國際處信件範本",
        title="交換學生推薦信邀約與國際處詢問信範本產生器｜中英雙語一鍵複製｜UniWay",
        h1="推薦信邀約與國際處詢問信範本產生器",
        description="免登入輸入師長稱謂、修課成績、目標海外交換大學與截止日期，一鍵產出中英雙語教授推薦信邀約信、禮貌提醒信及台灣與海外國際處詢問信範本草稿並即時複製，內附寄信提前時程與隨信附件檢核表，協助從容準備交換申請，實際規定以各校最新官方公告為準。",
        core_conclusion="依收件稱謂、修課名稱與截止日期產生中英雙語推薦信邀約及國際處詢問信草稿，實際規定以各校最新官方公告為準。",
    ),
    "/data/toeic-friendly-partners": PageMetaSpec(
        path="/data/toeic-friendly-partners",
        slug="toeic-friendly-partners",
        kind="data",
        short_title="多益友善交換學校清單",
        title="只考多益也能申請的交換學校清單｜全台 80 校列載 TOEIC 門檻合作校｜UniWay",
        h1="採計多益（TOEIC）交換合作校公開清單",
        description="免登入查詢全台 80 所公私立大學資料庫中明確列載多益（TOEIC）分數門檻之海外交換合作校公開清單，完整統計列載方案筆數、涵蓋母校數與 600–860 分數上限篩選，並附各校門檻標示型態與官方簡章來源，實際資格以各校官方公告為準。",
        core_conclusion="篩選全台 80 所大學資料庫中明確列載 TOEIC 分數門檻之海外合作校與國家分布，實際資格以各校最新官方公告為準。",
    ),
    "/data/destination-costs": PageMetaSpec(
        path="/data/destination-costs",
        slug="destination-costs",
        kind="data",
        short_title="各國交換預算與補助總表",
        title="熱門交換國家一學期預算與獎學金補助比較總表｜12 國生活費對照｜UniWay",
        h1="熱門交換國家一學期預算與官方補助比較總表",
        description="免登入並排比較日、韓、德、法、英、美、荷、捷、星、澳、加、西 12 國交換學生一學期住宿、伙食、交通、機票簽證醫保基準總費用與 +10% 匯差安全緩衝，同步列出全台 80 校各國締約海外大學數與可對接官方獎學金，實際收費標準以各校最新官方公告為準。",
        core_conclusion="並排比較十二個熱門交換國家一學期住宿、伙食、交通醫保預估費用與可對接官方獎助管道，實際收費標準以各校最新官方公告為準。",
    ),
    "/data/english-taught-partners": PageMetaSpec(
        path="/data/english-taught-partners",
        slug="english-taught-partners",
        kind="data",
        short_title="歐陸日韓英語授課名校庫",
        title="歐陸與日韓「英語授課」交換名校資料庫｜免第二外語檢定合作校整理｜UniWay",
        h1="歐陸與日韓英語授課交換合作校資料庫",
        description="免登入彙整日本、韓國、德國、法國、荷蘭、捷克與北歐等非英語系國家中，全台 80 校明確列載英語檢定門檻或英語授課組別之海外合作大學資料庫，支援依國家、IELTS／TOEFL／TOEIC 門檻與校名篩選並直達締約母校頁，實際以官方公告為準。",
        core_conclusion="彙整非英語系國家中明確列載英語檢定門檻或英語授課交換方案之海外合作大學與締約母校，實際資格以各校最新官方公告為準。",
    ),
    "/data/scholarships-taiwan": PageMetaSpec(
        path="/data/scholarships-taiwan",
        slug="scholarships-taiwan",
        kind="data",
        short_title="台灣交換獎學金總表",
        title="台灣交換學生獎學金與補助總表｜學海飛颺・惜珠・各國政府與 80 校補助｜UniWay",
        h1="台灣交換學生獎學金與各國補助總表",
        description="免登入完整查詢台灣交換學生獎學金與各國補助總表，涵蓋教育部學海飛颺、學海惜珠、日本 JASSO、台灣交流協會、韓國 GKS、德國 DAAD、歐盟 Erasmus+ 與全台 80 所大學校內交換獎助資格、兼領規定及官方連結，實際以最新公告為準。",
        core_conclusion="彙整教育部學海系列、各國政府與全台 80 校交換獎助管道、申請身分條件及官方連結，實際資格以各校最新官方公告為準。",
    ),
}

WAVE3_PATHS: tuple[str, ...] = (
    "/tools/test-validity-checker",
    "/tools/eligibility-matcher",
    "/tools/reverse-partner-search",
    "/tools/preference-ranker",
    "/tools/fx-budget-planner",
    "/tools/deadline-timezone-converter",
    "/tools/application-checklist",
    "/tools/study-plan-checker",
    "/tools/fact-sheet-worksheet",
    "/tools/email-template-generator",
    "/data/toeic-friendly-partners",
    "/data/destination-costs",
    "/data/english-taught-partners",
    "/data/scholarships-taiwan",
)

WAVE2_PATHS: tuple[str, ...] = (
    "/tools/partner-compare",
    "/tools/military-service-exit-checker",
    "/tools/scholarship-finder",
    "/data/language-requirements",
    "/data/top-partner-universities",
)

WAVE1_PATHS: tuple[str, ...] = tuple(WAVE1_SPECS.keys())

for _path, _spec in WAVE1_SPECS.items():
    if len(_spec.title) > 65:
        raise ValueError(f"{_path} title length {len(_spec.title)} must be <= 65")
    if not (40 <= len(_spec.core_conclusion) <= 60):
        raise ValueError(f"{_path} core_conclusion length {len(_spec.core_conclusion)} must be 40..60")
    if not (115 <= len(_spec.description) <= 155):
        raise ValueError(f"{_path} description length {len(_spec.description)} must be 115..155")


ORGANIZATION_DESCRIPTION = "UniWay 是獨立的交換學生資訊整理平台，並非大學或政府單位，不保證名額、錄取或補助。"

ORGANIZATION_SOCIAL_PROFILES: tuple[str, ...] = (
    "https://www.instagram.com/uniway.tw/",
    "https://www.threads.com/@uniway.tw",
    "https://www.youtube.com/@Uniway-k7k",
)

DATASET_TEMPORAL_COVERAGE = "2026/2027"


def organization_schema(origin: str) -> dict[str, Any]:
    """Complete Organization JSON-LD aligned with homepage #organization graph (logo + sameAs)."""
    clean_origin = origin.rstrip("/")
    return {
        "@type": "Organization",
        "@id": clean_origin + "/#organization",
        "name": "UniWay",
        "url": clean_origin + "/",
        "description": ORGANIZATION_DESCRIPTION,
        "logo": {
            "@type": "ImageObject",
            "url": clean_origin + "/static/assets/brand/apple-touch-icon.png",
            "width": 180,
            "height": 180,
        },
        "sameAs": list(ORGANIZATION_SOCIAL_PROFILES),
    }


WEBAPP_FEATURE_LISTS: dict[str, tuple[str, ...]] = {
    "/tools": (
        "整合 19 款台灣交換學生免登入免費換算與試算工具",
        "涵蓋學分 GPA、全台 80 校語檢門檻、12 國預算、住宿匯款與 .ics 時程",
        "支援無 JavaScript 伺服器完整輸出與一鍵複製純文字／Markdown 引用",
    ),
    "/tools/ects-credit-converter": (
        "即時換算歐洲 ECTS、台灣學分、美國學期／學季制與日本単位",
        "自動試算 25–30 小時總學習工作量與母校最低修課門檻緩衝課數",
        "一鍵複製純文字與 Markdown 換算摘要及分享連結",
    ),
    "/tools/gpa-converter": (
        "支援台灣百分制、4.3 制與 4.0 制 GPA 即時互轉",
        "內建德國交換必備巴伐利亞公式（1.0–4.0 制截斷小數第一位）",
        "提供多科目學分加權精算表與等第對照參考",
    ),
    "/tools/language-score-converter": (
        "對照 IELTS、TOEFL iBT、TOEIC、CEFR 與日檢 JLPT 分數級距",
        "即時連動全台 80 所台灣母校資料庫統計明確列載達標合作校數",
        "區分明確達標、同級檢定與待確認條目，不推論未公告標準",
    ),
    "/tools/exchange-budget-calculator": (
        "內建日、韓、德、法、英、美等 12 個熱門交換國家生活費模板",
        "分列月生活費、機票簽證醫保一次性費用與獎學金折抵淨自備款",
        "自動試算 ±10% 匯率波動敏感度情境與緊急預備金建議",
    ),
    "/tools/timeline-generator": (
        "連動全台 80 所台灣母校校內交換截止日紀錄與出發學期",
        "自動倒推語檢、選校、推薦信、讀書計畫與送件等 8 個準備節點",
        "支援下載標準 RFC 5545 .ics 行事曆匯入 Google／Apple／Outlook",
    ),
    "/tools/partner-compare": (
        "從全台 80 校真實資料庫挑選 2 至 3 所海外姊妹校並排比較",
        "並排對照語言檢定門檻、當期名額狀態、可申請學制、學期與當地生活費",
        "支援下載 PNG 並排比較圖卡與一鍵複製比較摘要",
    ),
    "/tools/military-service-exit-checker": (
        "依出返國日期自動核算停留天數並判定 4 個月短期出境與專案核准差異",
        "提供學校推薦出國交換專案核准必備文件與母校造冊倒推節點",
        "支援下載專屬兵役核准倒推 .ics 行事曆與官方役政系統連結",
    ),
    "/tools/scholarship-finder": (
        "依中華民國國籍學籍身分、交換地區與研修期程即時篩選官方補助",
        "涵蓋學海飛颺、學海惜珠、日本 JASSO、韓國 GKS、德國 DAAD、歐盟 Erasmus+ 與 80 校校內補助",
        "標示兼領限制與未納入原因，附各主辦單位官方連結",
    ),
    "/tools/test-validity-checker": (
        "自動計算托福 TOEFL iBT、雅思 IELTS 與多益 TOEIC 兩年成績效期",
        "連動全台 80 校截止日同步比對母校收件日與海外姊妹校提名網報日",
        "試算官方成績單寄送緩衝天數並提早標示過期風險",
    ),
    "/tools/eligibility-matcher": (
        "結合台灣母校、語言檢定分數、GPA、學期預算上限與目標洲別 30 秒快篩",
        "即時回傳全台 80 校資料庫中明確列載達標合作校與五大洲分布",
        "支援一鍵將達標合作校帶入姊妹校並排 PK 比較器",
    ),
    "/tools/reverse-partner-search": (
        "輸入中英文海外大學校名反查全台 80 所大學哪些母校列載合作關係",
        "同步呈現跨校締約總數、當期名額狀態與各母校語言門檻",
        "直達跨校門檻總表與各母校國際處官方簡章連結",
    ),
    "/tools/preference-ranker": (
        "從母校真實名單排入 5 組海外交換志願並標記夢幻、落點與保底層級",
        "即時偵測零名額、未開放、待確認、缺少保底與志願倒掛風險",
        "支援上下調整排序、複製志願清單與分享志願組合網址",
    ),
    "/tools/fx-budget-planner": (
        "記錄日圓、歐元、美元、韓元、英鎊多批次已換匯金額與成交匯率",
        "自動計算持有外幣加權均價、尚缺外幣資金缺口與進度百分比",
        "提供 -5% 至 +10% 匯率變動情境試算補齊所需台幣總成本",
    ),
    "/tools/housing-remittance-calculator": (
        "比較台灣銀行電匯 SWIFT、海外刷卡、Flywire 類平台與落地現金 4 管道實付台幣總成本",
        "試算一次繳清與分月 2–10 期電匯累計手續費差額與隱形成本",
        "支援 EUR、USD、JPY、KRW、GBP、AUD、CAD、SGD 8 種常用交換幣別",
        "內建跨國匯住宿費與押金防詐 5 項互動檢查表",
    ),
    "/tools/deadline-timezone-converter": (
        "依 IANA 時區資料庫自動判定歐美、英國與澳洲冬夏令時間（DST）",
        "將海外姊妹校網報或宿舍申請截止時間精準換算為台灣時間（UTC+8）",
        "自動標示提前 24 小時安全送件線，避開跨國時差錯過期限",
    ),
    "/tools/application-checklist": (
        "依目的地國家、校內甄選／姊妹校網報／簽證行前三階段與役男身分動態產出核對清單",
        "內建日、德、法、美等國簽證與財力證明重點項目",
        "支援瀏覽器本機暫存勾選進度與一鍵列印存成 PDF",
    ),
    "/tools/study-plan-checker": (
        "瀏覽器本機即時計算英文與中文交換讀書計畫字數、段落數與句長可讀性",
        "檢查交換動機、修課規劃、學術背景與返國銜接四大核心結構要素",
        "免登入且草稿不傳送伺服器留存，兼顧隱私與寫作效率",
    ),
    "/tools/fact-sheet-worksheet": (
        "提供海外姊妹校 Fact Sheet 12 項關鍵條件並排整理欄位",
        "涵蓋提名截止日、語言單科門檻、最低 ECTS、強制醫保與宿舍登記",
        "支援一鍵匯出 Markdown 表格與列印核對",
    ),
    "/tools/email-template-generator": (
        "即時產生中英雙語教授推薦信邀約信、禮貌提醒信與國內外國際處詢問信",
        "套入師長稱謂、修課成績、目標交換大學與截止日一鍵複製",
        "附寄信建議提前時程與隨信附件禮儀檢核表",
    ),
}

DATASET_DISTRIBUTIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "/data": (
        ("全台 80 校交換資料庫總體統計 JSON", "/api/public/stats/overview"),
        ("UniWay 公開唯讀 API OpenAPI 3.1.0 規格 JSON", "/api/public/openapi.json"),
    ),
    "/data/taiwan-exchange-overview": (
        ("全台 80 所台灣母校合作規模與來源清單 JSON", "/api/public/schools"),
        ("全台 80 校交換資料庫總覽統計 JSON", "/api/public/stats/overview"),
    ),
    "/data/deadlines": (
        ("全台 80 校交換校內申請截止日與簡章連結 JSON", "/api/public/deadlines"),
    ),
    "/data/language-requirements": (
        ("語言檢定門檻與明確達標合作校篩選 JSON", "/api/public/partners/filter?test=ielts&score=6.5"),
        ("全台 80 校交換資料庫總體統計 JSON", "/api/public/stats/overview"),
    ),
    "/data/top-partner-universities": (
        ("跨校海外合作大學締約母校反查 JSON", "/api/public/partners/reverse-lookup"),
        ("全台 80 校海外合作規模總覽 JSON", "/api/public/stats/overview"),
    ),
    "/data/toeic-friendly-partners": (
        ("採計多益（TOEIC）門檻交換合作校篩選 JSON", "/api/public/partners/filter?test=toeic&score=800"),
        ("全台 80 所台灣母校合作規模與來源清單 JSON", "/api/public/schools"),
    ),
    "/data/destination-costs": (
        ("全台 80 校海外締約國家與合作規模統計 JSON", "/api/public/stats/overview"),
        ("全台 80 所台灣母校合作資源清單 JSON", "/api/public/schools"),
    ),
    "/data/english-taught-partners": (
        ("歐陸與非英語系英語門檻合作校篩選 JSON", "/api/public/partners/filter?test=ielts&score=6.5&region=europe"),
        ("跨校海外大學締約母校反查 JSON", "/api/public/partners/reverse-lookup"),
    ),
    "/data/scholarships-taiwan": (
        ("全台 80 所台灣大學國際處官方入口與資源清單 JSON", "/api/public/schools"),
        ("全台 80 校交換校內申請時程與官方來源 JSON", "/api/public/deadlines"),
    ),
}


def safe_https_or_http_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return None
    if parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username and not parsed.password:
        return url.strip()
    return None


def is_public_university(u: UniversityProfile) -> bool:
    return u.school_name.startswith(("國立", "臺北市立", "高雄市立"))


def partner_group_id(partner: PartnerUniversity) -> str:
    import hashlib
    identity = f"{partner.country or ''}|{school_identity_key(partner.school_name)}"
    return hashlib.sha256(identity.encode()).hexdigest()[:20]


def get_real_deadlines_latest_date() -> str:
    """Return the latest real verified check date across all 80 universities' sourced deadline records."""
    rows = build_all_school_deadlines()
    dates = [r["checked_date"] for r in rows if r.get("checked_date")]
    return max(dates) if dates else CATALOG_LAST_CHECKED_AT


def get_partners_latest_checked(
    partners: Sequence[PartnerUniversity],
    fallback: str | None = None,
) -> str:
    """Extract the latest real checked date (YYYY-MM-DD) from a sequence of partner records."""
    dates = [p.checked_at.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d") for p in partners if p.checked_at is not None]
    if dates:
        return max(dates)
    return fallback or get_real_deadlines_latest_date()


def web_application_schema(
    origin: str,
    spec: PageMetaSpec,
    *,
    date_modified: str | None = None,
) -> dict[str, Any]:
    clean_origin = origin.rstrip("/")
    url = clean_origin + spec.path
    resolved_date = date_modified or get_real_deadlines_latest_date()
    features = WEBAPP_FEATURE_LISTS.get(
        spec.path,
        (spec.core_conclusion, "免登入於瀏覽器即時互動試算並支援無 JavaScript 輸出"),
    )
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "@id": url + "#webapp",
        "name": spec.h1,
        "url": url,
        "description": spec.description,
        "applicationCategory": "EducationalApplication",
        "operatingSystem": "All",
        "browserRequirements": "支援無 JavaScript 伺服器完整輸出；啟用瀏覽器腳本可即時互動試算",
        "inLanguage": "zh-Hant",
        "isAccessibleForFree": True,
        "dateModified": resolved_date,
        "featureList": list(features),
        "offers": {
            "@type": "Offer",
            "price": "0",
            "priceCurrency": "TWD",
        },
        "publisher": organization_schema(clean_origin),
    }


def dataset_schema(
    origin: str,
    spec: PageMetaSpec,
    *,
    variables: Sequence[str],
    keywords: Sequence[str],
    date_modified: str = CATALOG_LAST_CHECKED_AT,
    temporal_coverage: str = DATASET_TEMPORAL_COVERAGE,
) -> dict[str, Any]:
    clean_origin = origin.rstrip("/")
    url = clean_origin + spec.path
    org = organization_schema(clean_origin)
    dist_specs = DATASET_DISTRIBUTIONS.get(spec.path, DATASET_DISTRIBUTIONS["/data"])
    distributions = [
        {
            "@type": "DataDownload",
            "name": name,
            "encodingFormat": "application/json",
            "contentUrl": sanitize_clean_share_url(clean_origin + api_path),
        }
        for name, api_path in dist_specs
    ]
    return {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "@id": url + "#dataset",
        "name": spec.h1,
        "description": f"{spec.description} {MANDATORY_DISCLAIMER}",
        "url": url,
        "inLanguage": "zh-Hant",
        "isAccessibleForFree": True,
        "license": clean_origin + "/editorial-policy",
        "dateModified": date_modified,
        "spatialCoverage": {
            "@type": "Place",
            "name": "Taiwan",
        },
        "temporalCoverage": temporal_coverage,
        "distribution": distributions,
        "keywords": list(keywords),
        "variableMeasured": list(variables),
        "creator": org,
        "publisher": dict(org),
    }


def faq_page_schema(origin: str, path: str, faqs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    url = origin + path
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": url + "#faq",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": a,
                },
            }
            for q, a in faqs
        ],
    }


def render_core_summary_and_citation_box(
    origin: str,
    spec: PageMetaSpec,
    *,
    checked_date: str | None = None,
    conclusion_override: str | None = None,
) -> str:
    """Render top-of-page compact AI-quotable 40-60 char TL;DR + one-click citation bar.

    Uses real verified database update dates (never fabricated clock dates), stays compact
    and high-contrast without small gray footnote walls, and remains 100% SSR-readable without JS.
    """
    verified_date = checked_date or get_real_deadlines_latest_date()
    full_url = origin + spec.path
    conclusion = conclusion_override if (conclusion_override and 40 <= len(conclusion_override) <= 60) else spec.core_conclusion
    citation_text = (
        f"UniWay（2026）。《{spec.h1}》。取自 {full_url}"
        f"（資料庫統計更新日：{verified_date}；{MANDATORY_DISCLAIMER}）"
    )
    badge_heading = "一分鐘數據結論" if spec.kind in ("data", "data_hub") else "一分鐘核心規則"
    return f"""<section class="uw-tldr-bar" data-answer-capsule aria-label="核心事實摘要與一鍵引用">
  <div class="uw-tldr-main">
    <h2 class="uw-tldr-badge">{badge_heading}</h2>
    <p class="uw-core-text" data-core-conclusion>{escape(conclusion)}</p>
  </div>
  <button type="button" class="uw-btn uw-btn-sm uw-btn-outline uw-tldr-copy-btn" data-copy-target="uw-citation-code">複製引用</button>
  <details class="uw-tldr-cite-pop" data-citation-box>
    <summary>引用格式</summary>
    <div class="uw-tldr-cite-panel">
      <code id="uw-citation-code" class="uw-citation-code">{escape(citation_text)}</code>
    </div>
  </details>
</section>"""


def sanitize_clean_share_url(url: str) -> str:
    """Strip any ?home= parameter so shared/cited links always point to a clean canonical URL."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    if not parsed.query:
        return raw
    kept_pairs = [
        (k, v)
        for k, v in (pair.split("=", 1) if "=" in pair else (pair, "") for pair in parsed.query.split("&"))
        if k and k.lower() != "home"
    ]
    rebuilt_query = "&".join(f"{k}={v}" if v != "" else k for k, v in kept_pairs)
    base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}" if parsed.scheme else parsed.path
    if rebuilt_query:
        base += f"?{rebuilt_query}"
    if parsed.fragment:
        base += f"#{parsed.fragment}"
    return base


def _strip_home_param_in_text(text: str) -> str:
    """Defensively strip any ?home=... or &home=... query params inside share snippets."""
    cleaned = re.sub(r"([?&])home=[^&\s)）\]\"'<>]+(&)?", lambda m: m.group(1) if m.group(2) else "", text)
    return re.sub(r"\?(?=[)\s）\]\"'<>]|$)", "", cleaned)


def render_share_citation_box(
    origin: str,
    spec: PageMetaSpec,
    *,
    checked_date: str | None = None,
    plain_summary: str | None = None,
    markdown_summary: str | None = None,
) -> str:
    """Render compact '引用這份數據／分享試算結果' bar with one-click Plain Text (Dcard/PTT/LINE) & Markdown copy.

    Strictly emits clean canonical URLs (https://app.uniway-tw.com/...) without ?home= parameters,
    keeps preview collapsed by default to avoid small gray clutter, and works 100% without JS.
    """
    verified_date = checked_date or get_real_deadlines_latest_date()
    clean_url = sanitize_clean_share_url(origin.rstrip("/") + spec.path)
    is_data = spec.kind in ("data", "data_hub")
    heading = "引用這份數據／分享摘要" if is_data else "分享試算結果／引用工具"
    plain_btn_label = "複製 Dcard／PTT 摘要" if is_data else "複製 Dcard／PTT 純文字"
    md_btn_label = "複製 Markdown 引用"
    kind_attr = "data" if is_data else "tool"

    body_plain = _strip_home_param_in_text((plain_summary or spec.core_conclusion).strip())
    body_md_raw = _strip_home_param_in_text((markdown_summary or body_plain).strip())
    md_lines = [line.strip() for line in body_md_raw.splitlines() if line.strip()]
    md_quote_body = "\n".join(f"> {line}" for line in md_lines)

    if is_data:
        plain_text = (
            f"【UniWay 公開交換數據｜{spec.h1}】\n"
            f"{body_plain}\n"
            f"官方來源：{clean_url}（統計更新日：{verified_date}；{MANDATORY_DISCLAIMER}）"
        )
        markdown_text = (
            f"> **[{spec.h1}｜UniWay]({clean_url})**\n"
            f"{md_quote_body}\n"
            f"> 資料來源：[UniWay 公開交換數據]({clean_url})（更新日：{verified_date}；{MANDATORY_DISCLAIMER}）"
        )
    else:
        plain_text = (
            f"【UniWay 免費試算｜{spec.h1}】\n"
            f"{body_plain}\n"
            f"試算工具：{clean_url}（{MANDATORY_DISCLAIMER}）"
        )
        markdown_text = (
            f"> **[{spec.h1}｜UniWay]({clean_url})**\n"
            f"{md_quote_body}\n"
            f"> 免費試算：[UniWay {spec.short_title}]({clean_url})（更新日：{verified_date}；{MANDATORY_DISCLAIMER}）"
        )

    return f"""<section class="uw-share-cite" data-share-citation-box data-share-kind="{kind_attr}" data-share-title="{escape(spec.h1)}" data-share-short="{escape(spec.short_title)}" data-share-url="{escape(clean_url)}" data-share-date="{escape(verified_date)}" aria-label="{escape(heading)}">
  <div class="uw-share-cite-bar">
    <div class="uw-share-cite-lead">
      <span class="uw-share-cite-badge">引用／分享</span>
      <strong class="uw-share-cite-heading">{escape(heading)}</strong>
    </div>
    <div class="uw-btn-group uw-share-cite-actions">
      <button type="button" class="uw-btn uw-btn-sm uw-btn-outline" data-copy-target="uw-share-plain-code" data-share-copy="plain">{escape(plain_btn_label)}</button>
      <button type="button" class="uw-btn uw-btn-sm uw-btn-outline" data-copy-target="uw-share-md-code" data-share-copy="markdown">{escape(md_btn_label)}</button>
    </div>
    <details class="uw-share-cite-pop">
      <summary>檢視全文</summary>
      <div class="uw-share-cite-panel">
        <div class="uw-share-cite-block">
          <span class="uw-share-cite-sublabel">純文字摘要（Dcard／PTT／LINE）</span>
          <pre id="uw-share-plain-code" class="uw-citation-code uw-share-pre" data-share-plain>{escape(plain_text)}</pre>
        </div>
        <div class="uw-share-cite-block">
          <span class="uw-share-cite-sublabel">Markdown 反向引用（Notion／方格子／Medium／GitHub）</span>
          <pre id="uw-share-md-code" class="uw-citation-code uw-share-pre" data-share-markdown>{escape(markdown_text)}</pre>
        </div>
      </div>
    </details>
  </div>
</section>"""


HIGH_POTENTIAL_HOME_SCHOOLS: tuple[tuple[str, str], ...] = (
    ("ntu", "臺大交換名單"),
    ("nccu", "政大交換名單"),
    ("tku", "淡江交換名單"),
    ("ncku", "成大交換名單"),
    ("nthu", "清大交換名單"),
    ("ncu", "中央交換名單"),
    ("nsysu", "中山交換名單"),
    ("fcu", "逢甲交換名單"),
    ("ntut", "北科交換名單"),
)

RELATED_TOPICAL_LINKS: dict[str, tuple[tuple[str, str], ...]] = {
    "/tools": (
        ("/guides/exchange-application", "交換申請全流程攻略"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 選課量攻略"),
        ("/guides/japan-exchange-cost", "日本交換生活費試算指南"),
        ("/guides/germany-exchange-cost", "德國交換費用與財力證明"),
        ("/data", "台灣交換公開數據中心（8 頁）"),
    ),
    "/tools/ects-credit-converter": (
        ("/guides/ects-exchange-course-load", "ECTS 學分怎麼算與選課量指南"),
        ("/guides/exchange-credit-transfer", "交換學分抵免與預審文件清單"),
        ("/guides/exchange-course-syllabus-assessment", "交換課綱 Syllabus 評量檢查表"),
        ("/tools/gpa-converter", "台灣大學 GPA 換算器"),
        ("/data/taiwan-exchange-overview", "全台 80 校交換資源總覽"),
    ),
    "/tools/gpa-converter": (
        ("/guides/exchange-eligibility", "交換資格 GPA 與語檢核對表"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分選課量指南"),
        ("/guides/exchange-transcript-of-records", "交換成績單下載與驗證流程"),
        ("/guides/nsysu-exchange-selection-scoring", "中山交換甄選加權與志願攻略"),
        ("/tools/ects-credit-converter", "歐洲 ECTS 學分換算器"),
    ),
    "/tools/language-score-converter": (
        ("/guides/exchange-eligibility", "交換資格與語言成績核對表"),
        ("/guides/english-taught-exchange-courses", "非英語系英語授課選課檢查表"),
        ("/guides/exchange-medium-of-instruction", "英語授課證明 MOI／EMI 核對"),
        ("/data/language-requirements", "全台 80 校語言門檻大調查"),
        ("/data/toeic-friendly-partners", "多益友善交換學校清單"),
    ),
    "/tools/exchange-budget-calculator": (
        ("/guides/exchange-budget", "交換學生一學期預算準備指南"),
        ("/guides/japan-exchange-cost", "日本交換生活費與宿舍估算"),
        ("/guides/germany-exchange-cost", "德國交換費用與財力證明指南"),
        ("/guides/korea-exchange-cost", "韓國交換生活費與韓元預算"),
        ("/tools/housing-remittance-calculator", "住宿費繳費與跨國匯款試算器"),
        ("/data/destination-costs", "12 國交換預算與官方補助總表"),
    ),
    "/tools/timeline-generator": (
        ("/guides/exchange-application", "交換申請流程與時間表"),
        ("/guides/exchange-recommendation-letter", "教授推薦信邀約與資料包指南"),
        ("/guides/exchange-study-plan", "英文讀書計畫四段寫作架構"),
        ("/guides/ntu-exchange-preference-rounds", "臺大交換志願與報到時程攻略"),
        ("/data/deadlines", "全台 80 校交換截止日總表"),
    ),
    "/tools/partner-compare": (
        ("/guides/exchange-fact-sheet", "姊妹校 Fact Sheet 必查重點"),
        ("/guides/exchange-semester-or-year", "交換一學期 vs 一學年怎麼選"),
        ("/guides/ntu-exchange-preference-rounds", "臺大校級兩階段志願序攻略"),
        ("/guides/ncku-exchange-program-routes", "成大校級／院級申請管道比較"),
        ("/data/top-partner-universities", "全台締約最多海外名校 Top 50"),
    ),
    "/tools/military-service-exit-checker": (
        ("/guides/exchange-application", "交換申請流程與行前文件時間表"),
        ("/guides/exchange-semester-or-year", "交換一學期與一學年期程規劃"),
        ("/guides/exchange-return-checklist", "交換返國後文件與返校清單"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
        ("/tools/application-checklist", "申請文件與行前核對清單"),
    ),
    "/tools/scholarship-finder": (
        ("/guides/exchange-scholarships", "學海飛颺、惜珠與 JASSO 補助指南"),
        ("/guides/exchange-scholarship-obligations", "交換獎學金核定後義務與追蹤"),
        ("/guides/japan-exchange-jasso-scholarship-stacking", "日本 JASSO 獎學金兼領規定"),
        ("/guides/nthu-exchange-scholarship-application", "清大出國交換獎學金申請核對"),
        ("/data/scholarships-taiwan", "台灣交換獎學金與 80 校補助總表"),
    ),
    "/tools/test-validity-checker": (
        ("/guides/exchange-eligibility", "交換資格與語檢效期核對表"),
        ("/guides/exchange-application", "交換申請流程與送件時間表"),
        ("/guides/exchange-fact-sheet", "姊妹校 Fact Sheet 提名期限核對"),
        ("/data/deadlines", "全台 80 校交換截止日總表"),
        ("/tools/language-score-converter", "語言檢定分數換算與選校查詢"),
    ),
    "/tools/eligibility-matcher": (
        ("/guides/exchange-eligibility", "交換資格 GPA 與語言成績核對表"),
        ("/guides/english-taught-exchange-courses", "英語授課課程挑選檢查表"),
        ("/guides/ntut-exchange-japan-partners-application", "北科大日本合作校與志願攻略"),
        ("/guides/tku-japan-exchange-application-revision", "淡江日本交換報名改期核對"),
        ("/data/language-requirements", "交換語言門檻各分數段統計"),
    ),
    "/tools/reverse-partner-search": (
        ("/guides/ntu-exchange-preference-rounds", "臺大校級兩階段交換名額攻略"),
        ("/guides/yonsei-exchange-mileage-courses-housing", "延世大學交換選課與宿舍檢查表"),
        ("/guides/kyoto-university-exchange-tracks", "京都大學交換選組與修課核對"),
        ("/guides/utrecht-exchange-ssh-housing", "烏特列茲大學宿舍申請檢查表"),
        ("/data/top-partner-universities", "全台締約海外名校 Top 50"),
    ),
    "/tools/preference-ranker": (
        ("/guides/ntu-exchange-preference-rounds", "臺大交換志願序與分發攻略"),
        ("/guides/nsysu-exchange-selection-scoring", "中山交換三區志願表核對指南"),
        ("/guides/nccu-exchange-withdrawal-deposit", "政大交換棄權與保證金退費規則"),
        ("/guides/ncku-exchange-program-routes", "成大校級／院級交換管道比較"),
        ("/tools/partner-compare", "海外姊妹校並排 PK 比較器"),
    ),
    "/tools/fx-budget-planner": (
        ("/guides/exchange-currency-budget", "交換預算匯率變動與資金缺口"),
        ("/guides/exchange-budget", "交換學生一學期預算準備指南"),
        ("/guides/japan-exchange-cost", "日本交換一學期生活費估算"),
        ("/guides/germany-exchange-cost", "德國交換費用與限制提領帳戶"),
        ("/tools/housing-remittance-calculator", "住宿費繳費與跨國匯款試算器"),
        ("/tools/exchange-budget-calculator", "交換學生預算試算器"),
    ),
    "/tools/housing-remittance-calculator": (
        ("/guides/exchange-housing-checklist", "交換住宿宿舍與租屋押金清單"),
        ("/guides/exchange-budget", "交換學生一學期預算準備指南"),
        ("/guides/exchange-currency-budget", "交換預算匯率變動與資金缺口"),
        ("/tools/exchange-budget-calculator", "交換學生預算試算器"),
        ("/data/destination-costs", "12 國交換預算與官方補助總表"),
        ("/tools", "19 款免登入交換免費工具箱"),
    ),
    "/tools/deadline-timezone-converter": (
        ("/guides/exchange-deadline-timezones", "交換截止時間跨時區與夏令檢查表"),
        ("/guides/exchange-fact-sheet", "姊妹校 Fact Sheet 提名期限解讀"),
        ("/guides/exchange-application", "交換申請全流程與送件時程"),
        ("/data/deadlines", "全台 80 校交換截止日總表"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
    ),
    "/tools/application-checklist": (
        ("/guides/exchange-housing-checklist", "交換住宿宿舍與租屋押金清單"),
        ("/guides/exchange-arrival-week", "交換生抵達第一週報到與通訊清單"),
        ("/guides/exchange-return-checklist", "交換返國文件與學分採認清單"),
        ("/guides/exchange-confirmation-of-stay", "研修期間證明 Confirmation of Stay"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
    ),
    "/tools/study-plan-checker": (
        ("/guides/exchange-study-plan", "交換讀書計畫四段架構與示例"),
        ("/guides/exchange-interview-practice", "交換面試英文追問準備指南"),
        ("/guides/exchange-recommendation-letter", "交換推薦信邀約與資料包整理"),
        ("/tools/email-template-generator", "推薦信與國際處信件範本產生器"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
    ),
    "/tools/fact-sheet-worksheet": (
        ("/guides/exchange-fact-sheet", "姊妹校 Fact Sheet 必讀重點指南"),
        ("/guides/exchange-course-syllabus-assessment", "交換課綱評量與作業高峰檢查表"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分選課量指南"),
        ("/guides/exchange-versus-visiting", "交換生 vs 訪問生學費與學分差異"),
        ("/tools/partner-compare", "海外姊妹校並排 PK 比較器"),
    ),
    "/tools/email-template-generator": (
        ("/guides/exchange-recommendation-letter", "教授推薦信邀約與進度追蹤指南"),
        ("/guides/exchange-study-plan", "交換讀書計畫寫作與附件整理"),
        ("/guides/exchange-application", "交換申請流程與送件注意事項"),
        ("/tools/study-plan-checker", "英文讀書計畫結構與字數體檢器"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
    ),
    "/data": (
        ("/guides/exchange-application", "交換學生申請流程與時間表"),
        ("/guides/japan-exchange-cost", "日本交換一學期生活費估算"),
        ("/guides/germany-exchange-cost", "德國交換費用與財力證明指南"),
        ("/guides/exchange-scholarships", "交換學生獎學金與學海補助整理"),
        ("/tools", "19 款免登入交換免費工具箱"),
    ),
    "/data/taiwan-exchange-overview": (
        ("/guides/ntu-exchange-preference-rounds", "臺大交換志願與兩階段名額攻略"),
        ("/guides/tku-japan-exchange-application-revision", "淡江日本交換報名改期與名單核對"),
        ("/guides/ncku-exchange-program-routes", "成大校級／院級交換申請比較"),
        ("/guides/ntut-exchange-japan-partners-application", "北科大日本合作校與申請核對"),
        ("/tools/eligibility-matcher", "30 秒交換選校雷達"),
    ),
    "/data/deadlines": (
        ("/guides/exchange-application", "交換申請流程與各季時間表"),
        ("/guides/exchange-deadline-timezones", "海外截止跨時區與夏令時間核對"),
        ("/guides/ncu-exchange-tuition-registration", "中央大學交換註冊與繳費核對"),
        ("/guides/fcu-exchange-course-records", "逢甲交換學分建檔與採認時程"),
        ("/tools/timeline-generator", "交換申請倒推時程產生器"),
    ),
    "/data/language-requirements": (
        ("/guides/exchange-eligibility", "交換資格 GPA 與語檢門檻核對表"),
        ("/guides/english-taught-exchange-courses", "非英語系英語授課選課檢查表"),
        ("/guides/exchange-medium-of-instruction", "英語授課證明 MOI／EMI 核對"),
        ("/tools/language-score-converter", "語言檢定換算與合作校查詢"),
        ("/data/toeic-friendly-partners", "多益友善交換學校清單"),
    ),
    "/data/top-partner-universities": (
        ("/guides/yonsei-exchange-mileage-courses-housing", "延世大學交換選課與新村宿舍攻略"),
        ("/guides/kyoto-university-exchange-tracks", "京都大學交換 KUINEP／GEA 核對"),
        ("/guides/utrecht-exchange-ssh-housing", "烏特列茲大學 SSH 宿舍申請指南"),
        ("/guides/tum-exchange-deutschlandticket", "慕尼黑工大交換月票與生活指南"),
        ("/tools/reverse-partner-search", "海外姊妹校締約母校反查器"),
    ),
    "/data/toeic-friendly-partners": (
        ("/guides/exchange-eligibility", "交換申請資格與語檢門檻核對表"),
        ("/guides/english-taught-exchange-courses", "英語授課課程挑選檢查表"),
        ("/guides/exchange-medium-of-instruction", "MOI／EMI 英語授課證明核對"),
        ("/tools/language-score-converter", "語言檢定換算與合作校查詢"),
        ("/data/language-requirements", "交換語言門檻各分數段統計"),
    ),
    "/data/destination-costs": (
        ("/guides/japan-exchange-cost", "日本交換一學期預算與宿舍估算"),
        ("/guides/germany-exchange-cost", "德國交換生活費與財力證明攻略"),
        ("/guides/korea-exchange-cost", "韓國交換生活費與韓元預算指南"),
        ("/guides/france-exchange-caf-housing-aid", "法國交換 CAF 住房補助試算"),
        ("/tools/housing-remittance-calculator", "住宿費繳費與跨國匯款試算器"),
        ("/tools/exchange-budget-calculator", "交換學生預算試算器"),
    ),
    "/data/english-taught-partners": (
        ("/guides/english-taught-exchange-courses", "英語授課選課檢查表"),
        ("/guides/exchange-medium-of-instruction", "MOI／EMI 語言資格核對指南"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 選課量與學習時數"),
        ("/guides/utrecht-exchange-ssh-housing", "烏特列茲大學交換宿舍申請指南"),
        ("/tools/eligibility-matcher", "30 秒交換選校雷達"),
    ),
    "/data/scholarships-taiwan": (
        ("/guides/exchange-scholarships", "交換學生獎學金申請總整理"),
        ("/guides/exchange-scholarship-obligations", "獎學金核定後義務與核銷追蹤"),
        ("/guides/japan-exchange-jasso-scholarship-stacking", "日本 JASSO 獎學金兼領規定"),
        ("/guides/ntust-exchange-application-scholarship", "臺科大交換申請與獎學金攻略"),
        ("/tools/scholarship-finder", "交換獎學金快速篩選器"),
    ),
}


def render_related_links_section(path: str) -> str:
    """Render clean bidirectional topical links to matching guides, tools/data, and high-potential home schools.

    Zero ?home= parameters; 100% SSR visible for crawlers while keeping a clean pill-row layout below the main card.
    """
    topical = RELATED_TOPICAL_LINKS.get(path, RELATED_TOPICAL_LINKS["/tools"])
    guide_chips = "".join(
        f'<a class="uw-rel-chip" href="{escape(href)}">{escape(label)}</a>'
        for href, label in topical
    )
    school_chips = "".join(
        f'<a class="uw-rel-chip uw-rel-school" href="/schools/{escape(sid)}">{escape(label)}</a>'
        for sid, label in HIGH_POTENTIAL_HOME_SCHOOLS
    )
    return (
        '<section class="uw-related-links" aria-label="相關攻略與熱門台灣母校交換專頁">'
        '<div class="uw-rel-row"><span class="uw-rel-label">延伸閱讀</span>'
        f'<nav class="uw-rel-chips" aria-label="相關攻略與工具">{guide_chips}</nav></div>'
        '<div class="uw-rel-row"><span class="uw-rel-label">熱門母校</span>'
        f'<nav class="uw-rel-chips" aria-label="熱門台灣母校交換頁">{school_chips}</nav></div>'
        "</section>"
    )


def render_faq_section(faqs: Sequence[tuple[str, str]], heading: str = "常見問題") -> str:
    items_html = "".join(
        f'<details class="uw-faq-item"><summary>{escape(q)}</summary><div class="uw-faq-answer"><p>{escape(a)}</p></div></details>'
        for q, a in faqs
    )
    full_heading = heading if "官方" in heading or "依據" in heading else f"{heading}與官方資料依據"
    capsule = "本頁彙整台灣 80 校公開簡章與常見申請疑問，僅供事前試算規劃，實際資格、名額與期限以各校最新官方公告為準。"
    return (
        f'<details class="uw-drawer" id="faq">'
        f'<summary><h2 class="uw-drawer-h2">{escape(full_heading)}（{len(faqs)} 題）</h2></summary>'
        f'<div class="uw-drawer-body">'
        f'<p class="uw-section-capsule" data-section-capsule>{escape(capsule)}</p>'
        f'<div class="uw-faq-list">{items_html}</div></div>'
        f"</details>"
    )


class _InflightSlot:
    """Single-flight coordination primitive preventing cache stampede on cold keys."""

    __slots__ = ("event", "value", "error")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.value: Any = None
        self.error: BaseException | None = None


class SingleFlightTtlCache:
    """Thread-safe bounded LRU cache with single-flight deduplication and background SWR."""

    def __init__(
        self,
        max_entries: int = 128,
        *,
        fresh_ttl: float = 300.0,
        stale_ttl: float = 3600.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max_entries = max_entries
        self._fresh_ttl = fresh_ttl
        self._stale_ttl = max(stale_ttl, fresh_ttl)
        self._clock = clock
        self._lock = threading.Lock()
        self._store: OrderedDict[Any, tuple[Any, float, float]] = OrderedDict()
        self._inflight: dict[Any, _InflightSlot] = {}
        self._refreshing: set[Any] = set()

    def _now(self) -> float:
        return self._clock() if self._clock is not None else monotonic()

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._refreshing.clear()

    def _put(self, key: Any, value: Any) -> None:
        now = self._now()
        with self._lock:
            self._store[key] = (value, now + self._fresh_ttl, now + self._stale_ttl)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def _spawn_refresh(self, key: Any, builder: Callable[[], Any]) -> None:
        def _run() -> None:
            try:
                fresh = builder()
                self._put(key, fresh)
            except Exception:
                logging.getLogger(__name__).debug("Background SWR dataset refresh failed for %r", key, exc_info=True)
            finally:
                with self._lock:
                    self._refreshing.discard(key)

        t = threading.Thread(target=_run, name="uw-swr-data", daemon=True)
        t.start()

    def get_or_build(self, key: Any, builder: Callable[[], Any]) -> Any:
        now = self._now()
        spawn = False
        stale_val: Any = None
        slot: _InflightSlot | None = None
        leader = False

        with self._lock:
            hit = self._store.get(key)
            if hit is not None:
                val, fresh_until, stale_until = hit
                if now < fresh_until:
                    self._store.move_to_end(key)
                    return val
                if now < stale_until:
                    self._store.move_to_end(key)
                    stale_val = val
                    if key not in self._refreshing:
                        self._refreshing.add(key)
                        spawn = True
                else:
                    self._store.pop(key, None)

            if stale_val is None:
                slot = self._inflight.get(key)
                if slot is None:
                    slot = _InflightSlot()
                    self._inflight[key] = slot
                    leader = True

        if stale_val is not None:
            if spawn:
                self._spawn_refresh(key, builder)
            return stale_val

        assert slot is not None
        if not leader:
            slot.event.wait()
            if slot.error is not None:
                raise slot.error
            return slot.value

        try:
            built = builder()
            self._put(key, built)
            slot.value = built
            return built
        except BaseException as exc:
            slot.error = exc
            raise
        finally:
            with self._lock:
                self._inflight.pop(key, None)
            slot.event.set()


class CachedHtmlStore:
    """Thread-safe bounded LRU HTML cache with single-flight anti-stampede and background SWR."""

    def __init__(
        self,
        max_entries: int = 512,
        *,
        fresh_ttl: float = 300.0,
        stale_ttl: float = 3600.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max_entries = max_entries
        self._fresh_ttl = fresh_ttl
        self._stale_ttl = max(stale_ttl, fresh_ttl)
        self._clock = clock
        self._lock = threading.Lock()
        self._store: OrderedDict[tuple[Any, ...], tuple[bytes, str, str, float, float]] = OrderedDict()
        self._inflight: dict[tuple[Any, ...], _InflightSlot] = {}
        self._refreshing: set[tuple[Any, ...]] = set()

    def _now(self) -> float:
        return self._clock() if self._clock is not None else monotonic()

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._refreshing.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._store)

    @staticmethod
    def _to_response(body_bytes: bytes, etag: str, cache_control: str) -> Any:
        from fastapi.responses import HTMLResponse
        return HTMLResponse(
            content=body_bytes,
            headers={"Cache-Control": cache_control, "ETag": etag},
        )

    def _store_response(self, key: tuple[Any, ...], response: Any) -> tuple[bytes, str, str] | None:
        body_bytes = getattr(response, "body", b"")
        if not body_bytes or getattr(response, "status_code", 200) != 200:
            return None
        etag = response.headers.get("etag") or f'W/"{hashlib.sha256(body_bytes).hexdigest()[:24]}"'
        response.headers["ETag"] = etag
        cache_control = response.headers.get("cache-control") or "public, max-age=300, stale-while-revalidate=3600"
        response.headers["Cache-Control"] = cache_control
        payload = bytes(body_bytes)
        now = self._now()
        with self._lock:
            self._store[key] = (payload, etag, cache_control, now + self._fresh_ttl, now + self._stale_ttl)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)
        return (payload, etag, cache_control)

    def _spawn_refresh(self, key: tuple[Any, ...], builder: Callable[[], Any]) -> None:
        def _run() -> None:
            try:
                response = builder()
                self._store_response(key, response)
            except Exception:
                logging.getLogger(__name__).debug("Background SWR HTML refresh failed for %r", key, exc_info=True)
            finally:
                with self._lock:
                    self._refreshing.discard(key)

        t = threading.Thread(target=_run, name="uw-swr-html", daemon=True)
        t.start()

    def get_or_build(
        self,
        key: tuple[Any, ...] | None,
        builder: Callable[[], Any],
    ) -> Any:
        if key is None:
            return builder()

        now = self._now()
        stale_entry: tuple[bytes, str, str] | None = None
        spawn = False
        slot: _InflightSlot | None = None
        leader = False

        with self._lock:
            hit = self._store.get(key)
            if hit is not None:
                body_bytes, etag, cache_control, fresh_until, stale_until = hit
                if now < fresh_until:
                    self._store.move_to_end(key)
                    return self._to_response(body_bytes, etag, cache_control)
                if now < stale_until:
                    self._store.move_to_end(key)
                    stale_entry = (body_bytes, etag, cache_control)
                    if key not in self._refreshing:
                        self._refreshing.add(key)
                        spawn = True
                else:
                    self._store.pop(key, None)

            if stale_entry is None:
                slot = self._inflight.get(key)
                if slot is None:
                    slot = _InflightSlot()
                    self._inflight[key] = slot
                    leader = True

        if stale_entry is not None:
            if spawn:
                self._spawn_refresh(key, builder)
            return self._to_response(*stale_entry)

        assert slot is not None
        if not leader:
            slot.event.wait()
            if slot.error is not None:
                raise slot.error
            if isinstance(slot.value, tuple):
                return self._to_response(*slot.value)
            return slot.value

        try:
            response = builder()
            stored = self._store_response(key, response)
            slot.value = stored if stored is not None else response
            return response
        except BaseException as exc:
            slot.error = exc
            raise
        finally:
            with self._lock:
                self._inflight.pop(key, None)
            slot.event.set()


class ToolsDataCacheCoordinator:
    """Shared HTML + dataset cache coordinator across all 28 /tools/* and /data/* routes."""

    def __init__(
        self,
        *,
        settings: Any,
        catalogue_loader: Callable[[UniversityProfile], tuple[list[PartnerUniversity], CatalogueSourceStatus | None]],
        fresh_ttl: float = 300.0,
        stale_ttl: float = 3600.0,
    ) -> None:
        self.settings = settings
        self.catalogue_loader = catalogue_loader
        self.html_cache = CachedHtmlStore(max_entries=512, fresh_ttl=fresh_ttl, stale_ttl=stale_ttl)
        self.data_cache = SingleFlightTtlCache(max_entries=160, fresh_ttl=fresh_ttl, stale_ttl=stale_ttl)
        self._warm_tasks: list[tuple[str, Callable[[], Any]]] = []
        self._fast_warm_tasks: list[tuple[str, Callable[[], Any]]] = []
        self.warmup_done = threading.Event()
        self.warmup_stats: dict[str, Any] = {"ran": False, "warmed_pages": 0, "duration_ms": 0.0, "errors": []}

    def html_key(self, route_name: str, params: tuple[Any, ...] = ()) -> tuple[Any, ...]:
        today_key = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d")
        return (self.settings.origin, self.settings.indexable, today_key, route_name, params)

    def register_warm_task(self, label: str, fn: Callable[[], Any], *, fast: bool = False) -> None:
        if fast:
            self._fast_warm_tasks.append((label, fn))
        else:
            self._warm_tasks.append((label, fn))

    def get_shared_entities(self) -> Mapping[Any, Any]:
        from .cross_school_partners import build_cross_school_entity_index

        def _build() -> Mapping[Any, Any]:
            entities, _ = build_cross_school_entity_index(self.catalogue_loader, require_complete=True)
            return entities

        return self.data_cache.get_or_build("cross_school_entities", _build)

    def get_school_overview(self) -> dict[str, Any]:
        return self.data_cache.get_or_build(
            "school_overview",
            lambda: summarize_schools_overview(self.catalogue_loader),
        )

    def get_school_deadlines(self) -> list[dict[str, Any]]:
        today_key = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d")
        return self.data_cache.get_or_build(
            ("school_deadlines", today_key),
            build_all_school_deadlines,
        )

    def warm_all(self) -> dict[str, Any]:
        started = monotonic()
        warmed = 0
        errors: list[str] = []
        for label, fn in (*self._fast_warm_tasks, *self._warm_tasks):
            try:
                fn()
                warmed += 1
            except Exception as exc:
                errors.append(f"{label}: {exc}")
                logging.getLogger(__name__).warning("Tools/data warmup step %s failed", label, exc_info=True)
        duration_ms = round((monotonic() - started) * 1000.0, 1)
        self.warmup_stats = {
            "ran": True,
            "warmed_pages": warmed,
            "duration_ms": duration_ms,
            "errors": errors,
        }
        self.warmup_done.set()
        logging.getLogger(__name__).info(
            "UniWay tools/data caches warmed (%d tasks in %.1f ms, %d errors)",
            warmed,
            duration_ms,
            len(errors),
        )
        return self.warmup_stats

    def start_background_warmup_if_configured(self) -> threading.Thread | None:
        explicit = os.environ.get("EXCHANGE_WARM_TOOLS_DATA", "").strip().lower()
        if explicit in {"0", "off", "false", "no"}:
            return None
        if explicit in {"1", "on", "true", "yes"}:
            should_warm = True
        else:
            warm_global = os.environ.get("EXCHANGE_WARM_CACHES", "").strip().lower() in {"1", "on", "true", "yes"}
            should_warm = bool(warm_global and getattr(self.settings, "indexable", False))
        if not should_warm:
            return None

        raw_delay = os.environ.get("EXCHANGE_WARM_TOOLS_DATA_DELAY_SECONDS", "").strip()
        try:
            base_delay = max(0.0, min(60.0, float(raw_delay))) if raw_delay else 1.5
        except ValueError:
            base_delay = 1.5
        # Small worker stagger avoids 4 simultaneous uvicorn workers contending on CPU right at boot
        stagger = ((os.getpid() % 4) * 0.5) if base_delay > 0 else 0.0
        delay = base_delay + stagger

        def _bg() -> None:
            if delay > 0:
                threading.Event().wait(delay)
            self.warm_all()

        thread = threading.Thread(target=_bg, name="uw-tools-data-warmup", daemon=True)
        thread.start()
        return thread


_INLINE_GEO_METHODOLOGY_RE = re.compile(
    r'(<details\s+class="uw-drawer"[^>]*\bdata-geo-methodology\b[^>]*>\s*)'
    r'<summary>(?!<h2\b)(.*?)</summary>(\s*<div class="uw-drawer-body">)',
    re.DOTALL,
)
_METHODOLOGY_SECTION_CAPSULE = (
    "本區整理操作方式、計算公式與資料分類口徑，未公布欄位標註待確認，實際規定以各校最新官方公告為準。"
)


def normalize_geo_methodology_drawers(body: str) -> str:
    """Ensure every inline data-geo-methodology drawer exposes an <h2> heading and 40-60 char SSR capsule."""
    capsule_html = (
        f'<p class="uw-section-capsule" data-section-capsule>{escape(_METHODOLOGY_SECTION_CAPSULE)}</p>'
    )
    return _INLINE_GEO_METHODOLOGY_RE.sub(
        lambda m: f'{m.group(1)}<summary><h2 class="uw-drawer-h2">{m.group(2)}</h2></summary>{m.group(3)}{capsule_html}',
        body,
    )


def render_methodology_drawer(
    heading: str,
    points: Sequence[str],
    *,
    drawer_id: str | None = None,
) -> str:
    """Zero-JS SSR formula/criteria drawer that keeps first screen clean while giving search/AI full methodology."""
    id_attr = f' id="{escape(drawer_id)}"' if drawer_id else ""
    items = "".join(f"<li>{escape(p)}</li>" for p in points if p and p.strip())
    return (
        f'<details class="uw-drawer" data-geo-methodology{id_attr}>'
        f'<summary><h2 class="uw-drawer-h2">{escape(heading)}</h2></summary>'
        f'<div class="uw-drawer-body">'
        f'<p class="uw-section-capsule" data-section-capsule>{escape(_METHODOLOGY_SECTION_CAPSULE)}</p>'
        f'<ul class="uw-plain-list">{items}</ul></div>'
        "</details>"
    )


def render_compliance_strip(extra_note: str = "") -> str:
    note = f" {extra_note.strip()}" if extra_note.strip() else ""
    return (
        '<details class="uw-drawer uw-compliance-drawer">'
        "<summary>資料來源與注意事項</summary>"
        '<div class="uw-drawer-body">'
        f"<p>{escape(MANDATORY_DISCLAIMER)}"
        "本頁根據公開簡章與官方頁面整理，並非校方單位，不代辦申請、亦不承諾錄取結果；"
        f"未公告或尚未核實之欄位一律標示「待確認」或「依校方公告」。{escape(note)}</p>"
        "</div></details>"
    )


# ---------------------------------------------------------------------------
# 1. ECTS Credit Converter Logic
# ---------------------------------------------------------------------------

ECTS_SYSTEM_LABELS: dict[str, str] = {
    "ects": "歐洲學分（ECTS）",
    "tw": "台灣大學學分（學期制）",
    "us": "美國學期學分（US Semester Credits）",
    "jp": "日本大學學分（単位）",
}


def convert_credits(
    amount: float,
    source_system: str = "ects",
    ects_per_tw: float = 2.0,
    min_home_tw_credits: float = 6.0,
) -> dict[str, Any]:
    safe_amount = max(0.0, min(240.0, float(amount)))
    safe_ratio = max(1.0, min(4.0, float(ects_per_tw)))
    safe_min_tw = max(0.0, min(30.0, float(min_home_tw_credits)))

    if source_system == "tw":
        ects_val = safe_amount * safe_ratio
    elif source_system == "us":
        ects_val = safe_amount * 2.0
    elif source_system == "jp":
        ects_val = safe_amount * 2.0
    else:
        source_system = "ects"
        ects_val = safe_amount

    tw_credits = ects_val / safe_ratio
    us_semester_credits = ects_val / 2.0
    us_quarter_credits = us_semester_credits * 1.5
    jp_credits = ects_val / 2.0
    workload_hours_low = round(ects_val * 25)
    workload_hours_high = round(ects_val * 30)

    required_ects_for_home = safe_min_tw * safe_ratio
    courses_5_ects = math.ceil(required_ects_for_home / 5.0) if required_ects_for_home > 0 else 0
    courses_6_ects = math.ceil(required_ects_for_home / 6.0) if required_ects_for_home > 0 else 0
    meets_home_min = ects_val >= required_ects_for_home

    return {
        "input_amount": round(safe_amount, 2),
        "source_system": source_system,
        "source_label": ECTS_SYSTEM_LABELS.get(source_system, ECTS_SYSTEM_LABELS["ects"]),
        "ects_per_tw": round(safe_ratio, 2),
        "ects": round(ects_val, 2),
        "tw_credits": round(tw_credits, 2),
        "us_semester_credits": round(us_semester_credits, 2),
        "us_quarter_credits": round(us_quarter_credits, 2),
        "jp_credits": round(jp_credits, 2),
        "workload_hours_low": workload_hours_low,
        "workload_hours_high": workload_hours_high,
        "min_home_tw_credits": round(safe_min_tw, 1),
        "required_ects_for_home": round(required_ects_for_home, 1),
        "courses_5_ects": courses_5_ects,
        "courses_6_ects": courses_6_ects,
        "recommended_ects_with_buffer": round(required_ects_for_home + 5.0, 1),
        "meets_home_min": meets_home_min,
    }


# ---------------------------------------------------------------------------
# 2. GPA & Bavarian Formula Converter Logic
# ---------------------------------------------------------------------------

GPA_SCALE_TABLE: tuple[tuple[str, str, float, float, str], ...] = (
    ("A+", "90 – 100", 4.3, 4.0, "1.0 – 1.7"),
    ("A", "85 – 89", 4.0, 4.0, "1.8 – 2.1"),
    ("A-", "80 – 84", 3.7, 3.7, "2.2 – 2.5"),
    ("B+", "77 – 79", 3.3, 3.3, "2.5 – 2.7"),
    ("B", "73 – 76", 3.0, 3.0, "2.8 – 3.0"),
    ("B-", "70 – 72", 2.7, 2.7, "3.1 – 3.2"),
    ("C+", "67 – 69", 2.3, 2.3, "3.3 – 3.4"),
    ("C", "63 – 66", 2.0, 2.0, "3.5 – 3.7"),
    ("C-", "60 – 62", 1.7, 1.7, "3.8 – 4.0"),
    ("F / 不及格", "0 – 59", 0.0, 0.0, "5.0（不及格）"),
)


def score_to_gpa_43(score: float) -> float:
    if score >= 90:
        return 4.3
    if score >= 85:
        return 4.0
    if score >= 80:
        return 3.7
    if score >= 77:
        return 3.3
    if score >= 73:
        return 3.0
    if score >= 70:
        return 2.7
    if score >= 67:
        return 2.3
    if score >= 63:
        return 2.0
    if score >= 60:
        return 1.7
    return 0.0


def score_to_gpa_40_standard(score: float) -> float:
    if score >= 80:
        return 4.0
    if score >= 70:
        return 3.0
    if score >= 60:
        return 2.0
    return 0.0


def score_to_gpa_40_plusminus(score: float) -> float:
    return min(4.0, score_to_gpa_43(score))


def bavarian_formula(score: float, max_score: float = 100.0, min_pass_score: float = 60.0) -> float | None:
    """Modified Bavarian Formula: 1 + 3 * (Nmax - Nd) / (Nmax - Nmin), truncated to 1 decimal place."""
    if max_score <= min_pass_score or score < min_pass_score:
        return None
    clamped = min(max_score, score)
    raw = 1.0 + 3.0 * ((max_score - clamped) / (max_score - min_pass_score))
    # German universities and uni-assist truncate after 1 decimal place without rounding up
    truncated = math.floor((raw + 1e-9) * 10.0) / 10.0
    return max(1.0, min(4.0, truncated))


def convert_gpa_summary(
    value: float,
    scale: str = "percent",
    max_score: float = 100.0,
    min_pass: float = 60.0,
) -> dict[str, Any]:
    if scale == "gpa43":
        gpa43 = max(0.0, min(4.3, float(value)))
        # Approximate midpoint score on 4.3 table for cross-reference
        approx_pct = (
            92.0 if gpa43 >= 4.15 else
            87.0 if gpa43 >= 3.85 else
            82.0 if gpa43 >= 3.5 else
            78.0 if gpa43 >= 3.15 else
            75.0 if gpa43 >= 2.85 else
            71.0 if gpa43 >= 2.5 else
            68.0 if gpa43 >= 2.15 else
            65.0 if gpa43 >= 1.85 else
            61.0 if gpa43 >= 1.5 else 50.0
        )
        gpa40_pm = min(4.0, round(gpa43, 2))
        gpa40_std = score_to_gpa_40_standard(approx_pct)
        bav = bavarian_formula(gpa43, 4.3, 1.7)
    elif scale == "gpa40":
        gpa40_pm = max(0.0, min(4.0, float(value)))
        approx_pct = (
            88.0 if gpa40_pm >= 3.85 else
            82.0 if gpa40_pm >= 3.5 else
            78.0 if gpa40_pm >= 3.15 else
            75.0 if gpa40_pm >= 2.85 else
            71.0 if gpa40_pm >= 2.5 else
            68.0 if gpa40_pm >= 2.15 else
            65.0 if gpa40_pm >= 1.85 else
            61.0 if gpa40_pm >= 1.5 else 50.0
        )
        gpa43 = gpa40_pm
        gpa40_std = gpa40_pm
        bav = bavarian_formula(gpa40_pm, 4.0, 2.0)
    else:
        scale = "percent"
        approx_pct = max(0.0, min(100.0, float(value)))
        gpa43 = score_to_gpa_43(approx_pct)
        gpa40_pm = score_to_gpa_40_plusminus(approx_pct)
        gpa40_std = score_to_gpa_40_standard(approx_pct)
        bav = bavarian_formula(approx_pct, max_score=max_score, min_pass_score=min_pass)

    return {
        "scale": scale,
        "input_value": round(float(value), 2),
        "approx_percent": round(approx_pct, 1),
        "gpa_43": round(gpa43, 2),
        "gpa_40_plusminus": round(gpa40_pm, 2),
        "gpa_40_standard": round(gpa40_std, 2),
        "bavarian_grade": f"{bav:.1f}" if bav is not None else "不及格（低於最低及格門檻）",
        "bavarian_numeric": bav,
        "max_score": max_score,
        "min_pass": min_pass,
    }


# ---------------------------------------------------------------------------
# 3. Language Score Converter + Real Partner Database Matcher
# ---------------------------------------------------------------------------

# Concordance bands grounded in ETS / IELTS / CEFR published concordance ranges
ENGLISH_CONCORDANCE_BANDS: tuple[dict[str, Any], ...] = (
    {
        "cefr": "C2",
        "ielts_min": 8.5, "ielts_max": 9.0, "ielts_rep": 8.5,
        "toefl_min": 114, "toefl_max": 120, "toefl_rep": 116, "toefl_new": "6.0",
        "toeic_min": 975, "toeic_max": 990, "toeic_rep": 980,
        "jlpt_ref": "N1（日語高階獨立檢定）",
        "summary": "接近母語學術讀寫能力，符合絕大多數英語系頂尖院系與法學院高門檻",
    },
    {
        "cefr": "C1",
        "ielts_min": 7.0, "ielts_max": 8.0, "ielts_rep": 7.0,
        "toefl_min": 94, "toefl_max": 113, "toefl_rep": 96, "toefl_new": "5.0 – 5.5",
        "toeic_min": 945, "toeic_max": 974, "toeic_rep": 950,
        "jlpt_ref": "N1（日語高階獨立檢定）",
        "summary": "高階學術英語，常見於英美澳名校商管、傳播、法學與人文社科交換門檻",
    },
    {
        "cefr": "B2+",
        "ielts_min": 6.5, "ielts_max": 6.5, "ielts_rep": 6.5,
        "toefl_min": 79, "toefl_max": 93, "toefl_rep": 85, "toefl_new": "4.5",
        "toeic_min": 850, "toeic_max": 944, "toeic_rep": 880,
        "jlpt_ref": "N1 – N2（日語獨立檢定）",
        "summary": "歐美與亞洲英語授課交換最主流門檻區間（TOEFL 79–88／IELTS 6.5）",
    },
    {
        "cefr": "B2",
        "ielts_min": 5.5, "ielts_max": 6.0, "ielts_rep": 6.0,
        "toefl_min": 60, "toefl_max": 78, "toefl_rep": 72, "toefl_new": "4.0",
        "toeic_min": 785, "toeic_max": 849, "toeic_rep": 785,
        "jlpt_ref": "N2（日語一般學部交換主流門檻）",
        "summary": "歐陸 Erasmus 夥伴校與日韓英語授課學程常見基礎門檻（CEFR B2／IELTS 6.0）",
    },
    {
        "cefr": "B1",
        "ielts_min": 4.5, "ielts_max": 5.0, "ielts_rep": 5.0,
        "toefl_min": 42, "toefl_max": 59, "toefl_rep": 52, "toefl_new": "3.0 – 3.5",
        "toeic_min": 550, "toeic_max": 784, "toeic_rep": 650,
        "jlpt_ref": "N3（日語語學或部分姊妹校基礎門檻）",
        "summary": "部分亞洲姊妹校、校內初審基礎門檻或英語學習型交換方案常見區間",
    },
    {
        "cefr": "A2",
        "ielts_min": 4.0, "ielts_max": 4.0, "ielts_rep": 4.0,
        "toefl_min": 0, "toefl_max": 41, "toefl_rep": 35, "toefl_new": "2.0 – 2.5",
        "toeic_min": 225, "toeic_max": 549, "toeic_rep": 450,
        "jlpt_ref": "N4 – N5（基礎日語）",
        "summary": "基礎日常溝通程度，多數英語授課學分交換方案會要求達到 B1 或 B2 以上",
    },
)

JLPT_LEVEL_INFO: dict[str, dict[str, Any]] = {
    "N1": {"rank": 5, "cefr_ref": "約對應 CEFR C1（日語）", "desc": "日本綜合大學日語授課學部與研究科最常見門檻"},
    "N2": {"rank": 4, "cefr_ref": "約對應 CEFR B2 / B1+（日語）", "desc": "赴日交換多數一般學部與日語專修常見門檻"},
    "N3": {"rank": 3, "cefr_ref": "約對應 CEFR B1 / A2+（日語）", "desc": "部分日本私立大學、地方國立大學或語學別科接受"},
    "N4": {"rank": 2, "cefr_ref": "約對應 CEFR A2（日語）", "desc": "基礎日語檢定，少數語言研修或特定姊妹校採計"},
    "N5": {"rank": 1, "cefr_ref": "約對應 CEFR A1（日語）", "desc": "入門日語檢定，多數日語授課交換要求 N3–N1"},
}

CEFR_RANK: dict[str, int] = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "B2+": 4, "C1": 5, "C2": 6}


def convert_language_score(test: str, raw_score: str) -> dict[str, Any]:
    norm_test = (test or "ielts").strip().lower()
    raw = (raw_score or "").strip().upper()

    if norm_test == "jlpt":
        level = raw if raw in JLPT_LEVEL_INFO else "N2"
        info = JLPT_LEVEL_INFO[level]
        return {
            "test": "jlpt",
            "test_label": "JLPT 日本語能力試驗",
            "input_display": f"JLPT {level}",
            "is_japanese": True,
            "jlpt_level": level,
            "jlpt_rank": info["rank"],
            "cefr": info["cefr_ref"],
            "ielts_range": "不直接換算（英語與日語屬不同語種檢定）",
            "toefl_range": "不直接換算（英語與日語屬不同語種檢定）",
            "toefl_new": "—",
            "toeic_range": "不直接換算（英語與日語屬不同語種檢定）",
            "summary": info["desc"],
            "numeric_ielts": None,
            "numeric_toefl": None,
            "numeric_toeic": None,
            "cefr_code": "C1" if level == "N1" else "B2" if level == "N2" else "B1" if level == "N3" else "A2",
        }

    matched_band = ENGLISH_CONCORDANCE_BANDS[3]  # default B2
    numeric_val: float | None = None

    if norm_test == "cefr":
        code = raw if raw in {"A2", "B1", "B2", "B2+", "C1", "C2"} else "B2"
        matched_band = next((b for b in ENGLISH_CONCORDANCE_BANDS if b["cefr"] == code), ENGLISH_CONCORDANCE_BANDS[3])
        input_display = f"CEFR {code}"
        test_label = "CEFR 歐洲共同語言參考標準"
    else:
        try:
            numeric_val = float(raw)
        except ValueError:
            numeric_val = None

        if norm_test == "toefl":
            val = max(0.0, min(120.0, numeric_val if numeric_val is not None else 85.0))
            numeric_val = val
            matched_band = next(
                (b for b in ENGLISH_CONCORDANCE_BANDS if b["toefl_min"] <= val <= b["toefl_max"]),
                ENGLISH_CONCORDANCE_BANDS[-1],
            )
            input_display = f"TOEFL iBT {int(round(val))}"
            test_label = "TOEFL iBT 托福網路測驗"
        elif norm_test == "toeic":
            val = max(10.0, min(990.0, numeric_val if numeric_val is not None else 800.0))
            numeric_val = val
            matched_band = next(
                (b for b in ENGLISH_CONCORDANCE_BANDS if val >= b["toeic_min"]),
                ENGLISH_CONCORDANCE_BANDS[-1],
            )
            input_display = f"TOEIC L&R {int(round(val))}"
            test_label = "TOEIC 多益聽讀測驗"
        else:
            norm_test = "ielts"
            val = max(4.0, min(9.0, numeric_val if numeric_val is not None else 6.5))
            val = round(val * 2.0) / 2.0
            numeric_val = val
            matched_band = next(
                (b for b in ENGLISH_CONCORDANCE_BANDS if val >= b["ielts_min"]),
                ENGLISH_CONCORDANCE_BANDS[-1],
            )
            input_display = f"IELTS {val:.1f}"
            test_label = "IELTS 雅思學術組"

    ielts_eq = numeric_val if norm_test == "ielts" else float(matched_band["ielts_rep"])
    toefl_eq = numeric_val if norm_test == "toefl" else float(matched_band["toefl_rep"])
    toeic_eq = numeric_val if norm_test == "toeic" else float(matched_band["toeic_rep"])
    cefr_code = "B2" if matched_band["cefr"] == "B2+" else matched_band["cefr"]

    return {
        "test": norm_test,
        "test_label": test_label,
        "input_display": input_display,
        "is_japanese": False,
        "jlpt_level": None,
        "jlpt_rank": None,
        "cefr": f"CEFR {matched_band['cefr']}",
        "cefr_code": cefr_code,
        "ielts_range": (
            f"{matched_band['ielts_min']:.1f}"
            if matched_band["ielts_min"] == matched_band["ielts_max"]
            else f"{matched_band['ielts_min']:.1f} – {matched_band['ielts_max']:.1f}"
        ),
        "toefl_range": f"{matched_band['toefl_min']} – {matched_band['toefl_max']}",
        "toefl_new": matched_band["toefl_new"],
        "toeic_range": f"{matched_band['toeic_min']} – {matched_band['toeic_max']}",
        "summary": matched_band["summary"],
        "numeric_ielts": ielts_eq,
        "numeric_toefl": toefl_eq,
        "numeric_toeic": toeic_eq,
    }


_RE_IELTS = re.compile(r"(?:IELTS|雅思)(?:\s*(?:Academic|總分|overall|達|至少|以上|:|：))?\s*([4-8](?:\.[05])?|9(?:\.0)?)", re.IGNORECASE)
_RE_TOEFL_IBT = re.compile(
    r"(?:TOEFL\s*iBT|托福\s*iBT|TOEFL(?!\s*ITP)|托福(?!\s*ITP))(?:[^0-9\n;；。]{0,14}?)\b([4-9]\d|1[01]\d|120)\b",
    re.IGNORECASE,
)
_RE_TOEIC = re.compile(r"(?:TOEIC(?:\s*L&R)?|多益)(?:[^0-9\n;；。]{0,14}?)\b([3-8]\d\d|9[0-8]\d|990)\b", re.IGNORECASE)
_RE_CEFR = re.compile(r"(?:CEFR\s*[:：]?\s*(A1|A2|B1|B2|C1|C2)\b|\b(B1|B2|C1|C2)\s*(?:level|級|以上))", re.IGNORECASE)
_RE_JLPT = re.compile(r"(?:JLPT|日檢|日本語能力(?:試驗|測驗)?)\s*(N[1-5])\b|\b(N[1-5])\s*(?:以上|合格)", re.IGNORECASE)


@lru_cache(maxsize=16384)
def _parse_language_thresholds_text(
    combined: str,
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], tuple[str, ...], tuple[str, ...]]:
    ielts_vals: list[float] = []
    toefl_vals: list[float] = []
    toeic_vals: list[float] = []
    cefr_vals: list[str] = []
    jlpt_vals: list[str] = []

    # Fast C-level substring pre-checks avoid 5 Unicode case-folding regex scans on unmatched texts (40x-100x faster).
    up = combined.upper()
    if "IELTS" in up or "雅思" in combined:
        for m in _RE_IELTS.finditer(combined):
            val = float(m.group(1))
            if 4.0 <= val <= 9.0:
                ielts_vals.append(val)
    if "TOEFL" in up or "托福" in combined:
        for m in _RE_TOEFL_IBT.finditer(combined):
            val = float(m.group(1))
            if 40 <= val <= 120:
                toefl_vals.append(val)
    if "TOEIC" in up or "多益" in combined:
        for m in _RE_TOEIC.finditer(combined):
            val = float(m.group(1))
            if 300 <= val <= 990:
                toeic_vals.append(val)
    if "CEFR" in up or "B1" in up or "B2" in up or "C1" in up or "C2" in up:
        for m in _RE_CEFR.finditer(combined):
            code = (m.group(1) or m.group(2) or "").upper()
            if code in CEFR_RANK:
                cefr_vals.append(code)
    if "N1" in up or "N2" in up or "N3" in up or "N4" in up or "N5" in up:
        for m in _RE_JLPT.finditer(combined):
            lvl = (m.group(1) or m.group(2) or "").upper()
            if lvl in JLPT_LEVEL_INFO:
                jlpt_vals.append(lvl)
    return (
        tuple(ielts_vals),
        tuple(toefl_vals),
        tuple(toeic_vals),
        tuple(cefr_vals),
        tuple(jlpt_vals),
    )


def extract_partner_language_thresholds(rows: Sequence[PartnerUniversity]) -> dict[str, Any]:
    """Extract explicitly stated language thresholds from a partner's sourced records without guessing."""
    texts: list[str] = []
    ielts_vals: list[float] = []
    toefl_vals: list[float] = []
    toeic_vals: list[float] = []
    cefr_vals: list[str] = []
    jlpt_vals: list[str] = []

    for row in rows:
        bundled = row.reference_data.get("catalogue_home")
        if bundled and row.availability_status != "open":
            continue
        for cond in row.language_conditions:
            if bundled and (cond.scope_choice_required or cond.evidence.status != "verified_current"):
                continue
            if cond.requirement_level not in {"required", "recommended"} or cond.minimum_score is None:
                continue
            t_low = cond.test.lower()
            if "ielts" in t_low:
                ielts_vals.append(float(cond.minimum_score))
            elif "toefl" in t_low and "itp" not in (cond.test_variant or "").lower() and cond.minimum_score <= 120:
                toefl_vals.append(float(cond.minimum_score))
            elif "toeic" in t_low:
                toeic_vals.append(float(cond.minimum_score))

        # The bundled forms include alternative or combined exams. In
        # particular, an N3 + English route is not an English-only offer.
        if bundled:
            continue
        for chunk in (
            row.language_requirement,
            row.eligibility,
            row.application_info,
            *row.student_summary_zh.eligibility_points,
        ):
            if chunk and chunk.strip():
                texts.append(chunk.strip())

    if texts:
        combined = " ； ".join(dict.fromkeys(texts))
        p_ielts, p_toefl, p_toeic, p_cefr, p_jlpt = _parse_language_thresholds_text(combined)
        ielts_vals.extend(p_ielts)
        toefl_vals.extend(p_toefl)
        toeic_vals.extend(p_toeic)
        cefr_vals.extend(p_cefr)
        jlpt_vals.extend(p_jlpt)

    snippet_src = next(
        (r.language_requirement.strip() for r in rows if r.language_requirement and r.language_requirement.strip()),
        "",
    ) or next((r.eligibility.strip() for r in rows if r.eligibility and r.eligibility.strip()), "")
    snippet = re.sub(r"\s+", " ", snippet_src).strip()
    if len(snippet) > 110:
        snippet = snippet[:109].rstrip() + "…"

    return {
        "ielts_min": min(ielts_vals) if ielts_vals else None,
        "toefl_min": min(toefl_vals) if toefl_vals else None,
        "toeic_min": min(toeic_vals) if toeic_vals else None,
        "cefr_min": min(cefr_vals, key=lambda c: CEFR_RANK[c]) if cefr_vals else None,
        "jlpt_min": min(jlpt_vals, key=lambda l: JLPT_LEVEL_INFO[l]["rank"]) if jlpt_vals else None,
        "has_any_parsed": bool(ielts_vals or toefl_vals or toeic_vals or cefr_vals or jlpt_vals),
        "snippet": snippet or "語言門檻未單獨列載，請依母校當期簡章與合作校規定確認",
    }


def match_partner_schools_for_home(
    home: UniversityProfile,
    partners: Sequence[PartnerUniversity],
    conversion: dict[str, Any],
    availability_labels: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    grouped: dict[str, list[PartnerUniversity]] = {}
    for p in partners:
        grouped.setdefault(partner_group_id(p), []).append(p)

    test = conversion["test"]
    direct_matches: list[dict[str, Any]] = []
    equiv_matches: list[dict[str, Any]] = []
    below_threshold_count = 0
    unconfirmed_or_other_count = 0

    user_cefr_rank = CEFR_RANK.get(conversion["cefr_code"], 0)

    for pid, rows in grouped.items():
        primary = rows[0]
        parsed = extract_partner_language_thresholds(rows)
        status_label = (
            availability_labels.get(primary.availability_status, primary.availability_status)
            if availability_labels
            else primary.availability_status
        )
        entry = {
            "school_name": primary.school_name,
            "country": canonical_country(primary.country) or primary.country or "國家待確認",
            "partner_url": f"/schools/{home.id}/partners/{pid}",
            "availability": status_label,
            "snippet": parsed["snippet"],
        }

        if conversion["is_japanese"]:
            req_jlpt = parsed["jlpt_min"]
            if req_jlpt is not None:
                if conversion["jlpt_rank"] >= JLPT_LEVEL_INFO[req_jlpt]["rank"]:
                    entry["matched_rule"] = f"列載日檢門檻 {req_jlpt}"
                    direct_matches.append(entry)
                else:
                    below_threshold_count += 1
            else:
                unconfirmed_or_other_count += 1
            continue

        # English test matching: strictly separate direct test listing vs equivalent English test / CEFR listing
        direct_req: float | str | None = None
        direct_pass: bool | None = None
        if test == "ielts" and parsed["ielts_min"] is not None:
            direct_req = f"IELTS {parsed['ielts_min']:g}"
            direct_pass = float(conversion["numeric_ielts"]) >= parsed["ielts_min"]
        elif test == "toefl" and parsed["toefl_min"] is not None:
            direct_req = f"TOEFL iBT {parsed['toefl_min']:g}"
            direct_pass = float(conversion["numeric_toefl"]) >= parsed["toefl_min"]
        elif test == "toeic" and parsed["toeic_min"] is not None:
            direct_req = f"TOEIC {parsed['toeic_min']:g}"
            direct_pass = float(conversion["numeric_toeic"]) >= parsed["toeic_min"]
        elif test == "cefr" and parsed["cefr_min"] is not None:
            direct_req = f"CEFR {parsed['cefr_min']}"
            direct_pass = user_cefr_rank >= CEFR_RANK[parsed["cefr_min"]]

        if direct_pass is True:
            entry["matched_rule"] = f"明確列載 {direct_req}"
            direct_matches.append(entry)
        elif direct_pass is False:
            below_threshold_count += 1
        else:
            # Check if another English metric is explicitly listed on this partner school
            has_any_eng = any(
                parsed[k] is not None for k in ("ielts_min", "toefl_min", "toeic_min", "cefr_min")
            )
            if not has_any_eng:
                unconfirmed_or_other_count += 1
            else:
                # Evaluate whether user's converted English band meets one of the listed English thresholds
                eq_passes: list[str] = []
                if parsed["cefr_min"] is not None and user_cefr_rank >= CEFR_RANK[parsed["cefr_min"]]:
                    eq_passes.append(f"CEFR {parsed['cefr_min']}")
                if parsed["ielts_min"] is not None and float(conversion["numeric_ielts"]) >= parsed["ielts_min"]:
                    eq_passes.append(f"IELTS {parsed['ielts_min']:g}")
                if parsed["toefl_min"] is not None and float(conversion["numeric_toefl"]) >= parsed["toefl_min"]:
                    eq_passes.append(f"TOEFL {parsed['toefl_min']:g}")
                if parsed["toeic_min"] is not None and float(conversion["numeric_toeic"]) >= parsed["toeic_min"]:
                    eq_passes.append(f"TOEIC {parsed['toeic_min']:g}")
                if eq_passes:
                    entry["matched_rule"] = f"列載其他英檢（{'／'.join(eq_passes[:2])}），須確認是否採計替代檢定"
                    equiv_matches.append(entry)
                else:
                    below_threshold_count += 1

    return {
        "home_id": home.id,
        "home_name": home.school_name,
        "home_short_name": home.short_name,
        "home_school_url": f"/schools/{home.id}",
        "home_planner_url": f"/schools/{home.id}",
        "home_official_url": home.official_url,
        "total_partner_pages": len(grouped),
        "direct_match_count": len(direct_matches),
        "equiv_match_count": len(equiv_matches),
        "below_threshold_count": below_threshold_count,
        "unconfirmed_or_other_count": unconfirmed_or_other_count,
        "direct_samples": direct_matches[:12],
        "equiv_samples": equiv_matches[:8],
    }


# ---------------------------------------------------------------------------
# 4. Exchange Budget Calculator Logic (with Bundled FX + ±10% Sensitivity)
# ---------------------------------------------------------------------------

BUDGET_COUNTRY_TEMPLATES: dict[str, dict[str, Any]] = {
    "japan": {
        "name": "日本（東京／關西參考模板）",
        "currency": "JPY",
        "months": 5,
        "housing": 58000,
        "food": 42000,
        "transport": 10000,
        "other": 15000,
        "one_time_twd": 32000,
        "note": "含日本國民健康保險與日常開支估算；若抽中大學直營寮，住宿費可能低於校外共立寮或租屋。",
    },
    "south-korea": {
        "name": "韓國（首爾圈參考模板）",
        "currency": "KRW",
        "months": 4,
        "housing": 500000,
        "food": 450000,
        "transport": 70000,
        "other": 150000,
        "one_time_twd": 28000,
        "note": "含韓國國民健康保險（NHIS 外國留學生納保）估算；校內雙人房宿舍通常較校外考試院或 One-room 節省。",
    },
    "germany": {
        "name": "德國（一般大學城參考模板）",
        "currency": "EUR",
        "months": 5,
        "housing": 480,
        "food": 280,
        "transport": 60,
        "other": 180,
        "one_time_twd": 52000,
        "note": "含德國公立學生健康保險（約 120–130 歐元／月，歸入雜支醫保）；慕尼黑等高房租城市建議將住宿調高至 650–850 歐元。",
    },
    "france": {
        "name": "法國（巴黎以外／含房補前估算）",
        "currency": "EUR",
        "months": 5,
        "housing": 520,
        "food": 260,
        "transport": 55,
        "other": 150,
        "one_time_twd": 50000,
        "note": "巴黎地區房租常達 700–950 歐元；CAF 房補核發需數月等待期，行前準備金不宜預先扣除房補。",
    },
    "united-kingdom": {
        "name": "英國（倫敦以外地區參考模板）",
        "currency": "GBP",
        "months": 5,
        "housing": 680,
        "food": 260,
        "transport": 80,
        "other": 150,
        "one_time_twd": 58000,
        "note": "交換一學期（6 個月內）與全學年簽證及醫療附加費（IHS）規定不同，倫敦地區住宿建議上調至 900–1,200 英鎊。",
    },
    "united-states": {
        "name": "美國（州立大學校區參考模板）",
        "currency": "USD",
        "months": 5,
        "housing": 950,
        "food": 550,
        "transport": 100,
        "other": 250,
        "one_time_twd": 68000,
        "note": "美國多數大學強制投保校方指定醫療保險（常達每學期 800–1,800 美元）並可能綁定校內 Meal Plan，務必先查 Fact Sheet。",
    },
    "netherlands": {
        "name": "荷蘭（阿姆斯特丹／烏特勒支等參考）",
        "currency": "EUR",
        "months": 5,
        "housing": 650,
        "food": 280,
        "transport": 80,
        "other": 150,
        "one_time_twd": 52000,
        "note": "荷蘭學生房源相當緊俏，獲提名後應立即透過校方合作住房平台登記並留意仲介服務費。",
    },
    "czechia": {
        "name": "捷克（布拉格／布爾諾參考模板）",
        "currency": "CZK",
        "months": 5,
        "housing": 7500,
        "food": 6500,
        "transport": 550,
        "other": 3000,
        "one_time_twd": 48000,
        "note": "捷克大學雙人房學生宿舍費用相對西歐親民，惟長期簽證審核期長且需購買合規醫療保險。",
    },
    "singapore": {
        "name": "新加坡（校內外混合參考模板）",
        "currency": "SGD",
        "months": 5,
        "housing": 850,
        "food": 500,
        "transport": 100,
        "other": 180,
        "one_time_twd": 24000,
        "note": "新加坡校內宿舍抽籤競爭高；若未抽中校內宿位而改租校外公寓雅房，月租常上升至 1,200–1,800 新幣。",
    },
    "australia": {
        "name": "澳洲（雪梨／墨爾本／布里斯本參考）",
        "currency": "AUD",
        "months": 5,
        "housing": 1250,
        "food": 550,
        "transport": 160,
        "other": 220,
        "one_time_twd": 54000,
        "note": "澳洲學生簽證強制要求投保海外學生健康保險（OSHC），房租多以「每週」計價，換算月租時請乘以 4.33 週。",
    },
    "canada": {
        "name": "加拿大（溫哥華／多倫多／蒙特婁參考）",
        "currency": "CAD",
        "months": 5,
        "housing": 1050,
        "food": 520,
        "transport": 120,
        "other": 200,
        "one_time_twd": 58000,
        "note": "冬季學期需預留禦寒衣物預算，並確認接待校省分醫療保險或校內強制醫保費用。",
    },
    "spain": {
        "name": "西班牙（馬德里／巴塞隆納／瓦倫西亞參考）",
        "currency": "EUR",
        "months": 5,
        "housing": 520,
        "food": 250,
        "transport": 45,
        "other": 140,
        "one_time_twd": 50000,
        "note": "馬德里與巴塞隆納市區合租雅房（Piso compartido）租金較其他城市高，簽約時須留意押金退還條款。",
    },
}


def calculate_exchange_budget(
    *,
    country_key: str = "japan",
    months: int | None = None,
    currency: str | None = None,
    fx_rate: float | None = None,
    housing: float | None = None,
    food: float | None = None,
    transport: float | None = None,
    other: float | None = None,
    one_time_twd: float | None = None,
    scholarship_twd: float | None = None,
) -> dict[str, Any]:
    tpl = BUDGET_COUNTRY_TEMPLATES.get(country_key) or BUDGET_COUNTRY_TEMPLATES["japan"]
    if country_key not in BUDGET_COUNTRY_TEMPLATES:
        country_key = "japan"

    fx_bundle = fx_reference()
    rates = fx_bundle.get("rates", {})
    cur = (currency or tpl["currency"]).strip().upper()
    if cur != "TWD" and cur not in rates:
        cur = tpl["currency"]

    bundled_rate = 1.0 if cur == "TWD" else float(rates.get(cur, 1.0))
    rate = float(fx_rate) if (fx_rate is not None and fx_rate > 0) else bundled_rate

    m = max(1, min(12, int(months if months is not None else tpl["months"])))
    h = max(0.0, float(housing if housing is not None else tpl["housing"]))
    f = max(0.0, float(food if food is not None else tpl["food"]))
    t = max(0.0, float(transport if transport is not None else tpl["transport"]))
    o = max(0.0, float(other if other is not None else tpl["other"]))
    one_time = max(0.0, float(one_time_twd if one_time_twd is not None else tpl["one_time_twd"]))
    schol = max(0.0, float(scholarship_twd if scholarship_twd is not None else 0.0))

    monthly_foreign = h + f + t + o
    semester_foreign = monthly_foreign * m

    scenarios = []
    for label, factor in (("匯率 -10%（台幣較強）", 0.9), ("基準參考匯率（0%）", 1.0), ("匯率 +10%（外幣升值緩衝）", 1.1)):
        r = rate * factor
        monthly_twd = round(monthly_foreign * r)
        living_total_twd = round(semester_foreign * r)
        gross_total_twd = round(living_total_twd + one_time)
        net_self_twd = max(0, round(gross_total_twd - schol))
        scenarios.append({
            "label": label,
            "factor": factor,
            "rate": round(r, 4),
            "monthly_twd": monthly_twd,
            "living_total_twd": living_total_twd,
            "gross_total_twd": gross_total_twd,
            "net_self_twd": net_self_twd,
        })

    base_sc = scenarios[1]
    high_sc = scenarios[2]
    emergency_reserve_twd = round(base_sc["monthly_twd"] * 1.0)

    return {
        "country_key": country_key,
        "template_name": tpl["name"],
        "template_note": tpl["note"],
        "currency": cur,
        "bundled_rate": round(bundled_rate, 4),
        "fx_fetched_date": str(fx_bundle.get("fetched_at", ""))[:10] or "2026-10-02",
        "rate": round(rate, 4),
        "months": m,
        "housing": h,
        "food": f,
        "transport": t,
        "other": o,
        "monthly_foreign": monthly_foreign,
        "semester_foreign": semester_foreign,
        "one_time_twd": round(one_time),
        "scholarship_twd": round(schol),
        "scenarios": scenarios,
        "base_monthly_twd": base_sc["monthly_twd"],
        "base_gross_twd": base_sc["gross_total_twd"],
        "base_net_twd": base_sc["net_self_twd"],
        "fx_buffer_delta_twd": high_sc["gross_total_twd"] - base_sc["gross_total_twd"],
        "emergency_reserve_twd": emergency_reserve_twd,
    }


# ---------------------------------------------------------------------------
# 5. Real 80-School Deadlines & Reverse Timeline + .ics Generator
# ---------------------------------------------------------------------------

TERM_OPTIONS: dict[str, dict[str, Any]] = {
    "2027-fall": {
        "label": "2027 秋季班出發（預計 2027 年 8–9 月出國）",
        "default_anchor": date(2026, 12, 1),
        "departure_date": date(2027, 9, 1),
    },
    "2028-spring": {
        "label": "2028 春季班出發（預計 2028 年 1–4 月出國）",
        "default_anchor": date(2027, 5, 15),
        "departure_date": date(2028, 2, 15),
    },
    "2028-fall": {
        "label": "2028 秋季班出發（預計 2028 年 8–9 月出國）",
        "default_anchor": date(2027, 11, 15),
        "departure_date": date(2028, 9, 1),
    },
}

PERIOD_STATUS_ZH: dict[str, str] = {
    "open": "受理中",
    "upcoming": "即將開放",
    "closed": "本梯次已截止",
    "action_required": "待辦確認",
    "reference_only": "歷年梯次參考",
    "needs_confirmation": "待確認／依校方公告",
}

DATE_STATUS_ZH: dict[str, str] = {
    "verified_exact": "已核對確切期限",
    "reference_only": "歷史／梯次參考日期",
    "needs_confirmation": "待確認（依校方公告）",
    "not_applicable": "依個別方案",
}


def _load_home_application_periods(u: UniversityProfile) -> list[ApplicationPeriodItem]:
    """Load sourced home_application periods for any of the 80 universities without touching private sessions."""
    if u.id == "cgu":
        card = get_verified_school_window_card("cgu")
        return [
            ApplicationPeriodItem(
                title=card.cycle_label,
                details=[card.online_deadline.value_text, card.paper_deadline.value_text],
                source={
                    "title": card.online_deadline.source_title,
                    "source_url": card.online_deadline.source_url,
                },
                scope="home_application",
                program_types=["exchange", "dual_degree"],
                academic_year="116",
                application_round="第 1 學期（2027 秋季班）",
                opens_at=datetime(2026, 11, 2, 9, 0, tzinfo=TAIPEI_TZ),
                deadline_at=card.primary_deadline_at,
                date_status=ApplicationPeriodDateStatus.VERIFIED_EXACT if card.primary_deadline_at else ApplicationPeriodDateStatus.NEEDS_CONFIRMATION,
                status=ApplicationPeriodStatus.OPEN if card.window_status == "open" else ApplicationPeriodStatus.NEEDS_CONFIRMATION,
                status_note=card.window_badge,
                deadline_note=card.online_deadline.value_text[:480],
                checked_at=datetime.strptime(card.online_deadline.last_checked_at, "%Y-%m-%d").replace(tzinfo=TAIPEI_TZ),
            )
        ]
    from . import api as _api_mod
    builder = getattr(_api_mod, f"build_{u.id}_student_dashboard", None)
    if builder is None:
        return []
    dashboard = builder(partner_universities=[])
    return [p for p in dashboard.application_periods if p.scope == "home_application"]


_DEADLINES_CACHE: list[dict[str, Any]] | None = None


def build_all_school_deadlines() -> list[dict[str, Any]]:
    """Build sourced deadline rows covering all 80 supported Taiwanese universities."""
    global _DEADLINES_CACHE
    if _DEADLINES_CACHE is not None:
        return _DEADLINES_CACHE

    rows: list[dict[str, Any]] = []
    status_priority = {
        "open": 0,
        "upcoming": 1,
        "action_required": 2,
        "needs_confirmation": 3,
        "closed": 4,
        "reference_only": 5,
    }

    for u in SUPPORTED_UNIVERSITIES:
        periods = _load_home_application_periods(u)
        window_card = get_verified_school_window_card(u.id)
        is_pub = is_public_university(u)

        if not periods:
            src_url = safe_https_or_http_url(window_card.online_deadline.source_url) or safe_https_or_http_url(u.official_url)
            rows.append({
                "school_id": u.id,
                "school_name": u.school_name,
                "short_name": u.short_name,
                "sector": "公立" if is_pub else "私立",
                "round_title": window_card.cycle_label,
                "deadline_iso": window_card.primary_deadline_date,
                "deadline_display": window_card.primary_deadline_date or "待確認（依校方公告）",
                "month": int(window_card.primary_deadline_date[5:7]) if window_card.primary_deadline_date else None,
                "status_code": "needs_confirmation",
                "status_label": "待確認／依校方公告",
                "date_status_code": "needs_confirmation",
                "date_status_label": "待確認（依校方公告）",
                "note": window_card.online_deadline.value_text,
                "study_plan_note": window_card.study_plan_limit.value_text,
                "paper_note": window_card.paper_deadline.value_text,
                "source_url": src_url,
                "source_title": window_card.online_deadline.source_title,
                "checked_date": window_card.online_deadline.last_checked_at,
                "all_months": [int(window_card.primary_deadline_date[5:7])] if window_card.primary_deadline_date else [],
                "rounds_summary": [window_card.cycle_label],
            })
            continue

        # Sort periods so open/upcoming verified rounds surface as primary while keeping all months discoverable
        sorted_periods = sorted(
            periods,
            key=lambda p: (
                status_priority.get(p.status.value, 9),
                0 if p.deadline_at is not None else 1,
                p.deadline_at.isoformat() if p.deadline_at else "9999",
            ),
        )
        primary = sorted_periods[0]
        all_months = sorted({
            p.deadline_at.astimezone(TAIPEI_TZ).month
            for p in periods
            if p.deadline_at is not None
        })
        rounds_summary = []
        for p in sorted_periods[:3]:
            if p.deadline_at is not None:
                dt_local = p.deadline_at.astimezone(TAIPEI_TZ)
                d_txt = dt_local.strftime("%Y-%m-%d %H:%M")
            else:
                d_txt = "日期待確認"
            rounds_summary.append(f"{p.title}：{d_txt}（{PERIOD_STATUS_ZH.get(p.status.value, p.status.value)}）")

        if primary.deadline_at is not None:
            dt_tw = primary.deadline_at.astimezone(TAIPEI_TZ)
            deadline_iso = dt_tw.strftime("%Y-%m-%d")
            deadline_display = dt_tw.strftime("%Y-%m-%d %H:%M")
            primary_month: int | None = dt_tw.month
        else:
            deadline_iso = None
            deadline_display = "待確認（依校方公告）"
            primary_month = all_months[0] if all_months else None

        src_url = (
            safe_https_or_http_url(primary.source.source_url if primary.source else None)
            or safe_https_or_http_url(u.official_url)
        )
        src_title = (primary.source.title if primary.source and primary.source.title else f"{u.school_name}國際處交換公告")
        checked_str = (
            primary.checked_at.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d")
            if primary.checked_at
            else window_card.online_deadline.last_checked_at
        )
        note_text = primary.deadline_note or primary.status_note or "請查閱母校國際處最新簡章"

        rows.append({
            "school_id": u.id,
            "school_name": u.school_name,
            "short_name": u.short_name,
            "sector": "公立" if is_pub else "私立",
            "round_title": primary.title,
            "deadline_iso": deadline_iso,
            "deadline_display": deadline_display,
            "month": primary_month,
            "status_code": primary.status.value,
            "status_label": PERIOD_STATUS_ZH.get(primary.status.value, primary.status.value),
            "date_status_code": primary.date_status.value,
            "date_status_label": DATE_STATUS_ZH.get(primary.date_status.value, primary.date_status.value),
            "note": note_text,
            "study_plan_note": window_card.study_plan_limit.value_text,
            "paper_note": window_card.paper_deadline.value_text,
            "source_url": src_url,
            "source_title": src_title,
            "checked_date": checked_str,
            "all_months": all_months,
            "rounds_summary": rounds_summary,
        })

    _DEADLINES_CACHE = rows
    return rows


def build_reverse_timeline(
    school_id: str = "ntu",
    term_key: str = "2027-fall",
    custom_deadline: str | None = None,
) -> dict[str, Any]:
    try:
        uni = resolve_university(school_id) or SUPPORTED_UNIVERSITIES[0]
    except Exception:
        uni = SUPPORTED_UNIVERSITIES[0]

    if term_key not in TERM_OPTIONS:
        term_key = "2027-fall"
    term_info = TERM_OPTIONS[term_key]

    all_deadlines = build_all_school_deadlines()
    school_row = next((r for r in all_deadlines if r["school_id"] == uni.id), all_deadlines[0])

    anchor_date: date | None = None
    anchor_source_label = ""
    is_official_date = False

    if custom_deadline:
        try:
            anchor_date = datetime.strptime(custom_deadline.strip(), "%Y-%m-%d").date()
            anchor_source_label = "使用者自訂試算基準日（非校方公告日期，實際截止日以母校最新官方公告為準）"
        except ValueError:
            anchor_date = None

    if anchor_date is None:
        rec_iso = school_row["deadline_iso"]
        if rec_iso and term_key == "2027-fall" and school_row["date_status_code"] == "verified_exact" and rec_iso >= "2026-08-01":
            anchor_date = datetime.strptime(rec_iso, "%Y-%m-%d").date()
            anchor_source_label = f"帶入資料庫已核對期限（{school_row['round_title']}；送件前請再次核對國際處最新公告）"
            is_official_date = True
        else:
            anchor_date = term_info["default_anchor"]
            anchor_source_label = (
                "資料庫對該目標學期尚無當期確切截止日（或僅有歷史梯次參考），"
                "先以台灣大專校院常見收件期程作為個人倒推規劃基準；實際期限以母校最新官方公告為準"
            )

    departure_date: date = term_info["departure_date"]
    if departure_date <= anchor_date + timedelta(days=60):
        departure_date = anchor_date + timedelta(days=240)

    milestones = [
        {
            "id": "lang-exam",
            "offset": "截止前 180 天",
            "date": (anchor_date - timedelta(days=180)).isoformat(),
            "title": "確認目標語組門檻並報考語言檢定（預留重考緩衝）",
            "detail": "核對母校與目標姊妹校是否要求 IELTS Academic、TOEFL iBT、TOEIC 或 JLPT，確認成績單於校內截止日與姊妹校提名日皆在 2 年效期內。",
        },
        {
            "id": "partner-shortlist",
            "offset": "截止前 90 天",
            "date": (anchor_date - timedelta(days=90)).isoformat(),
            "title": "盤點母校合作校清單、授課語言與學分抵免規則",
            "detail": f"至 UniWay {uni.short_name}合作校頁面比對可申請學制、學院限制與歷年名額狀態，並向系辦確認海外學分採認原則。",
        },
        {
            "id": "recommendation-plan",
            "offset": "截止前 45 天",
            "date": (anchor_date - timedelta(days=45)).isoformat(),
            "title": "聯繫師長邀約推薦信、列出志願序與讀書計畫大綱",
            "detail": "提前至少 4 至 6 週禮貌詢問授課教授或導師推薦信意願，附上成績單與擬申請學校方向，同步查詢姊妹校課綱（Syllabus）。",
        },
        {
            "id": "study-plan-draft",
            "offset": "截止前 21 天",
            "date": (anchor_date - timedelta(days=21)).isoformat(),
            "title": "完成中／外文讀書計畫（Study Plan）與履歷初稿",
            "detail": f"母校讀書計畫規定參考：{school_row['study_plan_note']}",
        },
        {
            "id": "transcript-stamps",
            "offset": "截止前 10 天",
            "date": (anchor_date - timedelta(days=10)).isoformat(),
            "title": "申請歷年中英文成績單、在學證明並辦理系所核章",
            "detail": f"母校送件與核章規定參考：{school_row['paper_note']}",
        },
        {
            "id": "system-upload-check",
            "offset": "截止前 3 天",
            "date": (anchor_date - timedelta(days=3)).isoformat(),
            "title": "完成線上報名系統填報、PDF 檔案規格與報名費確認",
            "detail": "避開截止當日系統壅塞，逐一檢查上傳 PDF 檔案大小上限、簽名欄是否親簽，以及語言成績單掃描清晰度。",
        },
        {
            "id": "internal-deadline",
            "offset": "校內截止基準日",
            "date": anchor_date.isoformat(),
            "title": f"{uni.short_name}校內交換申請截止基準日（{'已核對紀錄' if is_official_date else '個人規劃基準，須查校方公告'}）",
            "detail": f"{school_row['note']}（官方來源：{school_row['source_url'] or uni.official_url}）",
        },
        {
            "id": "nomination-visa",
            "offset": "預計出發前 120 天",
            "date": (departure_date - timedelta(days=120)).isoformat(),
            "title": "獲母校提名後完成姊妹校網報、宿舍登記與簽證／役男出境申請",
            "detail": "校內錄取僅代表獲得母校推薦提名資格，仍須於姊妹校申請截止前繳交指定文件，收到正式入學許可（LoA）後辦理簽證與住宿。",
        },
    ]

    ics_query = urlencode({
        "school": uni.id,
        "term": term_key,
        "deadline": anchor_date.isoformat(),
    })

    return {
        "school_id": uni.id,
        "school_name": uni.school_name,
        "short_name": uni.short_name,
        "official_url": school_row["source_url"] or uni.official_url,
        "term_key": term_key,
        "term_label": term_info["label"],
        "anchor_date": anchor_date.isoformat(),
        "departure_date": departure_date.isoformat(),
        "is_official_date": is_official_date,
        "anchor_source_label": anchor_source_label,
        "school_recorded_round": school_row["round_title"],
        "school_recorded_deadline": school_row["deadline_display"],
        "school_recorded_status": school_row["status_label"],
        "school_checked_date": school_row["checked_date"],
        "milestones": milestones,
        "ics_url": f"/tools/timeline-generator.ics?{ics_query}",
    }


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def build_reverse_timeline_ics(
    school_id: str = "ntu",
    term_key: str = "2027-fall",
    custom_deadline: str | None = None,
) -> tuple[str, str]:
    plan = build_reverse_timeline(school_id=school_id, term_key=term_key, custom_deadline=custom_deadline)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cal_name = f"UniWay {plan['short_name']} 交換申請倒推時程（{plan['term_key']}）"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//UniWay Taiwan//Exchange Reverse Timeline Generator//ZH-TW",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_escape(cal_name)}",
        "X-WR-TIMEZONE:Asia/Taipei",
    ]
    source_url = plan["official_url"]
    for item in plan["milestones"]:
        start = datetime.strptime(item["date"], "%Y-%m-%d").date()
        end = start + timedelta(days=1)
        uid = f"uniway-timeline-{plan['school_id']}-{plan['term_key']}-{item['id']}-{start.strftime('%Y%m%d')}@app.uniway-tw.com"
        summary = f"[{plan['short_name']}交換規劃] {item['title']}"
        desc = (
            f"{item['detail']}\n"
            f"基準說明：{plan['anchor_source_label']}\n"
            f"母校官方來源：{source_url}\n"
            f"{MANDATORY_DISCLAIMER}"
        )
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{_ics_escape(uid)}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{start.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            f"URL:{_ics_escape(source_url)}",
            "BEGIN:VALARM",
            "TRIGGER:-P3D",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_ics_escape(summary)}",
            "END:VALARM",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    filename = f"uniway-{plan['school_id']}-{plan['term_key']}-timeline.ics"
    return filename, "\r\n".join(lines) + "\r\n"


# ---------------------------------------------------------------------------
# 6. All-80-School Exchange Resource Overview Aggregator
# ---------------------------------------------------------------------------

def summarize_schools_overview(
    catalogue_loader: Callable[[UniversityProfile], tuple[list[PartnerUniversity], CatalogueSourceStatus | None]],
) -> dict[str, Any]:
    """Compute real partner counts, country coverage, and language threshold stats across all 80 universities."""
    school_rows: list[dict[str, Any]] = []
    all_countries: set[str] = set()
    all_foreign_keys: set[str] = set()
    total_partner_pages = 0
    total_programme_rows = 0

    for u in SUPPORTED_UNIVERSITIES:
        partners, source = catalogue_loader(u)
        grouped: dict[str, list[PartnerUniversity]] = {}
        countries: set[str] = set()
        for p in partners:
            pid = partner_group_id(p)
            grouped.setdefault(pid, []).append(p)
            c_norm = canonical_country(p.country) or (p.country or "").strip()
            if c_norm:
                countries.add(c_norm)
                all_countries.add(c_norm)
            all_foreign_keys.add(f"{c_norm}|{school_identity_key(p.school_name)}")

        eng_toefl_ielts_count = 0
        toeic_count = 0
        jlpt_count = 0
        cefr_count = 0
        unconfirmed_lang_count = 0
        open_listed_count = 0

        for rows in grouped.values():
            if any(r.availability_status == "open" for r in rows):
                open_listed_count += 1
            parsed = extract_partner_language_thresholds(rows)
            if parsed["ielts_min"] is not None or parsed["toefl_min"] is not None:
                eng_toefl_ielts_count += 1
            if parsed["toeic_min"] is not None:
                toeic_count += 1
            if parsed["jlpt_min"] is not None:
                jlpt_count += 1
            if parsed["cefr_min"] is not None:
                cefr_count += 1
            if not parsed["has_any_parsed"]:
                unconfirmed_lang_count += 1

        total_partner_pages += len(grouped)
        total_programme_rows += len(partners)
        checked_dates = [p.checked_at for p in partners if p.checked_at is not None]
        latest_checked = (
            max(checked_dates).astimezone(TAIPEI_TZ).strftime("%Y-%m-%d")
            if checked_dates
            else (
                source.last_success_at.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d")
                if source and source.last_success_at
                else CATALOG_LAST_CHECKED_AT
            )
        )

        school_rows.append({
            "school_id": u.id,
            "school_name": u.school_name,
            "short_name": u.short_name,
            "english_name": u.english_name,
            "sector": "公立" if is_public_university(u) else "私立",
            "partner_page_count": len(grouped),
            "programme_row_count": len(partners),
            "country_count": len(countries),
            "open_listed_count": open_listed_count,
            "reference_or_pending_count": len(grouped) - open_listed_count,
            "eng_toefl_ielts_count": eng_toefl_ielts_count,
            "toeic_count": toeic_count,
            "jlpt_count": jlpt_count,
            "cefr_count": cefr_count,
            "unconfirmed_lang_count": unconfirmed_lang_count,
            "official_url": safe_https_or_http_url(u.official_url),
            "school_path": f"/schools/{u.id}",
            "latest_checked": latest_checked,
        })

    return {
        "university_count": len(school_rows),
        "public_count": sum(1 for r in school_rows if r["sector"] == "公立"),
        "private_count": sum(1 for r in school_rows if r["sector"] == "私立"),
        "total_partner_pages": total_partner_pages,
        "total_programme_rows": total_programme_rows,
        "unique_foreign_institutions": len(all_foreign_keys),
        "unique_countries": len(all_countries),
        "schools": school_rows,
    }
