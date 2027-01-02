"""Source-backed editorial content, rendered without JavaScript or raw HTML inputs."""
from __future__ import annotations

import math
from collections.abc import Set as AbstractSet
from datetime import date
from html import escape
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EditorialModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(EditorialModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    title: str
    url: str
    note: str

    @field_validator("url")
    @classmethod
    def official_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Editorial sources must use public HTTPS URLs")
        return value


class ImageCredit(EditorialModel):
    photographer: str
    source_url: str

    @field_validator("source_url")
    @classmethod
    def public_https_url(cls, value: str) -> str:
        return Source.official_url(value)


class Table(EditorialModel):
    caption: str
    headers: list[str] = Field(min_length=2, max_length=5)
    rows: list[list[str]] = Field(min_length=1)

    @model_validator(mode="after")
    def rectangular(self):
        if any(len(row) != len(self.headers) for row in self.rows):
            raise ValueError("Table rows must match headers")
        return self


class Diagram(EditorialModel):
    title: str
    steps: list[tuple[str, str]] = Field(min_length=3, max_length=5)
    caption: str


class Section(EditorialModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    title: str
    paragraphs: list[str] = Field(min_length=1)
    bullets: list[str] = Field(default_factory=list)
    table: Table | None = None
    diagram: Diagram | None = None
    refs: list[str] = Field(default_factory=list)


class Article(EditorialModel):
    slug: str = Field(pattern=r"^[a-z]+(?:-[a-z]+)*$")
    title: str
    description: str
    category: Literal["申請準備", "費用與補助", "目的地生活", "修課與住宿"]
    published: date
    modified: date
    checked: date
    image: str = Field(pattern=r"^[a-z-]+$")
    image_alt: str
    # Defaults also let the release gate normalize historical article JSON.
    image_caption: str = ""
    image_credit: ImageCredit | None = None
    summary: list[str] = Field(min_length=3, max_length=4)
    intro: list[str] = Field(min_length=1)
    sections: list[Section] = Field(min_length=4)
    faq: list[tuple[str, str]] = Field(min_length=2)
    sources: list[Source] = Field(min_length=1)
    related: list[str] = Field(min_length=2, max_length=4)
    country: Literal["japan", "south-korea", "germany"] | None = None

    @model_validator(mode="after")
    def consistency(self):
        if self.modified < self.published:
            raise ValueError("Dates must describe the actual editorial revision")
        ids = [section.id for section in self.sections]
        if len(ids) != len(set(ids)) or set(ids) & {"faq", "sources", "related", "article-top"}:
            raise ValueError("Section anchors must be unique")
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Source IDs must be unique")
        if any(ref not in source_ids for section in self.sections for ref in section.refs):
            raise ValueError("Missing citation source")
        if not any(section.diagram for section in self.sections):
            raise ValueError("Include a useful original diagram")
        return self

    @property
    def minutes(self) -> int:
        text = "".join(self.intro) + "".join(p for section in self.sections for p in section.paragraphs)
        return max(5, math.ceil(len(text) / 350))

    @property
    def image_path(self) -> str:
        return f"/static/assets/editorial/{self.image}.webp"


def load_articles() -> dict[str, Article]:
    result = {}
    for file in sorted(Path(__file__).with_name("editorial").glob("*.json")):
        article = Article.model_validate_json(file.read_text(encoding="utf-8"))
        if file.stem != article.slug or article.slug in result:
            raise ValueError(f"Invalid article identity: {file.name}")
        result[article.slug] = article
    if not result:
        raise ValueError("No editorial articles found; verify packaged JSON files")
    for article in result.values():
        if article.slug in article.related or any(slug not in result for slug in article.related):
            raise ValueError(f"Invalid related articles: {article.slug}")
    return result


ARTICLES = load_articles()


def paragraphs(items: list[str]) -> str:
    return "".join(f"<p>{escape(text)}</p>" for text in items)


_PARTNER_DETAIL_PATH_RE = re.compile(r"^/partners/[^/]+/[^/]+$")


def is_noindex_article_slug(slug: str) -> bool:
    if slug in REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS:
        return False
    return slug.startswith(_SECONDARY_ARTICLE_PREFIXES)


def article_card(article: Article) -> str:
    rel_attr = ' rel="nofollow"' if is_noindex_article_slug(article.slug) else ""
    return f'''<li class="editorial-card"><a href="/guides/{article.slug}"{rel_attr}>
<img src="{article.image_path}" width="1536" height="1024" loading="lazy" decoding="async" alt="{escape(article.image_alt)}">
<span class="editorial-card-copy"><span class="eyebrow">{escape(article.category)} · 約 {article.minutes} 分鐘</span>
<strong>{escape(article.title)}</strong><span>{escape(article.description)}</span>
<span class="card-action">閱讀指南 <span aria-hidden="true">↗</span></span></span></a></li>'''


_SECONDARY_ARTICLE_PREFIXES = ("ai-", "toefl-", "toeic-", "ielts-")
REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS: frozenset[str] = frozenset({
    "toeic-listening-reading-preparation",
    "toeic-part-five-word-forms",
    "toeic-part-five-prepositions-conjunctions",
    "ai-english-vocabulary-practice",
})

ARTICLE_CLUSTER_LINKS: dict[str, tuple[tuple[str, str], ...]] = {
    "exchange-housing-checklist": (
        ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"),
        ("/data/destination-costs", "12 國生活費與住宿預算公開數據"),
        ("/guides/exchange-budget", "交換學生一學期預算與付款時間軸"),
    ),
    "toeic-listening-reading-preparation": (
        ("/data/toeic-friendly-partners", "接受多益成績的海外交換合作校總表"),
        ("/data/language-requirements", "全台 80 校交換語言門檻分數段公開調查"),
        ("/tools/language-score-converter", "免費工具：托福／雅思／多益／CEFR 選校門檻對照"),
        ("/guides/exchange-eligibility", "交換學生資格與語檢門檻三層核對表"),
    ),
    "toeic-part-five-word-forms": (
        ("/data/toeic-friendly-partners", "接受多益成績的海外交換合作校總表"),
        ("/data/language-requirements", "全台 80 校交換語言門檻分數段公開調查"),
        ("/tools/language-score-converter", "免費工具：托福／雅思／多益／CEFR 選校門檻對照"),
        ("/guides/toeic-listening-reading-preparation", "交換生多益聽讀準備、門檻對照與四週計畫"),
    ),
    "toeic-part-five-prepositions-conjunctions": (
        ("/data/toeic-friendly-partners", "接受多益成績的海外交換合作校總表"),
        ("/data/language-requirements", "全台 80 校交換語言門檻分數段公開調查"),
        ("/tools/language-score-converter", "免費工具：托福／雅思／多益／CEFR 選校門檻對照"),
        ("/guides/toeic-part-five-word-forms", "交換生多益 Part 5 詞性題判斷與自編題解析"),
    ),
    "ai-english-vocabulary-practice": (
        ("/data/toeic-friendly-partners", "接受多益成績的海外交換合作校總表"),
        ("/data/language-requirements", "全台 80 校交換語言門檻分數段公開調查"),
        ("/tools/language-score-converter", "免費工具：托福／雅思／多益／CEFR 選校門檻對照"),
        ("/tools/study-plan-checker", "免費讀書計畫體檢工具"),
        ("/guides/exchange-study-plan", "交換學生讀書計畫四段寫法與檢查表"),
    ),
    "ects-exchange-course-load": (
        ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"),
        ("/guides/exchange-credit-transfer", "交換學生學分抵免完整指南"),
        ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽"),
    ),
    "exchange-credit-transfer": (
        ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"),
        ("/guides/ects-exchange-course-load", "歐洲 ECTS 學分與修課負荷試算"),
        ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽"),
    ),
    "exchange-budget": (
        ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"),
        ("/data/destination-costs", "12 國生活費與預算公開數據"),
        ("/guides/exchange-scholarships", "交換獎學金與補助整理"),
    ),
    "germany-exchange-cost": (
        ("/tools/exchange-budget-calculator", "交換預算試算工具"),
        ("/data/destination-costs", "12 國生活費與預算公開數據"),
        ("/partners/germany/technical-university-of-munich", "慕尼黑工業大學跨校申請頁"),
    ),
    "japan-exchange-cost": (
        ("/tools/exchange-budget-calculator", "交換預算試算工具"),
        ("/data/destination-costs", "12 國生活費與預算公開數據"),
        ("/partners/japan/waseda-university", "早稻田大學跨校申請頁"),
    ),
    "korea-exchange-cost": (
        ("/tools/exchange-budget-calculator", "交換預算試算工具"),
        ("/data/destination-costs", "12 國生活費與預算公開數據"),
        ("/partners/south-korea/yonsei-university", "延世大學跨校申請頁"),
    ),
    "exchange-scholarships": (
        ("/tools/scholarship-finder", "免費交換獎學金篩選器"),
        ("/data/scholarships-taiwan", "台灣交換獎學金總表"),
        ("/guides/exchange-budget", "交換學生一學期預算試算"),
    ),
    "exchange-eligibility": (
        ("/tools/eligibility-matcher", "30 秒選校雷達（語檢／GPA 快篩）"),
        ("/tools/gpa-converter", "GPA 成績換算工具"),
        ("/data/language-requirements", "語言門檻分數段公開調查"),
    ),
    "exchange-application": (
        ("/tools/timeline-generator", "交換申請時程倒推工具"),
        ("/tools/application-checklist", "交換申請核對清單"),
        ("/data/deadlines", "80 校申請截止日公開總表"),
    ),
    "exchange-study-plan": (
        ("/tools/study-plan-checker", "免費讀書計畫體檢工具"),
        ("/guides/exchange-application", "交換申請完整流程與期限表"),
    ),
    "english-taught-exchange-courses": (
        ("/data/english-taught-partners", "歐陸日韓英語授課合作校庫"),
        ("/tools/language-score-converter", "語言檢定選校分數對照"),
    ),
    "ntu-exchange-preference-rounds": (("/schools/ntu", "國立臺灣大學交換專頁"), ("/data/deadlines", "80 校截止日總表")),
    "ntu-exchange-dorm-retention": (("/schools/ntu", "國立臺灣大學交換專頁"), ("/guides/exchange-housing-checklist", "宿舍與租屋檢查清單")),
    "nccu-exchange-withdrawal-deposit": (("/schools/nccu", "國立政治大學交換專頁"), ("/tools/timeline-generator", "申請時程倒推工具")),
    "ncu-exchange-tuition-registration": (("/schools/ncu", "國立中央大學交換專頁"), ("/tools/exchange-budget-calculator", "交換預算試算工具")),
    "ncku-exchange-program-routes": (("/schools/ncku", "國立成功大學交換專頁"), ("/data/deadlines", "80 校截止日總表")),
    "nthu-exchange-scholarship-application": (("/schools/nthu", "國立清華大學交換專頁"), ("/tools/scholarship-finder", "獎學金篩選器")),
    "nsysu-exchange-selection-scoring": (("/schools/nsysu", "國立中山大學交換專頁"), ("/tools/language-score-converter", "語檢門檻對照")),
    "ntut-exchange-japan-partners-application": (("/schools/ntut", "國立臺北科技大學交換專頁"), ("/destinations/japan", "日本交換選項比較")),
    "ntust-exchange-application-scholarship": (("/schools/ntust", "國立臺灣科技大學交換專頁"), ("/tools/scholarship-finder", "獎學金篩選器")),
    "tku-japan-exchange-application-revision": (("/schools/tku", "淡江大學交換專頁"), ("/destinations/japan", "日本交換選項比較")),
    "fcu-exchange-course-records": (("/schools/fcu", "逢甲大學交換專頁"), ("/tools/ects-credit-converter", "ECTS 學分換算工具")),
    "ccu-exchange-second-application": (("/schools/ccu", "國立中正大學交換專頁"), ("/data/deadlines", "80 校截止日總表")),
    "ntou-senior-exchange-graduation": (("/schools/ntou", "國立臺灣海洋大學交換專頁"), ("/tools/timeline-generator", "申請時程倒推工具")),
    "utrecht-exchange-ssh-housing": (("/partners/netherlands/utrecht-university", "烏特列茲大學跨校申請頁"), ("/guides/exchange-housing-checklist", "宿舍與租屋檢查清單")),
    "tsukuba-exchange-modules-housing": (("/partners/japan/university-of-tsukuba", "筑波大學跨校申請頁"), ("/destinations/japan", "日本交換專頁")),
    "yonsei-exchange-mileage-courses-housing": (("/partners/south-korea/yonsei-university", "延世大學跨校申請頁"), ("/destinations/south-korea", "韓國交換專頁")),
    "chiba-university-jpac-exchange-housing": (("/partners/japan/chiba-university", "千葉大學跨校申請頁"), ("/destinations/japan", "日本交換專頁")),
    "kyoto-university-exchange-tracks": (("/partners/japan/kyoto-university", "京都大學跨校申請頁"), ("/destinations/japan", "日本交換專頁")),
    "vienna-exchange-course-waitlist": (("/partners/austria/university-of-vienna", "維也納大學跨校申請頁"), ("/tools/ects-credit-converter", "ECTS 學分換算工具")),
    "tum-exchange-deutschlandticket": (("/partners/germany/technical-university-of-munich", "慕尼黑工業大學跨校申請頁"), ("/destinations/germany", "德國交換專頁")),
    "exchange-exam-registration": (("/partners/germany/technical-university-of-munich", "慕尼黑工業大學跨校申請頁"), ("/guides/ects-exchange-course-load", "ECTS 學分與修課負荷")),
    "wzu-exchange-credit-grade-conversion": (("/schools/wzu", "文藻外語大學交換專頁"), ("/tools/ects-credit-converter", "ECTS 學分換算工具")),
    "umons-exchange-english-courses-housing": (("/partners/belgium/universite-de-mons", "蒙斯大學跨校申請頁"), ("/tools/exchange-budget-calculator", "交換預算試算工具"), ("/data/english-taught-partners", "英語授課合作校庫")),
    "mcu-exchange-master-schools-application": (("/schools/mcu", "銘傳大學交換專頁"), ("/tools/scholarship-finder", "交換獎學金篩選器"), ("/data/deadlines", "80 校申請截止日總表")),
    "bsb-exchange-dijon-lyon-courses-housing": (("/partners/france/burgundy-school-of-business", "勃艮第商學院跨校申請頁"), ("/guides/france-exchange-caf-housing-aid", "法國交換 CAF 住房補助與新制試算"), ("/tools/exchange-budget-calculator", "交換預算試算工具")),
    "shu-exchange-master-schools-application": (("/schools/shu", "世新大學交換專頁"), ("/tools/scholarship-finder", "交換獎學金篩選器"), ("/data/deadlines", "80 校申請截止日總表")),
    "unsw-exchange-application-terms-budget": (("/partners/australia/university-of-new-south-wales", "新南威爾斯大學跨校申請頁"), ("/partners/australia", "澳洲合作校總覽"), ("/tools/exchange-budget-calculator", "交換預算試算工具")),
    "ntnu-exchange-master-application-credits": (("/schools/ntnu", "國立臺灣師範大學交換專頁"), ("/partners/sweden/uppsala-university", "烏普薩拉大學跨校申請頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "waseda-exchange-tuition-dorm-budget": (("/partners/japan/waseda-university", "早稻田大學跨校申請頁"), ("/destinations/japan", "日本交換選項與各母校方案"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/guides/japan-exchange-cost", "日本交換學生生活費總覽")),
    "fju-exchange-groups-application-timeline": (("/schools/fju", "天主教輔仁大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "leeds-exchange-visa-credits-housing-budget": (("/partners/united-kingdom/university-of-leeds", "里茲大學跨校申請頁"), ("/partners/united-kingdom", "英國合作校總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具")),
    "ntpu-exchange-groups-application-credits": (("/schools/ntpu", "國立臺北大學交換專頁"), ("/partners/united-states/temple-university", "天普大學跨校申請頁（全台 18 校）"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "temple-exchange-visa-insurance-housing-budget": (("/partners/united-states/temple-university", "天普大學跨校申請頁（全台 18 校）"), ("/partners/united-states", "美國合作校總覽"), ("/schools/ntpu", "國立臺北大學交換專頁"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具")),
    "nycu-exchange-application-scholarships-credits": (("/schools/nycu", "國立陽明交通大學交換專頁"), ("/partners/lithuania/vilnius-university", "維爾紐斯大學跨校申請頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "vilnius-university-exchange-visa-dorm-budget": (("/partners/lithuania/vilnius-university", "維爾紐斯大學跨校申請頁"), ("/partners/lithuania", "立陶宛合作校總覽"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/data/english-taught-partners", "歐陸日韓英語授課合作校庫")),
    "scu-exchange-application-scoring-scholarships": (("/schools/scu", "東吳大學交換專頁"), ("/partners/france/burgundy-school-of-business", "勃艮第商學院跨校申請頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "uwaterloo-exchange-visa-uhip-housing-budget": (("/partners/canada/university-of-waterloo", "滑鐵盧大學跨校申請頁"), ("/partners/canada", "加拿大合作校總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/eligibility-matcher", "30 秒選校雷達（語檢／GPA 快篩）"), ("/data/english-taught-partners", "歐陸日韓英語授課合作校庫")),
    "nchu-exchange-application-scoring-scholarships": (("/schools/nchu", "國立中興大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表"), ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽")),
    "jyvaskyla-exchange-housing-migri-budget": (("/partners/finland/university-of-jyvaeskylae", "于韋斯屈萊大學跨校申請頁"), ("/partners/finland", "芬蘭合作校總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/english-taught-partners", "歐陸日韓英語授課合作校庫")),
    "cycu-exchange-application-eligibility-scholarships": (("/schools/cycu", "中原大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表"), ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽")),
    "lumiere-lyon-exchange-admission-visa-crous-budget": (("/partners/france/universite-lumiere-lyon2", "里昂第二大學跨校申請頁"), ("/partners/france", "法國合作校總覽"), ("/guides/france-exchange-caf-housing-aid", "法國交換 CAF 住房補助與新制試算"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具")),
    "nknu-exchange-application-eligibility-credits": (("/schools/nknu", "國立高雄師範大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表"), ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽")),
    "hka-karlsruhe-exchange-courses-housing-budget": (("/partners/germany/karlsruhe-university-of-applied-sciences", "卡斯魯爾應用科學大學跨校申請頁"), ("/destinations/germany", "德國交換選項與各母校方案"), ("/guides/germany-exchange-cost", "德國交換費用與財力證明總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具")),
    "thu-exchange-application-tuition-scholarships": (("/schools/thu", "東海大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表"), ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽")),
    "salzburg-university-exchange-visa-housing-budget": (("/partners/austria/university-of-salzburg", "薩爾茲堡大學跨校申請頁"), ("/partners/austria", "奧地利合作校總覽"), ("/guides/vienna-exchange-course-waitlist", "維也納大學選課與候補實務"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具")),
    "pu-exchange-application-isep-tuition-scholarships": (("/schools/pu", "靜宜大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "warsaw-university-exchange-courses-housing-budget": (("/partners/poland/warsaw-university", "華沙大學跨校申請頁"), ("/partners/poland", "波蘭合作校總覽"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具")),
    "npust-exchange-application-tuition-scholarships": (("/schools/npust", "國立屏東科技大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "auckland-university-exchange-study-abroad-budget": (("/partners/new-zealand/university-of-auckland", "奧克蘭大學跨校申請頁"), ("/partners/new-zealand", "紐西蘭合作校總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/language-score-converter", "語言檢定選校分數對照")),
    "nuk-exchange-application-tuition-scholarships": (("/schools/nuk", "國立高雄大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "alicante-university-exchange-courses-visa-budget": (("/partners/spain/university-of-alicante", "阿利坎特大學跨校申請頁"), ("/partners/spain", "西班牙合作校總覽"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具")),
    "kmu-exchange-summer-programs-scholarships": (("/schools/kmu", "高雄醫學大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "charles-university-exchange-courses-visa-budget": (("/partners/czechia/charles-university", "查理大學跨校申請頁"), ("/partners/czechia", "捷克合作校總覽"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具")),
    "ndhu-exchange-application-pioneer-grants": (("/schools/ndhu", "國立東華大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "polimi-exchange-courses-visa-housing-budget": (("/partners/italy/politecnico-di-milano", "米蘭理工大學跨校申請頁"), ("/partners/italy", "義大利合作校總覽"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具")),
    "utaipei-exchange-application-grants-credits": (("/schools/utaipei", "臺北市立大學交換專頁"), ("/partners/singapore/nanyang-technological-university", "新加坡南洋理工大學跨校申請頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表")),
    "ntu-singapore-gem-trailblazer-exchange-budget": (("/partners/singapore/nanyang-technological-university", "南洋理工大學跨校申請頁（全臺 12 校）"), ("/partners/singapore", "新加坡合作校總覽"), ("/schools/utaipei", "臺北市立大學交換專頁"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/language-score-converter", "語言檢定選校分數對照")),
    "ntcu-exchange-application-grants-credits": (("/schools/ntcu", "國立臺中教育大學交換專頁"), ("/tools/scholarship-finder", "免費交換獎學金篩選器"), ("/tools/ects-credit-converter", "免費 ECTS 學分換算工具"), ("/data/deadlines", "80 校申請截止日公開總表"), ("/data/taiwan-exchange-overview", "全臺 80 校交換資源總覽")),
    "chulalongkorn-exchange-courses-visa-housing-budget": (("/partners/thailand/chulalongkorn-university", "朱拉隆功大學跨校申請頁（全臺 29 校）"), ("/partners/thailand", "泰國合作校總覽"), ("/tools/exchange-budget-calculator", "12 國交換預算試算工具"), ("/tools/language-score-converter", "語言檢定選校分數對照"), ("/tools/scholarship-finder", "免費交換獎學金篩選器")),
}


def guide_index() -> str:
    body = '''<div class="editorial-index"><p class="eyebrow">UNIWAY / EXCHANGE JOURNAL</p>
<h1>交換學生指南：<br>把想交換，變成準備好。</h1><p class="lead" data-core-conclusion>從第一份資格清單，到抵達宿舍的那一天。用有來源的資訊，做適合自己的決定。</p>
<nav class="editorial-categories" aria-label="文章分類">'''
    categories = ("申請準備", "費用與補助", "目的地生活", "修課與住宿")
    body += "".join(f'<a href="#category-{i}">{category}</a>' for i, category in enumerate(categories)) + '</nav>'
    for i, category in enumerate(categories):
        # Surface core exchange guides first within each category ahead of secondary exam/practice articles.
        cat_articles = sorted(
            (a for a in ARTICLES.values() if a.category == category),
            key=lambda a: (
                1 if (a.slug.startswith(_SECONDARY_ARTICLE_PREFIXES) and a.slug not in REVIVED_EXCHANGE_LANGUAGE_GUIDE_SLUGS) else 0,
                a.slug,
            ),
        )
        body += f'<section id="category-{i}"><h2>{category}</h2><ul class="editorial-cards">'
        body += "".join(article_card(a) for a in cat_articles) + '</ul></section>'
    return body + '</div>'


ORGANIZATION_DESCRIPTION = "UniWay 是獨立的交換學生資訊整理平台，並非大學或政府單位，不保證名額、錄取或補助。"
SOCIAL_PROFILES: tuple[str, ...] = (
    "https://www.instagram.com/uniway.tw/",
    "https://www.threads.com/@uniway.tw",
    "https://www.youtube.com/@Uniway-k7k",
)


def organization_entity(origin: str) -> dict:
    """Unified site-wide Organization JSON-LD node with @id, logo, and sameAs."""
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
        "sameAs": list(SOCIAL_PROFILES),
    }


def article_schema(article: Article, origin: str) -> dict:
    clean_origin = origin.rstrip("/")
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article.title,
        "description": article.description,
        "inLanguage": "zh-Hant",
        "articleSection": article.category,
        "datePublished": article.published.isoformat(),
        "dateModified": article.modified.isoformat(),
        "mainEntityOfPage": clean_origin + "/guides/" + article.slug,
        "image": {"@type": "ImageObject", "url": clean_origin + article.image_path, "width": 1536, "height": 1024},
        "author": {
            "@type": "Organization",
            "name": "UniWay 編輯團隊",
            "url": clean_origin + "/editorial-policy",
            "parentOrganization": {"@id": clean_origin + "/#organization"},
        },
        "publisher": organization_entity(clean_origin),
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": [".article-heading h1", ".article-heading [data-core-conclusion]", ".article-takeaways"],
        },
        "citation": [source.url for source in article.sources],
    }


def faq_schema(article: Article, origin: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": origin + "/guides/" + article.slug + "#faq",
        "inLanguage": "zh-Hant",
        "mainEntity": [
            {"@type": "Question", "name": question, "acceptedAnswer": {"@type": "Answer", "text": answer}}
            for question, answer in article.faq
        ],
    }


def render_article(
    article: Article,
    *,
    indexable_partner_paths: AbstractSet[str] | None = None,
) -> str:
    a = article
    body = f'''<article class="editorial" id="article-top"><div class="article-heading">
<p class="eyebrow"><a href="/guides">交換指南</a> / {escape(a.category)}</p><h1>{escape(a.title)}</h1>
<p class="lead" data-core-conclusion>{escape(a.description)}</p><p class="article-byline"><a href="/editorial-policy">UniWay 編輯團隊</a> · 約 {a.minutes} 分鐘<br>
首次刊載 <time datetime="{a.published}">{a.published}</time> · 內容更新 <time datetime="{a.modified}">{a.modified}</time> · 來源核對 {a.checked}</p></div>
<div class="article-layout"><aside class="article-toc"><details open><summary>這篇會帶你了解</summary><nav aria-label="文章目錄"><ol>'''
    body += "".join(f'<li><a href="#{s.id}">{escape(s.title)}</a></li>' for s in a.sections)
    body += '<li><a href="#faq">常見問題</a></li><li><a href="#sources">官方來源與適用範圍</a></li></ol></nav></details></aside><div class="article-body">'
    body += '<aside class="article-takeaways" aria-label="先讀重點"><p class="eyebrow">先讀重點</p><ul>'
    body += ''.join(f'<li>{escape(point)}</li>' for point in a.summary) + '</ul></aside>' + paragraphs(a.intro)
    for index, section in enumerate(a.sections):
        body += f'<section id="{section.id}"><h2><span class="section-number" aria-hidden="true">{index + 1:02d}</span>{escape(section.title)}</h2>'
        body += paragraphs(section.paragraphs)
        if section.bullets:
            body += '<ul class="article-checklist">' + ''.join(f'<li>{escape(item)}</li>' for item in section.bullets) + '</ul>'
        if section.table:
            t = section.table
            body += f'<div class="article-table" tabindex="0" role="region" aria-label="{escape(t.caption)}，可橫向捲動"><table><caption>{escape(t.caption)}</caption><thead><tr>'
            body += ''.join(f'<th scope="col">{escape(h)}</th>' for h in t.headers) + '</tr></thead><tbody>'
            for row in t.rows:
                body += '<tr><th scope="row">' + escape(row[0]) + '</th>' + ''.join(f'<td>{escape(v)}</td>' for v in row[1:]) + '</tr>'
            body += '</tbody></table></div>'
        if section.diagram:
            d = section.diagram
            body += f'<figure class="article-diagram"><p class="diagram-title">{escape(d.title)}</p><ol>'
            body += ''.join(f'<li><span class="diagram-number" aria-hidden="true">{n:02d}</span><strong>{escape(label)}</strong><span>{escape(text)}</span></li>' for n, (label, text) in enumerate(d.steps, 1))
            body += '</ol><figcaption>' + escape(d.caption) + '</figcaption></figure>'
        if section.refs:
            body += '<p class="article-citation">本節來源：' + '、'.join(f'<a href="#source-{ref}">{escape(next(s.title for s in a.sources if s.id == ref))}</a>' for ref in section.refs) + '</p>'
        body += '</section>'
        if index == 1:
            caption = escape(a.image_caption)
            if a.image_credit:
                credit = a.image_credit
                src_host = urlsplit(credit.source_url).netloc.lower()
                provider = (
                    "Wikimedia Commons"
                    if "wikimedia.org" in src_host
                    else "Unsplash"
                    if "unsplash.com" in src_host
                    else "Pexels"
                )
                caption += f' 攝影：<a href="{escape(credit.source_url)}" rel="noopener noreferrer">{escape(credit.photographer)} / {provider}</a>。'
            body += f'<figure class="article-illustration"><img src="{a.image_path}" alt="{escape(a.image_alt)}" width="1536" height="1024" loading="lazy" decoding="async"><figcaption>{caption}</figcaption></figure>'
    body += '<section id="faq"><h2>你可能還想知道</h2>'
    body += ''.join(f'<details class="article-faq"><summary>{escape(q)}</summary><p>{escape(answer)}</p></details>' for q, answer in a.faq) + '</section>'
    body += '<section class="article-sources" id="sources"><h2>官方來源與適用範圍</h2><p>數字、制度與申請條件請連同來源日期閱讀。本文的方法、表格與試算由 UniWay 整理；各校個案依當期公告認定。</p><ol>'
    body += ''.join(f'<li id="source-{s.id}"><a href="{escape(s.url)}" rel="noopener noreferrer" data-official-source>{escape(s.title)}</a><p>{escape(s.note)}</p></li>' for s in a.sources) + '</ol></section>'
    body += '<aside class="article-next"><p class="eyebrow">把資訊用在自己的選校清單</p><h2>下一步，從你的母校出發。</h2><p>找出適用的合作方案，逐一比對資格、費用與官方公告。</p><a class="article-button" href="/schools">查閱母校與合作學校 →</a> <a href="/#partners">開啟選校工具</a>'
    if a.country:
        name = {"japan": "日本", "south-korea": "韓國", "germany": "德國"}[a.country]
        body += f'<p><a href="/destinations/{a.country}">比較{name}交換選項與各母校方案</a></p>'
    cluster_links = ARTICLE_CLUSTER_LINKS.get(a.slug, ())
    if cluster_links:
        def _cluster_rel(href: str) -> str:
            if "?" in href:
                return ' rel="nofollow"'
            if href.startswith("/guides/") and is_noindex_article_slug(href.removeprefix("/guides/")):
                return ' rel="nofollow"'
            if (
                indexable_partner_paths is not None
                and _PARTNER_DETAIL_PATH_RE.match(href)
                and href not in indexable_partner_paths
            ):
                return ' rel="nofollow"'
            return ""

        body += '<p class="article-cluster-links">延伸對照：' + ' · '.join(
            f'<a href="{escape(href)}"{_cluster_rel(href)}>{escape(label)}</a>' for href, label in cluster_links
        ) + '</p>'
    body += '</aside><p class="back-top"><a href="#article-top">回到文章開頭 ↑</a></p></div></div>'
    body += '<section id="related"><h2>接著準備這些事</h2><ul class="editorial-cards">' + ''.join(article_card(ARTICLES[slug]) for slug in a.related) + '</ul></section></article>'
    return body
