"""Insert YUGA'27 starter content once. Later admin edits are left alone."""
import json
from datetime import datetime

from database import SessionLocal
import models

IMG = "/images/yuga"

DEFAULT_SECTIONS = {
    "hero": {"visible": 1, "order": 1, "label": "Hero"},
    "about": {"visible": 1, "order": 2, "label": "About"},
    "events": {"visible": 1, "order": 3, "label": "Technical Events"},
    "schedule": {"visible": 1, "order": 4, "label": "Event Timeline"},
    "inauguration": {"visible": 1, "order": 5, "label": "Inauguration"},
    "departments": {"visible": 1, "order": 6, "label": "Academic Programmes"},
    "campus": {"visible": 1, "order": 7, "label": "Campus"},
    "sponsors": {"visible": 1, "order": 8, "label": "Sponsors"},
    "coordinators": {"visible": 1, "order": 9, "label": "Coordinators"},
    "invitation": {"visible": 1, "order": 10, "label": "Invitation"},
    "register": {"visible": 1, "order": 11, "label": "Registration"},
    "contact": {"visible": 1, "order": 12, "label": "Contact"},
}

INVITATION = (
    "The Principal, staff and students of K. Karunakaran Memorial Model Polytechnic College, "
    "Kallettumkara, cordially invite you to YUGA'27 – Where Skill Meets Technology, the annual "
    "technical fest of the college.\n\n"
    "YUGA'27 will be held on 8 January 2027 from 9:00 AM to 5:00 PM at K. Karunakaran Memorial "
    "Model Polytechnic College, Kallettumkara. The day brings together technical competitions, "
    "a project exhibition, and an inauguration ceremony that celebrates skill, creativity and technology.\n\n"
    "We look forward to welcoming students, faculty, invited guests and well-wishers to this "
    "celebration of innovation."
)


def seed_yuga_if_missing():
    db = SessionLocal()
    try:
        if db.query(models.YugaSettings).first():
            return
        now = datetime.utcnow()
        db.add(models.YugaSettings(
            fest_title="YUGA'27",
            tagline="WHERE SKILL MEETS TECHNOLOGY",
            description=(
                "YUGA'27 – Where Skill Meets Technology is the annual technical fest organized by "
                "K. Karunakaran Memorial Model Polytechnic College (KKMMPTC), Kallettumkara."
            ),
            event_date="2027-01-08",
            start_time="09:00",
            end_time="17:00",
            venue="K. Karunakaran Memorial Model Polytechnic College, Kallettumkara",
            college_name="K. Karunakaran Memorial Model Polytechnic College, Kallettumkara",
            contact_email="mptmala.ihrd@gmail.com",
            page_title="YUGA'27 | Where Skill Meets Technology | KKMMPTC",
            meta_description=(
                "Experience YUGA'27, the annual technical fest of K. Karunakaran Memorial Model "
                "Polytechnic College, Kallettumkara, celebrating creativity, innovation and technology."
            ),
            canonical_url="https://kkmmptc.com/yuga.html",
            og_image_url=f"{IMG}/hero.jpg",
            logo_url=f"{IMG}/logo.jpg",
            hero_title="YUGA'27",
            hero_subtitle="WHERE SKILL MEETS TECHNOLOGY",
            hero_support=(
                "Embark on a journey of creativity, technology, and fun with YUGA'27. Experience an "
                "electrifying day filled with groundbreaking innovations and unforgettable memories."
            ),
            hero_bg_url=f"{IMG}/hero.jpg",
            hero_main_url=f"{IMG}/tech-circuit.jpg",
            countdown_visible=1,
            explore_label="Explore Events",
            explore_url="#events",
            schedule_label="View Schedule",
            schedule_url="#schedule",
            register_label="Register",
            register_url="",
            home_label="College Website",
            about_heading="WHAT'S IN YUGA'27?",
            about_text=(
                "YUGA'27 – Where Skill Meets Technology is the annual technical fest organized by "
                "K. Karunakaran Memorial Model Polytechnic College (KKMMPTC), Kallettumkara.\n\n"
                "The event celebrates innovation and technical excellence through exciting events such as "
                "Robo Racing, Project Expo, AI Comic Creation and Technical Quizzes."
            ),
            about_extra="Students, faculty and invited guests share a full day of competition, exhibition and ceremony on the college campus.",
            about_image_url=f"{IMG}/about.jpg",
            invitation_heading="Official Invitation",
            invitation_text=INVITATION,
            invitation_visible=1,
            principal_name="Smt. Deepthi S",
            principal_designation="Principal, KKMMPTC",
            address="K. Karunakaran Memorial Model Polytechnic College, Kallettumkara, Thrissur, Kerala.",
            maps_url="https://maps.google.com/?q=K+Karunakaran+Memorial+Model+Polytechnic+College+Kallettumkara",
            maps_embed="",
            website_url="https://kkmmptc.com",
            youtube_url="https://www.youtube.com/@kkmmptconline7935",
            section_config=json.dumps(DEFAULT_SECTIONS),
            accent_purple="#6548DC",
            accent_cyan="#00D9FF",
            bg_color="#080B1A",
            appearance_bg_url=f"{IMG}/hero.jpg",
            footer_text="YUGA'27 – Where Skill Meets Technology",
            copyright_text="© 2027 KKMMPTC Kallettumkara. All rights reserved.",
            is_published=1,
            spot_registration_visible=1,
            spot_registration_start="09:00",
            spot_registration_end="09:30",
            updated_at=now,
        ))

        highlights = [
            ("Robo Racing", "Speed, control and engineering on the racing track.", "fa-robot"),
            ("Project Expo", "Student prototypes and working models on display.", "fa-microchip"),
            ("AI Comic Creation", "Storytelling shaped with artificial intelligence tools.", "fa-palette"),
            ("Technical Quizzes", "Quick thinking across core engineering topics.", "fa-bolt"),
        ]
        for index, (title, description, icon) in enumerate(highlights, start=1):
            db.add(models.YugaHighlight(
                title=title, description=description, icon=icon,
                display_order=index, is_published=1, created_at=now,
            ))

        events = [
            ("Robo Racing", "Robotics", "Race a robot through a timed technical course.",
             "Teams design or prepare a robot to complete the racing track with speed and control.",
             "10:00", "11:00", "L1", "Team event", "Follow the track rules announced on the day. Robots must stay within the marked course.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-robo.jpg", 50, 250),
            ("AI Comic Creation", "Creative Tech", "Create a comic using artificial intelligence tools.",
             "Participants develop an original comic concept with the support of AI tools, then present the work.",
             "14:00", "15:00", "", "Individual or team", "Work must be original. Follow the theme announced by the organisers.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-comic.jpg", 0, 0),
            ("Puzzle Challenge", "Aptitude", "Solve technical and logical puzzles against the clock.",
             "A timed challenge of logic, observation and technical reasoning.",
             "15:00", "16:00", "Classroom", "Individual or team", "Follow the puzzle booklet instructions. No unfair means.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-puzzle.jpg", 100, 150),
            ("Project Expo", "Exhibition", "Present working models and engineering prototypes.",
             "Project Expo runs through the fest day and showcases student innovation across departments.",
             "09:00", "17:00", "", "Individual or team", "Exhibits should be original student work and safe to display.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-expo.jpg", 200, 250),
            ("Type Racing", "Computing", "A speed and accuracy typing contest.",
             "Participants type a given passage as quickly and accurately as possible.",
             "11:00", "12:00", "Modrobs Lab", "Individual", "Use the system provided. External devices are not allowed.",
             "Students of recognised institutions", "Individual", f"{IMG}/event-type.jpg", 50, 50),
            ("Technical Quiz", "Quiz", "A fast-paced quiz on science and engineering.",
             "Teams answer technical questions covering diploma-level science, computing and engineering.",
             "13:00", "14:00", "Auditorium", "Team event", "No electronic aids unless the quiz master allows them.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-quiz.jpg", 0, 0),
            ("Debugging", "Programming", "Find and fix errors in given programs.",
             "Participants locate and correct faults in code within the allotted time.",
             "14:00", "15:00", "CC Lab", "Individual", "Use only the systems and languages permitted by the organisers.",
             "Students of recognised institutions", "Individual", f"{IMG}/event-debug.jpg", 50, 50),
            ("Paper Presentation", "Presentation", "Present a technical paper before a jury.",
             "Participants present a technical topic clearly, then respond to questions from the jury.",
             "13:00", "14:00", "ADSL Lab", "Individual or team", "Presentations must stay within the allotted time.",
             "Students of recognised institutions", "As announced by the organisers", f"{IMG}/event-paper.jpg", 0, 0),
        ]
        for index, row in enumerate(events, start=1):
            title, category, short, details, start, end, venue, participation, rules, eligibility, team, image, school_fee, college_fee = row
            db.add(models.YugaEvent(
                title=title, short_description=short, details=details, category=category,
                event_date="2027-01-08", start_time=start, end_time=end, venue=venue or None,
                participation=participation, rules=rules, eligibility=eligibility, team_size=team,
                image_url=image, display_order=index, is_active=1, is_published=1, created_at=now,
                school_fee=school_fee, college_fee=college_fee, registration_open=1,
            ))

        schedule = [
            ("Project Expo", "09:00", "17:00", "", "Exhibition open through the fest day."),
            ("Robo Racing", "10:00", "11:00", "L1", ""),
            ("Type Racing", "11:00", "12:00", "Modrobs Lab", ""),
            ("Technical Quiz", "13:00", "14:00", "Auditorium", ""),
            ("Paper Presentation", "13:00", "14:00", "ADSL Lab", ""),
            ("Debugging", "14:00", "15:00", "CC Lab", ""),
            ("AI Comic Presentation", "14:00", "15:00", "", ""),
            ("Puzzle Challenge", "15:00", "16:00", "Classroom", ""),
            ("Closing / Prize Distribution", "17:00", "", "", ""),
        ]
        for index, (title, start, end, venue, description) in enumerate(schedule, start=1):
            db.add(models.YugaSchedule(
                title=title, start_time=start, end_time=end or None, venue=venue or None,
                description=description or None, display_order=index, is_published=1, created_at=now,
            ))

        programme = [
            ("Prayer", "", "College Prayer Group", 0),
            ("Welcome Speech", "Prof. Dr. M. V. Rajesh", "Director, IHRD", 0),
            ("Presidential Address", "Adv. Thomas Unniyadan", "MLA, Irinjalakuda", 0),
            ("Inauguration", "Sri O. J. Janeesh", "Hon. Minister for Sports & Youth Affairs", 0),
            ("Felicitations", "", "Invited dignitaries", 0),
            ("Vote of Thanks", "Smt. Deepthi S", "Principal, KKMMPTC", 0),
        ]
        for index, (title, speaker, designation, felicitation) in enumerate(programme, start=1):
            db.add(models.YugaProgramme(
                title=title, speaker_name=speaker or None, designation=designation,
                is_felicitation=felicitation, display_order=index, is_published=1, created_at=now,
            ))

        departments = [
            ("Bio-Medical Engineering", "BM", "Healthcare technology, medical devices and diagnostic systems.", f"{IMG}/dept-bm.jpg", "departments.html"),
            ("Computer Science and Technology", "CG", "Software, computing systems and digital problem solving.", f"{IMG}/dept-ct.jpg", "departments.html"),
            ("Computer Engineering", "CT", "Hardware, networks and computer systems engineering.", f"{IMG}/dept-cg.jpg", "departments.html"),
            ("Electrical & Electronics Engineering", "EEE", "Power systems, machines and electrical applications.", f"{IMG}/dept-eee.jpg", "departments.html"),
            ("Electronics Engineering", "EL", "Circuits, communication and electronic systems.", f"{IMG}/dept-el.jpg", "departments.html"),
            ("Robotic Process Automation", "RPA", "Automation, intelligent workflows and applied robotics.", f"{IMG}/dept-rpa.jpg", "departments.html"),
        ]
        for index, (name, short, description, image, url) in enumerate(departments, start=1):
            db.add(models.YugaDepartment(
                name=name, short_name=short, description=description.strip(),
                image_url=image, page_url=url, display_order=index, is_published=1, created_at=now,
            ))

        sponsors = [
            "Luminar Technolab",
            "Elmaectics Enterprises",
            "Pilotsmith (India) Pvt. Ltd.",
            "Panthallukaran Fuel",
            "Nexus Fitness Hub",
            "Carnet Books",
        ]
        for index, name in enumerate(sponsors, start=1):
            db.add(models.YugaSponsor(name=name, display_order=index, is_published=1, created_at=now))

        coordinators = [
            ("Ulsah R", "Staff Coordinator", "staff", "9447573143"),
            ("Dwitheesh Kumar P B", "Staff Coordinator", "staff", "9744392786"),
            ("Sabu P A", "Staff Coordinator", "staff", "9633337329"),
            ("Vismay V Shaji", "Student Coordinator", "student", "9745601360"),
            ("Anna Rose", "Student Coordinator", "student", "8547159049"),
        ]
        for index, (name, role, category, phone) in enumerate(coordinators, start=1):
            db.add(models.YugaCoordinator(
                name=name, role=role, category=category, phone=phone,
                display_order=index, is_published=1, created_at=now,
            ))

        gallery = [
            ("College campus", "KKMMPTC academic building, Kallettumkara", "campus", f"{IMG}/campus-building.jpg", "KKMMPTC campus building at Kallettumkara"),
            ("Student activities", "Students taking part in academic and campus programmes", "students", f"{IMG}/campus-activities.jpg", "Students participating in college academic activities"),
            ("Electronics laboratory", "Circuit and electronics practice", "labs", f"{IMG}/tech-lab.jpg", "Electronics and engineering laboratory work"),
            ("Computing practice", "Programming and computer laboratory work", "labs", f"{IMG}/about.jpg", "Computer laboratory practice"),
        ]
        for index, (title, description, category, image, alt) in enumerate(gallery, start=1):
            db.add(models.YugaGallery(
                title=title, description=description, category=category, image_url=image,
                alt_text=alt, display_order=index, is_published=1, created_at=now,
            ))

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
