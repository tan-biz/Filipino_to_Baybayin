# Changelog

All notable changes to ISALIN are documented in this file.

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-13

First official release of ISALIN, including the integrated application and its finalized software engineering documentation.

### Added

- Implemented Filipino-to-Baybayin transliteration using a rule-based conversion approach.
- Added reverse conversion, syllable breakdown, `virama` and `drop` final-consonant modes, an on-screen keyboard, and PNG card export.
- Added image-assisted text recognition using Tesseract OCR and image preprocessing.
- Added dictionary lookup with a fallback source, Filipino text-to-speech, daily Word of the Day, and camera scanning.
- Added user registration and authentication with role-based access control for users, contributors, editors, and administrators.
- Added SQLite database integration for persistent application data.
- Added translation history and review workflow functionality.
- Added HMAC-chained event logging for audit integrity.
- Added encrypted reviewer notes, SQLite backup and restore, and security diagnostics.
- Added learning features, including the Baybayin character guide, Word of the Day, Baybayin keyboard, and practice quiz.
- Added translation image export functionality.
- Added the finalized Software Requirements Specification (SRS), including requirements, UML diagrams, and the Requirements Traceability Matrix.
- Added the architectural blueprint package, including quality attribute scenarios, weighted decision matrix, Architecture Decision Records (ADRs), architecture diagrams, design patterns, and security-by-design documentation.
- Added the verification and validation package, including test plans, test designs, manual test cases, UAT documentation, automated test results, and defect summaries.
- Added software configuration and project management documentation, including the release plan, effort estimates, and risk register.

### Changed

- Refined system requirements, scope, and limitations to reflect the implemented application.
- Updated architecture documentation to align with the final application structure and implementation.
- Consolidated project documentation and supporting evidence for the final release.
- Updated project documentation and release identification to version 1.0.0.

### Security

- Added bcrypt password hashing.
- Added short-lived JWT-based session handling.
- Added Fernet encryption for review notes.
- Implemented role-based authorization and HMAC-chained audit event logging.

### Verification

- Recorded 116 passing automated tests: 92 authorization/security tests and 24 transliteration tests.
- Recorded 70% combined statement-and-branch coverage across the application service layer (`app/`).
- Recorded 73% coverage for `app/services.py`.
- Documented that the reported coverage remained below the 80% target and that the historical test results were not rerun for this manuscript revision.

### Known Limitations

- OCR recognition is dependent on image quality and preprocessing conditions.
- Handwritten text recognition is not supported.
- Image-based OCR is intended for Filipino-to-Baybayin transliteration, not general-purpose language translation.
- Baybayin-to-Filipino conversion is limited to the supported text-input workflow.

---

## [0.5] - 2026-09-08

- Initial midterm Software Requirements Specification (SRS) draft.
