"""Lumped thermal nodes, phase water, 3D heat fields and buoyancy stages (T)."""
from __future__ import annotations
import math
from systema.t_thermal.thermal import ThermalNode, PhaseWater, conduct, radiate, convection
from systema.m_matter.materials import get_material
from systema.c_chemistry.reactive_sensible import parcel_capacity_j_k
from systema.t_thermal.phase_exchange import exchange_phase_water


class ThermalStages:
    """Lumped thermal nodes, phase water, 3D heat fields and buoyancy stages (T).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """

    def _preflight_thermal_partition(self, body_id):
        """Allow only isolated thermal nodes, never orphan other state owners.

        World may split a World.mixture by mass already, but linked coupled
        state (reactors, heat/gas fields, circuits, thermal edges, phase water)
        cannot be repartitioned by a single temperature and must fail closed.
        """
        if self._approved_thermal_split is not None:
            raise RuntimeError('nested thermal topology changes are unsupported')
        if body_id not in self.thermal:
            raise ValueError('a registered thermal node is required')
        if body_id not in self.world.geometry or body_id not in self.world.mechanics.bodies:
            raise ValueError('thermal split requires registered voxel geometry')
        node=self.thermal[body_id]
        body=self.world.mechanics.bodies[body_id]
        if not math.isclose(node.mass,body.mass,rel_tol=1e-10,abs_tol=1e-10):
            raise RuntimeError('thermal and mechanical mass disagree; reconcile before splitting')
        if not all(math.isfinite(x) for x in (node.energy_j,node.temp_k,node.area)):
            raise ValueError('nonfinite thermal owner')
        # Temporarily omit the sole safe owner to reuse the full existing
        # guard contract. No physical state or energy is moved in preflight.
        del self.thermal[body_id]
        try:
            self._guard_topology(body_id)
        finally:
            self.thermal[body_id]=node
        return node

    def _partition_thermal(self, body_id, node, children):
        if not children:
            return []
        total=sum(self.world.mechanics.bodies[key].mass for key in children)
        if not math.isclose(total,node.mass,rel_tol=1e-10,abs_tol=1e-10):
            raise RuntimeError('fragment mass changed during thermal split')
        # Equivalent heat capacity is kept constant per kg. This preserves
        # total node enthalpy at fixed temperature even for mixed materials;
        # a composition-resolved heat-capacity law is still future work.
        new_nodes={}
        for key in children:
            body=self.world.mechanics.bodies[key]
            portion=body.mass/node.mass
            new_nodes[key]=ThermalNode(key,body.mass,node.heat_capacity,node.temp_k,
                                       node.emissivity,node.area*portion)
        energy_after=sum(t.energy_j for t in new_nodes.values())
        if not math.isclose(energy_after,node.energy_j,rel_tol=1e-10,abs_tol=1e-8):
            raise AssertionError('thermal energy was not preserved by fragment split')
        self.thermal.pop(body_id)
        self.thermal.update(new_nodes)
        for key in children:
            self.world.mechanics.bodies[key].temperature=node.temp_k
        return children

    def split_disconnected_thermal(self, body_id):
        """Safely split an already disconnected voxel with an isolated heat owner."""
        node=self._preflight_thermal_partition(body_id)
        self._approved_thermal_split=body_id
        try:
            children=self.world.split_disconnected(body_id)
        finally:
            self._approved_thermal_split=None
        return self._partition_thermal(body_id,node,children)

    def fracture_thermal(self, body_id, point, normal, work_j):
        """Finite-work plane-cut proxy with explicit thermal energy repartition."""
        node=self._preflight_thermal_partition(body_id)
        self._approved_thermal_split=body_id
        try:
            children=self.world.fracture(body_id,point,normal,work_j)
        finally:
            self._approved_thermal_split=None
        return self._partition_thermal(body_id,node,children)

    def register_thermal(self,body_id,area=1.):
        b=self.world.mechanics.bodies[body_id]
        mat=get_material(b.material)
        self.thermal[body_id]=ThermalNode(body_id,b.mass,mat.heat_capacity,b.temperature,mat.emissivity,area)
        return self.thermal[body_id]
    def connect_thermal(self,a,b,conductance_w_k):
        if a not in self.thermal or b not in self.thermal:raise ValueError('unknown thermal object')
        self.thermal_edges.append((a,b,float(conductance_w_k)))

    def register_phase_water(self, name, water:PhaseWater):
        if not isinstance(name,str) or not name or name in self.phase_water:
            raise ValueError('invalid or duplicate phase water name')
        if not isinstance(water,PhaseWater) or not math.isfinite(water.mass) or water.mass<=0 or not math.isfinite(water.enthalpy_j) or not math.isfinite(water.temp_k) or water.temp_k<=0:
            raise ValueError('invalid phase water reservoir')
        self.phase_water[name]=water
        return water

    def link_phase_water(self, body_id, water_id, conductance_w_k):
        """Connect a lumped body to a single fusion enthalpy reservoir."""
        g=float(conductance_w_k)
        if body_id not in self.thermal or water_id not in self.phase_water:
            raise ValueError('missing phase-water body or reservoir')
        if not math.isfinite(g) or g<0:
            raise ValueError('invalid phase conductance')
        if (any(water_id==wid for _,wid,_ in self.phase_water_links)
            or any(water_id in record.phase_water_ids
                   for record in self.retired_reactive_energy.values())):
            raise ValueError('phase-water reservoir already linked or retained')
        self.phase_water_links.append((body_id,water_id,g))

    def _phase_water_step(self,dt):
        for body_id,water_id,g in self.phase_water_links:
            node=self.thermal[body_id]
            reactive=next((lk for lk in self.reactive_sensible_links if lk.body_id==body_id),None)
            cap=None
            if reactive is not None:
                mixture=next(m for m in self.mixture_thermal_links if m.flow_id==reactive.flow_id)
                cap=parcel_capacity_j_k(self.reactive_objects[body_id],node.heat_capacity,mixture)
            moved=exchange_phase_water(node,self.phase_water[water_id],g,dt,body_capacity_j_k=cap)
            self.diagnostics.phase_water_transfer_j+=moved
            if body_id in self.world.mechanics.bodies:
                self.world.mechanics.bodies[body_id].temperature=node.temp_k

    def link_heat_field(self,body_id,field_id,cell,conductance_w_k):
        """Thermally couple a lumped body to a local finite-volume cell.
        The pair exchange is exact for constant heat capacities and is energy
        conservative, even when dt differs from the grid's internal substeps.
        """
        if body_id not in self.thermal or field_id not in self.heat_fields:
            raise ValueError('unregistered body or heat field')
        cell=tuple(map(int,cell))
        if len(cell)!=3 or any(i<0 or i>=n for i,n in zip(cell,self.heat_fields[field_id].temperature.shape)):
            raise ValueError('invalid field cell')
        if conductance_w_k<0:raise ValueError('negative conductance')
        self.heat_field_links.append((body_id,field_id,cell,float(conductance_w_k)))

    def _field_step(self,dt):
        from math import exp
        for f in self.heat_fields.values():f.step(dt)
        for body_id,field_id,cell,g in self.heat_field_links:
            body=self.thermal[body_id]
            grid=self.heat_fields[field_id]
            c1=body.mass*body.heat_capacity
            c2=float(grid.capacity[cell]); t1=body.temp_k;t2=float(grid.temperature[cell])
            q=(t1-t2)*(1.-exp(-g*(1./c1+1./c2)*dt))/(1./c1+1./c2)
            body.add_energy(-q)
            grid.temperature[cell]+=q/c2
            self.world.mechanics.bodies[body_id].temperature=body.temp_k
        # Incompressibility projection is only part of CFD, not a complete fluid
        # timestep.  Velocity forcing/advection can be provided by a future
        # dedicated local CFD solver or externally coupled participant.
        for f in self.fluid_fields.values():f.project(dt)

    def _thermal_step(self,dt):
        for a,b,g in self.thermal_edges:
            aa,bb=self.thermal[a],self.thermal[b]
            prior=aa.energy_j
            conduct(aa,bb,g,dt)
            self.diagnostics.conduction_heat_j+=abs(aa.energy_j-prior)
        for key,t in self.thermal.items():
            if t.mass<=0:continue
            convection(t,self.ambient_k,5.,dt)
            radiate(t,self.ambient_k,dt)
            self.world.mechanics.bodies[key].temperature=t.temp_k

    def link_thermal_buoyancy(self, flow_id, heat_field_id, reference_k=300.,
                              thermal_expansion_per_k=None):
        """Opt-in Boussinesq temperature -> MAC force -> pressure projection."""
        if flow_id not in self.fluid_fields or heat_field_id not in self.heat_fields:
            raise ValueError('unknown buoyancy MAC/heat field')
        flow, heat = self.fluid_fields[flow_id], self.heat_fields[heat_field_id]
        if heat.temperature.shape != flow.shape or not math.isclose(heat.dx, flow.dx, rel_tol=1e-12):
            raise ValueError('buoyancy requires aligned MAC grid')
        reference = float(reference_k)
        if not math.isfinite(reference) or reference <= 0:
            raise ValueError('invalid buoyancy reference temperature')
        beta = 1./reference if thermal_expansion_per_k is None else float(thermal_expansion_per_k)
        if not math.isfinite(beta) or beta < 0:
            raise ValueError('invalid buoyancy expansion')
        if any(fid == flow_id for fid, *_ in self.thermal_buoyancy_links):
            raise ValueError('duplicate buoyancy flow link')
        self.thermal_buoyancy_links.append((flow_id,heat_field_id,reference,beta))

    def _buoyancy_step(self, dt):
        for flow_id, heat_id, reference, beta in self.thermal_buoyancy_links:
            vertical_speed = self.fluid_fields[flow_id].apply_boussinesq_buoyancy(
                self.heat_fields[heat_id].temperature, dt, reference, beta)
            self.diagnostics.max_buoyancy_vertical_velocity_m_s = max(
                self.diagnostics.max_buoyancy_vertical_velocity_m_s, vertical_speed)
