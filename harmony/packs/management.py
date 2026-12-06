"""
Management pack — making work legible, so decisions stop living in someone's head.

Most management failure is not laziness. It is that nobody wrote down what
"done" means, who decides, or what happens when two people think they own the
same thing. This pack forces those three questions early.

Sequenced for a real organisation: clarify the outcome, make ownership explicit,
set a rhythm, then build the people and the reporting around it.
"""

from __future__ import annotations

from . import Pack, Phase

PACK = Pack(
    name="management",
    description="Planning and running teams: outcomes, ownership, cadence, "
                "hiring, performance and reporting",
    triggers=["manage", "management", "team", "project", "okr", "hire", "hiring",
              "delegate", "staff", "operation", "process", "workflow", "raci"],
    phases=[
        Phase(
            name="Clarify the outcome",
            weight=0.10,
            purpose="Turn the request into a result someone could recognise from "
                    "outside.",
            deliverables=[
                "One sentence: what is true at the end that is not true now",
                "A measurable definition of done",
                "The explicit non-goals",
            ],
            checklist=[
                "The outcome is observable by someone outside the team",
                "There is a number or a date, or both",
                "Non-goals are written, because scope creep is unspoken ambition",
            ],
            risks=[
                "Activity stated as an outcome ('build a dashboard')",
                "Two people holding different definitions of done",
            ],
        ),
        Phase(
            name="Name the owner",
            weight=0.10,
            purpose="One name per deliverable, and one decision-maker per "
                    "decision, written where people can see it.",
            deliverables=[
                "A responsibility table: deliverable, owner, consulted, informed",
                "A decision log with the decision, the decider and the date",
                "A named escalation path for disagreement",
            ],
            checklist=[
                "No deliverable has two owners",
                "Every recurring decision has exactly one decider",
                "The escalation path names a person, not a committee",
            ],
            risks=[
                "Shared ownership, which is nobody's ownership",
                "Decisions made in chat and never recorded, then relitigated",
            ],
        ),
        Phase(
            name="Break the work",
            weight=0.15,
            purpose="Cut the outcome into pieces small enough to finish in a week "
                    "and small enough to be wrong about cheaply.",
            deliverables=[
                "A work breakdown with a size estimate per item",
                "A dependency list, with the true blockers separated from the "
                "imagined ones",
                "A milestone list with dates",
            ],
            checklist=[
                "No item is longer than one week of one person's time",
                "Every dependency names the thing it waits on",
                "The critical path is identified and short",
            ],
            risks=[
                "Estimates made by the person who will not do the work",
                "Hidden dependencies discovered in the last third",
            ],
        ),
        Phase(
            name="Set the rhythm",
            weight=0.15,
            purpose="A small number of short, fixed meetings beats many ad hoc "
                    "ones.",
            deliverables=[
                "A weekly review: what moved, what is stuck, what changed",
                "A short daily written update instead of a stand-up where possible",
                "A monthly retrospective with one change carried forward",
            ],
            checklist=[
                "Every meeting has an owner, an agenda and a written output",
                "The weekly review looks at the plan, not just at activity",
                "Blocked items are escalated in the meeting, not after it",
            ],
            risks=[
                "Status meetings that read out what everyone already read",
                "Cadence that grows until it crowds out the work",
            ],
        ),
        Phase(
            name="Build the people",
            weight=0.20,
            purpose="Hire and develop deliberately, because the team is the "
                    "constraint on everything.",
            deliverables=[
                "A role definition with outcomes, not a task list",
                "A structured interview: same questions, scored, evidence recorded",
                "A 30-60-90 plan for every new person",
                "A development goal per person, reviewed quarterly",
            ],
            checklist=[
                "Interviews score evidence, not impressions",
                "New joiners have a named buddy and a first deliverable in week one",
                "Feedback is given close to the event, not saved for review season",
            ],
            risks=[
                "Hiring for a task list and getting someone who cannot grow",
                "No onboarding, so month one is wasted and month three is a rescue",
            ],
        ),
        Phase(
            name="Measure and report",
            weight=0.20,
            purpose="A small number of honest measures, reported the same way every "
                    "month.",
            deliverables=[
                "Three to five measures, each with an owner and a target",
                "A one-page monthly report: measures, misses, decisions needed",
                "A definition document for every measure",
            ],
            checklist=[
                "Each measure has a definition, so it cannot be redefined later",
                "Bad news appears in the report as prominently as good",
                "The report ends with what the reader must decide",
            ],
            risks=[
                "Measures that are easy to count rather than meaningful",
                "Reporting that hides a miss until it is unrecoverable",
            ],
        ),
        Phase(
            name="Close and learn",
            weight=0.10,
            purpose="Finish properly, and convert the experience into something the "
                    "next project inherits.",
            deliverables=[
                "A closing review against the original outcome",
                "A short written record of what to repeat and what to avoid",
                "Handover to whoever owns the result next",
            ],
            checklist=[
                "The outcome is checked against the definition of done",
                "Lessons name specific decisions, not general virtues",
                "Someone outside the team has accepted the result",
            ],
            risks=[
                "The team disperses before the handover is written",
            ],
        ),
    ],
    questions=[
        "What is the outcome, and who decides that it is done?",
        "How many people, and how many hours a week does each really have?",
        "What is the hard deadline, and what happens if it slips?",
        "Which decision is currently stuck, and who owns it?",
        "What has already been tried and failed?",
    ],
    standards=[
        "One owner per deliverable",
        "One decider per decision, recorded",
        "Work items no longer than a week",
        "Measures defined in writing before they are reported",
    ],
)
