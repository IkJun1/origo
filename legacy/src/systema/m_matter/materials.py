"""Material data in SI. Values are approximate teaching/reference magnitudes;
not validated constitutive laws for design or safety-critical engineering.
"""
from __future__ import annotations
from dataclasses import dataclass
from systema.units import positive

@dataclass(frozen=True)
class Material:
    name: str
    density: float         # kg/m3
    young: float           # Pa
    poisson: float
    yield_strength: float  # Pa
    tensile_strength: float # Pa
    toughness: float       # J/m2, effective fracture energy
    friction: float
    heat_capacity: float    # J/(kg K)
    conductivity: float     # W/(m K)
    emissivity: float
    electrical_conductivity: float # S/m
    hardness: float         # Pa, approximate indentation resistance
    specific_wear: float = 1e-12 # m3/J reduced-order wear coefficient
    rgb: tuple[int,int,int]=(160,150,135)
    def __post_init__(self):
        positive(self.density,'density');positive(self.heat_capacity,'heat capacity')
        if not 0<=self.poisson<0.5:raise ValueError('invalid Poisson ratio')
        if self.toughness<0 or self.hardness<0:raise ValueError('invalid material toughness/hardness')

CATALOG={
 'granite':Material('granite',2700,55e9,.22,110e6,7e6,120,0.65,790,2.8,.85,1e-8,6e9,2e-12,(125,125,135)),
 'flint':Material('flint',2600,70e9,.20,160e6,9e6,80,.70,740,1.4,.90,1e-9,7e9,1e-12,(90,100,110)),
 'limestone':Material('limestone',2400,30e9,.25,50e6,4e6,50,.65,900,1.3,.90,1e-8,2.8e9,5e-12,(205,201,171)),
 'wood':Material('wood',600,9e9,.35,45e6,35e6,200,.50,1700,.15,.85,1e-13,150e6,3e-11,(136,87,42)),
 'bone':Material('bone',1800,15e9,.30,100e6,75e6,400,.60,1300,.4,.9,1e-6,0.8e9,3e-11,(227,218,175)),
 'clay':Material('clay',1700,7e6,.38,0.5e6,0.08e6,200,.7,920,.6,.9,1e-9,4e6,2e-9,(167,107,70)),
 'ceramic':Material('ceramic',2100,30e9,.23,80e6,5e6,60,.55,850,1.2,.9,1e-12,3e9,2e-12,(193,134,95)),
 'iron':Material('iron',7874,200e9,.29,250e6,300e6,20e3,.65,449,80,.70,1e7,3e9,1e-12,(132,143,151)),
 'copper':Material('copper',8960,130e9,.34,70e6,210e6,45e3,.58,385,401,.65,5.9e7,0.9e9,2e-12,(191,105,63)),
 'charcoal':Material('charcoal',350,1e9,.2,2e6,1e6,20,.5,1000,.08,.9,100,15e6,1e-10,(32,31,30)),
 'glass':Material('glass',2500,70e9,.22,60e6,45e6,6,.55,840,1.1,.85,1e-12,5e9,1e-12,(153,200,198)),
 'soil':Material('soil',1400,3e7,.3,.03e6,.005e6,8,.7,900,.7,.93,1e-4,2e6,1e-9,(98,69,48)),
 'sand':Material('sand',1600,2e7,.3,.005e6,.001e6,5,.65,830,.4,.9,1e-7,1e6,5e-9,(205,177,113)),
 'ice':Material('ice',917,9e9,.33,5e6,1e6,10,.1,2100,2.2,.97,1e-6,15e6,2e-11,(176,223,244)),
 'flesh':Material('flesh',1050,1e5,.47,0.05e6,0.05e6,50,.65,3470,.5,.96,.25,3e4,1e-9,(179,102,93)),
 # The following magnitudes are preliminary stand-ins, not a verified materials database.
 'basalt':Material('basalt',2900,65e9,.23,150e6,12e6,90,.7,840,1.7,.92,1e-7,6.5e9,2e-12,(70,73,76)),
 'sandstone':Material('sandstone',2200,18e9,.23,40e6,3e6,40,.7,900,1.9,.91,1e-8,2.0e9,6e-12,(192,155,111)),
 'slate':Material('slate',2750,55e9,.23,90e6,8e6,65,.6,760,2.0,.9,1e-8,5e9,2e-12,(84,89,99)),
 'quartz':Material('quartz',2650,75e9,.17,130e6,9e6,50,.7,740,7.0,.9,1e-10,12e9,1e-12,(209,209,193)),
 'marble':Material('marble',2650,50e9,.25,75e6,5e6,40,.6,860,2.7,.93,1e-10,3e9,5e-12,(225,223,210)),
 'chalk':Material('chalk',1600,3e9,.22,6e6,.5e6,20,.65,850,.6,.95,1e-10,.4e9,8e-11,(228,224,198)),
 'gravel':Material('gravel',1800,1e8,.30,.1e6,.005e6,10,.7,830,.5,.85,1e-7,2e7,2e-9,(135,135,127)),
 'peat':Material('peat',400,4e6,.35,.15e6,.02e6,20,.9,1600,.1,.95,1e-9,1e6,5e-9,(61,51,37)),
 'oak':Material('oak',750,12e9,.35,50e6,45e6,220,.65,1700,.17,.88,1e-13,180e6,2e-11,(120,75,40)),
 'pine':Material('pine',500,8e9,.33,30e6,25e6,160,.5,1500,.12,.85,1e-13,110e6,4e-11,(171,122,67)),
 'bamboo':Material('bamboo',700,14e9,.33,60e6,80e6,350,.5,1700,.18,.85,1e-13,160e6,2e-11,(179,151,76)),
 'straw':Material('straw',140,.5e9,.3,4e6,2e6,10,.7,1500,.07,.9,1e-13,4e6,2e-10,(215,183,91)),
 'wool':Material('wool',1300,.07e9,.4,6e6,10e6,100,.7,1350,.04,.9,1e-12,3e6,3e-10,(223,214,180)),
 'leather':Material('leather',900,.2e9,.4,10e6,20e6,600,.8,1600,.14,.9,1e-10,25e6,2e-10,(137,96,67)),
 'linen':Material('linen',1200,5e9,.35,30e6,50e6,300,.6,1300,.10,.9,1e-12,30e6,4e-11,(229,220,185)),
 'steel':Material('steel',7850,210e9,.30,400e6,550e6,40e3,.7,470,48,.70,6e6,4e9,1e-12,(139,154,165)),
 'tin':Material('tin',7310,50e9,.36,12e6,25e6,30e3,.5,227,67,.6,9.1e6,.15e9,3e-12,(180,181,181)),
 'bronze':Material('bronze',8800,110e9,.34,230e6,300e6,45e3,.63,380,60,.65,1.5e7,1.5e9,2e-12,(146,99,56)),
 'gold':Material('gold',19300,79e9,.42,100e6,130e6,55e3,.55,129,317,.5,4.1e7,.25e9,2e-12,(217,174,42)),
 'silver':Material('silver',10490,83e9,.37,55e6,170e6,55e3,.56,235,429,.5,6.3e7,.25e9,2e-12,(196,202,205)),
 'aluminum':Material('aluminum',2700,69e9,.33,100e6,200e6,30e3,.5,900,237,.48,3.5e7,.3e9,2e-12,(188,198,205)),
 'lead':Material('lead',11340,16e9,.44,12e6,18e6,20e3,.55,130,35,.5,4.8e6,.08e9,5e-12,(98,108,119)),
 'brick':Material('brick',1900,18e9,.25,35e6,3e6,35,.7,850,.7,.92,1e-10,1e9,5e-12,(172,81,58)),
 'mortar':Material('mortar',2000,12e9,.25,15e6,1.3e6,50,.75,890,.9,.89,1e-10,.5e9,1e-11,(179,175,155)),
 'char':Material('char',370,1e9,.24,3e6,1e6,15,.55,950,.07,.94,10,15e6,1e-10,(39,37,35)),
 'ash':Material('ash',500,1e6,.30,.04e6,.01e6,5,.85,800,.15,.9,1e-5,1e5,2e-8,(124,122,119)),
 'snow':Material('snow',300,3e6,.3,.03e6,.01e6,6,.5,2000,.2,.96,1e-6,.5e6,1e-10,(240,246,249)),
 'rubber':Material('rubber',1100,.005e9,.49,5e6,15e6,400,.9,2000,.13,.95,1e-14,8e6,5e-11,(54,56,59)),
 'chitin':Material('chitin',1400,6e9,.3,40e6,55e6,300,.55,1500,.3,.9,1e-9,100e6,1e-10,(169,127,84)),
 'shell':Material('shell',2500,50e9,.24,80e6,20e6,250,.65,850,1.5,.9,1e-8,2e9,3e-12,(214,199,174)),
}

def get_material(name:str)->Material:
    try:return CATALOG[name]
    except KeyError: raise ValueError(f'unknown material {name}; options: {list(CATALOG)}') from None


# ---------------------------------------------------------------------------
# Property records: unit, provenance, uncertainty and validity range (M01).
# CATALOG floats above are the nominal values; records describe what they mean.
# ---------------------------------------------------------------------------
from dataclasses import fields
import math
import numpy as np

UNITS = {
    'density': 'kg/m^3', 'young': 'Pa', 'poisson': '1', 'yield_strength': 'Pa',
    'tensile_strength': 'Pa', 'toughness': 'J/m^2', 'friction': '1',
    'heat_capacity': 'J/(kg*K)', 'conductivity': 'W/(m*K)', 'emissivity': '1',
    'electrical_conductivity': 'S/m', 'hardness': 'Pa', 'specific_wear': 'm^3/J',
}
STATUSES = ('reference', 'approximate', 'unsourced')
# Nominal ambient conditions assumed by every unsourced catalog value.
NOMINAL_TEMPERATURE_K = (273.15, 313.15)
NOMINAL_PRESSURE_PA = (9.0e4, 1.1e5)
# Properties of these materials depend on water content; catalog values have no moisture basis.
MOISTURE_SENSITIVE = frozenset({
    'wood', 'oak', 'pine', 'bamboo', 'straw', 'wool', 'leather', 'linen', 'clay', 'soil',
    'sand', 'gravel', 'peat', 'mortar', 'brick', 'bone', 'flesh', 'chitin', 'shell',
    'charcoal', 'char', 'ash', 'snow'})
# Direction-dependent materials; catalog values are not resolved by direction.
ANISOTROPIC = frozenset({'wood', 'oak', 'pine', 'bamboo', 'straw', 'linen', 'slate',
                         'bone', 'shell', 'chitin'})


class MaterialRangeError(ValueError):
    """A property was requested outside the conditions its record is valid for."""


@dataclass(frozen=True)
class PropertyRecord:
    value: float
    unit: str
    status: str                       # one of STATUSES
    source: str | None
    relative_uncertainty: float | None   # None: unknown
    temperature_k: tuple[float, float] = NOMINAL_TEMPERATURE_K
    pressure_pa: tuple[float, float] = NOMINAL_PRESSURE_PA
    moisture_fraction: tuple[float, float] | None = None   # None: no moisture basis
    direction_resolved: bool = False


@dataclass(frozen=True)
class PropertyValue:
    material: str
    name: str
    value: float
    unit: str
    status: str
    source: str | None
    relative_uncertainty: float | None
    in_range: bool
    reasons: tuple[str, ...]


# Literature values near room temperature (secondary compilation pages checked
# 2026-11-11). A catalog value is marked 'reference' only if it lies within the
# band of the source value; the band is our acceptance tolerance, fixed before
# comparison, not the source's measurement uncertainty.
REFERENCE_SOURCES = {
    'density': "J.A. Dean (ed.), Lange's Handbook of Chemistry, 15th ed. (1999), near room "
               "temperature; via Wikipedia 'Densities of the elements (data page)'",
    'conductivity': 'C.Y. Ho, R.W. Powell, P.E. Liley, J. Phys. Chem. Ref. Data 3, Suppl. 1 '
                    "(1974), 300 K; via Wikipedia 'Thermal conductivities of the elements (data page)'",
    'heat_capacity': 'D.R. Lide (ed.), CRC Handbook of Chemistry and Physics, 84th ed. (2003), '
                     "Sec. 4, 25 C; via Wikipedia 'Heat capacities of the elements (data page)'",
    'electrical_conductivity': 'R.A. Serway, Principles of Physics, 2nd ed. (1998); Cu: Matula (1979); '
                               "20 C; via Wikipedia 'Electrical resistivity and conductivity'",
    'young': 'CRC Handbook of Chemistry and Physics, room temperature; '
             "via Wikipedia 'Elastic properties of the elements (data page)'",
}
REFERENCE_BAND = {'density': .01, 'conductivity': .05, 'heat_capacity': .03,
                  'electrical_conductivity': .10, 'young': .10}
REFERENCE_VALUES = {   # pure polycrystalline elements, SI units
    'silver': dict(density=10490., conductivity=429., heat_capacity=235.,
                   electrical_conductivity=63.0e6, young=83e9),
    'copper': dict(density=8960., conductivity=401., heat_capacity=385.,
                   electrical_conductivity=59.6e6, young=130e9),
    'gold': dict(density=19300., conductivity=318., heat_capacity=129.,
                 electrical_conductivity=41.1e6, young=78e9),
    'aluminum': dict(density=2700., conductivity=237., heat_capacity=897.,
                     electrical_conductivity=35.5e6, young=70e9),
    'iron': dict(density=7860., conductivity=80.4, heat_capacity=449.,
                 electrical_conductivity=10.3e6, young=211e9),
    'tin': dict(density=7265., conductivity=66.8, heat_capacity=228., young=50e9),  # white tin
    'lead': dict(density=11340., conductivity=35.3, heat_capacity=129.,
                 electrical_conductivity=4.55e6, young=16e9),
}


def _catalog_records():
    records = {}
    for name, material in CATALOG.items():
        records[name] = {}
        for key, unit in UNITS.items():
            value = float(getattr(material, key))
            source_value = REFERENCE_VALUES.get(name, {}).get(key)
            if source_value is None:
                records[name][key] = PropertyRecord(value, unit, 'unsourced', None, None)
                continue
            band = REFERENCE_BAND[key]
            if abs(value - source_value) > band * source_value:
                raise ValueError(f'{name}.{key}={value} disagrees with reference {source_value}')
            records[name][key] = PropertyRecord(value, unit, 'reference',
                                                REFERENCE_SOURCES[key], band)
    return records


RECORDS = _catalog_records()
assert set(UNITS) == {f.name for f in fields(Material)} - {'name', 'rgb'}


def _condition(value, label):
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f'{label} must be a number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f'{label} must be finite')
    return value


def material_property(material, name, *, temperature_k=None, pressure_pa=None,
                      moisture_fraction=None, direction=None, strict=True):
    """Look up one property under stated conditions.

    Out-of-range conditions raise MaterialRangeError when strict, otherwise the
    value is returned with ``in_range=False`` and the reasons. Unstated
    conditions mean the record's nominal conditions.
    """
    if material not in RECORDS:
        raise ValueError(f'unknown material {material}')
    if name not in UNITS:
        raise ValueError(f'unknown material property {name}')
    record = RECORDS[material][name]
    reasons = []
    t = _condition(temperature_k, 'temperature')
    p = _condition(pressure_pa, 'pressure')
    w = _condition(moisture_fraction, 'moisture fraction')
    if t is not None and t <= 0:
        raise ValueError('temperature must be positive kelvin')
    if p is not None and p < 0:
        raise ValueError('pressure must be nonnegative')
    if w is not None and not 0 <= w <= 1:
        raise ValueError('moisture fraction must lie in [0, 1]')
    if t is not None and not record.temperature_k[0] <= t <= record.temperature_k[1]:
        reasons.append(f'temperature {t} K outside {record.temperature_k}')
    if p is not None and not record.pressure_pa[0] <= p <= record.pressure_pa[1]:
        reasons.append(f'pressure {p} Pa outside {record.pressure_pa}')
    if w is not None and material in MOISTURE_SENSITIVE:
        if record.moisture_fraction is None:
            reasons.append('value has no moisture basis')
        elif not record.moisture_fraction[0] <= w <= record.moisture_fraction[1]:
            reasons.append(f'moisture {w} outside {record.moisture_fraction}')
    if direction is not None:
        d = np.asarray(direction, dtype=float)
        if d.shape != (3,) or not np.isfinite(d).all() or np.linalg.norm(d) < 1e-12:
            raise ValueError('direction must be a finite nonzero 3-vector')
        if material in ANISOTROPIC and not record.direction_resolved:
            reasons.append('anisotropic value is not resolved by direction')
    if reasons and strict:
        raise MaterialRangeError(f'{material}.{name}: ' + '; '.join(reasons))
    return PropertyValue(material, name, record.value, record.unit, record.status, record.source,
                         record.relative_uncertainty, not reasons, tuple(reasons))


# ---------------------------------------------------------------------------
# Material-pair contact coefficients used by every rigid contact path (K01).
# ---------------------------------------------------------------------------
FRICTION_SOURCE = ("Wikipedia 'Friction' coefficient table, dry & clean kinetic column, citing "
                   "'Friction Factors', Barrett (1990) and The Engineering Toolbox; checked "
                   "2026-11-11. Band = half-width of the quoted range or an assigned 20 %.")
TILT_FRICTION_SOURCE = ("Rabat et al. (2022) Bull. Eng. Geol. Environ. 81:223, Table 1: tilt-test basic "
                        "friction angle of dry saw-cut same-rock surfaces at low normal stress (Patton 1966, "
                        "Coulson 1972, Ulusay & Karakul 2016, Zhang et al. 2018, Kim & Jeon 2019); "
                        "mu = mid-range of tan(phi_b) over all dry values, band = half-range. Onset (static) "
                        "friction used as the single Coulomb coefficient; checked 2026-11-11.")
WOOD_FAMILY = ('wood', 'oak', 'pine')
METALS = ('iron', 'steel', 'copper', 'bronze', 'tin', 'gold', 'silver', 'aluminum', 'lead')
_FRICTION_ROWS = (   # (materials A, materials B, kinetic coefficient, relative band)
    (('aluminum',), ('steel',), .47, .20),
    (('copper',), ('glass',), .53, .20),
    (('glass',), ('glass',), .40, .20),
    (('steel',), ('steel',), .52, .20),            # quoted 0.42-0.62
    (WOOD_FAMILY, WOOD_FAMILY, .40, .20),          # quoted 0.32-0.48
    (WOOD_FAMILY, METALS, .49, .20),
)
TILT_ANGLES_DEG = {   # dry basic friction angle range over every study in the source table
    'granite': (22.5, 36.1), 'basalt': (30.9, 38.), 'sandstone': (26., 35.), 'limestone': (25.9, 40.)}


def _tilt_row(low_deg, high_deg):
    low, high = math.tan(math.radians(low_deg)), math.tan(math.radians(high_deg))
    return (low + high)/2, (high - low)/(high + low), TILT_FRICTION_SOURCE


FRICTION_PAIRS = {frozenset((a, b)): (mu, band, FRICTION_SOURCE)
                  for group_a, group_b, mu, band in _FRICTION_ROWS
                  for a in group_a for b in group_b}
FRICTION_PAIRS.update({frozenset((rock,)): _tilt_row(*angles) for rock, angles in TILT_ANGLES_DEG.items()})
RESTITUTION_PAIRS = {   # pair -> (e, relative band, source)
    frozenset(('granite',)): (.83, .06/.83, "Durda et al. (2011) Icarus 211:849-855: 66 normal-incidence "
                              "impacts of 1-m granite spheres at up to 1.5 m/s, e = 0.83 +/- 0.06, no clear "
                              "speed trend, same range as 1-cm granite spheres (Imre et al. 2008). Valid up "
                              "to 1.5 m/s; no data above."),
}
# shortcut: no restitution source for any other pair; one nominal value for all of them.
# Replace pair by pair as measured data (with its speed range) is checked.
DEFAULT_RESTITUTION = .12


@dataclass(frozen=True)
class ContactCoefficients:
    friction: float          # Coulomb coefficient used by impulse solvers
    restitution: float       # Newton normal restitution
    friction_status: str
    friction_source: str | None
    friction_relative_uncertainty: float | None
    restitution_status: str
    restitution_source: str | None = None
    restitution_relative_uncertainty: float | None = None


def own_contact_values(material: str) -> tuple[float, float]:
    """A material's friction and restitution against itself (cited same-material row, else nominal)."""
    friction = FRICTION_PAIRS.get(frozenset((material,)))
    restitution = RESTITUTION_PAIRS.get(frozenset((material,)))
    return (get_material(material).friction if friction is None else friction[0],
            DEFAULT_RESTITUTION if restitution is None else restitution[0])


def contact_coefficients(material_a: str, material_b: str) -> ContactCoefficients:
    """Friction and restitution for a material pair; unlisted pairs are unsourced.

    An unlisted pair takes the smaller of the two own values, the same rule Chrono's
    default material composition uses, so CPU and native contacts agree.
    """
    (mu_a, e_a), (mu_b, e_b) = own_contact_values(material_a), own_contact_values(material_b)
    pair = frozenset((material_a, material_b))
    friction = FRICTION_PAIRS.get(pair)
    restitution = RESTITUTION_PAIRS.get(pair)
    mu, mu_status, mu_band, mu_source = ((min(mu_a, mu_b), 'unsourced', None, None) if friction is None
                                         else (friction[0], 'reference', friction[1], friction[2]))
    e, e_status, e_band, e_source = ((min(e_a, e_b), 'unsourced', None, None) if restitution is None
                                     else (restitution[0], 'reference', restitution[1], restitution[2]))
    return ContactCoefficients(mu, e, mu_status, mu_source, mu_band, e_status, e_source, e_band)
