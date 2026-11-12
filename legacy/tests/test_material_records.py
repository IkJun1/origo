"""M01: every material property carries unit, provenance, uncertainty and validity."""
import math

import numpy as np
import pytest

from systema.m_matter.materials import (ANISOTROPIC, CATALOG, MOISTURE_SENSITIVE, RECORDS, STATUSES,
                               UNITS, MaterialRangeError, material_property)

# Plausible magnitude bounds per property in SI; a value outside means a unit slip
# (e.g. g/cm^3 instead of kg/m^3, MPa instead of Pa).
PLAUSIBLE = {
    'density': (50., 25e3), 'young': (1e4, 1.2e12), 'poisson': (0., .5),
    'yield_strength': (1e3, 5e9), 'tensile_strength': (1e3, 5e9), 'toughness': (.1, 1e6),
    'friction': (0., 2.), 'heat_capacity': (50., 5e3), 'conductivity': (.01, 500.),
    'emissivity': (0., 1.), 'electrical_conductivity': (1e-16, 1e8), 'hardness': (1e3, 1e11),
    'specific_wear': (1e-15, 1e-6),
}


def test_every_property_has_unit_status_and_consistent_provenance():
    assert set(PLAUSIBLE) == set(UNITS)
    assert MOISTURE_SENSITIVE <= set(CATALOG) and ANISOTROPIC <= set(CATALOG)
    assert set(RECORDS) == set(CATALOG)
    for material, records in RECORDS.items():
        assert set(records) == set(UNITS), material
        for name, record in records.items():
            assert record.unit == UNITS[name] and record.status in STATUSES
            assert record.value == getattr(CATALOG[material], name)
            if record.status == 'reference':
                assert record.source and record.relative_uncertainty is not None, (material, name)
            if record.status == 'unsourced':
                assert record.source is None, (material, name)
            lo, hi = record.temperature_k
            assert 0 < lo <= hi and record.pressure_pa[0] <= record.pressure_pa[1]


def test_catalog_magnitudes_are_consistent_with_si_units():
    for material, records in RECORDS.items():
        for name, record in records.items():
            lo, hi = PLAUSIBLE[name]
            assert math.isfinite(record.value) and lo <= record.value <= hi, (material, name, record.value)


def test_in_range_lookup_returns_catalog_value_and_provenance():
    result = material_property('granite', 'density', temperature_k=293.15, pressure_pa=101325.)
    assert result.value == CATALOG['granite'].density and result.unit == 'kg/m^3'
    assert result.in_range and result.reasons == () and result.status == 'unsourced'
    assert material_property('granite', 'density').in_range   # unstated = nominal


@pytest.mark.parametrize('conditions', [dict(temperature_k=1200.), dict(temperature_k=200.),
                                        dict(pressure_pa=5e6)])
def test_out_of_range_conditions_are_rejected_or_flagged(conditions):
    with pytest.raises(MaterialRangeError):
        material_property('iron', 'conductivity', **conditions)
    flagged = material_property('iron', 'conductivity', strict=False, **conditions)
    assert not flagged.in_range and flagged.reasons
    assert flagged.value == CATALOG['iron'].conductivity


def test_moisture_basis_is_required_only_for_moisture_sensitive_materials():
    with pytest.raises(MaterialRangeError, match='moisture'):
        material_property('oak', 'young', moisture_fraction=.12)
    assert material_property('iron', 'young', moisture_fraction=.12).in_range
    assert material_property('oak', 'young').in_range


def test_direction_requires_a_direction_resolved_record_for_anisotropic_materials():
    with pytest.raises(MaterialRangeError, match='anisotropic'):
        material_property('pine', 'young', direction=(1, 0, 0))
    assert material_property('granite', 'young', direction=(0, 0, 1)).in_range


@pytest.mark.parametrize('call', [
    lambda: material_property('unobtainium', 'density'),
    lambda: material_property('iron', 'colour'),
    lambda: material_property('iron', 'density', temperature_k=math.nan),
    lambda: material_property('iron', 'density', temperature_k=-1.),
    lambda: material_property('iron', 'density', temperature_k=True),
    lambda: material_property('iron', 'density', pressure_pa=-1.),
    lambda: material_property('oak', 'density', moisture_fraction=1.5),
    lambda: material_property('iron', 'density', direction=(0, 0, 0)),
    lambda: material_property('iron', 'density', direction=(np.inf, 0, 0)),
])
def test_invalid_queries_are_rejected(call):
    with pytest.raises(ValueError):
        call()


def test_reference_records_agree_with_cited_literature_within_fixed_bands():
    from systema.m_matter.materials import REFERENCE_BAND, REFERENCE_SOURCES, REFERENCE_VALUES
    assert set(REFERENCE_BAND) == set(REFERENCE_SOURCES)
    count = 0
    for material, values in REFERENCE_VALUES.items():
        for name, source_value in values.items():
            record = RECORDS[material][name]
            assert record.status == 'reference' and record.source == REFERENCE_SOURCES[name]
            assert record.relative_uncertainty == REFERENCE_BAND[name]
            assert abs(record.value / source_value - 1.) <= REFERENCE_BAND[name], (material, name)
            count += 1
    assert count == 34                                    # 7 metals x 5 properties, minus tin conductivity
    assert RECORDS['tin']['electrical_conductivity'].status == 'unsourced'
    assert sum(r.status == 'reference' for m in RECORDS.values() for r in m.values()) == count


def test_catalog_value_outside_its_reference_band_cannot_be_marked_reference(monkeypatch):
    from systema.m_matter import materials
    monkeypatch.setitem(materials.REFERENCE_VALUES, 'granite', {'density': 3500.})
    with pytest.raises(ValueError, match='disagrees'):
        materials._catalog_records()
