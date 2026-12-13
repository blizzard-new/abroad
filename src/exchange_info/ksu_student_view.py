"""Public catalogue entry points for 崑山科技大學."""

from .school_bundle import BUNDLES, school_location as ksu_school_location

_bundle = BUNDLES["ksu"]
KSU_OFFICIAL_DATA_DIR = _bundle.directory
fetch_ksu_partner_universities = _bundle.partners
build_ksu_student_dashboard = _bundle.dashboard
ksu_exchange_info = _bundle.exchange_info
ksu_processed_pages = _bundle.pages

__all__ = [
    "KSU_OFFICIAL_DATA_DIR",
    "fetch_ksu_partner_universities",
    "build_ksu_student_dashboard",
    "ksu_exchange_info",
    "ksu_processed_pages",
    "ksu_school_location",
]
