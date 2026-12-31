import pytest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.crud import create_task, create_user
from app.migrations import ensure_db_schema
from app.models import NotificationEvent
from app.notifications import CHANNEL_BROWSER, create_user_notification_service
from app.db import Base


@pytest.fixture
def settings_tmp(tmp_path, monkeypatch):
    path = tmp_path / "settings.yml"
    db_file = tmp_path / "test.db"
    path.write_text(
        f"""
app:
  name: "TimeboardApp"
  timezone: "UTC"
  base_url: ""
security:
  session_secret: "test-session-secret"
  jwt_secret: "test-jwt-secret"
database:
  path: "{db_file}"
purge:
  default_days: 15
  interval_minutes: 5
logging:
  level: "INFO"
email:
  enabled: false
  smtp_host: ""
  smtp_port: 587
  smtp_user: ""
  smtp_password: ""
  from_address: ""
  reminder_interval_minutes: 60
  reset_token_minutes: 60
""".lstrip()
    )
    monkeypatch.setenv("TIMEBOARDAPP_SETTINGS", str(path))
    get_settings.cache_clear()
    return path


def make_engine(db_path: str):
    engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def make_session(engine):
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return Session()


def init_full_schema(engine):
    Base.metadata.create_all(bind=engine)
    ensure_db_schema(engine)


def test_create_browser_service_generates_tag_and_sends_created_event(settings_tmp, tmp_path):
    db_path = tmp_path / "n1.db"
    engine = make_engine(str(db_path))
    init_full_schema(engine)

    db = make_session(engine)
    try:
        u = create_user(db, username="u1", password="password123", email="u1@example.com")

        svc = create_user_notification_service(
            db,
            user_id=int(u.id),
            service_type=CHANNEL_BROWSER,
            name="My browser",
        )
        assert svc.tag is not None
        assert svc.tag.name.startswith("notify:")
        assert ":browser:" in svc.tag.name

        create_task(
            db,
            owner=u,
            name="Test Task",
            task_type="Type",
            due_date=datetime.utcnow().replace(tzinfo=timezone.utc) + timedelta(hours=1),
            tags=[svc.tag.name, "other"],
        )

        events = db.query(NotificationEvent).filter(NotificationEvent.user_id == int(u.id)).all()
        assert len(events) == 1
        ev = events[0]
        assert ev.service_id == int(svc.id)
        assert ev.service_type == "browser"
        assert ev.event_type == "created"
        assert (ev.message or "").startswith("CREATED:")

    finally:
        db.close()


def test_disabled_service_does_not_send(settings_tmp, tmp_path):
    db_path = tmp_path / "n2.db"
    engine = make_engine(str(db_path))
    init_full_schema(engine)

    db = make_session(engine)
    try:
        u = create_user(db, username="u2", password="password123", email="u2@example.com")
        svc = create_user_notification_service(
            db,
            user_id=int(u.id),
            service_type=CHANNEL_BROWSER,
            enabled=False,
        )

        create_task(
            db,
            owner=u,
            name="No notify",
            task_type="Type",
            due_date=datetime.utcnow().replace(tzinfo=timezone.utc) + timedelta(hours=1),
            tags=[svc.tag.name],
        )

        events = db.query(NotificationEvent).filter(NotificationEvent.user_id == int(u.id)).all()
        assert events == []
    finally:
        db.close()


def test_multiple_service_tags_create_multiple_events(settings_tmp, tmp_path):
    db_path = tmp_path / "n3.db"
    engine = make_engine(str(db_path))
    init_full_schema(engine)

    db = make_session(engine)
    try:
        u = create_user(db, username="u3", password="password123", email="u3@example.com")

        svc1 = create_user_notification_service(db, user_id=int(u.id), service_type=CHANNEL_BROWSER, name="A")
        svc2 = create_user_notification_service(db, user_id=int(u.id), service_type=CHANNEL_BROWSER, name="B")

        create_task(
            db,
            owner=u,
            name="Multi notify",
            task_type="Type",
            due_date=datetime.utcnow().replace(tzinfo=timezone.utc) + timedelta(hours=1),
            tags=[svc1.tag.name, svc2.tag.name],
        )

        events = (
            db.query(NotificationEvent)
            .filter(NotificationEvent.user_id == int(u.id))
            .order_by(NotificationEvent.id.asc())
            .all()
        )
        assert len(events) == 2
        service_ids = {ev.service_id for ev in events}
        assert service_ids == {int(svc1.id), int(svc2.id)}
        assert {ev.service_type for ev in events} == {"browser"}
    finally:
        db.close()


@pytest.fixture
def tag_store(settings_tmp, tmp_path):
    engine = make_engine(str(tmp_path / "notification-routes.db"))
    init_full_schema(engine)
    with make_session(engine) as db:
        alice = create_user(db, username="alice", password="password123", email="alice@example.com")
        bob = create_user(db, username="bob", password="password123", email="bob@example.com")
        yield db, alice, bob
    engine.dispose()
    get_settings.cache_clear()


def _tagged_task(db, owner, *tags):
    return create_task(db, owner=owner, name="Bills", task_type="Home", due_date=None, tags=tags)


def test_existing_and_generated_tags_route_once_per_owner_service(tag_store):
    from app.crud import update_task
    from app.notifications import notification_tag_labels, delete_user_notification_service

    db, alice, bob = tag_store
    existing = _tagged_task(db, alice, "Finance")
    phone = create_user_notification_service(
        db, user_id=alice.id, service_type="browser", routing_tag=" FINANCE ", tag_label="Household bills"
    )
    second = create_user_notification_service(
        db, user_id=alice.id, service_type="browser", routing_tag="finance", tag_label="Accounts"
    )
    other = create_user_notification_service(
        db, user_id=bob.id, service_type="browser", routing_tag="finance", tag_label="Work expenses"
    )
    assert notification_tag_labels(db, user_id=alice.id)["finance"] == "Household bills"
    assert notification_tag_labels(db, user_id=bob.id)["finance"] == "Work expenses"
    assert db.query(NotificationEvent).count() == 0  # no backfill

    update_task(db, task=existing, current_user=alice, name="New bills")
    mine = _tagged_task(db, alice, "finance", phone.tag.name)
    theirs = _tagged_task(db, bob, "finance", phone.tag.name)
    for task in (existing, mine):
        events = db.query(NotificationEvent).filter_by(task_id=task.id).all()
        assert len(events) == 2
        assert {event.service_id for event in events} == {phone.id, second.id}
        assert {event.user_id for event in events} == {alice.id}
    assert db.query(NotificationEvent).filter_by(task_id=theirs.id).one().service_id == other.id

    generated = phone.tag.name
    assert not delete_user_notification_service(db, user_id=bob.id, service_id=phone.id)
    assert delete_user_notification_service(db, user_id=alice.id, service_id=phone.id)
    assert {tag.name for tag in mine.tags} == {"finance"}
    assert {tag.name for tag in theirs.tags} == {"finance", generated}
    assert notification_tag_labels(db, user_id=alice.id)["finance"] == "Accounts"


def test_notification_tag_api_validation_update_and_ownership(tag_store):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.auth import get_current_user_api
    from app.db import get_db
    from app.routers import api_notifications

    db, alice, bob = tag_store
    app = FastAPI()
    app.include_router(api_notifications.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user_api] = lambda: alice
    with TestClient(app) as client:
        response = client.post("/services", json={
            "service_type": "browser", "routing_tag": "Urgent", "tag_label": "High Priority",
        })
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["routing_tag"] == "urgent" and data["tag"].startswith("notify:")
        url = f"/services/{data['id']}"
        for bad in ("one,two", "x" * 65, "notify:reserved", "bad\nline"):
            assert client.put(url, json={"routing_tag": bad}).status_code == 422
        assert client.put(url, json={"routing_tag": "office", "tag_label": "bad\nlabel"}).status_code == 422
        changed = client.put(url, json={"enabled": False}).json()
        assert changed["routing_tag"] == "urgent" and changed["tag_label"] == "High Priority"
        _tagged_task(db, alice, "urgent")
        assert db.query(NotificationEvent).count() == 0
        cleared = client.put(url, json={"enabled": True, "routing_tag": "", "tag_label": ""}).json()
        assert cleared["routing_tag"] is None and cleared["tag_label"] is None
        _tagged_task(db, alice, "urgent")
        _tagged_task(db, alice, data["tag"])
        assert db.query(NotificationEvent).count() == 1
        app.dependency_overrides[get_current_user_api] = lambda: bob
        assert client.get("/services").json() == []
        assert client.put(url, json={"routing_tag": "other"}).status_code == 404


def test_notification_profile_and_private_badges(tag_store, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from starlette.middleware.sessions import SessionMiddleware
    from app.db import get_db
    from app.routers import ui

    db, alice, bob = tag_store
    _tagged_task(db, alice, "finance")
    _tagged_task(db, bob, "finance", "private-to-bob")
    app = FastAPI()
    app.include_router(ui.router)
    app.add_middleware(SessionMiddleware, secret_key="test-profile")
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(ui, "_get_current_user", lambda request, db: alice)
    with TestClient(app) as client:
        page = client.get("/profile/notifications").text
        assert '<option value="finance">' in page and "private-to-bob" not in page
        response = client.post("/profile/notifications", data={
            "action": "create", "service_type": "browser", "enabled": "on",
            "routing_tag": "finance", "tag_label": "Rent & utilities",
        })
        assert 'data-copy-text="finance"' in response.text
        for agent in ("desktop", "iPhone"):
            board = client.get("/dashboard", headers={"user-agent": agent}).text
            assert "Rent &amp; utilities" in board and 'href="/dashboard?tag=finance"' in board
        monkeypatch.setattr(ui, "_get_current_user", lambda request, db: bob)
        assert "Rent &amp; utilities" not in client.get("/dashboard").text


def test_notification_tag_migration_and_backup(tag_store, tmp_path):
    from app.db_admin import export_db_json, import_db_json, validate_import_payload
    from app.notifications import list_user_notification_services, update_user_notification_service

    db, alice, _ = tag_store
    owner = alice.id
    original = create_user_notification_service(db, user_id=owner, service_type="browser")
    generated = original.tag.name
    engine = db.get_bind()
    db.close()
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE user_notification_services DROP COLUMN routing_tag")
        conn.exec_driver_sql("ALTER TABLE user_notification_services DROP COLUMN tag_label")
    ensure_db_schema(engine)
    assert not ensure_db_schema(engine).applied_steps
    service, = list_user_notification_services(db, user_id=owner)
    assert service.tag.name == generated and service.routing_tag is None and service.tag_label is None
    update_user_notification_service(
        db, user_id=owner, service_id=service.id, routing_tag="work", tag_label="Office"
    )
    backup = export_db_json(db)
    fresh = make_engine(str(tmp_path / "restored.db"))
    init_full_schema(fresh)
    with make_session(fresh) as restored:
        import_db_json(restored, backup, replace=True)
        route, = list_user_notification_services(restored, user_id=owner)
        assert (route.tag.name, route.routing_tag, route.tag_label) == (generated, "work", "Office")
    fresh.dispose()
    backup["user_notification_services"][0]["routing_tag"] = "two,tags"
    assert validate_import_payload(backup)[0]


@pytest.mark.parametrize("failure", ["delete", "insert"])
def test_notification_import_rolls_back_and_hides_secrets(tag_store, failure, caplog):
    from sqlalchemy import text
    from app.db_admin import export_db_json, import_db_json
    from app.models import UserNotificationService

    db, alice, _ = tag_store
    svc = create_user_notification_service(
        db, user_id=alice.id, service_type="browser", routing_tag="work", tag_label="Office"
    )
    task = _tagged_task(db, alice, "work")
    event_id = db.query(NotificationEvent).one().id
    original = (svc.id, task.id)
    backup = export_db_json(db)
    row = backup["user_notification_services"][0]
    row["tag_label"] = "Changed"
    row["config_json"] = '{"token":"private-test-value"}'
    if failure == "delete":
        db.execute(text("CREATE TRIGGER fail_restore BEFORE DELETE ON user_notification_services "
                        "BEGIN SELECT RAISE(ABORT, 'private-test-value'); END"))
    else:
        db.execute(text("CREATE TRIGGER fail_restore BEFORE INSERT ON user_notification_services "
                        "BEGIN SELECT RAISE(ABORT, 'private-test-value'); END"))
    db.commit()
    db.expunge_all()
    with pytest.raises(RuntimeError, match="rolled back") as caught:
        import_db_json(db, backup, replace=True)
    assert "private-test-value" not in str(caught.value) + caplog.text
    db.expire_all()
    saved = db.query(UserNotificationService).one()
    present = db.query(NotificationEvent).one()
    assert (saved.id, present.task_id) == original and present.id == event_id
    assert (saved.tag_label, saved.routing_tag) == ("Office", "work")
    assert "private-test-value" not in saved.config_json


def test_notification_import_rejects_duplicates_and_accepts_old_exports(tag_store):
    from app.db_admin import export_db_json, import_db_json, validate_import_payload
    from app.models import UserNotificationService

    db, alice, _ = tag_store
    create_user_notification_service(db, user_id=alice.id, service_type="browser", tag_label="Office")
    backup = export_db_json(db)
    services = backup["user_notification_services"]
    services.append(dict(services[0]))
    with pytest.raises(ValueError, match="duplicate notification record"):
        import_db_json(db, backup)
    assert db.query(UserNotificationService).one().tag_label == "Office"
    services.pop()
    for section in ("user_notification_channels", "user_notification_tags"):
        backup[section] = ["malformed"]
        assert validate_import_payload(backup)[0]
        del backup[section]
    del services[0]["tag_label"], services[0]["routing_tag"]
    db.expunge_all()
    import_db_json(db, backup)
    assert db.query(UserNotificationService).one().tag_label is None
