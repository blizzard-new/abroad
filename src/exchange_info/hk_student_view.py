"""Public catalogue entry points for 弘光科技大學."""

from .school_bundle import BUNDLES, school_location as hk_school_location

_bundle = BUNDLES["hk"]
HK_OFFICIAL_DATA_DIR = _bundle.directory
fetch_hk_partner_universities = _bundle.partners
build_hk_student_dashboard = _bundle.dashboard
hk_exchange_info = _bundle.exchange_info
hk_processed_pages = _bundle.pages

__all__ = [
    "HK_OFFICIAL_DATA_DIR",
    "fetch_hk_partner_universities",
    "build_hk_student_dashboard",
    "hk_exchange_info",
    "hk_processed_pages",
    "hk_school_location",
]
