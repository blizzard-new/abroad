"""Public catalogue entry points for 國立體育大學."""

from .school_bundle import BUNDLES, school_location as ntsu_school_location

_bundle = BUNDLES["ntsu"]
NTSU_OFFICIAL_DATA_DIR = _bundle.directory
fetch_ntsu_partner_universities = _bundle.partners
build_ntsu_student_dashboard = _bundle.dashboard
ntsu_exchange_info = _bundle.exchange_info
ntsu_processed_pages = _bundle.pages

__all__ = [
    "NTSU_OFFICIAL_DATA_DIR",
    "fetch_ntsu_partner_universities",
    "build_ntsu_student_dashboard",
    "ntsu_exchange_info",
    "ntsu_processed_pages",
    "ntsu_school_location",
]
