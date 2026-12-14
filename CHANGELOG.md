# Changelog

Notable changes to ISALIN are recorded here. This changelog follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-13

First official release of ISALIN, bringing together the Filipino-to-Baybayin learning application and its security and software engineering documentation.

### Added

- Filipino-to-Baybayin transliteration with `virama` and `drop` final-consonant modes, reverse conversion, syllable breakdown, an on-screen keyboard, and PNG card export.
- Dictionary lookup with a fallback source, Filipino text-to-speech, a rotating Word of the Day, image OCR, and camera scanning.
- Learning features including the Baybayin chart, practice quiz, translation history, favorites, and saved quiz scores.
- User accounts, role-based permissions, protected translation and review workflows, bcrypt password hashing, token handling, and login lockout.
- Tamper-evident audit records, encrypted reviewer notes, SQLite backup and restore, and security diagnostics.
- Automated tests, security scan reports, architecture records, and the IAS security and project documentation.
- Render deployment configuration for the web application.

### Security

- Added bcrypt password hashing, short-lived JWT sessions, encrypted reviewer notes, role-based authorization, and tamper-evident audit logging.

### Known Limitations

- OCR accuracy depends on image quality and preprocessing; handwritten text recognition is not supported.
- Baybayin-to-Filipino conversion is limited to the supported text-input workflow.

### Changed

- Updated the scanner camera interface and preview behavior.
- Refined the project overview and added architecture diagrams, decision records, and quality attribute scenarios.

