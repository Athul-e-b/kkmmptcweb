"""Prepare YUGA registration tables and the official event catalog."""
import models
from database import SessionLocal

# Official YUGA'27 registration catalog. Fees are seeded only when an event
# still has unconfigured (NULL) amounts, so later admin edits are preserved.
OFFICIAL_EVENTS = (
    ("Robo Racing", 50, 250, 1),
    ("AI Comic Creation", 0, 0, 2),
    ("Puzzle Challenge", 100, 150, 3),
    ("Project Expo", 200, 250, 4),
    ("Type Racing", 50, 50, 5),
    ("Technical Quiz", 0, 0, 6),
    ("Debugging", 50, 50, 7),
    ("Paper Presentation", 0, 0, 8),
)
OFFICIAL_LABELS = {
    "robo racing": "ROBO RACING",
    "ai comic creation": "AI COMIC CREATION",
    "puzzle challenge": "PUZZLE CHALLENGE",
    "project expo": "PROJECT EXPO",
    "type racing": "TYPE RACING",
    "technical quiz": "TECHNICAL QUIZ",
    "debugging": "DEBUGGING",
    "paper presentation": "PAPER PRESENTATION",
}
OFFICIAL_FEES = {
    title.strip().lower(): (school, college, order)
    for title, school, college, order in OFFICIAL_EVENTS
}


def official_label(title: str) -> str:
    key = (title or "").strip().lower()
    return OFFICIAL_LABELS.get(key, (title or "").strip().upper())


def is_official_event(title: str) -> bool:
    return (title or "").strip().lower() in OFFICIAL_LABELS


def ensure_registration_setup() -> None:
    db = SessionLocal()
    try:
        settings = db.query(models.YugaSettings).order_by(models.YugaSettings.id).first()
        if settings:
            if settings.allow_multi_event is None:
                settings.allow_multi_event = 1
            if settings.registration_open is None:
                settings.registration_open = 1
            if settings.screenshot_required is None:
                settings.screenshot_required = 0
            if settings.spot_registration_visible is None:
                settings.spot_registration_visible = 1
            if not (settings.spot_registration_start or "").strip():
                settings.spot_registration_start = "09:00"
            if not (settings.spot_registration_end or "").strip():
                settings.spot_registration_end = "09:30"
        events = db.query(models.YugaEvent).all()
        for event in events:
            key = (event.title or "").strip().lower()
            official = OFFICIAL_FEES.get(key)
            if official:
                school, college, order = official
                fees_unset = event.school_fee is None or event.college_fee is None
                if event.school_fee is None:
                    event.school_fee = school
                if event.college_fee is None:
                    event.college_fee = college
                if fees_unset:
                    event.display_order = order
                    event.registration_open = 1
                    event.is_active = 1
                elif event.registration_open is None:
                    event.registration_open = 1
            elif event.registration_open is None:
                event.registration_open = 0
        if not db.query(models.YugaRegCounter).filter(models.YugaRegCounter.year == 2027).first():
            db.add(models.YugaRegCounter(year=2027, last_number=0))
        _ensure_coordinator(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_coordinator(db) -> None:
    """Coordinator login uses environment credentials and does not store a password hash."""
    return
