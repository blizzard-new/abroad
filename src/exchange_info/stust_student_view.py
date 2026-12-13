"""Public catalogue entry points for 南臺科技大學."""

from .school_bundle import BUNDLES, school_location as stust_school_location

_bundle = BUNDLES["stust"]
STUST_OFFICIAL_DATA_DIR = _bundle.directory
fetch_stust_partner_universities = _bundle.partners
build_stust_student_dashboard = _bundle.dashboard
stust_exchange_info = _bundle.exchange_info
stust_processed_pages = _bundle.pages

__all__ = [
    "STUST_OFFICIAL_DATA_DIR",
    "fetch_stust_partner_universities",
    "build_stust_student_dashboard",
    "stust_exchange_info",
    "stust_processed_pages",
    "stust_school_location",
]
