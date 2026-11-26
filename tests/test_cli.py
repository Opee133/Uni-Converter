from uniconverter.cli import main


def test_missing_arguments_prints_usage(capsys):
    assert main([], gui_fallback=False) == 2
    assert "usage:" in capsys.readouterr().out


def test_converts_files_with_wildcard(transparent_png, tmp_path, monkeypatch, capsys):
    (tmp_path / "second.png").write_bytes(transparent_png.read_bytes())
    monkeypatch.chdir(tmp_path)
    assert main(["*.png", "--to", "jpg", "-o", "out"], gui_fallback=False) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["logo.jpg", "second.jpg"]
    assert "2 converted, 0 failed" in capsys.readouterr().out


def test_failure_sets_exit_code_and_keeps_going(transparent_png, tmp_path, capsys):
    assert main([str(tmp_path / "missing.png"), str(transparent_png), "--to", "jpg"],
                gui_fallback=False) == 1
    out = capsys.readouterr().out
    assert "FAILED" in out and "OK" in out


def test_merge(transparent_png, capsys):
    assert main([str(transparent_png), str(transparent_png), "--to", "pdf", "--merge"],
                gui_fallback=False) == 0
    assert "combined.pdf" in capsys.readouterr().out


def test_formats_listing(capsys):
    assert main(["--formats"]) == 0
    assert "heic" in capsys.readouterr().out
