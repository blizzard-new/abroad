"""End-to-end verification that /data (8 public data pages) and /tools sync cleanly into briefing & check."""

from __future__ import annotations

import json

import pytest

from office import tools
from office.brand import BrandFacts, load_facts
from office.config import Settings
from office.data_facts import load_data_facts
from office.models import ThreadsDraft
from office.rules import check_threads


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("OFFICE_HOME", str(tmp_path / "var"))
    monkeypatch.setenv("OFFICE_RENDER_MEDIA", "0")
    monkeypatch.setenv("OFFICE_DRY_RUN", "1")
    monkeypatch.setenv("OFFICE_BRAINS", "offline")
    return tmp_path


def run(*argv):
    return tools.execute([str(a) for a in argv])


def write(path, data) -> str:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


# ---- 1. office tool briefing dynamically surfaces all 8 /data pages + /tools ----
def test_briefing_outputs_all_eight_data_pages_and_tools_dynamically(home):
    briefing = run("briefing", "--date", "2026-12-13")
    df = briefing["data_facts"]
    assert df, "data_facts must be populated from src/exchange_info"
    assert df == briefing["facts"]["data_facts"]

    ov = df["overview"]
    assert ov["university_count"] == briefing["facts"]["university_count"] >= 80
    assert ov["public_count"] + ov["private_count"] == ov["university_count"]
    assert ov["total_partner_pages"] > 10_000
    assert ov["total_programme_rows"] >= ov["total_partner_pages"]
    assert ov["unique_foreign_institutions"] > 5_000
    assert ov["cross_school_entities"] > 3_900
    assert ov["unique_countries"] >= 100
    assert ov["tool_count"] >= 18
    assert ov["data_page_count"] == 8

    # All 8 /data pages + /tools present in structured output (including all 9 school_bundle schools)
    tw = df["taiwan_exchange_overview"]
    assert len(tw["school_counts"]) == ov["university_count"]
    assert all(cnt > 0 for cnt in tw["school_counts"].values()), "every supported university must load non-zero partners"
    assert tw["top_schools"][0]["short_name"] == "屏科大"
    assert tw["school_counts"]["屏科大"] >= 300
    assert tw["school_counts"]["臺大"] >= 280
    assert tw["school_counts"]["長庚科大"] > 0
    assert tw["school_counts"]["臺體大"] > 0

    dl = df["deadlines"]
    assert dl["total_schools"] == ov["university_count"]
    assert dl["month_counts"]["12"] >= 10
    assert dl["month_counts"]["3"] >= 20
    md_by_id = {(r["school_id"], r["month_day"]) for r in dl["verified_dates"]}
    assert ("cgu", "12/21") in md_by_id
    assert ("nthu", "1/4") in md_by_id

    toeic = df["toeic_friendly_partners"]
    assert toeic["total_rows"] >= 3_900
    assert toeic["home_with_toeic_count"] >= 50
    assert toeic["unique_foreign_count"] >= 2_400
    assert toeic["under_750_count"] >= 3_000

    eng = df["english_taught_partners"]
    assert eng["total_institutions"] >= 2_500
    assert eng["country_count"] >= 100
    assert eng["all_country_counts"]["日本"] >= 350

    costs = df["destination_costs"]
    assert costs["country_count"] == 12
    assert costs["fx_date"] == "2026-10-02"
    assert costs["min_twd"] == 138_097
    assert costs["max_twd"] == 363_953

    lang = df["language_requirements"]
    tiers_by_label = {t["label"]: t for t in lang["tiers"]}
    assert tiers_by_label["IELTS 6.5"]["partner_page_hits"] >= 6_000
    assert tiers_by_label["TOEFL iBT 79–80 分"]["unique_institutions"] >= 2_800
    assert tiers_by_label["TOEIC 800 分"]["unique_institutions"] >= 2_400
    assert tiers_by_label["JLPT N2"]["unique_institutions"] >= 1_100

    schol = df["scholarships_taiwan"]
    jasso = next(p for p in schol["programs"] if p["id"] == "jasso")
    assert {"currency": "JPY", "amount": 80_000} in jasso["foreign_amounts"]

    top = df["top_partner_universities"]
    assert top["multi_school_entities"] >= 1_700
    assert top["top_items"][0]["contracted_count"] >= 50

    tools_info = df["tools"]
    assert tools_info["tool_count"] == ov["tool_count"]
    assert tools_info["data_page_count"] == 8
    for expected_tool in (
        "/tools/ects-credit-converter",
        "/tools/gpa-converter",
        "/tools/language-score-converter",
        "/tools/exchange-budget-calculator",
        "/tools/timeline-generator",
        "/tools/eligibility-matcher",
        "/tools/partner-compare",
        "/tools/military-service-exit-checker",
        "/tools/scholarship-finder",
        "/tools/preference-ranker",
    ):
        assert expected_tool in tools_info["tool_paths"]

    # Readable briefing text covers all 8 /data pages, /data overview, and /tools
    text = briefing["text"]
    assert "年度公開數據" in text
    for path in (
        "/data",
        "/data/taiwan-exchange-overview",
        "/data/deadlines",
        "/data/toeic-friendly-partners",
        "/data/english-taught-partners",
        "/data/destination-costs",
        "/data/language-requirements",
        "/data/scholarships-taiwan",
        "/data/top-partner-universities",
        "/tools",
    ):
        assert path in text
    assert "留言「" not in text  # never collides with auto-DM briefing contract

    # Disk cache persisted under OFFICE_HOME and reused cleanly even on a cold memory cache
    cache_file = home / "var" / "data_facts_cache.json"
    assert cache_file.is_file()
    from office import data_facts as df_mod

    df_mod._MEMORY_CACHE.clear()
    reloaded = load_data_facts(Settings.from_env())
    assert reloaded == df


# ---- 2. Realistic 12/13, 12/15, 12/17 campaign drafts pass office tool check ----
def test_check_passes_realistic_1213_1215_1217_campaign_drafts(home, tmp_path):
    briefing = run("briefing", "--date", "2026-12-13")
    df = briefing["data_facts"]
    ov = df["overview"]
    tw = df["taiwan_exchange_overview"]["school_counts"]
    toeic = df["toeic_friendly_partners"]
    eng = df["english_taught_partners"]
    costs = df["destination_costs"]
    tiers = {t["label"]: t for t in df["language_requirements"]["tiers"]}
    top = df["top_partner_universities"]

    # Wave 1 (12/13) n=1: Threads text citing verified 12/21 deadline with /data/deadlines (no separate source_url needed)
    w1_n1 = {
        "channel": "threads",
        "format": "text",
        "title": "長庚交換截止倒數",
        "payload": {
            "text": (
                "長庚準備送這梯次交換的人，12/21 截止前扣掉週末跟期末報告，剩下幾天能跑簽核有算過嗎？\n\n"
                "最後衝刺別憑印象趕件，先把收件日輸進倒推時程表，一次看清印成績單跟上傳各該哪天做完。"
            ),
            "topic_tag": "長庚大學",
            "first_reply": (
                "各校截止總表 https://app.uniway-tw.com/data/deadlines\n"
                "倒推時程匯出 .ics https://app.uniway-tw.com/tools/timeline-generator\n"
                "實際截止日以長庚大學國際處最新官方公告為準。"
            ),
        },
    }
    res = run("check", write(tmp_path / "w1_n1.json", w1_n1))
    assert res["ok"] is True and res["issues"] == []

    # Wave 1 (12/13) n=2: Threads carousel citing TOEIC & language tier figures
    w1_n2 = {
        "channel": "threads",
        "format": "carousel",
        "title": "只有多益也能交換",
        "payload": {
            "text": "手邊只有一張多益成績單，打開心得看到滿滿雅思托福，就覺得沒戲了嗎？\n\n先對照母校哪些合作校採計多益，左右滑看整理好的數據。",
            "topic_tag": "交換學生",
            "first_reply": (
                "多益清單 https://app.uniway-tw.com/data/toeic-friendly-partners\n"
                "分數段統計 https://app.uniway-tw.com/data/language-requirements\n"
                "換算器 https://app.uniway-tw.com/tools/language-score-converter\n"
                "實際規定以各校官方公告為準。"
            ),
            "slides": [
                {"kind": "cover", "title": "只有多益也能出國交換？", "body": "全台採計多益合作校一次看"},
                {
                    "kind": "point",
                    "title": "採計多益比你想得多",
                    "body": f"整理出 {toeic['total_rows']:,} 筆方案，跨 {toeic['home_with_toeic_count']} 所台灣母校、{toeic['unique_foreign_count']:,} 所海外大學",
                },
                {
                    "kind": "point",
                    "title": "中階門檻也有大批選擇",
                    "body": f"統計中 750 分以內明確達標 {toeic['under_750_count']:,} 筆，不一定要滿分才有路",
                },
                {
                    "kind": "point",
                    "title": "各語檢段位可選校數",
                    "body": (
                        f"多益 800 達 {tiers['TOEIC 800 分']['unique_institutions']:,} 外校、"
                        f"托福 80 達 {tiers['TOEFL iBT 79–80 分']['unique_institutions']:,} 校、"
                        f"雅思 6.5 達 {tiers['IELTS 6.5']['unique_institutions']:,} 校"
                    ),
                },
                {"kind": "point", "title": "留意口說與寫作限制", "body": "少數校限定含說寫或只收托福雅思，以各校官方公告為準"},
                {"kind": "cta", "title": "收藏先查自己分數落點", "body": "免登入查多益清單與分數換算｜連結在第一則留言"},
            ],
        },
    }
    res = run("check", write(tmp_path / "w1_n2.json", w1_n2))
    assert res["ok"] is True and res["issues"] == []

    # Wave 1 (12/13) n=3: IG Reel / YT Shorts citing top 5 home schools, english-taught, top partner, and overview
    fr_cnt = eng["all_country_counts"]["法國"]
    jp_cnt = eng["all_country_counts"]["日本"]
    de_cnt = eng["all_country_counts"]["德國"]
    top1 = top["top_items"][0]
    top2 = top["top_items"][1]
    top1_name = top1["display_title"].split("（")[0]
    top2_name = top2["display_title"].split("（")[0]
    w1_n3 = {
        "channel": "instagram",
        "format": "reel",
        "title": f"全台 {ov['university_count']} 校公開數據三個意外發現",
        "payload": {
            "title": f"全台 {ov['university_count']} 校三個意外發現",
            "scenes": [
                {"kind": "hook", "heading": "合作校最多不是臺大？", "lines": [f"看全台 {ov['university_count']} 校公開數據", "發現這三個意外"], "seconds": 3},
                {"kind": "point", "heading": "合作校數前五", "lines": [f"屏科大 {tw['屏科大']} 校居首", f"臺大 {tw['臺大']} 淡江 {tw['淡江']}"], "seconds": 6},
                {"kind": "point", "heading": "歐日韓英語授課", "lines": [f"非英語系 {eng['country_count']} 國", f"{eng['total_institutions']:,} 所英語授課校"], "seconds": 6},
                {"kind": "point", "heading": "最常被簽約海外校", "lines": [f"{top1_name} {top1['contracted_count']} 校第一", f"{top2_name} {top2['contracted_count']} 校"], "seconds": 6},
                {"kind": "stat", "heading": "公開數據總覽", "lines": [f"公立 {ov['public_count']} 私立 {ov['private_count']}", f"{ov['unique_foreign_institutions']:,} 所海外校"], "seconds": 6},
                {"kind": "cta", "heading": "查母校完整名單", "lines": ["免登入查排行清單", "連結在主頁"], "seconds": 5},
            ],
            "caption": (
                f"合作校最多的台灣大學竟然不是臺大？\n\n"
                f"整理全台 {ov['university_count']} 校（公立 {ov['public_count']}、私立 {ov['private_count']}）、"
                f"{ov['unique_foreign_institutions']:,} 所海外校、{ov['unique_countries']} 國公開數據。\n\n"
                f"前五為屏科大 {tw['屏科大']}、臺大 {tw['臺大']}、淡江 {tw['淡江']}、高大 {tw['高大']}、靜宜 {tw['靜宜']}；"
                f"非英語系 {eng['country_count']} 國共 {eng['total_institutions']:,} 所英語授課合作校（日本 {jp_cnt}、法國 {fr_cnt}、德國 {de_cnt}）；"
                f"2 校以上共同締約 {top['multi_school_entities']:,} 所。\n\n"
                f"實際名額與規定以各校官方公告為準，連結在主頁。"
            ),
            "hashtags": ["#交換學生", "#出國交換", "#大學生活"],
            "youtube_title": f"合作校最多的台灣大學不是臺大？全台 {ov['university_count']} 校公開數據三個意外 #Shorts",
            "youtube_description": (
                f"全台 {ov['university_count']} 校交換資源排行 https://app.uniway-tw.com/data/taiwan-exchange-overview\n"
                f"非英語系 {eng['total_institutions']:,} 所英語授課名校庫 https://app.uniway-tw.com/data/english-taught-partners\n"
                f"全台締約海外名校 Top 50 https://app.uniway-tw.com/data/top-partner-universities\n"
                f"實際名額與申請資格以各校官方公告為準。"
            ),
        },
    }
    res = run("check", write(tmp_path / "w1_n3.json", w1_n3))
    assert res["ok"] is True and res["issues"] == []

    # Wave 2 (12/15) n=3: IG carousel 12-country budget table (ranges, exact NT$, rounded 萬, FX date)
    w2_n3 = {
        "channel": "instagram",
        "format": "carousel",
        "title": "12 國交換一學期預算總表",
        "payload": {
            "caption": (
                "出國交換一學期到底要抓多少預算？\n\n"
                f"我們整理了 {costs['country_count']} 個熱門交換國家一學期基準花費（匯率參考日 {costs['fx_date']}，含 +10% 匯差試算）：\n"
                "韓國 NT$138,097、日本 NT$158,341、捷克 NT$177,601、西班牙 NT$222,091、新加坡 NT$227,293、"
                "法國 NT$227,497、德國 NT$232,200、荷蘭 NT$261,032、加拿大 NT$270,007、澳洲 NT$296,045、"
                "英國 NT$305,107、美國 NT$363,953。\n\n"
                "未扣獎學金前估算，實際花費因城市與即時匯率而異，各校雜費與補助以官方公告為準，連結在主頁。"
            ),
            "hashtags": ["#交換學生", "#出國交換", "#留學預算"],
            "slides": [
                {"kind": "cover", "title": "12 國交換一學期花多少？", "body": "歐美日韓基準預算一次對照"},
                {"kind": "point", "title": "親民區間：韓日捷 14–18 萬", "body": "韓國 NT$138,097、日本 NT$158,341、捷克 NT$177,601"},
                {"kind": "point", "title": "中段區間：西星法德 22–23 萬", "body": "西班牙 NT$222,091、新加坡 NT$227,293、法國 NT$227,497、德國 NT$232,200"},
                {"kind": "point", "title": "高標區間：荷加澳英美 26–36 萬", "body": "荷蘭 NT$26.1 萬、加拿大 27.0 萬、澳洲 29.6 萬、英國 30.5 萬、美國 36.4 萬"},
                {"kind": "point", "title": "別漏算 +10% 匯差與獎補助", "body": f"匯率參考日 {costs['fx_date']}，雜費與補助以各校官方公告為準"},
                {"kind": "cta", "title": "收藏轉給一起存錢的戰友", "body": "免登入 12 國預算試算器自訂估算｜連結在主頁"},
            ],
        },
    }
    res = run("check", write(tmp_path / "w2_n3.json", w2_n3))
    assert res["ok"] is True and res["issues"] == []

    # Wave 2 (12/15) n=4: YouTube Long citing 5 tools subset, 18 total tools, 8 data pages, 12-country NT$ range, 12/1/2/3 month counts
    mc = df["deadlines"]["month_counts"]
    w2_n4 = {
        "channel": "youtube",
        "format": "long",
        "title": "出國交換申請實戰包",
        "payload": {
            "title": "出國交換申請實戰包",
            "scenes": [
                {"kind": "hook", "heading": "五款免費工具一次用", "lines": ["5 款免登入免費工具", f"加全台 {ov['university_count']} 校數據"], "seconds": 15},
                {"kind": "point", "heading": "多益與英語授課", "lines": [f"多益 {toeic['total_rows']:,} 筆方案", f"英語授課 {eng['total_institutions']:,} 所"], "seconds": 30},
                {"kind": "point", "heading": "12 國預算與匯差", "lines": ["NT$138,097 到 363,953", "加 10% 匯差試算"], "seconds": 35},
                {"kind": "point", "heading": "學分與 GPA 換算", "lines": ["ECTS 與巴伐利亞公式", "一分鐘看懂換算"], "seconds": 30},
                {"kind": "point", "heading": "截止日與倒推時程", "lines": [f"12 月 {mc['12']} 校、3 月 {mc['3']} 校", "一鍵匯出 .ics"], "seconds": 30},
                {"kind": "cta", "heading": "連結收在說明欄", "lines": ["以各校官方公告為準", "記得收藏這支影片"], "seconds": 20},
            ],
            "caption": f"5 款免登入免費工具加全台 {ov['university_count']} 校公開數據一次示範，實際規定以各校官方公告為準。",
            "hashtags": ["#交換學生", "#出國交換"],
            "youtube_title": f"出國交換申請實戰包｜5 款免登入免費工具＋全台 {ov['university_count']} 校公開數據一次用給你看",
            "youtube_description": (
                f"全台 {ov['university_count']} 校交換公開數據中心（{ov['data_page_count']} 大總表）https://app.uniway-tw.com/data\n"
                f"{ov['tool_count']} 款交換學生免登入免費工具箱 https://app.uniway-tw.com/tools\n"
                f"12 國基準支出 NT$138,097–NT$363,953（匯率參考日 {costs['fx_date']}）https://app.uniway-tw.com/data/destination-costs\n"
                "多益友善清單 https://app.uniway-tw.com/data/toeic-friendly-partners\n"
                f"截止日總表（12 月 {mc['12']} 校、1 月 {mc['1']} 校、2 月 {mc['2']} 校、3 月 {mc['3']} 校）https://app.uniway-tw.com/data/deadlines\n"
                "實際名額、截止日與資格以各校官方公告為準。"
            ),
        },
    }
    res = run("check", write(tmp_path / "w2_n4.json", w2_n4))
    assert res["ok"] is True and res["issues"] == []

    # Wave 3 (12/17) n=1: Threads text citing NTHU 1/4 deadline with /data/deadlines
    w3_n1 = {
        "channel": "threads",
        "format": "text",
        "title": "清大跨校交換截止倒數",
        "payload": {
            "text": (
                "清大準備申請這梯次跨校交換的人，1/4 截止前扣掉期末考跟元旦連假，能跑簽核的上班天剩沒幾天了吧？\n\n"
                "現在先把截止日丟進倒推時程表，排好印成績單跟送簽核的日子，順手匯進手機行事曆。"
            ),
            "topic_tag": "清華大學",
            "first_reply": (
                "截止日總表 https://app.uniway-tw.com/data/deadlines\n"
                "倒推時程 https://app.uniway-tw.com/tools/timeline-generator\n"
                "實際資格與日期以國立清華大學全球事務處官方公告為準。"
            ),
        },
    }
    res = run("check", write(tmp_path / "w3_n1.json", w3_n1))
    assert res["ok"] is True and res["issues"] == []

    # Wave 3 (12/17) n=3: IG carousel citing JASSO 8 萬日圓 / 80,000 日圓 / JPY 80,000
    w3_n3 = {
        "channel": "instagram",
        "format": "carousel",
        "title": "出國交換獎學金總整理",
        "payload": {
            "caption": (
                "想申請出國交換卻擔心生活費壓力？除了校內補助，還有教育部與各國政府獎學金能提早對照。\n\n"
                f"像是日本 JASSO 月額 80,000 日圓（JPY 80,000），以及全台 {ov['university_count']} 校校內補助整理。\n\n"
                "各項補助資格、金額與兼領限制以各主辦單位及各校官方公告為準，連結在主頁。"
            ),
            "hashtags": ["#交換學生", "#交換獎學金", "#出國交換"],
            "slides": [
                {"kind": "cover", "title": "出國交換有哪些獎學金？", "body": "教育部到歐日韓補助一次整理"},
                {"kind": "point", "title": "台灣教育部：學海飛颺與惜珠", "body": "由台灣母校統一提報，申請前先對照校內成績與收件規範"},
                {"kind": "point", "title": "日本線：JASSO 與日台交流協會", "body": "JASSO 核實月額 8 萬日圓等補助，由交換校或官方依規定審核"},
                {"kind": "point", "title": f"韓國 GKS 與全台 {ov['university_count']} 校補助", "body": "各國政府與校內獎助多有兼領規定，實際資格以官方公告為準"},
                {"kind": "cta", "title": "收藏傳給想省預算的朋友", "body": "免登入用獎學金快篩器查資格｜連結在主頁"},
            ],
        },
    }
    res = run("check", write(tmp_path / "w3_n3.json", w3_n3))
    assert res["ok"] is True and res["issues"] == []


# ---- 3. Stale & fabricated numbers MUST be blocked ----
@pytest.mark.parametrize(
    ("bad_text", "first_reply", "expected_fragment"),
    [
        ("目前全台 66 校都能直接在上面查到交換簡章。", "詳情在 app.uniway-tw.com", "不符"),
        ("目前全台 71 校都能直接在上面查到交換簡章。", "詳情在 app.uniway-tw.com", "不符"),
        ("我們已支援 66 所大學的交換合作校資料。", "詳情在 app.uniway-tw.com", "不符"),
        ("今年整理了 66 所台灣大學的交換清單。", "詳情在 app.uniway-tw.com", "已核實"),
        ("這張總表收錄了 66 校的交換資訊。", "詳情在 app.uniway-tw.com", "不符"),
        ("這張總表有 66 校的交換資訊。", "詳情在 app.uniway-tw.com", "已核實"),
        ("目前已支援 95 所大學的交換資訊。", "詳情在 app.uniway-tw.com", "超過平台目前支援"),
        ("全台統計公立 38、私立 28，申請前先看清楚。", "詳情在 app.uniway-tw.com", "公立"),
        ("去美國交換一學期基準要準備 NT$999,999。", "詳情在 app.uniway-tw.com", "NT$999,999"),
        ("預算至少先抓 999,999 元才比較安心。", "詳情在 app.uniway-tw.com", "999,999"),
        ("整體算下來大概是 999,999 左右。", "詳情在 app.uniway-tw.com", "999,999"),
        ("費用試算出來大約 999999。", "詳情在 app.uniway-tw.com", "999999"),
        ("這國家一學期大概準備 88.8 萬。", "詳情在 app.uniway-tw.com", "88.8 萬"),
        ("親民區間大約落在 10–99 萬。", "詳情在 app.uniway-tw.com", "10–99 萬"),
        ("去交換準備 NT$50 萬就綽綽有餘。", "詳情在 app.uniway-tw.com", "NT$50 萬"),
        ("日本 JASSO 每月補助高達 50 萬日圓。", "詳情在 app.uniway-tw.com", "50 萬日圓"),
        ("這項獎學金每月發放 200,000 日圓。", "詳情在 app.uniway-tw.com", "200,000 日圓"),
        ("補助額度上看 JPY 999,999。", "詳情在 app.uniway-tw.com", "JPY 999,999"),
        ("多益清單共整理出 9,876 筆方案。", "詳情在 app.uniway-tw.com", "9,876 筆"),
        ("收錄 4,999 所海外大學讓你慢慢挑。", "詳情在 app.uniway-tw.com", "4,999 所海外大學"),
        ("雅思 6.5 達標 8,888 頁可以直接申請。", "詳情在 app.uniway-tw.com", "8,888 頁"),
        ("這些合作校橫跨 150 國可以選擇。", "詳情在 app.uniway-tw.com", "150 國"),
        ("免登入工具箱一次提供 25 款免費工具。", "詳情在 app.uniway-tw.com", "超過平台目前的"),
        ("全站 10 款免費工具都可以直接免登入使用。", "詳情在 app.uniway-tw.com", "免費工具不符"),
        ("公開數據中心整理了 12 大公開數據總表。", "詳情在 app.uniway-tw.com", "超過平台目前的"),
        ("全站 5 頁公開數據一次看完。", "詳情在 app.uniway-tw.com", "公開數據不符"),
        ("年底申請潮統計 12 月 99 校同時截止。", "詳情在 app.uniway-tw.com", "12 月"),
        ("這份預算表採匯率參考日 2020-01-01 估算。", "詳情在 app.uniway-tw.com", "匯率參考日"),
        ("長庚這梯次 12/21 截止，記得提早送件。", "工具在 app.uniway-tw.com", "沒有官方來源"),
        (
            "這梯次 8/29 截止，記得提早準備文件。",
            "截止日總表 https://app.uniway-tw.com/data/deadlines",
            "未核實日期",
        ),
    ],
)
def test_check_blocks_stale_and_fabricated_numbers(home, tmp_path, bad_text, first_reply, expected_fragment):
    draft = {
        "channel": "threads",
        "format": "text",
        "title": "數字異常測試",
        "payload": {
            "text": bad_text,
            "topic_tag": "交換學生",
            "first_reply": first_reply,
        },
    }
    res = run("check", write(tmp_path / "bad.json", draft))
    assert res["ok"] is False, f"expected failure for: {bad_text}"
    assert any(expected_fragment in issue for issue in res["issues"]), res["issues"]


def test_check_catches_fabricated_numbers_in_youtube_description_and_album_slides(home, tmp_path):
    bad_video = {
        "channel": "youtube",
        "format": "long",
        "title": "說明欄假數字",
        "payload": {
            "title": "說明欄假數字",
            "scenes": [
                {"kind": "hook", "heading": "開場", "lines": ["預算怎麼抓"], "seconds": 15},
                {"kind": "point", "heading": "重點", "lines": ["先看花費區間"], "seconds": 35},
                {"kind": "cta", "heading": "片尾", "lines": ["詳見說明欄"], "seconds": 20},
            ],
            "caption": "實際花費以各校官方公告為準。",
            "hashtags": ["#交換學生"],
            "youtube_title": "交換預算怎麼抓",
            "youtube_description": "全台 66 校公開數據與美國 NT$999,999 試算 https://app.uniway-tw.com/data",
        },
    }
    res = run("check", write(tmp_path / "bad_video.json", bad_video))
    assert res["ok"] is False
    joined = "\n".join(res["issues"])
    assert "66 校" in joined and "NT$999,999" in joined

    bad_album = {
        "channel": "threads",
        "format": "carousel",
        "title": "圖卡假數字",
        "payload": {
            "text": "整理了預算跟多益數據，左右滑看。",
            "topic_tag": "交換學生",
            "first_reply": "詳情見 https://app.uniway-tw.com/data",
            "slides": [
                {"kind": "cover", "title": "多益也能申請交換", "body": "先看這張統計"},
                {"kind": "point", "title": "全台 66 校多益方案", "body": "共 9,876 筆方案、一學期只要 NT$999,999"},
                {"kind": "cta", "title": "收藏慢慢查", "body": "免登入查清單｜連結在第一則留言"},
            ],
        },
    }
    res_album = run("check", write(tmp_path / "bad_album.json", bad_album))
    assert res_album["ok"] is False
    joined_album = "\n".join(res_album["issues"])
    assert "66 校" in joined_album and "9,876 筆" in joined_album and "NT$999,999" in joined_album


def test_check_stays_backwards_compatible_without_data_facts():
    synthetic = BrandFacts(
        university_count=33,
        partner_count=5730,
        universities=("臺大",),
        site_url="https://app.uniway-tw.com",
        source="test",
    )
    ok_draft = ThreadsDraft(
        text="目前支援 33 所大學、5,730 筆合作校資料。",
        topic_tag="交換學生",
        first_reply="資料在 app.uniway-tw.com",
    )
    assert check_threads(ok_draft, synthetic) == []

    stale_draft = ThreadsDraft(
        text="目前支援 28 所大學的交換資料。",
        topic_tag="交換學生",
        first_reply="資料在 app.uniway-tw.com",
    )
    assert any("33 所大學" in i for i in check_threads(stale_draft, synthetic))

    # Real load_facts populates data_facts automatically
    real = load_facts(Settings.from_env())
    assert real.data_facts and real.university_count == real.data_facts["overview"]["university_count"]
