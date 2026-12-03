PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)), failed INTEGER NOT NULL DEFAULT 0, locked_until REAL, contact_enc TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS roles(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS permissions(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS user_roles(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, role_id INTEGER NOT NULL REFERENCES roles(id), PRIMARY KEY(user_id,role_id));
CREATE TABLE IF NOT EXISTS role_permissions(role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE, permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE, PRIMARY KEY(role_id,permission_id));
CREATE TABLE IF NOT EXISTS translations(id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id), source_text TEXT NOT NULL, result_text TEXT NOT NULL, final_consonant TEXT NOT NULL CHECK(final_consonant IN('virama','drop')), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS glossaries(id INTEGER PRIMARY KEY, latin TEXT NOT NULL UNIQUE, baybayin TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS review_requests(id INTEGER PRIMARY KEY, translation_id INTEGER NOT NULL REFERENCES translations(id) ON DELETE CASCADE, requested_by INTEGER NOT NULL REFERENCES users(id), reviewed_by INTEGER REFERENCES users(id), status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN('pending','approved','rejected')), notes_enc TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL, target TEXT NOT NULL, outcome TEXT NOT NULL, prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revoked_tokens(jti TEXT PRIMARY KEY, expires_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_translation_owner ON translations(owner_id);
CREATE INDEX IF NOT EXISTS idx_audit_stamp ON audit_log(stamp);CREATE UNIQUE INDEX IF NOT EXISTS idx_review_requester_translation ON review_requests(translation_id, requested_by);

