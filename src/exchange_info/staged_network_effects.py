"""Action 4: Staged Network Effects (【疊加網路效應】先靠單人工具活下來，單校人數達標後再點燃「站內搓湯圓與認親」).

Implements the three-stage network effect flywheel backed strictly by real persisted records:
1. Stage 1 — 單人工具模式（未滿 30 份真實申請計畫，`solo_tools_only`）：
   - 嚴格不虛構計畫數或志願統計，優先呈現單人使用即具完整價值的三大工具：
     (a) 跨校外國大學頁（/partners/{國家}/{機構}）
     (b) 校內截止日防漏提醒（.ics 日曆＋LINE 提醒）
     (c) 母校讀書計畫防雷＋6 段式文件工作台（/?school={id}#application-form=study-plan）
2. Stage 2 — 志願熱度解鎖（單校真實累積達 30～50+ 份計畫，`preference_heat_active` / `viral_final_week`）：
   - 自動解鎖該校的「站內志願熱度（匿名搓湯圓）」，僅顯示真實累積之第 1 志願／第 2–3 志願與真實匿名標籤。
3. Stage 3 — 放榜期（於 `/partners/{國家}/{機構}` 開啟「本屆錄取生跨校連線」）：
   - 僅顯示真實報到之本屆跨校錄取生，尚無人報到時誠實呈現空狀態。
"""

from __future__ import annotations

import json
import re
import threading
import unicodedata
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
from uuid import uuid4

from .models import (
    AdmittedStudentConnectCreateRequest,
    AdmittedStudentConnectHub,
    AdmittedStudentConnectionItem,
    PartnerPreferenceHeatItem,
    PreferenceSignalSubmitRequest,
    SchoolStagedNetworkStatus,
    SoloToolPillar,
    StagedNetworkEffectsCatalog,
)
from .university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile, resolve_university

UNLOCK_THRESHOLD_MIN = 30
VIRAL_PEAK_THRESHOLD = 50

ANTI_COLD_START_GUARANTEE = (
    "單校當季真實累積滿 30 份申請計畫後自動解鎖匿名志願熱度，未達門檻前優先提供單人備審工具，不顯示虛構數字。"
)

PRIVACY_SAFETY_NOTICE = (
    "公開頁面僅顯示母校簡稱、交換學期、匿名稱呼、主修領域與互助項目，請勿填寫手機、Email、LINE／IG 或證件號碼。"
)

_STATE_LOCK = threading.Lock()

# Featured partner targets for anonymous preference heat ("站內搓湯圓") — metadata only, zero fabricated counts or tags.
DEFAULT_PARTNER_HEAT_SEEDS: tuple[dict[str, str], ...] = (
    {
        "country_slug": "germany",
        "institution_slug": "technical-university-of-munich",
        "partner_name_zh": "慕尼黑工業大學",
        "partner_name_en": "Technical University of Munich",
        "country_name_zh": "德國",
        "quota_hint": "依各校當期交換簡章公告為準",
    },
    {
        "country_slug": "japan",
        "institution_slug": "waseda-university",
        "partner_name_zh": "早稻田大學",
        "partner_name_en": "Waseda University",
        "country_name_zh": "日本",
        "quota_hint": "依各校當期交換簡章公告為準",
    },
    {
        "country_slug": "germany",
        "institution_slug": "lmu-munich",
        "partner_name_zh": "慕尼黑大學",
        "partner_name_en": "LMU Munich",
        "country_name_zh": "德國",
        "quota_hint": "依各校當期交換簡章公告為準",
    },
    {
        "country_slug": "japan",
        "institution_slug": "kyoto-university",
        "partner_name_zh": "京都大學",
        "partner_name_en": "Kyoto University",
        "country_name_zh": "日本",
        "quota_hint": "依各校當期交換簡章公告為準",
    },
    {
        "country_slug": "mainland-china",
        "institution_slug": "peking-university",
        "partner_name_zh": "北京大學",
        "partner_name_en": "Peking University",
        "country_name_zh": "大陸地區",
        "quota_hint": "依各校當期交換簡章公告為準",
    },
)


def validate_no_contact_or_id_details(*values: str) -> None:
    """Reject phone numbers, emails, social handles, or passport/ID numbers in public network-effect fields."""
    text = unicodedata.normalize("NFKC", " ".join(v for v in values if v))
    identity_pattern = re.compile(
        r"(?:護照(?:號碼|編號)?|身[分份]證(?:字號|號碼)?|"
        r"passport(?:\s*(?:number|no\.?))?|(?:national\s+)?id(?:entification)?(?:\s*(?:number|no\.?))?)"
        r"\s*[:#]?\s*[A-Z]{0,3}\d{6,12}(?![A-Z0-9])",
        re.IGNORECASE,
    )
    if identity_pattern.search(text):
        raise ValueError("請勿填寫護照號碼或身分證字號等敏感身分資料。")
    contact_pattern = re.compile(
        r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|"
        r"(?:\+?886[-\s]?)?0?9\d{2}[-\s]?\d{3}[-\s]?\d{3}|"
        r"(?:LINE|IG|Instagram|Telegram|Discord)\s*(?:ID|帳號)?\s*[:：]?\s*[A-Z0-9_.-]{4,}",
        re.IGNORECASE,
    )
    if contact_pattern.search(text):
        raise ValueError("公開認親與志願標籤請勿直接填寫 Email、電話或 LINE／IG 等私人聯絡帳號。")


def _state_file(data_dir: Path | None) -> Path | None:
    if data_dir is None:
        return None
    return data_dir / "network_effects_state.json"


_PERSISTED_STATE_CACHE_LOCK = threading.Lock()
_PERSISTED_STATE_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}


def persisted_state_signature(data_dir: Path | None) -> tuple[str, int, int]:
    path = _state_file(data_dir)
    if path is None:
        return ("", 0, 0)
    try:
        st = path.stat()
        return (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return (str(path), -1, -1)


def _load_persisted_state(data_dir: Path | None) -> dict[str, Any]:
    path = _state_file(data_dir)
    if path is None or not path.exists():
        return {"school_extra_plans": {}, "partner_signals": {}, "admitted_connections": {}}
    sig = persisted_state_signature(data_dir)
    with _PERSISTED_STATE_CACHE_LOCK:
        cached = _PERSISTED_STATE_CACHE.get(sig)
    if cached is not None:
        return json.loads(json.dumps(cached, ensure_ascii=False))
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            parsed = {
                "school_extra_plans": dict(raw.get("school_extra_plans") or {}),
                "partner_signals": dict(raw.get("partner_signals") or {}),
                "admitted_connections": dict(raw.get("admitted_connections") or {}),
            }
            with _PERSISTED_STATE_CACHE_LOCK:
                if len(_PERSISTED_STATE_CACHE) >= 16:
                    _PERSISTED_STATE_CACHE.clear()
                _PERSISTED_STATE_CACHE[sig] = parsed
            return json.loads(json.dumps(parsed, ensure_ascii=False))
    except Exception:
        pass
    return {"school_extra_plans": {}, "partner_signals": {}, "admitted_connections": {}}


def _save_persisted_state(data_dir: Path | None, state: dict[str, Any]) -> None:
    path = _state_file(data_dir)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_solo_tool_pillars(uni: UniversityProfile) -> list[SoloToolPillar]:
    return [
        SoloToolPillar(
            pillar_id="cross_school_partner_page",
            title="1. 跨校外國大學頁（/partners）",
            subtitle=f"就算 {uni.short_name} 某間姊妹校歷年 0 篇心得，也能直接查看全台 {len(SUPPORTED_UNIVERSITIES)} 校聚合的跨校生活費、住宿與修課方向摘要。",
            action_label="查看跨校外國大學頁",
            action_url="/partners",
        ),
        SoloToolPillar(
            pillar_id="deadline_calendar_hook",
            title="2. 校內截止日防漏提醒（.ics＋LINE）",
            subtitle=f"一鍵把 {uni.short_name} 校內線上報名截止日、紙本核章與前置支線任務匯入蘋果／Google 行事曆。",
            action_label=f"下載 {uni.short_name} 截止日 (.ics)",
            action_url=f"/calendar/school-window.ics?school={uni.id}",
        ),
        SoloToolPillar(
            pillar_id="study_plan_workbench",
            title="3. 母校讀書計畫防雷＋6 段式工作台",
            subtitle=f"內建 {uni.short_name} 字數與 A4 頁數計數器、簡章防雷提示與姊妹校開課對照，單人使用即具 100% 備審價值。",
            action_label=f"開啟 {uni.short_name} 讀書計畫工作台",
            action_url=f"/#application-form=study-plan&home={uni.id}",
        ),
    ]


def _partner_match_slug(text: str) -> str:
    probe = (text or "").strip().lower()
    if re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", probe):
        return probe
    if any(k in probe for k in ("慕尼黑工業", "technical university of munich", "tum")):
        return "germany/technical-university-of-munich"
    if any(k in probe for k in ("早稻田", "waseda")):
        return "japan/waseda-university"
    if any(k in probe for k in ("慕尼黑大學", "lmu")):
        return "germany/lmu-munich"
    if any(k in probe for k in ("京都大學", "kyoto")):
        return "japan/kyoto-university"
    if any(k in probe for k in ("北京大學", "peking")):
        return "mainland-china/peking-university"
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", probe).strip("-")
    return f"other/{slug or 'unspecified'}"


def _build_unlocked_heat_labels(
    *,
    short_name: str,
    partner_name_zh: str,
    country_name_zh: str,
    partner_url: str,
    first_cnt: int,
    other_cnt: int,
) -> tuple[str, str]:
    total_cnt = first_cnt + other_cnt
    if total_cnt > 0:
        status_label = (
            f"同校共 {total_cnt} 位同學列入志願（第 1 志願 {first_cnt} 人 · 第 2–3 志願 {other_cnt} 人）"
        )
        share_text = (
            f"【{short_name}交換匿名志願熱度】目前有 {total_cnt} 位 {short_name} 同學將"
            f"「{partner_name_zh}（{country_name_zh}）」列入志願（第 1 志願 {first_cnt} 人、第 2–3 志願 {other_cnt} 人）👉 {partner_url}#preference-heat"
        )
    else:
        status_label = "目前尚無同校同學將此校列入前 3 志願"
        share_text = (
            f"【{short_name}交換匿名志願熱度】{short_name} 已解鎖站內志願熱度，歡迎匿名登記"
            f"「{partner_name_zh}（{country_name_zh}）」志願序 👉 {partner_url}#preference-heat"
        )
    return status_label, share_text


def build_school_staged_network_status(
    school: str | UniversityProfile | None = None,
    *,
    data_dir: Path | None = None,
    override_plan_count: int | None = None,
) -> SchoolStagedNetworkStatus:
    """Build the Action 4 Staged Network Effect status for a home university using strictly real persisted data.

    - When `override_plan_count` is None, `active_plan_count` equals only persisted `extra_plans` (0 on a fresh state).
    - When `active_plan_count < 30`, `stage == "solo_tools_only"`, `preference_heat_unlocked == False`,
      and individual partner counts are masked (`None`).
    - When `active_plan_count >= 30`, `preference_heat_unlocked == True` and counts/tags come strictly
      from persisted signals.
    """
    uni = (
        school
        if isinstance(school, UniversityProfile)
        else (resolve_university(school) if school else SUPPORTED_UNIVERSITIES[0])
    ) or SUPPORTED_UNIVERSITIES[0]

    state = _load_persisted_state(data_dir)
    extra_plans = int(state.get("school_extra_plans", {}).get(uni.id, 0))
    partner_signals: dict[str, dict[str, Any]] = state.get("partner_signals", {}).get(uni.id, {})

    if override_plan_count is not None:
        active_plan_count = max(0, int(override_plan_count))
    else:
        active_plan_count = max(0, extra_plans)

    heat_unlocked = active_plan_count >= UNLOCK_THRESHOLD_MIN
    plans_needed = max(0, UNLOCK_THRESHOLD_MIN - active_plan_count)

    if not heat_unlocked:
        stage: Any = "solo_tools_only"
        stage_label = "單人工具模式（未滿 30 份申請計畫）"
        headline = f"{uni.short_name} 目前為單人工具準備期（{active_plan_count} / {UNLOCK_THRESHOLD_MIN} 份計畫）"
        description = (
            f"滿 {UNLOCK_THRESHOLD_MIN} 份同校申請計畫即自動解鎖匿名志願熱度，"
            f"目前可先使用跨校外國大學頁、截止日提醒與讀書計畫工作台。"
        )
    elif active_plan_count >= VIRAL_PEAK_THRESHOLD:
        stage = "viral_final_week"
        stage_label = "站內志願熱度已解鎖（50+ 份計畫）"
        headline = f"{uni.short_name} 已累積 {active_plan_count} 份申請計畫，站內匿名志願熱度（匿名搓湯圓）已開啟"
        description = (
            f"{uni.short_name} 本季已有 {active_plan_count} 份申請計畫，"
            f"以下僅統計站內真實登記之匿名志願序與背景標籤。"
        )
    else:
        stage = "preference_heat_active"
        stage_label = "站內志願熱度已解鎖（30+ 份計畫）"
        headline = f"{uni.short_name} 已達 {active_plan_count} 份申請計畫，站內匿名志願熱度（匿名搓湯圓）已開啟"
        description = (
            f"{uni.short_name} 本季申請計畫已滿 {UNLOCK_THRESHOLD_MIN} 份（目前 {active_plan_count} 份），"
            f"以下僅統計站內真實登記之匿名志願序。"
        )

    heat_items: list[PartnerPreferenceHeatItem] = []

    for seed in DEFAULT_PARTNER_HEAT_SEEDS:
        key = f"{seed['country_slug']}/{seed['institution_slug']}"
        sig = partner_signals.get(key, {})
        sig_first = int(sig.get("first_choice", 0))
        sig_other = int(sig.get("other_choice", 0))
        sig_tags = list(sig.get("tags") or [])

        partner_url = f"/partners/{seed['country_slug']}/{seed['institution_slug']}?home={uni.id}"
        if not heat_unlocked:
            heat_items.append(
                PartnerPreferenceHeatItem(
                    country_slug=seed["country_slug"],
                    institution_slug=seed["institution_slug"],
                    partner_page_url=partner_url,
                    partner_name_zh=seed["partner_name_zh"],
                    partner_name_en=seed["partner_name_en"],
                    country_name_zh=seed["country_name_zh"],
                    heat_unlocked=False,
                    total_interested_count=None,
                    first_choice_count=None,
                    second_or_third_choice_count=None,
                    quota_hint=seed["quota_hint"],
                    competition_status_label=(
                        f"單人工具模式（{uni.short_name}尚需 {plans_needed} 份申請計畫解鎖同校志願熱度）"
                    ),
                    anonymous_applicant_tags=[],
                    viral_share_text=(
                        f"我正在用 UniWay 準備 {uni.short_name} 交換申請（查詢「{seed['partner_name_zh']}」跨校資訊與讀書計畫工作台），"
                        f"同校滿 {UNLOCK_THRESHOLD_MIN} 份計畫將解鎖匿名志願熱度 👉 {partner_url}"
                    ),
                )
            )
        else:
            first_cnt = sig_first
            other_cnt = sig_other
            total_cnt = first_cnt + other_cnt
            combined_tags = list(dict.fromkeys(sig_tags))[:6]
            status_label, share_text = _build_unlocked_heat_labels(
                short_name=uni.short_name,
                partner_name_zh=seed["partner_name_zh"],
                country_name_zh=seed["country_name_zh"],
                partner_url=partner_url,
                first_cnt=first_cnt,
                other_cnt=other_cnt,
            )
            heat_items.append(
                PartnerPreferenceHeatItem(
                    country_slug=seed["country_slug"],
                    institution_slug=seed["institution_slug"],
                    partner_page_url=partner_url,
                    partner_name_zh=seed["partner_name_zh"],
                    partner_name_en=seed["partner_name_en"],
                    country_name_zh=seed["country_name_zh"],
                    heat_unlocked=True,
                    total_interested_count=total_cnt,
                    first_choice_count=first_cnt,
                    second_or_third_choice_count=other_cnt,
                    quota_hint=seed["quota_hint"],
                    competition_status_label=status_label,
                    anonymous_applicant_tags=combined_tags,
                    viral_share_text=share_text,
                )
            )

    if heat_unlocked:
        active_top = sorted(
            [item for item in heat_items if (item.total_interested_count or 0) > 0],
            key=lambda item: -(item.total_interested_count or 0),
        )[:3]
        viral_title = (
            f"#討論 {uni.short_name}出國交換站內匿名志願熱度（已累積 {active_plan_count} 份同校申請計畫）"
        )
        if active_top:
            ranking_lines = "\n".join(
                f"- **{item.partner_name_zh}（{item.country_name_zh}）**：{item.competition_status_label}"
                for item in active_top
            )
            summary_block = f"目前站內真實登記統計：\n\n{ranking_lines}\n\n"
        else:
            summary_block = "目前站內已解鎖匿名志願熱度，尚待更多同學登記各姊妹校志願序。\n\n"
        viral_body = (
            f"各位準備投 {uni.short_name} 出國交換的同學大家好～\n"
            f"UniWay 上的 **{uni.short_name} 申請計畫已累積 {active_plan_count} 份**，"
            f"已開啟本季**「站內志願熱度（匿名搓湯圓）」**。\n\n"
            f"{summary_block}"
            f"👉 {uni.short_name} 匿名志願統計：`/?school={uni.id}#network-effects-hub`\n"
            f"👉 跨校外國大學頁總覽：`/partners?home={uni.id}`"
        )
    else:
        viral_title = (
            f"#分享 {uni.short_name}出國交換單人備審工具（跨校外國大學頁＋截止日 .ics＋讀書計畫工作台）"
        )
        viral_body = (
            f"各位準備 {uni.short_name} 出國交換的同學～\n"
            f"UniWay 提供 {uni.short_name} 同學三項免費單人工具：\n"
            f"1. **跨校外國大學頁（`/partners?home={uni.id}`）**：查看締約校名額、生活費與修課摘要。\n"
            f"2. **校內截止日提醒（`/calendar/school-window.ics?school={uni.id}`）**：一鍵匯入日曆。\n"
            f"3. **讀書計畫工作台（`/?school={uni.id}#application-form=study-plan`）**：內建字數與頁數計數器。\n\n"
            f"目前 {uni.short_name} 已累積 **{active_plan_count} / {UNLOCK_THRESHOLD_MIN} 份申請計畫**（尚需 {plans_needed} 份解鎖匿名志願熱度）。"
        )

    return SchoolStagedNetworkStatus(
        school_id=uni.id,
        school_name=uni.school_name,
        short_name=uni.short_name,
        stage=stage,
        stage_label=stage_label,
        active_plan_count=active_plan_count,
        unlock_threshold_min=UNLOCK_THRESHOLD_MIN,
        viral_peak_threshold=VIRAL_PEAK_THRESHOLD,
        plans_needed_to_unlock=plans_needed,
        preference_heat_unlocked=heat_unlocked,
        anti_cold_start_guarantee=ANTI_COLD_START_GUARANTEE,
        public_status_headline=headline,
        public_status_description=description,
        solo_tool_pillars=_build_solo_tool_pillars(uni),
        partner_preference_heat=heat_items,
        viral_last_week_share_title=viral_title,
        viral_last_week_share_body=viral_body,
    )


def build_partner_specific_preference_heat(
    *,
    home_school: str | UniversityProfile | None,
    country_slug: str,
    institution_slug: str,
    partner_name_zh: str,
    partner_name_en: str,
    country_name_zh: str,
    quota_hint: str,
    data_dir: Path | None = None,
    override_plan_count: int | None = None,
) -> tuple[SchoolStagedNetworkStatus, PartnerPreferenceHeatItem]:
    """Return the home school's staged network status and the specific partner's preference heat item."""
    status = build_school_staged_network_status(
        home_school,
        data_dir=data_dir,
        override_plan_count=override_plan_count,
    )
    matched = next(
        (
            item
            for item in status.partner_preference_heat
            if item.country_slug == country_slug and item.institution_slug == institution_slug
        ),
        None,
    )
    if matched is not None:
        return status, matched.model_copy(update={"quota_hint": quota_hint})

    state = _load_persisted_state(data_dir)
    key = f"{country_slug}/{institution_slug}"
    sig = state.get("partner_signals", {}).get(status.school_id, {}).get(key, {})
    sig_first = int(sig.get("first_choice", 0))
    sig_other = int(sig.get("other_choice", 0))
    sig_tags = list(sig.get("tags") or [])
    partner_url = f"/partners/{country_slug}/{institution_slug}?home={status.school_id}"

    if not status.preference_heat_unlocked:
        item = PartnerPreferenceHeatItem(
            country_slug=country_slug,
            institution_slug=institution_slug,
            partner_page_url=partner_url,
            partner_name_zh=partner_name_zh,
            partner_name_en=partner_name_en,
            country_name_zh=country_name_zh,
            heat_unlocked=False,
            total_interested_count=None,
            first_choice_count=None,
            second_or_third_choice_count=None,
            quota_hint=quota_hint,
            competition_status_label=(
                f"單人工具模式（{status.short_name}尚需 {status.plans_needed_to_unlock} 份申請計畫解鎖同校志願熱度）"
            ),
            anonymous_applicant_tags=[],
            viral_share_text=(
                f"我正在用 UniWay 查看「{partner_name_zh}」跨校門檻與生活費，{status.short_name}滿 {UNLOCK_THRESHOLD_MIN} 份計畫將解鎖同校匿名志願熱度 👉 {partner_url}"
            ),
        )
    else:
        first_cnt = sig_first
        other_cnt = sig_other
        total_cnt = first_cnt + other_cnt
        tags = list(dict.fromkeys(sig_tags))[:6]
        status_label, share_text = _build_unlocked_heat_labels(
            short_name=status.short_name,
            partner_name_zh=partner_name_zh,
            country_name_zh=country_name_zh,
            partner_url=partner_url,
            first_cnt=first_cnt,
            other_cnt=other_cnt,
        )
        item = PartnerPreferenceHeatItem(
            country_slug=country_slug,
            institution_slug=institution_slug,
            partner_page_url=partner_url,
            partner_name_zh=partner_name_zh,
            partner_name_en=partner_name_en,
            country_name_zh=country_name_zh,
            heat_unlocked=True,
            total_interested_count=total_cnt,
            first_choice_count=first_cnt,
            second_or_third_choice_count=other_cnt,
            quota_hint=quota_hint,
            competition_status_label=status_label,
            anonymous_applicant_tags=tags,
            viral_share_text=share_text,
        )
    return status, item


def record_preference_signal(
    payload: PreferenceSignalSubmitRequest,
    *,
    data_dir: Path | None = None,
) -> SchoolStagedNetworkStatus:
    """Record an anonymous preference signal (搓湯圓志願序) and increment the school's active plan count."""
    validate_no_contact_or_id_details(
        payload.first_choice_partner,
        payload.second_choice_partner or "",
        payload.third_choice_partner or "",
        payload.college_or_major or "",
        payload.language_score_tag or "",
    )
    uni = resolve_university(payload.home_school) or SUPPORTED_UNIVERSITIES[0]
    tag_parts = [
        p.strip()
        for p in (payload.college_or_major, payload.language_score_tag)
        if p and p.strip()
    ]
    tag_str = " · ".join(tag_parts) if tag_parts else None

    with _STATE_LOCK:
        state = _load_persisted_state(data_dir)
        school_extra = state.setdefault("school_extra_plans", {})
        school_extra[uni.id] = int(school_extra.get(uni.id, 0)) + 1

        school_signals = state.setdefault("partner_signals", {}).setdefault(uni.id, {})
        first_key = _partner_match_slug(payload.first_choice_partner)
        entry1 = school_signals.setdefault(first_key, {"first_choice": 0, "other_choice": 0, "tags": []})
        entry1["first_choice"] = int(entry1.get("first_choice", 0)) + 1
        if tag_str and tag_str not in entry1["tags"]:
            entry1["tags"] = [tag_str, *entry1["tags"]][:6]

        for sec in (payload.second_choice_partner, payload.third_choice_partner):
            if sec and sec.strip():
                sec_key = _partner_match_slug(sec)
                entry_other = school_signals.setdefault(sec_key, {"first_choice": 0, "other_choice": 0, "tags": []})
                entry_other["other_choice"] = int(entry_other.get("other_choice", 0)) + 1
                if tag_str and tag_str not in entry_other["tags"]:
                    entry_other["tags"] = [tag_str, *entry_other["tags"]][:6]

        _save_persisted_state(data_dir, state)

    return build_school_staged_network_status(uni, data_dir=data_dir)


def build_admitted_student_connect_hub(
    *,
    country_slug: str,
    institution_slug: str,
    partner_name_zh: str,
    partner_name_en: str,
    country_name_zh: str,
    contracted_short_names: list[str] | None = None,
    data_dir: Path | None = None,
) -> AdmittedStudentConnectHub:
    """Build the Stage 3 Admitted Student Cross-School Connect hub using strictly persisted records."""
    del contracted_short_names  # Kept for caller signature compatibility; never used to fabricate students.
    state = _load_persisted_state(data_dir)
    key_str = f"{country_slug}/{institution_slug}"
    persisted_rows: list[dict[str, Any]] = list(state.get("admitted_connections", {}).get(key_str) or [])

    connections: list[AdmittedStudentConnectionItem] = [
        AdmittedStudentConnectionItem(
            connection_id=str(row["connection_id"]),
            home_school_id=str(row["home_school_id"]),
            home_school_name=str(row["home_school_name"]),
            home_short_name=str(row["home_short_name"]),
            country_slug=country_slug,
            institution_slug=institution_slug,
            partner_name_zh=partner_name_zh,
            exchange_term=str(row["exchange_term"]),
            display_alias=str(row["display_alias"]),
            major_or_college=str(row["major_or_college"]),
            looking_for_tags=list(row.get("looking_for_tags") or ["選課討論"]),
            intro_note_zh=str(row["intro_note_zh"]),
            created_at=str(row["created_at"]),
        )
        for row in persisted_rows
    ]

    participating_homes = list(dict.fromkeys(c.home_short_name for c in connections))
    canonical_connect_url = f"/partners/{country_slug}/{institution_slug}#admitted-connect"

    if connections:
        status_sentence = (
            f"目前已有來自 **{'、'.join(participating_homes)}** 共 **{len(connections)} 位**同屆錄取生報到！"
        )
    else:
        status_sentence = "目前尚無本屆錄取生報到，歡迎成為第一位跨校連線同學！"

    dcard_template = (
        f"#認親 2026–2027 錄取「{partner_name_zh}（{partner_name_en}）」跨校交換生連線！找室友／同班機／簽證選課互助\n\n"
        f"大家好～我們在 UniWay 的跨校外國大學頁（`{canonical_connect_url}`）開啟了**「本屆錄取生跨校連線」**，"
        f"{status_sentence}\n\n"
        f"如果你今年也錄取或獲提名去「{partner_name_zh}」交換，歡迎點進頁面登記母校、交換學期與互助需求：\n"
        f"👉 跨校錄取生認親直達：`{canonical_connect_url}`"
    )

    return AdmittedStudentConnectHub(
        country_slug=country_slug,
        institution_slug=institution_slug,
        partner_name_zh=partner_name_zh,
        partner_name_en=partner_name_en,
        canonical_connect_url=canonical_connect_url,
        banner_title=f"本屆「{partner_name_zh}」錄取生跨校連線",
        banner_subtitle=(
            f"彙整全台締約大學本屆赴「{partner_name_zh}」交換的錄取生，"
            f"方便跨校交流找房、同班機、{country_name_zh}簽證與選課。"
        ),
        privacy_safety_notice=PRIVACY_SAFETY_NOTICE,
        admitted_count=len(connections),
        participating_home_schools=participating_homes,
        connections=connections,
        dcard_admission_wave_post_template=dcard_template,
    )


def register_admitted_student_connection(
    payload: AdmittedStudentConnectCreateRequest,
    *,
    country_slug: str,
    institution_slug: str,
    partner_name_zh: str,
    partner_name_en: str,
    country_name_zh: str,
    data_dir: Path | None = None,
) -> AdmittedStudentConnectHub:
    """Register a newly admitted/nominated student on `/partners/{country}/{institution}`."""
    validate_no_contact_or_id_details(
        payload.display_alias,
        payload.major_or_college,
        payload.intro_note_zh,
        *payload.looking_for_tags,
    )
    uni = resolve_university(payload.home_school) or SUPPORTED_UNIVERSITIES[0]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_row = {
        "connection_id": f"adm-{institution_slug[:14]}-{uni.id}-{uuid4().hex[:6]}",
        "home_school_id": uni.id,
        "home_school_name": uni.school_name,
        "home_short_name": uni.short_name,
        "exchange_term": payload.exchange_term.strip(),
        "display_alias": payload.display_alias.strip(),
        "major_or_college": payload.major_or_college.strip(),
        "looking_for_tags": [t.strip() for t in payload.looking_for_tags if t.strip()][:6] or ["選課討論"],
        "intro_note_zh": payload.intro_note_zh.strip(),
        "created_at": now_iso,
    }

    key_str = f"{country_slug}/{institution_slug}"
    with _STATE_LOCK:
        state = _load_persisted_state(data_dir)
        conn_map = state.setdefault("admitted_connections", {})
        existing_list = list(conn_map.get(key_str) or [])
        conn_map[key_str] = [new_row, *existing_list][:30]
        _save_persisted_state(data_dir, state)

    return build_admitted_student_connect_hub(
        country_slug=country_slug,
        institution_slug=institution_slug,
        partner_name_zh=partner_name_zh,
        partner_name_en=partner_name_en,
        country_name_zh=country_name_zh,
        data_dir=data_dir,
    )


def build_staged_network_effects_catalog(
    *,
    data_dir: Path | None = None,
) -> StagedNetworkEffectsCatalog:
    """Return the full catalog of all supported universities' staged network effect statuses."""
    schools = [
        build_school_staged_network_status(uni, data_dir=data_dir)
        for uni in SUPPORTED_UNIVERSITIES
    ]
    unlocked_count = sum(1 for s in schools if s.preference_heat_unlocked)
    solo_count = len(schools) - unlocked_count
    return StagedNetworkEffectsCatalog(
        unlock_threshold_min=UNLOCK_THRESHOLD_MIN,
        viral_peak_threshold=VIRAL_PEAK_THRESHOLD,
        total_supported_schools=len(schools),
        unlocked_heat_school_count=unlocked_count,
        solo_stage_school_count=solo_count,
        schools=schools,
    )


def render_partner_network_effects_upper_html(
    status: SchoolStagedNetworkStatus,
    heat_item: PartnerPreferenceHeatItem,
) -> str:
    """Render the Upper-Layer Staged Network Effect block inside `/partners/{country}/{institution}`."""
    pillars_html = "".join(
        f'<a class="cs-solo-pillar-card" href="{escape(p.action_url)}"'
        + (' rel="nofollow"' if "?" in p.action_url else "")
        + ">"
        f'<strong>{escape(p.title)}</strong>'
        f'<span>{escape(p.subtitle)}</span>'
        f'<em class="cs-pillar-cta">{escape(p.action_label)} →</em>'
        f"</a>"
        for p in status.solo_tool_pillars
    )

    if not heat_item.heat_unlocked:
        heat_body_html = (
            f'<div class="cs-heat-locked-box" id="cs-heat-state-box" data-heat-unlocked="false">'
            f'<div class="cs-heat-locked-header">'
            f'<span class="cs-stage-badge is-solo">{escape(status.stage_label)}</span>'
            f'<span class="cs-plan-progress-pill" id="cs-plan-progress-pill">'
            f'同校申請計畫：{status.active_plan_count} / {status.unlock_threshold_min} 份（尚需 {status.plans_needed_to_unlock} 份解鎖）'
            f"</span>"
            f"</div>"
            f'<p class="cs-heat-headline" id="cs-heat-headline">{escape(status.public_status_headline)}</p>'
            f'<p class="cs-heat-desc" id="cs-heat-desc">{escape(status.public_status_description)}</p>'
            f'<div class="cs-solo-pillars-grid" aria-label="單人備審工具">{pillars_html}</div>'
            f"</div>"
        )
        copy_viral_btn_html = ""
    else:
        tags_row_html = ""
        if heat_item.anonymous_applicant_tags:
            tags_html = "".join(
                f'<span class="cs-anon-tag">{escape(tag)}</span>'
                for tag in heat_item.anonymous_applicant_tags
            )
            tags_row_html = (
                f'<div class="cs-anon-tags-row" id="cs-anon-tags-row">'
                f"<strong>匿名申請者背景分布：</strong>{tags_html}"
                f"</div>"
            )
        heat_body_html = (
            f'<div class="cs-heat-unlocked-box" id="cs-heat-state-box" data-heat-unlocked="true">'
            f'<div class="cs-heat-unlocked-header">'
            f'<span class="cs-stage-badge is-unlocked">{escape(status.stage_label)}</span>'
            f'<span class="cs-plan-progress-pill is-unlocked" id="cs-plan-progress-pill">'
            f'{escape(status.short_name)} 本季已累積 {status.active_plan_count} 份申請計畫'
            f"</span>"
            f"</div>"
            f'<p class="cs-heat-headline" id="cs-heat-headline">{escape(heat_item.competition_status_label)}</p>'
            f'<div class="cs-heat-metrics-grid" id="cs-heat-metrics-grid">'
            f'<div class="cs-heat-metric"><span>同校列入志願總人數</span><strong id="cs-heat-total">{heat_item.total_interested_count} 人</strong></div>'
            f'<div class="cs-heat-metric"><span>列為「第 1 志願」</span><strong id="cs-heat-first">{heat_item.first_choice_count} 人</strong></div>'
            f'<div class="cs-heat-metric"><span>列為「第 2–3 志願」</span><strong id="cs-heat-other">{heat_item.second_or_third_choice_count} 人</strong></div>'
            f'<div class="cs-heat-metric"><span>當期名額對照</span><strong id="cs-heat-quota">{escape(heat_item.quota_hint)}</strong></div>'
            f"</div>"
            f"{tags_row_html}"
            f"</div>"
        )
        copy_viral_btn_html = (
            f'\n      <button type="button" class="button secondary" id="cs-btn-copy-viral-heat" data-share-text="{escape(heat_item.viral_share_text)}">'
            f"複製同校志願熱度轉發連結</button>"
        )

    partner_key = f"{heat_item.country_slug}/{heat_item.institution_slug}"
    return f"""
<div class="cs-network-effect-box" id="preference-heat" data-school-stage="{escape(status.stage)}">
  <div class="cs-network-effect-top">
    <div>
      <h3 id="cs-network-effect-title">{escape(status.short_name)} × {escape(heat_item.partner_name_zh)}：站內志願熱度與單人備審工具</h3>
    </div>
    <div class="cs-network-effect-actions" id="cs-network-effect-actions">
      <button type="button" class="button secondary" id="cs-btn-join-preference-heat" data-partner-name="{escape(heat_item.partner_name_zh)}" data-partner-key="{escape(partner_key)}">
        匿名登記這間為我的志願
      </button>{copy_viral_btn_html}
    </div>
  </div>
  {heat_body_html}
  <p class="cs-network-feedback" id="cs-preference-heat-feedback" hidden></p>
</div>
"""


def render_admitted_student_connect_lower_html(hub: AdmittedStudentConnectHub, selected_home_id: str) -> str:
    """Render Section 6 (`#admitted-connect`, 本屆錄取生跨校連線) in the Lower Layer of `/partners/{country}/{institution}`."""
    if hub.connections:
        grid_content_html = "".join(
            f'<article class="cs-admitted-card" data-connection-id="{escape(c.connection_id)}">'
            f'<div class="cs-admitted-card-head">'
            f'<span class="cs-admitted-home-badge">{escape(c.home_short_name)}</span>'
            f'<strong>{escape(c.display_alias)}</strong>'
            f'<span class="cs-admitted-term">{escape(c.exchange_term)}</span>'
            f"</div>"
            f'<p class="cs-admitted-major">主修／學院：{escape(c.major_or_college)}</p>'
            f'<div class="cs-admitted-tags">'
            + "".join(f'<span class="cs-looking-tag">#{escape(t)}</span>' for t in c.looking_for_tags)
            + "</div>"
            f'<p class="cs-admitted-intro">{escape(c.intro_note_zh)}</p>'
            f"</article>"
            for c in hub.connections
        )
        schools_summary = "、".join(hub.participating_home_schools)
        heading_text = (
            f"6. 本屆「{escape(hub.partner_name_zh)}」錄取生跨校連線"
            f"（已報到 {hub.admitted_count} 位 · {escape(schools_summary)}）"
        )
        copy_dcard_btn_html = (
            f'<button type="button" class="button secondary" id="cs-btn-copy-dcard-admitted-post" '
            f'data-dcard-template="{escape(hub.dcard_admission_wave_post_template)}">'
            f"複製 Dcard 認親貼文模板</button>"
        )
    else:
        grid_content_html = (
            '<p class="cs-admitted-empty" id="cs-admitted-empty">'
            "目前尚無本屆錄取生報到，成為第一位跨校連線同學"
            "</p>"
        )
        heading_text = f"6. 本屆「{escape(hub.partner_name_zh)}」錄取生跨校連線"
        copy_dcard_btn_html = ""

    return f"""
  <section class="cs-subblock cs-admitted-connect-section" id="admitted-connect" aria-labelledby="admitted-connect-heading">
    <div class="cs-admitted-header">
      <div>
        <h2 id="admitted-connect-heading" data-partner-name="{escape(hub.partner_name_zh)}">{heading_text}</h2>
        <p>{escape(hub.banner_subtitle)}</p>
      </div>
      <div class="cs-admitted-header-actions" id="cs-admitted-header-actions">
        {copy_dcard_btn_html}
      </div>
    </div>

    <div class="cs-admitted-grid" id="cs-admitted-connect-grid">
      {grid_content_html}
    </div>

    <form class="cs-admitted-form" id="cs-admitted-connect-form" data-country="{escape(hub.country_slug)}" data-institution="{escape(hub.institution_slug)}" data-selected-home="{escape(selected_home_id)}">
      <h3>登記加入「{escape(hub.partner_name_zh)}」本屆跨校連線</h3>
      <div class="cs-admitted-form-grid">
        <label>
          <span>交換學期</span>
          <select name="exchange_term" id="cs-admitted-term">
            <option value="115-1（2026 秋季班）">115-1（2026 秋季班）</option>
            <option value="115-2（2027 春季班）">115-2（2027 春季班）</option>
            <option value="115 學年全學年">115 學年全學年</option>
          </select>
        </label>
        <label>
          <span>匿名稱呼</span>
          <input type="text" name="display_alias" id="cs-admitted-alias" placeholder="例如：臺大資工 K 同學" required maxlength="50">
        </label>
        <label>
          <span>主修學院／系所</span>
          <input type="text" name="major_or_college" id="cs-admitted-major" placeholder="例如：管理學院／電機系" required maxlength="60">
        </label>
        <label>
          <span>想找旅伴互助項目</span>
          <input type="text" name="looking_for_tags" id="cs-admitted-tags" value="合租找房, 選課討論, 簽證與保險互助" maxlength="100">
        </label>
      </div>
      <label class="cs-admitted-intro-label">
        <span>行前自我介紹與互助需求（請勿填寫手機、Email、LINE／IG 或證件號碼）</span>
        <textarea name="intro_note_zh" id="cs-admitted-intro" rows="2" placeholder="簡述預計出發時間與想交流的住宿、簽證或選課項目" required maxlength="280"></textarea>
      </label>
      <div class="cs-admitted-form-actions">
        <button type="submit" class="button" id="cs-btn-submit-admitted">登記加入跨校連線</button>
        <span class="cs-network-feedback" id="cs-admitted-connect-feedback" hidden></span>
      </div>
    </form>
  </section>
"""

