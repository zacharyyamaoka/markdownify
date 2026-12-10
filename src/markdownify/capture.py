"""`markdownify capture <url>`: Markdownify's web capture (CONTRACT §2.1). One browser visit builds every capture level,
prints each one's measured size, keeps the levels the caller chose and deletes the rest; then the HTML converter
runs on `source.html` as usual, and when the snapshot is kept each word also gets its box on it (§3.3).

WHY a menu with sizes (Zach, 2026-10-29): "it's not either or. we should just provide all the options and then provide
the estimate of the storage size, so then the user can pick." So every level is built and measured on every run,
also the ones about to be thrown away — the size printed is the size of this page, not an average.

| level    | files                         | what it gives                                             |
|----------|-------------------------------|-----------------------------------------------------------|
| link     | source.json                   | where and when (always kept: it is the record of the rest) |
| html     | source.html                   | the main document's bytes exactly as delivered             |
| snapshot | snapshot.jpg + snapshot.json  | the full page as a JPEG + every visible word's box on it   |
| pdf      | snapshot.pdf                  | the browser's print of the page, with a text layer          |
| single   | single.html                   | the rendered page as one self-contained HTML file (SingleFile) |
| archive  | source.wacz                   | every response of the visit, replayable offline            |

The exception to "built on every run" is `single`: SingleFile drives a browser of its own, so it is a second visit to
the site, made only when `single` is kept or on --dry-sizes (`markdownify.capture_single` says why). Otherwise its row reads
"not built".

Default `--keep`: html,snapshot. CONTRACT §2.1's policy — `html` always, `snapshot` + `archive` for every page a kept
value cites, `html` only for bulk scraping — is the caller's, who knows which pages a value cites; the command can't.

WHY no rendered-DOM file in the `html` level: a serialised DOM is no server's bytes, so a value cited from it could not
be re-checked against any retrieval. What the page's scripts built is kept the honest ways — as measured words on the
snapshot and as the scripts themselves in the archive. When the delivered HTML holds far fewer visible words than the
rendered page showed (a page that builds itself with JS), the capture says so, because the converter reads only the
delivered HTML.

WHERE the capture lives now (2026-12-10): the browser visit, the levels, their sizes and the archive moved to
source_capture (`source_capture.levels`, the same code) so any tool can save a source at a chosen fidelity without
Markdownify's converters. What stays here is Markdownify's half: its fetcher identity, the delivered-word count the
"builds itself with JS" warning compares against, and the conversion of the kept `source.html` (bundle.build).
"""

from __future__ import annotations

import dataclasses
import pathlib

from source_capture import levels as _levels
from source_capture.levels import (  # noqa: F401
    DEFAULT_KEEP,
    JS_BUILT_RATIO,
    LEVEL_FILES,
    LEVELS,
    Level,
    archive_line,
    human,
    main_report,
    parse_keep,
    size_table,
)

from .cache import Cache, sha256_file
from .converters import Source
from .fetch import Fetcher


@dataclasses.dataclass
class Captured(_levels.Captured):
    built: object | None = None         # markdownify.bundle.Built when the html level was kept and converted


def capture(url: str, keep: tuple[str, ...] = DEFAULT_KEEP, out: pathlib.Path | None = None, *,
            dry_sizes: bool = False, cache: Cache | None = None, log=None, reader: bool = False) -> Captured:
    from . import html

    cache = cache or Cache()

    def delivered_words(path: pathlib.Path) -> int:
        return len(html.visible_page(Source(path=path, sha256=sha256_file(path), media_type="text/html",
                                            url=url)).words)

    measured = _levels.capture(url, keep, out, dry_sizes=dry_sizes, cache=cache, log=log,
                               fetcher=Fetcher(cache, log=log), delivered_words=delivered_words)
    captured = Captured(**{field.name: getattr(measured, field.name) for field in dataclasses.fields(measured)})
    if not dry_sizes and "html" in captured.kept:
        from . import bundle

        captured.built = bundle.build(url, out, cache=cache, log=log, reader=reader,
                                      resolved=(captured.sha256, "text/html", captured.url))
    return captured
