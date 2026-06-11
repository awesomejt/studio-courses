# studio-courses — Requirements

## Purpose

Manage online training courses from planning through publishing: structure (course →
chapter → lesson), per-lesson production tracking, and progress roll-ups, for platforms
like Udemy and YouTube.

## Functional requirements

### Course management
- CRUD courses: title, abbreviation (unique per org), slug, description, category,
  target platform, instructors, relative working path.
- Course lifecycle: `planning → in_production → publishing → published`, plus `archived`.
- Multiple courses per organization; list/filter/search.

### Chapters
- CRUD chapters within a course: title, slug, explicit dense position.
- Reorder chapters atomically (full ordered ID list).

### Lessons
- CRUD lessons within a chapter: title, short name, slug, lesson type
  (presentation, screen, document, quiz, text), instructors (default from settings),
  optional duration, explicit dense position.
- Lesson lifecycle: `planning → scripting → recording → editing → publishing →
  captioning → completed` (stages skippable).
- Asset progress per lesson using the shared vocabulary (outline, script, audio
  recording/editing, video recording/editing, illustrations, titles, captions), each
  `not_applicable | not_started | in_progress | blocked | done`.
- Move lesson to another chapter (same course or same-org course), position preserved
  semantics defined (append to target).

### Progress roll-ups
- Chapter progress = derived from its lessons' statuses/assets; course progress = derived
  from chapters. Computed on read (`GET /courses/{id}/progress`), never stored.

### Hierarchy integrity
- Enforced by schema: lessons require a chapter, chapters require a course; everything in
  one course belongs to one organization. (Replaces app-code validation in the monorepo.)

### Paths
- Relative paths derived from slugs (`<course>/<chapter>/<lesson>`); numbered-prefix
  presentation (`01_introduction`) is the CLI's concern at scaffold time.

### Bulk operations
- Server-side bulk endpoints to back `studio course bulk rename|move|reorder|copy`
  (CSV parsing stays in the CLI; the API takes JSON lists).
- Copy: deep-copy chapter (with lessons) or course (with chapters+lessons) within org.

### Import / export
- Full-tree export (course → chapters → lessons incl. asset states) as JSON.
- Full-tree import (the `course.yaml` workflow — YAML→JSON shaping in the CLI),
  idempotent on `(organization, abbreviation)`.

### Todos / Audit / Settings
- Todo list per course; audit on every mutation; org settings incl. `default_instructor`,
  `default_lesson_type` — all via `studio-core`.

### Todoist integration
- Course → Todoist project, course todos → tasks (v1); optional chapter → section,
  lesson → task with asset subtasks (v1.1+, feature-flagged) — studio-core engine,
  local-first push + scheduled pull.

## Non-functional
- `/healthz`, `/metrics`, JSON stdout logs; Alembic from day one; pytest + compose
  integration tests; Swagger + committed `openapi.json`.

## Out of scope
- Standalone videos and playlists (sibling apps).
- Storing media files (paths only).
- Google Sheets integration (future; CSV export remains the bridge).
- Quiz/content authoring — this tracks production, it doesn't host content.
