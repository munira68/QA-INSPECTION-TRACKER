"""The text of the Zamfara State EQAA Whole School Evaluation Instrument (Forms 01 to 05).

All indicators are kept here as data, so the wording can be corrected in one place and the
database is loaded from it by:  python manage.py load_instruments

Spelling and numbering errors in the paper forms are corrected (see CORRECTIONS at the bottom).
"""

# ---------------------------------------------------------------- Form 03: 7 Aspects, 75 indicators
FORM03_INDICATORS = {
    1: [  # Achievements and standards. Stem: "The extent to which learners:"
        "make progress using CA, internal and external examinations",
        "reach standards set for their classes",
        "read with understanding according to their development age",
        "write meaningful sentences",
        "express themselves orally in meaningful sentences",
        "are able to manipulate figures",
        "pass the Common Entrance or BECE",
    ],
    2: [  # Learners' personal values, skills and participation. Stem: "The extent to which learners:"
        "develop spiritual, moral, social and cultural abilities",
        "attend school",
        "enjoy their education",
        "participate in decision making on improving their school and in matters which affect them",
        "make positive contributions to school and community",
        "develop skills in: sports; crafts (bead making, pottery etc.); drawing; painting; agriculture; "
        "cultural group; literary and debating; quiz competition; others (specify)",
    ],
    3: [  # Teaching and learning. Stem: "The extent to which:"
        "Learners acquire new knowledge and skills in their work.",
        "Teachers continuously assess learners to check that sufficient progress is being made.",
        "Learners participate fully in class activities with the support of the teacher.",
        "Teacher makes use of appropriate instructional materials.",
        "Learners with special needs have appropriate provision to enhance learning.",
        "Teacher encourages learners to apply knowledge and skills.",
        "Learners develop the skills to work independently.",
        "Teacher facilitates learning.",
        "Teacher demonstrates mastery of subject matter.",
        "Learners are encouraged to develop new ideas.",
    ],
    4: [  # Curriculum and other activities
        "The school provides curriculum resources (curriculum, scheme of work, diary, modules) in all subjects "
        "to support teaching and learning",
        "The subjects offered at the school are in line with curriculum contents",
        "Availability of a functional library in the school",
        "There are relevant supporting textbooks and resources in the library",
        "Provision of support for learners in a variety of co-curricular activities",
        "Sports and recreational facilities are adequately available",
        "Sports coaches are available and skilled so as to provide high quality coaching",
        "High quality sport and cultural skill development is encouraged",
        "The school has a timetable or records of sporting and cultural activities that are held at the school",
        "Availability of a school farm or garden",
        "Learners' participation in practical agriculture",
    ],
    5: [  # Care, guidance and safety
        "Availability of potable water supply to promote learners' healthy living",
        "Provision of meals that are hygienically prepared, adequate and balanced for learners",
        "Provision of functional toilets and incinerators for quality sanitation in school",
        "Provision of school health facilities (sick bay or first-aid box)",
        "Extent of immunization coverage",
        "Sensitization on the awareness of HIV/AIDS and other communicable diseases",
        "Learning in a non-violent and safe environment",
        "Provision of school fence and security personnel",
        "Provision of functional and quality guidance and counselling services in the school",
        "Learners have opportunities to express themselves on matters which affect their attendance and learning",
        "Promotes safety skills where learners are taught how to stay safe",
        "Encourages family and community partnerships in school activities and support for learning",
        "The school operates inclusive education",
        "Learners with special needs are put into consideration",
        "The extent to which learners are free from bullying, cultism and sexual harassment",
    ],
    6: [  # Learning environment
        "Availability of a conducive, spacious, accessible, safe and secured learning environment",
        "Functional laboratory, library and workshop to enhance effective teaching and learning",
        "Provision of adequate, relevant and comfortable furniture for teachers and learners",
        "Availability of functional computer/ICT facilities",
        "The school is free of noise distraction and classroom walls are of good quality to avoid noise contamination",
        "Classroom condition is conducive and not overcrowded",
        "Availability of waste disposal",
        "Availability of functional toilets in the school",
        "Availability of power supply in the school",
        "Absence of graffiti on the walls",
    ],
    7: [  # Effectiveness of leadership and management
        "Personal and professional example is shown by management to staff and learners.",
        "A school self-evaluation takes place annually.",
        "A School Development Plan is developed every year and implemented.",
        "School collaborates with the community to obtain necessary assistance.",
        "Management relates with staff in a way they feel valued.",
        "Principal/Headteacher ensures fair job allocation to staff.",
        "HODs/Assistant Headteachers monitor teaching plans.",
        "School-based monitoring is carried out in the school.",
        "Responsibilities are delegated appropriately in the school.",
        "SBMC is involved in developing and adopting policies for the school.",
        "All staff members understand their roles and responsibilities in the school.",
        "School records are well documented and can be easily retrieved.",
        "Sanctions are used as appropriate.",
        "School leadership is facilitated as appropriate to the unique context and needs of the school community.",
        "Quality of teacher appraisal system.",
        "Availability of vision and mission statement.",
    ],
}

# The stem printed above the indicators of each Aspect
ASPECT_STEMS = {1: "The extent to which learners:", 2: "The extent to which learners:", 3: "The extent to which:"}

# ---------------------------------------------------------------- Form 01: Lesson Observation, 35 indicators
LESSON_INDICATORS = [
    ("Lesson Preparation", [
        "Establishment of entry behaviour",
        "There is evidence that the teacher plans for his/her subject on a daily (Primary) or weekly (JS) basis",
        "Content of the lesson is related to the syllabus",
        "Objectives of the lesson are clearly stated",
        "Assessment is included as part of all lesson plans",
        "Teacher identifies the teaching aids for the lesson",
        "Time allotted to lesson components",
        "Teacher clearly specifies what learners are expected to do",
    ]),
    ("Teaching and Learning", [
        "Teacher introduces lesson by making reference to previous knowledge and everyday experiences as they relate to the current lesson",
        "Teacher creates a conducive learning environment for effective learning",
        "Teacher demonstrates understanding of the subject matter",
        "Teacher applies suitable methodologies for the lesson",
        "Instructional materials are utilized",
        "Lesson is presented according to a lesson plan",
        "Teacher engages learners in relevant lesson activities",
        "Teacher relates what he/she teaches with real life situations",
        "Teacher uses relevant questioning techniques",
        "Teacher uses simple and clear language",
        "Teacher's voice is clear",
        "Teacher explains the topics clearly to the learners",
        "Teacher adjusts teaching to suit individual differences",
        "Teacher stimulates learners to learn independently",
        "Learners ask questions",
        "Teacher reinforces learners' responses",
        "Teacher asks questions to monitor learning progress",
    ]),
    ("Time Management", [
        "Management of time allotted for different components",
    ]),
    ("Class Management", [
        "Teacher's control of the class",
        "Classroom arrangement",
        "Teacher maintains class discipline",
    ]),
    ("Evaluation", [
        "Teacher achieves stated objectives",
        "Quality of written class work",
        "Teacher marks class work",
        "Teacher gives assignment/homework",
        "Teacher gives feedback",
    ]),
    ("Conclusion", [
        "The teacher summarizes his/her topic at the end of the lesson",
    ]),
]

# ---------------------------------------------------------------- Form 02: School Records, 21 + 13 items
STATUTORY_RECORDS = [
    "Log book", "Admission/Withdrawal register", "Class daily attendance register",
    "Continuous assessment register", "Staff movement book", "Annual leave roster", "Punishment book",
    "Visitors' book", "Staff attendance book", "School diary", "Assignment book for teachers", "Query book",
    "School history book", "Pupil personal file", "Sport and game record file", "School club/society record",
    "Transfer certificate", "School leaving certificate record", "Staff disciplinary book", "Pupils' health book",
    "National Policy on Education",
]
NON_STATUTORY_RECORDS = [
    "School timetable", "Staff minute book", "SBMC minute book", "PTA minute book", "Duty report book",
    "Time book", "Inventory and stock book", "School cash book or ledger",
    "Record of school plant (building and physical development)", "Supervision/evaluation report file",
    "Examination question record file", "Pupil cumulative record/card",
    "Staff Annual Performance Evaluation Report (APER) form",
]

# ---------------------------------------------------------------- Form 04 / 05: enrolment layout
ENROLMENT_LEVELS = [
    ("secondary", "JSS and SS", ["JSS 1", "JSS 2", "JSS 3", "SS 1", "SS 2", "SS 3"]),
]
STAFF_CATEGORIES = ["Permanent teaching staff", "Caregivers/nurses", "PTA/community teachers", "Non-teaching staff"]

# ---------------------------------------------------------------- corrections made to the paper forms
CORRECTIONS = [
    "Form 01 indicator 10: 'crates' corrected to 'creates'.",
    "Form 01 indicator 16: 'real life situation' made plural ('situations').",
    "Form 02: 'AVAILABILE' corrected to 'Available'; 'ROASTER' to 'roster'; 'PUNISHMNT' to 'Punishment'; "
    "'DAIRY' to 'diary'; 'MINUT' to 'minute'; 'CUMMULATIVE' to 'cumulative'; 'PNONE' to 'Phone'.",
    "Form 02: 'ADM./WITHDRAWAL REG.' written in full as 'Admission/Withdrawal register'.",
    "Form 03, Aspect 3, last indicator: 'ideals' corrected to 'ideas'.",
    "Form 03, Aspect 7: the numbering 'xiv' appeared twice; the 16 indicators are numbered i to xvi.",
    "Form 03, Aspect 6: 'devoid of' replaced by 'free of'; 'Ix' corrected to 'ix'.",
    "Form 03: Roman numerals made consistent (lower case) in every Aspect.",
    "Form 03, Aspect 2 indicator vi is kept as one indicator with its nine listed skills (a to i).",
    "Form 05: the numbering skips 'Action 4'; the system lists actions against each recommendation instead.",
    "Forms 04 and 05: the Nursery and Primary class rows are left out because this system is for secondary schools only (JSS 1 to SS 3).",
]


def roman(n):
    """1 -> i, 2 -> ii, ... for numbering indicators."""
    numerals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
                (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out = ""
    for value, sym in numerals:
        while n >= value:
            out += sym
            n -= value
    return out
