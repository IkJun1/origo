from __future__ import annotations
import argparse,json,time,platform
from pathlib import Path
from systema.i_integration.scene import create_demo
from systema.w_world.world import World,DAY
from systema.o_optics.optics import Camera
from systema.k_mechanics.mechanics import Body
from systema.vec import v3

def main(argv=None):
    ap=argparse.ArgumentParser(description='Human Simulation / System A runnable reference')
    sub=ap.add_subparsers(dest='cmd',required=True)
    demo=sub.add_parser('demo',help='integrated eight-domain reference scenario')
    demo.add_argument('--out',default='output/demo');demo.add_argument('--seconds',type=float,default=1.)
    demo.add_argument('--dt',type=float,default=1/120.)
    serve=sub.add_parser('serve',help='local observer interface');serve.add_argument('--port',type=int,default=8765)
    serve.add_argument('--scene',choices=['reference','living','living-gripper','nature'],default='nature')
    living=sub.add_parser('living-demo',help='one-file executable living-world scenario, checkpoint and RGB')
    living.add_argument('--out',default='output/living_prototype')
    living.add_argument('--seed',type=int,default=42)
    living.add_argument('--steps',type=int,default=30)
    living.add_argument('--dt',type=float,default=.02)
    living.add_argument('--export-glb',action='store_true')
    living_agent=sub.add_parser('living-agent-demo',
        help='connect a separate System C protocol agent to the real living 3D World')
    living_agent.add_argument('--out',default='output/living_agent.json')
    living_agent.add_argument('--steps',type=int,default=8)
    living_agent.add_argument('--dt',type=float,default=.02)
    living_agent.add_argument('--agent-script',default=None,
        help='external agent subprocess script, defaults to zero-action baseline')
    tool_demo=sub.add_parser('tool-demo',
        help='carve a real voxel workpiece and audit material+RGB+audio+checkpoint')
    tool_demo.add_argument('--out',default='output/tool_work')
    tool_demo.add_argument('--steps',type=int,default=8)
    tool_demo.add_argument('--work-j',type=float,default=1e8)
    timeline_demo=sub.add_parser('timeline-demo',help='replay audited physical interaction steps')
    timeline_demo.add_argument('--out',default='output/prototype_timeline.json')
    living_gripper=sub.add_parser('living-gripper-demo',
        help='run external gripper reflex in the finite full 3D ecosystem World')
    living_gripper.add_argument('--out',default='output/living_gripper.json')
    living_gripper.add_argument('--steps',type=int,default=20)
    living_gripper.add_argument('--dt',type=float,default=.015)
    cooperative=sub.add_parser('cooperative-grip-demo',
        help='two isolated process agents manipulate one real shared 3D object')
    cooperative.add_argument('--steps',type=int,default=30)
    cooperative.add_argument('--dt',type=float,default=.01)
    audit=sub.add_parser('physics-audit',help='independently audit numerical mechanics and living-world invariants')
    audit.add_argument('--out',default='output/physics_audit.json')
    audit.add_argument('--seed',type=int,default=42)
    audit.add_argument('--no-agent',action='store_true')
    benchmark=sub.add_parser('benchmark');benchmark.add_argument('--steps',type=int,default=2400)
    export=sub.add_parser('export-glb');export.add_argument('--out',default='output/scene.glb')
    background=sub.add_parser('background');background.add_argument('--days',type=int,default=365)
    background.add_argument('--out',default='output/background.json')
    scenario=sub.add_parser('scenarios');scenario.add_argument('--out',default='output/scenarios.json')
    advanced=sub.add_parser('advanced-demo',help='3D field and reactive matter integration smoke run')
    advanced.add_argument('--out',default='output/advanced_demo')
    shape=sub.add_parser('shape-demo',help='v0.7 physical voxel contact and inertia integration demo')
    shape.add_argument('--out',default='output/shape_demo')
    surface=sub.add_parser('surface-demo',help='v0.9 moving voxel surface and gas thermal advection')
    surface.add_argument('--out',default='output/surface_demo')
    mixture=sub.add_parser('mixture-demo',help='v0.10 closed-box species sensible energy and heat-capacity coupling')
    mixture.add_argument('--out',default='output/mixture_demo')
    energy=sub.add_parser('reactive-energy-demo',help='v0.11 reactive parcel/grid sensible-energy exchange')
    energy.add_argument('--out',default='output/reactive_energy_demo')
    thermo=sub.add_parser('thermochemical-demo',help='v0.12 reference chemical+fusion enthalpy conservation')
    thermo.add_argument('--out',default='output/thermochemical_demo')
    retirement=sub.add_parser('retirement-demo',help='v0.13 consumed-solid energy owner and snapshot')
    retirement.add_argument('--out',default='output/retirement_demo')
    retired_gas=sub.add_parser('retired-gas-demo',help='v0.14 spatial gas transfer from a retired solid')
    retired_gas.add_argument('--out',default='output/retired_gas_demo')
    composite=sub.add_parser('composite-demo',help='v0.15 mixed-material topology, contact and export')
    composite.add_argument('--out',default='output/composite_demo')
    engine_assets=sub.add_parser('export-engine',help='export physically annotated OBJ meshes for external engine')
    engine_assets.add_argument('--out',default='output/engine_scene')
    agent_demo=sub.add_parser('agent-demo',help='exercise isolated System C subprocess protocol')
    agent_demo.add_argument('--steps',type=int,default=10)
    agent_demo.add_argument('--out',default='output/agent_demo.json')
    inspect=sub.add_parser('inspect');inspect.add_argument('savefile')
    args=ap.parse_args(argv)
    if args.cmd=='demo':
        folder=Path(args.out);folder.mkdir(parents=True,exist_ok=True)
        sim=create_demo()
        cam=Camera((64,59,3.2),(64.2,64.5,.65),width=240,height=160)
        cam.save(sim.world.mechanics.bodies.values(),folder/'before.png')
        before=sim.world.mechanics.kinetic_energy()
        t0=time.perf_counter();d=sim.advance(args.seconds,args.dt);elapsed=time.perf_counter()-t0
        cam.save(sim.world.mechanics.bodies.values(),folder/'after.png')
        sim.world.save(folder/'world.json')
        rep=dict(kind='integrated_demo',simulated_seconds=args.seconds,wall_seconds=elapsed,
            integrator_steps=d.steps,contacts=d.mechanics_contacts,
            kinetic_energy_initial_j=before,kinetic_energy_final_j=sim.world.mechanics.kinetic_energy(),
            chemical_events=d.chemical_events,chemical_heat_j=d.reaction_heat_j,
            water_volume_m3=sim.water.volume_m3, circuit_joule_energy_j=d.electro_joule_j,
            rgb_shape=[cam.height,cam.width,3],
            note='CPU reference: sphere rigid bodies, reduced-order physics; not high-fidelity FEM/CFD.')
        (folder/'report.json').write_text(json.dumps(rep,indent=2),encoding='utf-8')
        print(json.dumps(rep,ensure_ascii=False,indent=2))
    elif args.cmd=='export-glb':
        from systema.i_integration.visualize import export_glb
        sim=create_demo();print(export_glb(sim.world,args.out))
    elif args.cmd=='serve':
        from systema.i_integration.server import ObserverServer
        ObserverServer(port=args.port,scene=args.scene).serve()
    elif args.cmd=='living-demo':
        from systema.i_integration.prototype import run_prototype_experiment
        report=run_prototype_experiment(args.out,seed=args.seed,steps=args.steps,
                                        dt=args.dt,export_mesh=args.export_glb)
        print(json.dumps({k:report[k] for k in ('kind','seed','steps','dt_s',
                           'water_error_m3','carbon_error_kg','files')},indent=2))
    elif args.cmd=='living-agent-demo':
        from systema.i_integration.demos.living_agent_demo import run_agent_probe
        print(json.dumps(run_agent_probe(args.out,steps=args.steps,dt=args.dt,
                                         agent_script=args.agent_script),indent=2))
    elif args.cmd=='tool-demo':
        from systema.i_integration.demos.tool_work_prototype import run_tool_work
        print(json.dumps(run_tool_work(args.out,steps=args.steps,
                                       work_j=args.work_j),indent=2))
    elif args.cmd=='timeline-demo':
        from systema.i_integration.prototype_timeline import PrototypeTimeline
        timeline=PrototypeTimeline()
        timeline.apply('goal',{'animal_id':'deer_1','target_xy':[66.,65.]})
        timeline.apply('force',{'id':'stone','force':[0.,50.,30.]})
        timeline.apply('step',{'seconds':.10})
        timeline.apply('engrave',{'id':'log','energy_j':1e8,'tool':'flint'})
        timeline.apply('sound',{'frequency':520.})
        timeline.apply('step',{'seconds':.1})
        verified=timeline.replay()
        path=Path(args.out)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(timeline.export(include_initial=True),
                                   indent=2,allow_nan=False),encoding='utf-8')
        print(json.dumps(verified,indent=2))
    elif args.cmd=='living-gripper-demo':
        from systema.i_integration.demos.living_gripper_demo import run_living_gripper
        print(json.dumps(run_living_gripper(args.out,steps=args.steps,dt=args.dt),
                         indent=2))
    elif args.cmd=='cooperative-grip-demo':
        from systema.i_integration.demos.cooperative_gripper import run_cooperative_grip
        print(json.dumps(run_cooperative_grip(steps=args.steps,dt=args.dt),
                         indent=2))
    elif args.cmd=='physics-audit':
        from systema.i_integration.physics_audit import run_physics_audit
        report=run_physics_audit(args.out,seed=args.seed,include_subprocess=not args.no_agent)
        print(json.dumps(report,indent=2))
    elif args.cmd=='benchmark':
        sim=create_demo()
        n=args.steps;t0=time.perf_counter()
        for _ in range(n):sim.step(1/120)
        secs=time.perf_counter()-t0
        print(json.dumps(dict(steps=n,wall_seconds=secs,steps_per_second=n/max(secs,1e-12),cpu=platform.processor(),kind='CPU reference demo'),indent=2))
    elif args.cmd=='background':
        w=World(13);r=w.get_region(1,1)
        before=r.ecology.to_dict()
        w.advance_calendar(args.days)
        after=w.get_region(1,1).ecology.to_dict()
        rep={'days':args.days,'before':before,'after':after,'region_last_day':r.last_day}
        f=Path(args.out);f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(json.dumps(rep,indent=2),encoding='utf-8')
        print(json.dumps(rep,indent=2))
    elif args.cmd=='scenarios':
        from systema.i_integration.experiments import run_all
        rep=run_all();p=Path(args.out);p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(rep,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(rep,ensure_ascii=False,indent=2))
    elif args.cmd=='advanced-demo':
        from systema.i_integration.demos.advanced_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='shape-demo':
        from systema.i_integration.demos.shape_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='surface-demo':
        from systema.i_integration.demos.surface_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='mixture-demo':
        from systema.i_integration.demos.mixture_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='reactive-energy-demo':
        from systema.i_integration.demos.reactive_energy_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='thermochemical-demo':
        from systema.i_integration.demos.thermochemical_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='retirement-demo':
        from systema.i_integration.demos.retirement_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='retired-gas-demo':
        from systema.i_integration.demos.retired_gas_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='composite-demo':
        from systema.i_integration.demos.composite_demo import run
        print(json.dumps(run(args.out),ensure_ascii=False,indent=2))
    elif args.cmd=='export-engine':
        from systema.m_matter.mesh_interchange import export_engine_scene
        print(export_engine_scene(create_demo().world,args.out))
    elif args.cmd=='agent-demo':
        import sys
        from systema.i_integration.agent_boundary import AgentProcess, observe_and_act
        from systema.i_integration.interfaces import BodyPort
        if not 1<=args.steps<=100000:raise ValueError('steps must be 1..100000')
        w=World(seed=17)
        w.add_body(Body('agent_body',v3(64,64,2),radius=.25,mass=70.,material='flesh'))
        port=BodyPort(w,'agent_body')
        cam=Camera((64,60,2.5),(64,64,2),width=24,height=18)
        agent_script=Path(__file__).resolve().parents[2]/'examples'/'agent_zero.py'
        if not agent_script.exists():raise FileNotFoundError('examples/agent_zero.py not found')
        with AgentProcess([sys.executable,str(agent_script)]) as agent:
            for _ in range(args.steps):
                observe_and_act(port,cam,agent,audio_duration=.01,audio_sample_rate=1000)
                w.advance(1/120)
        rep={'steps':args.steps,'time_s':w.time,'position':w.mechanics.bodies['agent_body'].position.tolist(),
             'protocol':1,'agent_process':'separate','security':'API boundary, not an OS sandbox'}
        p=Path(args.out);p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(rep,indent=2),encoding='utf-8')
        print(json.dumps(rep,indent=2))
    elif args.cmd=='inspect':
        w=World.load(args.savefile)
        print(json.dumps(dict(time=w.time,seed=w.seed,bodies=len(w.mechanics.bodies),regions=len(w.regions),geometries=len(w.geometry),events=len(w.region_events)),indent=2))
if __name__=='__main__':main()
