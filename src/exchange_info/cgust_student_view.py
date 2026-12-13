"""Public catalogue entry points for 長庚科技大學."""

from .school_bundle import BUNDLES, school_location as cgust_school_location

_bundle = BUNDLES["cgust"]
CGUST_OFFICIAL_DATA_DIR = _bundle.directory
fetch_cgust_partner_universities = _bundle.partners
build_cgust_student_dashboard = _bundle.dashboard
cgust_exchange_info = _bundle.exchange_info
cgust_processed_pages = _bundle.pages

__all__ = [
    "CGUST_OFFICIAL_DATA_DIR",
    "fetch_cgust_partner_universities",
    "build_cgust_student_dashboard",
    "cgust_exchange_info",
    "cgust_processed_pages",
    "cgust_school_location",
]
