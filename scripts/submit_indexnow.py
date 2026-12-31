"""Preview or submit changed public UniWay URLs to IndexNow (single URL or sitemap batch)."""

import requests

from exchange_info import indexnow as _indexnow
from exchange_info.indexnow import INDEXNOW_ENDPOINT


def main(argv: list[str] | None = None) -> int:
    return _indexnow.main(argv, requests_module=requests)


if __name__ == "__main__":
    raise SystemExit(main())
