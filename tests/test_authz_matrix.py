import pytest
from pathlib import Path
from app.db import get_connection, get_database_path, init_db
from app.auth import hash_password, issue_token, login, user_from_token, logout
from app.rbac import has_permission, PermissionDenied
from app.audit import log_event, verify_chain
from app.db import backup_db, restore_db
from app import services

PERMISSIONS={'admin':['user:read','user:manage','glossary:create','glossary:read','glossary:update','glossary:delete','translation:read','review:read','audit:read','audit:verify'],
'translator':['translation:create','translation:read','translation:update','translation:delete','review:create','glossary:read'],
'reviewer':['translation:read','review:read','review:approve','review:delete','glossary:create','glossary:read','glossary:update','glossary:delete'],
'auditor':['audit:read','audit:verify']}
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

def test_password_hash_and_generic_lockout(envdb):
    db,users=envdb
    assert login(db,'translator','wrong-password-nope')[0] is None
    for _ in range(4): login(db,'translator','wrong-password-nope')
    assert login(db,'translator','safe-demo-password-2026')[0] is None

def test_deactivated_user_token_rejected(envdb):
    db,u=envdb; token=issue_token(u['translator']); db.execute('UPDATE users SET active=0 WHERE id=?',(u['translator'],)); db.commit()
    assert user_from_token(token) is None

def test_expired_tampered_and_unsigned_tokens_rejected(envdb):
    import jwt
    db,u=envdb; valid=issue_token(u['translator'])
    assert user_from_token(valid+'.bad') is None
    unsigned=jwt.encode({'sub':str(u['translator']),'exp':9999999999},key='',algorithm='none')
    assert user_from_token(unsigned) is None
    expired=jwt.encode({'sub':str(u['translator']),'exp':1,'iat':0,'jti':'expired'},'test-secret-that-is-at-least-thirty-two-characters',algorithm='HS256')
    assert user_from_token(expired) is None

def test_horizontal_access_denied_and_own_rows_only(envdb):
    db,u=envdb; a,b=issue_token(u['translator']),issue_token(u['translator'])
    # Change second token's fixture to a separate translator identity.
    cur=db.execute('INSERT INTO users(username,pw_hash) VALUES(?,?)',('second',TEST_HASH)); other=cur.lastrowid
    rid=db.execute("SELECT id FROM roles WHERE name='translator'").fetchone()['id']; db.execute('INSERT INTO user_roles VALUES(?,?)',(other,rid)); db.commit()
    b=issue_token(other)
    tid=services.create_translation(db,a,'hello','hello-result','virama')
    assert len(services.list_translations(db,b))==0
    with pytest.raises(PermissionDenied): services.delete_translation(db,b,tid)

def test_requester_cannot_approve_own_and_reviewer_can_approve(envdb):
    db,u=envdb; trans=issue_token(u['translator']); reviewer=issue_token(u['reviewer'])
    tid=services.create_translation(db,trans,'hello','hello-result','virama'); rid=services.create_review(db,trans,tid)
    # Give reviewer a review request of their own to exercise the SoD denial.
    db.execute("INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='reviewer' AND p.name='review:create'")
    db.execute("INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='reviewer' AND p.name='translation:create'"); db.commit()
    own_tid=services.create_translation(db,reviewer,'own','result','virama'); own_rid=services.create_review(db,reviewer,own_tid)
    with pytest.raises(PermissionDenied): services.review_request(db,reviewer,own_rid,'approved')
    # Reviewer is separate from the original requester and can approve.
    services.review_request(db,reviewer,rid,'approved')
    assert db.execute('SELECT status FROM review_requests WHERE id=?',(rid,)).fetchone()['status']=='approved'

def test_last_admin_and_self_demotion_protected(envdb):
    db,u=envdb; admin=issue_token(u['admin'])
    with pytest.raises(PermissionDenied): services.set_role(db,admin,u['admin'],'translator','safe-demo-password-2026')
    # A second admin means the first can demote another admin.
    cur=db.execute('INSERT INTO users(username,pw_hash) VALUES(?,?)',('admin2',TEST_HASH)); other=cur.lastrowid
    aid=db.execute("SELECT id FROM roles WHERE name='admin'").fetchone()['id']; db.execute('INSERT INTO user_roles VALUES(?,?)',(other,aid)); db.commit()
    services.set_role(db,admin,other,'translator','safe-demo-password-2026')

def test_logout_revokes_token(envdb):
    db,u=envdb; token=issue_token(u['auditor']); assert user_from_token(token)==u['auditor']; assert logout(token); assert user_from_token(token) is None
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
    assert counts=={'users':4,'translations':0,'glossaries':0,'review_requests':0,'audit_log':1}
    assert digest==source_digest
    assert verify_chain(copy)==(True,None)
    copy.close()


def test_PT01_parameterized_login_rejects_sql_injection(envdb):
    db, users = envdb
    uid, message = login(db, "' OR '1'='1' --", "safe-demo-password-2026")
    assert uid is None and message == "Invalid username or password"
    assert db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    injected_text = "' OR '1'='1'; DROP TABLE users; --"
    translation_id = services.create_translation(db, issue_token(users["translator"]), injected_text, "safe text")
    assert db.execute("SELECT source_text FROM translations WHERE id=?", (translation_id,)).fetchone()[0] == injected_text


def test_PT02_brute_force_is_locked_and_attempts_are_logged(envdb):
    db, _ = envdb
    for _ in range(5):
        assert login(db, "translator", "incorrect-password") [0] is None
    assert login(db, "translator", "safe-demo-password-2026")[0] is None
    for index in range(5):
        login(db, f"unknown-{index}", "one-password-spray")
    total = db.execute("SELECT COUNT(*) n FROM audit_log WHERE action='auth.login'").fetchone()["n"]
    assert total == 11
    assert verify_chain(db) == (True, None)


def test_PT03_idor_denial_is_recorded(envdb):
    db, users = envdb
    owner_token = issue_token(users["translator"])
    attacker_id = db.execute("INSERT INTO users(username,pw_hash) VALUES(?,?)", ("attacker", TEST_HASH)).lastrowid
    translator_role = db.execute("SELECT id FROM roles WHERE name='translator'").fetchone()["id"]
    db.execute("INSERT INTO user_roles VALUES(?,?)", (attacker_id, translator_role))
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
        services.create_glossary(db, issue_token(users["translator"]), "test", "result")
    assert db.execute("SELECT outcome FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT05_unauthenticated_service_call_is_denied(envdb):
    db, _ = envdb
    with pytest.raises(PermissionDenied):
        services.create_translation(db, None, "source", "result")
    assert db.execute("SELECT outcome FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT07_deactivation_invalidates_an_existing_token(envdb):
    db, users = envdb
    admin_token = issue_token(users["admin"])
    stale_token = issue_token(users["translator"])
    services.deactivate_user(db, admin_token, users["translator"], "safe-demo-password-2026")
    assert user_from_token(stale_token, db) is None
    with pytest.raises(PermissionDenied):
        services.list_translations(db, stale_token)


def test_PT07_role_removal_takes_effect_on_the_next_request(envdb):
    db, users = envdb
    admin = issue_token(users["admin"])
    translator_token = issue_token(users["translator"])
    services.set_role(db, admin, users["translator"], "auditor", "safe-demo-password-2026")
    assert user_from_token(translator_token, db) == users["translator"]
    with pytest.raises(PermissionDenied):
        services.create_translation(db, translator_token, "source", "result")
    assert db.execute("SELECT outcome FROM audit_log WHERE action='authz.denied' ORDER BY id DESC LIMIT 1").fetchone()[0] == "DENIED"


def test_PT08_encrypted_review_notes_are_unreadable_at_rest(envdb):
    db, users = envdb
    translator = issue_token(users["translator"])
    reviewer = issue_token(users["reviewer"])
    translation_id = services.create_translation(db, translator, "source", "result")
    review_id = services.create_review(db, translator, translation_id)
    secret_note = "fictional confidential review note"
    services.review_request(db, reviewer, review_id, "approved", secret_note)
    stored = db.execute("SELECT notes_enc FROM review_requests WHERE id=?", (review_id,)).fetchone()[0]
    assert secret_note not in stored
    assert services.list_reviews(db, reviewer)[0]["notes"] == secret_note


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
    token = issue_token(users["translator"])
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
    new_id = services.create_user(db, admin, "safe-demo-password-2026", "new-account", "another-safe-password-2026", "translator")
    with pytest.raises(PermissionDenied):
        services.set_role(db, admin, new_id, "reviewer", "wrong-current-password")
    services.set_role(db, admin, new_id, "reviewer", "safe-demo-password-2026")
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
    reviewer = issue_token(users["reviewer"])
    glossary_id = services.create_glossary(db, reviewer, "new", "ᜈᜓ")
    services.update_glossary(db, reviewer, glossary_id, "new", "ᜈᜓ", "demo")
    assert any(row["id"] == glossary_id for row in services.list_glossaries(db, reviewer))
    services.delete_glossary(db, reviewer, glossary_id)
    translator = issue_token(users["translator"])
    translation_id = services.create_translation(db, translator, "source", "result")
    review_id = services.create_review(db, translator, translation_id)
    services.delete_review(db, reviewer, review_id)
    assert db.execute("SELECT 1 FROM review_requests WHERE id=?", (review_id,)).fetchone() is None


def test_ensure_admin_creates_and_reactivates_admin(tmp_path, monkeypatch):
    import asyncio
    from app.db import get_connection, init_db
    from app.rbac import seed_rbac
    from data.seed_demo import ensure_admin
    from flet_app import AppState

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
        state = AppState(db)
        asyncio.run(state.sign_in("web_admin_user", "web-admin-password-2026"))
        assert state.is_admin is True
    finally:
        db.close()

