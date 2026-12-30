"""Overseas exchange housing payment & international remittance cost calculator (/tools/housing-remittance-calculator).

Helps Taiwanese exchange students compare 4 common payment channels for overseas dorm fees,
housing deposits, and tuition/misc charges:
1. Taiwan Bank SWIFT Wire Transfer (手續費 + 郵電費 + 中轉行 OUR 全額到匯費 + 銀行即期價差)
2. Overseas Credit/Debit Card (1.5% 國外交易手續費 + 學校刷卡附加費 - 海外回饋 + 卡組織價差)
3. Third-Party Education Payment Platform (Flywire / Convera 類匯差估算，免中轉行扣費)
4. Local Bank Account / Cash Carry-In (現鈔賣出價差 + 落地開戶／轉帳雜費估算)

Strictly adheres to SSR-first no-JS parity, real bundled FX reference rates, zero forbidden terms,
anti-fraud 5-point deposit verification checklist, and clean canonical share/citation output.
"""
from __future__ import annotations

from collections.abc import Callable
from html import escape
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse

from .cost_estimates import fx_reference
from .tools_and_data_core import (
    MANDATORY_DISCLAIMER,
    WAVE1_SPECS,
    PageMetaSpec,
    ToolsDataCacheCoordinator,
    render_compliance_strip,
    render_core_summary_and_citation_box,
    render_faq_section,
    render_methodology_drawer,
    render_related_links_section,
    render_share_citation_box,
)

REMITTANCE_TOOL_PATH = "/tools/housing-remittance-calculator"

REMITTANCE_CURRENCIES: dict[str, dict[str, Any]] = {
    "EUR": {
        "name": "歐元 EUR（德・法・荷・西・捷等歐洲宿舍）",
        "short": "歐元 EUR",
        "default_amount": 2400.0,
        "fallback_rate": 36.04,
        "sample_note": "常見歐洲 1 學期學生宿舍費與押金合計約 EUR 2,000–3,200",
    },
    "USD": {
        "name": "美元 USD（美國大學宿舍與學雜費）",
        "short": "美元 USD",
        "default_amount": 3200.0,
        "fallback_rate": 31.99,
        "sample_note": "常見美國校內宿舍或健康保險一學期帳單約 USD 2,500–5,500",
    },
    "JPY": {
        "name": "日圓 JPY（日本國際寮與初期入居費）",
        "short": "日圓 JPY",
        "default_amount": 350000.0,
        "fallback_rate": 0.2021,
        "sample_note": "常見日本交換一學期宿舍費、入寮費與寢具費約 JPY 250,000–450,000",
    },
    "KRW": {
        "name": "韓元 KRW（韓國校內宿舍與保證金）",
        "short": "韓元 KRW",
        "default_amount": 2500000.0,
        "fallback_rate": 0.0235,
        "sample_note": "常見韓國一學期校內宿舍費與保證金約 KRW 1,800,000–3,200,000",
    },
    "GBP": {
        "name": "英鎊 GBP（英國校內宿舍與押金）",
        "short": "英鎊 GBP",
        "default_amount": 2800.0,
        "fallback_rate": 42.24,
        "sample_note": "常見英國一學期學生宿舍費約 GBP 2,400–4,200",
    },
    "AUD": {
        "name": "澳幣 AUD（澳洲宿舍押金與租金）",
        "short": "澳幣 AUD",
        "default_amount": 4000.0,
        "fallback_rate": 22.21,
        "sample_note": "常見澳洲一學期宿舍費與押金約 AUD 3,500–6,000",
    },
    "CAD": {
        "name": "加幣 CAD（加拿大校內宿舍費）",
        "short": "加幣 CAD",
        "default_amount": 3800.0,
        "fallback_rate": 22.43,
        "sample_note": "常見加拿大一學期宿舍費約 CAD 3,200–5,200",
    },
    "SGD": {
        "name": "新幣 SGD（新加坡校內宿舍費）",
        "short": "新幣 SGD",
        "default_amount": 3500.0,
        "fallback_rate": 24.94,
        "sample_note": "常見新加坡一學期校內宿舍費約 SGD 2,800–4,500",
    },
}

REMITTANCE_FREQUENCY_OPTIONS: tuple[tuple[str, str, int], ...] = (
    ("lump_sum", "一次繳清（1 筆匯出，如整學期宿舍費）", 1),
    ("split_2", "分 2 次繳（押金＋學期住宿費）", 2),
    ("monthly_4", "分月繳（4 期，每學期 4 個月）", 4),
    ("monthly_5", "分月繳（5 期，每學期 5 個月）", 5),
    ("monthly_6", "分月繳（6 期，每學期 6 個月）", 6),
    ("monthly_10", "分月繳（10 期，全學年 10 個月）", 10),
)

_FREQUENCY_MAP: dict[str, tuple[str, int]] = {
    key: (label, count) for key, label, count in REMITTANCE_FREQUENCY_OPTIONS
}

HOUSING_FRAUD_CHECKLIST: tuple[dict[str, str], ...] = (
    {
        "id": "official_domain",
        "title": "核對學校官方收款網域與帳戶代碼",
        "detail": "匯款帳號（IBAN／SWIFT／銀行代碼）一律從姊妹校 .edu、.ac.* 官網或校內宿舍系統取得，切勿點擊陌生來信、社群私訊或可疑短網址提供的付款連結。",
    },
    {
        "id": "no_personal_account",
        "title": "拒絕匯入私人帳戶或加密貨幣",
        "detail": "正規海外大學宿舍與合法學生公寓不會要求將押金匯至個人戶頭、西聯匯款或加密錢包，也勿因「先付押金才能保留房源」而跳過正式合約。",
    },
    {
        "id": "refund_and_fx_loss",
        "title": "簽約前確認退押金條件與退匯匯差損",
        "detail": "書面確認退宿清潔標準、退押金工作日及跨國退匯手續費歸屬；若退回台灣帳戶，通常會再被扣一次中轉行費並承擔買賣匯差。",
    },
    {
        "id": "our_and_reference",
        "title": "電匯勾選全額到匯（OUR）並填妥學號附言",
        "detail": "銀行電匯若誤選 SHA 可能遭中轉行扣款 15–35 歐元／美元導致學校判定欠費，附言欄務必填寫護照英文姓名、學號與 Invoice 編號。",
    },
    {
        "id": "keep_receipts",
        "title": "全程保留匯款水單、刷卡帳單與校方收據",
        "detail": "保存銀行 SWIFT MT103 電文影本、信用卡請款明細與校方入帳確認信，供落地報到對帳、退押金憑證、爭議申訴及獎學金核銷使用。",
    },
)

FAQS_REMITTANCE: tuple[tuple[str, str], ...] = (
    (
        "交換學生住宿費一次繳清還是分月繳比較划算？",
        "若使用台灣銀行跨國電匯（SWIFT），每匯出 1 筆就須支付一次手續費、郵電費與中轉行費（合計常見 NT$ 1,200–1,800／筆）；分 5 個月電匯會比一次繳清多支出 4 筆固定費。若學校規定按月繳費，通常優先評估落地後開立當地銀行帳戶轉帳，或確認宿舍系統是否免收刷卡附加費。",
    ),
    (
        "用台灣銀行電匯（SWIFT）繳海外宿舍費，為什麼實收金額常比匯出金額少？",
        "多數是因為匯款時手續費負擔方式選了 SHA（共同負擔），導致中轉銀行在匯款路徑中直接扣除 15–35 歐元或美元。繳交學校住宿費或押金時，通常建議向行員指定全額到匯（OUR）並備註學號與帳單編號，避免因短收數百台幣而影響宿舍保留資格。",
    ),
    (
        "刷台灣海外高回饋信用卡繳國外住宿費，真的可以省下手續費嗎？",
        "台灣多數信用卡海外刷卡收 1.5% 國外交易手續費，若卡片海外現金回饋高於 1.8% 且未達每月回饋上限，表面成本可能低於電匯。但務必先確認兩件事：第一，部分歐美大學線上系統刷卡會另收 1.5%–2.95% 刷卡附加費；第二，部分發卡行針對歐盟實體或教育類請款排除回饋，實際規則以發卡行與學校公告為準。",
    ),
    (
        "Flywire、Convera 這類第三方國際繳費平台，和台灣銀行電匯差在哪？",
        "第三方繳費平台通常直接與海外大學財務系統串接，優點是免除中轉行扣款風險、可自動對應學號入帳並提供即時追蹤，有時支援台灣本地轉帳或刷卡；缺點是平台內建匯率常比銀行即期匯率高出約 2%–3.5%。小額押金或急件時差額有限，大額學期費則建議先試算比較。",
    ),
    (
        "出發前就被房東要求先跨國匯租屋押金，怎麼降低受騙風險？",
        "未看房或未核實房東身分前，切勿將押金匯至私人海外帳戶。請先使用本頁防詐 5 項檢查表核對官方網域與合約條款，優先申請姊妹校官方宿舍或學校推薦學生公寓（如荷蘭 SSH、德國 Studierendenwerk、法國 CROUS），並保留完整匯款憑證。",
    ),
)


def calculate_housing_remittance(
    *,
    currency: str = "EUR",
    amount: float | None = None,
    frequency: str = "lump_sum",
    rate: float | None = None,
    swift_bank_fee: float = 600.0,
    swift_intermediary_fee: float = 800.0,
    swift_fx_markup: float = 0.35,
    card_fx_fee: float = 1.5,
    card_cashback: float = 2.0,
    card_school_surcharge: float = 0.0,
    card_scheme_spread: float = 0.3,
    platform_spread: float = 2.5,
    local_cash_spread: float = 0.8,
    local_misc_fee: float = 300.0,
) -> dict[str, Any]:
    """Calculate and compare TWD total cost & hidden cost across 4 overseas housing payment channels."""
    cur_key = (currency or "EUR").strip().upper()
    if cur_key not in REMITTANCE_CURRENCIES:
        cur_key = "EUR"
    cur_meta = REMITTANCE_CURRENCIES[cur_key]

    fx_data = fx_reference()
    fx_rates = fx_data.get("rates", {})
    fx_date = str(fx_data.get("fetched_at", "2026-10-02"))[:10]
    bundled_rate = float(fx_rates.get(cur_key, cur_meta["fallback_rate"]))
    usd_rate = float(fx_rates.get("USD", 31.994881))

    freq_key = (frequency or "lump_sum").strip().lower()
    if freq_key not in _FREQUENCY_MAP:
        freq_key = "lump_sum"
    freq_label, payments = _FREQUENCY_MAP[freq_key]

    safe_amount = max(10.0, min(50_000_000.0, float(amount if amount is not None else cur_meta["default_amount"])))
    safe_rate = max(0.0001, min(1000.0, float(rate if (rate is not None and rate > 0) else bundled_rate)))

    safe_swift_bank = max(0.0, min(10000.0, float(swift_bank_fee)))
    safe_swift_inter = max(0.0, min(10000.0, float(swift_intermediary_fee)))
    safe_swift_markup = max(0.0, min(10.0, float(swift_fx_markup)))
    safe_card_fee = max(0.0, min(10.0, float(card_fx_fee)))
    safe_card_cb = max(0.0, min(15.0, float(card_cashback)))
    safe_card_surcharge = max(0.0, min(10.0, float(card_school_surcharge)))
    safe_card_scheme = max(0.0, min(10.0, float(card_scheme_spread)))
    safe_platform_spread = max(0.0, min(15.0, float(platform_spread)))
    safe_local_spread = max(0.0, min(10.0, float(local_cash_spread)))
    safe_local_misc = max(0.0, min(10000.0, float(local_misc_fee)))

    principal_twd = round(safe_amount * safe_rate)
    per_transfer_foreign = safe_amount / payments

    # 1. Taiwan Bank SWIFT Wire Transfer
    swift_eff_rate = safe_rate * (1.0 + safe_swift_markup / 100.0)
    swift_per_tx_fee = round(safe_swift_bank + safe_swift_inter)
    swift_fixed_total = swift_per_tx_fee * payments
    swift_total_twd = round(safe_amount * swift_eff_rate) + swift_fixed_total
    swift_hidden_twd = swift_total_twd - principal_twd

    # 2. Overseas Credit/Debit Card
    card_eff_rate = safe_rate * (1.0 + safe_card_scheme / 100.0)
    card_billed_twd = safe_amount * card_eff_rate
    card_fee_twd = round(card_billed_twd * ((safe_card_fee + safe_card_surcharge) / 100.0))
    card_cb_twd = round(card_billed_twd * (safe_card_cb / 100.0))
    card_net_fee_twd = card_fee_twd - card_cb_twd
    card_total_twd = round(card_billed_twd) + card_net_fee_twd
    card_hidden_twd = card_total_twd - principal_twd

    # 3. Third-Party International Education Payment Platform (Flywire / Convera type)
    platform_eff_rate = safe_rate * (1.0 + safe_platform_spread / 100.0)
    platform_total_twd = round(safe_amount * platform_eff_rate)
    platform_hidden_twd = platform_total_twd - principal_twd

    # 4. Local Bank Account / Cash Carry-In
    local_eff_rate = safe_rate * (1.0 + safe_local_spread / 100.0)
    local_misc_int = round(safe_local_misc)
    local_total_twd = round(safe_amount * local_eff_rate) + local_misc_int
    local_hidden_twd = local_total_twd - principal_twd

    usd_equiv = principal_twd / usd_rate if usd_rate > 0 else 0.0
    needs_customs_declaration = usd_equiv >= 10000.0

    def _pct(hidden: int) -> float:
        return round((hidden / principal_twd) * 100.0, 2) if principal_twd > 0 else 0.0

    card_fee_desc = f"手續費 {safe_card_fee:g}%"
    if safe_card_surcharge > 0:
        card_fee_desc += f"＋校方刷卡費 {safe_card_surcharge:g}%"
    card_fee_desc += f"－回饋 {safe_card_cb:g}%"

    channels: list[dict[str, Any]] = [
        {
            "id": "swift",
            "name": "台灣銀行電匯（SWIFT 全額到匯）",
            "short_name": "銀行電匯 SWIFT",
            "effective_rate": round(swift_eff_rate, 4),
            "spread_note": f"即期價差約 +{safe_swift_markup:g}%",
            "fee_breakdown": f"NT$ {swift_per_tx_fee:,}／筆 × {payments} 筆 ＝ NT$ {swift_fixed_total:,}",
            "total_twd": swift_total_twd,
            "hidden_cost_twd": swift_hidden_twd,
            "hidden_cost_pct": _pct(swift_hidden_twd),
            "best_for": "大額一次繳清校方宿舍帳單；請指定 OUR 全額到匯並加註學號與 Invoice 編號。",
        },
        {
            "id": "card",
            "name": "海外刷卡（信用卡／簽帳金融卡）",
            "short_name": "海外刷卡",
            "effective_rate": round(card_eff_rate, 4),
            "spread_note": f"卡組織價差約 +{safe_card_scheme:g}%",
            "fee_breakdown": f"{card_fee_desc}（淨額 {'+' if card_net_fee_twd >= 0 else '-'}NT$ {abs(card_net_fee_twd):,}）",
            "total_twd": card_total_twd,
            "hidden_cost_twd": card_hidden_twd,
            "hidden_cost_pct": _pct(card_hidden_twd),
            "best_for": "學校線上宿舍系統免收刷卡附加費時優先評估；留意每月回饋上限與歐盟／教育類排除條款。",
        },
        {
            "id": "platform",
            "name": "第三方國際繳費平台（Flywire 類）",
            "short_name": "Flywire 類平台",
            "effective_rate": round(platform_eff_rate, 4),
            "spread_note": f"平台內含匯差約 +{safe_platform_spread:g}%",
            "fee_breakdown": "免中轉行扣費（成本多反映於報價匯率）",
            "total_twd": platform_total_twd,
            "hidden_cost_twd": platform_hidden_twd,
            "hidden_cost_pct": _pct(platform_hidden_twd),
            "best_for": "學校系統直連入口、急需全額入帳證明或無外幣帳戶時使用；大額建議先與電匯比價。",
        },
        {
            "id": "local",
            "name": "落地開戶／現金攜帶繳費",
            "short_name": "落地開戶／現金",
            "effective_rate": round(local_eff_rate, 4),
            "spread_note": f"現鈔買賣價差約 +{safe_local_spread:g}%",
            "fee_breakdown": f"落地開戶／當地轉帳雜費估算 NT$ {local_misc_int:,}",
            "total_twd": local_total_twd,
            "hidden_cost_twd": local_hidden_twd,
            "hidden_cost_pct": _pct(local_hidden_twd),
            "best_for": (
                "抵達後分月付房租或當地銀行自動扣款；本試算約折合 USD "
                f"{round(usd_equiv):,}，若攜帶等值超過 1 萬美元現鈔須依海關規定申報。"
                if needs_customs_declaration
                else "抵達後可臨櫃繳費或開戶後分月轉帳省跨國電匯費；攜帶現鈔仍須留意隨身安全與申報上限。"
            ),
        },
    ]

    lowest_ch = min(channels, key=lambda c: c["total_twd"])
    highest_ch = max(channels, key=lambda c: c["total_twd"])
    spread_twd = highest_ch["total_twd"] - lowest_ch["total_twd"]

    if payments == 1:
        compare_monthly_payments = 5
        freq_swift_delta_twd = swift_per_tx_fee * (compare_monthly_payments - 1)
        freq_compare_label = f"一次繳清較分 {compare_monthly_payments} 期電匯少付"
        freq_compare_note = f"每多匯 1 筆電匯約多付 NT$ {swift_per_tx_fee:,}"
    else:
        freq_swift_delta_twd = swift_per_tx_fee * (payments - 1)
        freq_compare_label = f"分 {payments} 期電匯較一次繳清多付"
        freq_compare_note = f"改為一次繳清或落地開戶可省下 {payments - 1} 筆電匯費"

    return {
        "currency": cur_key,
        "currency_short": cur_meta["short"],
        "currency_name": cur_meta["name"],
        "sample_note": cur_meta["sample_note"],
        "amount": round(safe_amount, 2),
        "per_transfer_foreign": round(per_transfer_foreign, 2),
        "frequency": freq_key,
        "frequency_label": freq_label,
        "payments": payments,
        "rate": round(safe_rate, 4),
        "bundled_rate": round(bundled_rate, 4),
        "fx_date": fx_date,
        "principal_twd": principal_twd,
        "usd_equiv": round(usd_equiv),
        "needs_customs_declaration": needs_customs_declaration,
        "channels": channels,
        "lowest_channel": lowest_ch,
        "highest_channel": highest_ch,
        "spread_twd": spread_twd,
        "freq_swift_delta_twd": freq_swift_delta_twd,
        "freq_compare_label": freq_compare_label,
        "freq_compare_note": freq_compare_note,
        "params": {
            "swift_bank_fee": safe_swift_bank,
            "swift_intermediary_fee": safe_swift_inter,
            "swift_fx_markup": safe_swift_markup,
            "card_fx_fee": safe_card_fee,
            "card_cashback": safe_card_cb,
            "card_school_surcharge": safe_card_surcharge,
            "card_scheme_spread": safe_card_scheme,
            "platform_spread": safe_platform_spread,
            "local_cash_spread": safe_local_spread,
            "local_misc_fee": safe_local_misc,
        },
    }


def _fmt_signed_twd(amount: int) -> str:
    if amount > 0:
        return f"+NT$ {amount:,}"
    if amount < 0:
        return f"-NT$ {-amount:,}"
    return "NT$ 0"


def register_remittance_tool_route(
    router: APIRouter,
    *,
    settings: Any,
    render_tool_page: Callable[..., HTMLResponse],
    render_switcher: Callable[[str], str],
    safe_json_block: Callable[[str, Any], str],
    cache_coord: ToolsDataCacheCoordinator,
) -> None:
    html_cache = cache_coord.html_cache

    def _html_key(route_name: str, params: tuple[Any, ...] = ()) -> tuple[Any, ...]:
        return cache_coord.html_key(route_name, params)

    @router.api_route(REMITTANCE_TOOL_PATH, methods=["GET", "HEAD"])
    def tool_housing_remittance_calculator(
        currency: str = Query(default="EUR"),
        amount: float | None = Query(default=None, ge=10.0, le=50_000_000.0),
        frequency: str = Query(default="lump_sum"),
        rate: float | None = Query(default=None, ge=0.0001, le=1000.0),
        swift_bank_fee: float = Query(default=600.0, ge=0.0, le=10000.0),
        swift_intermediary_fee: float = Query(default=800.0, ge=0.0, le=10000.0),
        swift_fx_markup: float = Query(default=0.35, ge=0.0, le=10.0),
        card_fx_fee: float = Query(default=1.5, ge=0.0, le=10.0),
        card_cashback: float = Query(default=2.0, ge=0.0, le=15.0),
        card_school_surcharge: float = Query(default=0.0, ge=0.0, le=10.0),
        platform_spread: float = Query(default=2.5, ge=0.0, le=15.0),
        local_cash_spread: float = Query(default=0.8, ge=0.0, le=10.0),
        local_misc_fee: float = Query(default=300.0, ge=0.0, le=10000.0),
    ) -> HTMLResponse:
        cache_key = _html_key(
            "housing_remittance",
            (
                currency.strip().upper(),
                round(amount, 2) if amount is not None else None,
                frequency.strip().lower(),
                round(rate, 4) if rate is not None else None,
                round(swift_bank_fee, 1),
                round(swift_intermediary_fee, 1),
                round(swift_fx_markup, 2),
                round(card_fx_fee, 2),
                round(card_cashback, 2),
                round(card_school_surcharge, 2),
                round(platform_spread, 2),
                round(local_cash_spread, 2),
                round(local_misc_fee, 1),
            ),
        )
        return html_cache.get_or_build(
            cache_key,
            lambda: _render_tool_housing_remittance(
                currency=currency,
                amount=amount,
                frequency=frequency,
                rate=rate,
                swift_bank_fee=swift_bank_fee,
                swift_intermediary_fee=swift_intermediary_fee,
                swift_fx_markup=swift_fx_markup,
                card_fx_fee=card_fx_fee,
                card_cashback=card_cashback,
                card_school_surcharge=card_school_surcharge,
                platform_spread=platform_spread,
                local_cash_spread=local_cash_spread,
                local_misc_fee=local_misc_fee,
            ),
        )

    def _render_tool_housing_remittance(
        *,
        currency: str,
        amount: float | None,
        frequency: str,
        rate: float | None,
        swift_bank_fee: float,
        swift_intermediary_fee: float,
        swift_fx_markup: float,
        card_fx_fee: float,
        card_cashback: float,
        card_school_surcharge: float,
        platform_spread: float,
        local_cash_spread: float,
        local_misc_fee: float,
    ) -> HTMLResponse:
        spec: PageMetaSpec = WAVE1_SPECS[REMITTANCE_TOOL_PATH]
        res = calculate_housing_remittance(
            currency=currency,
            amount=amount,
            frequency=frequency,
            rate=rate,
            swift_bank_fee=swift_bank_fee,
            swift_intermediary_fee=swift_intermediary_fee,
            swift_fx_markup=swift_fx_markup,
            card_fx_fee=card_fx_fee,
            card_cashback=card_cashback,
            card_school_surcharge=card_school_surcharge,
            platform_spread=platform_spread,
            local_cash_spread=local_cash_spread,
            local_misc_fee=local_misc_fee,
        )

        fx_bundle = fx_reference().get("rates", {})
        js_presets = {
            "usd_rate": round(float(fx_bundle.get("USD", 31.9949)), 4),
            "fx_date": res["fx_date"],
            "currencies": {
                k: {
                    "short": v["short"],
                    "default_amount": v["default_amount"],
                    "bundled_rate": round(float(fx_bundle.get(k, v["fallback_rate"])), 4),
                    "sample_note": v["sample_note"],
                }
                for k, v in REMITTANCE_CURRENCIES.items()
            },
            "frequencies": {k: {"label": lbl, "payments": cnt} for k, lbl, cnt in REMITTANCE_FREQUENCY_OPTIONS},
        }

        cur_opts = "".join(
            f'<option value="{k}"{" selected" if res["currency"] == k else ""}>{escape(v["name"])}</option>'
            for k, v in REMITTANCE_CURRENCIES.items()
        )
        freq_opts = "".join(
            f'<option value="{k}"{" selected" if res["frequency"] == k else ""}>{escape(lbl)}</option>'
            for k, lbl, _ in REMITTANCE_FREQUENCY_OPTIONS
        )

        lowest_id = res["lowest_channel"]["id"]
        channel_rows = ""
        for ch in res["channels"]:
            row_cls = ' class="uw-row-highlight"' if ch["id"] == lowest_id else ""
            badge = '<span class="uw-tag-ok">估算成本較低</span>' if ch["id"] == lowest_id else ""
            channel_rows += (
                f'<tr{row_cls} data-remit-ch="{escape(ch["id"])}">'
                f'<th scope="row"><strong>{escape(ch["name"])}</strong> {badge}'
                f'<div class="uw-cell-sub">{escape(ch["best_for"])}</div></th>'
                f'<td>{ch["effective_rate"]:g}<div class="uw-cell-sub">{escape(ch["spread_note"])}</div></td>'
                f'<td>{escape(ch["fee_breakdown"])}</td>'
                f'<td><strong>NT$ {ch["total_twd"]:,}</strong></td>'
                f'<td><strong>{_fmt_signed_twd(ch["hidden_cost_twd"])}</strong>'
                f'<div class="uw-cell-sub">{"+" if ch["hidden_cost_pct"] > 0 else ""}{ch["hidden_cost_pct"]:g}%</div></td>'
                f"</tr>"
            )

        fraud_rows = ""
        for idx, item in enumerate(HOUSING_FRAUD_CHECKLIST, 1):
            fraud_rows += (
                f'<tr data-fraud-id="{escape(item["id"])}">'
                f'<td><input type="checkbox" class="uw-ck-box uw-fraud-box" value="{escape(item["id"])}" '
                f'aria-label="已核對第 {idx} 項：{escape(item["title"])}"></td>'
                f'<th scope="row">{idx}. {escape(item["title"])}</th>'
                f'<td>{escape(item["detail"])}</td>'
                f"</tr>"
            )

        sample_comp_rows = ""
        for sample_cur, sample_amt, sample_scene in (
            ("EUR", 2400.0, "歐陸校內宿舍一學期＋押金"),
            ("USD", 3200.0, "美國宿舍與保險帳單"),
            ("JPY", 350000.0, "日本國際寮初期入居費"),
            ("KRW", 2500000.0, "韓國宿舍與保證金"),
            ("GBP", 2800.0, "英國學生公寓一學期"),
        ):
            s_lump = calculate_housing_remittance(currency=sample_cur, amount=sample_amt, frequency="lump_sum")
            s_monthly = calculate_housing_remittance(currency=sample_cur, amount=sample_amt, frequency="monthly_5")
            ch_by = {c["id"]: c for c in s_lump["channels"]}
            m_swift = next(c for c in s_monthly["channels"] if c["id"] == "swift")
            sample_comp_rows += (
                f"<tr><th scope='row'>{sample_cur} {sample_amt:,.0f}<div class='uw-cell-sub'>{escape(sample_scene)}</div></th>"
                f"<td>NT$ {ch_by['swift']['total_twd']:,}</td>"
                f"<td>NT$ {m_swift['total_twd']:,}</td>"
                f"<td>NT$ {ch_by['card']['total_twd']:,}</td>"
                f"<td>NT$ {ch_by['platform']['total_twd']:,}</td>"
                f"<td>NT$ {ch_by['local']['total_twd']:,}</td></tr>"
            )

        ch_summary_lines = "｜".join(
            f"{c['short_name']} NT$ {c['total_twd']:,}（隱形成本 {_fmt_signed_twd(c['hidden_cost_twd'])}）"
            for c in res["channels"]
        )
        plain_share = (
            f"・匯款條件：{res['currency']} {res['amount']:,.0f}（{res['frequency_label']}，基準匯率 {res['rate']:g}）\n"
            f"・4 管道實付估算：{ch_summary_lines}\n"
            f"・本次估算實付較低：{res['lowest_channel']['short_name']} NT$ {res['lowest_channel']['total_twd']:,}（與最高管道差額 NT$ {res['spread_twd']:,}）\n"
            f"・匯率與手續費均為參考估算，實際以各銀行及學校最新公告為準。"
        )
        md_share = (
            f"試算 {res['currency']} {res['amount']:,.0f}（{res['frequency_label']}）："
            f"估算較低為 **{res['lowest_channel']['short_name']} NT$ {res['lowest_channel']['total_twd']:,}**，"
            f"最高與最低管道差額 **NT$ {res['spread_twd']:,}**（{res['freq_compare_label']} NT$ {res['freq_swift_delta_twd']:,}）。"
        )
        copy_full_text = (
            f"【UniWay 交換住宿費跨國匯款試算】{res['currency']} {res['amount']:,.0f}（{res['frequency_label']}）\n"
            + "\n".join(
                f"・{c['short_name']}：實付 NT$ {c['total_twd']:,}（隱形成本 {_fmt_signed_twd(c['hidden_cost_twd'])}，{c['fee_breakdown']}）"
                for c in res["channels"]
            )
            + f"\n・最高與最低管道差額：NT$ {res['spread_twd']:,}｜{res['freq_compare_label']}：NT$ {res['freq_swift_delta_twd']:,}\n"
            + f"・試算工具：{settings.origin}{spec.path}（匯率與手續費為估算參考值，實際以各銀行公告為準；{MANDATORY_DISCLAIMER}）"
        )

        p = res["params"]
        body = f"""<h1>{escape(spec.h1)}</h1>
{render_switcher(spec.path)}
{render_core_summary_and_citation_box(settings.origin, spec, checked_date=res['fx_date'])}
{safe_json_block("uw-remit-presets", js_presets)}

<section class="uw-tool-card" aria-labelledby="remit-calc-heading">
  <div class="uw-tool-header">
    <h2 id="remit-calc-heading">輸入住宿費金額即時比較 4 大付款管道</h2>
    <div class="uw-btn-group">
      <button type="button" class="uw-btn uw-btn-sm uw-btn-outline" data-copy-target="remit-summary-copy">複製試算明細</button>
      <button type="button" class="uw-btn uw-btn-sm uw-btn-outline" data-copy-share-url>複製試算連結</button>
    </div>
  </div>

  <form method="get" action="{REMITTANCE_TOOL_PATH}" class="uw-form-grid" data-tool-form="housing-remittance">
    <label class="uw-field">
      <span>匯款幣別</span>
      <select name="currency" id="remit-currency">{cur_opts}</select>
    </label>
    <label class="uw-field">
      <span>預計匯款外幣總額</span>
      <input type="number" name="amount" id="remit-amount" value="{res['amount']:g}" min="10" max="50000000" step="any">
    </label>
    <label class="uw-field">
      <span>繳費頻次（一次繳清 vs 分月繳）</span>
      <select name="frequency" id="remit-frequency">{freq_opts}</select>
    </label>
    <label class="uw-field">
      <span>基準參考匯率（台幣／1 外幣）</span>
      <input type="number" name="rate" id="remit-rate" value="{res['rate']:g}" min="0.0001" max="1000" step="0.0001">
    </label>

    <details class="uw-inline-drawer">
      <summary>自訂各銀行電匯費、海外刷卡回饋與第三方平台匯差</summary>
      <div class="uw-inline-drawer-grid">
        <label class="uw-field">
          <span>銀行電匯手續費＋郵電費（NT$／筆）</span>
          <input type="number" name="swift_bank_fee" id="remit-swift-bank" value="{p['swift_bank_fee']:g}" min="0" max="10000" step="50">
        </label>
        <label class="uw-field">
          <span>中轉行／全額到匯 OUR 費（NT$／筆）</span>
          <input type="number" name="swift_intermediary_fee" id="remit-swift-inter" value="{p['swift_intermediary_fee']:g}" min="0" max="10000" step="50">
        </label>
        <label class="uw-field">
          <span>銀行即期匯差估算（%）</span>
          <input type="number" name="swift_fx_markup" id="remit-swift-markup" value="{p['swift_fx_markup']:g}" min="0" max="10" step="0.05">
        </label>
        <label class="uw-field">
          <span>海外刷卡交易手續費（%）</span>
          <input type="number" name="card_fx_fee" id="remit-card-fee" value="{p['card_fx_fee']:g}" min="0" max="10" step="0.1">
        </label>
        <label class="uw-field">
          <span>信用卡海外現金回饋（%）</span>
          <input type="number" name="card_cashback" id="remit-card-cb" value="{p['card_cashback']:g}" min="0" max="15" step="0.1">
        </label>
        <label class="uw-field">
          <span>學校刷卡系統附加費（%）</span>
          <input type="number" name="card_school_surcharge" id="remit-card-surcharge" value="{p['card_school_surcharge']:g}" min="0" max="10" step="0.1">
        </label>
        <label class="uw-field">
          <span>Flywire 類平台匯差估算（%）</span>
          <input type="number" name="platform_spread" id="remit-platform-spread" value="{p['platform_spread']:g}" min="0" max="15" step="0.1">
        </label>
        <label class="uw-field">
          <span>現鈔買賣價差估算（%）</span>
          <input type="number" name="local_cash_spread" id="remit-local-spread" value="{p['local_cash_spread']:g}" min="0" max="10" step="0.1">
        </label>
        <label class="uw-field">
          <span>落地開戶／轉帳雜費（NT$）</span>
          <input type="number" name="local_misc_fee" id="remit-local-misc" value="{p['local_misc_fee']:g}" min="0" max="10000" step="50">
        </label>
      </div>
    </details>

    <div class="uw-form-actions uw-nojs-only">
      <button type="submit" class="uw-btn uw-btn-primary">計算 4 管道總成本</button>
    </div>
  </form>

  <div class="uw-kpi-grid" aria-live="polite">
    <div class="uw-kpi-box uw-kpi-highlight">
      <span class="uw-kpi-label">估算實付較低管道</span>
      <strong class="uw-kpi-value uw-kpi-value-sm" data-remit-out="lowest-name">{escape(res['lowest_channel']['short_name'])}</strong>
      <span class="uw-kpi-tag" data-remit-out="lowest-total">約 NT$ {res['lowest_channel']['total_twd']:,}（隱形成本 {_fmt_signed_twd(res['lowest_channel']['hidden_cost_twd'])}）</span>
    </div>
    <div class="uw-kpi-box">
      <span class="uw-kpi-label">最高與最低管道實付差額</span>
      <strong class="uw-kpi-value" data-remit-out="spread-twd">NT$ {res['spread_twd']:,}</strong>
      <span class="uw-kpi-tag" data-remit-out="highest-note">最高：{escape(res['highest_channel']['short_name'])} NT$ {res['highest_channel']['total_twd']:,}</span>
    </div>
    <div class="uw-kpi-box">
      <span class="uw-kpi-label" data-remit-out="freq-label">{escape(res['freq_compare_label'])}</span>
      <strong class="uw-kpi-value" data-remit-out="freq-delta">NT$ {res['freq_swift_delta_twd']:,}</strong>
      <span class="uw-kpi-tag" data-remit-out="freq-note">{escape(res['freq_compare_note'])}</span>
    </div>
    <div class="uw-kpi-box">
      <span class="uw-kpi-label">外幣本金折合台幣基準</span>
      <strong class="uw-kpi-value" data-remit-out="principal-twd">NT$ {res['principal_twd']:,}</strong>
      <span class="uw-kpi-tag" data-remit-out="principal-note">{res['currency']} {res['amount']:,.0f}（基準日 {escape(res['fx_date'])}）</span>
    </div>
  </div>

  <div class="uw-table-wrap" tabindex="0" role="region" aria-label="4 種海外住宿費繳費管道總成本與隱形成本對照表">
    <table class="uw-data-table" id="remit-compare-table">
      <caption class="uw-sr-only">台灣銀行電匯、海外刷卡、第三方繳費平台與落地現金四管道實付台幣總成本與隱形成本差額比較</caption>
      <thead>
        <tr>
          <th scope="col">付款管道與適用情境</th>
          <th scope="col">估算匯率／匯差</th>
          <th scope="col">手續費與回饋拆解</th>
          <th scope="col">實付台幣總成本</th>
          <th scope="col">隱形成本差額</th>
        </tr>
      </thead>
      <tbody id="remit-compare-tbody">{channel_rows}</tbody>
    </table>
  </div>

  <div class="uw-status-bar">
    <span><strong>參考聲明：</strong>匯率（基準日 {escape(res['fx_date'])}）與各管道手續費皆為估算參考值，實際費率、回饋上限與收款規定以各銀行及學校最新官方公告為準。</span>
    <span data-remit-out="sample-note">{escape(res['sample_note'])}</span>
  </div>
  <pre id="remit-summary-copy" class="uw-sr-only" aria-hidden="true">{escape(copy_full_text)}</pre>
</section>

<section class="uw-tool-card" aria-labelledby="remit-fraud-heading">
  <div class="uw-tool-header">
    <h2 id="remit-fraud-heading">跨國匯住宿費／押金防詐 5 項檢查表（已核對 <span id="remit-fraud-count">0</span> / 5 項）</h2>
    <button type="button" class="uw-btn uw-btn-sm uw-btn-outline" id="remit-fraud-reset">重設勾選</button>
  </div>
  <div class="uw-table-wrap" tabindex="0" role="region" aria-label="跨國匯住宿費與押金防詐五項檢查表">
    <table class="uw-data-table uw-checklist-table" id="remit-fraud-table">
      <caption class="uw-sr-only">海外交換住宿費與租屋押金防詐騙五項必檢清單</caption>
      <thead>
        <tr>
          <th scope="col">確認</th>
          <th scope="col">必檢防詐項目</th>
          <th scope="col">實務核對要點</th>
        </tr>
      </thead>
      <tbody>{fraud_rows}</tbody>
    </table>
  </div>
</section>

{render_share_citation_box(settings.origin, spec, checked_date=res['fx_date'], plain_summary=plain_share, markdown_summary=md_share)}

{render_related_links_section(spec.path)}

<div class="uw-drawers-stack">
  <details class="uw-drawer" data-geo-methodology>
    <summary>常見 5 幣別跨國住宿費 4 管道試算範例與計算公式</summary>
    <div class="uw-drawer-body">
      <ul class="uw-plain-list">
        <li><strong>銀行電匯（SWIFT OUR）：</strong>外幣金額 × 基準匯率 ×（1＋銀行即期價差）＋（銀行手續費與郵電費＋中轉行 OUR 費）× 匯款次數。</li>
        <li><strong>海外刷卡：</strong>外幣金額 × 基準匯率 ×（1＋卡組織價差）×（1＋國外交易手續費＋校方刷卡附加費－卡片海外回饋）。</li>
        <li><strong>第三方國際繳費平台（Flywire 類）：</strong>外幣金額 × 基準匯率 ×（1＋平台報價匯差估算），免額外中轉行扣費。</li>
        <li><strong>落地開戶／現金攜帶：</strong>外幣金額 × 基準匯率 ×（1＋現鈔買賣價差）＋落地開戶或當地轉帳雜費估算；攜帶等值逾 USD 10,000 現金進出海關須依法申報。</li>
      </ul>
      <div class="uw-table-wrap" tabindex="0" role="region" aria-label="常見五幣別跨國住宿費管道範例表">
        <table class="uw-data-table">
          <caption class="uw-sr-only">五種熱門交換幣別以預設費率試算之四管道實付台幣範例表</caption>
          <thead>
            <tr>
              <th scope="col">幣別與預設金額</th>
              <th scope="col">銀行電匯（1 次）</th>
              <th scope="col">銀行電匯（分 5 期）</th>
              <th scope="col">海外刷卡（2% 回饋）</th>
              <th scope="col">Flywire 類平台</th>
              <th scope="col">落地現金／開戶</th>
            </tr>
          </thead>
          <tbody>{sample_comp_rows}</tbody>
        </table>
      </div>
    </div>
  </details>
  {render_faq_section(FAQS_REMITTANCE)}
  {render_compliance_strip("本試算器採用參考匯率與常見銀行收費區間估算，實際匯率、電匯手續費、中轉行費與信用卡回饋條件以各銀行及學校最新官方公告為準。")}
</div>"""

        return render_tool_page(
            spec,
            body,
            [("首頁", "/"), ("交換免費工具", "/tools"), (spec.short_title, spec.path)],
            FAQS_REMITTANCE,
            date_modified=res["fx_date"],
        )

    cache_coord.register_warm_task(
        REMITTANCE_TOOL_PATH,
        lambda: tool_housing_remittance_calculator(
            "EUR", None, "lump_sum", None, 600.0, 800.0, 0.35, 1.5, 2.0, 0.0, 2.5, 0.8, 300.0
        ),
        fast=True,
    )
