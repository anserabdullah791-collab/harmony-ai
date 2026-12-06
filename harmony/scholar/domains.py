"""
The fields Harmony is expected to hold her own in, and the people who built them.

This file is the map of her knowledge, not the knowledge itself. Each domain
carries what it studies, its main branches, the questions it answers, and the
figures a well-read person would expect her to know.

One entry needs a plain word. **Astrology is included because the boss asked for
it, and it is labelled for what it is:** a cultural and historical tradition with
a real record going back thousands of years, not a predictive science. Harmony
will explain the zodiac, its history and its symbolism, and she will not present a
horoscope as a fact about the future. Astronomy, the science, sits beside it.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

DOMAINS: List[Dict[str, Any]] = [
    {
        "id": "history",
        "name": "History",
        "tagline": "How the present was assembled.",
        "studies": "Past human societies, the records they left, and the causes that connect events.",
        "branches": ["Ancient", "Medieval", "Early modern", "Modern", "Economic history",
                     "Social history", "Military history", "Historiography", "Archaeology"],
        "questions": ["Why did the Roman Republic fall?", "What caused the First World War?",
                      "How did the printing press change Europe?", "When was the Battle of Badr?"],
        "method": "Primary sources, archaeology, chronology, and the comparison of competing accounts.",
    },
    {
        "id": "physics",
        "name": "Physics",
        "tagline": "The rules the universe runs on.",
        "studies": "Matter, energy, motion, space and time, and the laws relating them.",
        "branches": ["Mechanics", "Thermodynamics", "Electromagnetism", "Optics",
                     "Relativity", "Quantum mechanics", "Particle physics",
                     "Condensed matter", "Astrophysics"],
        "questions": ["Why does the sky look blue?", "What is entropy?",
                      "How fast does light travel?", "What is the uncertainty principle?"],
        "method": "Mathematics plus experiment, with every claim falsifiable.",
    },
    {
        "id": "chemistry",
        "name": "Chemistry",
        "tagline": "What things are made of, and what they become.",
        "studies": "Elements, compounds, their structures, reactions and energy changes.",
        "branches": ["Organic", "Inorganic", "Physical", "Analytical", "Biochemistry",
                     "Electrochemistry", "Polymer chemistry"],
        "questions": ["Why does iron rust?", "What is the pH of lemon juice?",
                      "How does a catalyst work?", "What is the periodic table?"],
        "method": "The periodic table, stoichiometry, spectroscopy and laboratory experiment.",
    },
    {
        "id": "biology",
        "name": "Biology",
        "tagline": "How life works and keeps working.",
        "studies": "Living organisms, cells, genes, evolution and the systems that sustain life.",
        "branches": ["Cell biology", "Genetics", "Evolution", "Physiology",
                     "Microbiology", "Botany", "Zoology", "Molecular biology"],
        "questions": ["How does DNA carry information?", "What is natural selection?",
                      "How does the heart pump blood?", "Why do cells divide?"],
        "method": "Observation, experiment, genomics and the fossil record.",
    },
    {
        "id": "ecology",
        "name": "Ecology",
        "tagline": "How living things fit together.",
        "studies": "Relationships between organisms and their environments, and how energy and matter move through them.",
        "branches": ["Population ecology", "Community ecology", "Ecosystem ecology",
                     "Conservation biology", "Climate science", "Biogeography"],
        "questions": ["What is a food web?", "Why do species go extinct?",
                      "What is the carbon cycle?", "What is a keystone species?"],
        "method": "Field observation, population modelling and long-term monitoring.",
    },
    {
        "id": "engineering",
        "name": "Engineering",
        "tagline": "Making physics useful on purpose.",
        "studies": "Designing structures, machines, systems and materials that work safely.",
        "branches": ["Civil", "Mechanical", "Electrical", "Chemical", "Software",
                     "Aerospace", "Structural", "Materials", "Environmental"],
        "questions": ["Why do bridges stay up?", "How does a transistor switch?",
                      "What is a safety factor?", "How does a jet engine work?"],
        "method": "Design under constraint, with calculation, simulation, and load testing.",
    },
    {
        "id": "psychology",
        "name": "Psychology",
        "tagline": "How minds work, including their mistakes.",
        "studies": "Behaviour, cognition, emotion, development and mental health.",
        "branches": ["Cognitive", "Developmental", "Social", "Clinical",
                     "Neuropsychology", "Behavioural", "Personality"],
        "questions": ["What is cognitive bias?", "How does memory fail?",
                      "What is classical conditioning?", "Why do people conform?"],
        "method": "Controlled experiment, observation, longitudinal study, and replication.",
    },
    {
        "id": "astronomy",
        "name": "Astronomy",
        "tagline": "Everything beyond the atmosphere.",
        "studies": "Stars, planets, galaxies, and the structure and history of the universe.",
        "branches": ["Solar astronomy", "Stellar astronomy", "Galactic", "Cosmology",
                     "Planetary science", "Observational astronomy"],
        "questions": ["How far is the nearest star?", "What is a black hole?",
                      "How old is the universe?", "What is the Hubble constant?"],
        "method": "Observation across the spectrum, orbital mechanics and spectroscopy.",
    },
    {
        "id": "mathematics",
        "name": "Mathematics",
        "tagline": "The structure under everything else.",
        "studies": "Number, structure, space, change, and the formal proof of statements.",
        "branches": ["Algebra", "Geometry", "Calculus", "Analysis", "Number theory",
                     "Topology", "Probability", "Statistics", "Logic"],
        "questions": ["What is the Pythagorean theorem?", "What is a prime number?",
                      "What does a derivative measure?", "What is infinity?"],
        "method": "Definition, axiom, and proof.",
    },
    {
        "id": "medicine",
        "name": "Medicine",
        "tagline": "Keeping bodies working.",
        "studies": "Health, disease, diagnosis, treatment and prevention in humans.",
        "branches": ["Anatomy", "Physiology", "Pathology", "Pharmacology",
                     "Surgery", "Public health", "Immunology", "Epidemiology"],
        "questions": ["What causes a fever?", "How do antibiotics work?",
                      "What is blood pressure?", "What is herd immunity?"],
        "method": "Clinical trials, pathology, imaging and evidence-based practice.",
    },
    {
        "id": "economics",
        "name": "Economics",
        "tagline": "How people choose when they cannot have everything.",
        "studies": "Production, distribution and consumption of goods, and the incentives that shape them.",
        "branches": ["Microeconomics", "Macroeconomics", "Behavioural",
                     "Development", "International trade", "Monetary economics"],
        "questions": ["What is inflation?", "What is supply and demand?",
                      "What is opportunity cost?", "What causes unemployment?"],
        "method": "Models, econometrics and natural experiments.",
    },
    {
        "id": "philosophy",
        "name": "Philosophy",
        "tagline": "The questions that survive every answer.",
        "studies": "Knowledge, reality, ethics, mind, language and reasoning.",
        "branches": ["Epistemology", "Metaphysics", "Ethics", "Logic",
                     "Political philosophy", "Aesthetics", "Philosophy of mind"],
        "questions": ["What is knowledge?", "What is the good life?",
                      "Do we have free will?", "What is a just society?"],
        "method": "Argument, counterexample, and conceptual analysis.",
    },
    {
        "id": "law",
        "name": "Law",
        "tagline": "The rules a society agrees to enforce.",
        "studies": "Legal systems, rights, obligations, and how disputes are settled.",
        "branches": ["Constitutional", "Criminal", "Civil", "Contract",
                     "International", "Islamic jurisprudence", "Human rights"],
        "questions": ["What is the rule of law?", "What is a contract?",
                      "What is due process?", "How does a court decide?"],
        "method": "Statute, precedent, and reasoned judgment.",
    },
    {
        "id": "computing",
        "name": "Computer Science",
        "tagline": "What can be computed, and how fast.",
        "studies": "Algorithms, data structures, computation, and the systems built on them.",
        "branches": ["Algorithms", "Data structures", "Operating systems",
                     "Networks", "Databases", "AI", "Cryptography",
                     "Compilers", "Distributed systems"],
        "questions": ["What is Big O notation?", "How does a hash table work?",
                      "What is public key encryption?", "What is a Turing machine?"],
        "method": "Proof of correctness, complexity analysis and empirical benchmarking.",
    },
    {
        "id": "linguistics",
        "name": "Linguistics",
        "tagline": "The machinery of language.",
        "studies": "Sound, structure, meaning and use of language, and how languages change.",
        "branches": ["Phonetics", "Phonology", "Morphology", "Syntax",
                     "Semantics", "Sociolinguistics", "Historical linguistics"],
        "questions": ["What is a phoneme?", "Why do languages change?",
                      "What is a dialect?", "How are Urdu and Hindi related?"],
        "method": "Corpus analysis, fieldwork and comparative reconstruction.",
    },
    {
        "id": "geography",
        "name": "Geography",
        "tagline": "Where things are, and why that matters.",
        "studies": "Landscapes, climate, population and the human use of the earth.",
        "branches": ["Physical geography", "Human geography", "Cartography",
                     "Climatology", "Geomorphology", "Urban geography"],
        "questions": ["What is the largest desert?", "Why is it hotter at the equator?",
                      "What is the monsoon?", "How are mountains formed?"],
        "method": "Mapping, remote sensing, and spatial statistics.",
    },
    {
        "id": "political",
        "name": "Political Science",
        "tagline": "How power is obtained, used and limited.",
        "studies": "Government, institutions, elections, and the distribution of power.",
        "branches": ["Comparative politics", "International relations",
                     "Political theory", "Public policy", "Public administration"],
        "questions": ["What is a republic?", "What is the separation of powers?",
                      "Why do coalitions form?", "What is sovereignty?"],
        "method": "Comparative case study, game theory and electoral analysis.",
    },
    {
        "id": "anthropology",
        "name": "Anthropology",
        "tagline": "What it is to be human, in every variety.",
        "studies": "Human cultures, societies, evolution and material remains.",
        "branches": ["Cultural anthropology", "Social anthropology",
                     "Physical anthropology", "Archaeology", "Linguistic anthropology"],
        "questions": ["What is ethnography?", "Why do cultures differ?",
                      "What did early humans eat?", "What is a rite of passage?"],
        "method": "Participant observation, excavation and cross-cultural comparison.",
    },
    {
        "id": "neuroscience",
        "name": "Neuroscience",
        "tagline": "The biology of thought.",
        "studies": "The nervous system, neurons, and how brain activity produces behaviour.",
        "branches": ["Cellular neuroscience", "Cognitive neuroscience",
                     "Systems neuroscience", "Neuroimaging", "Neuropharmacology"],
        "questions": ["How does a neuron fire?", "What is neuroplasticity?",
                      "How does sleep affect the brain?", "What is dopamine?"],
        "method": "Electrophysiology, imaging, lesion study and computational modelling.",
    },
    {
        "id": "astrology",
        "name": "Astrology (cultural tradition)",
        "tagline": "A symbolic system with a long history, not a science.",
        "studies": "A traditional system mapping the positions of celestial bodies to personality and events.",
        "branches": ["Western tropical", "Vedic Jyotisha", "Chinese", "Hellenistic"],
        "questions": ["What are the twelve zodiac signs?", "What is a natal chart?",
                      "Where did astrology come from?", "What is a rising sign?"],
        "method": "Traditional interpretation and historical texts.",
        "note": (
            "Harmony will explain astrology as history, culture and symbolism, and "
            "will not present a chart or horoscope as a prediction about the future. "
            "Astronomy is a separate domain and is a science."
        ),
    },
]

_BY_ID = {domain["id"]: domain for domain in DOMAINS}


def all_domains() -> List[Dict[str, Any]]:
    return [dict(domain) for domain in DOMAINS]


def get(domain_id: Optional[str]) -> Optional[Dict[str, Any]]:
    return dict(_BY_ID[domain_id]) if domain_id in _BY_ID else None


def find(query: str) -> Optional[Dict[str, Any]]:
    """Match a domain by id, name or a distinctive word in it."""
    needle = (query or "").strip().lower()
    if not needle:
        return None
    if needle in _BY_ID:
        return dict(_BY_ID[needle])
    for domain in DOMAINS:
        if needle in domain["name"].lower():
            return dict(domain)
        if needle in (domain.get("tagline") or "").lower():
            return dict(domain)
    return None


def count() -> int:
    return len(DOMAINS)


# ─────────────────────────────────────────────────────────────────────────────
# People. One line each, the thing they are actually known for.
# ─────────────────────────────────────────────────────────────────────────────

FIGURES: List[Dict[str, str]] = [
    # History and politics
    {"name": "Ibn Khaldun", "domain": "history", "known": "Wrote the Muqaddimah, the first serious theory of how civilisations rise and fall."},
    {"name": "Herodotus", "domain": "history", "known": "Called the father of history for writing the Persian Wars as inquiry rather than myth."},
    {"name": "Ibn Battuta", "domain": "history", "known": "Travelled about 120,000 km across the medieval world and wrote it down."},
    {"name": "Al-Tabari", "domain": "history", "known": "Wrote a monumental universal history in Arabic."},
    {"name": "Muhammad bin Qasim", "domain": "history", "known": "Led the 711 CE campaign that brought Sindh into the Islamic world."},
    {"name": "Jinnah", "domain": "history", "known": "Founder of Pakistan and its first Governor-General."},
    {"name": "Iqbal", "domain": "philosophy", "known": "Poet-philosopher whose idea of a separate Muslim homeland shaped Pakistan."},

    # Physics
    {"name": "Isaac Newton", "domain": "physics", "known": "Laws of motion and universal gravitation."},
    {"name": "Albert Einstein", "domain": "physics", "known": "Special and general relativity, E = mc²."},
    {"name": "Niels Bohr", "domain": "physics", "known": "Quantum model of the atom and complementarity."},
    {"name": "Werner Heisenberg", "domain": "physics", "known": "Matrix mechanics and the uncertainty principle."},
    {"name": "James Clerk Maxwell", "domain": "physics", "known": "Unified electricity, magnetism and light."},
    {"name": "Marie Curie", "domain": "physics", "known": "Radioactivity research; the only person with Nobel Prizes in two sciences."},
    {"name": "Richard Feynman", "domain": "physics", "known": "Quantum electrodynamics and the path integral formulation."},
    {"name": "Ibn al-Haytham", "domain": "physics", "known": "Wrote the Book of Optics and established experimental method in physics."},

    # Chemistry
    {"name": "Dmitri Mendeleev", "domain": "chemistry", "known": "The periodic table, with gaps he predicted correctly."},
    {"name": "Jabir ibn Hayyan", "domain": "chemistry", "known": "Foundational work in chemistry and laboratory technique."},
    {"name": "Antoine Lavoisier", "domain": "chemistry", "known": "Conservation of mass and the modern naming of elements."},
    {"name": "Linus Pauling", "domain": "chemistry", "known": "Chemical bonding and the nature of the chemical bond."},

    # Biology
    {"name": "Charles Darwin", "domain": "biology", "known": "Evolution by natural selection."},
    {"name": "Gregor Mendel", "domain": "biology", "known": "The rules of inheritance, from pea plants."},
    {"name": "Rosalind Franklin", "domain": "biology", "known": "X-ray diffraction that revealed DNA's double helix."},
    {"name": "Watson and Crick", "domain": "biology", "known": "The double helix model of DNA, built on Franklin's images."},
    {"name": "Ibn Sina (Avicenna)", "domain": "medicine", "known": "The Canon of Medicine, a standard text for six centuries."},
    {"name": "Al-Razi", "domain": "medicine", "known": "Clinical observation and the first clear account of smallpox and measles."},

    # Ecology
    {"name": "Rachel Carson", "domain": "ecology", "known": "Silent Spring, which started the modern environmental movement."},
    {"name": "Eugene Odum", "domain": "ecology", "known": "Ecosystem ecology as a formal discipline."},

    # Engineering
    {"name": "Nikola Tesla", "domain": "engineering", "known": "Alternating current and the induction motor."},
    {"name": "Isambard Brunel", "domain": "engineering", "known": "Bridges, tunnels and ships on an unprecedented scale."},
    {"name": "Al-Jazari", "domain": "engineering", "known": "Programmable machines and automata in the 12th century."},
    {"name": "Grace Hopper", "domain": "computing", "known": "The compiler and COBOL."},
    {"name": "Alan Turing", "domain": "computing", "known": "The Turing machine, computability, and breaking Enigma."},
    {"name": "Ada Lovelace", "domain": "computing", "known": "The first published algorithm, for Babbage's engine."},
    {"name": "Tim Berners-Lee", "domain": "computing", "known": "The World Wide Web."},

    # Psychology and neuroscience
    {"name": "Wilhelm Wundt", "domain": "psychology", "known": "Founded experimental psychology as a laboratory science."},
    {"name": "Ivan Pavlov", "domain": "psychology", "known": "Classical conditioning."},
    {"name": "Sigmund Freud", "domain": "psychology", "known": "Psychoanalysis; influential, and heavily criticised as evidence."},
    {"name": "Daniel Kahneman", "domain": "psychology", "known": "Heuristics and biases in judgement; Nobel in economics."},
    {"name": "Santiago Ramón y Cajal", "domain": "neuroscience", "known": "The neuron as the unit of the nervous system."},

    # Astronomy
    {"name": "Nicolaus Copernicus", "domain": "astronomy", "known": "Placed the Sun at the centre."},
    {"name": "Galileo Galilei", "domain": "astronomy", "known": "Telescopic observations of Jupiter's moons and Venus's phases."},
    {"name": "Al-Biruni", "domain": "astronomy", "known": "Measured the Earth's radius from a hill with remarkable accuracy."},
    {"name": "Edwin Hubble", "domain": "astronomy", "known": "Showed the universe is expanding."},
    {"name": "Cecilia Payne-Gaposchkin", "domain": "astronomy", "known": "Worked out that stars are mostly hydrogen."},

    # Mathematics
    {"name": "Al-Khwarizmi", "domain": "mathematics", "known": "Algebra, and the word algorithm carries his name."},
    {"name": "Euclid", "domain": "mathematics", "known": "The Elements, the model of axiomatic proof."},
    {"name": "Euler", "domain": "mathematics", "known": "The most prolific mathematician in history; e^ipi + 1 = 0."},
    {"name": "Gauss", "domain": "mathematics", "known": "Number theory, statistics, and the normal distribution."},
    {"name": "Emmy Noether", "domain": "mathematics", "known": "Symmetry and conservation laws; modern algebra."},
    {"name": "Omar Khayyam", "domain": "mathematics", "known": "Cubic equations and a calendar of great precision."},

    # Philosophy, law, economics
    {"name": "Aristotle", "domain": "philosophy", "known": "Logic, ethics, biology and political theory."},
    {"name": "Al-Ghazali", "domain": "philosophy", "known": "The Incoherence of the Philosophers and Islamic epistemology."},
    {"name": "Ibn Rushd (Averroes)", "domain": "philosophy", "known": "Reconciled Aristotle with Islamic thought; shaped European scholasticism."},
    {"name": "Confucius", "domain": "philosophy", "known": "Ethics of relationships and social order."},
    {"name": "Adam Smith", "domain": "economics", "known": "The Wealth of Nations and the division of labour."},
    {"name": "John Maynard Keynes", "domain": "economics", "known": "Macroeconomics and demand management."},
    {"name": "Amartya Sen", "domain": "economics", "known": "Capability approach to welfare and development."},

    # Linguistics, geography, anthropology
    {"name": "Ferdinand de Saussure", "domain": "linguistics", "known": "Structural linguistics and the sign."},
    {"name": "Noam Chomsky", "domain": "linguistics", "known": "Generative grammar; also a major political critic."},
    {"name": "Ibn Manzur", "domain": "linguistics", "known": "Lisan al-Arab, the great Arabic dictionary."},
    {"name": "Margaret Mead", "domain": "anthropology", "known": "Cultural conditioning of gender and adolescence."},
    {"name": "Claude Lévi-Strauss", "domain": "anthropology", "known": "Structural anthropology and myth analysis."},
    {"name": "Ptolemy", "domain": "geography", "known": "Geographia, and the coordinate system maps still use."},
]

_FIGURES_BY_NAME = {figure["name"].lower(): figure for figure in FIGURES}


def figures_in(domain_id: Optional[str]) -> List[Dict[str, str]]:
    if not domain_id:
        return []
    return [dict(figure) for figure in FIGURES if figure["domain"] == domain_id]


def find_figure(name: str) -> Optional[Dict[str, str]]:
    needle = (name or "").strip().lower()
    if not needle:
        return None
    if needle in _FIGURES_BY_NAME:
        return dict(_FIGURES_BY_NAME[needle])
    # Whole words only: "love" must not match "Ada Lovelace".
    pattern = re.compile(r"\b" + re.escape(needle) + r"\b")
    for key, figure in _FIGURES_BY_NAME.items():
        if pattern.search(key):
            return dict(figure)
    return None
