"""Public catalogue entry points for 台南應用科技大學."""

from .school_bundle import BUNDLES, school_location as tut_school_location

_bundle = BUNDLES["tut"]
TUT_OFFICIAL_DATA_DIR = _bundle.directory
fetch_tut_partner_universities = _bundle.partners
build_tut_student_dashboard = _bundle.dashboard
tut_exchange_info = _bundle.exchange_info
tut_processed_pages = _bundle.pages

__all__ = [
    "TUT_OFFICIAL_DATA_DIR",
    "fetch_tut_partner_universities",
    "build_tut_student_dashboard",
    "tut_exchange_info",
    "tut_processed_pages",
    "tut_school_location",
]
