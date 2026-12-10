"""Markdownify's cache is source_capture's store (`source_capture.cache`, extracted from here 2026-12-10): the same
layout (`bundles/<sha256>/source.<ext>` + `source.json`, `fetches.jsonl`, `robots/`) and the same directory
(`$MARKDOWNIFY_CACHE`, else ~/.cache/markdownify; `$SOURCE_CAPTURE_CACHE` wins when set). WHY one store: a source
captured by either tool is then found by both, local first."""

from source_capture.cache import (  # noqa: F401
    EXTENSIONS,
    Cache,
    atomic_write,
    default_root,
    display_path,
    extension_of,
    iso_z,
    sha256_bytes,
    sha256_file,
    source_file,
    utc_now,
    write_json,
)
