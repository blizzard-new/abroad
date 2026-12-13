"""Public catalogue entry points for 輔英科技大學."""

from .school_bundle import BUNDLES, school_location as fy_school_location

_bundle = BUNDLES["fy"]
FY_OFFICIAL_DATA_DIR = _bundle.directory
fetch_fy_partner_universities = _bundle.partners
build_fy_student_dashboard = _bundle.dashboard
fy_exchange_info = _bundle.exchange_info
fy_processed_pages = _bundle.pages

__all__ = [
    "FY_OFFICIAL_DATA_DIR",
    "fetch_fy_partner_universities",
    "build_fy_student_dashboard",
    "fy_exchange_info",
    "fy_processed_pages",
    "fy_school_location",
]
