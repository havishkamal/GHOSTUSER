"""Drives the Streamlit app with Streamlit's own test harness."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def start(monkeypatch, tmp_path):
    monkeypatch.setenv("GHOSTUSER_RUNS_DIR", str(tmp_path))
    app = AppTest.from_file(APP, default_timeout=90).run()
    assert not app.exception
    return app


def test_external_site_needs_the_checkbox(monkeypatch, tmp_path):
    app = start(monkeypatch, tmp_path)
    app.text_input[0].set_value("https://example.com/").run()
    assert "permission" in app.checkbox[1].label
    app.button[0].click().run()
    assert "not been confirmed" in app.error[0].value
    assert not list(tmp_path.iterdir())


def test_tick_does_not_carry_over_to_another_site(monkeypatch, tmp_path):
    app = start(monkeypatch, tmp_path)
    app.text_input[0].set_value("https://example.com/").run()
    app.checkbox[1].check().run()
    app.text_input[0].set_value("https://example.org/").run()
    assert app.checkbox[1].value is False


def test_success_condition_is_required(monkeypatch, tmp_path):
    app = start(monkeypatch, tmp_path)
    app.text_input[1].set_value("").run()
    app.button[0].click().run()
    assert "expected text" in app.error[0].value


def test_run_button_to_report(monkeypatch, tmp_path, shop, gemini_stub):
    gemini_stub()
    app = start(monkeypatch, tmp_path)
    app.text_input[0].set_value(shop + "/").run()
    app.button[0].click().run()
    assert not app.exception
    assert app.success and app.success[0].value.startswith("Success")
    assert app.metric[0].value == "7 / 15"
    assert len(app.expander) == 7


def test_missing_key_is_shown_to_the_user(monkeypatch, tmp_path, shop):
    monkeypatch.setenv("GEMINI_API_KEY", "")  # an empty value also stops .env filling it
    app = start(monkeypatch, tmp_path)
    app.text_input[0].set_value(shop + "/").run()
    app.button[0].click().run()
    assert "did not produce a report" in app.error[0].value
    assert "GEMINI_API_KEY" in app.code[0].value
