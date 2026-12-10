"""Markdownify's polite fetcher is source_capture's (`source_capture.fetch`, extracted from here 2026-12-10; the
rules — robots.txt, one request per second per host, refused hosts — are unchanged). What stays here: Markdownify
still identifies as itself, to servers and to robots.txt (a site's rules for `markdownify` keep applying)."""

from source_capture.fetch import (  # noqa: F401
    CITABLE_MEDIA_TYPES,
    MAX_BYTES,
    MAX_REDIRECTS,
    MIN_INTERVAL_S,
    REFUSED_HOSTS,
    TIMEOUT_S,
    Fetched,
    FetchError,
    FetchRefused,
    host_of,
    ingest_local_file,
    media_type_of,
    normalize_url,
    refused_reason,
)
from source_capture.fetch import Fetcher as _Fetcher

from . import __version__

USER_AGENT = f"markdownify/{__version__} (Markdownify; reads makers' datasheets for an open parts library, +https://robotparts.dev/)"
ROBOTS_AGENT = "markdownify"


class Fetcher(_Fetcher):
    def __init__(self, cache, *, user_agent: str = USER_AGENT, robots_agent: str = ROBOTS_AGENT, **options):
        super().__init__(cache, user_agent=user_agent, robots_agent=robots_agent, **options)
