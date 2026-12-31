"""Failure paths for scheduled jobs, retention and notification delivery."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from apscheduler.jobstores.base import JobLookupError
from sqlalchemy.exc import SQLAlchemyError

from app import crud, db_admin, logging_setup, meta_settings, notifications


def test_only_an_absent_job_is_safe_to_ignore():
    from app.main import _remove_optional_job

    scheduler = Mock()
    scheduler.remove_job.side_effect = JobLookupError("log_retention")
    _remove_optional_job(scheduler, "log_retention")
    scheduler.remove_job.side_effect = RuntimeError("job store unavailable")
    with pytest.raises(RuntimeError, match="job store unavailable"):
        _remove_optional_job(scheduler, "log_retention")


def test_failed_notification_retention_rolls_back_task_deletion():
    db = Mock()
    users, tasks, events = Mock(), Mock(), Mock()
    users.all.return_value = [SimpleNamespace(id=42, purge_days=30)]
    tasks.filter.return_value = tasks
    tasks.delete.return_value = 1
    events.filter.return_value = events
    events.delete.side_effect = SQLAlchemyError("storage failure")
    db.query.side_effect = [users, tasks, events]
    with pytest.raises(SQLAlchemyError):
        crud.purge_archived_tasks(db)
    tasks.delete.assert_called_once()
    db.rollback.assert_called_once_with()
    db.commit.assert_not_called()


@pytest.mark.parametrize("kind", ["backup", "log"])
def test_retention_reports_error_and_keeps_processing(tmp_path, monkeypatch, caplog, kind):
    names = ("a.json", "b.json") if kind == "backup" else (
        "timeboardapp-2020-01-01.log", "timeboardapp-2020-01-02.log",
    )
    blocked, allowed = (tmp_path / name for name in names)
    for path in (blocked, allowed):
        path.write_text("example")
        os.utime(path, (1000, 1000))
    unlink = Path.unlink

    def remove(path, **kw):
        if path == blocked:
            raise PermissionError("private filesystem detail")
        return unlink(path, **kw)

    monkeypatch.setattr(Path, "unlink", remove)
    if kind == "backup":
        count = db_admin.purge_backup_files(retention_days=1, backups_dir=tmp_path)
    else:
        count = logging_setup.purge_old_logs(retention_days=1, log_dir=tmp_path)
    assert count == 1 and blocked.exists() and not allowed.exists()
    assert "Could not expire" in caplog.text
    assert "private filesystem detail" not in caplog.text


def test_log_close_detaches_a_failed_stream(tmp_path):
    handler = logging_setup.DailyDateFileHandler(base_dir=tmp_path)
    handler._close_stream()
    stream = Mock()
    stream.close.side_effect = OSError("close failed")
    handler._stream = stream
    with pytest.raises(OSError):
        handler.close()
    assert handler._stream is None
    handler.close()
    stream.close.assert_called_once_with()


def test_notification_worker_balances_queue_on_error_and_shutdown(monkeypatch, caplog):
    send = Mock(side_effect=[RuntimeError("sensitive data"), None])
    monkeypatch.setattr(notifications, "_process_notification_send_job", send)
    worker = notifications._AsyncNotificationDispatcher(max_workers=1)
    try:
        for item in (object(), object(), None):
            worker._q.put_nowait(item)
        worker._threads[0].join(timeout=5)
        assert not worker._threads[0].is_alive()
        assert worker._q.unfinished_tasks == 0
        assert send.call_count == 2
        assert "Notification worker failed" in caplog.text
        assert "sensitive data" not in caplog.text
    finally:
        worker._stop.set()


def test_webhook_still_sends_both_header_names(monkeypatch):
    transport = Mock()
    monkeypatch.setattr(notifications, "_http_request", transport)
    config = {"url": "https://hooks.example.invalid", "secret": "test-only"}
    notifications._send_webhook(config=config, payload={"event": "demo"})
    headers = transport.call_args.kwargs["headers"]
    assert headers["X-TimeboardApp-Secret"] == headers["X-Timeboard-Secret"] == config["secret"]


def test_wns_uses_configured_credentials_and_fixed_endpoint(monkeypatch):
    transport = Mock(return_value=(200, json.dumps({"access_token": "sample"}).encode()))
    monkeypatch.setattr(notifications, "_http_request", transport)
    assert notifications._wns_get_access_token(package_sid="example", client_secret="test-only") == "sample"
    assert transport.call_args.kwargs["url"] == "https://login.live.com/accesstoken.srf"


def test_existing_smtp_wns_and_ttl_keys_are_read(monkeypatch):
    values = {"email.smtp_password": "first", "email.reset_token_minutes": "42", "wns.client_secret": "second"}
    monkeypatch.setattr(meta_settings, "_get_meta_value", lambda db, key: values.get(key))
    mail = meta_settings.get_email_settings(Mock())
    assert mail.smtp_password == "first"
    assert mail.reset_token_minutes == 42
    assert meta_settings.get_wns_settings(Mock()).client_secret == "second"


def test_invalid_identifiers_do_not_expand_access_or_delivery(monkeypatch, caplog):
    db = Mock()
    rows = db.query.return_value.filter.return_value.all
    rows.side_effect = [[("confidential",), (2,)], [], [(None,), (1,), (2,)]]
    assert crud.list_subordinate_user_ids(db, manager_user_id=1) == [2]
    send = Mock()
    monkeypatch.setattr(crud, "create_in_app_notification", send)
    task = SimpleNamespace(id=3, name="example", user_id=1, user=None)
    assert crud._notify_task_followers_in_app(db, task=task, event_type="updated") == 1
    assert send.call_args.kwargs["user_id"] == 2
    assert "confidential" not in caplog.text
