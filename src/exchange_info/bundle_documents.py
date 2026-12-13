"""Prepare home-specific worksheets without borrowing another school's forms."""
from __future__ import annotations

from datetime import datetime

from .models import ApplicationDocumentTemplate, ApplicationFieldGuidance, ApplicationWritingRules
from .school_bundle import BUNDLES


def _writing_rule(key: str, template_id: str, rules: dict) -> ApplicationWritingRules:
    report = template_id == "return-report"
    field_ids = (
        ["courses_summary", "life_summary", "reflection"] if report else
        ["motivation", "school_reason", "learning_goals", "course_plan", "expected_outcomes", "return_plan"]
    )
    # NTUS counts the autobiography INCLUDING its plan. A 300-character
    # self-recommendation at HK is also distinct from a 300-character plan.
    count_note = None
    if key == "nhu":
        count_note = "系統加總下列中文草稿欄位。正式版另核對附件、格式和校方計字範圍。"
    if key == "ksu" and report:
        count_note = "計算三個心得欄位。另附經驗短片。"
    return ApplicationWritingRules(
        rules=[rules["back" if report else "plan"]],
        evidence=BUNDLES[key].home.school_name + ("返國報告與採認規定" if report else "出國研修申請說明"),
        source_url=rules["report_source" if report else "plan_source"],
        last_checked_at=rules["checked_at"][:10],
        min_chars=2000 if key == "nhu" else None,
        max_chars=1000 if report and key == "ksu" else None,
        count_field_ids=field_ids if count_note else [],
        count_note=count_note,
    )


def bundle_writing_rules() -> dict[tuple[str, str], ApplicationWritingRules]:
    return {
        (key, template_id): _writing_rule(key, template_id, bundle.payload("home_rules.json"))
        for key, bundle in BUNDLES.items()
        for template_id in ("study-plan", "return-report")
    }


def bundle_templates(key: str, templates: list[ApplicationDocumentTemplate]) -> list[ApplicationDocumentTemplate]:
    bundle = BUNDLES[key]
    rules = bundle.payload("home_rules.json")
    programs = rules["program_types"]
    home = bundle.home.school_name
    items = "、".join(doc["title"] for doc in rules["documents"])
    descriptions = {
        "exchange-application-data": ("校內提件前", f"{home}申請資料包含{items}。{rules['submit']}", "main"),
        "study-plan": ("撰寫申請資料時", rules["plan"], "plan_source"),
        "course-preapproval": ("確認選課與抵免前", rules["host"] + "保留課綱與學分數，向系所確認預審方式。", "law"),
        "predeparture-notice": ("獲推薦或錄取後", rules["pre"], "law"),
        "return-report": ("結束研修後", rules["back"], "report_source"),
        "credit-transfer": ("取得接待校成績證明後", rules["back"], "law"),
    }
    output = []
    for template in templates:
        if template.id not in descriptions:
            continue
        stage, description, source = descriptions[template.id]
        fields = [field.model_copy(deep=True) for field in template.fields]
        for field in fields:
            if field.id in ("credit_mapping", "requested_mapping"):
                field.placeholder = f"每行填海外課程及對應的{home}課程或選修學分"
            if field.id == "degree_level" and key in {"tut", "cgust", "fy"}:
                field.options = ["五專", "二技", "四技", "大學部", "碩士班", "博士班", "其他"]
                if key == "tut":
                    field.options.insert(3, "七技")
            if field.id == "class_rank_percent":
                field.help_text = rules["eligibility"][1] if key == "cgust" else "校方或系所要求排名時，依正式證明填寫。"
            if field.id == "academic_average":
                if key in ("tut", "ksu"):
                    field.label = "前一學期學業平均"
                    field.guidance = ApplicationFieldGuidance(summary=rules["eligibility"][1])
                field.required = rules["academic_score_minimum"] is not None
            if field.id in ("language_test", "language_score", "language_result_date"):
                field.required = False
            if field.id == "language_test":
                field.options = ["TOEIC", "IELTS", "TOEFL iBT", "TOEFL ITP", "全民英檢", "JLPT", "TOPIK",
                                 "TOCFL", "其他"]
                field.help_text = rules["language"]
            if field.id == "school_choices" and rules["maximum_preferences"]:
                field.help_text = f"此期最多填 {rules['maximum_preferences']} 個志願。"
            if field.id == "english_version" and key in {"ntus", "ksu", "tut", "fy"}:
                field.label = "外文版本（依當期簡章）"
                field.help_text = rules["plan"]
                field.guidance = ApplicationFieldGuidance(summary=rules["plan"])
            if field.id == "activity_photos":
                field.max_files = 10 if key == "nhu" else 8 if key == "ntsu" else 4
                field.help_text = f"草稿可附 {field.max_files} 張照片，正式規定請查原表。"
        # Build a fresh record to avoid inheriting CGU paper, signature,
        # attachment and form-number requirements from the generic worksheet.
        output.append(ApplicationDocumentTemplate(
            id=template.id, title=template.title, short_title=template.short_title, category=template.category,
            fields=fields, description=description, stage=stage, program_types=programs,
            source_url=rules[source], source_checked_at=datetime.fromisoformat(rules["checked_at"]),
            official_download_url=rules["form"] if template.id == "exchange-application-data" else None,
            destinations=[rules["contact"]], attachment_field_order=template.attachment_field_order,
            conditional_note=f"{home}個人準備工具。應繳文件、份數及簽章須按當期簡章和學校原表核對。",
            version=f"{key}-{rules['checked_at'][:10]}",
        ))
    return output
