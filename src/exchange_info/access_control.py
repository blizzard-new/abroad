"""Server-owned platform access; public profile fields never grant privileges.

Reading the exchange catalogue needs no account. An account carries a school: the app opens on that catalogue and the
school is shown on what the account posts. The school is the one the account holder picked (or the one their school mail
domain names); nobody checks enrolment, so what it is based on is reported separately (``school_basis``). To keep people
from hopping between school boards, a picked school cannot be changed again for ``SCHOOL_CHANGE_LOCK``.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Literal

from .university_registry import SUPPORTED_UNIVERSITIES, UniversityProfile, resolve_university

if TYPE_CHECKING:
    from .models import UserAccount

# Stored in ``home_university`` while a Google account has no school the server can infer.
HOME_UNIVERSITY_UNSET = "尚未選擇"

# Mail domains that belong to a supported university (subdomains included). The domain only
# shows which school an address is from: student, alumni and staff addresses look alike,
# so it is never treated as proof of current enrolment.
SCHOOL_EMAIL_DOMAINS: dict[str, tuple[str, ...]] = {
    "cgu": ("cgu.edu.tw", "mail.cgu.edu.tw", "gap.cgu.edu.tw"),
    "ntpu": ("ntpu.edu.tw", "gm.ntpu.edu.tw", "mail.ntpu.edu.tw"),
    "ntu": ("ntu.edu.tw", "g.ntu.edu.tw", "mail.ntu.edu.tw"),
    "ccu": ("ccu.edu.tw", "alum.ccu.edu.tw", "g.ccu.edu.tw", "mail.ccu.edu.tw"),
    "ncu": ("ncu.edu.tw", "cc.ncu.edu.tw", "g.ncu.edu.tw", "mail.ncu.edu.tw"),
    "tku": ("tku.edu.tw", "gms.tku.edu.tw", "o365.tku.edu.tw", "mail.tku.edu.tw", "s00.tku.edu.tw"),
    "fju": ("fju.edu.tw", "mail.fju.edu.tw", "gapp.fju.edu.tw", "m365.fju.edu.tw"),
    "scu": ("scu.edu.tw", "gm.scu.edu.tw", "alumni.scu.edu.tw"),
    "ntnu": ("ntnu.edu.tw", "gapps.ntnu.edu.tw", "std.ntnu.edu.tw"),
    "cycu": ("cycu.edu.tw", "ice.cycu.edu.tw", "cycu.org.tw"),
    "ntust": ("ntust.edu.tw", "mail.ntust.edu.tw", "gapps.ntust.edu.tw"),
    "yzu": ("yzu.edu.tw", "saturn.yzu.edu.tw", "mail.yzu.edu.tw"),
    "fcu": ("fcu.edu.tw", "o365.fcu.edu.tw", "mail.fcu.edu.tw"),
    "nsysu": ("nsysu.edu.tw", "mail.nsysu.edu.tw", "student.nsysu.edu.tw", "g-mail.nsysu.edu.tw"),
    "nchu": ("nchu.edu.tw", "smail.nchu.edu.tw", "mail.nchu.edu.tw", "dragon.nchu.edu.tw"),
    "ntut": ("ntut.edu.tw", "mail.ntut.edu.tw", "tmail.ntut.edu.tw", "ntut.org.tw"),
    "nccu": ("nccu.edu.tw", "g.nccu.edu.tw", "mail2.nccu.edu.tw"),
    "ncku": ("ncku.edu.tw", "mail.ncku.edu.tw", "gs.ncku.edu.tw", "email.ncku.edu.tw"),
    "nycu": ("nycu.edu.tw", "c.nycu.edu.tw", "m.nycu.edu.tw", "gm.ym.edu.tw", "ym.edu.tw", "nctu.edu.tw"),
    "nthu": ("nthu.edu.tw", "gapp.nthu.edu.tw", "m112.nthu.edu.tw", "m113.nthu.edu.tw", "m114.nthu.edu.tw", "m115.nthu.edu.tw", "oz.nthu.edu.tw"),
    "pccu": ("pccu.edu.tw", "ulive.pccu.edu.tw", "dep.pccu.edu.tw", "g.pccu.edu.tw"),
    "wzu": ("wzu.edu.tw", "mail.wzu.edu.tw", "gap.wzu.edu.tw"),
    "nkust": ("nkust.edu.tw", "gm.nkust.edu.tw", "std.nkust.edu.tw"),
    "yuntech": ("yuntech.edu.tw", "gemail.yuntech.edu.tw", "live.yuntech.edu.tw"),
    "ntou": ("ntou.edu.tw", "mail.ntou.edu.tw", "email.ntou.edu.tw"),
    "ncue": ("ncue.edu.tw", "gm.ncue.edu.tw", "cc.ncue.edu.tw", "mail.ncue.edu.tw"),
    "nknu": ("nknu.edu.tw", "mail.nknu.edu.tw", "stu.nknu.edu.tw", "gm.nknu.edu.tw"),
    "tmu": ("tmu.edu.tw", "my2.tmu.edu.tw", "mail.tmu.edu.tw", "gap.tmu.edu.tw"),
    "csmu": ("csmu.edu.tw", "live.csmu.edu.tw", "gm.csmu.edu.tw", "mail.csmu.edu.tw"),
    "cmu": ("cmu.edu.tw", "mail.cmu.edu.tw", "u.cmu.edu.tw", "gm.cmu.edu.tw"),
    "kmu": ("kmu.edu.tw", "gap.kmu.edu.tw", "live.kmu.edu.tw", "mail.kmu.edu.tw", "u.kmu.edu.tw"),
    "mcu": ("mcu.edu.tw", "mail.mcu.edu.tw", "eta.mcu.edu.tw", "ms1.mcu.edu.tw"),
    "ntub": ("ntub.edu.tw", "mail.ntub.edu.tw", "gm.ntub.edu.tw"),
    "ncnu": ("ncnu.edu.tw", "mail.ncnu.edu.tw", "smail.ncnu.edu.tw"),
    "ndhu": ("ndhu.edu.tw", "gms.ndhu.edu.tw", "mail.ndhu.edu.tw"),
    "thu": ("thu.edu.tw", "go.thu.edu.tw", "mail.thu.edu.tw"),
    "shu": ("shu.edu.tw", "mail.shu.edu.tw", "live.shu.edu.tw"),
    "pu": ("pu.edu.tw", "gm.pu.edu.tw", "g.pu.edu.tw"),
    "usc": ("usc.edu.tw", "g2.usc.edu.tw", "mail.usc.edu.tw", "gm.usc.edu.tw"),
    "nuk": ("nuk.edu.tw", "mail.nuk.edu.tw", "gm.nuk.edu.tw"),
    "ncyu": ("ncyu.edu.tw", "mail.ncyu.edu.tw", "g.ncyu.edu.tw"),
    "nutc": ("nutc.edu.tw", "gm.nutc.edu.tw", "mail.nutc.edu.tw", "s.nutc.edu.tw"),
    "nfu": ("nfu.edu.tw", "gm.nfu.edu.tw", "gs.nfu.edu.tw", "mail.nfu.edu.tw"),
    "utaipei": ("utaipei.edu.tw", "go.utaipei.edu.tw", "mail.utaipei.edu.tw"),
    "ntcu": ("ntcu.edu.tw", "mail.ntcu.edu.tw", "gm.ntcu.edu.tw"),
    "tnua": ("tnua.edu.tw", "iec.tnua.edu.tw", "student.tnua.edu.tw", "mail.tnua.edu.tw", "gm.tnua.edu.tw"),
    "ntua": ("ntua.edu.tw", "mail.ntua.edu.tw", "gm.ntua.edu.tw", "acp.ntua.edu.tw"),
    "ntue": ("ntue.edu.tw", "stu.ntue.edu.tw", "s.ntue.edu.tw", "mail.ntue.edu.tw"),
    "ncut": ("ncut.edu.tw", "gm.ncut.edu.tw", "student.ncut.edu.tw", "mail.ncut.edu.tw"),
    "npust": ("npust.edu.tw", "mail.npust.edu.tw", "g4e.npust.edu.tw"),
    "cjcu": ("cjcu.edu.tw", "mail.cjcu.edu.tw", "gm.cjcu.edu.tw"),
    "nqu": ("nqu.edu.tw", "email.nqu.edu.tw", "student.nqu.edu.tw", "mail.nqu.edu.tw"),
    "isu": ("isu.edu.tw", "cloud.isu.edu.tw", "go.isu.edu.tw"),
    "fgu": ("fgu.edu.tw", "mail.fgu.edu.tw", "gm.fgu.edu.tw"),
    "nkuht": ("nkuht.edu.tw", "live.nkuht.edu.tw", "stu.nkuht.edu.tw", "mail.nkuht.edu.tw"),
    "nuu": ("nuu.edu.tw", "gm.nuu.edu.tw", "smail.nuu.edu.tw", "mail.nuu.edu.tw"),
    "tnnua": ("tnnua.edu.tw", "mail.tnnua.edu.tw", "ems.tnnua.edu.tw"),
    "tpcu": ("tpcu.edu.tw", "mail.tpcu.edu.tw", "gm.tpcu.edu.tw", "smail.tpcu.edu.tw"),
    "au": ("au.edu.tw", "o365.au.edu.tw", "mail.au.edu.tw", "smail.au.edu.tw"),
    "knu": ("knu.edu.tw", "mail.knu.edu.tw", "gapps.knu.edu.tw"),
    "nutn": ("nutn.edu.tw", "mail.nutn.edu.tw", "gm2.nutn.edu.tw", "stu.nutn.edu.tw", "stumail.nutn.edu.tw", "pubmail.nutn.edu.tw"),
    "niu": ("niu.edu.tw", "mail.niu.edu.tw", "ems.niu.edu.tw", "ms.niu.edu.tw"),
    "nptu": ("nptu.edu.tw", "mail.nptu.edu.tw", "stmail.nptu.edu.tw"),
    "npu": ("npu.edu.tw", "gms.npu.edu.tw", "mail.npu.edu.tw", "stu.npu.edu.tw"),
    "ntunhs": ("ntunhs.edu.tw", "st.ntunhs.edu.tw", "mail.ntunhs.edu.tw", "gms.ntunhs.edu.tw"),
    "nttu": ("nttu.edu.tw", "gm.nttu.edu.tw", "ms.nttu.edu.tw", "stu.nttu.edu.tw", "mail.nttu.edu.tw"),
    "asia": ("asia.edu.tw", "live.asia.edu.tw", "gm.asia.edu.tw", "mail.asia.edu.tw"),
    "ttu": ("ttu.edu.tw", "gm.ttu.edu.tw", "ms.ttu.edu.tw", "mail.ttu.edu.tw"),
    "tcu": ("tcu.edu.tw", "gms.tcu.edu.tw", "mail.tcu.edu.tw", "tcust.edu.tw"),
    "mcut": ("mcut.edu.tw", "mail.mcut.edu.tw", "gm.mcut.edu.tw", "live.mcut.edu.tw", "o365.mcut.edu.tw"),
    "cyut": ("cyut.edu.tw", "gm.cyut.edu.tw", "o365.cyut.edu.tw", "mail.cyut.edu.tw", "student.cyut.edu.tw"),
    "ntus": ("ntus.edu.tw",),
    "ntsu": ("ntsu.edu.tw",),
    "nhu": ("nhu.edu.tw",),
    "stust": ("stust.edu.tw",),
    "hk": ("hk.edu.tw",),
    "tut": ("tut.edu.tw",),
    "ksu": ("ksu.edu.tw",),
    "cgust": ("cgust.edu.tw",),
    "fy": ("fy.edu.tw",),
}

SchoolBasis = Literal["student_verified", "school_email", "self_declared"]


def is_platform_admin(account: UserAccount | None) -> bool:
    allowed = {
        value.strip()
        for value in os.environ.get("EXCHANGE_PLATFORM_ADMIN_ACCOUNT_IDS", "").split(",")
        if value.strip()
    }
    return bool(account and account.id in allowed)


def school_from_email(email: str | None) -> UniversityProfile | None:
    """The supported university an address belongs to; callers pass only provider-verified mail."""
    if not email or "@" not in email:
        return None
    domain = email.rpartition("@")[2].strip().lower()
    for university in SUPPORTED_UNIVERSITIES:
        for suffix in SCHOOL_EMAIL_DOMAINS.get(university.id, ()):
            if domain == suffix or domain.endswith(f".{suffix}"):
                return university
    return None


def verified_university(account: UserAccount | None) -> str | None:
    """The school a student card or school sign-in proved; nothing else counts."""
    if not account or not account.student_status_verified:
        return None
    value = (account.verified_university or "").strip()
    university = resolve_university(value) if value else None
    return university.school_name if university else None


def community_author_display_name(account: UserAccount, mode) -> str | None:
    """Derive bylines from server fields; a catalogue choice proves no enrolment."""
    mode = getattr(mode, "value", mode)
    if mode == "anonymous":
        return "匿名學生"
    if mode == "real_name":
        return account.display_name
    school = verified_university(account)
    if not school:
        return None
    if mode == "verified_school":
        return f"{school}學生"
    if mode == "verified_department" and account.verified_department:
        return f"{school} {account.verified_department}學生"
    return None


def university_community_board(value: str | None) -> UniversityProfile | None:
    """Recognize current IDs, school names, and the prior university:<id> alias."""
    if not value or not value.strip():
        return None
    target = value.strip().removeprefix("university:").strip()
    return resolve_university(target) if target else None


def is_university_community_post(post) -> bool:
    return (getattr(post.board_kind, "value", post.board_kind) == "university_exchange"
            or university_community_board(post.board_id or post.school_name) is not None)


def can_read_university_community(account: UserAccount | None) -> bool:
    return bool(
        account
        and (
            account.email_verified
            or (str(getattr(account.product_tier, "value", account.product_tier)) == "subscription" and not account.email)
        )
    )


def catalog_home_university(account: UserAccount | None) -> str | None:
    """The supported school this account opens on: the verified one, else the one it chose."""
    if not account:
        return None
    verified = verified_university(account)
    if verified:
        return verified
    declared = (account.home_university or "").strip()
    if not declared or declared == HOME_UNIVERSITY_UNSET:
        return None
    university = resolve_university(declared)
    return university.school_name if university else None


def school_basis(account: UserAccount | None) -> SchoolBasis | None:
    school = catalog_home_university(account)
    if not account or not school:
        return None
    if verified_university(account):
        return "student_verified"
    from_email = school_from_email(account.email) if account.email_verified else None
    if from_email and from_email.school_name == school:
        return "school_email"
    return "self_declared"


SCHOOL_CHANGE_LOCK = timedelta(days=3)


def school_change_locked_until(account: UserAccount | None, now: datetime | None = None) -> datetime | None:
    """When the account may pick another school; None when it may do so now.

    Picking a school for the first time is never locked, and neither is an account whose pick was not timestamped
    (accounts made before the lock existed).
    """
    if not account:
        return None
    current = (account.home_university or "").strip()
    changed_at = getattr(account, "home_university_changed_at", None)
    if not current or current == HOME_UNIVERSITY_UNSET or changed_at is None:
        return None
    if changed_at.tzinfo is None:
        changed_at = changed_at.replace(tzinfo=timezone.utc)
    until = changed_at + SCHOOL_CHANGE_LOCK
    return until if until > (now or datetime.now(timezone.utc)) else None
