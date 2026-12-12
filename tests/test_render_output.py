"""An earlier print must never be mistaken for a successful new print."""

import subprocess
from pathlib import Path

import pytest

from papertrans import render


def test_failed_print_preserves_existing_pdf(tmp_path, monkeypatch):
    output = tmp_path / "previous.pdf"
    output.write_bytes(b"previous")
    monkeypatch.setattr(render, "find_browser", lambda: "browser")
    monkeypatch.setenv("PAPERTRANS_BROWSER", "browser")
    monkeypatch.setattr(render, "_run", lambda args, timeout: subprocess.CompletedProcess(
        args, 1, stdout="", stderr="print failed"
    ))
    with pytest.raises(RuntimeError, match="print failed"):
        render.print_pdf(str(tmp_path / "source.html"), str(output))
    assert output.read_bytes() == b"previous"
    assert list(tmp_path.iterdir()) == [output]


def test_print_encodes_local_path_and_replaces_previous_file(tmp_path, monkeypatch):
    source = tmp_path / "论文 #1.html"
    source.write_text("text")
    output = tmp_path / "old.pdf"
    output.write_bytes(b"old")

    def run(args, timeout):
        assert args[-1] == source.as_uri()
        target = next(a.split("=", 1)[1] for a in args if a.startswith("--print-to-pdf="))
        assert Path(target) != output
        Path(target).write_bytes(b"%PDF-1.7 new")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(render, "find_browser", lambda: "browser")
    monkeypatch.setattr(render, "_run", run)
    render.print_pdf(str(source), str(output))
    assert output.read_bytes() == b"%PDF-1.7 new"


def test_empty_dom_uses_optional_fallback(tmp_path, monkeypatch):
    source = tmp_path / "test.html"
    monkeypatch.delenv("PAPERTRANS_BROWSER", raising=False)
    monkeypatch.setattr(render, "find_browser", lambda: "browser")
    monkeypatch.setattr(render, "_run", lambda args, timeout: subprocess.CompletedProcess(
        args, 0, stdout="", stderr=""
    ))
    monkeypatch.setattr(render, "_playwright", lambda url, timeout, output: url)
    assert render.dump_dom(str(source)) == source.as_uri()
