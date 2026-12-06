"""
Construction pack — from a site to a handover, in the order it actually happens.

Construction punishes optimism more than any other field here, because the
mistakes are poured in concrete. The sequence below front-loads the things that
are impossible or expensive to change later: approvals, ground conditions,
structure and services routes.

This pack produces a plan and a checklist. It is not a substitute for a licensed
engineer or the local building authority, and it says so, because a plan that
implies otherwise is dangerous.
"""

from __future__ import annotations

from . import Pack, Phase

PACK = Pack(
    name="construction",
    description="Building work: survey, feasibility, approvals, structure, "
                "quantities, procurement, sequencing, safety and handover",
    triggers=["construct", "construction", "build a house", "building", "site",
              "contractor", "boq", "estimate", "concrete", "structure", "plot",
              "civil", "architecture", "renovation", "plumbing"],
    phases=[
        Phase(
            name="Site and survey",
            weight=0.08,
            purpose="Find out what is actually there, before designing for what "
                    "you assume is there.",
            deliverables=[
                "Plot dimensions and boundaries, measured not assumed",
                "Levels and slope across the site",
                "Soil type and, where required, a bearing capacity test",
                "Access routes, and where a truck can actually stand",
                "Existing services: water, sewer, electric, and their depths",
            ],
            checklist=[
                "Boundaries agreed with neighbours, in writing",
                "Ground level measured at several points, not one",
                "Water table depth known if there is any basement or deep footing",
                "Utility lines located before any excavation",
            ],
            risks=[
                "Building to the drawing instead of to the ground",
                "A neighbour dispute over a boundary discovered mid-excavation",
            ],
        ),
        Phase(
            name="Feasibility and budget",
            weight=0.12,
            purpose="Decide whether it can be built for the money before spending "
                    "design fees.",
            deliverables=[
                "Covered area and a first cost range per square foot or metre",
                "A contingency of 10 to 15 per cent, stated separately",
                "A cash flow plan by month, not just a total",
            ],
            checklist=[
                "Cost range includes finishes, not just structure",
                "Approvals and connection fees are in the budget",
                "Contingency is ring-fenced and not treated as spare money",
                "The cash flow shows the months where spending peaks",
            ],
            risks=[
                "Budgeting on structure alone, then discovering finishes cost as much",
                "Starting with 5 per cent contingency and no room to move",
            ],
        ),
        Phase(
            name="Approvals",
            weight=0.12,
            purpose="Get permission before building, because retroactive approval is "
                    "expensive or impossible.",
            deliverables=[
                "Submission drawings to the local authority",
                "NOC and utility connection applications",
                "A written approvals tracker with dates and owners",
            ],
            checklist=[
                "Setbacks and height limits checked against the actual byelaws",
                "Structural drawings signed by a licensed engineer",
                "Approval timelines built into the programme, not assumed instant",
                "Any heritage, environmental or drainage requirement identified",
            ],
            risks=[
                "Starting work before approval, which can mean demolition",
                "Assuming a verbal assurance from an official is approval",
            ],
        ),
        Phase(
            name="Design and structure",
            weight=0.16,
            purpose="Fix the things that cannot move later: structure, services "
                    "routes and wet areas.",
            deliverables=[
                "Architectural drawings with dimensions that close",
                "Structural design with member sizes and reinforcement details",
                "Service routes coordinated: electrical, plumbing, drainage, HVAC",
                "A door and window schedule",
            ],
            checklist=[
                "Drawing dimensions add up floor by floor",
                "Structural openings agreed before walls are built",
                "Service shafts and risers shown, not improvised on site",
                "Wet areas stacked where possible to simplify drainage",
                "Every drawing carries a revision number and date",
            ],
            risks=[
                "Services chased into structural members after casting",
                "Design changes after foundation work, which cascade everywhere",
            ],
        ),
        Phase(
            name="Quantities and procurement",
            weight=0.14,
            purpose="Know what you need and what it costs before the site starts "
                    "asking.",
            deliverables=[
                "A bill of quantities by trade: earthwork, concrete, steel, "
                "masonry, finishes, services",
                "Three quotes per major package, compared like for like",
                "A procurement schedule matched to the construction sequence",
            ],
            checklist=[
                "Quantities are measured from drawings, not guessed per square foot",
                "Quotes specify brand, grade and quantity, not just a price",
                "Long-lead items identified and ordered early",
                "Wastage allowance stated for tiles, steel and blocks",
            ],
            risks=[
                "Comparing quotes with different specifications",
                "Ordering finishes before the walls are measured as built",
            ],
        ),
        Phase(
            name="Sequence the work",
            weight=0.14,
            purpose="Order the trades so nobody builds over someone else's work.",
            deliverables=[
                "A programme with trade sequence and durations",
                "Hold points: inspections that must pass before the next trade starts",
                "A materials storage and security plan",
            ],
            checklist=[
                "Underground services complete and inspected before slab",
                "Concrete curing time is in the programme, not compressed away",
                "Waterproofing tested before tiling, with a flood test recorded",
                "Electrical and plumbing pressure-tested before closing walls",
                "Every hold point has a named inspector",
            ],
            risks=[
                "Compressing curing time to save a week and losing strength permanently",
                "Tiling over untested waterproofing, which surfaces months later",
            ],
        ),
        Phase(
            name="Safety and quality",
            weight=0.14,
            purpose="Keep people alive and keep the work verifiable.",
            deliverables=[
                "A site safety plan: access, edges, scaffolding, electrical, PPE",
                "A daily inspection note",
                "Test records: concrete cubes, steel certificates, pressure tests",
                "A snag list that is maintained, not written at the end",
            ],
            checklist=[
                "Scaffolding tied to the structure, not resting against it",
                "Excavations shored or battered back, with edge protection",
                "Concrete cube tests taken per pour and results kept",
                "Temporary electrical supply has earth leakage protection",
                "Workers have water, shade and a toilet on site",
            ],
            risks=[
                "Falls from height, which are the leading cause of site death",
                "Untested concrete accepted because the pour looked fine",
            ],
        ),
        Phase(
            name="Handover",
            weight=0.10,
            purpose="Finish, prove it works, and hand over something the owner can "
                    "maintain.",
            deliverables=[
                "Snag list closed and signed off",
                "As-built drawings reflecting what was actually built",
                "Test certificates and equipment warranties",
                "A maintenance note: what to check, and when",
                "Final accounts reconciled against the contract",
            ],
            checklist=[
                "Every system demonstrated working, not just installed",
                "Water, drainage and electrical tested under real load",
                "Keys, access codes and manuals handed over in writing",
                "Retention and defect liability period understood by both sides",
            ],
            risks=[
                "Handover without as-built drawings, which makes every future "
                "repair a guess",
                "Unpaid retention becoming a dispute after everyone has left",
            ],
        ),
    ],
    questions=[
        "Where is the plot, what is its size, and what is on it now?",
        "What is the built-up area you are aiming for, and how many floors?",
        "What is the total budget, including finishes and approvals?",
        "Do you have approved drawings, or does design still need to happen?",
        "Who is the engineer of record, and has the soil been tested?",
    ],
    standards=[
        "Survey before design",
        "Approvals before excavation",
        "Structure and service routes fixed before finishes",
        "Hold-point inspections between trades",
        "As-built drawings at handover",
    ],
)
