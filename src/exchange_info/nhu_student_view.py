"""Public catalogue entry points for 南華大學."""

from .school_bundle import BUNDLES, school_location as nhu_school_location

_bundle = BUNDLES["nhu"]
NHU_OFFICIAL_DATA_DIR = _bundle.directory
fetch_nhu_partner_universities = _bundle.partners
build_nhu_student_dashboard = _bundle.dashboard
nhu_exchange_info = _bundle.exchange_info
nhu_processed_pages = _bundle.pages

__all__ = [
    "NHU_OFFICIAL_DATA_DIR",
    "fetch_nhu_partner_universities",
    "build_nhu_student_dashboard",
    "nhu_exchange_info",
    "nhu_processed_pages",
    "nhu_school_location",
]
