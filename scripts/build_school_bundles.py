"""Rebuild the nine December 2026 catalogues offline from reviewed source extracts.

Run with the project Python and --check to compare all products without writing.
School and study-program rules come from the home catalogue. Host identities,
photographs and cost references can be shared, but seats and dates cannot.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

from exchange_info.models import (
    DestinationProfile,
    ExchangeInfo,
    PartnerResearchRecord,
    PartnerUniversity,
    ProcessedPage,
    StudentDashboard,
    StudentExperienceSource,
    UniversityApplicationWorkflow,
)
from exchange_info.university_registry import CATALOG_UNIVERSITIES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src/exchange_info/official_data"
INPUT = ROOT / "sources"
SHARED = INPUT / "outbound-2026-12"
PROGRAMS = {
    "exchange": "交換學生",
    "dual_degree": "雙聯學位",
    "study_abroad": "自費學分研修",
    "internship": "研究實習",
    "short_term": "短期研習",
}
STATES = {
    "current": ("open", "當期簡章有列名額，校內推薦後仍須通過接待校審查。"),
    "closed": ("closed", "本梯次已截止。下期收件及名額以新公告為準。"),
    "reference": ("reference_only", "常設或專案資料，須確認當期開放名額與收件日。"),
    "agreement": ("agreement_only", "締約或交流紀錄，校方尚未確認當期個人交換名額。"),
    "department": ("departmental_reference", "系所合作紀錄，須由所屬單位確認適用範圍。"),
    "historical": ("reference_only", "歷年派出或交換條件。116 年度接待校名單更新中。"),
    "unconfirmed": ("needs_confirmation", "已公告活動期間，須先確認是否成團及何時收件。"),
    "rolling": ("needs_confirmation", "隨到隨審，額滿截止。請先向接待校確認研究職缺。"),
}
REFERENCE = {"agreement", "department", "historical"}
UNSCHEDULED = {"reference", "historical", "agreement", "department"}
FILE_LABELS = {"pdf", "zip", "doc", "docx", "odt", "xlsx", "ods", "rar", "gif"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(items):
    return list(dict.fromkeys(item for item in items if item))


def dumps(obj, *, pretty=False):
    return json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None,
                      separators=None if pretty else (",", ":")) + "\n"


def pack(**kwargs):
    return {key: value for key, value in kwargs.items() if value is not None}


def receipt(path, **fields):
    return {**fields, "file": str(path.relative_to(ROOT)), "sha256": digest(path.read_bytes())}


class Catalogue:
    def __init__(self, home, hosts, budgets, advisories):
        self.home = home
        self.id = home.id
        self.name = home.school_name
        self.root = INPUT / self.id
        self.src = read(self.root / "catalog.json")
        self.hosts = hosts
        self.budgets = budgets
        self.advisories = advisories
        self.time = self.src["checked_at"]
        self.refs = self.src["refs"]
        self.base = dict(school_id=self.id, school_name=self.name, checked_at=self.time)
        self.groups = defaultdict(list)
        self.reports = read(self.root / "reports.json")
        self.inputs = [receipt(self.root / f) for f in ("catalog.json", "reports.json")]
        self.inputs += [receipt(SHARED / f) for f in ("hosts.json", "budgets.json", "advisories.json")]
        self.extracts = {}
        for key, ref in self.refs.items():
            path = self.root / "evidence" / (key + ".json")
            obj = read(path)
            if (obj["source_key"] != key or not obj["reviewed_facts"]
                    or any(obj[k] != v for k, v in ref.items())):
                raise ValueError(f"Inconsistent evidence for {self.id}/{key}")
            self.inputs.append(receipt(path, **ref))
            self.extracts[key] = obj["reviewed_facts"]
        for row in self.src["programs"]:
            if row["country"] != hosts[row["host_id"]]["country"]:
                raise ValueError(f"Country mismatch for {row['name']}")
            group = self.groups[row["name"]]
            if group and group[0]["host_id"] != row["host_id"]:
                raise ValueError(f"Ambiguous host for {self.id}/{row['name']}")
            group.append(row)
        catalogue_home = self.src["home"]
        if (
            any(catalogue_home[key] != getattr(home, key)
                for key in ("id", "school_name", "short_name", "english_name"))
            or not set(catalogue_home["aliases"]).issubset(home.aliases)
            or tuple(catalogue_home["academic_units"]) != tuple(home.colleges)
            or unquote(self.url(catalogue_home["official"])) != unquote(home.official_url)
            or self.src["minimum"] != home.academic_score_minimum
            or len(self.groups) != home.partner_count_hint
        ):
            raise ValueError(f"Registry and catalogue disagree for {self.id}")

    def url(self, key):
        return self.refs[key]["url"]

    def category(self, key):
        if key in {"xh", "fund", "funding", "aidraw", "aid", "scholarship", "subsidy", "grant",
                   "xhguide", "xhplan", "xhapp", "xhform"} or (self.id == "nhu" and key == "law"):
            return "scholarship"
        if key in {"partner", "partners", "sis", "sheet", "list", "degree", "previous", "arch"}:
            return "partner_school"
        if key in {"exp", "expr", "experiences", "exp1", "linz", "silicon"} or key.startswith(("e1", "moe")):
            return "experience_report"
        if key == "qa":
            return "faq"
        return "exchange_application"

    def ref(self, key):
        return dict(title=self.refs[key]["title"], source_url=self.url(key), category=self.category(key))

    def item(self, title, details, key):
        return dict(title=title, details=[details] if isinstance(details, str) else details, source=self.ref(key))

    def pages(self):
        for key, ref in self.refs.items():
            facts = self.extracts[key]
            body = "\n".join([ref["title"], *facts])
            yield ProcessedPage(
                title=ref["title"], source_url=ref["url"], category=self.category(key),
                text=body, summary=facts[0][:280], crawled_at=ref["checked_at"],
                content_hash=digest(body.encode()),
            ).model_dump(mode="json", exclude_defaults=True)

    def dashboard(self):
        h = self.src
        academic = h["eligibility"][2 if self.id in {"ntsu", "fy"} else 1]
        if self.id in {"stust", "hk"}:
            academic = "未查到適用全校的統一學業分數門檻。" + academic
        tuition_source = {"stust": "fees", "fy": "guide", "ksu": "qa"}.get(self.id, h["law"])
        period_key = h["periods"][0]["source"]
        review_source = {"ntus": "call", "ntsu": "guide"}.get(self.id, h["law"])
        periods = []
        for d in h["periods"]:
            recurring = d["scope"] == "recurring_reference"
            state = "reference_only" if recurring else d["state"]
            periods.append(pack(
                **self.item(d["title"], d["detail"], d["source"]),
                scope=d["scope"], academic_year=d["year"], application_round=d["key"],
                program_types=d["kinds"], deadline_at=d["cutoff"],
                audience="selected_applicants" if d["scope"] == "post_selection" else "all_students",
                status=state, status_note=d["window"].get(state, d["detail"]),
                deadline_note=d["detail"], checked_at=self.refs[d["source"]]["checked_at"],
                reminder_eligible=bool(d["window"].get("reminders") and state in {"open", "upcoming"}),
                date_status="verified_exact" if d["cutoff"] else "reference_only" if recurring else "needs_confirmation",
            ))
        docs, explanations = [], []
        for d in h["documents"]:
            title = d["title"] + ("（" + d["condition"] + "）" if d["condition"] else "")
            docs.append(self.item(title, d["detail"], d["source"]))
            explanations.append(dict(
                title=title, summary=d["detail"], source=self.ref(d["source"]),
                key_points=[d["detail"]], document_url=self.url(d["source"]),
                applies_to=[d["condition"]] if d["condition"] else [],
            ))
        rules = [
            ("校內甄選與接待校審查", h["review"], [h["host"]], review_source),
            ("讀書計畫及自傳", h["plan"], [], h["plan_source"]),
            ("行前與返校手續", h["pre"], [h["back"]], h["report_source"]),
        ]
        rules.extend((r["title"], r["items"][0], r["items"][1:], r["source"]) for r in h["extra"])
        return StudentDashboard(
            school_name=self.name, last_checked=self.time, maximum_preferences=h["limit"],
            academic_score_minimum=h["minimum"], academic_score_rule=academic,
            selection_rules=dict(
                academic_reference_year=h["year"],
                pending_quota_planning=self.id == "ksu",
                partner_requirements_need_confirmation=True,
                accepts_academic_gpa=self.id in {"ntsu", "stust", "nhu", "cgust"},
                accepts_class_rank=self.id == "cgust",
                undergraduate_rank_maximum=50 if self.id == "cgust" else None,
            ),
            application_periods=periods,
            program_overview=[
                self.item("交換及研修選擇", h["intro"], h["main"]),
                self.item("收件時間與方式", [h["deadline"], h["submit"]], period_key),
                self.item("校內甄選", h["review"], review_source),
                self.item("接待校確認與行前手續", [h["host"], h["pre"]], h["law"]),
                self.item("學費與自付項目", h["tuition"], tuition_source),
                self.item("返國與學分採認", h["back"], h["report_source"]),
                self.item("聯絡窗口", h["contact"], "contact" if "contact" in self.refs else
                          "info" if "info" in self.refs else h["main"]),
            ],
            eligibility=[self.item("申請資格與注意事項", h["eligibility"], h["law"])],
            language_requirements=[self.item("校內及接待校語言要求", h["language"], h["roster"])],
            required_documents=docs,
            scholarship_info=[self.item(a["title"], a["items"], a["source"]) for a in h["awards"]],
            document_explanations=explanations,
            rule_explanations=[
                dict(title=t, summary=b, key_points=p, source=self.ref(k), document_url=self.url(k))
                for t, b, p, k in rules
            ],
            sources=[self.ref(k) for k in self.refs],
        ).model_dump(mode="json", exclude_none=True) | {"maximum_preferences": h["limit"]}

    def exchange_info(self):
        h = self.src
        return ExchangeInfo(
            school_name=self.name,
            program_type=unique(PROGRAMS[row["kind"]] for row in h["programs"]),
            academic_year=[h["year"]] if h["year"] else [], semester=[h["cycle"]],
            application_period=[p["detail"] for p in h["periods"]],
            eligibility=h["eligibility"], language_requirement=[h["language"]],
            required_documents=[d["title"] + "。" + d["detail"] for d in h["documents"]],
            scholarship_info=[p for a in h["awards"] for p in a["items"]],
            partner_universities=list(self.groups), source_urls=unique(self.url(k) for k in self.refs),
            last_checked=self.time,
        ).model_dump(mode="json", exclude_none=True)

    def context(self, row):
        """Only a roster for a named round can inherit its home deadline."""
        if self.id == "ntus" and row["state"] == "current":
            return self.src["periods"][0]
        if self.id == "ntsu" and row["source"] == "guide":
            return self.src["periods"][0]
        if self.id == "fy" and row["source"] == "call":
            return self.src["periods"][0]
        return None

    def travel(self, row):
        """Check campus-specific warnings before looking up a country-wide rating."""
        a = self.advisories
        country = row["country"]
        key = a["by_host"].get(row["host_id"]) or a["by_country"].get(country, country)
        return a["entries"][key]

    def travel_note(self, row):
        entry = self.travel(row)
        return f'{entry["checked_at"][:10]} 查核。{entry["advice"]}分級可能異動，請以主管機關最新公告為準。'

    def evidence(self, row, key, value, status, note=None, url=None):
        period = self.context(row)
        return pack(
            source_url=url or self.url(key), checked_at=self.refs[key]["checked_at"],
            source_pages=row.get("pages") if key == row["source"] else None,
            academic_year=period["year"] if period else None,
            application_round=period["key"] if period else None,
            status=status, excerpt=value if status == "verified_current" else None,
            reference_excerpt=value if status != "verified_current" else None, note=note,
        )

    def location(self, r):
        host = self.hosts[r["host_id"]]
        found = "latitude" in host
        return pack(
            school_name=r["name"], country=r["country"], city=host.get("city"),
            geocode_status="verified" if found else "needs_review",
            precision="representative", latitude=host.get("latitude"), longitude=host.get("longitude"),
            source_url=host.get("coordinate_source", host.get("website")),
            identity_source_url=host.get("ror") or host.get("website") or self.url(r["source"]),
            geocoded_at=self.time if found else None,
            note=host.get("location_note") or "學校代表位置，實際上課及住宿地點請按錄取校區核對。",
        )


    def option(self, r):
        h = self.src
        period = self.context(r)
        state = r["state"]
        archived = state in REFERENCE
        status_note = STATES[state][1]
        kind = r["kind"]
        program = r.get("fee_type") or PROGRAMS[kind]
        if state == "agreement":
            program = "合作協議備查"
        elif state == "department":
            program = "系所合作備查"
        elif state == "historical":
            program = "歷年" + program
        source = self.url(r["source"])
        when = r.get("deadline") or (h["deadline"] if period else None)
        if not when and kind == "exchange" and state == "reference" and self.id in {"stust", "nhu", "tut"}:
            when = h["deadline"] + " 個別學校仍須另行確認。"
        if kind == "dual_degree" and not when:
            when = "雙聯由合作系所另行通知，請確認課程銜接及當期收件時間。"
        if state == "historical":
            when = "116 年度校內甄選已公告，這所學校是否參與仍待確認。"
        courses = r.get("colleges")
        level = r.get("level") or (h["levels"] if kind == "exchange" and not archived else None)
        language = r.get("language")
        eligibility = unique([language, r.get("note")])
        if not eligibility:
            eligibility = [status_note]
        if archived:
            action = "請先向" + self.home.short_name + "確認合作是否延續、對應系所與當期名額，再準備申請文件。"
        elif kind == "internship":
            action = "研究實習申請可交母校或直接交 VinUniversity，另向校內國際處洽詢獎學金提名。"
        elif kind == "short_term":
            action = "核對活動期間、費用、保險、學分及是否成團，依活動公告向承辦單位報名。"
        elif kind == "dual_degree":
            action = "先由合作系所確認兩校課程、學位要求與費用，取得專案申請表後再送件。"
        elif self.id == "fy" and not period:
            action = "核對該校當期公告及申請表，由系所審核後送國際暨兩岸事務處。"
        else:
            action = h["submit"]
        fee = r.get("cost")
        if not fee and not archived and kind == "exchange" and (self.id != "fy" or period):
            fee = h["tuition"]
        if state == "historical":
            fee = "歷年條件，請勿作為本期報價。" + (fee or "學費減免與補助均須向國際處查核。")
        if self.travel(r)["level"] == 4:
            action = "目前僅供查詢合作紀錄，請勿安排出發或預付旅費。可向國際處詢問替代方案。"
        return pack(
            program_type=program, colleges=courses, degree_levels=level,
            study_period=r.get("period"), quota=r.get("quota"),
            eligibility=" ".join(eligibility), application_deadline=when,
            application_info=action, tuition_info=fee, source_url=source,
            student_summary_zh=pack(
                study_period=r.get("period"), application_deadline=when, eligibility_points=eligibility,
                application_steps=unique([action, r.get("nomination"), r.get("host_deadline"), r.get("host_preparation")]),
                tuition_points=unique([fee, r.get("housing")]),
            ),
        )

    def language_conditions(self, r, source):
        if self.id != "ntus" or r["state"] != "current" or r["source"] == "cn":
            return []
        # The Korean guides list a separate TOEFL paper score of 550.
        # Use the explicit iBT column only. Japanese destinations require a
        # combination of evidence when using the N3 + English option.
        korea = r["country"] == "韓國"
        japan = r["country"] == "日本"
        exams = {"toefl": 72, "ielts": 5.5} if korea else {"toefl": 78, "ielts": 6, "toeic": 785}
        return [pack(
            test=test, test_variant="iBT" if test == "toefl" else None,
            minimum_score=minimum, requirement_level="conflict" if r.get("conflict") else "required",
            scope_choice_required=japan, degree_levels=r["level"].split("、"),
            track="JLPT N3 及英語證明" if japan else "英語證明擇一",
            additional_conditions=[r["language"]], evidence=source,
        ) for test, minimum in exams.items()]

    def partner(self, rows):
        r = rows[0]
        host = self.hosts[r["host_id"]]
        img = host.get("photo", {})
        h = self.src
        options = [self.option(x) for x in rows]
        main = options[0]
        state = r["state"]
        status, note = STATES[state]
        period = self.context(r)
        key = r["source"]
        data = pack(
            catalogue_home=self.id, host_id=r["host_id"],
            campus_photo_author=img.get("artist"), campus_photo_license=img.get("license"),
            campus_photo_license_url=img.get("license_url"), campus_caption=img.get("caption"),
            source_locator=r.get("row"), original_name=r.get("catalog_name"),
            source_scope=state, program_kind=r["kind"], teaching_language=r.get("teaching"),
            confirmed_round=period["key"] if period and state == "current" else None,
            partner_form_url=r.get("form") if state != "closed" else None,
            partner_guide_url=self.url(r["host"]) if r.get("host") else None,
            identity_source=host.get("ror") or host["identity_check"]["url"],
            qualification_note=r.get("conflict") or r.get("agreement_alert") or (
                r.get("host_deadline") if r.get("host_conflict_source") else None),
            course_source_url=self.url(r["course_source"]) if r.get("course_source") else None,
            agreement_source_url=self.url(r["agreement_source"]) if r.get("agreement_source") else None,
            additional_requirements_url=self.url(r["host_conflict_source"]) if r.get("host_conflict_source") else
                next((self.url(k) for k in r.get("also", []) if k in {"other2", "abroad"}), None),
        )
        travel = self.travel(r)
        data.update(safety_source_url=travel["url"], safety_authority=travel["title"],
                    safety_note=self.travel_note(r), safety_level=str(travel["level"]))
        if travel["level"] >= 3:
            note = self.travel_note(r) + note
        fee = host.get("expenses") if travel["level"] < 4 else None
        if fee:
            data["living_cost_url"] = fee["url"]
        for field, target in (("apply", "incoming_url"), ("stay", "housing_url")):
            if field in host:
                data[target] = host[field]["url"]
        if len(rows) > 1:
            note += f" 同校有 {len(rows)} 個方案，請分別核對學制、資格及費用。"
        if data.get("qualification_note"):
            note += " " + data["qualification_note"]
        value_status = "verified_current" if state == "current" else "reference_only"
        if state in {"unconfirmed", "rolling"}:
            value_status = "needs_confirmation"
        fields = {
            "safety": dict(source_url=travel["url"], checked_at=travel["checked_at"],
                           status="verified_current", excerpt=self.travel_note(r))
        }
        for field, in_key, explanation in (
            ("colleges", "colleges", "須由系所確認可選課程及適用學院。"),
            ("degree_levels", "level", "無明確接待學制，請先確認是否提供相符課程。"),
            ("quota", "quota", "本次查核未取得該校獨立名額，不能視為不限額。"),
            ("study_period", "period", "實際研修起訖依接待單位的入學許可。"),
            ("language_requirement", "language", "未核對到本期語檢分數，請先查授課語言。"),
            ("tuition_info", "cost", "無可確認的個別費率，不能推定免學費。"),
            ("housing", "housing", "住宿名額、保證金及宿舍申請日須另查。"),
        ):
            v = r.get(in_key)
            source_key = key
            if in_key == "colleges" and r.get("course_source"):
                source_key = r["course_source"]
            if self.id == "hk" and "abroad" in r.get("also", []) and v and in_key in {"language", "cost", "housing"}:
                source_key = "abroad"
            if self.id == "nhu" and key == "uob":
                source_key = {"housing": "ucredit", "cost": "usummary", "language": "usummary"}.get(in_key, key)
            if self.id == "ntus" and r.get("host") == "woin":
                source_key = {"housing": "wofee", "cost": "woin"}.get(in_key, key)
            if self.id == "ntus" and r.get("host") == "hutech" and in_key == "cost":
                source_key = "hutech"
            source_key = r.get("field_sources", {}).get(in_key, source_key)
            level = value_status if v else "needs_confirmation"
            if v and self.refs[source_key].get("role") == "partner_university":
                level = "reference_only"
            if source_key == "hutech" or (in_key == "colleges" and r.get("course_source") and source_key != "kr"):
                level = "reference_only"
            conflict = (self.id == "ntus" or r.get("host_language_conflict")) and r.get("conflict") and in_key == "language"
            fields[field] = self.evidence(r, source_key, v, "conflict" if conflict else level,
                                          r.get("conflict") if conflict else r.get("row") if v else explanation)
        if r.get("agreement_alert"):
            fields["agreement"] = self.evidence(
                r, r["agreement_source"], r["agreement_alert"], "needs_confirmation",
                "請分別核對最新甄選簡章與接待校的協定效期。",
            )
        if r.get("credit_rule"):
            credit_source = r.get("field_sources", {}).get("credit_rule", key)
            fields["credits"] = self.evidence(r, credit_source, r["credit_rule"],
                                               value_status if credit_source == key else "reference_only")
        housing = r.get("housing")
        stay = host.get("stay")
        if not housing and stay and stay.get("detail") and travel["level"] < 4:
            housing = stay["detail"]
            fields["housing"] = dict(
                source_url=stay["url"], checked_at=stay["checked_at"], status="reference_only",
                reference_excerpt=housing, note="接待校住宿規定另查當學期適用對象及床位。",
            )
        if fee:
            fields["living_cost"] = dict(
                source_url=fee["url"], checked_at=fee["checked_at"], status="reference_only",
                reference_excerpt=fee["cost"], note=fee["scope"],
            )
            if not housing and fee.get("housing"):
                housing = fee["housing"]
                fields["housing"] = {**fields["living_cost"], "reference_excerpt": housing}
        when = main.get("application_deadline")
        cutoff_status = value_status if period or r.get("deadline") else "needs_confirmation"
        if self.id == "fy" and period:
            cutoff_status = "conflict"
        fields["application_deadline"] = self.evidence(
            r, period["source"] if period else h["law"] if not r.get("deadline") else key,
            when, cutoff_status, r.get("conflict") if cutoff_status == "conflict" else note,
        )
        fields["eligibility"] = self.evidence(
            r, key, main["eligibility"] if r.get("language") or r.get("note") else None,
            "conflict" if r.get("conflict") and self.id in {"hk", "tut"} else
            value_status if r.get("language") or r.get("note") else "needs_confirmation",
            r.get("conflict") or note,
        )
        if web := host.get("website"):
            identity = host["identity_check"]
            verified = bool(identity.get("sha256"))
            fields["website"] = pack(
                source_url=identity["url"], checked_at=identity["checked_at"],
                status="verified_current" if verified else "needs_confirmation",
                excerpt=web if verified else None, reference_excerpt=None if verified else web,
                note="已核對接待機構官方網域。" if verified else "僅核到公開索引，尚未驗證網頁內容。",
            )
        else:
            fields["website"] = self.evidence(r, key, None, "missing", "母校名錄未提供此機構的官方網站。")
        if r.get("host_preparation"):
            fields["partner_documents"] = self.evidence(r, r["host"], r["host_preparation"], "reference_only")
        if r.get("host_deadline"):
            ref = r.get("host") or "guide"
            fields["partner_application_deadline"] = self.evidence(
                r, ref, r["host_deadline"], "conflict" if r.get("host_conflict_source") else "reference_only",
                "接待校收件與校內收件須分開核對。")
        if r.get("nomination"):
            fields["nomination_deadline"] = self.evidence(
                r, r["host"], r["nomination"], "reference_only", "接待校提名日期，年度適用性待確認。")
        return PartnerUniversity.model_validate(pack(
            **main, school_name=r["name"], country=r["country"],
            availability_status=status, availability_note=note,
            academic_year=period["year"] if period else None,
            application_round=period["key"] if period else None,
            application_window_status=state if state == "closed" else "open" if period else "needs_confirmation",
            quota_status=("published" if state == "current" and r.get("quota") else
                          "reference_only" if r.get("quota") else "not_published"),
            checked_at=self.time, source_pages=r.get("pages", []), reference_data=data, field_evidence=fields,
            language_conditions=self.language_conditions(r, fields["language_requirement"]),
            language_requirement=r.get("language"),
            language_review_note=r.get("conflict") if self.id in {"hk", "ntus"} or r.get("host_language_conflict") else None,
            partner_application_prerequisite=r.get("note"),
            course_restrictions=" ".join(unique([r.get("colleges"), r.get("course_details"), r.get("credit_rule")])) or None,
            nomination_deadline=r.get("nomination"), partner_application_deadline=r.get("host_deadline"),
            semester_dates=r.get("period") if period else None,
            housing_info=housing, website=host.get("website"), location=self.location(r),
            image_url=img.get("local_path"), image_source_url=img.get("image_source_url"),
            image_page_url=img.get("page"), image_status="verified" if img else "missing",
            program_options=options,
        )).model_dump(mode="json", exclude_none=True)

    def partner_research(self, r):
        host = self.hosts[r["host_id"]]
        web = host.get("website")
        identity = host["identity_check"]
        return PartnerResearchRecord(
            home_university=self.name, school_name=r["name"], country=r["country"],
            research_name=host.get("label", r["name"]),
            official_website=web, official_domain=urlparse(web).hostname if web else None,
            wikidata_url=host.get("wikidata"),
            verification_status="official_verified" if web and identity.get("sha256") else "needs_review",
            discovery_source_url=identity["url"], checked_at=identity.get("checked_at", self.time),
            note=host.get("location_note") or r.get("note") or STATES[r["state"]][1],
        ).model_dump(mode="json", exclude_none=True)


    def document_rows(self, r):
        h = self.src
        key = r["source"]
        kind = r["kind"]
        if r.get("documents"):
            return r["documents"]
        if self.id == "fy" and key == "s26":
            return [dict(title=n, detail="按該活動申請說明準備，先送系所審核。", source=key)
                    for n in ("校內及接待校申請表", "家長同意書及學生切結書", "中文自傳")]
        if kind == "dual_degree" and self.id in {"ksu", "stust"}:
            key = "dual" if self.id == "ksu" else "degree"
            return [dict(title="雙聯申請資料", detail="由合作系所核對最新申請表及學分對接要求。", source=key),
                    dict(title="歷年成績及語言證明", detail="依合作學程確認版本、語言或免繳資格。", source=key)]
        if self.id == "fy" and key != "call":
            return [dict(title="當期校內及接待校申請表", source=key,
                         detail="歷年公開資料供查詢，另洽系所索取當期表件。")]
        docs = [dict(doc) for doc in h["documents"]]
        if self.id == "ntus" and self.context(r):
            docs = [d for d in docs if key != "cn" or d["title"] != "外語能力證明"]
            for d in docs:
                d["source"] = key
                if d["title"] == "交換學生申請表":
                    d["detail"] = {
                        "jp": "附件一，中文加日文或英文。",
                        "uk": "附件一，中、英文版。", "vn": "附件一，中、英文版。",
                    }.get(key, "依該組簡章附件一填寫。")
                if d["title"] == "推薦函" and "水原" not in r["name"]:
                    d["detail"] = "1 份，依當期簡章確認推薦人及簽章。"
                if d["title"] == "自傳含出國學習計畫":
                    d["detail"] = "附件二，至少 800 字。" + {
                        "jp": "中文加日文或英文。", "uk": "中、英文版。", "vn": "中、英文版。",
                    }.get(key, "中文版。")
        return docs

    def workflow(self, rows, partner):
        h = self.src
        r = rows[0]
        k = r["source"]
        period = self.context(r)
        year, cycle = (period["year"], period["key"]) if period else (None, None)
        confirmed = period is not None
        cutoff = period and period["cutoff"]
        form = k if self.id == "ntus" and confirmed else h["form"]
        direct = r["kind"] == "internship"
        special = r["kind"] == "dual_degree"
        archive = self.id == "fy" and k != "call"
        if (special and self.id != "nhu") or archive or direct:
            form = r["host"] if direct else "dual" if self.id == "ksu" else k
        title = partner["program_type"]
        docs = self.document_rows(r)
        contact = h["contact"]
        reqs = []
        for i, doc in enumerate(docs):
            source, label = doc["source"], doc["title"]
            condition = doc.get("condition")
            applicable = confirmed and not condition and not r.get("conflict")
            form_key = form if i == 0 else source
            has_form = doc.get("has_form", i == 0 or any(
                t in label for t in ("申請表", "切結書", "同意書", "聲明書")
            ))
            real_form = self.refs[form_key]["format"] in FILE_LABELS or form_key == "portal"
            reqs.append(pack(
                name=label, source_urls=unique([self.url(source), self.url(k)]),
                stage="student_application" if direct else None, conditional=bool(condition), condition=condition,
                official_form_url=self.url(form_key) if has_form else None,
                official_form_verified=has_form and real_form and not archive,
                needs_confirmation=not applicable,
                applicability_status="verified_current" if applicable and r["state"] == "current" else
                                     "reference_only" if not confirmed or r["state"] == "closed" else "needs_confirmation",
                applicability_year=year, applicability_note=doc["detail"],
                copies=2 if self.id == "cgust" and not direct and label == "推薦函" else
                       3 if self.id == "stust" and label == "評量推薦表" else None,
                signatures=["家長"] if "家長" in label else [],
                stamps=["家長"] if "家長" in label and self.id == "ksu" else [],
            ))
        prep = h["pre"]
        back = h["back"]
        review = h["review"]
        host_step = h["host"]
        if archive:
            review = "由系所審核後，依公告送國際暨兩岸事務處。"
            host_step = "請先向承辦確認合作校、當年表件及接待方審查日期。"
            if k == "s26":
                prep = "依當期公告簽訂行政契約、參加行前講習，役男另辦出境。"
                back = "返臺後 2 週內交海外研習報告至系所及國際處，並配合分享。"
            else:
                prep = "核對證件、接待校保險、住宿與課程採認。"
        if special:
            review = "由合作系所先確認雙聯課程與學位要求。"
            host_step = "依合作校雙聯專案的學制、費率、語言門檻及材料要求送審。"
            prep = "兩校確認課程對接、在籍與繳費方式，再安排住宿、保險及簽證。"
            back = "向兩校索取成績與學位證明，依合作計畫處理學分、畢業及成果報告。"
        if direct:
            review = "研究實習及 I-GESA 獎學金分開審查。請直接向研究團隊確認是否仍有職缺。"
            host_step = "收到研究實習通知後，核對實地參與天數與接待單位。擬申請獎學金者另洽長庚科大國際處。"
        guide = r.get("host")
        sub = partner["application_info"]
        host = self.hosts[r["host_id"]]
        applying = host.get("apply", {}).get("url")
        identity = host["identity_check"]
        verified_site = partner.get("website") if identity.get("sha256") else None
        partner_url = self.url(guide) if guide else applying or verified_site or self.url(k)
        method = "online" if self.id == "stust" and not special else (
            "paper" if self.id in {"ntsu", "ntus", "ksu", "fy"} else "unknown")
        if archive or special:
            method = "unknown"
        steps = []
        src_keys = []

        def add(phase, heading, body, points, keys, action, *, submission=False, receiving=False):
            keys = unique(keys)
            src_keys.extend(keys)
            order = len(steps) + 1
            exact = bool(submission and cutoff)
            verified = confirmed and not r.get("conflict") and not receiving
            first = period["source"] if exact else keys[0]
            links = unique([self.url(first), *(self.url(key) for key in keys), action])
            uid = f"{self.id}-{r['host_id'].replace('.', '-')}-{order}"
            steps.append(pack(
                order=order, phase=phase, rule_id=uid, title=heading, summary=body, details=unique(points),
                responsible_party="學生", responsible_unit=contact if not receiving else r["name"],
                timing=partner.get("application_deadline") if submission else r.get("host_deadline") if receiving else None,
                deadline_at=cutoff if exact else None,
                deadline_status="verified_exact" if exact else "reference_only" if submission or receiving else "not_applicable",
                deadline_source_url=self.url(first) if exact else None,
                deadline_checked_at=self.refs[first]["checked_at"] if exact else None,
                deadline_reminder_eligible=exact and r["state"] == "current",
                scope=pack(home_universities=[self.name], partner_universities=[r["name"]],
                           academic_years=[year] if year else [], application_rounds=[cycle] if cycle else []),
                document_requirements=reqs if submission else [],
                required_documents=[
                    d["name"] + ("（" + d["condition"] + "時適用）" if d["conditional"] else "")
                    for d in reqs
                ] if submission else [],
                official_form_urls=unique(d.get("official_form_url") for d in reqs) if submission else [],
                submission=pack(
                    method=method, office=contact if not direct else r["name"],
                    deadline_note=partner.get("application_deadline"),
                    arrival_deadline_at=cutoff if exact and method == "paper" else None,
                    portal_url=action if method == "online" else None,
                ) if submission else None,
                support_status="verified" if verified else "needs_confirmation",
                needs_confirmation=not verified, confirmation_contact=contact,
                checked_at=self.time, source_urls=links, action_url=action,
            ))

        other_options = partner["program_options"][1:]
        option_sources = [x["source"] for x in rows[1:]] + [key for x in rows for key in x.get("also", ())]
        comparisons = []
        for opt in other_options:
            comparisons.append(" ".join(unique([
                opt["program_type"], opt.get("study_period"), opt.get("degree_levels"), opt.get("colleges"),
                opt.get("quota"), opt.get("eligibility"), opt.get("tuition_info"), opt.get("application_deadline"),
            ])))
        if other_options:
            primary = " ".join(unique([title, r.get("period")]))
            sub += f" 這份送件清單適用於「{primary}」，其他方案的表件及時程請依各自公告確認。"
        add("資格確認", "核對適用學制、名額與語言", partner["availability_note"],
            [r.get("level"), r.get("colleges"), r.get("course_details"), r.get("credit_rule"),
             r.get("quota"), r.get("language"), r.get("note"), *comparisons],
            [k, h["law"], *option_sources], self.url(k))
        add("申請送件", "準備" + title + "文件", sub, [
            partner.get("application_deadline"), *[d["title"] + "。" + d["detail"] for d in docs],
            *[" ".join(unique([opt["program_type"], opt.get("study_period"), opt.get("application_info")]))
              for opt in other_options]],
            [form, k, *[d["source"] for d in docs], *option_sources], self.url(form), submission=True)
        add("甄選與錄取", "確認審查及接待校手續", review,
            [host_step, r.get("nomination"), r.get("host_deadline"), r.get("host_preparation"), r.get("note")],
            [k, h["main"], guide, r.get("host_conflict_source")],
            partner["reference_data"].get("partner_form_url") or partner_url, receiving=True)
        travel = self.travel(r)
        avoid = travel["level"] == 4
        add("行前準備", "確認旅遊警示與替代方案" if avoid else "確認選課、住宿與保險",
            self.travel_note(r) if avoid else prep,
            [] if avoid else [r.get("period"), r.get("cost"), partner.get("housing_info"), self.travel_note(r)],
            [k, h["law"], guide, *r.get("also", [])],
            travel["url"] if avoid else host.get("stay", {}).get("url") or partner_url)
        steps[-1]["source_urls"] = unique([*steps[-1]["source_urls"], travel["url"],
                                           host.get("expenses", {}).get("url")])
        add("返校結案", "繳交成果及辦理學分採認", back, [contact],
            [k if archive or special else h["report_source"], h["law"]],
            self.url(k if archive or special else h["report_source"]))
        sources = []
        for key in unique(src_keys):
            ref = self.refs[key]
            external = ref.get("role") == "partner_university" or key == guide or key in {
                "wofee", "woincl", "krd", "kr1", "hutechloc", "uqh", "nzst", "tsufields",
                "tsuend", "tsuapply", "nssuclass", "suwonclass", "woclass",
            }
            sources.append(pack(
                title=ref["title"], source_url=ref["url"],
                role="partner_university" if external else "home_university",
                authority="partner_official" if external else "home_official_notice",
                effective_academic_year=year if period and key in (k, period["source"]) else None,
                application_round=cycle if period and key in (k, period["source"]) else None,
                checked_at=ref["checked_at"], content_hash=ref["original_sha256"],
            ))
        for kind in ("apply", "stay", "expenses"):
            ref = host.get(kind)
            if ref and not any(x["source_url"] == ref["url"] for x in sources):
                sources.append(dict(title=ref["title"], source_url=ref["url"], role="partner_university",
                                    authority="partner_official", checked_at=ref["checked_at"],
                                    content_hash=ref.get("sha256") or ref["original_sha256"]))
        sources.append(dict(title=travel["title"], source_url=travel["url"], role="government",
                            authority="government_advisory",
                            checked_at=travel["checked_at"], content_hash=travel["original_sha256"]))
        if not guide and not applying and verified_site and not any(x["source_url"] == partner_url for x in sources):
            sources.append(dict(title=r["name"], source_url=partner_url, role="partner_university",
                                authority="partner_official", checked_at=identity["checked_at"]))
        return UniversityApplicationWorkflow(
            workflow_id=f"{self.id}-{r['host_id'].replace('.', '-')}",
            home_university=self.name, school_name=r["name"], country=r["country"], program_type=title,
            partner_website=partner.get("website"), academic_year=year, application_round=cycle,
            effective_application_rounds=[cycle] if cycle else [],
            applicability_status="needs_confirmation",
            applicability_note=partner["availability_note"], review_status="published", published_at=self.time,
            steps=steps, sources=sources, last_checked=self.time, coverage_status="official_partial",
            coverage_note="校內及接待校分階段查核。未公告的收件方式、名額及期限須另行確認。",
        ).model_dump(mode="json", exclude_none=True, exclude_defaults=True) | {
            # Preserve the review hold even though it is also the model default.
            "applicability_status": "needs_confirmation",
        }

    def budget(self, r):
        travel = self.travel(r)
        if travel["level"] == 4:
            return dict(
                **travel, benchmark="advisory", scope="第四級紅色警示期間暫停提供行程預算。",
                cost=self.travel_note(r), housing="請勿預訂住宿或預付訂金。",
                transport="請勿安排前往當地的交通。", tip="可向國際處詢問替代方案。",
            )
        key = r["host_id"]
        host = self.hosts[key]
        if key in self.budgets:
            return self.budgets[key]
        city = host.get("city")
        if city in ("Courbevoie", "Créteil"):
            return self.budgets["Paris"]
        return self.budgets.get(city) or self.budgets[r["country"]]

    def destination(self, r, partner):
        host = self.hosts[r["host_id"]]
        b = self.budget(r)
        location = self.location(r)
        identity = host["identity_check"]["url"]
        stay = host.get("stay")
        apply = host.get("apply")
        travel = self.travel(r)
        safety = travel["level"] >= 3
        fee = b if travel["level"] == 4 else (host.get("expenses") or b)
        city = host.get("city")
        where = city or r["country"]
        advisory = location["note"] if not city or host.get("location_note") else ""
        lodging = partner.get("housing_info")
        lodging_urls = []
        if lodging:
            lodging_urls.append(partner["field_evidence"]["housing"]["source_url"])
        if stay:
            lodging_urls.append(stay["url"])
        if not lodging or "housing" in fee:
            lodging_urls.append(fee["url"])
        refs = {}

        def source(title, url, summary=None):
            if url and url not in refs:
                refs[url] = pack(title=title, source_url=url, summary=summary)

        source(fee["title"], fee["url"], fee["scope"])
        source(b["title"], b["url"], b["scope"])
        source(travel["title"], travel["url"], self.travel_note(r))
        for row in (stay, apply):
            if row:
                source(row["title"], row["url"])
        if lodging:
            source(self.refs[r["source"]]["title"] if lodging_urls[0] == self.url(r["source"])
                   else r["name"] + "住宿資訊", lodging_urls[0])
        if r.get("host"):
            source(self.refs[r["host"]]["title"], self.url(r["host"]))
        for key in self.course_refs(r):
            source(self.refs[key]["title"], self.url(key))
        source(r["name"], host.get("website") or identity)
        if host["identity_check"].get("sha256"):
            source(r["name"] + " 機構資料", identity)
        source(where + " 校區位置", location.get("source_url"))
        if photo := host.get("photo"):
            if photo.get("license"):
                source("校園照片來源與授權", photo["page"], " · ".join(filter(None, [
                    photo.get("artist"), photo["license"], photo.get("license_url")])))
        stay_text = (stay or {}).get("detail") or fee.get("housing", b["housing"])
        if stay and not stay.get("detail"):
            stay_text += " 可從「" + stay["title"] + "」核對適用房型與資格。"
        housing = " ".join(unique([lodging, stay_text]))
        transport = fee.get("transport", b["transport"])
        tip = fee.get("tip", b["tip"])
        confirmed = fee.get("benchmark") == "host_monthly" and not safety
        evidence = pack(
            source_url=fee["url"], checked_at=fee["checked_at"],
            status="verified_current" if confirmed else "reference_only",
            note=fee["scope"], excerpt=fee["cost"] if confirmed else None,
            reference_excerpt=None if confirmed else fee["cost"],
        )
        route = unique([location.get("source_url"), host.get("website"), b["url"],
                        fee["url"] if fee.get("transport") else None])
        official = unique([apply and apply["url"], self.url(r["host"]) if r.get("host") else None,
                           host.get("website") or identity])
        sections = [
            dict(key="cost", title="生活預算與計價範圍", summary=fee["cost"], points=[fee["scope"]],
                 source_urls=[fee["url"]], evidence_type="official"),
            dict(key="housing", title="住宿與入住", summary=housing,
                 source_urls=unique(lodging_urls + [b["url"]]), evidence_type="official"),
            dict(key="transport", title="校區與通勤", summary=transport,
                 points=[advisory] if advisory else [], source_urls=route, evidence_type="practical_inference"),
        ]
        if r.get("course_details"):
            sections.insert(0, pack(
                key="courses_and_workload", title="選課範圍與學分", summary=r["colleges"],
                points=unique([r["course_details"], r.get("credit_rule")]), caution=r.get("agreement_alert"),
                evidence_type="official", source_urls=unique(self.url(k) for k in self.course_refs(r)),
            ))
        if host.get("support") and not safety:
            service = host["support"]
            source(service["title"], service["url"])
            sections.append(dict(
                key="neighborhood_and_daily_life", title=service["title"], summary=service["detail"],
                source_urls=[service["url"]], evidence_type="official",
            ))

        def task(title, detail, urls):
            return dict(title=title, detail=detail, source_urls=unique(urls), evidence_type="practical_inference")

        arrival, pack_list, local = [], [], []
        if not safety and city:
            arrival = [
                task("核對報到位置", "比對錄取信上的校區、報到處和 " + city +
                     " 的住宿地址，班機延誤時先聯繫住宿方。", route),
                task("辦理入住", "點交設備並拍照保存，記錄住宿窗口與緊急聯絡方式。", lodging_urls),
                task("確認上課地點", "登入選課系統，核對第一堂課教室、加退選與到校路線。", official),
            ]
            pack_list = [task("報到資料與備份", "將護照、入學許可、保險與住宿確認信各存離線副本。", official)]
            local = [task("依房內設備採買", "確認寢具、網路及共用廚具的供應，再購買缺少的用品。", lodging_urls)]
        safety_section = dict(key="safety", title=travel["title"], summary=self.travel_note(r),
                              source_urls=[travel["url"]], evidence_type="official")
        sections.insert(0 if safety else len(sections), safety_section)
        if travel["level"] == 4:
            housing = "僅保留校際合作紀錄。請勿預訂住宿或預付訂金。"
            transport = "請依旅遊警示，暫勿安排前往當地的交通。"
            tip = "如有遠距交流需求，請向國際處確認課程與採認方式。"
            sections = [safety_section]
        return DestinationProfile(
            school_name=r["name"], country=r["country"], city=city, home_university=self.name,
            cost_summary=fee["cost"], cost_evidence=evidence,
            housing_summary=housing, transport_summary=transport,
            campus_life_summary=" ".join(unique([advisory, tip])),
            sources=list(refs.values()), student_guide_sections=sections,
            first_72_hours=arrival, packing_from_taiwan=pack_list, buy_after_arrival=local,
            last_checked=self.time, coverage_status="official_partial",
            coverage_note=(self.travel_note(r) if safety else "") + fee["scope"] +
                          ("住宿名額須另行申請或確認。" if not safety else ""),
        ).model_dump(mode="json", exclude_none=True)

    def course_refs(self, r):
        if not r.get("course_details"):
            return []
        return unique([r["source"], r["course_source"], r.get("agreement_source"),
                       *(k for k in r.get("also", []) if k in {"kr2", "tsuapply"})])

    def life(self, r, profile):
        """Cross-school snapshots must never carry a home-school fee, seat or document."""
        from exchange_info.life_context import LifeResearchSnapshot

        host = self.hosts[r["host_id"]]
        b = self.budget(r)
        travel = self.travel(r)
        items = [dict(theme="safety", kind="official", text=self.travel_note(r),
                      sources=[dict(title=travel["title"], url=travel["url"])],
                      checked_at=travel["checked_at"], scope=travel["region"])]
        for theme, key in (("cost", "cost"), ("housing", "housing"), ("transport", "transport"),
                           ("campus_culture", "tip")):
            if travel["level"] == 4:
                break
            service = {"housing": host.get("stay"), "campus_culture": host.get("support")}.get(theme)
            if service and service.get("detail") and (theme == "housing" or travel["level"] < 3):
                items.append(dict(
                    theme=theme, kind="official", text=service["detail"],
                    sources=[dict(title=service["title"], url=service["url"])],
                    checked_at=service["checked_at"], scope="接待校公開資訊，交換生適用範圍須按當期通知確認。",
                ))
                continue
            ref = host.get("expenses", {})
            ref = ref if key in ref else b
            sources = [dict(title=ref["title"], url=ref["url"])]
            if theme == "housing" and host.get("stay") and host["stay"]["url"] != ref["url"]:
                sources.append(dict(title=host["stay"]["title"], url=host["stay"]["url"]))
            items.append(dict(
                theme=theme, kind="official" if theme == "cost" and ref.get("benchmark") == "host_monthly" else "mixed",
                text=ref[key], sources=sources, checked_at=ref["checked_at"], scope=ref["scope"],
            ))
        return LifeResearchSnapshot(
            school_name=r["name"], country=r["country"], checked_at=profile["last_checked"],
            status="partial", notes=unique([host.get("location_note"), b["scope"]]), evidence=items,
        ).model_dump(mode="json")

    def report_rows(self):
        for row in self.reports:
            name = row["school_name"]
            if name not in self.groups:
                raise ValueError(f"Unmatched student report at {self.id}: {name}")
            media = row["source_type"] == "video"
            period = row.get("year")
            program = row.get("program_name") or PROGRAMS.get(row["kind"], "海外研修")
            title = " ".join(filter(None, [period, name, program + ("影片" if media else "心得"),
                                            f"第 {row['number']} 份"]))
            topic_details = {}
            status = "full_text"
            if media and row["verification"] != "video_excerpt":
                status = "metadata_only"
                summary = "校方列出的" + program + "分享影片。"
                if row["verification"] == "official_link_only":
                    summary += "目前僅確認校方提供此連結，尚未驗證能否播放。"
                else:
                    summary += "已確認校方影音檔可連線，尚未驗證完整播放。"
            else:
                if media:
                    status = "video_excerpt"
                    points = row["media_check"]["reviewed_seconds"]
                    if not points or any(not 0 <= t < row["media_check"]["duration_seconds"] for t in points):
                        raise ValueError(f"Invalid review timestamps for {title}")
                summary = row["summary_zh"]
                if not summary.strip() or row["summary_theme"] not in row["themes"]:
                    raise ValueError(f"Missing reviewed summary for {title}")
                topic_details[row["summary_theme"]] = summary
            listed = row["source_url"] == row["portal"] and not media and not row.get("platform")
            if listed:
                summary += row["locator"]
            yield StudentExperienceSource(
                school_name=name, country=row["country"], source_type=row["source_type"], title=title,
                report_id=row["sha256"][:20] if listed else None,
                source_url=row["source_url"], platform=row.get("platform", self.name), summary=summary, summary_zh=summary,
                original_summary=summary, language="unknown" if status == "metadata_only" else "zh", exchange_term=period,
                perspective="official_student_story", content_status=status,
                themes=row["themes"], theme_summaries=topic_details, theme_summaries_zh=topic_details,
                content_hash=row["sha256"], discovered_at=row["checked_at"],
                source_kind="video" if media else "personal_story",
            ).model_dump(mode="json", exclude_none=True)

    def report_index(self, reports):
        by_name = defaultdict(list)
        for report in reports:
            by_name[report["school_name"]].append(report)
        portals = {x["school_name"]: x["portal"] for x in self.reports}
        portal = next((self.url(k) for k in ("exp", "expr", "experiences", "exp1", "e113") if k in self.refs), None)
        digests = {}
        entries = []
        for name, rows in self.groups.items():
            records = by_name[name]
            row = rows[0]
            basic = dict(school_name=name, country=row["country"], report_count=len(records))
            entries.append(dict(
                **basic, home_university=self.name, official_experience_portal_url=portals.get(name, portal),
                partner_page_url=self.url(row["source"]), checked_at=self.time,
                sample_reports=[{k: record[k] for k in ("title", "source_url", "source_type")}
                                for record in records[:5]],
            ))
            if records:
                examples = [r for r in records if r["theme_summaries_zh"]]
                detail = ""
                if examples:
                    sample = examples[0]
                    detail = sample["exchange_term"] + "的分享提到，" + next(iter(sample["theme_summaries_zh"].values()))
                digests[name] = dict(
                    **basic, summary_zh=f"教育部或校方公開 {len(records)} 筆研修分享。" + detail,
                    source_urls=unique(x["source_url"] for x in records),
                )
        return entries, digests, portal


    def products(self):
        h = self.src
        pages = list(self.pages())
        dashboard = self.dashboard()
        partners = []
        studies = []
        flows = []
        destinations = []
        daily = []
        assets = []
        locations = []
        for i, rows in enumerate(self.groups.values(), 1):
            row = rows[0]
            partner = self.partner(rows)
            site = self.hosts[row["host_id"]]
            profile = self.destination(row, partner)
            partners.append(partner)
            studies.append(self.partner_research(row))
            flows.append(self.workflow(rows, partner))
            destinations.append(profile)
            daily.append(self.life(row, profile))
            locations.append(self.location(row))
            photo = site.get("photo", {})
            if photo and digest((ROOT / "src/exchange_info" / photo["local_path"].lstrip("/")).read_bytes()) != photo["sha256"]:
                raise ValueError(f"Changed campus asset for {row['host_id']}")
            assets.append(pack(
                sn=i, school_name=row["name"], country=row["country"], status=partner["image_status"],
                local_path=photo.get("local_path"), image_source_url=photo.get("image_source_url"),
                source_page_url=photo.get("page"), attribution=photo.get("artist"),
                license=photo.get("license"), license_url=photo.get("license_url"),
                sha256=photo.get("sha256"),
            ))
        reports = list(self.report_rows())
        index, digests, portal = self.report_index(reports)
        urls = unique(self.url(k) for k in self.refs)
        total = len(partners)
        mainland = sum(r["country"] == "中國大陸" for r in partners)
        duals = [r for r in h["programs"] if r["kind"] == "dual_degree"]
        statuses = Counter(x["availability_status"] for x in partners)
        images = sum(a["status"] == "verified" for a in assets)
        places = sum(x["geocode_status"] == "verified" for x in locations)
        counts = dict(
            school_id=self.id, school_name=self.name,
            total_partners=total, partner_count=total, total_programs=len(h["programs"]),
            international_partners=total - mainland, mainland_partners=mainland,
            dual_degree_partner_universities=len({x["name"] for x in duals}), dual_degree_programs=len(duals),
            experience_report_covered_partners=len(digests), experience_report_count=len(reports),
            open_partners=statuses["open"], reference_only_partners=statuses["reference_only"],
            availability_counts=dict(statuses), verified_locations=places,
            verified_official_websites=sum(x["verification_status"] == "official_verified" for x in studies),
            verified_campus_images=images, workflow_count=len(flows), destination_profile_count=len(destinations),
            student_life_count=len(daily), active_term=h["cycle"], verified_at=self.time[:10],
        )
        rules = {key: h[key] for key in ("eligibility", "language", "levels", "year", "period", "plan", "back",
                                                  "contact", "submit", "pre", "review", "tuition", "deadline", "host")}
        rules.update(
            **self.base, application_periods=dashboard["application_periods"], selection_rules=dashboard["selection_rules"],
            source_urls=urls, verified_at=self.time, maximum_preferences=h["limit"], academic_score_minimum=h["minimum"],
            academic_score_rule=dashboard["academic_score_rule"],
            windows={d["key"]: d["window"] for d in h["periods"] if d["window"]},
            links={k: self.url(k) for k in self.refs}, documents=h["documents"],
            program_types=unique("short_term_credit" if kind == "short_term" else "exchange" if kind == "study_abroad"
                                 else kind for kind in [row["kind"] for row in h["programs"]]),
            cycle=h["cycle"], periods=h["periods"], source_titles={k: r["title"] for k, r in self.refs.items()},
            **{k: self.url(h[k]) for k in ("law", "roster", "main", "form", "plan_source", "report_source")},
        )
        docs = dict(school_name=self.name, required_documents=dashboard["required_documents"],
                    source_urls=unique(self.url(d["source"]) for d in h["documents"]))
        conditions = dict(
            **self.base, source_url=self.url(h["law"]),
            common_documents=[d["title"] for d in h["documents"] if not d["condition"]],
            track_specific_conditions=[dict(name=d["title"], condition=d["condition"], note=d["detail"],
                                            source_url=self.url(d["source"]))
                                       for d in h["documents"] if d["condition"]],
        )
        awards = dict(school_name=self.name, scholarships=dashboard["scholarship_info"],
                      source_urls=unique(self.url(a["source"]) for a in h["awards"]))
        provenance = dict(
            **self.base, generated_at=self.time, active_cycle_note=h["deadline"], sources=self.inputs,
            build_command="python scripts/build_school_bundles.py", source_url=self.url(h["main"]),
        )
        tables = {
            "pages": pages, "partners": partners, "partner_research": studies, "application_workflows": flows,
            "destination_profiles": destinations, "student_life": daily, "experience_sources": index,
            "student_experience_sources": index, "student_experiences": reports,
        }
        objects = {
            "student_dashboard": dashboard, "exchange_info": self.exchange_info(), "home_rules": rules,
            "documents": docs, "document-conditions": conditions, "scholarships": awards,
            "catalog-completeness": counts,
            "campus-assets": dict(**self.base, total_schools=total, verified_count=images, assets=assets),
            "campus-locations": dict(**self.base, total_schools=total, verified_count=places,
                                     locations=locations, schools=locations),
            "student-experiences": dict(**self.base, source_url=portal, total_experience_reports=len(reports),
                                        covered_partner_schools=len(digests), records=reports),
            "student-experience-digests": dict(digests=digests),
            "verification_status": dict(**self.base, status="official_partial", counts=counts),
            "import_provenance": provenance, "import-provenance": provenance,
        }
        field_table = io.StringIO()
        writer = csv.writer(field_table, lineterminator="\n")
        writer.writerow(("field_name", "total_records", "populated_records", "coverage_ratio", "notes"))
        for key in ("school_name", "country", "program_type", "website", "quota", "language_requirement",
                    "colleges", "degree_levels", "study_period", "eligibility", "application_deadline",
                    "tuition_info", "housing_info", "source_url", "location", "image_url"):
            present = places if key == "location" else sum(bool(x.get(key)) for x in partners)
            writer.writerow((key, total, present, f"{present/total:.4f}", "含歷年參考，當期狀態見各校欄位來源。"))
        return {
            **{k + ".json": dumps(v, pretty=True) for k, v in objects.items()},
            **{k + ".jsonl": "".join(dumps(r) for r in rows) for k, rows in tables.items()},
            "field-coverage.csv": field_table.getvalue(),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exit nonzero if a generated product differs")
    parser.add_argument("--school", choices=[home.id for home in CATALOG_UNIVERSITIES])
    args = parser.parse_args()
    hosts = read(SHARED / "hosts.json")
    budgets = read(SHARED / "budgets.json")
    advisories = read(SHARED / "advisories.json")
    changed = []
    for home in CATALOG_UNIVERSITIES:
        if args.school and args.school != home.id:
            continue
        catalogue = Catalogue(home, hosts, budgets, advisories)
        contents = catalogue.products()
        directory = DATA / home.id
        if not args.check:
            directory.mkdir(exist_ok=True)
        for filename, body in contents.items():
            path = directory / filename
            data = body.encode("utf-8")
            if path.exists() and path.read_bytes() == data:
                continue
            changed.append(str(path.relative_to(ROOT)))
            if not args.check:
                path.write_bytes(data)
        print(f"{home.id}: {len(catalogue.groups)} partners, {len(catalogue.src['programs'])} programs, "
              f"{len(catalogue.reports)} reports, {len(contents)} files")
    if args.check and changed:
        raise SystemExit("Please regenerate the following files\n" + "\n".join(changed))


if __name__ == "__main__":
    main()
