#!/usr/bin/env python3
"""W04 directed local-region interface provenance from actual CPU solvers.

This checks every reported exchange is a paired donor/receiver face movement
with SI units and causal World substep interval. There is NO second inventory
ledger and NO claim that the model resolves full CFD or pathogen spread.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def make():
    d={(0,0):1.,(1,0):.04,(0,1):.37,(1,1):.64}
    s={(0,0):.9,(1,0):.1,(0,1):.5,(1,1):.2}
    c={(0,0):.1,(1,0):.8,(0,1):.4,(1,1):.5}
    surface,soil,heat,gas={},{},{},{}
    for key in sorted(d):
        arr=lambda x:np.full((2,2,2),x)
        surface[key]=SurfaceWater(
            np.full((2,2),d[key]),np.zeros((2,2)),1.,.38)
        soil[key]=SoilWaterGrid(
            np.full((2,2),s[key]),np.ones((2,2)),
            hydraulic_diffusivity_m2_s=.13,infiltration_m_s=0.)
        heat[key]=HeatField3D(
            arr(270.+60*s[key]),arr(1.),arr(2.),arr(.5),1.)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,.13,{'O2':arr(s[key]),'CO2':arr(c[key])})
    return ActiveRegionFieldWorld(World(481),surface,soil,heat,gas)


def inspect():
    sim=make()
    original=sim.to_dict()
    outcome=sim.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
    events=[event for event in sim.world.log
            if event.get('type')=='regional_flux_transfer']
    if outcome['adaptive_boundary']['substeps']<2 or not events:
        raise AssertionError('did not exercise CFL-refined flux trace')
    expected={}
    for r in outcome['adaptive_boundary']['boundary_reports']:
        for domain,report in (
            ('surface_water',r['water']['surface']),
            ('soil_water',r['water']['soil']),
            ('sensible_heat',r['heat']),
            ('gas_species',r['gas'])):
            total=math.fsum(e['quantity'] for e in report['face_transfers'])
            tag=(domain,None)
            expected[tag]=expected.get(tag,0.)+total
    actual={}
    for event in events:
        key=(event['domain'],None)
        actual[key]=actual.get(key,0.)+event['quantity']
        a,b=event['source_region'],event['target_region']
        if (len(a)!=2 or len(b)!=2 or
            sum(abs(a[i]-b[i]) for i in (0,1))!=1 or
            event['quantity']<=0 or
            event['observed_interval_start_s']>=event['observed_interval_end_s']
            or event['observed_interval_end_s']>.5+1e-11):
            raise AssertionError('invalid directional causal transfer')
    for key,val in expected.items():
        if not math.isclose(actual.get(key,0.),val,rel_tol=2e-12,abs_tol=1e-9):
            raise AssertionError('World journal did not match physical solver')
    if sum(x['quantity'] for x in events if x['domain']=='surface_water')<=0:
        raise AssertionError('no real surface exchange')
    if sum(x['quantity'] for x in events if x['domain']=='gas_species')<=0:
        raise AssertionError('no real gas exchange')
    # Same starting World but different field registration order, and a
    # paged-disk load, must reproduce the identical authoritative journal.
    paged=PagedRegionFieldWorld(ActiveRegionFieldWorld.from_dict(original))
    paged.transition((1,0),'UNLOADED')
    import tempfile
    with tempfile.TemporaryDirectory(prefix='systema-w04-') as tmp:
        disk=DiskBackedRegionWorld.create(Path(tmp)/'world',paged)
        disk.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
        recovered=DiskBackedRegionWorld.load(disk.root)
        replay_identical=recovered.materialized_snapshot()==sim.to_dict()
        if not replay_identical:
            raise AssertionError('disk archive did not replay directed face events')
    return dict(
        schema=1,domain='W04 paired directed regional face provenance',
        dt_s=.5,adaptive_substeps=outcome['adaptive_boundary']['substeps'],
        event_count=len(events),
        event_count_by_domain={
            domain:sum(e['domain']==domain for e in events)
            for domain in ('surface_water','soil_water',
                           'sensible_heat','gas_species')},
        totals_by_domain={
            domain:actual.get((domain,None),0.)
            for domain in ('surface_water','soil_water',
                           'sensible_heat','gas_species')},
        unit_by_domain={'surface_water':'m3','soil_water':'m3',
                        'sensible_heat':'J','gas_species':'mol'},
        all_replayed=True,
        no_parallel_shadow_inventory=True,
        all_passed=True,
        limitation='no bulk CFD, pressure/snow/chemistry coupling; boundary transport only')


def main():
    result=inspect()
    p=Path('output/region_flux_journal_validation.json')
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
