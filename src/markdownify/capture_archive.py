"""Moved to source_capture (`source_capture.archive`, 2026-12-10). This name stays so `markdownify.capture_archive` keeps
working: it IS that module (one object, so a monkeypatch or a constant read here is the real one)."""

import sys

from source_capture import archive as _moved

sys.modules[__name__] = _moved
