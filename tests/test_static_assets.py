from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_frontend_assets_vendored_locally():
    required = [
        "static/vendor/novnc/core/rfb.js",
        "static/vendor/novnc/vendor/pako/lib/zlib/inflate.js",
        "static/vendor/novnc/novnc-base.css",
        "static/vendor/xterm/xterm.min.js",
        "static/vendor/xterm/xterm.min.css",
        "static/vendor/xterm/addon-fit.min.js",
        "static/vendor/xterm/addon-web-links.min.js",
    ]
    for rel in required:
        path = ROOT / rel
        assert path.is_file(), f"missing vendored asset: {rel}"
        assert path.stat().st_size > 0, f"empty vendored asset: {rel}"


def test_templates_do_not_reference_external_cdns():
    for template in (ROOT / "templates").glob("*.html"):
        text = template.read_text(encoding="utf-8")
        assert "cdn.jsdelivr.net" not in text, template.name
        assert "fonts.googleapis.com" not in text, template.name
        assert "guacamole-common" not in text, template.name


def test_guacamole_backend_removed():
    assert not (ROOT / "app/services/guacamole.py").exists()
    assert not (ROOT / "static/js/guacamole-common.min.js").exists()
