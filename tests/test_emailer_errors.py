import socket

import pytest


def test_safe_smtp_host_strips_common_wrappers():
    from app.emailer import _safe_smtp_host_for_logs

    assert _safe_smtp_host_for_logs("smtp.example.com") == "smtp.example.com"
    assert _safe_smtp_host_for_logs("smtp.example.com:587") == "smtp.example.com"
    assert _safe_smtp_host_for_logs("smtp://smtp.example.com:587") == "smtp.example.com"
    assert _safe_smtp_host_for_logs("user:pw@smtp.example.com") == "smtp.example.com"
    assert _safe_smtp_host_for_logs("smtp.example.com/path?q=1") == "smtp.example.com"
    assert _safe_smtp_host_for_logs("[::1]") == "::1"


def test_smtp_connect_timeout_message_includes_host_port(monkeypatch):
    from app.emailer import SMTP_CONNECT_TIMEOUT_SECONDS, _smtp_connect
    from app.meta_settings import EmailConfig

    def _raise_timeout(*args, **kwargs):
        raise socket.timeout("timed out")

    monkeypatch.setattr("app.emailer.smtplib.SMTP", _raise_timeout)

    cfg = EmailConfig(enabled=True, smtp_host="smtp.example.com", smtp_port=587, use_tls=True)
    with pytest.raises(RuntimeError) as failure:
        _smtp_connect(cfg)
    assert str(failure.value) == (
        f"SMTP connect to smtp.example.com:587 timed out after {SMTP_CONNECT_TIMEOUT_SECONDS}s"
    )


def test_smtp_connect_timeout_message_includes_localhost_docker_hint(monkeypatch):
    from app.emailer import _smtp_connect
    from app.meta_settings import EmailConfig

    def _raise_timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr("app.emailer.smtplib.SMTP", _raise_timeout)

    cfg = EmailConfig(enabled=True, smtp_host="localhost", smtp_port=25, use_tls=False)
    with pytest.raises(RuntimeError, match="Docker note"):
        _smtp_connect(cfg)
