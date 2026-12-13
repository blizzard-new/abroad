"""Public catalogue entry points for 國立臺灣體育運動大學."""

from .school_bundle import BUNDLES, school_location as ntus_school_location

_bundle = BUNDLES["ntus"]
NTUS_OFFICIAL_DATA_DIR = _bundle.directory
fetch_ntus_partner_universities = _bundle.partners
build_ntus_student_dashboard = _bundle.dashboard
ntus_exchange_info = _bundle.exchange_info
ntus_processed_pages = _bundle.pages

__all__ = [
    "NTUS_OFFICIAL_DATA_DIR",
    "fetch_ntus_partner_universities",
    "build_ntus_student_dashboard",
    "ntus_exchange_info",
    "ntus_processed_pages",
    "ntus_school_location",
]
