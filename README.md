# ISALIN
 
**An Image-Assisted Filipino-to-Baybayin Transliteration System Using Optical Character Recognition and Rule-Based Conversion**
 
*Photograph or type Filipino text, review it, and see it written in Baybayin.*
 
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Flet 1.1.3](https://img.shields.io/badge/Flet-1.1.3-informational)
![Database: SQLite](https://img.shields.io/badge/database-SQLite-lightgrey)
 
| | |
|---|---|
| **Institution** | Camarines Sur Polytechnic Colleges, College of Computer Studies |
| **Program** | Bachelor of Science in Computer Science |
| **Course context** | CS 3110 – Software Engineering 1 (capstone). The security components also serve CS 319 (see [Track and Course Context](#track-and-course-context)). |
| **Team** | I-Git |
| **Version** | 1.0.0, release tag `v1.0.0`, per the manuscript. `[TO CONFIRM: the tag and a CHANGELOG are not in the repository files reviewed.]` |
| **Recorded demonstration** | See [Recorded Demonstration](#recorded-demonstration) |
 
---
 
## Table of Contents
 
1. [Project Overview](#project-overview)
2. [Track and Course Context](#track-and-course-context)
3. [Key Features](#key-features)
4. [Technology Stack](#technology-stack)
5. [System Architecture and Project Structure](#system-architecture-and-project-structure)
6. [User Roles and Permissions](#user-roles-and-permissions)
7. [Installation and Setup Guide](#installation-and-setup-guide)
8. [Running the Application](#running-the-application)
9. [Running Tests and Verification](#running-tests-and-verification)
10. [Demo Accounts and Sample Data](#demo-accounts-and-sample-data)
11. [Project Scope and Limitations](#project-scope-and-limitations)
12. [Security and Data Privacy](#security-and-data-privacy)
13. [SDG Alignment and Project Significance](#sdg-alignment-and-project-significance)
14. [Team Members](#team-members)
15. [Documentation and References](#documentation-and-references)
16. [Recorded Demonstration](#recorded-demonstration)
17. [License](#license)
 
---
 
## Project Overview
 
ISALIN is a Python application built with the [Flet](https://flet.dev/) framework. It converts printed or typed Filipino text into Baybayin, the pre-colonial Philippine script. It combines Optical Character Recognition (OCR) with a rule-based transliteration algorithm, and adds learning resources, personal translation records, a review workflow, and role-based administration.
 
**The problem.** Many Filipinos see Baybayin in cultural materials but have no easy way to write or read it. Most existing tools only recognize Baybayin glyphs and convert them to Latin text. ISALIN works in the other direction: it starts from Filipino text that learners already understand and shows how it is written in Baybayin.
 
**How OCR and transliteration work together.** The image-assisted workflow is:
 
1. The user uploads an image or captures one with a supported camera.
2. The app runs Tesseract OCR (through Pytesseract) on both the original image and a preprocessed copy (grayscale, upscaling of narrow images, denoising, Otsu thresholding). It keeps whichever result has the higher mean word confidence.
3. The recognized text is placed in the Filipino text box, where the user can **review and correct it**.
4. The rule-based algorithm converts the text to Baybayin characters (Unicode block U+1700–U+171F).
5. The Baybayin result is displayed, with a syllable breakdown.
 
Users can also type Filipino directly, or enter Baybayin with the built-in on-screen keyboard to convert it back to Latin text. The Baybayin-to-Filipino direction works only in this text-input workflow, not through the camera or OCR.
 
**Intended users and beneficiaries.** Students, educators, and individuals interested in Baybayin who want to explore, practice, and learn the script. Editors and administrators curate learning content and manage accounts.
 
**One-sentence system description.**
 
> Our system lets students, educators, and Baybayin learners convert printed or typed Filipino text into Baybayin, and practice the script, using OCR, a rule-based transliteration engine, and role-based learning and record-management features.
 
---
 
## Track and Course Context
 
The repository combines the CS 3110 capstone with the security work for CS 319.
 
- **CS 3110 (Software Engineering 1).** The approved scope, requirements, and engineering decisions are in the team's capstone manuscript, *CS3110 Capstone Manuscript* (Version 1.0.0). 
[add other course]
 
---
 
## Key Features
 
Status legend: **Implemented** means verified in the source code. **Partial** means part of the capability is present. **Deferred / out of scope** means it is not provided.
 
### 1. Image-Assisted Transliteration
 
| Feature | Status | Notes |
|---|---|---|
| Image upload | Implemented | Image file picker (`ft.FilePicker`, image files only). |
| Camera capture | Implemented | Uses `flet-camera` on web and native mobile (rear camera preferred). On Windows desktop the app uses an OpenCV capture stream. Availability depends on device, browser, and permissions. |
| Image preprocessing | Implemented | `ocr_test.preprocess`: grayscale, upscale if width is under 1200 px, `fastNlMeansDenoising`, Otsu threshold. |
| OCR text extraction | Implemented | Pytesseract with the `eng` language only. |
| OCR confidence handling | Implemented (internal) | Mean word confidence is compared for the original and preprocessed images, and the higher-scoring text is used. Confidence values are **not shown** to the user. |
| Review and correction | Implemented | Extracted text is placed in an editable Filipino text box before or after conversion. |
 
### 2. Text-Based Transliteration
 
| Feature | Status | Notes |
|---|---|---|
| Filipino → Baybayin | Implemented | `baybayin.to_baybayin`. |
| Baybayin → Filipino | Implemented | `baybayin.from_baybayin`, selected with the direction dropdown in the text interface only. |
| Integrated Baybayin keyboard | Implemented | On-screen keyboard that inserts characters into the input field. |
| Live transliteration | Implemented | "Live translate" switch (on by default). |
| Syllable breakdown | Implemented | `breakdown_text` output shown in the translator. |
| Dictionary lookup and pronunciation | Implemented (external services) | Wiktionary and Free Dictionary API lookups, and a Google Translate text-to-speech URL. These need an internet connection. See [Security and Data Privacy](#security-and-data-privacy). |
