"""Contact consumers: contact and grasp heat, impact wear, structure loads (K to T/M)."""
from __future__ import annotations
import math
import numpy as np
from systema.m_matter.materials import get_material
from systema.k_mechanics.voxel_contacts import rotation_matrix


class ContactStages:
    """Contact consumers: contact and grasp heat, impact wear, structure loads (K to T/M).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """
    def register_contact_heat(self,body_id,fraction):
        """Declare the fraction of each measured collision loss heated into a body."""
        if body_id not in self.thermal or body_id not in self.world.mechanics.bodies:
            raise ValueError('contact heat requires an existing body thermal owner')
        if body_id in self.contact_heat_fractions:
            raise ValueError('duplicate contact heat registration')
        if isinstance(fraction,(bool,np.bool_)):
            raise ValueError('invalid contact heat fraction')
        try:
            share=float(fraction)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('invalid contact heat fraction') from exc
        if not math.isfinite(share) or not 0<share<=1:
            raise ValueError('invalid contact heat fraction')
        self.contact_heat_fractions[body_id]=share

    def register_contact_grid_heat(self,body_id,field_id,origin_xyz,fraction):
        """Map a body's measured impact heat into a collocated 3D heat grid.

        The heat grid is an existing real HeatField3D owner. Its zero-indexed
        first cell covers [origin, origin+dx) along all three world axes.
        Only actual contact points inside this volume can receive Joules.
        """
        if body_id not in self.world.mechanics.bodies:
            raise ValueError('contact grid heat needs an existing body')
        if field_id not in self.heat_fields:
            raise ValueError('contact grid heat requires a registered heat field')
        if body_id in self.contact_grid_heat_links:
            raise ValueError('duplicate contact grid heat source')
        try:
            values=tuple(origin_xyz)
        except (TypeError,ValueError) as exc:
            raise ValueError('contact grid heat origin requires XYZ coordinates') from exc
        if (len(values)!=3 or any(isinstance(v,(bool,np.bool_))
            for v in values)):
            raise ValueError('contact grid heat origin requires finite XYZ')
        try:
            origin=tuple(float(x) for x in values)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('contact grid heat origin requires finite XYZ') from exc
        if not all(math.isfinite(x) for x in origin):
            raise ValueError('contact grid heat origin requires finite XYZ')
        if isinstance(fraction,(bool,np.bool_)):
            raise ValueError('invalid contact grid heat fraction')
        try:
            share=float(fraction)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('invalid contact grid heat fraction') from exc
        if not math.isfinite(share) or not 0<share<=1:
            raise ValueError('invalid contact grid heat fraction')
        self.contact_grid_heat_links[body_id]=(field_id,origin,share)

    def register_grasp_heat(self,grasp_id,fraction_a,fraction_b):
        """Route an identified physical spring dashpot's lost Joules to its bodies."""
        if not isinstance(grasp_id,str) or not grasp_id:
            raise ValueError('grasp heat needs a valid persistent grasp ID')
        if grasp_id in self.grasp_heat_links:
            raise ValueError('duplicate grasp heat link')
        grasp=next((g for g in self.world.mechanics.grasps
                    if g.id==grasp_id),None)
        if grasp is None:
            raise ValueError('grasp heat requires a live physical grasp')
        shares=[]
        for value in (fraction_a,fraction_b):
            if isinstance(value,(bool,np.bool_)):
                raise ValueError('grasp heat fractions must be finite 0..1')
            try:
                x=float(value)
            except (TypeError,ValueError,OverflowError) as exc:
                raise ValueError('grasp heat fractions must be finite 0..1') from exc
            if not math.isfinite(x) or not 0<=x<=1:
                raise ValueError('grasp heat fractions must be finite 0..1')
            shares.append(x)
        if not 0<math.fsum(shares)<=1:
            raise ValueError('grasp heat fractions must sum to within (0,1]')
        if any(share>0 and body not in self.thermal
               for share,body in zip(shares,(grasp.a,grasp.b))):
            raise ValueError('grasp heat recipient requires a body ThermalNode')
        self.grasp_heat_links[grasp_id]=(
            grasp.a,grasp.b,shares[0],shares[1])
    def _contacts_to_wear(self,contacts):
        """Only *dynamic* impacts can trigger the reduced-order erosion proxy.

        A resting support contact has a nonzero impulse every solver step,
        but this normal impulse alone does not represent destructive work.
        Without tangential displacement data this model must not claim
        static-contact wear or ongoing slow abrasion. Both solid participants
        are eligible, and two solids share rather than duplicate the proxy
        impact energy budget.
        """
        protected_plant_bodies={link.body_id for link in self.plant_colliders.values()}
        # An active grasp owns a live body-local surface anchor. Until
        # cutting can remap anchors, spontaneous impact erosion must not
        # corrupt the link. Collision impulses and their reaction forces
        # are still integrated by Mechanics; only the wear proxy is skipped.
        protected_grasp_bodies={
            body_id for link in self.world.mechanics.grasps
            for body_id in (link.a,link.b)
        }
        protected_bodies=protected_plant_bodies|protected_grasp_bodies
        for contact in contacts:
            speed=abs(float(contact.relative_speed))
            if not math.isfinite(speed) or not math.isfinite(float(contact.impulse)):
                raise FloatingPointError('nonfinite CPU impact information')
            if contact.impulse<=0 or speed<.5:
                continue
            a=self.world.mechanics.bodies.get(contact.a)
            b=self.world.mechanics.bodies.get(contact.b) if contact.b is not None else None
            if a is None:
                continue
            # Rooted individual plants are authoritative PlantPopulation
            # biomass. Dynamic contact can exchange IMPULSE with them,
            # but it cannot erode biomass without a carbon/debris transfer.
            # Preserve the impact on any other editable solid participant.
            ids=[key for key in (contact.a,contact.b)
                 if key is not None and key in self.world.geometry
                 and key not in protected_bodies]
            if not ids:
                continue
            # Impulse^2/(2*m_eff) is a conservative MODEL PROXY for impact
            # work, not a measured dissipated energy or fracture threshold.
            effective_mass=(a.mass*b.mass/(a.mass+b.mass)) if b is not None else a.mass
            total_energy=min(1e7,contact.impulse**2/max(2*effective_mass,1e-12))
            for key in ids:
                body=self.world.mechanics.bodies.get(key)
                if body is None:
                    continue
                counterpart=(b if key==contact.a else a)
                sample=(contact.material_b if key==contact.a else contact.material_a)
                tool_name=sample or (counterpart.material if counterpart is not None
                                     else self.world.mechanics.ground_material)
                toolmat=get_material(tool_name)
                center=rotation_matrix(body.orientation).T@(contact.point-body.position)
                fraction=1./len(ids)
                removed=self.world.engrave(key,center,max(.02,body.radius*.25),
                                           total_energy*fraction,toolmat.name)
                self.diagnostics.eroded_mass_kg+=removed
    def _contact_heat_step(self,contacts,dt):
        """Credit measured CPU contact-loss Joules to collocated thermal owners.

        Real body ThermalNodes and real spatial HeatField3D cells share one
        per-contact finite dissipation budget. Invalid or out-of-volume grid
        mappings cannot create fictional heat at arbitrary cells. The entire
        transaction is prevalidated before any temperature or ledger changes.
        """
        if not (self.contact_heat_fractions or self.contact_grid_heat_links):
            return 0.
        m=self.world.mechanics
        planned_body={key:0. for key in self.contact_heat_fractions}
        planned_grid={}
        events=[]
        total=0.
        for contact in contacts:
            if contact.heat_processed:
                raise ValueError('contact heat event already processed')
            loss=float(contact.dissipated_energy_j)
            point=np.asarray(contact.point,dtype=float)
            if (not math.isfinite(loss) or loss<0 or point.shape!=(3,)
                or not np.isfinite(point).all()):
                raise ValueError('invalid measured contact energy or location')
            involved=[key for key in (contact.a,contact.b) if key is not None]
            if any(key not in m.bodies for key in involved):
                raise ValueError('contact heat requires real collision owners')
            allocations=[]
            for body in involved:
                fraction=self.contact_heat_fractions.get(body,0.)
                if fraction>0:
                    allocations.append(('body',body,None,loss*fraction,fraction))
                if body in self.contact_grid_heat_links:
                    field_id,origin,field_fraction=self.contact_grid_heat_links[body]
                    field=self.heat_fields.get(field_id)
                    if field is None:
                        raise ValueError('contact heat grid owner missing')
                    indexes=tuple(int(math.floor((point[i]-origin[i])/field.dx))
                                  for i in range(3))
                    if all(0<=ix<n for ix,n in zip(indexes,field.temperature.shape)):
                        allocations.append(
                            ('grid',body,(field_id,indexes),
                             loss*field_fraction,field_fraction))
                    # A contact outside a declared grid volume leaves that
                    # portion of the measured loss unresolved, never teleports
                    # a joule into a distant or clamped boundary cell.
            if math.fsum(part[4] for part in allocations)>1.+1e-12:
                raise ValueError('contact heat fractions exceed one collision loss')
            for kind,body,target,q,_ in allocations:
                if q<=0:
                    continue
                if not math.isfinite(q):
                    raise ValueError('contact heat flux overflow')
                total+=q
                if kind=='body':
                    planned_body[body]+=q
                else:
                    planned_grid[target]=planned_grid.get(target,0.)+q
                if (not math.isfinite(total) or
                    (kind=='body' and not math.isfinite(planned_body[body])) or
                    (kind=='grid' and not math.isfinite(planned_grid[target]))):
                    raise ValueError('contact heat source accumulation overflow')
                row=dict(
                    type='contact_heat_transfer',
                    domain='audited_impulse_kinetic_loss',
                    body_id=body,
                    other_body_id=(contact.b if body==contact.a else contact.a),
                    contact_point_m=[float(v) for v in point],
                    quantity_j=q,
                    measured_contact_loss_j=loss,
                    observed_interval_start_s=self.world.time,
                    observed_interval_end_s=self.world.time+dt,
                    time_precision='coupled_step_bracket',
                    derived_from='cpu_contact_kinetic_energy_audit')
                if kind=='body':
                    row['target_kind']='body_thermal_node'
                else:
                    row['target_kind']='3d_heat_field_cell'
                    row['heat_field_id']=target[0]
                    row['heat_cell']=list(target[1])
                events.append(row)
        remaining=m.contact_dissipation_j-m.contact_thermalized_j
        if (not math.isfinite(remaining) or
            total>remaining+max(1e-9,1e-11*abs(m.contact_dissipation_j))):
            raise ArithmeticError('contact heat allocation exceeds unresolved loss')
        for body,q in planned_body.items():
            if q<=0:
                continue
            node=self.thermal[body]
            cap=node.mass*node.heat_capacity
            if (not math.isfinite(node.temp_k) or node.temp_k<=0
                or not math.isfinite(cap) or cap<=0 or
                not math.isfinite(node.temp_k+q/cap)):
                raise ValueError('contact heat produces invalid body temperature')
        for (field_id,cell),q in planned_grid.items():
            grid=self.heat_fields[field_id]
            capacity=float(grid.capacity[cell])
            candidate=float(grid.temperature[cell])+q/capacity
            if (not math.isfinite(capacity) or capacity<=0 or
                not math.isfinite(candidate) or candidate<=0):
                raise ValueError('contact heat produces invalid grid temperature')
        next_total=m.contact_thermalized_j+total
        if not math.isfinite(next_total):
            raise ValueError('contact heat cumulative owner overflow')
        # All recipients, cumulative loss and provenance passed validation.
        for body,q in planned_body.items():
            if q>0:
                node=self.thermal[body]
                node.add_energy(q)
                m.bodies[body].temperature=node.temp_k
        for (field_id,cell),q in planned_grid.items():
            self.heat_fields[field_id].add_cell_heat_j(cell,q)
        m.contact_thermalized_j=next_total
        for contact in contacts:
            contact.heat_processed=True
        self.world.log.extend(events)
        return total

    def _grasp_heat_step(self,dt):
        """Credit actual per-grasp spring dashpot Joules to linked thermal bodies.

        This is dissipation already measured within the CPU Mechanics
        force integrator, not the spring's stored elastic release energy.
        All body targets and total cumulative budgets preflight before
        any owner is changed. Released gripper links are retired after
        crediting their final substep's measured damping work.
        """
        if not self.grasp_heat_links:
            return 0.
        m=self.world.mechanics
        if m.grasp_damping_processed:
            raise ValueError('grasp damping heat already processed this physics step')
        active={g.id:g for g in m.grasps}
        plan={}
        events=[]
        total=0.
        for gid,(a,b,share_a,share_b) in sorted(self.grasp_heat_links.items()):
            g=active.get(gid)
            if g is not None and (g.a,g.b)!=(a,b):
                raise ValueError('grasp damping source identity mismatch')
            source=float(m.last_grasp_damping_j.get(gid,0.))
            if not math.isfinite(source) or source<0:
                raise ValueError('invalid measured grasp damping work')
            for target,share in ((a,share_a),(b,share_b)):
                if share<=0:
                    continue
                if target not in self.thermal or target not in m.bodies:
                    raise ValueError('grasp damping heat target missing')
                amount=source*share
                if amount<=0:
                    continue
                plan[target]=plan.get(target,0.)+amount
                total+=amount
                if not math.isfinite(plan[target]) or not math.isfinite(total):
                    raise ValueError('grasp damping heat allocation overflow')
                events.append(dict(
                    type='grasp_damping_heat_transfer',
                    domain='measured_spring_dashpot_dissipation',
                    grasp_id=gid,source_body_id=a,other_body_id=b,
                    heated_body_id=target,quantity_j=amount,
                    measured_damping_j=source,
                    observed_interval_start_s=self.world.time,
                    observed_interval_end_s=self.world.time+dt,
                    time_precision='coupled_step_bracket',
                    derived_from='cpu_grasp_dashpot_work_integral'))
        remaining=m.grasp_damping_heat_j-m.grasp_thermalized_j
        if (not math.isfinite(remaining) or
            total>remaining+max(1e-9,1e-11*abs(m.grasp_damping_heat_j))):
            raise ArithmeticError('grasp heat allocation exceeds measured damping')
        for body,heat_j in plan.items():
            node=self.thermal[body]
            cap=node.mass*node.heat_capacity
            if (not math.isfinite(cap) or cap<=0 or
                not math.isfinite(node.temp_k) or node.temp_k<=0 or
                not math.isfinite(node.temp_k+heat_j/cap)):
                raise ValueError('invalid grasp damping thermal state')
        updated=m.grasp_thermalized_j+total
        if not math.isfinite(updated):
            raise ValueError('grasp damping cumulative thermal budget overflow')
        for body,heat_j in plan.items():
            node=self.thermal[body]
            node.add_energy(heat_j)
            m.bodies[body].temperature=node.temp_k
        m.grasp_thermalized_j=updated
        m.grasp_damping_processed=True
        self.world.log.extend(events)
        for gid in list(self.grasp_heat_links):
            if gid not in active:
                del self.grasp_heat_links[gid]
        return total

    def contact_structure_response(self, body_id, model, fixed_nodes, young_pa, poisson):
        """Equivalent static response to the last CPU contact window's average load.

        The supplied TetModel uses the static voxel box's local coordinates.
        Returned elastic energy is diagnostic and has no World energy ownership.
        """
        from systema.s_solids.fem import TetModel
        window=self._last_contact_window
        if window is None:
            raise RuntimeError('a successful discrete contact window is required')
        start,end,contacts,poses,engine=window
        if (end<=start or end!=self.world.time or contacts is not self.world.mechanics.last_contacts
                or engine is not self.world._native_runtime):
            raise RuntimeError('contact window is stale or came from another mechanics engine')
        body=self.world.mechanics.bodies.get(body_id)
        solid=self.world.geometry.get(body_id)
        pose=poses.get(body_id)
        if body is None or solid is None or not body.static or pose is None:
            raise ValueError('contact structure requires an observed static voxel body')
        if (pose[0] is not body or not np.array_equal(body.position,pose[1])
            or not np.array_equal(body.orientation,pose[2]) or body.geometry_revision!=pose[3]
            or solid.revision!=body.geometry_revision):
            raise RuntimeError('contact structure pose or geometry revision changed')
        if not isinstance(model,TetModel) or not solid.cells.all():
            raise ValueError('contact structure requires a TetModel and a fully occupied voxel box')
        lower=solid.origin
        upper=solid.origin+np.array(solid.cells.shape)*solid.pitch
        if (not np.allclose(model.xyz.min(axis=0),lower,rtol=0.,atol=1e-10)
            or not np.allclose(model.xyz.max(axis=0),upper,rtol=0.,atol=1e-10)
            or not math.isclose(model.volume(),solid.occupied*solid.cell_volume,rel_tol=1e-10,abs_tol=1e-14)):
            raise ValueError('FEM reference volume must match the source voxel box')
        fixed=np.asarray(fixed_nodes)
        if (fixed.ndim!=1 or fixed.dtype.kind not in 'iu' or fixed.size==0
            or np.any(fixed<0) or np.any(fixed>=len(model.xyz))):
            raise ValueError('fixed nodes must be valid integer FEM node indices')
        rotation=rotation_matrix(body.orientation)
        points=[]
        forces=[]
        samples=[]
        for contact in contacts:
            if body_id not in (contact.a,contact.b):
                continue
            is_a=body_id==contact.a
            revision=contact.geometry_revision_a if is_a else contact.geometry_revision_b
            point=contact.point_a_local if is_a else contact.point_b_local
            if (revision!=body.geometry_revision or point is None or contact.impulse_on_a is None
                or contact.duration_s is None or not math.isfinite(contact.duration_s) or contact.duration_s<=0
                or contact.substep_index is None or contact.substep_index<0
                or (contact.substep_index+1)*contact.duration_s>end-start+1e-12):
                raise RuntimeError('contact lacks matching geometry or calibrated sample metadata')
            points.append(point)
            sign=1. if is_a else -1.
            local_impulse=rotation.T@(sign*contact.impulse_on_a)
            forces.append(local_impulse/(end-start))
            samples.append(dict(point_local_m=point.tolist(),impulse_local_n_s=local_impulse.tolist(),
                                substep_index=contact.substep_index,duration_s=contact.duration_s,
                                observation_interval_start_s=start+contact.substep_index*contact.duration_s,
                                observation_interval_end_s=start+(contact.substep_index+1)*contact.duration_s))
        loads=model.surface_point_forces(np.asarray(points).reshape((-1,3)),
                                        np.asarray(forces).reshape((-1,3)))
        result=model.solve(young_pa,poisson,fixed,loads)
        balance=loads+result.reaction_forces
        force_error=float(np.linalg.norm(balance.sum(axis=0)))
        moment_error=float(np.linalg.norm(np.cross(model.xyz,balance).sum(axis=0)))
        if (not math.isfinite(force_error) or not math.isfinite(moment_error)
            or force_error>1e-8 or moment_error>1e-8
            or not np.isfinite(result.stress).all()
            or not math.isfinite(result.strain_energy_j) or result.strain_energy_j<0.):
            raise ArithmeticError('equivalent static solution failed force/moment or energy validation')
        return dict(body_id=body_id,geometry_revision=body.geometry_revision,
                    response_kind='equivalent_static_window_average',
                    constitutive_model='homogeneous_isotropic_linear_elastic',
                    young_pa=float(young_pa),poisson=float(poisson),
                    physical_deformation_applied=False,
                    time_start_s=start,time_end_s=end,contact_count=len(points),
                    contact_samples=samples,
                    nodal_forces_local_n=loads.tolist(),
                    displacement_local_m=result.displacement.tolist(),stress_pa=result.stress.tolist(),
                    support_forces_local_n=result.reaction_forces.tolist(),
                    equivalent_strain_energy_j=result.strain_energy_j,
                    force_balance_residual_n=force_error,
                    moment_balance_residual_n_m=moment_error)
