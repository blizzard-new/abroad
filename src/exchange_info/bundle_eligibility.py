"""Conservative checks for the reviewed school bundles.

A selection score is distinct from a transcript average. An unannounced
exchange or an unverified certificate cannot produce an eligible result.
"""
from __future__ import annotations

import re
import unicodedata

from .models import ApplicationPlanEligibilityCheck, PartnerUniversity, PersonalApplicationPlanRequest
from .qualification_scopes import resolved_degree_level
from .school_bundle import BUNDLES

PENDING = "needs_confirmation"


def _year(value: str | None) -> int | None:
    text = unicodedata.normalize("NFKC", value or "").strip()
    match = re.search(r"(?:^|[大碩博研技專第]|年級|學士|碩士|博士)\s*([一二三四五六七1-7])", text)
    if match is None:
        return None
    return "一二三四五六七1234567".index(match[1]) % 7 + 1


def _degree(key, request, partner, rule):
    degree = resolved_degree_level(request.degree_level, request.current_year) or ""
    year = _year(request.current_year)
    bachelor = any(s in degree for s in ("學士", "大學部", "四技", "二技", "學士班", "大學"))
    master = "碩" in degree
    doctoral = "博" in degree
    if key == "ntus" and partner.availability_status == "open":
        levels = partner.degree_levels or ""
        if doctoral or master and "碩士" not in levels:
            return "fail", f"這所接待校本期可申請學制為{levels}。"
        if (bachelor or master) and year and year > 1:
            return "pass", f"學制在本期{levels}範圍內。仍須確認申請學期並非最後一學期。"
    if key == "ksu":
        if doctoral or (year and (bachelor and not 2 <= year <= 4 or master and year > 2)):
            return "fail", rule
        if year and (bachelor or master):
            return "pass", f"所填學制與年級在校內範圍內。{rule}"
    if key == "nhu" and year and year > 1:
        return "pass", "年級符合一般修業進度，仍請確認在南華實際修業已滿 1 年。"
    if key == "cgust" and any(term in (request.current_year or "") + degree for term in ("延畢", "休學")):
        return "fail", rule
    if key == "tut" and year and (
        master and year == 1 or "四技" in degree and year == 2 or "五專" in degree and year == 3
        or "七技" in degree and 3 <= year <= 5
    ):
        return "pass", rule
    return PENDING, rule


def _academic(key, request, rules):
    rule = rules["academic_score_rule"]
    minimum = rules["academic_score_minimum"]
    score = request.academic_score
    rank = request.class_rank_percent
    if key == "cgust" and rank is not None:
        if rank > 50:
            return "fail", f"所填班排名次為前 {rank:g}%，未達校內前 50% 的門檻。{rule}"
        return PENDING, f"所填班排達前 50%。須逐學期確認，並核對實習及操行。{rule}"
    if minimum is None or score is None:
        return PENDING, rule
    if score < minimum and key == "ntus":
        return PENDING, f"所填 {score:g} 分未達一般生門檻。{rules['eligibility'][2]}"
    return ("pass" if score >= minimum else "fail"), f"所填學業平均為 {score:g} 分。{rule}"


def _language(key, request, partner, current):
    rule = partner.language_requirement
    if not rule:
        return PENDING, "未提供這個方案的語言條件，請確認當期接待校要求。"
    if key != "ntus" or not current:
        if partner.availability_status != "open":
            return PENDING, "尚須核對接待校當期標準。" + rule
        return PENDING, rule
    if partner.country == "中國大陸":
        return "pass", rule
    if partner.country == "日本" and request.jlpt_level in ("N1", "N2"):
        return "pass", f"所填 JLPT {request.jlpt_level} 達到日檢途徑的語言門檻。仍須核對證書效期。"
    if not request.language_test or request.language_score is None:
        return PENDING, rule
    condition = next((c for c in partner.language_conditions if c.test == request.language_test), None)
    if condition is None or condition.minimum_score is None or condition.requirement_level == "conflict":
        return PENDING, partner.language_review_note or rule
    score = request.language_score
    threshold = condition.minimum_score
    if score < threshold:
        return PENDING, f"這項成績低於 {threshold:g} 分，請核對能否用其他證明。{rule}"
    if condition.scope_choice_required:
        return PENDING, "英語分數已達此途徑標準，另須確認搭配條件。" + rule
    return "pass", f"成績已達此途徑的 {threshold:g} 分門檻。仍須核對效期。{rule}"


def eligibility_checks(
    key: str,
    request: PersonalApplicationPlanRequest,
    partner: PartnerUniversity,
    *,
    matching_workflow: bool,
) -> list[ApplicationPlanEligibilityCheck]:
    rules = BUNDLES[key].payload("home_rules.json")
    where = rules["contact"]
    current = matching_workflow and partner.availability_status == "open"
    direct = partner.reference_data.get("program_kind") == "internship"
    checks = []

    def add(code, title, status, detail, source=None):
        checks.append(ApplicationPlanEligibilityCheck(
            code=code, title=title, status=status, detail=detail,
            source_url=source or rules["law"], contact_unit=None if status == "pass" else where,
        ))

    status = "pass" if current else "fail" if partner.availability_status == "closed" else PENDING
    note = partner.availability_note or "先確認接待校及名額。"
    if not matching_workflow:
        status = PENDING
        note = "所選梯次缺少適用的申請流程，請先確認名單與日期。"
    add("availability", "當期名額與受理狀態", status, note, partner.source_url)
    if not direct:
        add("home_year", "學籍與校內推薦", PENDING, rules["eligibility"][0])
        add("degree_level", "學制與年級", *_degree(key, request, partner, rules["eligibility"][0]),
            partner.source_url if key == "ntus" and current else rules["law"])
        add("academic_score", "校內成績與審查方式", *_academic(key, request, rules))
        add("home_language_score", "校內語言證明", PENDING, rules["language"], rules["roster"])
    add("college", "合作學院與專業限制", PENDING,
        partner.course_restrictions or "向所屬系所確認志願校接受的專業、課程與抵免範圍。",
        partner.reference_data.get("course_source_url") or partner.source_url)
    language_source = partner.field_evidence.get("language_requirement")
    add("language_score", "接待校語言條件", *_language(key, request, partner, current),
        language_source.source_url if language_source else partner.source_url)
    return checks
