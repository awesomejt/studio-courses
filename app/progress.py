"""Roll-up computations for course progress. No DB queries — pass in-memory objects."""


_LESSON_DONE_STATUS = "completed"
_ASSET_DONE_STATE = "done"
_ASSET_NA_STATE = "not_applicable"


def lesson_progress(lesson) -> dict:
    assets = lesson.assets
    applicable = [a for a in assets if a.state != _ASSET_NA_STATE]
    done = [a for a in applicable if a.state == _ASSET_DONE_STATE]
    total = len(applicable)
    return {
        "id": lesson.id,
        "title": lesson.title,
        "status": lesson.status,
        "assets_done": len(done),
        "assets_total": total,
        "complete": lesson.status == _LESSON_DONE_STATUS,
    }


def chapter_progress(chapter) -> dict:
    lesson_rows = [lesson_progress(lesson) for lesson in chapter.lessons]
    lessons_complete = sum(1 for lesson in lesson_rows if lesson["complete"])
    return {
        "id": chapter.id,
        "title": chapter.title,
        "position": chapter.position,
        "lessons_complete": lessons_complete,
        "lessons_total": len(lesson_rows),
        "lessons": lesson_rows,
    }


def course_progress(course) -> dict:
    chapter_rows = [chapter_progress(chapter) for chapter in course.chapters]
    all_lessons = [lesson for chapter in chapter_rows for lesson in chapter["lessons"]]
    lessons_complete = sum(1 for lesson in all_lessons if lesson["complete"])
    return {
        "course_id": course.id,
        "title": course.title,
        "status": course.status,
        "lessons_complete": lessons_complete,
        "lessons_total": len(all_lessons),
        "chapters": chapter_rows,
    }
