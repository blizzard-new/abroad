"""Module 7 — 落地生存包 (Chronological Pre-Departure & Arrival Survival Pack).

Generates a date-anchored T-90 ~ D+14 checklist covering visa/residence,
insurance, eSIM/mobile, and banking/remittance using verified official
government/embassy URLs pulled from ``student_survival.py`` and
``seo_guides.py``.

Commercial partner offers (insurance, eSIM, remittance) are kept strictly
separated from official steps and carry mandatory affiliate transparency and
privacy disclosure fields.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from ..seo_guides import COUNTRIES as SEO_COUNTRIES
from ..student_survival import (
    FRANCE_ARRIVAL_URL,
    FRANCE_BANK_URL,
    FRANCE_HOUSING_URL,
    FRANCE_TRANSPORT_URL,
    FRANCE_VISA_URL,
    JAPAN_ACCOMMODATION_URL,
    JAPAN_CASHLESS_URL,
    JAPAN_IC_CARD_URL,
    JAPAN_IMMIGRATION_URL,
    JAPAN_LIVING_GUIDE_URL,
    KOREA_LIVING_GUIDE_URL,
    KOREA_RESIDENCE_URL,
    KOREA_TRANSPORT_CARD_URL,
    POLAND_ARRIVAL_URL,
    POLAND_LIVING_COST_URL,
    POLAND_RESIDENCE_URL,
    POLAND_TRANSPORT_URL,
    POLAND_VISA_URL,
    THAILAND_AIRPORT_TRANSPORT_URL,
    THAILAND_ED_VISA_URL,
    THAILAND_EVISA_URL,
    THAILAND_PAYMENT_URL,
    THAILAND_SIM_URL,
    VIETNAM_EVISA_URL,
    VIETNAM_ISB_LIFE_URL,
    VIETNAM_PAYMENT_URL,
    VIETNAM_STUDENT_TRANSPORT_URL,
)
from .store_b import (
    load_core_b_state,
    mutate_core_b_state,
    normalize_lookup_key,
    normalize_text,
    utc_now_iso,
)

AFFILIATE_DISCLOSURE_BADGE = "合作優惠｜含分潤"
AFFILIATE_DISCLOSURE_TEXT = (
    "透過本連結申辦，UniWay 可能獲得合作分潤，不影響你的價格；本站不向業者傳送你的個資。"
)
PARTNER_OFFERS_PRIVACY_URL = "/privacy#partner-offers"

# Verified official government URLs already audited in repo editorial / BOCA files.
BOCA_TRAVEL_PORTAL_URL = "https://www.boca.gov.tw/"
CANADA_ETA_URL = (
    "https://www.canada.ca/en/immigration-refugees-citizenship/services/visit-canada/eta/apply.html"
)
CANADA_STUDY_FINANCIAL_URL = (
    "https://www.canada.ca/en/immigration-refugees-citizenship/services/study-canada/"
    "study-permit/get-documents/financial-support.html"
)
CANADA_EDUCANADA_HOUSING_URL = (
    "https://educanada.ca/study-plan-etudes/before-avant/housing-logement.aspx?lang=eng"
)
AUSTRALIA_STUDENT_500_URL = (
    "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/student-500"
)
AUSTRALIA_LIVING_COSTS_URL = (
    "https://www.studyaustralia.gov.au/en/life-in-australia/living-and-education-costs"
)

SupportedCountrySlug = Literal[
    "japan",
    "germany",
    "korea",
    "france",
    "uk",
    "usa",
    "poland",
    "vietnam",
    "thailand",
    "canada",
    "australia",
    "netherlands",
    "other",
]

SUPPORTED_COUNTRY_SLUGS: tuple[SupportedCountrySlug, ...] = (
    "japan",
    "germany",
    "korea",
    "france",
    "uk",
    "usa",
    "poland",
    "vietnam",
    "thailand",
    "canada",
    "australia",
    "netherlands",
    "other",
)

SurvivalMilestone = Literal["T-90", "T-60", "T-30", "T-14", "T-7", "D+1", "D+14"]
SurvivalCategory = Literal["visa", "insurance", "esim", "banking"]
PartnerOfferCategory = Literal["insurance", "esim", "remittance"]

CATEGORY_LABELS: dict[SurvivalCategory, str] = {
    "visa": "簽證與居留",
    "insurance": "保險",
    "esim": "網卡與通訊",
    "banking": "開戶與跨國匯款",
}

OFFER_CATEGORY_LABELS: dict[PartnerOfferCategory, str] = {
    "insurance": "留學與海外醫療保險",
    "esim": "落地 eSIM 與跨境網卡",
    "remittance": "海外匯款與多幣別卡片",
}

MILESTONE_OFFSETS: dict[SurvivalMilestone, int] = {
    "T-90": -90,
    "T-60": -60,
    "T-30": -30,
    "T-14": -14,
    "T-7": -7,
    "D+1": 1,
    "D+14": 14,
}

_COUNTRY_ALIASES: dict[str, SupportedCountrySlug] = {
    "japan": "japan",
    "jp": "japan",
    "日本": "japan",
    "germany": "germany",
    "de": "germany",
    "德國": "germany",
    "korea": "korea",
    "southkorea": "korea",
    "kr": "korea",
    "韓國": "korea",
    "南韓": "korea",
    "france": "france",
    "fr": "france",
    "法國": "france",
    "uk": "uk",
    "gb": "uk",
    "unitedkingdom": "uk",
    "英國": "uk",
    "usa": "usa",
    "us": "usa",
    "unitedstates": "usa",
    "美國": "usa",
    "poland": "poland",
    "pl": "poland",
    "波蘭": "poland",
    "vietnam": "vietnam",
    "vn": "vietnam",
    "越南": "vietnam",
    "thailand": "thailand",
    "th": "thailand",
    "泰國": "thailand",
    "canada": "canada",
    "ca": "canada",
    "加拿大": "canada",
    "australia": "australia",
    "au": "australia",
    "澳洲": "australia",
    "澳大利亞": "australia",
    "netherlands": "netherlands",
    "nl": "netherlands",
    "荷蘭": "netherlands",
    "other": "other",
    "其他": "other",
}


class SurvivalOfficialSource(BaseModel):
    title: str
    url: str


class SurvivalTask(BaseModel):
    task_id: str
    milestone: SurvivalMilestone
    offset_days: int
    due_date: str
    category: SurvivalCategory
    category_label: str
    title: str
    detail: str
    official_links: list[SurvivalOfficialSource] = Field(default_factory=list)
    completed: bool = False
    completed_at: str | None = None


class SurvivalPartnerOffer(BaseModel):
    offer_id: str
    category: PartnerOfferCategory
    category_label: str
    title: str
    summary: str
    applicable_countries: list[str]
    offer_url: str
    is_affiliate: Literal[True] = True
    disclosure_badge: str = AFFILIATE_DISCLOSURE_BADGE
    disclosure_text: str = AFFILIATE_DISCLOSURE_TEXT
    privacy_policy_url: str = PARTNER_OFFERS_PRIVACY_URL


class SurvivalPackRequest(BaseModel):
    country_slug: str = Field(min_length=1, max_length=60)
    departure_date: date
    partner_school: str | None = Field(default=None, max_length=120)
    duration_months: int = Field(default=5, ge=1, le=24)

    @field_validator("country_slug", mode="before")
    @classmethod
    def _clean_slug(cls, value: Any) -> str:
        return normalize_text(str(value or ""))

    @field_validator("partner_school", mode="before")
    @classmethod
    def _clean_partner(cls, value: Any) -> str | None:
        cleaned = normalize_text(str(value or ""))
        return cleaned or None


class SurvivalPackResponse(BaseModel):
    country_slug: SupportedCountrySlug
    country_name_zh: str
    departure_date: str
    partner_school: str | None = None
    duration_months: int
    official_sources: list[SurvivalOfficialSource]
    tasks: list[SurvivalTask]
    completed_count: int
    total_tasks: int
    completion_percent: int
    partner_offers: list[SurvivalPartnerOffer]
    commercial_separation_notice: str


class SurvivalTaskToggleResult(BaseModel):
    user_id: str
    task_id: str
    completed: bool
    completed_at: str | None = None
    completed_task_ids: list[str]


def normalize_country_slug(raw_slug: str | None) -> SupportedCountrySlug:
    key = normalize_lookup_key(raw_slug)
    return _COUNTRY_ALIASES.get(key, "other")


def _seo_sources(seo_key: str) -> list[SurvivalOfficialSource]:
    entry = SEO_COUNTRIES.get(seo_key) or {}
    return [
        SurvivalOfficialSource(title=title, url=url)
        for title, url in entry.get("sources", [])
    ]


def _country_config(slug: SupportedCountrySlug) -> dict[str, Any]:
    if slug == "japan":
        visa_links = [
            SurvivalOfficialSource(
                title="Immigration and Student Visas | Study in Japan",
                url=JAPAN_IMMIGRATION_URL,
            ),
            *_seo_sources("japan"),
        ]
        life_links = [
            SurvivalOfficialSource(
                title="生活・就労ガイドブック | 日本出入國在留管理廳",
                url=JAPAN_LIVING_GUIDE_URL,
            ),
            SurvivalOfficialSource(
                title="Accommodation | Study in Japan",
                url=JAPAN_ACCOMMODATION_URL,
            ),
        ]
        pay_links = [
            SurvivalOfficialSource(
                title="Cashless Payments in Japan | JNTO",
                url=JAPAN_CASHLESS_URL,
            ),
            SurvivalOfficialSource(
                title="生活・就労ガイドブック | 日本出入國在留管理廳",
                url=JAPAN_LIVING_GUIDE_URL,
            ),
        ]
        transit_links = [
            SurvivalOfficialSource(
                title="IC Travel Cards | JNTO",
                url=JAPAN_IC_CARD_URL,
            ),
            SurvivalOfficialSource(
                title="生活・就労ガイドブック | 日本出入國在留管理廳",
                url=JAPAN_LIVING_GUIDE_URL,
            ),
        ]
        return {
            "name_zh": "日本",
            "currency": "日圓（JPY）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*visa_links, *life_links, *pay_links, *transit_links]),
            "T-90": (
                "visa",
                "確認日本在留資格認定證明書（COE）進度與留學簽證文件",
                "配合接待校繳交財力證明與入學資料以申請 COE；收到 COE 後向日本台灣交流協會辦理留學簽證，勿提前購買不可退機票。",
                visa_links,
            ),
            "T-60": (
                "banking",
                "確認日本交換生活費預算與海外提款／匯款設定",
                "依住宿城市編列日圓預算（含宿舍押金、初期家具與通勤費），向台灣發卡銀行開啟海外提款 PIN 碼與刷卡交易通知。",
                pay_links,
            ),
            "T-30": (
                "insurance",
                "投保海外醫療／旅平險並核對日本國民健康保險銜接",
                "確認抵達日本至加入當地國民健康保險（NHI）之間的空窗期保障，以及接待校是否要求特定意外與賠償責任險。",
                life_links,
            ),
            "T-14": (
                "esim",
                "準備落地 eSIM／預付 SIM 並保留台灣簡訊門號",
                "確認手機無電信鎖；出發前備妥前 14 天可立即連線的日本 eSIM，並保留台灣原門號收取銀行 OTP 驗證碼。",
                life_links,
            ),
            "T-7": (
                "banking",
                "準備日圓現鈔、雙實體卡與離線紙本證件備份",
                "日本部分校舍、餐廳與 IC 卡初購仍需日圓現金；攜帶兩張分開保管的海外可用卡片與 COE／入學許可影本。",
                pay_links,
            ),
            "D+1": (
                "esim",
                "啟用日本落地網路並購買當地適用 IC 交通卡（Suica／PASMO／ICOCA）",
                "抵達機場即啟用 eSIM 聯繫宿舍／接待人，依通勤地區購買實體或手機版 IC 卡，並保留日圓零錢備用。",
                transit_links,
            ),
            "D+14": (
                "visa",
                "於入住後 14 天內完成市區町村住民登記、國民健康保險與開戶諮詢",
                "停留超過 3 個月取得在留卡者，確定住址後原則上須於 14 天內至區役所／市役所完成住址登錄與健保加保，再依校方指引辦理日本銀行帳戶。",
                visa_links,
            ),
        }

    if slug == "germany":
        de_links = _seo_sources("germany")
        return {
            "name_zh": "德國",
            "currency": "歐元（EUR）",
            "is_schengen": True,
            "official_sources": de_links,
            "T-90": (
                "visa",
                "預約德國在台協會（德國學生簽證）並備齊入學許可與財力方案",
                "德國長期交換簽證審核與預約名額緊俏，收到錄取通知後立即核對德國外交部規定並預約送件。",
                de_links,
            ),
            "T-60": (
                "banking",
                "申辦德國限制提領帳戶（Blocked Account / Sperrkonto）與跨國匯款",
                "依當年度德國官方公告之月生活費財力門檻完成限制提領帳戶開立與國際電匯，並保留入帳確認函供簽證使用。",
                de_links,
            ),
            "T-30": (
                "insurance",
                "投保符合申根規定之入境醫療險並銜接德國公立學生健康保險",
                "德國大學註冊通常要求出示德國法定公保（或官方豁免證明），入境初期另須準備涵蓋過渡期之申根醫療旅遊險。",
                de_links,
            ),
            "T-14": (
                "esim",
                "準備歐洲跨境 eSIM 並確認台灣原門號可收簡訊",
                "確認手機已解鎖且支援 eSIM；先備妥可跨歐盟國家使用的初期方案，落地後再評估當地預付門號。",
                de_links,
            ),
            "T-7": (
                "banking",
                "換匯歐元小額現鈔、測試海外刷卡與備妥紙本租約／入學許可",
                "德國部分小店與自助投幣設備仍使用歐元現金或 Girocard；分開保管兩張實體國際卡與紙本保險／財力證明。",
                de_links,
            ),
            "D+1": (
                "esim",
                "啟用歐洲落地網路並確認宿舍報到與學期交通票（Semesterticket）",
                "落地後以 eSIM 導航前往宿舍領鑰匙，並依接待校國際處指示確認註冊費繳納與學期大眾運輸票啟用方式。",
                de_links,
            ),
            "D+14": (
                "visa",
                "完成德國戶籍登記（Anmeldung）、啟用本地帳戶與確認居留效期",
                "入住後盡速預約市政廳（Bürgeramt）辦理住址入籍登記（需房東居住證明 Wohnungsgeberbestätigung），作為解凍帳戶與銀行開戶必備文件。",
                de_links,
            ),
        }

    if slug == "korea":
        kr_visa = [
            SurvivalOfficialSource(
                title="Residence and Stay Information | Study in Korea",
                url=KOREA_RESIDENCE_URL,
            ),
            *_seo_sources("south-korea"),
        ]
        kr_life = [
            SurvivalOfficialSource(
                title="Living and Housing in Korea | Study in Korea",
                url=KOREA_LIVING_GUIDE_URL,
            )
        ]
        kr_transit = [
            SurvivalOfficialSource(
                title="Transportation Cards | VISITKOREA",
                url=KOREA_TRANSPORT_CARD_URL,
            )
        ]
        return {
            "name_zh": "韓國",
            "currency": "韓元（KRW）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*kr_visa, *kr_life, *kr_transit]),
            "T-90": (
                "visa",
                "取得標準入學許可書並申請韓國留學交換簽證（D-2-6）",
                "收到韓國接待校核發之標準入學許可書後，依 Korea Visa Portal 與駐台北韓國代表部規定備齊財力、在學與體檢（如需）文件送件。",
                kr_visa,
            ),
            "T-60": (
                "banking",
                "估算韓元住宿押金與設定台灣銀行海外提款／跨國匯款",
                "確認校內宿舍繳費期限與校外租屋保證金需求，開啟台灣帳戶海外 ATM 提款與雙重認證設定。",
                kr_life,
            ),
            "T-30": (
                "insurance",
                "投保海外醫療旅平險並核對韓國國民健康保險與校方團保",
                "確認接待校是否統一投保外籍生保險，並為入境至完成外國人登錄前之過渡期間準備海外醫療與意外保障。",
                kr_life,
            ),
            "T-14": (
                "esim",
                "準備落地 eSIM／護照預付 SIM 並保留台灣驗證碼門號",
                "Study in Korea 指南提醒：取得外國人登錄證前可先以護照辦預付方案，收到登錄證後再評估轉可實名認證門號。",
                kr_life,
            ),
            "T-7": (
                "banking",
                "備妥韓元現鈔、開啟雙張實體國際卡並下載離線韓文地址",
                "保留少量韓元現鈔應付交通卡儲值與初期開支，將宿舍韓文地址與接待校電話存於離線筆記。",
                kr_life,
            ),
            "D+1": (
                "esim",
                "啟用韓國落地網路並於便利商店購買加值 T-money／EZL 交通卡",
                "抵達仁川／金浦或釜山機場後立即啟用網路聯繫宿舍，購買預付交通卡並以韓元現金加值。",
                kr_transit,
            ),
            "D+14": (
                "visa",
                "預約辦理韓國外國人登錄證（ARC）並向校方詢問推薦開戶分行",
                "預計停留超過 90 天者須於入境 90 天內完成外國人登錄；抵達後前兩週盡快跟隨學校團體辦理或預約出入境事務所，完成後即可辦理本地帳戶與實名門號。",
                kr_visa,
            ),
        }

    if slug == "france":
        fr_visa = [
            SurvivalOfficialSource(
                title="Long-stay Student Visa (VLS-TS) | Campus France",
                url=FRANCE_VISA_URL,
            ),
            *_seo_sources("france"),
        ]
        fr_arrival = [
            SurvivalOfficialSource(
                title="Checklist: Prepare Your Arrival in France | Campus France",
                url=FRANCE_ARRIVAL_URL,
            ),
            SurvivalOfficialSource(
                title="Student Housing in France | Campus France",
                url=FRANCE_HOUSING_URL,
            ),
        ]
        fr_bank = [
            SurvivalOfficialSource(
                title="Getting a Bank Account | Campus France",
                url=FRANCE_BANK_URL,
            )
        ]
        fr_transit = [
            SurvivalOfficialSource(
                title="Getting Around Every Day in France | Campus France",
                url=FRANCE_TRANSPORT_URL,
            )
        ]
        return {
            "name_zh": "法國",
            "currency": "歐元（EUR）",
            "is_schengen": True,
            "official_sources": _dedupe_sources([*fr_visa, *fr_arrival, *fr_bank, *fr_transit]),
            "T-90": (
                "visa",
                "完成法國教育中心（Campus France）程序與長期學生簽證（VLS-TS）申請",
                "依序完成 Campus France Taiwan 線上建檔、面談與 France-Visas 送件，並核對英文財力證明與入學許可文件。",
                fr_visa,
            ),
            "T-60": (
                "banking",
                "規劃歐元生活費、CROUS／租屋押金與跨境匯款方式",
                "預留房租押金與抵達首月生活費（CAF 房補審核需時且不應預先扣抵預算），設定台灣卡片海外交易權限。",
                fr_bank,
            ),
            "T-30": (
                "insurance",
                "投保海外醫療／申根保險並預查法國住宅責任險（Assurance Habitation）",
                "法國入住宿舍或租屋通常須購買住宅保險，行前先投保涵蓋歐洲醫療救援與過渡期的海外醫療險。",
                fr_arrival,
            ),
            "T-14": (
                "esim",
                "準備法國／歐洲短期 eSIM 並保留台灣收驗證碼門號",
                "先備妥落地即可連網的短期 eSIM，等抵達法國取得住址與本地銀行資料後再比較當地月租方案。",
                fr_arrival,
            ),
            "T-7": (
                "banking",
                "準備歐元現金、雙實體信用卡並備份法文住址與錄取文件",
                "攜帶兩張分開放置的實體晶片信用卡（確認已設定 4 位數 PIN 碼）與紙本保險、住宿證明。",
                fr_bank,
            ),
            "D+1": (
                "esim",
                "啟用落地網路、完成宿舍入住點交並確認城市學生交通卡",
                "先買單程票到校報到，取得學生證後再依所在城市（巴黎 Navigo 或外省系統）申辦學生月票。",
                fr_transit,
            ),
            "D+14": (
                "visa",
                "線上完成 VLS-TS 簽證驗證（ANEF）並預約法國銀行開戶",
                "持 VLS-TS 學生簽證者入境後須於 3 個月內線上驗證；抵法兩週內盡快確認住址證明、完成驗證並向校方推薦分行預約開戶。",
                [*fr_visa, *fr_bank],
            ),
        }

    if slug == "uk":
        uk_links = _seo_sources("united-kingdom")
        return {
            "name_zh": "英國",
            "currency": "英鎊（GBP）",
            "is_schengen": False,
            "official_sources": uk_links,
            "T-90": (
                "visa",
                "確認停留長度對應之英國入境規範（6 個月內 ETA／免簽 vs 超過 6 個月 Student Visa）",
                "透過 GOV.UK 確認最新英國電子旅行授權（ETA）或超過 6 個月交換所需之 CAS 與 Student Visa 申請流程。",
                uk_links,
            ),
            "T-60": (
                "banking",
                "規劃英鎊學期住宿預算與跨國匯款／多幣別卡片",
                "倫敦與英格蘭中北部／蘇格蘭房租差距大；確認宿舍押金繳費方式與海外跨行匯款手續費。",
                uk_links,
            ),
            "T-30": (
                "insurance",
                "投保完整海外醫療險（短期交換無 IHS 涵蓋者尤須足額投保）",
                "單學期不超過 6 個月免簽入境者通常未繳納英國健保附加費（IHS），行前務必投保含門診、住院與醫療轉送之海外醫療險。",
                uk_links,
            ),
            "T-14": (
                "esim",
                "準備英國落地 eSIM／SIM 並保留台灣簡訊門號",
                "確認手機已解鎖；先開通初期英國 eSIM 方便入境查驗與報到導航，再視需求轉當地預付月租方案。",
                uk_links,
            ),
            "T-7": (
                "banking",
                "準備感應式國際信用卡（Contactless）與少量英鎊現金",
                "英國大眾運輸與校園多採無現金感應支付；準備兩張開啟海外交易的感應實體卡並測試 Apple Pay／Google Pay。",
                uk_links,
            ),
            "D+1": (
                "esim",
                "啟用英國行動網路並辦理大學報到與學生鐵路卡（16-25 Railcard）評估",
                "抵達機場即啟用 eSIM 確認接機或火車轉乘，完成校內報到後可核對當地公車／地鐵學生優惠。",
                uk_links,
            ),
            "D+14": (
                "visa",
                "完成英國大學在學報到核驗、GP 家庭醫師註冊與本地帳戶申請",
                "依接待校指示完成入學身分核驗（Right to Study check），憑校方在學信（Bank Letter）評估申辦本地數位或實體銀行帳戶。",
                uk_links,
            ),
        }

    if slug == "usa":
        us_links = _seo_sources("united-states")
        return {
            "name_zh": "美國",
            "currency": "美元（USD）",
            "is_schengen": False,
            "official_sources": us_links,
            "T-90": (
                "visa",
                "取得 DS-2019、繳納 SEVIS I-901 費用並預約 AIT J-1 簽證面談",
                "收到美國接待校核發的 DS-2019 後，填寫 DS-160、繳交 SEVIS 費並預約美國在台協會（AIT）面談；未獲簽證前勿買不可退機票。",
                us_links,
            ),
            "T-60": (
                "banking",
                "備妥英文財力證明並規劃美元匯款與校內住宿／餐食預算",
                "確認美國大學宿舍與 Meal Plan 繳費期限，提前安排低手續費的美元跨境匯款或多幣別提款卡。",
                us_links,
            ),
            "T-30": (
                "insurance",
                "核對美國 J-1 強制醫療保險標準（或校方團體保險／豁免截止日）",
                "J-1 訪問學者簽證有法定最低醫療與醫療後送保額門檻，務必核對接待校是否強制加保校方健保或接受合規外部保單豁免。",
                us_links,
            ),
            "T-14": (
                "esim",
                "準備美國落地 eSIM（含通話／簡訊評估）並保留台灣 OTP 門號",
                "確認手機頻段相容美國電信商且已解鎖；先準備可落地啟用的美國 eSIM，以利聯繫宿舍與叫車服務。",
                us_links,
            ),
            "T-7": (
                "banking",
                "備妥雙張實體信用卡、少量美元現鈔與紙本 DS-2019／I-901 收據",
                "入境美國海關時須隨身手提護照、J-1 簽證、親簽 DS-2019、SEVIS 繳費收據與入學信，切勿放入託運行李。",
                us_links,
            ),
            "D+1": (
                "esim",
                "啟用美國行動網路、下載 I-94 入境紀錄並確認校區報到交通",
                "入境後立即連網聯繫宿舍或接機窗口，並於 CBP 官網下載最新電子 I-94 紀錄供校方報到查核。",
                us_links,
            ),
            "D+14": (
                "visa",
                "完成美國國際學生辦公室 SEVIS Check-in 與校園附近銀行開戶",
                "抵達美國後須依校方期限完成 J-1 SEVIS 報到驗證（以免簽證失效），並帶護照、DS-2019、I-94 與住址信件評估開立美國支票帳戶。",
                us_links,
            ),
        }

    if slug == "poland":
        pl_visa = [
            SurvivalOfficialSource(title="Visa and Application | Study in Poland", url=POLAND_VISA_URL),
            SurvivalOfficialSource(
                title="Temporary Residence Permit for Studies | Office for Foreigners",
                url=POLAND_RESIDENCE_URL,
            ),
        ]
        pl_life = [
            SurvivalOfficialSource(
                title="How to Apply and Prepare for Poland | Study in Poland",
                url=POLAND_ARRIVAL_URL,
            ),
            SurvivalOfficialSource(
                title="Cost of Living in Poland | Study in Poland",
                url=POLAND_LIVING_COST_URL,
            ),
        ]
        pl_transit = [
            SurvivalOfficialSource(title="Transportation | Study in Poland", url=POLAND_TRANSPORT_URL)
        ]
        return {
            "name_zh": "波蘭",
            "currency": "波蘭茲羅提（PLN）",
            "is_schengen": True,
            "official_sources": _dedupe_sources([*pl_visa, *pl_life, *pl_transit]),
            "T-90": (
                "visa",
                "確認波蘭學生簽證類別（D 類長期簽證）並預約駐台辦事處送件",
                "依波蘭官方留學入口與波蘭台北辦事處規範，備妥入學許可、住宿證明、財力與保險文件提前送件。",
                pl_visa,
            ),
            "T-60": (
                "banking",
                "規劃波蘭茲羅提生活費預算與跨國卡片／歐元轉匯設定",
                "參考 Study in Poland 城市生活費指南（華沙、克拉科夫與其他城市差異明顯），確認台灣銀行卡片已開通歐洲海外交易。",
                pl_life,
            ),
            "T-30": (
                "insurance",
                "投保符合波蘭簽證與申根規定之海外醫療保險",
                "核對波蘭簽證對海外醫療與遣返保額之最低要求，並保存英文版投保證明供簽證與校方查核。",
                pl_life,
            ),
            "T-14": (
                "esim",
                "準備歐洲 eSIM 並確認抵波後實名制本地 SIM 申辦方式",
                "確認手機已解鎖並保留台灣驗證碼門號；波蘭本地預付卡須持護照實名登記，初期先用短期 eSIM 銜接。",
                pl_life,
            ),
            "T-7": (
                "banking",
                "準備少量波蘭茲羅提／歐元備援現金與雙張海外實體卡",
                "交通售票機、小店或系統異常時仍需茲羅提備援，切勿只依賴單一支付工具。",
                pl_life,
            ),
            "D+1": (
                "esim",
                "啟用落地網路、保存波蘭文宿舍地址並確認所在城市交通票證",
                "華沙、克拉科夫、波茲南與弗羅茨瓦夫票證各自獨立；尚未領到波蘭學生證前先買一般單程票。",
                pl_transit,
            ),
            "D+14": (
                "visa",
                "核對簽證效期與暫時居留需求，並完成學生證與本地銀行確認",
                "抵波後向接待校確認交換長度是否須在簽證到期前申請暫時居留（Temporary Residence Permit），以及本地開戶所需文件。",
                pl_visa,
            ),
        }

    if slug == "vietnam":
        vn_visa = [
            SurvivalOfficialSource(title="Viet Nam E-Visa | Immigration Department", url=VIETNAM_EVISA_URL)
        ]
        vn_life = [
            SurvivalOfficialSource(title="International Students | UEH-ISB", url=VIETNAM_ISB_LIFE_URL)
        ]
        vn_pay = [
            SurvivalOfficialSource(
                title="Bank Card Information | State Bank of Vietnam",
                url=VIETNAM_PAYMENT_URL,
            )
        ]
        vn_transit = [
            SurvivalOfficialSource(
                title="Student Public Transport Discounts | HCMC Dept. of Justice",
                url=VIETNAM_STUDENT_TRANSPORT_URL,
            )
        ]
        return {
            "name_zh": "越南",
            "currency": "越南盾（VND）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*vn_visa, *vn_life, *vn_pay, *vn_transit]),
            "T-90": (
                "visa",
                "與接待校確認越南就學簽證（DH）邀請核准函與入境口岸",
                "切勿直接將一般觀光電子簽證視為交換生就學文件；出發前先由接待校確認適用簽證類別與核准函時程。",
                vn_visa,
            ),
            "T-60": (
                "banking",
                "確認海外提款卡、雙實體卡配置與交換期間越南盾預算",
                "確認兩張不同銀行實體卡已開啟海外交易與即時推播通知，並預查住宿押金與日常開銷支付方式。",
                vn_pay,
            ),
            "T-30": (
                "insurance",
                "投保含海外門診、住院與緊急醫療轉送之留學／旅平險",
                "確認接待校對交換生強制保險之規定，並確認保單涵蓋整個交換學期與當地醫療院所理賠流程。",
                vn_life,
            ),
            "T-14": (
                "esim",
                "準備越南落地短期 eSIM 並確認手機解鎖與台灣簡訊門號",
                "先備妥落地即可連網的短期 eSIM 供機場聯絡與叫車，抵達後再至電信商正式門市持護照實名申辦本地門號。",
                vn_life,
            ),
            "T-7": (
                "banking",
                "準備小額越南盾現鈔、雙實體卡與熱帶氣候／藥品行李核對",
                "越南國家銀行提醒保護卡片 PIN 碼並啟用交易通知；抵達初期保留越南盾現金，不在來路不明處換匯。",
                [*vn_pay, *vn_life],
            ),
            "D+1": (
                "esim",
                "啟用落地網路、保存宿舍越南文地址並核對通勤路線",
                "先用落地網路聯繫接待窗口與合規叫車服務；胡志明市與河內交通系統不同，待領學生證後再查學生票優惠。",
                vn_transit,
            ),
            "D+14": (
                "visa",
                "確認宿舍／房東已完成外國人住宿登記並核對簽證停留效期",
                "入住後立即確認宿舍櫃檯或房東已依規定辦理暫住登記，並向接待校確認是否需要本地銀行帳戶及應備文件。",
                [*vn_visa, *vn_pay],
            ),
        }

    if slug == "thailand":
        th_visa = [
            SurvivalOfficialSource(title="Thailand E-Visa | Ministry of Foreign Affairs", url=THAILAND_EVISA_URL),
            SurvivalOfficialSource(title="Non-Immigrant ED and ED Plus Visa | Royal Thai Embassy", url=THAILAND_ED_VISA_URL),
        ]
        th_sim = [
            SurvivalOfficialSource(title="Foreign SIM Registration Measures | NBTC Thailand", url=THAILAND_SIM_URL)
        ]
        th_pay = [
            SurvivalOfficialSource(title="Card Fraud and ATM Safety | Bank of Thailand", url=THAILAND_PAYMENT_URL)
        ]
        th_transit = [
            SurvivalOfficialSource(
                title="Transportation To and From Suvarnabhumi Airport | AOT",
                url=THAILAND_AIRPORT_TRANSPORT_URL,
            )
        ]
        return {
            "name_zh": "泰國",
            "currency": "泰銖（THB）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*th_visa, *th_sim, *th_pay, *th_transit]),
            "T-90": (
                "visa",
                "等待接待校核發簽證文件並申請泰國 Non-Immigrant ED 電子簽證",
                "透過泰國外交部官方 E-Visa 入口依駐台辦事處指示送件，並提前確認交換期間若需離境旅遊的 Re-entry Permit 規定。",
                th_visa,
            ),
            "T-60": (
                "banking",
                "規劃泰銖學期預算、海外提款限額與雙張實體卡備援",
                "確認台灣卡片海外 ATM 提款設定與交易通知，並留意泰國銀行（BOT）提醒之 ATM 與刷卡防詐原則。",
                th_pay,
            ),
            "T-30": (
                "insurance",
                "投保符合接待校規定之海外醫療與意外傷害保險",
                "核對泰國接待校是否要求特定保額之英文保險證明，並確認保期涵蓋入境日至離境返台日。",
                th_visa,
            ),
            "T-14": (
                "esim",
                "準備落地短期 eSIM 並留意 NBTC 觀光 SIM 60 天效期限制",
                "泰國 NBTC 現行規定要求外國人持護照實名登記，且觀光 SIM 最長僅 60 天不能靠儲值延長；一學期交換抵泰後須改辦合規長期方案。",
                th_sim,
            ),
            "T-7": (
                "banking",
                "換匯泰銖現鈔、分開保管雙實體卡並保存泰文宿舍地址",
                "準備小額泰銖應付機場交通、宿舍押金與初期採買，並確認報到校區（曼谷與合艾等外地校區交通方式不同）。",
                [*th_pay, *th_transit],
            ),
            "D+1": (
                "esim",
                "啟用落地網路、確認機場合法交通並前往正式電信門市實名辦卡",
                "蘇凡納布機場可依 AOT 官方頁查閱排班計程車與 Airport Rail Link；報到後持護照至正式電信門市辦理可涵蓋整個學期的本地門號。",
                [*th_transit, *th_sim],
            ),
            "D+14": (
                "visa",
                "核對 ED 簽證入境停留章、90 日報到時程與本地開戶可行性",
                "抵達後立即檢查護照入境章允許停留期限與延簽／90 日報到日期，若需開立泰國本地銀行帳戶先向接待校詢問常受理外籍生之分行。",
                [*th_visa, *th_pay],
            ),
        }

    if slug == "canada":
        ca_visa = [
            SurvivalOfficialSource(title="Apply for a Canada eTA | IRCC", url=CANADA_ETA_URL),
            SurvivalOfficialSource(
                title="Proof of Financial Support for Study Permit | IRCC",
                url=CANADA_STUDY_FINANCIAL_URL,
            ),
        ]
        ca_life = [
            SurvivalOfficialSource(
                title="Student Housing in Canada | EduCanada",
                url=CANADA_EDUCANADA_HOUSING_URL,
            )
        ]
        return {
            "name_zh": "加拿大",
            "currency": "加幣（CAD）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*ca_visa, *ca_life]),
            "T-90": (
                "visa",
                "確認停留長度對應入境文件（6 個月內 eTA vs 超過 6 個月 Study Permit）",
                "台灣護照單學期不超過 6 個月交換通常申請 eTA 即可；若交換超過 6 個月須依 IRCC 規定提前申請 Study Permit（含財力證明與 PAL 確認）。",
                ca_visa,
            ),
            "T-60": (
                "banking",
                "備妥加幣生活費財力證明與跨國匯款／提款管道",
                "依加拿大移民局（IRCC）財力標準與城市住宿費編列加幣預算，並測試台灣帳戶海外匯款設定。",
                ca_visa,
            ),
            "T-30": (
                "insurance",
                "核對加拿大省級／大學強制醫療保險（如 UHIP）並補齊過渡期旅平險",
                "加拿大各省與大學強制國際生健康保險規定不同（如安省 UHIP），確認保費繳納方式與抵達前過渡保險。",
                ca_life,
            ),
            "T-14": (
                "esim",
                "準備加拿大落地 eSIM 並確認手機支援北美頻段與台灣簡訊接收",
                "先開通短期北美 eSIM 供入境與宿舍報到使用，抵達後再比較加拿大當地預付學生門號。",
                ca_life,
            ),
            "T-7": (
                "banking",
                "備妥雙張實體信用卡、少量加幣現鈔與紙本入學許可／住宿通知",
                "加幣日常多以刷卡支付，但仍建議攜帶少量加幣現金與完整紙本入學信、保險及財力證明備查。",
                ca_life,
            ),
            "D+1": (
                "esim",
                "啟用落地網路、完成入關查驗並確認校園交通卡（U-Pass）領取",
                "抵達機場即啟用 eSIM 聯繫宿舍或接機，完成校內報到後確認是否包含學生無限搭乘交通卡（U-Pass）。",
                ca_life,
            ),
            "D+14": (
                "visa",
                "完成大學國際生報到核驗、確認合法停留期限並評估開立學生銀行帳戶",
                "向接待校確認入境紀錄與保險生效狀態；攜帶護照、入學信與當地住址前往校區周邊銀行比較免月費學生帳戶。",
                ca_visa,
            ),
        }

    if slug == "australia":
        au_visa = [
            SurvivalOfficialSource(
                title="Student visa (subclass 500) | Dept. of Home Affairs",
                url=AUSTRALIA_STUDENT_500_URL,
            )
        ]
        au_life = [
            SurvivalOfficialSource(
                title="Living and Education Costs | Study Australia",
                url=AUSTRALIA_LIVING_COSTS_URL,
            )
        ]
        return {
            "name_zh": "澳洲",
            "currency": "澳幣（AUD）",
            "is_schengen": False,
            "official_sources": _dedupe_sources([*au_visa, *au_life]),
            "T-90": (
                "visa",
                "取得 CoE 並透過 ImmiAccount 送出澳洲學生簽證（Subclass 500）",
                "收到澳洲接待校核發之 Confirmation of Enrolment（CoE）後，依澳洲內政部規定備齊 OSHC、英文財力與體檢要求送件。",
                au_visa,
            ),
            "T-60": (
                "banking",
                "對照 Study Australia 生活費指南規劃澳幣預算與跨境匯款",
                "評估雪梨、墨爾本或布里斯本每週房租（澳洲房租常以週計價）與押金（Bond），開啟台灣帳戶海外匯款功能。",
                au_life,
            ),
            "T-30": (
                "insurance",
                "確認海外學生健康保險（OSHC）生效日涵蓋完整簽證效期",
                "申請澳洲 Subclass 500 簽證須具備合規 OSHC（由接待校代辦或自行核對認可保單），並另評估出發航班旅平不便險。",
                au_visa,
            ),
            "T-14": (
                "esim",
                "準備澳洲落地 eSIM 並確認手機無鎖且保留台灣簡訊門號",
                "先備妥前兩週可用的澳洲 eSIM，抵達後再至主要電信門市比較學生預付門號。",
                au_life,
            ),
            "T-7": (
                "banking",
                "準備感應式國際實體卡、少量澳幣現金與紙本簽證核准信（Visa Grant）",
                "澳洲日常高度無現金化，攜帶兩張分開保管的海外可用卡片與列印版 CoE、OSHC 與簽證核准通知。",
                au_life,
            ),
            "D+1": (
                "esim",
                "啟用澳洲網路、辦理城市交通卡（Opal／myki／Go Card）並熟悉入境申報規定",
                "入境澳洲務必誠實申報藥品與食品；落地啟用 eSIM 後依所在州購買交通卡前往宿舍報到。",
                au_life,
            ),
            "D+14": (
                "visa",
                "完成大學入學報到、更新澳洲聯絡地址並啟用本地學生銀行帳戶",
                "學生簽證持有人須於校方系統即時更新澳洲住址與聯絡方式；抵達後兩週內憑護照與 CoE 完成本地銀行身分核驗開戶。",
                au_visa,
            ),
        }

    if slug == "netherlands":
        nl_links = _seo_sources("netherlands")
        return {
            "name_zh": "荷蘭",
            "currency": "歐元（EUR）",
            "is_schengen": True,
            "official_sources": nl_links,
            "T-90": (
                "visa",
                "配合荷蘭接待大學代送 IND 學生居留許可／MVV 並繳交財力與規費",
                "荷蘭交換生居留手續多由接待校統一向荷蘭移民署（IND）申請，獲提名後務必緊盯校方郵件與財力匯款截止日，同時即刻登記校方合作房源。",
                nl_links,
            ),
            "T-60": (
                "banking",
                "規劃歐元生活費、房租押金與跨國匯款（SEPA／卡片）設定",
                "荷蘭大學城房源緊俏且常須先匯首月房租與押金，提前確認台灣銀行國際匯款額度與海外卡片開通。",
                nl_links,
            ),
            "T-30": (
                "insurance",
                "投保符合荷蘭居留與申根規範之海外醫療與個人責任保險",
                "依接待校國際處清單確認交換期間適用的學生醫療與第三人責任險，保存英文保單證明。",
                nl_links,
            ),
            "T-14": (
                "esim",
                "準備荷蘭／歐盟落地 eSIM 並確認台灣原門號可接收簡訊",
                "先開通歐盟通用短期 eSIM 銜接機場與報到，抵達後再視需要比較當地電信預付門號。",
                nl_links,
            ),
            "T-7": (
                "banking",
                "備妥支援 Maestro／Debit 感應之國際卡片與少量歐元現金",
                "荷蘭部分超市與小店對非歐洲信用卡接受度不一，建議攜帶兩張不同發卡組織之實體卡與歐元備援現金。",
                nl_links,
            ),
            "D+1": (
                "esim",
                "啟用荷蘭行動網路、購買 OV-chipkaart（或感應搭乘 OVpay）與腳踏車評估",
                "抵達史基浦機場啟用網路導航至宿舍，確認火車與市區電車感應付費（OVpay）或交通卡設定。",
                nl_links,
            ),
            "D+14": (
                "visa",
                "預約荷蘭市政廳戶籍登記取得 BSN 稅號並完成居留卡領取與開戶",
                "停留超過 4 個月者須向所在地市政廳（Gemeente）辦理登記以取得 BSN 號碼，並配合校方／IND 領取居留卡及申辦歐洲本地帳戶。",
                nl_links,
            ),
        }

    # Generic fallback ("other")
    generic_links = [
        SurvivalOfficialSource(title="中華民國外交部領事事務局（旅外安全與簽證查詢）", url=BOCA_TRAVEL_PORTAL_URL)
    ]
    return {
        "name_zh": "其他國家／通用交換目的地",
        "currency": "當地貨幣",
        "is_schengen": False,
        "official_sources": generic_links,
        "T-90": (
            "visa",
            "確認護照效期（至少 6 個月以上）並向當地駐台辦事處確認學生簽證",
            "依接待校錄取通知與目的地駐台辦事處最新公告確認簽證類別、預約送件時間與財力／體檢文件，未獲簽證前勿購不可退機票。",
            generic_links,
        ),
        "T-60": (
            "banking",
            "規劃交換期海外生活費預算、跨國匯款通道與海外提款設定",
            "分列住宿、押金、餐飲、通勤與初期安家費用，向台灣銀行開啟海外提款與即時交易通知。",
            generic_links,
        ),
        "T-30": (
            "insurance",
            "投保涵蓋醫療、住院與緊急救援之海外留學／旅平險",
            "逐項確認接待校與母校強制保險規定（含最低保額與英文保單需求），並確認保期覆蓋完整停留期間。",
            generic_links,
        ),
        "T-14": (
            "esim",
            "確認手機解鎖、準備落地短期 eSIM 並保留台灣驗證碼門號",
            "確保手機支援當地頻段且無電信鎖；出發前備妥落地可用網路，並保留原門號接收銀行簡訊驗證碼。",
            generic_links,
        ),
        "T-7": (
            "banking",
            "換匯少量當地現鈔、備妥雙實體卡與離線紙本證件備份",
            "攜帶兩張分開保管的海外可用卡片與小額當地現金，並將護照、簽證、錄取通知與宿舍地址做紙本及加密雲端備份。",
            generic_links,
        ),
        "D+1": (
            "esim",
            "啟用落地網路、聯繫宿舍報到窗口並確認校園通勤票證",
            "抵達後即啟用 eSIM 確認接機或機場大眾運輸路線，完成報到前先使用單程票，待取得學生證再購買學生優惠票。",
            generic_links,
        ),
        "D+14": (
            "visa",
            "完成當地外國人住址／居留登記並依接待校建議評估本地銀行開戶",
            "入境後兩週內務必核對入境停留章效期、完成校方報到與當地法定居留登記，再向國際處詢問適合交換生的本地金融與電信方案。",
            generic_links,
        ),
    }


def _dedupe_sources(sources: list[SurvivalOfficialSource]) -> list[SurvivalOfficialSource]:
    seen: set[str] = set()
    output: list[SurvivalOfficialSource] = []
    for src in sources:
        if src.url not in seen:
            seen.add(src.url)
            output.append(src)
    return output


def _build_partner_offers(
    slug: SupportedCountrySlug,
    country_name_zh: str,
    is_schengen: bool,
) -> list[SurvivalPartnerOffer]:
    insurance_summary = (
        f"針對{country_name_zh}（申根區）交換生整理符合申根醫療保額與海外緊急救援標準的留學／旅平險合作方案比較。"
        if is_schengen
        else f"針對{country_name_zh}交換學期整理涵蓋海外門診、住院與行程不便的留學／旅平險合作方案比較。"
    )
    return [
        SurvivalPartnerOffer(
            offer_id=f"offer-{slug}-insurance",
            category="insurance",
            category_label=OFFER_CATEGORY_LABELS["insurance"],
            title=f"{country_name_zh}交換留學醫療與旅平險合作方案",
            summary=insurance_summary,
            applicable_countries=[slug],
            offer_url=f"/services?partner_offer=insurance&country={slug}#survival-pack",
            is_affiliate=True,
            disclosure_badge=AFFILIATE_DISCLOSURE_BADGE,
            disclosure_text=AFFILIATE_DISCLOSURE_TEXT,
            privacy_policy_url=PARTNER_OFFERS_PRIVACY_URL,
        ),
        SurvivalPartnerOffer(
            offer_id=f"offer-{slug}-esim",
            category="esim",
            category_label=OFFER_CATEGORY_LABELS["esim"],
            title=f"{country_name_zh}落地即連 eSIM／跨境網卡合作優惠",
            summary=(
                f"適合抵達{country_name_zh}前 7–30 天過渡期使用，落地免換實體卡即可連線報到、導航並同時保留台灣簡訊門號。"
            ),
            applicable_countries=[slug],
            offer_url=f"/services?partner_offer=esim&country={slug}#survival-pack",
            is_affiliate=True,
            disclosure_badge=AFFILIATE_DISCLOSURE_BADGE,
            disclosure_text=AFFILIATE_DISCLOSURE_TEXT,
            privacy_policy_url=PARTNER_OFFERS_PRIVACY_URL,
        ),
        SurvivalPartnerOffer(
            offer_id=f"offer-{slug}-remittance",
            category="remittance",
            category_label=OFFER_CATEGORY_LABELS["remittance"],
            title=f"{country_name_zh}海外匯款與多幣別卡片合作方案",
            summary=(
                f"協助比較赴{country_name_zh}交換期間之跨境匯款手續費、外幣提款與多幣別簽帳卡方案，減少臨時換匯成本。"
            ),
            applicable_countries=[slug],
            offer_url=f"/services?partner_offer=remittance&country={slug}#survival-pack",
            is_affiliate=True,
            disclosure_badge=AFFILIATE_DISCLOSURE_BADGE,
            disclosure_text=AFFILIATE_DISCLOSURE_TEXT,
            privacy_policy_url=PARTNER_OFFERS_PRIVACY_URL,
        ),
    ]


def get_user_survival_progress(
    user_id: str,
    *,
    data_dir: Path | str | None = None,
) -> dict[str, dict[str, Any]]:
    cleaned_user = normalize_text(user_id)
    if not cleaned_user:
        return {}
    state = load_core_b_state(data_dir)
    user_bucket = state["survival_progress"].get(cleaned_user)
    if not isinstance(user_bucket, dict):
        return {}
    return dict(user_bucket)


def toggle_survival_task(
    user_id: str,
    task_id: str,
    *,
    completed: bool | None = None,
    data_dir: Path | str | None = None,
) -> SurvivalTaskToggleResult:
    """Persist or toggle a survival task's completion status for a specific user."""
    cleaned_user = normalize_text(user_id)
    cleaned_task = normalize_text(task_id)
    if not cleaned_user:
        raise ValueError("儲存任務進度須提供有效的使用者識別碼（user_id）。")
    if not cleaned_task:
        raise ValueError("任務代碼（task_id）不可為空白。")

    def _toggle(state: dict[str, Any]) -> SurvivalTaskToggleResult:
        bucket = state["survival_progress"].setdefault(cleaned_user, {})
        existing = bucket.get(cleaned_task)
        currently_completed = bool(existing and existing.get("completed"))
        target_completed = (not currently_completed) if completed is None else bool(completed)
        completed_at = utc_now_iso() if target_completed else None
        if target_completed:
            bucket[cleaned_task] = {
                "completed": True,
                "completed_at": completed_at,
            }
        else:
            bucket.pop(cleaned_task, None)

        completed_ids = sorted(
            tid for tid, entry in bucket.items() if isinstance(entry, dict) and entry.get("completed")
        )
        return SurvivalTaskToggleResult(
            user_id=cleaned_user,
            task_id=cleaned_task,
            completed=target_completed,
            completed_at=completed_at,
            completed_task_ids=completed_ids,
        )

    return mutate_core_b_state(data_dir, _toggle)


def build_survival_pack(
    request: SurvivalPackRequest,
    *,
    user_id: str | None = None,
    data_dir: Path | str | None = None,
) -> SurvivalPackResponse:
    """Generate a chronological T-90 ~ D+14 survival checklist with official links and disclosed partner offers."""
    slug = normalize_country_slug(request.country_slug)
    cfg = _country_config(slug)
    user_progress = (
        get_user_survival_progress(user_id, data_dir=data_dir)
        if user_id
        else {}
    )

    ordered_milestones: tuple[SurvivalMilestone, ...] = (
        "T-90",
        "T-60",
        "T-30",
        "T-14",
        "T-7",
        "D+1",
        "D+14",
    )

    tasks: list[SurvivalTask] = []
    for milestone in ordered_milestones:
        category, title, detail, links = cfg[milestone]
        offset = MILESTONE_OFFSETS[milestone]
        due = (request.departure_date + timedelta(days=offset)).isoformat()
        milestone_token = milestone.lower().replace("-", "minus").replace("+", "plus")
        task_id = f"{slug}-{milestone_token}-{category}"

        enriched_detail = detail
        if request.partner_school and milestone in ("T-90", "D+1", "D+14"):
            enriched_detail = f"{enriched_detail}（目標接待校：{request.partner_school}，相關規定請併同核對該校國際處最新通知。）"
        if request.duration_months > 6 and milestone == "T-90":
            enriched_detail = (
                f"{enriched_detail} 本次規劃停留 {request.duration_months} 個月（超過半年），"
                "請特別確認長期學生簽證／居留許可與全學年財力及保險要求。"
            )

        saved = user_progress.get(task_id)
        is_done = bool(isinstance(saved, dict) and saved.get("completed"))
        done_at = saved.get("completed_at") if is_done and isinstance(saved, dict) else None

        tasks.append(
            SurvivalTask(
                task_id=task_id,
                milestone=milestone,
                offset_days=offset,
                due_date=due,
                category=category,
                category_label=CATEGORY_LABELS[category],
                title=title,
                detail=enriched_detail,
                official_links=list(links),
                completed=is_done,
                completed_at=done_at,
            )
        )

    completed_count = sum(1 for t in tasks if t.completed)
    total_tasks = len(tasks)
    completion_percent = int(round((completed_count / total_tasks) * 100)) if total_tasks else 0

    partner_offers = _build_partner_offers(
        slug,
        cfg["name_zh"],
        bool(cfg.get("is_schengen")),
    )

    return SurvivalPackResponse(
        country_slug=slug,
        country_name_zh=cfg["name_zh"],
        departure_date=request.departure_date.isoformat(),
        partner_school=request.partner_school,
        duration_months=request.duration_months,
        official_sources=list(cfg["official_sources"]),
        tasks=tasks,
        completed_count=completed_count,
        total_tasks=total_tasks,
        completion_percent=completion_percent,
        partner_offers=partner_offers,
        commercial_separation_notice=(
            "上方待辦時程與連結均來自各國政府、駐台辦事處或官方留學入口；"
            "下方合作優惠專區屬商業分潤轉介資訊，與官方簽證／校方要求完全獨立，供同學自由比較選用。"
        ),
    )
