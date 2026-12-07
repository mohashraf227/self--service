# Phase 4 - Mohamed Ashraf (FR-04 to FR-07)
Copy these files over the project root (the folder with app.py). routes.py, repository_factory.py,
base.html, both schema files and tests/test_srs_features.py are shared files.

## Routes
/admin/prerequisites, /admin/sections, /admin/registration (and their POST actions)

## New table
registration_periods(period_id, semester UNIQUE, start_at DATETIME, end_at DATETIME)

## Agreement for Youssef
models/registration_period.py: is_registration_open(semester, now) -> bool

## Decisions (confirm with Aser)
- One section per course per semester (enrollments has no section_id).
- Course and semester of a section cannot change while students are enrolled.

## Shared test change
The advisor sweep in test_srs_features.py now replaces every <int:...> in a URL.

## Run
Database: sql/migration.sql, seed_test_data.sql, then seed_sections.sql
Tests: pytest -v
