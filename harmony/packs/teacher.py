"""
Teacher pack — planning teaching work that survives contact with a classroom.

Built around the order real school planning happens in: what are they actually
meant to know, how will I know they know it, what happens in each lesson, and
what do I do when a third of the room has not got it.

The single most common failure in school planning is writing lessons before
writing the assessment. When the assessment comes last it tests whatever the
lessons happened to cover, which is not the same as what the curriculum asked
for. This pack puts assessment before activity, on purpose.
"""

from __future__ import annotations

from . import Pack, Phase

PACK = Pack(
    name="teacher",
    description="Curriculum, lesson planning, assessment, classroom management "
                "and school-level planning",
    triggers=["teach", "school", "lesson", "curriculum", "class", "student",
              "syllabus", "exam", "teacher", "pupil", "grade", "classroom"],
    phases=[
        Phase(
            name="Frame the outcome",
            weight=0.08,
            purpose="Decide what a student must be able to do at the end, in "
                    "language you could test.",
            deliverables=[
                "A one-page outcome statement: what they can do, not what they covered",
                "The prerequisite list, and a check for each one",
                "Named constraints: class size, periods per week, lab or equipment limits",
            ],
            checklist=[
                "Every outcome starts with a verb you can observe",
                "You have separated 'know' outcomes from 'do' outcomes",
                "You know which outcomes the board exam actually rewards",
                "You have written down what you will deliberately not teach",
            ],
            risks=[
                "Outcomes phrased as topics ('fractions') cannot be assessed or finished",
                "Copying a syllabus without checking the exam scheme wastes weeks",
            ],
        ),
        Phase(
            name="Design the assessment first",
            weight=0.12,
            purpose="Write the questions before the lessons, so the lessons have a "
                    "target and marking is not a surprise.",
            deliverables=[
                "A short diagnostic to run in week one",
                "Two formative checks per unit, ten minutes each",
                "One summative paper built to the real exam's mark distribution",
                "A marking scheme written at the same time as the paper",
            ],
            checklist=[
                "The diagnostic separates 'never learned' from 'forgot'",
                "Every summative question maps to a named outcome",
                "You have written the model answers, not just the marks",
                "The paper's timing has been tried by you, not estimated",
            ],
            risks=[
                "A paper written after the lessons tests what was easy to teach",
                "Unmoderated mark schemes drift between sections and classes",
            ],
        ),
        Phase(
            name="Build the sequence",
            weight=0.15,
            purpose="Order the units so each one only needs what came before.",
            deliverables=[
                "A unit map with weeks, outcomes and assessment points",
                "A prerequisite graph, so gaps are visible before week six",
                "A buffer week per term, unallocated, for reality",
            ],
            checklist=[
                "No unit depends on a skill taught later",
                "Every unit has at least one retrieval practice slot",
                "The buffer week exists and is genuinely empty",
                "Revision is scheduled, not assumed",
            ],
            risks=[
                "A front-loaded syllabus leaves no time to reteach the weak topic",
                "Holidays and exam weeks not removed from the calendar",
            ],
        ),
        Phase(
            name="Plan the lessons",
            weight=0.25,
            purpose="Write lessons in a repeatable shape, so a tired Thursday is "
                    "still a good lesson.",
            deliverables=[
                "A lesson template: retrieval, new material, guided practice, "
                "independent practice, check",
                "Worked examples for every new procedure",
                "A bank of questions graded easy to hard, with the misconceptions "
                "each one catches",
                "A one-page plan per lesson, not per period",
            ],
            checklist=[
                "Every lesson opens with recall of something older",
                "New material is explained in small steps with a check after each",
                "There is a written worked example, not only a spoken one",
                "The hardest question has been attempted by you first",
            ],
            risks=[
                "Too much new material per lesson; the check at the end hides it",
                "Activities that fill time without producing evidence of learning",
            ],
        ),
        Phase(
            name="Manage the room",
            weight=0.12,
            purpose="Decide routines and responses before you need them, because "
                    "behaviour is easier to set than to repair.",
            deliverables=[
                "Entry and exit routines, written and practised",
                "A three-step response to low-level disruption",
                "Seating and grouping rules, with the reason stated",
                "A named escalation path for serious incidents",
            ],
            checklist=[
                "Routines were taught like content, not announced once",
                "Consequences are predictable and small before they are large",
                "Praise names the behaviour, not the child",
                "You know which students need a quiet word before the lesson",
            ],
            risks=[
                "Shouting as a first response; it works once and costs the term",
                "Public confrontation with an audience, which escalates",
            ],
        ),
        Phase(
            name="Differentiate without doubling the work",
            weight=0.12,
            purpose="Support the students who are behind without writing two "
                    "lessons every night.",
            deliverables=[
                "One core task plus scaffolded and extended versions",
                "A pre-teach list for the five students furthest behind",
                "A vocabulary sheet for every unit",
            ],
            checklist=[
                "Scaffolds are removed as competence grows, not kept forever",
                "Extension is deeper on the same idea, not a new topic",
                "Reading load has been checked for the weakest reader",
            ],
            risks=[
                "Differentiation that becomes three parallel syllabuses",
                "Support that removes the thinking rather than the barrier",
            ],
        ),
        Phase(
            name="Run and adjust",
            weight=0.10,
            purpose="Teach, mark, and change the plan on evidence rather than "
                    "feeling.",
            deliverables=[
                "A weekly mark book view: which question was missed by whom",
                "A reteach decision per unit, with the evidence for it",
                "One change per unit written down for next year",
            ],
            checklist=[
                "Marking produces a next action, not just a mark",
                "The most-missed question is retaught within a week",
                "Student work is sampled weekly, not only at report time",
            ],
            risks=[
                "Marking everything and acting on nothing",
                "Teaching to the middle and losing both ends",
            ],
        ),
        Phase(
            name="Close the loop",
            weight=0.06,
            purpose="Prove the plan worked and leave something behind for the next "
                    "person.",
            deliverables=[
                "A results comparison against the diagnostic",
                "A one-page handover: what worked, what did not, what to change",
                "A revised unit map for next year",
            ],
            checklist=[
                "Every outcome has evidence attached",
                "The handover names specific lessons, not general advice",
                "Parents and students know what happens next",
            ],
            risks=[
                "A post-mortem nobody writes down, so the year repeats",
            ],
        ),
    ],
    questions=[
        "Which class, subject and grade, and how many periods a week?",
        "How many weeks until the board or term exam?",
        "What does the exam scheme reward, and is it the same as the syllabus?",
        "What is the class size and what equipment do you actually have?",
        "How many students are working below the prerequisite level?",
    ],
    standards=[
        "Assessment before activity, always",
        "Retrieval practice at the start of every lesson",
        "Worked examples before independent practice",
        "One buffer week per term, genuinely unallocated",
    ],
)
