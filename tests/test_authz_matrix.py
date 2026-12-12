import pytest
from pathlib import Path
from app.db import get_connection, get_database_path, init_db
from app.auth import hash_password, issue_token, login, user_from_token, logout
from app.rbac import ROLE_PERMISSIONS as PERMISSIONS, has_permission, PermissionDenied
from app.audit import log_event, verify_chain
from app.db import backup_db, restore_db
from app import services

ALL=sorted(set(sum(PERMISSIONS.values(),[])))
TEST_HASH=hash_password('safe-demo-password-2026')

def test_relative_database_path_uses_project_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('DB_PATH', 'data/isalin.db')
    expected = Path(__file__).resolve().parents[1] / 'data' / 'isalin.db'
    assert get_database_path() == expected

@pytest.fixture
def envdb(tmp_path,monkeypatch):
    monkeypatch.setenv('DB_PATH',str(tmp_path/'test.sqlite'))
    monkeypatch.setenv('JWT_SECRET','test-secret-that-is-at-least-thirty-two-characters')
    monkeypatch.setenv('AUDIT_KEY','test-audit-key-for-unit-tests')
    from cryptography.fernet import Fernet
    monkeypatch.setenv('FERNET_KEY',Fernet.generate_key().decode())
    db=get_connection(); init_db(db)
    for role in PERMISSIONS: db.execute('INSERT INTO roles(name) VALUES(?)',(role,))
    for p in ALL: db.execute('INSERT INTO permissions(name) VALUES(?)',(p,))
    for role,perms in PERMISSIONS.items():
        rid=db.execute('SELECT id FROM roles WHERE name=?',(role,)).fetchone()['id']
        for p in perms:
            pid=db.execute('SELECT id FROM permissions WHERE name=?',(p,)).fetchone()['id']; db.execute('INSERT INTO role_permissions VALUES(?,?)',(rid,pid))
    users={}
    for role in PERMISSIONS:
        cur=db.execute('INSERT INTO users(username,pw_hash) VALUES(?,?)',(role,TEST_HASH)); uid=cur.lastrowid
        rid=db.execute('SELECT id FROM roles WHERE name=?',(role,)).fetchone()['id']; db.execute('INSERT INTO user_roles VALUES(?,?)',(uid,rid)); users[role]=uid
    db.commit()
    return db,users

@pytest.mark.parametrize('role',PERMISSIONS)
@pytest.mark.parametrize('permission',ALL)
def test_role_permission_matrix(envdb,role,permission):
    db,users=envdb
    assert has_permission(db,users[role],permission)==(permission in PERMISSIONS[role])


def test_auditor_can_read_and_verify_audit_but_not_translations(envdb):
    db, users = envdb
    token = issue_token(users["auditor"])

    assert services.audit_rows(db, token) == []
    assert services.verify_audit_chain(db, token) == (True, None)
    with pytest.raises(PermissionDenied):
        services.list_translations(db, token)

def test_password_hash_and_generic_lockout(envdb):
    db,users=envdb
    assert login(db,'user','wrong-password-nope')[0] is None
    for _ in range(4): login(db,'user','wrong-password-nope')
    assert login(db,'user','safe-demo-password-2026')[0] is None

def test_deactivated_user_token_rejected(envdb):
    db,u=envdb; token=issue_token(u['user']); db.execute('UPDATE users SET active=0 WHERE id=?',(u['user'],)); db.commit()
    assert user_from_token(token) is None

def test_expired_tampered_and_unsigned_tokens_rejected(envdb):
    import jwt
    db,u=envdb; valid=issue_token(u['user'])
    assert user_from_token(valid+'.bad') is None
    unsigned=jwt.encode({'sub':str(u['user']),'exp':9999999999},key='',algorithm='none')
    assert user_from_token(unsigned) is None
    expired=jwt.encode({'sub':str(u['user']),'exp':1,'iat':0,'jti':'expired'},'test-secret-that-is-at-least-thirty-two-characters',algorithm='HS256')
    assert user_from_token(expired) is None

def test_horizontal_access_denied_and_own_rows_only(envdb):
    db,u=envdb; a=issue_token(u['user'])
    # Change second token's fixture to a separate user identity.
    cur=db.execute('INSERT INTO users(username,pw_hash) VALUES(?,?)',('second',TEST_HASH)); other=cur.lastrowid
    rid=db.execute("SELECT id FROM roles WHERE name='user'").fetchone()['id']; db.execute('INSERT INTO user_roles VALUES(?,?)',(other,rid)); db.commit()
    b=issue_token(other)
    tid=services.create_translation(db,a,'hello','hello-result','virama')
    assert len(services.list_translations(db,b))==0
    with pytest.raises(PermissionDenied): services.delete_translation(db,b,tid)

def test_requester_cannot_approve_own_and_reviewer_can_approve(envdb):
    db,u=envdb; contrib=issue_token(u['contributor']); editor=issue_token(u['editor'])
    tid=services.create_translation(db,contrib,'hello','hello-result','virama'); rid=services.create_review(db,contrib,tid)
    # Give editor a review request of their own to exercise the SoD denial.
    db.execute("INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='editor' AND p.name='review:create'")
    db.execute("INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='editor' AND p.name='translation:create'"); db.commit()
    own_tid=services.create_translation(db,editor,'own','result','virama'); own_rid=services.create_review(db,editor,own_tid)
    with pytest.raises(PermissionDenied): services.review_request(db,editor,own_rid,'approved')
    # Editor is separate from the original requester and can approve.
    services.review_request(db,editor,rid,'approved')
    assert db.execute('SELECT status FROM review_requests WHERE id=?',(rid,)).fetchone()['status']=='approved'

def test_last_admin_and_self_demotion_protected(envdb):
    db,u=envdb; admin=issue_token(u['admin'])
    with pytest.raises(PermissionDenied): services.set_role(db,admin,u['admin'],'user','safe-demo-password-2026')
    # A second admin means the first can demote another admin.
    cur=db.execute('INSERT INTO users(username,pw_hash) VALUES(?,?)',('admin2',TEST_HASH)); other=cur.lastrowid
    aid=db.execute("SELECT id FROM roles WHERE name='admin'").fetchone()['id']; db.execute('INSERT INTO user_roles VALUES(?,?)',(other,aid)); db.commit()
    services.set_role(db,admin,other,'user','safe-demo-password-2026')

def test_logout_revokes_token(envdb):
    db,u=envdb; token=issue_token(u['editor']); assert user_from_token(token)==u['editor']; assert logout(token); assert user_from_token(token) is None

def test_sqlite_backup_restore_preserves_rows_and_audit_chain(envdb,tmp_path):
    import hashlib, json
    db,users=envdb
    log_event(db,users['admin'],'test.restore','synthetic','OK')
    backup=tmp_path/'backup.sqlite'; restored=tmp_path/'restored.sqlite'
    backup_db(str(db.execute('PRAGMA database_list').fetchone()['file']),str(backup))
    restore_db(str(backup),str(restored))
    copy=get_connection(str(restored))
    tables=('users','translations','glossaries','review_requests','audit_log')
    counts={table:copy.execute(f'SELECT COUNT(*) n FROM {table}').fetchone()['n'] for table in tables}
    entries=[tuple(row) for row in copy.execute('SELECT stamp,actor_id,action,target,outcome,prev_hash,entry_hash FROM audit_log ORDER BY id')]
    digest=hashlib.sha256(json.dumps({'counts':counts,'audit':entries},sort_keys=True).encode()).hexdigest()
    source_entries=[tuple(row) for row in db.execute('SELECT stamp,actor_id,action,target,outcome,prev_hash,entry_hash FROM audit_log ORDER BY id')]
    source_counts={table:db.execute(f'SELECT COUNT(*) n FROM {table}').fetchone()['n'] for table in tables}
    source_digest=hashlib.sha256(json.dumps({'counts':source_counts,'audit':source_entries},sort_keys=True).encode()).hexdigest()
    assert counts=={'users':5,'translations':0,'glossaries':0,'review_requests':0,'audit_log':1}
    assert digest==source_digest
    assert verify_chain(copy)==(True,None)
    copy.close()


def test_PT01_parameterized_login_rejects_sql_injection(envdb):
    db, users = envdb
    uid, message = login(db, "' OR '1'='1' --", "safe-demo-password-2026")
    assert uid is None and message == "Invalid username or password"
    assert db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    injected_text = "' OR '1'='1'; DROP TABLE users; --"
    translation_id = services.create_translation(db, issue_token(users["user"]), injected_text, "safe text")
    assert db.execute("SELECT source_text FROM translations WHERE id=?", (translation_id,)).fetchone()[0] == injected_text


def test_PT02_brute_force_is_locked_and_attempts_are_logged(envdb):
    db, _ = envdb
    for _ in range(5):
        assert login(db, "user", "incorrect-password") [0] is None
    assert login(db, "user", "safe-demo-password-2026")[0] is None
    for index in range(5):
        login(db, f"unknown-{index}", "one-password-spray")
    total = db.execute("SELECT COUNT(*) n FROM audit_log WHERE action='auth.login'").fetchone()["n"]
    assert total == 11
    assert verify_chain(db) == (True, None)


def test_PT03_idor_denial_is_recorded(envdb):
    db, users = envdb
    owner_token = issue_token(users["user"])
    attacker_id = db.execute("INSERT INTO users(username,pw_hash) VALUES(?,?)", ("attacker", TEST_HASH)).lastrowid
    user_role = db.execute("SELECT id FROM roles WHERE name='user'").fetchone()["id"]
    db.execute("INSERT INTO user_roles VALUES(?,?)", (attacker_id, user_role))
    db.commit()
    attacker_token = issue_token(attacker_id)
    translation_id = services.create_translation(db, owner_token, "source", "result")
    with pytest.raises(PermissionDenied):
        services.delete_translation(db, attacker_token, translation_id)
    denial = db.execute("SELECT action,target,outcome FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(denial) == ("authz.denied", f"translation:{translation_id}", "DENIED")


def test_PT04_vertical_escalation_is_denied_and_logged(envdb):
    db, users = envdb
    with pytest.raises(PermissionDenied):
        services.create_glossary(db, issue_token(users["user"]), "test", "result")
    assert db.execute("SELECT outcome FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT05_unauthenticated_service_call_is_denied(envdb):
    db, _ = envdb
    with pytest.raises(PermissionDenied):
        services.create_translation(db, None, "source", "result")
    assert db.execute("SELECT outcome FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT07_deactivation_invalidates_an_existing_token(envdb):
    db, users = envdb
    admin_token = issue_token(users["admin"])
    stale_token = issue_token(users["user"])
    services.deactivate_user(db, admin_token, users["user"], "safe-demo-password-2026")
    assert user_from_token(stale_token, db) is None
    with pytest.raises(PermissionDenied):
        services.list_translations(db, stale_token)


def test_PT07_role_removal_takes_effect_on_the_next_request(envdb):
    db, users = envdb
    admin = issue_token(users["admin"])
    user_token = issue_token(users["user"])
    services.set_role(db, admin, users["user"], "editor", "safe-demo-password-2026")
    assert user_from_token(user_token, db) == users["user"]
    with pytest.raises(PermissionDenied):
        services.create_translation(db, user_token, "source", "result")
    assert db.execute("SELECT outcome FROM audit_log WHERE action='authz.denied' ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT08_encrypted_review_notes_are_unreadable_at_rest(envdb):
    db, users = envdb
    contrib = issue_token(users["contributor"])
    editor = issue_token(users["editor"])
    translation_id = services.create_translation(db, contrib, "source", "result")
    review_id = services.create_review(db, contrib, translation_id)
    secret_note = "fictional confidential review note"
    services.review_request(db, editor, review_id, "approved", secret_note)
    stored = db.execute("SELECT notes_enc FROM review_requests WHERE id=?", (review_id,)).fetchone()[0]
    assert secret_note not in stored
    assert services.list_reviews(db, editor)[0]["notes"] == secret_note


def test_encryption_fails_closed_without_or_with_invalid_key(monkeypatch):
    from app.crypto import encrypt_field

    monkeypatch.delenv("FERNET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="FERNET_KEY is required"):
        encrypt_field("synthetic note")

    monkeypatch.setenv("FERNET_KEY", "not-a-valid-fernet-key")
    with pytest.raises(RuntimeError, match="FERNET_KEY is invalid"):
        encrypt_field("synthetic note")


def test_PT09_editing_or_deleting_an_audit_row_is_detected(envdb):
    db, users = envdb
    log_event(db, users["admin"], "test.one", "one", "OK")
    first_id = db.execute("SELECT id FROM audit_log ORDER BY id LIMIT 1").fetchone()[0]
    db.execute("UPDATE audit_log SET action='changed' WHERE id=?", (first_id,))
    db.commit()
    assert verify_chain(db) == (False, first_id)


def test_PT09_deleting_the_last_audit_row_is_detected(envdb):
    db, users = envdb
    log_event(db, users["admin"], "test.one", "one", "OK")
    log_event(db, users["admin"], "test.two", "two", "OK")
    last_id = db.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
    db.execute("DELETE FROM audit_log WHERE id=?", (last_id,))
    db.commit()
    assert verify_chain(db) == (False, last_id)


def test_PT10_invalid_and_oversized_inputs_are_rejected(envdb):
    db, users = envdb
    token = issue_token(users["user"])
    with pytest.raises(ValueError):
        services.create_translation(db, token, "   ", "result")
    with pytest.raises(ValueError):
        services.create_translation(db, token, "x" * 10001, "result")
    with pytest.raises(ValueError):
        services.create_translation(db, token, 42, "result")
    script_text = "<script>alert('x')</script>"
    translation_id = services.create_translation(db, token, script_text, "rendered as text")
    assert db.execute("SELECT source_text FROM translations WHERE id=?", (translation_id,)).fetchone()[0] == script_text


def test_password_enforces_bcrypt_byte_limit_and_common_blocklist():
    from app.auth import hash_password
    with pytest.raises(ValueError):
        hash_password("é" * 40)
    with pytest.raises(ValueError):
        hash_password("password1234")


def test_admin_lifecycle_reauthentication_role_and_password_reset(envdb):
    db, users = envdb
    admin = issue_token(users["admin"])
    new_id = services.create_user(db, admin, "safe-demo-password-2026", "new-account", "another-safe-password-2026", "user")
    with pytest.raises(PermissionDenied):
        services.set_role(db, admin, new_id, "editor", "wrong-current-password")
    services.set_role(db, admin, new_id, "editor", "safe-demo-password-2026")
    services.reset_password(db, admin, new_id, "safe-demo-password-2026", "reset-safe-password-2026")
    new_token = issue_token(new_id)
    services.deactivate_user(db, admin, new_id, "safe-demo-password-2026")
    assert user_from_token(new_token, db) is None
    services.reactivate_user(db, admin, new_id, "safe-demo-password-2026")
    assert user_from_token(new_token, db) == new_id
    row = db.execute("SELECT pw_hash FROM users WHERE id=?", (new_id,)).fetchone()
    from app.auth import verify_password
    assert verify_password("reset-safe-password-2026", row["pw_hash"])


def test_review_request_delete_and_glossary_crud(envdb):
    db, users = envdb
    editor = issue_token(users["editor"])
    glossary_id = services.create_glossary(db, editor, "new", "ᜈᜓ")
    services.update_glossary(db, editor, glossary_id, "new", "ᜈᜓ", "demo")
    assert any(row["id"] == glossary_id for row in services.list_glossaries(db, editor))
    services.delete_glossary(db, editor, glossary_id)
    contrib = issue_token(users["contributor"])
    translation_id = services.create_translation(db, contrib, "source", "result")
    review_id = services.create_review(db, contrib, translation_id)
    services.delete_review(db, editor, review_id)
    assert db.execute("SELECT 1 FROM review_requests WHERE id=?", (review_id,)).fetchone() is None


def test_ensure_admin_creates_and_reactivates_admin(tmp_path, monkeypatch):
    from app.auth import login, user_from_token
    from app.db import get_connection, init_db
    from app.rbac import seed_rbac
    from data.seed_demo import ensure_admin

    monkeypatch.setenv("JWT_SECRET", "t" * 48)
    monkeypatch.setenv("AUDIT_KEY", "u" * 48)
    monkeypatch.setenv("ADMIN_USERNAME", "web_admin_user")
    monkeypatch.setenv("ADMIN_PASSWORD", "web-admin-password-2026")

    db = get_connection(tmp_path / "web_startup.db")
    try:
        init_db(db)
        seed_rbac(db)
        admin_id = ensure_admin(db)
        db.execute("UPDATE users SET active = 0 WHERE id = ?", (admin_id,))
        db.commit()

        assert ensure_admin(db) == admin_id
        uid, token = login(db, "web_admin_user", "web-admin-password-2026")
        assert uid == admin_id
        assert user_from_token(token, db) == admin_id
        role_row = db.execute(
            "SELECT r.name FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE ur.user_id = ?",
            (admin_id,),
        ).fetchone()
        assert role_row is not None and role_row["name"] == "admin"
    finally:
        db.close()


def test_favorites_and_quiz_scores(envdb):
    db, users = envdb
    user_token = issue_token(users["user"])
    other_token = issue_token(users["contributor"])

    tid = services.create_translation(db, user_token, "salamat", to_baybayin_str := "ᜐᜎᜋᜆ᜔")
    assert services.toggle_favorite(db, user_token, tid) is True
    assert services.list_translations(db, user_token)[0]["favorite"] == 1
    assert services.toggle_favorite(db, user_token, tid) is False

    with pytest.raises(PermissionDenied):
        services.toggle_favorite(db, other_token, tid)

    score_id = services.record_quiz_score(db, user_token, 4, 5)
    assert score_id > 0
    scores = services.list_quiz_scores(db, user_token)
    assert len(scores) == 1 and scores[0]["score"] == 4 and scores[0]["total"] == 5

    with pytest.raises(ValueError):
        services.record_quiz_score(db, user_token, 6, 5)


def test_editor_content_management_and_admin_analytics(envdb):
    db, users = envdb
    user_token = issue_token(users["user"])
    editor_token = issue_token(users["editor"])
    admin_token = issue_token(users["admin"])

    with pytest.raises(PermissionDenied):
        services.add_word_of_day(db, user_token, "pag-asa", "hope")
    with pytest.raises(PermissionDenied):
        services.analytics_summary(db, editor_token)

    wotd_id = services.add_word_of_day(db, editor_token, "pag-asa", "hope")
    assert any(row["id"] == wotd_id for row in services.list_word_of_day(db))
    services.delete_word_of_day(db, editor_token, wotd_id)
    assert services.list_word_of_day(db) == []

    q_id = services.add_quiz_question(db, editor_token, "What is ᜀ?", "a", "i", "u", "ka", "Standalone vowel a")
    assert any(row["id"] == q_id for row in services.list_quiz_questions(db))
    services.delete_quiz_question(db, admin_token, q_id)
    assert services.list_quiz_questions(db) == []

    summary = services.analytics_summary(db, admin_token)
    assert summary["users"] == 5 and summary["active_users"] == 5


def test_dictionary_lookup_and_tts_url():
    import httpx
    from app.api_client import build_tts_url, lookup_word

    def handler(request: httpx.Request) -> httpx.Response:
        if "wiktionary.org" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "tl": [
                        {
                            "partOfSpeech": "Noun",
                            "definitions": [
                                {"definition": "<b>thank you</b>", "examples": ["<i>Salamat</i> po."]}
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = lookup_word("salamat!", client=client)
        assert result["word"] == "salamat"
        assert result["language"] == "Tagalog"
        assert result["entries"][0]["definitions"] == ["thank you"]
        assert result["entries"][0]["examples"] == ["Salamat po."]

    tts_url = build_tts_url("magandang umaga")
    assert "tl=tl" in tts_url and "magandang+umaga" in tts_url


def test_word_of_the_day_rotates_daily():
    from baybayin import get_word_of_the_day

    day1 = get_word_of_the_day(day_index=0)
    day2 = get_word_of_the_day(day_index=1)
    assert day1["word"] != day2["word"]

    custom = [{"word": "gunita", "meaning": "Memory"}]
    custom_day1 = get_word_of_the_day(day_index=0, custom_words=custom)
    custom_day2 = get_word_of_the_day(day_index=1, custom_words=custom)
    assert custom_day1["word"] == "gunita"
    assert custom_day2["word"] != custom_day1["word"]


