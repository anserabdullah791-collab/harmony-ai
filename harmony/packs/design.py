"""
Design pack — from a brief to something buildable, without the theatre.

Design work fails in two directions: a beautiful concept nobody can build, and a
competent layout that solves the wrong problem. This pack puts research and
constraint before concept, and accessibility before polish, because both are
cheap to do early and expensive to retrofit.

Written for brand, product and interface work together, since a small team rarely
gets to separate them.
"""

from __future__ import annotations

from . import Pack, Phase

PACK = Pack(
    name="design",
    description="Brand and product design: brief, research, concept, system, "
                "prototype, critique and handoff",
    triggers=["design", "brand", "logo", "identity", "ui", "ux", "interface",
              "layout", "poster", "packaging", "figma", "style guide", "visual"],
    phases=[
        Phase(
            name="Write the brief",
            weight=0.08,
            purpose="Agree on the problem in one page before drawing anything.",
            deliverables=[
                "The problem in one sentence, from the user's side",
                "Audience, context of use, and the moment of decision",
                "Constraints: budget, timeline, media, technical limits",
                "What success looks like, in something observable",
            ],
            checklist=[
                "The brief names a problem, not a deliverable",
                "There is a stated audience, not 'everyone'",
                "Every constraint is written, including the awkward ones",
                "You know who signs it off",
            ],
            risks=[
                "A brief that is really a solution ('make it blue and modern')",
                "No decision-maker named, so feedback arrives from six directions",
            ],
        ),
        Phase(
            name="Research",
            weight=0.14,
            purpose="Look at the real world before inventing.",
            deliverables=[
                "Five to eight references with a note on what each teaches",
                "A short competitor scan, focused on what they avoid",
                "Three user interviews or observation notes, if reachable",
                "A constraints board: sizes, formats, platforms, print limits",
            ],
            checklist=[
                "References include something outside your own field",
                "You have looked at the actual competitor, not a summary",
                "You know the smallest and largest place this will appear",
                "You have noted what the audience already expects, so you can "
                "choose to meet or break it deliberately",
            ],
            risks=[
                "Research that becomes a mood board with no argument",
                "Copying the category leader and inheriting their weaknesses",
            ],
        ),
        Phase(
            name="Concept",
            weight=0.18,
            purpose="Two or three genuinely different directions, not three shades "
                    "of one.",
            deliverables=[
                "Three concepts, each with a one-line idea and its trade-off",
                "One worked example per concept in the real context",
                "A recommendation with the reasoning stated",
            ],
            checklist=[
                "The concepts differ in idea, not in colour",
                "Each concept states what it gives up",
                "Each is shown in the place it will actually live",
                "There is a recommendation, not a menu",
            ],
            risks=[
                "Presenting three options to avoid taking a position",
                "Concepts that only work on a large screen at 100 per cent",
            ],
        ),
        Phase(
            name="Design the system",
            weight=0.20,
            purpose="Turn the chosen direction into rules, so the next ten things "
                    "do not need you.",
            deliverables=[
                "Type scale with sizes, weights, line heights and usage rules",
                "Colour with contrast ratios checked, including dark mode",
                "Spacing scale, grid and layout rules",
                "Component states: default, hover, focus, active, disabled, error",
                "Voice and tone notes for any words in the interface",
            ],
            checklist=[
                "Body text meets 4.5:1 contrast; large text meets 3:1",
                "Every interactive element has a visible focus state",
                "Nothing relies on colour alone to carry meaning",
                "The scale has fewer steps than you want",
                "Text is checked at 200 per cent zoom",
            ],
            risks=[
                "A system of one-offs with a style guide on top",
                "Accessibility retrofitted after the layout is locked",
            ],
        ),
        Phase(
            name="Prototype and test",
            weight=0.18,
            purpose="Find the wrong assumptions while they are still cheap.",
            deliverables=[
                "A clickable or printed prototype of the main path",
                "Five short tests with real people, scripted and recorded",
                "A findings list ranked by how often it broke and how badly",
            ],
            checklist=[
                "You tested the risky assumption first",
                "You watched without explaining, and wrote down where they paused",
                "Findings are quoted, not paraphrased into your own theory",
                "At least one finding changed the design",
            ],
            risks=[
                "Testing with colleagues, who already know how it works",
                "Asking whether they like it instead of watching whether it works",
            ],
        ),
        Phase(
            name="Critique and refine",
            weight=0.12,
            purpose="Structured criticism, from people with different eyes.",
            deliverables=[
                "A critique with three named questions, not open feedback",
                "A decision list: what changed and what was defended, with reasons",
            ],
            checklist=[
                "Feedback is tied to the brief, not to taste",
                "Someone argued for the user who is not in the room",
                "You defended at least one thing on principle",
            ],
            risks=[
                "Design by committee, where every note is accepted",
                "Critique that becomes a style argument with no evidence",
            ],
        ),
        Phase(
            name="Handoff",
            weight=0.10,
            purpose="Make it buildable by someone who was not in the room.",
            deliverables=[
                "Specified assets with correct formats and naming",
                "A component inventory with states and edge cases",
                "Empty, loading, error and long-content examples",
                "A written note on what may be changed and what may not",
            ],
            checklist=[
                "Every screen has its empty and error state designed",
                "The longest realistic string has been tried",
                "Assets are named so they sort correctly",
                "A developer built one screen without asking you anything",
            ],
            risks=[
                "Happy-path-only designs that break on real data",
                "Unnamed files that cost hours on the build side",
            ],
        ),
    ],
    questions=[
        "What is the problem, in the user's words, not the deliverable's?",
        "Where will this be seen, at what size, and on what device?",
        "What already exists that this must sit beside?",
        "Who signs it off, and how many rounds are agreed?",
        "Is there a brand already, and may it be broken?",
    ],
    standards=[
        "Brief before concept",
        "Three directions that differ in idea, not colour",
        "WCAG AA contrast as a floor, not a goal",
        "Empty, loading and error states designed, not discovered",
    ],
)
