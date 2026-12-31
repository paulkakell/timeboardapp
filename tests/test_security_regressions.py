"""Behavioral checks for the December 2026 security review."""
from __future__ import annotations

import io
import ssl
from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.middleware.sessions import SessionMiddleware

from app import cli
from app.crud import _apply_recurrence_fields
from app.emailer import _smtp_connect
from app.meta_settings import EmailConfig
from app.outbound import notification_tls_context
from app.recurrence import RecurrenceError, parse_duration_to_seconds
from app.routers import ui
from app.schemas import TaskCreate, TaskUpdate
from app.services.integration_tasks import ActionCreate, ActionUpdate


@pytest.mark.parametrize("mode", ["desktop", "mobile"])
def test_site_switch_uses_only_known_local_pages(mode):
    application = FastAPI()
    application.include_router(ui.router)
    application.add_middleware(SessionMiddleware, secret_key="site-switch-test")
    with TestClient(application, follow_redirects=False) as client:
        client.headers["referer"] = "https://outside.invalid/"
        for destination in (None, "https://outside.invalid/", "//outside.invalid/",
                            "/\\outside.invalid/", "/calendar\n", "/unknown"):
            response = client.get(f"/site/{mode}", params={"next": destination} if destination else {})
            assert response.status_code == 303
            assert response.headers["location"] == "/dashboard"
        for destination in ("/calendar", "/dashboard?page=2&tag=work", "/tasks/42/edit?next=%2Fdashboard"):
            response = client.get(f"/site/{mode}", params={"next": destination})
            assert response.headers["location"] == destination


def test_recurrence_consumes_the_complete_input_and_enforces_a_limit():
    assert parse_duration_to_seconds("1 week 2d 3 hrs 1.5 minutes 4s") == 788494
    assert parse_duration_to_seconds("1h 30m") == 5400
    assert parse_duration_to_seconds("1h30m") == 5400
    assert parse_duration_to_seconds("1h".ljust(255)) == 3600
    for invalid in ("1h unexpected", "unexpected 1h", "1h".ljust(256), "", "0s"):
        with pytest.raises(RecurrenceError):
            parse_duration_to_seconds(invalid)

    with pytest.raises(RecurrenceError, match="255"):
        _apply_recurrence_fields(
            recurrence_type="fixed_clock", recurrence_interval="Every Tuesday".ljust(256),
            recurrence_times=None,
        )
    assert _apply_recurrence_fields(
        recurrence_type="fixed_clock", recurrence_interval="Every Tuesday", recurrence_times=None,
    ) == ("fixed_clock", None, "FREQ=WEEKLY;BYDAY=TU")


@pytest.mark.parametrize(("text", "seconds"), [
    ("1.5H30MIN", 7200),
    ("1 week, 2 days and 3 hrs", 788400),
    ("1 DAY, and 0.5 h", 88200),
    ("2 mins 30 SeCs", 150),
    ("1" + " " * 253 + "s", 1),
])
def test_duration_components_and_separators(text, seconds):
    assert parse_duration_to_seconds(text) == seconds


@pytest.mark.parametrize("text", [
    "1.", ".5h", "1.h", "2.5.1h", "2 hourslater", "1h,", "1h,,2m",
    "1h and", "hours", "1d 30", "1" * 255, "9" * 254 + "w",
])
def test_invalid_duration_components_are_rejected(text):
    with pytest.raises(RecurrenceError):
        parse_duration_to_seconds(text)


@pytest.mark.parametrize("schema", [TaskCreate, TaskUpdate, ActionCreate, ActionUpdate])
@pytest.mark.parametrize("field", ["recurrence_interval", "recurrence_times"])
def test_recurrence_limits_are_shared_between_clients(schema, field):
    data = {"name": "Review calendar", "task_type": "work", field: "1h".ljust(255)}
    assert getattr(schema.model_validate(data), field) == data[field]
    with pytest.raises(ValidationError) as failure:
        schema.model_validate({**data, field: "1h".ljust(256)})
    assert failure.value.errors()[0]["loc"] == (field,)


def test_client_tls_preserves_verification_and_minimum(monkeypatch):
    context = notification_tls_context()
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED

    server = Mock()
    monkeypatch.setattr("app.emailer.smtplib.SMTP", lambda *args, **kwargs: server)
    _smtp_connect(EmailConfig(enabled=True, smtp_host="mail.example.org", smtp_port=587, use_tls=True))
    smtp_context = server.starttls.call_args.kwargs["context"]
    assert smtp_context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert smtp_context.check_hostname and smtp_context.verify_mode == ssl.CERT_REQUIRED


@pytest.fixture
def reset(monkeypatch):
    handler = Mock()
    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(None))
    monkeypatch.setattr(cli, "_reset_admin_password", handler)
    return handler


def test_hidden_recovery_prompts_twice(reset, monkeypatch, capsys):
    password = "interactive test value"
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    getpass = Mock(return_value=password)
    monkeypatch.setattr(cli.getpass, "getpass", getpass)
    cli.main(["reset-admin"])
    assert getpass.call_count == 2
    reset.assert_called_once_with(None, username="admin", new_password=password)
    stdout, stderr = capsys.readouterr()
    assert password not in stdout + stderr


def test_recovery_confirmation_and_terminal_safety(reset, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", Mock(side_effect=["first test value", "second test value"]))
    for options in ([], ["--password-stdin"]):
        with pytest.raises(SystemExit):
            cli.main(["reset-admin", *options])
    reset.assert_not_called()
    stdout, stderr = capsys.readouterr()
    assert "test value" not in stdout + stderr


def test_unattended_password_input_is_explicit_and_private(reset, monkeypatch, capsys):
    password = "  one line test value  "
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(password + "\r\n"))
    cli.main(["reset-admin", "--username", "operator", "--password-stdin"])
    reset.assert_called_once_with(None, username="operator", new_password=password)
    stdout, stderr = capsys.readouterr()
    assert password not in stdout + stderr


def test_unsafe_or_invalid_input_never_changes_or_displays_password(reset, monkeypatch, capsys):
    secret = "private test value"
    for options, data in [
        (["--password", secret], ""), (["--password=" + secret], ""), (["--print"], ""),
        ([], secret), (["--password-stdin"], ""), (["--password-stdin"], "short"),
        (["--password-stdin"], secret + "\nsecond line"), (["--password-stdin"], "é" * 513),
    ]:
        monkeypatch.setattr(cli.sys, "stdin", io.StringIO(data))
        with pytest.raises(SystemExit):
            cli.main(["reset-admin", *options])
    reset.assert_not_called()
    stdout, stderr = capsys.readouterr()
    assert secret not in stdout + stderr


def test_settings_failure_prevents_delivery_and_disclosure(monkeypatch):
    from types import SimpleNamespace
    from app import notifications, validation

    def unavailable():
        raise RuntimeError("sensitive configuration message")

    web = Mock()
    monkeypatch.setattr(notifications, "get_settings", unavailable)
    monkeypatch.setattr(notifications, "_send_webhook", web)
    monkeypatch.setattr(validation, "get_settings", unavailable)
    svc = SimpleNamespace(service_type="webhook", config_json="{}")
    with pytest.raises(ValueError, match="Cannot verify outbound notification settings"):
        notifications._send_notification_via_service_impl(
            Mock(), svc=svc, user=Mock(), title="test", message_text="test",
            message_html=None, payload={},
        )
    web.assert_not_called()
    assert notifications._delivery_permitted(notifications.CHANNEL_BROWSER)
    assert "sensitive" not in validation.redact_validation_text("sensitive configuration message")


def test_demo_policy_controls_service_enablement_and_delivery(monkeypatch):
    from types import SimpleNamespace
    from app import notifications

    demo = SimpleNamespace(enabled=True, disable_external_apis=True)
    monkeypatch.setattr(notifications, "get_settings", lambda: SimpleNamespace(demo=demo))
    assert not notifications._delivery_permitted(notifications.CHANNEL_WEBHOOK)
    assert notifications._delivery_permitted(notifications.CHANNEL_BROWSER)
    demo.enabled = False
    assert notifications._delivery_permitted(notifications.CHANNEL_WEBHOOK)


def test_failed_safety_backup_stops_import(monkeypatch, tmp_path, caplog):
    from types import SimpleNamespace

    monkeypatch.setattr(ui, "_get_current_user", lambda request, db: SimpleNamespace(is_admin=True))
    monkeypatch.setattr(ui, "get_auto_backup_settings", lambda db: {})
    monkeypatch.setattr(ui, "backup_directory", lambda: tmp_path)
    monkeypatch.setattr(ui, "SessionLocal", Mock)
    monkeypatch.setattr(ui, "backup_database_json", Mock(side_effect=OSError("confidential detail")))
    restore = Mock()
    monkeypatch.setattr(ui, "import_db_json", restore)
    upload = Mock()
    response = ui.admin_database_import(Mock(), upload, Mock())
    assert response.status_code == 503
    assert "confidential detail" not in response.body.decode() + caplog.text
    upload.file.read.assert_not_called()
    restore.assert_not_called()
