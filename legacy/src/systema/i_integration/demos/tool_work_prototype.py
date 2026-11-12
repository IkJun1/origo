"""Physical-world object alteration demonstration with mass and sensory audits.

A fixed wood workpiece is carved with finite proxy work. Voxels actually
disappear, the original body's mass/inertia and debris inventory update,
and the same change appears in RGB and coupled-system checkpoints.
"""
from __future__ import annotations
from pathlib import Path
import json
import math
import numpy as np
from PIL import Image

from systema.i_integration.prototype import create_living_prototype
from systema.connections.coupling import CoupledSimulator
from systema.o_optics.optics import Camera
from systema.i_integration.interfaces import BodyPort
from systema.connections.transaction import closed_budgets,check_closed_budgets


def workpiece_face_point(solid, *, toward_y_negative=True):
    """Pick an actually occupied, camera-facing cell near the center of a face."""
    points=solid.positions()
    if not len(points):
        raise ValueError('cannot operate on an empty workpiece')
    yface=float(points[:,1].min() if toward_y_negative else points[:,1].max())
    face=np.flatnonzero(np.abs(points[:,1]-yface)<solid.pitch*.1)
    if not len(face):
        raise ValueError('no exposed workpiece face')
    center=(points[face,0].min()+points[face,0].max())*.5
    zcenter=(points[face,2].min()+points[face,2].max())*.5
    selected=face[np.argmin((points[face,0]-center)**2+
                             (points[face,2]-zcenter)**2)]
    return points[selected].copy()


def run_tool_work(out,*,seed=42,steps=8,dt=.02,work_j=1e8):
    """Produce actual RGB, diagnostics, world event and a restartable save."""
    if type(steps) is not int or not 1<=steps<=200:
        raise ValueError('tool-work steps must be 1..200')
    if not math.isfinite(float(dt)) or not 0<float(dt)<=.05:
        raise ValueError('invalid tool-work timestep')
    if not math.isfinite(float(work_j)) or not 0<float(work_j)<=5e8:
        raise ValueError('invalid finite tool-work proxy budget')
    sim=create_living_prototype(seed)
    w=sim.world
    log=w.mechanics.bodies['log']
    center=log.position.copy()
    cam=Camera((center[0],center[1]-2.0,center[2]+.4),
               (center[0],center[1],center[2]),
               width=200,height=140)
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    def render():
        return cam.render(w.mechanics.bodies.values(),
                          w.mechanics.ground_z,terrain=w.terrain,
                          geometry=w.geometry)
    before_image=render()
    Image.fromarray(before_image).save(out/'tool_before.png')
    initial_water_carbon=closed_budgets(sim)
    initial_log_mass=w.geometry['log'].mass
    debris_prior=w.debris.get('wood',{}).get('mass_kg',0.)
    face=workpiece_face_point(w.geometry['log'])
    # Tool material hardness and wood's reference wear coefficient limit
    # which occupied cells can be removed. This is a proxy, not calibrated
    # real-world wood cutting energy.
    removed=w.engrave('log',face,.095,float(work_j),'flint')
    if removed<=0:
        raise AssertionError('the work budget removed no material')
    remaining=w.geometry['log'].mass
    debris_after=w.debris.get('wood',{}).get('mass_kg',0.)
    if not math.isclose(initial_log_mass,remaining+removed,
                        rel_tol=1e-10,abs_tol=1e-10):
        raise AssertionError('solid voxel work lost body mass')
    if not math.isclose(debris_after-debris_prior,removed,
                        rel_tol=1e-10,abs_tol=1e-10):
        raise AssertionError('removed material did not enter debris owner')
    after_image=render()
    Image.fromarray(after_image).save(out/'tool_after.png')
    changes=int(np.count_nonzero(np.any(before_image!=after_image,axis=2)))
    if not changes:
        raise AssertionError('real voxel manipulation was invisible to RGB camera')
    # A sound source is a distinct event with a finite-speed wave to receiver.
    w.emit(tuple(center),520.,.4,.5)
    candidate=sim.transactional_advance(steps*dt,dt=dt,max_steps=steps)
    check_closed_budgets(initial_water_carbon,closed_budgets(candidate))
    listener=BodyPort(candidate.world,'observer')
    audio=listener.observe(cam,audio_duration=.03,
                           audio_sample_rate=8000).audio_pressure_pa
    peak=float(np.max(np.abs(audio)))
    if not peak>0:
        raise AssertionError('tool source produced no finite-speed audio signal')
    candidate.save(out/'tool_checkpoint.json')
    reread=CoupledSimulator.load(out/'tool_checkpoint.json')
    if candidate.to_dict()!=reread.to_dict():
        raise AssertionError('carved physics geometry did not survive checkpoint')
    report=dict(kind='tool_work_prototype',seed=seed,steps=steps,dt_s=dt,
                removed_wood_mass_kg=float(removed),
                original_wood_mass_kg=float(initial_log_mass),
                remaining_wood_mass_kg=float(remaining),
                debris_wood_mass_kg=float(debris_after),
                rgb_changed_pixels=changes,
                listener_audio_peak_pa=peak,
                water_balance_error_m3=(closed_budgets(candidate)['water_m3']
                                          -initial_water_carbon['water_m3']),
                carbon_balance_error_kg=(closed_budgets(candidate)['carbon_kg']
                                           -initial_water_carbon['carbon_kg']),
                deterministic_restart=True,
                files=['tool_before.png','tool_after.png','tool_checkpoint.json'],
                caveat='work/impact and acoustic emission are explicit proxies, not calibrated tests')
    (out/'tool_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),
                                         encoding='utf-8')
    return report
