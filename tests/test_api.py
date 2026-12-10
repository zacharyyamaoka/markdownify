"""The release gate: one test per promise in README `## API`, each calling Markdownify the way a user does — the
`markdownify` / `mdify` commands as subprocesses, the Python API through its public modules. Nothing touches the
network: URLs are a local `http.server`, refused hosts are refused before any request.

Fixtures are made here, like the rest of the suite: a small product page (HTML, Node + Defuddle), a PDF written with
PyMuPDF (one docling load, as tests/test_core.py already does), and the local site for `capture` (headless Chromium).
Run: uv run --directory /home/bam/markdownify pytest -q tests/test_api.py
"""

from __future__ import annotations

import http.server
import json
import os
import pathlib
import subprocess
import sys
import threading
import urllib.request

import pytest

from markdownify import bundle, check, view
from markdownify.cache import Cache
from markdownify.converters import Source

BIN = pathlib.Path(sys.executable).parent
BUNDLE_FILES = {"source.json", "document.md", "index.json", "ledger.json", "kpis.json"}
KPI_KEYS = {"silently_lost", "unlinked", "coverage", "traceability", "inexact_words", "ladder", "time"}
CHECK_NAMES = ["faithful", "traceable", "accounted", "well formed", "pinned"]

PAGE = b"""<!doctype html>
<html><head><meta charset="utf-8"><title>AK70-10 actuator</title></head>
<body>
<nav><a href="/">Home</a> <a href="/products">Products</a></nav>
<main>
<h1>AK70-10 actuator</h1>
<p>Rated torque 8.3 Nm and peak torque 24.8 Nm at 24 V.</p>
<table><tr><th>Parameter</th><th>Value</th></tr>
<tr><td>Weight</td><td>521 g</td></tr></table>
</main>
</body></html>
"""


# --- fixtures ---------------------------------------------------------------------------------------------------
class Site(http.server.BaseHTTPRequestHandler):
    routes = {"/page": (PAGE, "text/html; charset=utf-8"),
              "/robots.txt": (b"User-agent: *\nDisallow: /private/\n", "text/plain")}

    def log_message(self, *args):
        pass

    def do_GET(self):
        body, content_type = self.routes.get(self.path, (b"", None))
        self.send_response(200 if content_type else 404)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def site():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def cache_root(tmp_path, monkeypatch) -> pathlib.Path:
    """Every run, in-process or a subprocess, uses a cache of its own."""
    root = tmp_path / "cache"
    monkeypatch.setenv("MARKDOWNIFY_CACHE", str(root))
    monkeypatch.delenv("SOURCE_CAPTURE_CACHE", raising=False)
    return root


@pytest.fixture
def page_file(tmp_path) -> pathlib.Path:
    path = tmp_path / "ak70-10.html"
    path.write_bytes(PAGE)
    return path


def markdownify(*arguments: str, command: str = "markdownify", timeout: float = 300) -> subprocess.CompletedProcess:
    """The installed console script, exactly as a shell runs it."""
    return subprocess.run([str(BIN / command), *arguments], capture_output=True, text=True, timeout=timeout,
                          env=os.environ.copy(), check=False)


def write_pdf(path: pathlib.Path, lines: list[str]) -> pathlib.Path:
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    for number, line in enumerate(lines):
        page.insert_text((72, 100 + 30 * number), line, fontsize=12, fontname="helv")
    document.save(path)
    return path


# --- markdownify <source> --------------------------------------------------------------------------------------
def test_convert_writes_the_whole_bundle_to_out(page_file, tmp_path, cache_root):
    """`markdownify <file> --out DIR` writes source.<ext> + source.json + document.md + index.json + ledger.json + kpis.json and prints its KPIs."""
    out = tmp_path / "bundle"
    run = markdownify(str(page_file), "--out", str(out))
    assert run.returncode == 0, run.stderr
    assert BUNDLE_FILES | {"source.html"} <= {entry.name for entry in out.iterdir()}
    assert "coverage" in run.stdout and "traceability" in run.stdout
    assert "Rated torque 8.3 Nm" in (out / "document.md").read_text(encoding="utf-8")


def test_convert_without_out_writes_to_the_cache_by_sha256(page_file, cache_root):
    """`markdownify <file>` writes the bundle to $MARKDOWNIFY_CACHE/bundles/<sha256>/ and prints that path."""
    run = markdownify(str(page_file))
    assert run.returncode == 0, run.stderr
    sha256 = json.loads(next((cache_root / "bundles").glob("*/source.json")).read_text())["sha256"]
    directory = cache_root / "bundles" / sha256
    assert BUNDLE_FILES <= {entry.name for entry in directory.iterdir()}
    assert sha256 in run.stdout.splitlines()[0]


def test_out_leaves_only_the_source_in_the_cache(page_file, tmp_path, cache_root):
    """With --out the cache keeps only source.<ext> + source.json, so the cited bytes outlive the caller's directory."""
    assert markdownify(str(page_file), "--out", str(tmp_path / "bundle")).returncode == 0
    (cached,) = (cache_root / "bundles").iterdir()
    assert {entry.name for entry in cached.iterdir()} == {"source.html", "source.json"}


def test_convert_a_url_records_where_it_came_from(site, tmp_path, cache_root):
    """`markdownify <url>` fetches politely (robots.txt first) and source.json records the URL."""
    out = tmp_path / "bundle"
    run = markdownify(f"{site}/page", "--out", str(out))
    assert run.returncode == 0, run.stderr
    record = json.loads((out / "source.json").read_text())
    assert record["media_type"] == "text/html"
    assert f"{site}/page" in [retrieval.get("url") for retrieval in record["retrievals"]]
    assert "AK70-10 actuator" in (out / "document.md").read_text(encoding="utf-8")


def test_refused_hosts_fail_cleanly_without_a_request(cache_root):
    """A refused host (McMaster, Octopart, Nexar) exits 1 with a one-line reason, no traceback, nothing fetched."""
    run = markdownify("https://www.mcmaster.com/91251A540/")
    assert run.returncode == 1
    assert "mcmaster.com" in run.stderr and "Traceback" not in run.stderr
    assert not (cache_root / "fetches.jsonl").exists()


def test_unknown_media_type_fails_cleanly(tmp_path, cache_root):
    """A file that is not PDF, HTML, PNG, JPEG or WebP exits 1 with a one-line reason naming the types it reads."""
    archive = tmp_path / "parts.zip"
    archive.write_bytes(b"PK\x03\x04" + b"\0" * 64)
    run = markdownify(str(archive))
    assert run.returncode == 1
    assert "application/pdf" in run.stderr and "text/html" in run.stderr and "Traceback" not in run.stderr
    assert not (cache_root / "bundles").exists() or not any((cache_root / "bundles").iterdir())


def test_model_needs_pipeline_b_or_ab(page_file):
    """`--model` with the default pipeline A is a usage error (exit 2): pipeline A calls no model."""
    run = markdownify(str(page_file), "--model", "claude")
    assert run.returncode == 2
    assert "--model needs --pipeline B or AB" in run.stderr


def test_mdify_is_a_deprecated_alias(page_file, tmp_path, cache_root):
    """`mdify` still works, with the same arguments, and says on stderr to use `markdownify`."""
    out = tmp_path / "bundle"
    run = markdownify(str(page_file), "--out", str(out), command="mdify")
    assert run.returncode == 0, run.stderr
    assert "deprecated name, use `markdownify`" in run.stderr
    assert (out / "document.md").is_file()


# --- the Python API: bundle.build, the span index, the KPIs ----------------------------------------------------
def test_build_returns_the_bundle_directory_and_its_kpis(page_file, tmp_path, cache_root):
    """`bundle.build(path, out)` → Built(directory, kpis) with every CONTRACT §6 KPI, equal to kpis.json."""
    built = bundle.build(str(page_file), tmp_path / "bundle", cache=Cache(cache_root))
    assert built.directory == tmp_path / "bundle"
    assert KPI_KEYS <= set(built.kpis)
    assert json.loads((built.directory / "kpis.json").read_text()) == built.kpis
    assert built.kpis["silently_lost"] == 0


def test_every_linked_word_points_at_its_own_text_in_the_source(page_file, tmp_path, cache_root):
    """index.json: each word's range slices document.md, and its grounding reads back as that word in the source."""
    from markdownify import html

    built = bundle.build(str(page_file), tmp_path / "bundle", cache=Cache(cache_root))
    record, index, ledger, markdown, source = bundle.load(built.directory)
    assert index["source"]["sha256"] == record["sha256"] == source.sha256
    linked = [word for word in index["words"] if word.get("grounding")]
    assert linked, "no linked words"
    for word in linked:
        text = markdown[word["range"]["start"]:word["range"]["end"]]
        assert text.strip(), word
        if word["score"] == 1.0:
            assert html.text_under(source, word["grounding"]).replace("\xa0", " ").strip() == text, word
    torque = next(word for word in linked if markdown[word["range"]["start"]:word["range"]["end"]] == "8.3")
    assert "8.3" in html.text_under(source, torque["grounding"])


def test_a_pdf_converts_with_every_word_linked(tmp_path, cache_root):
    """A digital PDF (pipeline A, docling) → coverage 1.0, traceability 1.0, nothing lost, and `check` passes."""
    lines = ["Actuator datasheet", "Rated torque 20 Nm at 24 V.", "Peak torque 60 Nm for 2 s."]
    pdf = write_pdf(tmp_path / "datasheet.pdf", lines)
    built = bundle.build(str(pdf), tmp_path / "bundle", cache=Cache(cache_root))
    assert built.kpis["coverage"] == 1.0 and built.kpis["traceability"] == 1.0
    assert built.kpis["silently_lost"] == 0 and built.kpis["unlinked"] == 0
    index = json.loads((built.directory / "index.json").read_text())
    assert index["pages"][0]["page"] == 1 and all("box" in word["grounding"] for word in index["words"])
    assert all(result.ok for result in check.check(built.directory))


def test_converters_are_chosen_by_media_type():
    """PDF, HTML, PNG, JPEG and WebP each route to their converter; anything else raises NoConverter."""
    expected = {"application/pdf": "markdownify.pdf", "text/html": "markdownify.html",
                "image/png": "markdownify.image", "image/jpeg": "markdownify.image", "image/webp": "markdownify.image"}
    for media_type, module in expected.items():
        assert bundle.CONVERTERS[media_type] == module
    assert bundle.converter_for("text/html").__name__ == "markdownify.html"
    with pytest.raises(bundle.NoConverter):
        bundle.converter_for("application/zip")


# --- markdownify check -------------------------------------------------------------------------------------------
def test_check_passes_a_fresh_bundle_on_all_five_invariants(page_file, tmp_path, cache_root):
    """`check.check(bundle)` returns the five CONTRACT §4 invariants in order, all ok; `markdownify check` exits 0."""
    out = tmp_path / "bundle"
    bundle.build(str(page_file), out, cache=Cache(cache_root))
    results = check.check(out)
    assert [result.name for result in results] == CHECK_NAMES
    assert all(result.ok for result in results), check.report(str(out), results)
    assert markdownify("check", str(out)).returncode == 0


def test_check_catches_an_edited_document(page_file, tmp_path, cache_root):
    """Editing document.md after the fact fails `pinned` and `markdownify check` exits 1."""
    out = tmp_path / "bundle"
    bundle.build(str(page_file), out, cache=Cache(cache_root))
    document = out / "document.md"
    document.write_text(document.read_text(encoding="utf-8").replace("8.3", "9.3"), encoding="utf-8")
    results = {result.name: result for result in check.check(out)}
    assert not results["pinned"].ok
    assert markdownify("check", str(out)).returncode == 1


def test_check_refuses_an_incomplete_bundle(tmp_path):
    """A directory that is not a whole bundle raises IncompleteBundle; the command exits 1 without a traceback."""
    directory = tmp_path / "not-a-bundle"
    directory.mkdir()
    with pytest.raises(check.IncompleteBundle):
        check.check(directory)
    run = markdownify("check", str(directory))
    assert run.returncode == 1 and "not a complete bundle" in run.stderr and "Traceback" not in run.stderr


# --- markdownify capture -----------------------------------------------------------------------------------------
def test_capture_keeps_the_chosen_levels_and_converts_the_html(site, tmp_path, cache_root):
    """`markdownify capture <url> --keep html,snapshot --out DIR` prints the size table, keeps those levels only, and writes the bundle with snapshot boxes."""
    pytest.importorskip("playwright")
    out = tmp_path / "capture"
    run = markdownify("capture", f"{site}/page", "--keep", "html,snapshot", "--out", str(out))
    assert run.returncode == 0, run.stderr
    files = {entry.name for entry in out.iterdir()}
    assert {"source.html", "snapshot.jpg", "snapshot.json"} | BUNDLE_FILES <= files
    assert not files & {"snapshot.pdf", "single.html", "source.wacz"}
    assert "snapshot" in run.stdout and "archive" in run.stdout
    index = json.loads((out / "index.json").read_text())
    assert any("snapshot" in json.dumps(word.get("grounding", {})) for word in index["words"])
    assert markdownify("check", str(out)).returncode == 0


def test_capture_rejects_an_unknown_level(site):
    """An unknown `--keep` level is a usage error (exit 2) naming the valid levels; nothing is visited."""
    run = markdownify("capture", f"{site}/page", "--keep", "html,movie")
    assert run.returncode == 2
    assert "movie" in run.stderr


# --- markdownify view ---------------------------------------------------------------------------------------------
def test_view_serves_the_bundle_on_localhost_without_a_browser(page_file, tmp_path, cache_root):
    """`markdownify view <bundle>` prints a 127.0.0.1 URL and serves the page plus the bundle's files; it opens no window."""
    out = tmp_path / "bundle"
    bundle.build(str(page_file), out, cache=Cache(cache_root))
    process = subprocess.Popen([str(BIN / "markdownify"), "view", str(out)], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, env={**os.environ, "DISPLAY": "", "BROWSER": "false"})
    try:
        process.stdout.readline()
        url = process.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), url
        with urllib.request.urlopen(url, timeout=10) as reply:
            assert reply.status == 200 and "html" in reply.headers["Content-Type"]
        with urllib.request.urlopen(url + "bundle/document.md", timeout=10) as reply:
            assert reply.read().decode("utf-8") == (out / "document.md").read_text(encoding="utf-8")
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_view_server_refuses_an_incomplete_bundle(tmp_path):
    """`view.Server(directory)` raises NotABundle for a directory missing a bundle file."""
    directory = tmp_path / "empty"
    directory.mkdir()
    with pytest.raises(view.NotABundle):
        view.Server(directory)


# --- the converter seam -------------------------------------------------------------------------------------------
def test_converter_seam_reads_a_source_without_writing_files(page_file, tmp_path):
    """A converter's convert(Source) → Conversion (markdown, blocks, words, dropped, pages) and writes nothing; inventory(Source) lists the source's own words."""
    import hashlib

    data = page_file.read_bytes()
    source = Source(path=page_file, sha256=hashlib.sha256(data).hexdigest(), media_type="text/html")
    module = bundle.converter_for("text/html")
    before = sorted(tmp_path.rglob("*"))
    conversion = module.convert(source)
    assert sorted(tmp_path.rglob("*")) == before
    assert "Rated torque" in conversion.markdown and conversion.words and conversion.blocks
    assert conversion.pages == []
    inventory_words = [word.text for word in module.inventory(source)]
    assert "8.3" in inventory_words and "Rated" in inventory_words
