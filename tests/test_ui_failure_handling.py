"""Failure handling for administrator actions, preferences and notifications."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.routers import api_admin, ui
from app.validation import _ValidationFixture


def test_invalid_query_does_not_override_saved_filter_or_grant_admin_selection():
    existing = {"page_size": 50, "user_id": 3}
    bad_query = {"page_size": "invalid", "user_id": "invalid"}
    effective, stored = ui._merge_stateful_dashboard_filters(
        query_params=bad_query, existing_state=existing, is_admin=True, current_user_id=1,
    )
    for values in (effective, stored):
        assert values["page_size"] == 50
        assert values["user_id"] == 3
    _, stored = ui._merge_stateful_dashboard_filters(
        query_params={"user_id": "3"}, existing_state=existing, is_admin=False, current_user_id=1,
    )
    assert "user_id" not in stored


@pytest.mark.parametrize("assigned_by", [None, "invalid", True, 2])
def test_only_an_actual_assigner_can_use_the_assignment_fallback(monkeypatch, assigned_by):
    monkeypatch.setattr(ui, "_get_current_user", lambda *_: SimpleNamespace(id=1, is_admin=False))
    task = SimpleNamespace(user_id=2, assigned_by_user_id=assigned_by)
    monkeypatch.setattr(ui, "get_task", lambda *args, **kwargs: task)
    monkeypatch.setattr(ui, "is_manager_of", lambda *args, **kwargs: False)
    response = ui.task_edit_get(Mock(), task_id=1, db=Mock())
    assert response.headers["location"] == "/dashboard"


@pytest.mark.parametrize(
    ("value", "clear", "expected"),
    [("", False, (None, True)), ("   ", False, (None, True)),
     (" new ", False, (" new ", False)), ("new", True, (None, False)), ("", True, (None, False))],
)
def test_credential_choice_preserves_keeps_and_explicit_resets(value, clear, expected):
    assert ui._credential_update(value, clear) == expected


@pytest.fixture
def admin_backup(monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "_get_current_user", lambda *_: SimpleNamespace(id=1, is_admin=True))
    monkeypatch.setattr(ui, "get_auto_backup_settings", lambda db: {})
    monkeypatch.setattr(ui, "backup_directory", lambda: tmp_path)
    monkeypatch.setattr(ui, "SessionLocal", Mock)
    backup = Mock(return_value=tmp_path / "snapshot.json")
    monkeypatch.setattr(ui, "backup_database_json", backup)
    return backup


def test_purge_never_runs_after_backup_failure(monkeypatch, admin_backup, caplog):
    admin_backup.side_effect = OSError("private storage detail")
    purge = Mock()
    monkeypatch.setattr(ui, "purge_all_data", purge)
    response = ui.admin_database_purge_all(Mock(), confirm="PURGE", db=Mock())
    assert response.status_code == 503
    purge.assert_not_called()
    assert "private storage detail" not in response.body.decode() + caplog.text


@pytest.mark.parametrize("operation", ["purge", "import", "decode", "inbox"])
def test_failed_rollback_never_reuses_a_broken_session(monkeypatch, admin_backup, caplog, operation):
    db = Mock()
    db.rollback.side_effect = SQLAlchemyError("private rollback detail")
    template = Mock()
    monkeypatch.setattr(ui, "_template_context", template)
    failure = SQLAlchemyError("private query detail")
    if operation == "purge":
        monkeypatch.setattr(ui, "purge_all_data", Mock(side_effect=failure))
        response = ui.admin_database_purge_all(Mock(), confirm="PURGE", db=db)
    elif operation == "inbox":
        monkeypatch.setattr(ui, "clear_in_app_unread", Mock(side_effect=failure))
        listing = Mock()
        monkeypatch.setattr(ui, "list_in_app_notifications", listing)
        response = ui.notifications_inbox(Mock(), db=db)
        listing.assert_not_called()
    else:
        uploaded = Mock()
        uploaded.file.read.return_value = b"invalid" if operation == "decode" else b"{}"
        monkeypatch.setattr(ui, "validate_import_payload", lambda payload: ([], []))
        monkeypatch.setattr(ui, "import_db_json", Mock(side_effect=failure))
        response = ui.admin_database_import(Mock(), uploaded, db)
    db.rollback.assert_called_once_with()
    template.assert_not_called()
    assert response.status_code == 503
    assert "private" not in response.body.decode() + caplog.text


def test_missing_log_does_not_hide_the_next_file(monkeypatch, tmp_path, caplog):
    existing = tmp_path / "current.log"
    existing.write_text("example")
    for module in (ui, api_admin):
        monkeypatch.setattr(module, "list_log_files", lambda: [tmp_path / "missing.log", existing])
    assert [row["name"] for row in ui._log_file_rows()] == [existing.name]
    assert [row.filename for row in api_admin.list_logs(db=Mock(), admin=Mock())] == [existing.name]
    assert "Skipped" in caplog.text
    assert str(tmp_path) not in caplog.text


def test_malformed_notification_is_skipped_without_logging_its_content(monkeypatch, caplog):
    monkeypatch.setattr(ui, "_get_current_user", lambda *_: SimpleNamespace(id=1))
    valid = SimpleNamespace(id=5, task_id=None, event_type="test", title="inbox", message="ok", created_at=None)
    events = [SimpleNamespace(id="private data"), valid]
    monkeypatch.setattr(ui, "list_in_app_notifications", lambda *args, **kwargs: events)
    response = ui.notifications_list(Mock(), db=Mock())
    assert [e["id"] for e in json.loads(response.body)["items"]] == [5]
    assert "Skipped" in caplog.text
    assert "private data" not in caplog.text + response.body.decode()


def test_validation_cleanup_reports_failed_tag_removal():
    db = Mock()
    db.query.return_value.filter.return_value.all.return_value = [Mock()]
    db.delete.side_effect = SQLAlchemyError("sensitive data")
    with pytest.raises(RuntimeError, match="Could not clean up validation records"):
        _ValidationFixture(db).cleanup()
    db.rollback.assert_called_once_with()
    db.commit.assert_not_called()
