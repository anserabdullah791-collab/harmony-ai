"""
The numbers and formulas Harmony must never get wrong.

Three datasets:

* **CONSTANTS** — measured values from CODATA 2018 and the IAU, with units.
  Harmony quotes these exactly; they are the facts most easily faked and most
  easily checked.
* **ELEMENTS** — all 118, with symbol, atomic number, standard atomic weight and
  category. The gaps in the mass column are real: superheavy elements have no
  stable isotope, so the number is the mass of the longest-lived one.
* **EQUATIONS** — the formulas a competent person in each field would recognise,
  with what each one actually says in plain words.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# ─────────────────────────────────────────────────────────────────────────────
# Physical constants
# ─────────────────────────────────────────────────────────────────────────────

CONSTANTS: List[Dict[str, Any]] = [
    {"symbol": "c", "name": "Speed of light in vacuum", "value": 299792458, "unit": "m/s",
     "domain": "physics", "note": "Exact by definition since 1983."},
    {"symbol": "h", "name": "Planck constant", "value": 6.62607015e-34, "unit": "J·s",
     "domain": "physics", "note": "Exact by definition since 2019."},
    {"symbol": "G", "name": "Gravitational constant", "value": 6.67430e-11, "unit": "m³/(kg·s²)",
     "domain": "physics", "note": "The least precisely known fundamental constant."},
    {"symbol": "e", "name": "Elementary charge", "value": 1.602176634e-19, "unit": "C",
     "domain": "physics", "note": "Exact by definition."},
    {"symbol": "k_B", "name": "Boltzmann constant", "value": 1.380649e-23, "unit": "J/K",
     "domain": "physics", "note": "Exact by definition; it defines the kelvin."},
    {"symbol": "N_A", "name": "Avogadro constant", "value": 6.02214076e23, "unit": "1/mol",
     "domain": "chemistry", "note": "Exact by definition; it defines the mole."},
    {"symbol": "R", "name": "Molar gas constant", "value": 8.314462618, "unit": "J/(mol·K)",
     "domain": "chemistry", "note": "R = N_A × k_B."},
    {"symbol": "F", "name": "Faraday constant", "value": 96485.33212, "unit": "C/mol",
     "domain": "chemistry", "note": "Charge on one mole of electrons."},
    {"symbol": "m_e", "name": "Electron mass", "value": 9.1093837015e-31, "unit": "kg",
     "domain": "physics", "note": "About 1/1836 of a proton."},
    {"symbol": "m_p", "name": "Proton mass", "value": 1.67262192369e-27, "unit": "kg",
     "domain": "physics", "note": None},
    {"symbol": "m_n", "name": "Neutron mass", "value": 1.67492749804e-27, "unit": "kg",
     "domain": "physics", "note": None},
    {"symbol": "u", "name": "Atomic mass unit", "value": 1.66053906660e-27, "unit": "kg",
     "domain": "chemistry", "note": "One twelfth of a carbon-12 atom."},
    {"symbol": "a_0", "name": "Bohr radius", "value": 5.29177210903e-11, "unit": "m",
     "domain": "physics", "note": "The size of a hydrogen atom."},
    {"symbol": "R_∞", "name": "Rydberg constant", "value": 10973731.568160, "unit": "1/m",
     "domain": "physics", "note": "Sets the hydrogen spectral lines."},
    {"symbol": "α", "name": "Fine-structure constant", "value": 7.2973525693e-3, "unit": "dimensionless",
     "domain": "physics", "note": "About 1/137; the strength of electromagnetism."},
    {"symbol": "σ", "name": "Stefan–Boltzmann constant", "value": 5.670374419e-8, "unit": "W/(m²·K⁴)",
     "domain": "physics", "note": "Power radiated by a black body."},
    {"symbol": "k_e", "name": "Coulomb constant", "value": 8.9875517923e9, "unit": "N·m²/C²",
     "domain": "physics", "note": "1/(4πε₀)."},
    {"symbol": "ε₀", "name": "Vacuum permittivity", "value": 8.8541878128e-12, "unit": "F/m",
     "domain": "physics", "note": None},
    {"symbol": "μ₀", "name": "Vacuum permeability", "value": 1.25663706212e-6, "unit": "N/A²",
     "domain": "physics", "note": None},
    {"symbol": "g", "name": "Standard gravity", "value": 9.80665, "unit": "m/s²",
     "domain": "physics", "note": "Exact by convention, not a measurement of your room."},
    {"symbol": "atm", "name": "Standard atmosphere", "value": 101325, "unit": "Pa",
     "domain": "physics", "note": "Defined as 760 mmHg."},
    {"symbol": "eV", "name": "Electron volt", "value": 1.602176634e-19, "unit": "J",
     "domain": "physics", "note": "Energy unit of particle physics."},
    {"symbol": "AU", "name": "Astronomical unit", "value": 1.495978707e11, "unit": "m",
     "domain": "astronomy", "note": "Earth to Sun, by definition."},
    {"symbol": "ly", "name": "Light year", "value": 9.4607304725808e15, "unit": "m",
     "domain": "astronomy", "note": "Distance light travels in a Julian year."},
    {"symbol": "pc", "name": "Parsec", "value": 3.0856775814913673e16, "unit": "m",
     "domain": "astronomy", "note": "3.26 light years; parallax of one arcsecond."},
    {"symbol": "M_☉", "name": "Solar mass", "value": 1.98892e30, "unit": "kg",
     "domain": "astronomy", "note": "333,000 Earth masses."},
    {"symbol": "M_⊕", "name": "Earth mass", "value": 5.9722e24, "unit": "kg",
     "domain": "astronomy", "note": None},
    {"symbol": "R_⊕", "name": "Earth mean radius", "value": 6371008.8, "unit": "m",
     "domain": "astronomy", "note": None},
    {"symbol": "L_☉", "name": "Solar luminosity", "value": 3.828e26, "unit": "W",
     "domain": "astronomy", "note": None},
    {"symbol": "H₀", "name": "Hubble constant", "value": 67.4, "unit": "km/(s·Mpc)",
     "domain": "astronomy", "note": "Planck 2018 value; local measurements disagree, which is the tension."},
    {"symbol": "t₀", "name": "Age of the universe", "value": 1.3787e10, "unit": "years",
     "domain": "astronomy", "note": "13.787 billion years, Planck 2018."},
    {"symbol": "l_P", "name": "Planck length", "value": 1.616255e-35, "unit": "m",
     "domain": "physics", "note": "Where known physics runs out."},
    {"symbol": "t_P", "name": "Planck time", "value": 5.391247e-44, "unit": "s",
     "domain": "physics", "note": None},
    {"symbol": "T_P", "name": "Planck temperature", "value": 1.416784e32, "unit": "K",
     "domain": "physics", "note": None},
]

_CONSTANTS_BY_SYMBOL = {c["symbol"].lower(): c for c in CONSTANTS}
_CONSTANTS_EXACT = {c["symbol"]: c for c in CONSTANTS}
_CONSTANTS_BY_NAME = {c["name"].lower(): c for c in CONSTANTS}


def all_constants() -> List[Dict[str, Any]]:
    return [dict(c) for c in CONSTANTS]


def find_constant(query: str) -> Optional[Dict[str, Any]]:
    raw = (query or "").strip().rstrip("?.")

    # Exact symbol first: G is the gravitational constant, g is standard gravity.
    if raw in _CONSTANTS_EXACT:
        return dict(_CONSTANTS_EXACT[raw])

    needle = raw.lower()
    if not needle:
        return None
    if needle in _CONSTANTS_BY_SYMBOL:
        return dict(_CONSTANTS_BY_SYMBOL[needle])
    if needle in _CONSTANTS_BY_NAME:
        return dict(_CONSTANTS_BY_NAME[needle])
    pattern = re.compile(r"\b" + re.escape(needle) + r"\b")
    for key, constant in _CONSTANTS_BY_NAME.items():
        if pattern.search(key):
            return dict(constant)
    # A longer question naming a shorter constant, e.g. "the speed of light in air".
    for key, constant in _CONSTANTS_BY_NAME.items():
        if key in needle:
            return dict(constant)
    return None


def format_constant(constant: Dict[str, Any]) -> str:
    """Say a constant the way a person writes it, with a sensible number of digits."""
    value = constant["value"]

    if abs(value) >= 1e15 or (value != 0 and abs(value) < 1e-3):
        # Powers of ten read as powers of ten; nobody says "six point oh two e twenty three".
        mantissa, exponent = f"{value:.6e}".split("e")
        text = f"{float(mantissa):g} × 10^{int(exponent)}"
    elif isinstance(value, int) or float(value).is_integer():
        text = f"{int(value):,}"
    else:
        text = f"{value:,g}"
    return f"{constant['name']} ({constant['symbol']}) is {text} {constant['unit']}."


# ─────────────────────────────────────────────────────────────────────────────
# The periodic table
# ─────────────────────────────────────────────────────────────────────────────

# (Z, symbol, name, standard atomic weight, category)
_RAW_ELEMENTS = [
    (1, "H", "Hydrogen", 1.008, "nonmetal"),
    (2, "He", "Helium", 4.0026, "noble gas"),
    (3, "Li", "Lithium", 6.94, "alkali metal"),
    (4, "Be", "Beryllium", 9.0122, "alkaline earth"),
    (5, "B", "Boron", 10.81, "metalloid"),
    (6, "C", "Carbon", 12.011, "nonmetal"),
    (7, "N", "Nitrogen", 14.007, "nonmetal"),
    (8, "O", "Oxygen", 15.999, "nonmetal"),
    (9, "F", "Fluorine", 18.998, "halogen"),
    (10, "Ne", "Neon", 20.180, "noble gas"),
    (11, "Na", "Sodium", 22.990, "alkali metal"),
    (12, "Mg", "Magnesium", 24.305, "alkaline earth"),
    (13, "Al", "Aluminium", 26.982, "post-transition"),
    (14, "Si", "Silicon", 28.085, "metalloid"),
    (15, "P", "Phosphorus", 30.974, "nonmetal"),
    (16, "S", "Sulfur", 32.06, "nonmetal"),
    (17, "Cl", "Chlorine", 35.45, "halogen"),
    (18, "Ar", "Argon", 39.948, "noble gas"),
    (19, "K", "Potassium", 39.098, "alkali metal"),
    (20, "Ca", "Calcium", 40.078, "alkaline earth"),
    (21, "Sc", "Scandium", 44.956, "transition metal"),
    (22, "Ti", "Titanium", 47.867, "transition metal"),
    (23, "V", "Vanadium", 50.942, "transition metal"),
    (24, "Cr", "Chromium", 51.996, "transition metal"),
    (25, "Mn", "Manganese", 54.938, "transition metal"),
    (26, "Fe", "Iron", 55.845, "transition metal"),
    (27, "Co", "Cobalt", 58.933, "transition metal"),
    (28, "Ni", "Nickel", 58.693, "transition metal"),
    (29, "Cu", "Copper", 63.546, "transition metal"),
    (30, "Zn", "Zinc", 65.38, "transition metal"),
    (31, "Ga", "Gallium", 69.723, "post-transition"),
    (32, "Ge", "Germanium", 72.630, "metalloid"),
    (33, "As", "Arsenic", 74.922, "metalloid"),
    (34, "Se", "Selenium", 78.971, "nonmetal"),
    (35, "Br", "Bromine", 79.904, "halogen"),
    (36, "Kr", "Krypton", 83.798, "noble gas"),
    (37, "Rb", "Rubidium", 85.468, "alkali metal"),
    (38, "Sr", "Strontium", 87.62, "alkaline earth"),
    (39, "Y", "Yttrium", 88.906, "transition metal"),
    (40, "Zr", "Zirconium", 91.224, "transition metal"),
    (41, "Nb", "Niobium", 92.906, "transition metal"),
    (42, "Mo", "Molybdenum", 95.95, "transition metal"),
    (43, "Tc", "Technetium", 98, "transition metal"),
    (44, "Ru", "Ruthenium", 101.07, "transition metal"),
    (45, "Rh", "Rhodium", 102.91, "transition metal"),
    (46, "Pd", "Palladium", 106.42, "transition metal"),
    (47, "Ag", "Silver", 107.87, "transition metal"),
    (48, "Cd", "Cadmium", 112.41, "transition metal"),
    (49, "In", "Indium", 114.82, "post-transition"),
    (50, "Sn", "Tin", 118.71, "post-transition"),
    (51, "Sb", "Antimony", 121.76, "metalloid"),
    (52, "Te", "Tellurium", 127.60, "metalloid"),
    (53, "I", "Iodine", 126.90, "halogen"),
    (54, "Xe", "Xenon", 131.29, "noble gas"),
    (55, "Cs", "Caesium", 132.91, "alkali metal"),
    (56, "Ba", "Barium", 137.33, "alkaline earth"),
    (57, "La", "Lanthanum", 138.91, "lanthanide"),
    (58, "Ce", "Cerium", 140.12, "lanthanide"),
    (59, "Pr", "Praseodymium", 140.91, "lanthanide"),
    (60, "Nd", "Neodymium", 144.24, "lanthanide"),
    (61, "Pm", "Promethium", 145, "lanthanide"),
    (62, "Sm", "Samarium", 150.36, "lanthanide"),
    (63, "Eu", "Europium", 151.96, "lanthanide"),
    (64, "Gd", "Gadolinium", 157.25, "lanthanide"),
    (65, "Tb", "Terbium", 158.93, "lanthanide"),
    (66, "Dy", "Dysprosium", 162.50, "lanthanide"),
    (67, "Ho", "Holmium", 164.93, "lanthanide"),
    (68, "Er", "Erbium", 167.26, "lanthanide"),
    (69, "Tm", "Thulium", 168.93, "lanthanide"),
    (70, "Yb", "Ytterbium", 173.05, "lanthanide"),
    (71, "Lu", "Lutetium", 174.97, "lanthanide"),
    (72, "Hf", "Hafnium", 178.49, "transition metal"),
    (73, "Ta", "Tantalum", 180.95, "transition metal"),
    (74, "W", "Tungsten", 183.84, "transition metal"),
    (75, "Re", "Rhenium", 186.21, "transition metal"),
    (76, "Os", "Osmium", 190.23, "transition metal"),
    (77, "Ir", "Iridium", 192.22, "transition metal"),
    (78, "Pt", "Platinum", 195.08, "transition metal"),
    (79, "Au", "Gold", 196.97, "transition metal"),
    (80, "Hg", "Mercury", 200.59, "transition metal"),
    (81, "Tl", "Thallium", 204.38, "post-transition"),
    (82, "Pb", "Lead", 207.2, "post-transition"),
    (83, "Bi", "Bismuth", 208.98, "post-transition"),
    (84, "Po", "Polonium", 209, "post-transition"),
    (85, "At", "Astatine", 210, "halogen"),
    (86, "Rn", "Radon", 222, "noble gas"),
    (87, "Fr", "Francium", 223, "alkali metal"),
    (88, "Ra", "Radium", 226, "alkaline earth"),
    (89, "Ac", "Actinium", 227, "actinide"),
    (90, "Th", "Thorium", 232.04, "actinide"),
    (91, "Pa", "Protactinium", 231.04, "actinide"),
    (92, "U", "Uranium", 238.03, "actinide"),
    (93, "Np", "Neptunium", 237, "actinide"),
    (94, "Pu", "Plutonium", 244, "actinide"),
    (95, "Am", "Americium", 243, "actinide"),
    (96, "Cm", "Curium", 247, "actinide"),
    (97, "Bk", "Berkelium", 247, "actinide"),
    (98, "Cf", "Californium", 251, "actinide"),
    (99, "Es", "Einsteinium", 252, "actinide"),
    (100, "Fm", "Fermium", 257, "actinide"),
    (101, "Md", "Mendelevium", 258, "actinide"),
    (102, "No", "Nobelium", 259, "actinide"),
    (103, "Lr", "Lawrencium", 266, "actinide"),
    (104, "Rf", "Rutherfordium", 267, "transition metal"),
    (105, "Db", "Dubnium", 268, "transition metal"),
    (106, "Sg", "Seaborgium", 269, "transition metal"),
    (107, "Bh", "Bohrium", 270, "transition metal"),
    (108, "Hs", "Hassium", 269, "transition metal"),
    (109, "Mt", "Meitnerium", 278, "unknown"),
    (110, "Ds", "Darmstadtium", 281, "unknown"),
    (111, "Rg", "Roentgenium", 282, "unknown"),
    (112, "Cn", "Copernicium", 285, "transition metal"),
    (113, "Nh", "Nihonium", 286, "post-transition"),
    (114, "Fl", "Flerovium", 289, "post-transition"),
    (115, "Mc", "Moscovium", 290, "post-transition"),
    (116, "Lv", "Livermorium", 293, "post-transition"),
    (117, "Ts", "Tennessine", 294, "halogen"),
    (118, "Og", "Oganesson", 294, "noble gas"),
]

ELEMENTS: List[Dict[str, Any]] = [
    {"z": z, "symbol": symbol, "name": name, "mass": mass, "category": category}
    for z, symbol, name, mass, category in _RAW_ELEMENTS
]

_BY_SYMBOL = {e["symbol"].lower(): e for e in ELEMENTS}
_BY_NAME = {e["name"].lower(): e for e in ELEMENTS}


def all_elements() -> List[Dict[str, Any]]:
    return [dict(e) for e in ELEMENTS]


def element(query: str) -> Optional[Dict[str, Any]]:
    needle = (query or "").strip().lower().rstrip("?.")
    if not needle:
        return None
    if needle in _BY_SYMBOL:
        return dict(_BY_SYMBOL[needle])
    if needle in _BY_NAME:
        return dict(_BY_NAME[needle])
    pattern = re.compile(r"\b" + re.escape(needle) + r"\b")
    for name, entry in _BY_NAME.items():
        if pattern.search(name):
            return dict(entry)
    return None


def element_by_number(z: int) -> Optional[Dict[str, Any]]:
    for entry in ELEMENTS:
        if entry["z"] == z:
            return dict(entry)
    return None


def format_element(entry: Dict[str, Any]) -> str:
    return (
        f"{entry['name']} is element {entry['z']}, symbol {entry['symbol']}, "
        f"atomic weight {entry['mass']}, a {entry['category']}."
    )


# ─────────────────────────────────────────────────────────────────────────────
# Equations
# ─────────────────────────────────────────────────────────────────────────────

EQUATIONS: List[Dict[str, str]] = [
    # Physics
    {"name": "Newton's second law", "formula": "F = m·a", "domain": "physics",
     "says": "Force equals mass times acceleration. The basis of classical mechanics."},
    {"name": "Universal gravitation", "formula": "F = G·m₁·m₂ / r²", "domain": "physics",
     "says": "Gravity weakens with the square of distance."},
    {"name": "Mass–energy equivalence", "formula": "E = m·c²", "domain": "physics",
     "says": "Mass is a form of energy, and the exchange rate is enormous."},
    {"name": "Kinetic energy", "formula": "E_k = ½·m·v²", "domain": "physics",
     "says": "Energy of motion grows with the square of speed."},
    {"name": "Momentum", "formula": "p = m·v", "domain": "physics",
     "says": "Conserved in every collision, which is why recoil exists."},
    {"name": "Work", "formula": "W = F·d·cos θ", "domain": "physics",
     "says": "Only the component of force along the motion does work."},
    {"name": "Ohm's law", "formula": "V = I·R", "domain": "physics",
     "says": "Voltage equals current times resistance."},
    {"name": "Electrical power", "formula": "P = V·I = I²·R", "domain": "physics",
     "says": "Power is voltage times current; the I² term is why cables heat up."},
    {"name": "Ideal gas law", "formula": "P·V = n·R·T", "domain": "chemistry",
     "says": "Pressure, volume and temperature of a gas are linked."},
    {"name": "First law of thermodynamics", "formula": "ΔU = Q − W", "domain": "physics",
     "says": "Energy is conserved; heat in minus work out changes internal energy."},
    {"name": "Entropy", "formula": "ΔS = Q_rev / T", "domain": "physics",
     "says": "Entropy change is heat transferred reversibly over temperature."},
    {"name": "Stefan–Boltzmann law", "formula": "P = σ·A·T⁴", "domain": "physics",
     "says": "Radiated power rises with the fourth power of temperature."},
    {"name": "Wien's displacement law", "formula": "λ_max = b / T", "domain": "physics",
     "says": "Hotter objects glow bluer. b = 2.898×10⁻³ m·K."},
    {"name": "Snell's law", "formula": "n₁·sin θ₁ = n₂·sin θ₂", "domain": "physics",
     "says": "How light bends entering a denser medium."},
    {"name": "Lens equation", "formula": "1/f = 1/d_o + 1/d_i", "domain": "physics",
     "says": "Relates focal length to object and image distance."},
    {"name": "Wave equation", "formula": "v = f·λ", "domain": "physics",
     "says": "Speed equals frequency times wavelength."},
    {"name": "de Broglie wavelength", "formula": "λ = h / p", "domain": "physics",
     "says": "Every particle has a wavelength; it matters only at small scales."},
    {"name": "Heisenberg uncertainty", "formula": "Δx·Δp ≥ ħ/2", "domain": "physics",
     "says": "Position and momentum cannot both be known exactly."},
    {"name": "Schrödinger equation", "formula": "iħ ∂ψ/∂t = Ĥψ", "domain": "physics",
     "says": "How a quantum state evolves in time."},
    {"name": "Photoelectric effect", "formula": "E = h·f − φ", "domain": "physics",
     "says": "Light ejects electrons only above a threshold frequency."},
    {"name": "Time dilation", "formula": "t' = t / √(1 − v²/c²)", "domain": "physics",
     "says": "Moving clocks run slow relative to a stationary observer."},
    {"name": "Lorentz factor", "formula": "γ = 1 / √(1 − v²/c²)", "domain": "physics",
     "says": "The factor behind every relativistic correction."},
    {"name": "Schwarzschild radius", "formula": "r_s = 2·G·M / c²", "domain": "astronomy",
     "says": "The radius of a black hole's event horizon."},
    {"name": "Kepler's third law", "formula": "T² ∝ a³", "domain": "astronomy",
     "says": "Orbital period squared scales with semi-major axis cubed."},
    {"name": "Escape velocity", "formula": "v_esc = √(2·G·M / r)", "domain": "astronomy",
     "says": "11.2 km/s for Earth."},
    {"name": "Hubble's law", "formula": "v = H₀·d", "domain": "astronomy",
     "says": "Distant galaxies recede faster; the universe is expanding."},

    # Chemistry
    {"name": "Molarity", "formula": "M = n / V", "domain": "chemistry",
     "says": "Moles of solute per litre of solution."},
    {"name": "Dilution", "formula": "C₁·V₁ = C₂·V₂", "domain": "chemistry",
     "says": "Diluting changes concentration and volume, not the amount of solute."},
    {"name": "pH", "formula": "pH = −log₁₀[H⁺]", "domain": "chemistry",
     "says": "Each unit is a tenfold change in hydrogen ion concentration."},
    {"name": "Gibbs free energy", "formula": "ΔG = ΔH − T·ΔS", "domain": "chemistry",
     "says": "Negative ΔG means the reaction can proceed on its own."},
    {"name": "Arrhenius equation", "formula": "k = A·e^(−Ea/RT)", "domain": "chemistry",
     "says": "Reaction rate rises steeply with temperature."},
    {"name": "Nernst equation", "formula": "E = E° − (RT/nF)·ln Q", "domain": "chemistry",
     "says": "Cell voltage depends on concentration, not just the chemistry."},
    {"name": "Beer–Lambert law", "formula": "A = ε·c·l", "domain": "chemistry",
     "says": "Absorbance is proportional to concentration and path length."},
    {"name": "Ideal solution", "formula": "P = x·P°", "domain": "chemistry",
     "says": "Raoult's law: vapour pressure scales with mole fraction."},
    {"name": "Half-life", "formula": "t½ = ln2 / λ", "domain": "chemistry",
     "says": "Time for half a radioactive sample to decay."},

    # Biology and ecology
    {"name": "Hardy–Weinberg", "formula": "p² + 2pq + q² = 1", "domain": "biology",
     "says": "Allele frequencies in a population with no evolutionary pressure."},
    {"name": "Photosynthesis", "formula": "6CO₂ + 6H₂O + light → C₆H₁₂O₆ + 6O₂", "domain": "biology",
     "says": "How plants turn light, water and carbon dioxide into sugar and oxygen."},
    {"name": "Cellular respiration", "formula": "C₆H₁₂O₆ + 6O₂ → 6CO₂ + 6H₂O + energy", "domain": "biology",
     "says": "The reverse of photosynthesis, releasing energy for the cell."},
    {"name": "Population growth", "formula": "dN/dt = r·N·(1 − N/K)", "domain": "ecology",
     "says": "Logistic growth: exponential until a carrying capacity K slows it."},
    {"name": "Shannon diversity", "formula": "H = −Σ p_i·ln p_i", "domain": "ecology",
     "says": "A single number for how varied an ecosystem is."},
    {"name": "Lindeman efficiency", "formula": "≈10% per trophic level", "domain": "ecology",
     "says": "Only about a tenth of energy passes up each level of a food chain."},

    # Engineering
    {"name": "Hooke's law", "formula": "F = k·x", "domain": "engineering",
     "says": "Stress is proportional to strain, up to the elastic limit."},
    {"name": "Stress", "formula": "σ = F / A", "domain": "engineering",
     "says": "Force spread over an area; the number that breaks things."},
    {"name": "Beam deflection", "formula": "δ = F·L³ / (48·E·I)", "domain": "engineering",
     "says": "A simply supported beam sags with the cube of its length."},
    {"name": "Pump power", "formula": "P = ρ·g·Q·H / η", "domain": "engineering",
     "says": "Power needed to move a fluid, divided by efficiency."},
    {"name": "Reynolds number", "formula": "Re = ρ·v·D / μ", "domain": "engineering",
     "says": "Below about 2000 flow is laminar; above 4000 it is turbulent."},
    {"name": "Transformer ratio", "formula": "V₂/V₁ = N₂/N₁", "domain": "engineering",
     "says": "Turns ratio sets the voltage ratio."},
    {"name": "Carnot efficiency", "formula": "η = 1 − T_c / T_h", "domain": "engineering",
     "says": "No heat engine can beat this, whatever its design."},
    {"name": "Heat conduction", "formula": "Q/t = k·A·ΔT / d", "domain": "engineering",
     "says": "Fourier's law: heat flow through a wall."},

    # Mathematics
    {"name": "Pythagorean theorem", "formula": "a² + b² = c²", "domain": "mathematics",
     "says": "In a right triangle the square on the hypotenuse is the sum of the squares."},
    {"name": "Quadratic formula", "formula": "x = (−b ± √(b² − 4ac)) / 2a", "domain": "mathematics",
     "says": "Solves any quadratic; the discriminant says how many real roots exist."},
    {"name": "Euler's identity", "formula": "e^(iπ) + 1 = 0", "domain": "mathematics",
     "says": "Five fundamental constants, one short equation."},
    {"name": "Area of a circle", "formula": "A = π·r²", "domain": "mathematics",
     "says": None},
    {"name": "Volume of a sphere", "formula": "V = (4/3)·π·r³", "domain": "mathematics",
     "says": None},
    {"name": "Derivative definition", "formula": "f'(x) = lim(h→0) [f(x+h) − f(x)] / h", "domain": "mathematics",
     "says": "Instantaneous rate of change."},
    {"name": "Fundamental theorem of calculus", "formula": "∫ₐᵇ f'(x)dx = f(b) − f(a)", "domain": "mathematics",
     "says": "Differentiation and integration are inverse operations."},
    {"name": "Bayes' theorem", "formula": "P(A|B) = P(B|A)·P(A) / P(B)", "domain": "statistics",
     "says": "How to update a belief when new evidence arrives."},
    {"name": "Normal distribution", "formula": "f(x) = (1/(σ√(2π)))·e^(−(x−μ)²/(2σ²))", "domain": "statistics",
     "says": "The bell curve, arising wherever many small effects add up."},
    {"name": "Standard deviation", "formula": "σ = √(Σ(x−μ)² / N)", "domain": "statistics",
     "says": "Typical distance from the mean."},
    {"name": "Compound interest", "formula": "A = P·(1 + r/n)^(n·t)", "domain": "economics",
     "says": "Growth on growth; the reason small rates matter over decades."},
    {"name": "Present value", "formula": "PV = FV / (1 + r)^t", "domain": "economics",
     "says": "What a future payment is worth today."},
    {"name": "GDP expenditure", "formula": "Y = C + I + G + (X − M)", "domain": "economics",
     "says": "Output equals consumption plus investment plus government plus net exports."},
    {"name": "Quantity theory of money", "formula": "M·V = P·Y", "domain": "economics",
     "says": "Money supply times velocity equals price level times real output."},

    # Computing
    {"name": "Shannon entropy", "formula": "H = −Σ p_i·log₂ p_i", "domain": "computing",
     "says": "The information content of a message, in bits."},
    {"name": "Amdahl's law", "formula": "S = 1 / ((1−p) + p/s)", "domain": "computing",
     "says": "The ceiling on speedup from parallelising part of a job."},
    {"name": "Nyquist rate", "formula": "f_s > 2·f_max", "domain": "computing",
     "says": "Sample above twice the highest frequency or lose information."},
]

_EQUATIONS_BY_NAME = {eq["name"].lower(): eq for eq in EQUATIONS}


def all_equations() -> List[Dict[str, str]]:
    return [dict(eq) for eq in EQUATIONS]


def find_equation(query: str) -> Optional[Dict[str, str]]:
    needle = (query or "").strip().lower().rstrip("?.")
    if not needle:
        return None
    if needle in _EQUATIONS_BY_NAME:
        return dict(_EQUATIONS_BY_NAME[needle])
    pattern = re.compile(r"\b" + re.escape(needle) + r"\b")
    for name, eq in _EQUATIONS_BY_NAME.items():
        if pattern.search(name):
            return dict(eq)
    for eq in EQUATIONS:
        if needle == eq["formula"].lower():
            return dict(eq)
    return None


def equations_in(domain_id: str) -> List[Dict[str, str]]:
    return [dict(eq) for eq in EQUATIONS if eq["domain"] == domain_id]
