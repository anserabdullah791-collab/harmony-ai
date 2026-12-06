"""
History, ideas, and the vocabulary of every field.

Three datasets:

* **TIMELINE** — dated events with one line saying why each one mattered. Dates
  are given as the year and, where the year itself is disputed, the entry says so
  rather than picking a side.
* **GLOSSARY** — the working vocabulary of each domain: the term, the field, and
  a definition short enough to say aloud.
* **ZODIAC** — the twelve signs, their date ranges and their traditional
  symbolism. This is culture and history, not prediction, and every entry is
  labelled that way.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# ─────────────────────────────────────────────────────────────────────────────
# Timeline
# ─────────────────────────────────────────────────────────────────────────────

TIMELINE: List[Dict[str, Any]] = [
    # Deep past
    {"year": -13800000000, "label": "13.8 billion years ago", "title": "The Big Bang",
     "domain": "astronomy", "why": "The universe begins expanding from an extremely hot, dense state."},
    {"year": -4600000000, "label": "4.6 billion years ago", "title": "Formation of the Earth",
     "domain": "astronomy", "why": "The solar system condenses from a disk of dust and gas."},
    {"year": -3800000000, "label": "3.8 billion years ago", "title": "First life on Earth",
     "domain": "biology", "why": "Single-celled organisms appear in the oceans."},
    {"year": -540000000, "label": "540 million years ago", "title": "Cambrian explosion",
     "domain": "biology", "why": "Most major animal groups appear in a geologically short span."},
    {"year": -66000000, "label": "66 million years ago", "title": "Dinosaurs go extinct",
     "domain": "biology", "why": "An asteroid impact ends the Cretaceous and clears space for mammals."},
    {"year": -300000, "label": "300,000 years ago", "title": "Homo sapiens appears",
     "domain": "anthropology", "why": "Anatomically modern humans emerge in Africa."},
    {"year": -10000, "label": "10,000 BCE", "title": "Agriculture begins",
     "domain": "history", "why": "Farming settles populations and makes cities possible."},
    {"year": -3200, "label": "3200 BCE", "title": "Writing invented in Sumer",
     "domain": "history", "why": "Recorded history begins; accounting comes before literature."},

    # Ancient world
    {"year": -2560, "label": "2560 BCE", "title": "Great Pyramid of Giza",
     "domain": "engineering", "why": "Remains the most precise large structure of the ancient world."},
    {"year": -1754, "label": "1754 BCE", "title": "Code of Hammurabi",
     "domain": "law", "why": "One of the earliest written legal codes, with graded penalties."},
    {"year": -1200, "label": "1200 BCE", "title": "Bronze Age collapse",
     "domain": "history", "why": "Several civilisations fall within a few decades; the cause is still argued."},
    {"year": -776, "label": "776 BCE", "title": "First Olympic Games",
     "domain": "history", "why": "A date Greeks themselves used as a calendar anchor."},
    {"year": -509, "label": "509 BCE", "title": "Roman Republic founded",
     "domain": "political", "why": "Power shared between consuls and a senate; the model for many republics."},
    {"year": -399, "label": "399 BCE", "title": "Trial and death of Socrates",
     "domain": "philosophy", "why": "Establishes the method of questioning as a way of life."},
    {"year": -331, "label": "331 BCE", "title": "Alexander founds Alexandria",
     "domain": "history", "why": "Becomes the centre of Hellenistic science and learning."},
    {"year": -221, "label": "221 BCE", "title": "China unified under Qin",
     "domain": "history", "why": "Standardised script, coinage and measure across a continent-sized state."},
    {"year": -44, "label": "44 BCE", "title": "Assassination of Julius Caesar",
     "domain": "history", "why": "Ends the Republic in practice; the Empire follows."},
    {"year": 476, "label": "476 CE", "title": "Fall of the Western Roman Empire",
     "domain": "history", "why": "Conventionally the start of the European Middle Ages."},
    {"year": 610, "label": "610 CE", "title": "First revelation to Prophet Muhammad ﷺ",
     "domain": "history", "why": "Beginning of Islam, which reshaped three continents."},
    {"year": 622, "label": "622 CE", "title": "The Hijra to Madinah",
     "domain": "history", "why": "Year one of the Islamic calendar and the founding of the first Muslim state."},
    {"year": 624, "label": "624 CE", "title": "Battle of Badr",
     "domain": "history", "why": "A small outnumbered force wins; a turning point for the early Muslim community."},
    {"year": 711, "label": "711 CE", "title": "Muhammad bin Qasim enters Sindh",
     "domain": "history", "why": "Brings Sindh and Multan into the Islamic world; the region's written history changes."},
    {"year": 762, "label": "762 CE", "title": "Baghdad founded",
     "domain": "history", "why": "Becomes the centre of the House of Wisdom and the translation movement."},
    {"year": 1020, "label": "c. 1020 CE", "title": "Ibn al-Haytham's Book of Optics",
     "domain": "physics", "why": "Establishes experiment and mathematics as the method of physics."},
    {"year": 1025, "label": "1025 CE", "title": "Ibn Sina completes the Canon of Medicine",
     "domain": "medicine", "why": "A medical standard text in Europe for six hundred years."},
    {"year": 1099, "label": "1099 CE", "title": "First Crusade takes Jerusalem",
     "domain": "history", "why": "Opens two centuries of conflict that shape European identity."},
    {"year": 1219, "label": "1219 CE", "title": "Mongol invasions begin",
     "domain": "history", "why": "Destroys Baghdad in 1258 and reshapes the Islamic world's centre of gravity."},
    {"year": 1347, "label": "1347 CE", "title": "The Black Death reaches Europe",
     "domain": "medicine", "why": "Kills perhaps a third of Europe; labour relations never recover the old shape."},

    # Early modern
    {"year": 1440, "label": "c. 1440", "title": "Printing press in Europe",
     "domain": "history", "why": "Literacy, Reformation and science all accelerate."},
    {"year": 1492, "label": "1492", "title": "Columbus reaches the Americas",
     "domain": "history", "why": "Begins the Columbian exchange of crops, animals, people and disease."},
    {"year": 1543, "label": "1543", "title": "Copernicus publishes On the Revolutions",
     "domain": "astronomy", "why": "Puts the Sun at the centre and starts the scientific revolution."},
    {"year": 1687, "label": "1687", "title": "Newton publishes the Principia",
     "domain": "physics", "why": "One law of gravity explains falling apples and orbiting planets."},
    {"year": 1776, "label": "1776", "title": "American Declaration of Independence",
     "domain": "political", "why": "States rights as deriving from people rather than monarchs."},
    {"year": 1789, "label": "1789", "title": "French Revolution",
     "domain": "political", "why": "Citizenship, nationalism and the modern political spectrum follow."},
    {"year": 1859, "label": "1859", "title": "Darwin publishes On the Origin of Species",
     "domain": "biology", "why": "Natural selection gives biology a unifying mechanism."},
    {"year": 1869, "label": "1869", "title": "Mendeleev's periodic table",
     "domain": "chemistry", "why": "Predicts elements before they are found."},
    {"year": 1905, "label": "1905", "title": "Einstein's miracle year",
     "domain": "physics", "why": "Relativity, E = mc² and the photon, in one volume of a journal."},
    {"year": 1914, "label": "1914", "title": "First World War begins",
     "domain": "history", "why": "Industrial warfare; four empires end."},
    {"year": 1929, "label": "1929", "title": "Wall Street crash",
     "domain": "economics", "why": "The Great Depression follows; macroeconomics is born as a field."},
    {"year": 1936, "label": "1936", "title": "Turing's paper on computable numbers",
     "domain": "computing", "why": "Defines computation before any computer exists."},
    {"year": 1939, "label": "1939", "title": "Second World War begins",
     "domain": "history", "why": "Ends with nuclear weapons and the United Nations."},
    {"year": 1945, "label": "1945", "title": "United Nations founded",
     "domain": "political", "why": "The first near-universal international organisation."},
    {"year": 1947, "label": "1947", "title": "Independence of Pakistan and India",
     "domain": "history", "why": "Partition creates two states and displaces roughly fifteen million people."},
    {"year": 1953, "label": "1953", "title": "Structure of DNA described",
     "domain": "biology", "why": "Franklin's images, Watson and Crick's model; molecular biology takes off."},
    {"year": 1957, "label": "1957", "title": "Sputnik 1 launched",
     "domain": "astronomy", "why": "The space age and the satellite era begin."},
    {"year": 1969, "label": "1969", "title": "Apollo 11 lands on the Moon",
     "domain": "engineering", "why": "First humans on another world."},
    {"year": 1971, "label": "1971", "title": "Microprocessor released",
     "domain": "computing", "why": "Computing becomes something you can put in anything."},
    {"year": 1989, "label": "1989", "title": "World Wide Web proposed",
     "domain": "computing", "why": "The internet becomes usable by people who are not engineers."},
    {"year": 1990, "label": "1990", "title": "Hubble Space Telescope launched",
     "domain": "astronomy", "why": "Measures the expansion of the universe precisely."},
    {"year": 2003, "label": "2003", "title": "Human genome sequenced",
     "domain": "biology", "why": "The full genetic blueprint, at a cost that then fell a millionfold."},
    {"year": 2012, "label": "2012", "title": "Higgs boson discovered",
     "domain": "physics", "why": "Confirms the mechanism that gives particles mass."},
    {"year": 2015, "label": "2015", "title": "Gravitational waves detected",
     "domain": "physics", "why": "Einstein's prediction confirmed a century later."},
    {"year": 2019, "label": "2019", "title": "First image of a black hole",
     "domain": "astronomy", "why": "The Event Horizon Telescope resolves M87*."},
    {"year": 2020, "label": "2020", "title": "COVID-19 pandemic",
     "domain": "medicine", "why": "mRNA vaccines go from concept to global deployment in under a year."},
]

_TIMELINE_SORTED = sorted(TIMELINE, key=lambda event: event["year"])


def all_events() -> List[Dict[str, Any]]:
    return [dict(event) for event in TIMELINE]


def events_in(domain_id: str) -> List[Dict[str, Any]]:
    return [dict(e) for e in _TIMELINE_SORTED if e["domain"] == domain_id]


def events_between(start: int, end: int) -> List[Dict[str, Any]]:
    return [dict(e) for e in _TIMELINE_SORTED if start <= e["year"] <= end]


def search_events(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    needle = (query or "").strip().lower()
    if not needle:
        return []
    hits = [
        event for event in _TIMELINE_SORTED
        if needle in event["title"].lower() or needle in event["why"].lower()
        or needle in event["label"].lower()
    ]
    return [dict(e) for e in hits[:limit]]


def count_events() -> int:
    return len(TIMELINE)


# ─────────────────────────────────────────────────────────────────────────────
# Glossary
# ─────────────────────────────────────────────────────────────────────────────

GLOSSARY: List[Dict[str, str]] = [
    # Physics
    {"term": "entropy", "domain": "physics", "meaning": "A measure of how spread out energy is. It never decreases in a closed system."},
    {"term": "inertia", "domain": "physics", "meaning": "An object's resistance to a change in its motion."},
    {"term": "momentum", "domain": "physics", "meaning": "Mass times velocity; conserved in every interaction."},
    {"term": "wavelength", "domain": "physics", "meaning": "The distance between two consecutive peaks of a wave."},
    {"term": "frequency", "domain": "physics", "meaning": "How many wave cycles pass a point each second, measured in hertz."},
    {"term": "refraction", "domain": "physics", "meaning": "The bending of light when it passes between materials of different density."},
    {"term": "superposition", "domain": "physics", "meaning": "A quantum system holding several states at once until measured."},
    {"term": "entanglement", "domain": "physics", "meaning": "Two particles whose states are linked regardless of distance."},
    {"term": "half-life", "domain": "physics", "meaning": "The time for half of a radioactive sample to decay."},
    {"term": "resonance", "domain": "physics", "meaning": "Large vibration when a system is driven at its natural frequency."},
    {"term": "black body", "domain": "physics", "meaning": "An ideal object that absorbs and emits all radiation perfectly."},
    {"term": "higgs boson", "domain": "physics", "meaning": "The particle of the field that gives other particles mass. Found at CERN in 2012."},
    {"term": "standard model", "domain": "physics", "meaning": "The theory describing all known fundamental particles and three of the four forces."},
    {"term": "relativity", "domain": "physics", "meaning": "Einstein's theory that space and time are linked and bend around mass and speed."},
    {"term": "gravity", "domain": "physics", "meaning": "The attraction between masses; the weakest force and the one that shapes the universe."},
    {"term": "quantum", "domain": "physics", "meaning": "A discrete packet of energy, the smallest unit a physical quantity can take."},
    {"term": "photon", "domain": "physics", "meaning": "The particle of light, carrying energy proportional to its frequency."},
    {"term": "electricity", "domain": "physics", "meaning": "The flow of electric charge, usually electrons through a conductor."},

    # Chemistry
    {"term": "atom", "domain": "chemistry", "meaning": "The smallest unit of an element that keeps its chemical identity."},
    {"term": "molecule", "domain": "chemistry", "meaning": "Two or more atoms bonded together."},
    {"term": "ion", "domain": "chemistry", "meaning": "An atom or molecule with a net electrical charge."},
    {"term": "covalent bond", "domain": "chemistry", "meaning": "A bond formed by sharing electrons."},
    {"term": "ionic bond", "domain": "chemistry", "meaning": "A bond formed by transferring electrons between atoms."},
    {"term": "catalyst", "domain": "chemistry", "meaning": "A substance that speeds a reaction without being consumed."},
    {"term": "mole", "domain": "chemistry", "meaning": "6.022×10²³ particles, the chemist's counting unit."},
    {"term": "pH", "domain": "chemistry", "meaning": "A logarithmic scale of acidity. Below 7 is acidic, above 7 is basic."},
    {"term": "oxidation", "domain": "chemistry", "meaning": "Loss of electrons by a substance."},
    {"term": "reduction", "domain": "chemistry", "meaning": "Gain of electrons by a substance."},
    {"term": "isotope", "domain": "chemistry", "meaning": "Same element, different number of neutrons."},
    {"term": "electronegativity", "domain": "chemistry", "meaning": "How strongly an atom pulls shared electrons toward itself."},
    {"term": "enthalpy", "domain": "chemistry", "meaning": "Heat content of a system at constant pressure."},
    {"term": "periodic table", "domain": "chemistry", "meaning": "Elements arranged by atomic number, where position predicts chemical behaviour."},
    {"term": "valency", "domain": "chemistry", "meaning": "How many bonds an atom can form, set by its outer electrons."},
    {"term": "acid", "domain": "chemistry", "meaning": "A substance that donates hydrogen ions; pH below 7."},
    {"term": "base", "domain": "chemistry", "meaning": "A substance that accepts hydrogen ions; pH above 7."},

    # Biology
    {"term": "cell", "domain": "biology", "meaning": "The smallest unit that can carry out all the processes of life."},
    {"term": "DNA", "domain": "biology", "meaning": "The double-stranded molecule carrying genetic instructions."},
    {"term": "gene", "domain": "biology", "meaning": "A section of DNA that codes for a protein or a function."},
    {"term": "protein", "domain": "biology", "meaning": "A chain of amino acids folded into a working machine."},
    {"term": "enzyme", "domain": "biology", "meaning": "A protein that speeds up a biochemical reaction."},
    {"term": "mitosis", "domain": "biology", "meaning": "Cell division producing two identical cells."},
    {"term": "meiosis", "domain": "biology", "meaning": "Cell division producing gametes with half the chromosomes."},
    {"term": "homeostasis", "domain": "biology", "meaning": "Keeping internal conditions stable despite the outside world."},
    {"term": "natural selection", "domain": "biology", "meaning": "Traits that help survival and reproduction become more common."},
    {"term": "phenotype", "domain": "biology", "meaning": "The observable traits of an organism."},
    {"term": "genotype", "domain": "biology", "meaning": "The genetic makeup of an organism."},
    {"term": "osmosis", "domain": "biology", "meaning": "Water moving across a membrane toward higher solute concentration."},
    {"term": "antibody", "domain": "biology", "meaning": "A protein made by the immune system that binds a specific target."},
    {"term": "ATP", "domain": "biology", "meaning": "The cell's energy currency, released when its phosphate bond breaks."},
    {"term": "evolution", "domain": "biology", "meaning": "Change in inherited traits across generations, driven largely by natural selection."},
    {"term": "photosynthesis", "domain": "biology", "meaning": "Turning light, water and carbon dioxide into sugar and oxygen."},
    {"term": "chromosome", "domain": "biology", "meaning": "A long package of DNA carrying many genes. Humans have 46."},
    {"term": "bacteria", "domain": "biology", "meaning": "Single-celled organisms without a nucleus; most are harmless, some cause disease."},

    # Ecology
    {"term": "ecosystem", "domain": "ecology", "meaning": "Living organisms plus the physical environment they interact with."},
    {"term": "biodiversity", "domain": "ecology", "meaning": "The variety of life at genetic, species and ecosystem level."},
    {"term": "carrying capacity", "domain": "ecology", "meaning": "The largest population an environment can sustain."},
    {"term": "keystone species", "domain": "ecology", "meaning": "A species whose removal collapses much of the ecosystem."},
    {"term": "trophic level", "domain": "ecology", "meaning": "A step in a food chain: producer, primary consumer, and so on."},
    {"term": "carbon cycle", "domain": "ecology", "meaning": "Movement of carbon between atmosphere, oceans, soil and life."},
    {"term": "nitrogen fixation", "domain": "ecology", "meaning": "Turning atmospheric nitrogen into a form living things can use."},
    {"term": "habitat fragmentation", "domain": "ecology", "meaning": "Breaking continuous habitat into isolated patches."},
    {"term": "invasive species", "domain": "ecology", "meaning": "A non-native species that spreads and harms its new environment."},
    {"term": "sustainability", "domain": "ecology", "meaning": "Using resources so that they remain available for later generations."},

    # Engineering
    {"term": "stress", "domain": "engineering", "meaning": "Force per unit area inside a material."},
    {"term": "strain", "domain": "engineering", "meaning": "Deformation per unit length."},
    {"term": "factor of safety", "domain": "engineering", "meaning": "How much stronger a structure is than the load it must bear."},
    {"term": "fatigue", "domain": "engineering", "meaning": "Failure from repeated loading, far below the single-load breaking point."},
    {"term": "torque", "domain": "engineering", "meaning": "A twisting force; force times lever arm."},
    {"term": "efficiency", "domain": "engineering", "meaning": "Useful output divided by total input, always below one."},
    {"term": "tolerance", "domain": "engineering", "meaning": "The permitted deviation from a specified dimension."},
    {"term": "feedback loop", "domain": "engineering", "meaning": "Output fed back to adjust input; the basis of control systems."},
    {"term": "redundancy", "domain": "engineering", "meaning": "Extra components so a single failure does not stop the system."},
    {"term": "load bearing", "domain": "engineering", "meaning": "A component designed to carry structural weight."},

    # Psychology
    {"term": "cognitive bias", "domain": "psychology", "meaning": "A systematic pattern of deviation from rational judgement."},
    {"term": "confirmation bias", "domain": "psychology", "meaning": "Seeking and weighting evidence that supports what you already believe."},
    {"term": "classical conditioning", "domain": "psychology", "meaning": "Learning to associate a neutral stimulus with a reflex response."},
    {"term": "operant conditioning", "domain": "psychology", "meaning": "Behaviour shaped by reward and punishment."},
    {"term": "working memory", "domain": "psychology", "meaning": "The small amount of information held actively in mind."},
    {"term": "attachment", "domain": "psychology", "meaning": "The emotional bond between an infant and a caregiver."},
    {"term": "dissonance", "domain": "psychology", "meaning": "Discomfort from holding conflicting beliefs, driving us to change one."},
    {"term": "placebo effect", "domain": "psychology", "meaning": "Real improvement from an inert treatment because it is expected to work."},
    {"term": "neuroplasticity", "domain": "psychology", "meaning": "The brain reorganising its connections with experience."},
    {"term": "flow", "domain": "psychology", "meaning": "Complete absorption in a task matched to your skill."},

    # Astronomy
    {"term": "light year", "domain": "astronomy", "meaning": "The distance light travels in one year, about 9.46 trillion km."},
    {"term": "parsec", "domain": "astronomy", "meaning": "3.26 light years; the distance at which Earth's orbit subtends one arcsecond."},
    {"term": "black hole", "domain": "astronomy", "meaning": "A region where gravity is so strong that light cannot escape."},
    {"term": "event horizon", "domain": "astronomy", "meaning": "The boundary of a black hole, beyond which nothing returns."},
    {"term": "redshift", "domain": "astronomy", "meaning": "Light stretched to longer wavelengths as a source moves away."},
    {"term": "nebula", "domain": "astronomy", "meaning": "A cloud of gas and dust, often where stars are born."},
    {"term": "neutron star", "domain": "astronomy", "meaning": "The collapsed core of a massive star, a few kilometres across."},
    {"term": "exoplanet", "domain": "astronomy", "meaning": "A planet orbiting a star other than the Sun."},
    {"term": "dark matter", "domain": "astronomy", "meaning": "Unseen mass inferred from gravity; about 27 percent of the universe."},
    {"term": "dark energy", "domain": "astronomy", "meaning": "The unknown cause of accelerating cosmic expansion."},

    # Mathematics
    {"term": "prime number", "domain": "mathematics", "meaning": "A whole number greater than one divisible only by one and itself."},
    {"term": "derivative", "domain": "mathematics", "meaning": "The instantaneous rate of change of a function."},
    {"term": "integral", "domain": "mathematics", "meaning": "The accumulated total of a function, often an area under a curve."},
    {"term": "theorem", "domain": "mathematics", "meaning": "A statement proved from axioms and earlier results."},
    {"term": "set", "domain": "mathematics", "meaning": "A collection of distinct objects."},
    {"term": "function", "domain": "mathematics", "meaning": "A rule assigning each input exactly one output."},
    {"term": "matrix", "domain": "mathematics", "meaning": "A rectangular array of numbers, used to represent transformations."},
    {"term": "probability", "domain": "mathematics", "meaning": "A number between 0 and 1 for how likely an event is."},
    {"term": "infinity", "domain": "mathematics", "meaning": "Not a number but a size or limit beyond any finite value."},
    {"term": "chaos", "domain": "mathematics", "meaning": "Deterministic systems so sensitive that tiny differences grow exponentially."},

    # Computing
    {"term": "algorithm", "domain": "computing", "meaning": "A finite sequence of steps that solves a problem."},
    {"term": "Big O notation", "domain": "computing", "meaning": "How an algorithm's cost grows with input size."},
    {"term": "recursion", "domain": "computing", "meaning": "A function that calls itself on a smaller version of the problem."},
    {"term": "hash table", "domain": "computing", "meaning": "A structure giving near-instant lookup by mapping keys to buckets."},
    {"term": "encryption", "domain": "computing", "meaning": "Encoding data so only someone with the key can read it."},
    {"term": "API", "domain": "computing", "meaning": "A defined way for one program to ask another for something."},
    {"term": "compiler", "domain": "computing", "meaning": "A program that translates source code into machine instructions."},
    {"term": "database index", "domain": "computing", "meaning": "A structure that makes lookups fast at the cost of extra storage."},
    {"term": "concurrency", "domain": "computing", "meaning": "Several tasks making progress at once, sharing resources."},
    {"term": "latency", "domain": "computing", "meaning": "The delay before a transfer begins."},

    # Medicine
    {"term": "inflammation", "domain": "medicine", "meaning": "The body's response to injury or infection: heat, swelling, pain, redness."},
    {"term": "antibiotic", "domain": "medicine", "meaning": "A drug that kills bacteria, and does nothing against viruses."},
    {"term": "vaccine", "domain": "medicine", "meaning": "A preparation that trains the immune system without causing the disease."},
    {"term": "herd immunity", "domain": "medicine", "meaning": "Enough people immune that a disease cannot spread easily."},
    {"term": "blood pressure", "domain": "medicine", "meaning": "Force of blood against artery walls; normal is around 120 over 80."},
    {"term": "metabolism", "domain": "medicine", "meaning": "All the chemical reactions that keep a body alive."},
    {"term": "placebo", "domain": "medicine", "meaning": "An inactive treatment used as a control in trials."},
    {"term": "epidemiology", "domain": "medicine", "meaning": "The study of how disease spreads through populations."},

    # Economics
    {"term": "inflation", "domain": "economics", "meaning": "A sustained rise in the general price level, reducing purchasing power."},
    {"term": "opportunity cost", "domain": "economics", "meaning": "What you give up to get something else."},
    {"term": "supply and demand", "domain": "economics", "meaning": "Price settles where willingness to buy meets willingness to sell."},
    {"term": "GDP", "domain": "economics", "meaning": "Total value of goods and services produced in a country in a period."},
    {"term": "recession", "domain": "economics", "meaning": "Two consecutive quarters of falling output."},
    {"term": "interest rate", "domain": "economics", "meaning": "The price of borrowing money, usually set to steer inflation."},
    {"term": "comparative advantage", "domain": "economics", "meaning": "Trade benefits both sides when each does what it gives up least to do."},
    {"term": "elasticity", "domain": "economics", "meaning": "How much quantity changes when price changes."},

    # Philosophy and law
    {"term": "epistemology", "domain": "philosophy", "meaning": "The study of knowledge: what it is and how we get it."},
    {"term": "ontology", "domain": "philosophy", "meaning": "The study of what exists."},
    {"term": "utilitarianism", "domain": "philosophy", "meaning": "Judge actions by their consequences for total welfare."},
    {"term": "categorical imperative", "domain": "philosophy", "meaning": "Kant's test: act only on rules you could will as universal law."},
    {"term": "occam's razor", "domain": "philosophy", "meaning": "Prefer the explanation requiring fewer assumptions."},
    {"term": "falsifiability", "domain": "philosophy", "meaning": "A claim is scientific only if some observation could prove it wrong."},
    {"term": "rule of law", "domain": "law", "meaning": "Everyone, including the state, is bound by the same published rules."},
    {"term": "due process", "domain": "law", "meaning": "Fair procedures before the state deprives someone of life, liberty or property."},
    {"term": "precedent", "domain": "law", "meaning": "An earlier decision that guides how similar cases are decided."},
    {"term": "mens rea", "domain": "law", "meaning": "The guilty mind; the intention required for most crimes."},

    # Linguistics
    {"term": "phoneme", "domain": "linguistics", "meaning": "The smallest sound unit that changes meaning in a language."},
    {"term": "morpheme", "domain": "linguistics", "meaning": "The smallest unit that carries meaning, like un- or -ing."},
    {"term": "syntax", "domain": "linguistics", "meaning": "The rules for how words combine into sentences."},
    {"term": "semantics", "domain": "linguistics", "meaning": "The study of meaning."},
    {"term": "pragmatics", "domain": "linguistics", "meaning": "How context changes what a sentence means."},
    {"term": "diglossia", "domain": "linguistics", "meaning": "Two varieties of one language used for different purposes."},

    # Geography
    {"term": "monsoon", "domain": "geography", "meaning": "A seasonal reversal of wind bringing heavy rain, central to South Asian life."},
    {"term": "tectonic plate", "domain": "geography", "meaning": "A slab of the Earth's crust that moves over the mantle."},
    {"term": "watershed", "domain": "geography", "meaning": "All the land draining into one river system."},
    {"term": "rain shadow", "domain": "geography", "meaning": "Dry land on the far side of mountains that block moisture."},
    {"term": "urbanisation", "domain": "geography", "meaning": "A rising share of a population living in cities."},

    # Anthropology
    {"term": "ethnography", "domain": "anthropology", "meaning": "Studying a culture by living inside it and recording it closely."},
    {"term": "rite of passage", "domain": "anthropology", "meaning": "A ceremony marking a change of status in a community."},
    {"term": "kinship", "domain": "anthropology", "meaning": "The system of relationships that defines family and obligation."},
    {"term": "cultural relativism", "domain": "anthropology", "meaning": "Understanding a practice within its own culture before judging it."},
]

_GLOSSARY_BY_TERM = {entry["term"].lower(): entry for entry in GLOSSARY}


def all_terms() -> List[Dict[str, str]]:
    return [dict(entry) for entry in GLOSSARY]


def define(term: str) -> Optional[Dict[str, str]]:
    needle = (term or "").strip().lower().rstrip("?.")
    if not needle:
        return None
    if needle in _GLOSSARY_BY_TERM:
        return dict(_GLOSSARY_BY_TERM[needle])
    # Whole words only, so "base" does not match "database index".
    pattern = re.compile(r"\b" + re.escape(needle) + r"\b")
    for key, entry in _GLOSSARY_BY_TERM.items():
        if pattern.search(key):
            return dict(entry)
    return None


def terms_in(domain_id: str) -> List[Dict[str, str]]:
    return [dict(e) for e in GLOSSARY if e["domain"] == domain_id]


def count_terms() -> int:
    return len(GLOSSARY)


# ─────────────────────────────────────────────────────────────────────────────
# The zodiac. Tradition and history, not prediction.
# ─────────────────────────────────────────────────────────────────────────────

ZODIAC: List[Dict[str, str]] = [
    {"sign": "Aries", "symbol": "♈", "dates": "21 March – 19 April", "element": "Fire",
     "traits": "traditionally described as bold and impatient"},
    {"sign": "Taurus", "symbol": "♉", "dates": "20 April – 20 May", "element": "Earth",
     "traits": "traditionally described as steady and stubborn"},
    {"sign": "Gemini", "symbol": "♊", "dates": "21 May – 20 June", "element": "Air",
     "traits": "traditionally described as curious and restless"},
    {"sign": "Cancer", "symbol": "♋", "dates": "21 June – 22 July", "element": "Water",
     "traits": "traditionally described as protective and sensitive"},
    {"sign": "Leo", "symbol": "♌", "dates": "23 July – 22 August", "element": "Fire",
     "traits": "traditionally described as confident and theatrical"},
    {"sign": "Virgo", "symbol": "♍", "dates": "23 August – 22 September", "element": "Earth",
     "traits": "traditionally described as precise and critical"},
    {"sign": "Libra", "symbol": "♎", "dates": "23 September – 22 October", "element": "Air",
     "traits": "traditionally described as diplomatic and indecisive"},
    {"sign": "Scorpio", "symbol": "♏", "dates": "23 October – 21 November", "element": "Water",
     "traits": "traditionally described as intense and private"},
    {"sign": "Sagittarius", "symbol": "♐", "dates": "22 November – 21 December", "element": "Fire",
     "traits": "traditionally described as adventurous and blunt"},
    {"sign": "Capricorn", "symbol": "♑", "dates": "22 December – 19 January", "element": "Earth",
     "traits": "traditionally described as disciplined and reserved"},
    {"sign": "Aquarius", "symbol": "♒", "dates": "20 January – 18 February", "element": "Air",
     "traits": "traditionally described as original and detached"},
    {"sign": "Pisces", "symbol": "♓", "dates": "19 February – 20 March", "element": "Water",
     "traits": "traditionally described as imaginative and escapist"},
]

ZODIAC_NOTE = (
    "Astrology is a cultural and historical tradition, not a science. The twelve signs "
    "are a symbolic system with a real history going back to Babylonian astronomy, and "
    "the date ranges above are the conventional Western tropical ones. Harmony will "
    "explain the tradition and its symbolism; she will not present a horoscope as a "
    "fact about your future."
)


def all_signs() -> List[Dict[str, str]]:
    return [dict(sign) for sign in ZODIAC]


def find_sign(query: str) -> Optional[Dict[str, str]]:
    needle = (query or "").strip().lower().rstrip("?.")
    for sign in ZODIAC:
        if sign["sign"].lower() == needle or needle in sign["sign"].lower():
            return dict(sign)
    return None
