"""Reactive objects, gas fields, surface exchange and reaction energy stages (C)."""
from __future__ import annotations
from dataclasses import dataclass, replace
import math
import numpy as np
from systema.c_chemistry.reactive_objects import ReactiveObject, GASEOUS
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.connections.surface_coupling import SurfaceExchangeLink, exposed_face_area_by_cell, release_fraction
from systema.t_thermal.mixture_thermal import MixtureThermalLink, MOLAR_CV_J_MOL_K, mixture_capacity_density, transport_mixture_heat
from systema.c_chemistry.reactive_sensible import ReactiveSensibleLink, parcel_capacity_j_k, transfer_gas_sensible
from systema.c_chemistry.energy_reference import CHEMICAL_POTENTIAL_J_MOL, chemical_energy_parcel, chemical_energy_gas_field, validate_reference_reactions


@dataclass(frozen=True)
class RetiredReactiveEnergy:
    """An inert energy owner after its rigid-body/thermal node disappears.

    The chemical parcel stays in ``reactive_objects`` and retains its full
    chemical inventory; this record preserves only sensible heat, the identity
    of its original spatial gas/heat field and any detached fusion reservoirs.
    It does not apply any new reaction kinetics or move an orphan gas parcel.
    """
    flow_id: str
    heat_field_id: str
    sensible_j: float
    phase_water_ids: tuple[str, ...] = ()
    temperature_k: float | None = None  # Stored at retirement; v9 lacks this field.

    def to_dict(self):
        return dict(flow_id=self.flow_id, heat_field_id=self.heat_field_id,
                    sensible_j=self.sensible_j, phase_water_ids=list(self.phase_water_ids),
                    temperature_k=self.temperature_k)


class ChemistryStages:
    """Reactive objects, gas fields, surface exchange and reaction energy stages (C).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """

    def attach_reactive_object(self,body_id:str,parcel:ReactiveObject):
        """Use one condensed-phase mass as the structural bulk body mass.
        Nearby gas inventory remains in parcel, not as part of rigid-body mass.
        Requires same body not already attached to the older isolated chemistry.
        """
        if body_id not in self.world.mechanics.bodies:raise ValueError('unknown body')
        if body_id not in self.thermal:raise ValueError('register a body thermal node first')
        if body_id in self.world.mixture:raise ValueError('duplicate chemical state owner')
        if parcel.condensed.mass_kg<=0:raise ValueError('reactive body needs condensed matter')
        b=self.world.mechanics.bodies[body_id]
        if body_id in self.world.geometry:
            self.world.geometry[body_id].edit(effective_mass_kg=parcel.condensed.mass_kg)
            self.world.refresh_body_geometry(body_id)
        else:
            b.mass=parcel.condensed.mass_kg
        self.thermal[body_id].mass=b.mass
        self.reactive_objects[body_id]=parcel

    def register_gas_field(self, fluid_id, diffusion_m2_s=1e-5):
        """Attach a closed-domain gas species inventory to a local MAC flow.

        Species can optionally supply oxygen to a registered reactive parcel,
        but still do not affect density, pressure or fluid velocities.
        """
        if fluid_id not in self.fluid_fields:
            raise ValueError('unknown local fluid field')
        if fluid_id in self.gas_fields:
            raise ValueError('gas field already registered')
        flow=self.fluid_fields[fluid_id]
        field=GasSpeciesField3D(flow.shape,flow.dx,diffusion_m2_s)
        self.gas_fields[fluid_id]=field
        return field

    def link_reactive_gas(self,body_id,fluid_id,cell,species=('CO2','H2O'),release_fraction=1.):
        """Release a bounded fraction of selected parcel gas into a 3D cell.

        The parcel loses exactly the deposited moles. Any existing gas of the
        selected species may be released, not just new reaction products.
        A fractional release is per *coupling step*, not a rate-invariant law.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell gas emission are mutually exclusive')
        if body_id not in self.reactive_objects:
            raise ValueError('unknown reactive source')
        if fluid_id not in self.gas_fields or fluid_id not in self.fluid_fields:
            raise ValueError('unknown gas/flow field')
        field=self.gas_fields[fluid_id]
        cell=field._valid_cell(cell)
        species=tuple(species)
        if not species or len(set(species))!=len(species) or any(s not in GASEOUS for s in species):
            raise ValueError('gas link requires unique supported gas species')
        if not math.isfinite(release_fraction) or not 0<=release_fraction<=1:
            raise ValueError('gas release fraction must be between 0 and 1')
        if any(link[0]==body_id and link[1]==fluid_id for link in self.gas_source_links):
            raise ValueError('duplicate gas source link')
        self.gas_source_links.append((body_id,fluid_id,cell,species,float(release_fraction)))

    def link_reactive_oxygen(self, body_id, fluid_id, cell, max_moles_per_s):
        """Allow a reactor to draw O2 from an adjacent gas cell per time step.

        Oxygen not consumed by reactions is returned to the *same cell* before
        gas transport.  This avoids accumulating unused gas inside the parcel.
        The limited uptake rate is an explicit user parameter, not a resolved
        diffusion boundary layer / flame-front model.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell oxygen are mutually exclusive')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('unknown reactive body')
        if fluid_id not in self.gas_fields:
            raise ValueError('unknown gas field')
        cell = self.gas_fields[fluid_id]._valid_cell(cell)
        rate = float(max_moles_per_s)
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError('oxygen uptake rate must be finite and positive')
        if any(body == body_id for body, _, _, _ in self.oxygen_links):
            raise ValueError('duplicate oxygen supply for body')
        self.oxygen_links.append((body_id, fluid_id, cell, rate))

    def link_reaction_heat(self, body_id, field_id, cell, fraction=1.):
        """Route a fraction of reaction heat into a local 3D temperature cell.

        The complementary fraction enters the existing lumped ThermalNode.
        Both are sensible-heat approximations; gas enthalpy is not transported.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell heat are mutually exclusive')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('unknown reactive body')
        if field_id not in self.heat_fields:
            raise ValueError('unknown heat field')
        field = self.heat_fields[field_id]
        try:
            indices = tuple(cell)
        except TypeError as exc:
            raise ValueError('heat cell requires three integer indices') from exc
        if len(indices) != 3 or any(not isinstance(i, (int, np.integer))
                                     or isinstance(i, (bool, np.bool_)) or i < 0 or i >= n
                                     for i, n in zip(indices, field.temperature.shape)):
            raise ValueError('heat cell outside grid')
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('reaction heat fraction must be between 0 and 1')
        if any(body == body_id for body, _, _, _ in self.reaction_heat_links):
            raise ValueError('duplicate reaction heat link for body')
        self.reaction_heat_links.append((body_id, field_id, indices, float(fraction)))

    def link_surface_exchange(self, body_id, flow_id, origin_xyz,
                              oxygen_flux_mol_m2_s, release_rate_per_s=None,
                              product_species=('CO2','H2O'), heat_field_id=None,
                              heat_fraction=0.):
        """Bind a moving voxel body's exposed faces to a local closed MAC grid.

        Cell assignment uses the current voxel face midpoint at every step.
        The oxygen influx cap is exposed face area [m2] * specified flux
        [mol/m2/s] * dt. This is a *user-supplied* phenomenological rate, NOT
        a calibrated reaction-diffusion or heat-transfer boundary layer.
        Gas release follows a time-invariant first-order emission rate when
        supplied, or releases the entire available product inventory if None.
        An optional aligned heat field receives a fixed fraction of reaction
        heat, weighted by exposed area of each participating MAC cell.
        """
        if body_id not in self.reactive_objects or body_id not in self.world.geometry or body_id not in self.thermal:
            raise ValueError('surface exchange requires a reactive voxel body with thermal node')
        if flow_id not in self.fluid_fields or flow_id not in self.gas_fields:
            raise ValueError('unknown surface MAC/gas flow')
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('duplicate surface exchange')
        if (any(body == body_id for body, *_ in self.gas_source_links)
            or any(body == body_id for body, *_ in self.oxygen_links)
            or any(body == body_id for body, *_ in self.reaction_heat_links)):
            raise ValueError('surface exchange cannot share a body with fixed-cell links')
        try:
            origin = tuple(float(v) for v in origin_xyz)
        except (TypeError, ValueError) as exc:
            raise ValueError('origin requires three finite coordinates') from exc
        if len(origin) != 3 or not all(math.isfinite(v) for v in origin):
            raise ValueError('origin requires three finite coordinates')
        flux = float(oxygen_flux_mol_m2_s)
        if not math.isfinite(flux) or flux < 0:
            raise ValueError('surface oxygen flux must be finite and nonnegative')
        if release_rate_per_s is not None:
            rate = float(release_rate_per_s)
            if not math.isfinite(rate) or rate < 0:
                raise ValueError('gas emission rate must be finite and nonnegative')
        else:
            rate = None
        species = tuple(product_species)
        if len(species) != len(set(species)) or any(s not in GASEOUS for s in species):
            raise ValueError('invalid surface gas species')
        hf = None if heat_field_id is None else str(heat_field_id)
        fraction = float(heat_fraction)
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('reaction heat fraction must be between 0 and 1')
        if hf is None and fraction != 0:
            raise ValueError('heat field is required for nonzero heat fraction')
        if hf is not None:
            if hf not in self.heat_fields:
                raise ValueError('unknown heat field')
            grid = self.heat_fields[hf]
            flow = self.fluid_fields[flow_id]
            if grid.temperature.shape != flow.shape or not math.isclose(grid.dx, flow.dx, rel_tol=1e-12):
                raise ValueError('surface heat field must share aligned MAC grid shape and pitch')
        link = SurfaceExchangeLink(body_id, flow_id, origin, flux, rate, species, hf, fraction)
        self.surface_exchange_links.append(link)
        return link

    def link_mixture_thermal_transport(self, flow_id, heat_field_id,
                                        carrier_capacity_j_m3_k,
                                        species_cv_j_mol_k=None):
        """Opt into composition-dependent *sensible* energy transport.

        carrier_capacity is the uniform, untracked background contribution
        [J/(m³ K)]; chemical gas species add their own molar cv. Existing
        temperature is retained at registration, defining the initial state.
        Later chemical source/sink enthalpy is reported as a boundary term.
        """
        if flow_id not in self.fluid_fields or flow_id not in self.gas_fields or heat_field_id not in self.heat_fields:
            raise ValueError('mixture transport requires registered gas/flow/heat fields')
        flow, gas, heat = self.fluid_fields[flow_id], self.gas_fields[flow_id], self.heat_fields[heat_field_id]
        if flow.shape != gas.shape or flow.shape != heat.temperature.shape or not math.isclose(flow.dx, heat.dx, rel_tol=1e-12) or not math.isclose(flow.dx, gas.dx, rel_tol=1e-12):
            raise ValueError('mixture thermal fields must have aligned grids')
        if any(link.flow_id == flow_id or link.heat_field_id == heat_field_id for link in self.mixture_thermal_links):
            raise ValueError('duplicate mixture thermal link')
        if any(fid == flow_id or hid == heat_field_id for fid, hid in self.gas_heat_links):
            raise ValueError('mixture and constant-capacity heat transport are mutually exclusive')
        link = MixtureThermalLink(flow_id,heat_field_id,carrier_capacity_j_m3_k,
                                  MOLAR_CV_J_MOL_K if species_cv_j_mol_k is None else species_cv_j_mol_k)
        new_cp = mixture_capacity_density(gas,link)/heat.density
        if not np.all(np.isfinite(new_cp)) or np.any(new_cp <= 0):
            raise ValueError('invalid mixture thermal capacity')
        heat.cp[:] = new_cp
        self.mixture_thermal_links.append(link)
        return link

    def link_gas_heat_advection(self, flow_id, heat_field_id):
        """One-way, constant-volumetric-capacity sensible heat transport."""
        if flow_id not in self.fluid_fields or heat_field_id not in self.heat_fields:
            raise ValueError('unknown MAC/heat field')
        if any(link.flow_id == flow_id or link.heat_field_id == heat_field_id for link in self.mixture_thermal_links):
            raise ValueError('mixture and constant-capacity heat transport are mutually exclusive')
        flow, heat = self.fluid_fields[flow_id], self.heat_fields[heat_field_id]
        if heat.temperature.shape != flow.shape or not math.isclose(heat.dx, flow.dx, rel_tol=1e-12):
            raise ValueError('heat advection requires aligned MAC grid')
        cap = heat.density * heat.cp
        if not np.allclose(cap, cap.flat[0], atol=0., rtol=1e-12):
            raise ValueError('heat advection requires uniform volumetric heat capacity')
        if any(fid == heat_field_id for _,fid in self.gas_heat_links):
            raise ValueError('duplicate heat advection field')
        self.gas_heat_links.append((flow_id, heat_field_id))

    def link_reactive_sensible_energy(self, body_id, flow_id):
        """Opt-in matched parcel/grid sensible-energy ownership for surface chemistry.

        Requires an existing surface exchange and composition-aware mixture heat
        link. Only the *tracked* parcel condensed matter and gas species and the
        selected MAC heat field are covered; an independent opt-in reference
        potential and PhaseWater reservoir can extend the energy ledger.
        """
        surface = next((s for s in self.surface_exchange_links if s.body_id == body_id), None)
        mixture = next((m for m in self.mixture_thermal_links if m.flow_id == flow_id), None)
        if surface is None or mixture is None or surface.flow_id != flow_id or surface.heat_field_id != mixture.heat_field_id:
            raise ValueError('reactive sensible link requires matching surface, gas, and mixture heat field')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('reactive sensible link requires live parcel and thermal node')
        if any(s.body_id == body_id for s in self.reactive_sensible_links):
            raise ValueError('duplicate reactive sensible energy link')
        if any(s.flow_id == flow_id and s.heat_field_id != mixture.heat_field_id for s in self.reactive_sensible_links):
            raise ValueError('conflicting reactive sensible field')
        parcel_capacity_j_k(self.reactive_objects[body_id], self.thermal[body_id].heat_capacity, mixture)
        link = ReactiveSensibleLink(body_id,flow_id,mixture.heat_field_id)
        self.reactive_sensible_links.append(link)
        return link

    def enable_reactive_reference_energy(self):
        """Opt into the fitted chemical reference ledger for this reactor.

        Existing reaction heat is an internal chemical-to-sensible conversion;
        this adds no heat source, only compatibility checks and diagnostics.
        """
        if not self.reactive_sensible_links and not self.retired_reactive_energy:
            raise ValueError('reference energy requires an active or retired reactive owner')
        validate_reference_reactions(self.reactor.reactions)
        self.reference_energy_enabled=True

    def tracked_reactive_reference_energy_j(self):
        """Chemical reference potential of linked reactive parcels and fields."""
        if not self.reference_energy_enabled:
            raise ValueError('reference energy ledger is not enabled')
        bodies={link.body_id for link in self.reactive_sensible_links}
        bodies.update(self.retired_reactive_energy)
        flows={link.flow_id for link in self.reactive_sensible_links}
        flows.update(record.flow_id for record in self.retired_reactive_energy.values())
        return (sum(chemical_energy_parcel(self.reactive_objects[b]) for b in bodies)
                +sum(chemical_energy_gas_field(self.gas_fields[f]) for f in flows))

    def tracked_reactive_thermochemical_energy_j(self):
        """Sensible + chemical reference + attached fusion enthalpy, J.

        PhaseWater uses a 273.15 K ice reference, unlike 0 K sensible energy.
        This additive reference difference does not affect conservation.
        Untracked matter, external baths and pressure work are excluded.
        """
        result=(self.tracked_reactive_sensible_energy_j()
                +self.tracked_reactive_reference_energy_j())
        bodies={link.body_id for link in self.reactive_sensible_links}
        tracked_water={wid for body,wid,_ in self.phase_water_links if body in bodies}
        for record in self.retired_reactive_energy.values():
            tracked_water.update(record.phase_water_ids)
        return result+sum(self.phase_water[wid].enthalpy_j for wid in tracked_water)

    def reactive_energy_breakdown(self):
        """Inspect each explicitly tracked contribution without double counting.

        Only opt-in reactive parcels, retained inert parcels, their aligned
        closed gas/heat fields, and their linked water fusion reservoirs are
        included. Ambient losses and other world entities are not tracked.
        """
        if not self.reference_energy_enabled:
            raise ValueError('chemical reference energy is not enabled')
        active={link.body_id for link in self.reactive_sensible_links}
        retired=set(self.retired_reactive_energy)
        flows={link.flow_id for link in self.reactive_sensible_links}
        flows.update(record.flow_id for record in self.retired_reactive_energy.values())
        heat_ids={link.heat_field_id for link in self.reactive_sensible_links}
        heat_ids.update(record.heat_field_id for record in self.retired_reactive_energy.values())
        active_sensible=0.
        for body in active:
            link=next(link for link in self.reactive_sensible_links if link.body_id==body)
            mixture=next(m for m in self.mixture_thermal_links if m.flow_id==link.flow_id)
            node=self.thermal[body]
            active_sensible+=parcel_capacity_j_k(
                self.reactive_objects[body],node.heat_capacity,mixture)*node.temp_k
        retired_sensible=sum(r.sensible_j for r in self.retired_reactive_energy.values())
        field_sensible=sum(self.heat_fields[h].energy_j for h in heat_ids)
        parcel_reference=sum(chemical_energy_parcel(self.reactive_objects[b])
                             for b in active|retired)
        field_reference=sum(chemical_energy_gas_field(self.gas_fields[f]) for f in flows)
        waters={wid for b,wid,_ in self.phase_water_links if b in active}
        for record in self.retired_reactive_energy.values():
            waters.update(record.phase_water_ids)
        fusion=sum(self.phase_water[wid].enthalpy_j for wid in waters)
        return dict(active_sensible_j=active_sensible,
                    retired_sensible_j=retired_sensible,
                    field_sensible_j=field_sensible,
                    parcel_reference_j=parcel_reference,
                    field_reference_j=field_reference,
                    fusion_enthalpy_j=fusion,
                    total_j=active_sensible+retired_sensible+field_sensible+
                            parcel_reference+field_reference+fusion,
                    active_body_ids=sorted(active),retired_body_ids=sorted(retired),
                    tracked_flow_ids=sorted(flows),tracked_fusion_ids=sorted(waters))

    def _linked_reactive_sensible_step(self, body_id, surface_link, areas, dt, mixture_link):
        """Closed sensible-energy transfer during one chemical reaction step."""
        parcel = self.reactive_objects[body_id]
        node = self.thermal[body_id]
        gas = self.gas_fields[surface_link.flow_id]
        heat = self.heat_fields[mixture_link.heat_field_id]
        # Fail before any withdrawal when external code has changed gas
        # concentrations without synchronizing the composition-aware heat grid.
        expected = mixture_capacity_density(gas,mixture_link)
        if not np.allclose(heat.density*heat.cp,expected,atol=1e-9,rtol=1e-9):
            raise ValueError('linked gas/heat capacity is out of sync')
        grid_before = heat.energy_j
        own_before = parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)*node.temp_k
        own_energy = own_before
        taken = []
        in_j = out_j = 0.
        # Withdraw O2 from each currently exposed surface cell, carrying its
        # actual local sensible energy into the thermally equilibrated parcel.
        for cell, area in areas.items():
            if surface_link.oxygen_flux_mol_m2_s == 0:
                continue
            amount, joules = transfer_gas_sensible(gas,heat,mixture_link,'O2',cell,
                -surface_link.oxygen_flux_mol_m2_s*area*dt)
            if amount:
                take = -amount
                taken.append((cell,take))
                parcel.gas.moles['O2'] = parcel.gas.moles.get('O2',0.)+take
                own_energy -= joules
                in_j -= joules
                self.diagnostics.oxygen_uptake_mol += take
                self.diagnostics.surface_oxygen_uptake_mol += take
        # Thermalize gas drawn from the grid with the lumped body before reaction.
        node.temp_k = own_energy / parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)
        if not math.isfinite(node.temp_k) or node.temp_k <= 0:
            raise FloatingPointError('invalid equilibrated reactive temperature')
        reference_before = chemical_energy_parcel(parcel) if self.reference_energy_enabled else 0.
        events = parcel.step(node.temp_k,dt,self.reactor)
        heat_source = sum(e.energy_j for e in events)
        if self.reference_energy_enabled:
            potential_drop=reference_before-chemical_energy_parcel(parcel)
            residual=potential_drop-heat_source
            if not math.isclose(potential_drop,heat_source,abs_tol=1e-7,rel_tol=1e-10):
                raise ArithmeticError('reaction heat disagrees with chemical reference potential')
            self.diagnostics.reference_reaction_conversion_error_j+=residual
        self.diagnostics.chemical_events += len(events)
        self.diagnostics.reaction_heat_j += heat_source
        to_grid_heat = heat_source * surface_link.heat_fraction if areas else 0.
        own_energy += heat_source - to_grid_heat
        node.temp_k = own_energy / parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)
        if not math.isfinite(node.temp_k) or node.temp_k <= 0:
            raise FloatingPointError('invalid reacted parcel temperature')
        if to_grid_heat:
            total_area = sum(areas.values())
            for cell,area in areas.items():
                heat.add_cell_heat_j(cell,to_grid_heat*area/total_area)
            self.diagnostics.reaction_heat_to_field_j += to_grid_heat
        # Return unused O2 with the parcel's post-reaction temperature; this
        # can transfer sensible heat between the gas and the body without
        # creating or destroying it.
        if taken:
            total = sum(amount for _,amount in taken)
            returned = min(total,parcel.gas.moles.get('O2',0.))
            for cell,amount in taken:
                quantity = returned * amount / total
                if quantity:
                    moved,joules = transfer_gas_sensible(gas,heat,mixture_link,'O2',cell,
                                                         quantity,source_temperature_k=node.temp_k)
                    own_energy -= joules
                    out_j += joules
            parcel.gas.moles['O2'] = max(0.,parcel.gas.moles.get('O2',0.)-returned)
            self.diagnostics.oxygen_consumed_from_field_mol += total - returned
        if areas:
            total_area = sum(areas.values())
            fraction = release_fraction(surface_link.release_rate_per_s,dt)
            for species in surface_link.product_species:
                amount = parcel.gas.moles.get(species,0.) * fraction
                if amount <= 0:
                    continue
                for cell,area in areas.items():
                    moved,joules = transfer_gas_sensible(gas,heat,mixture_link,species,cell,
                        amount*area/total_area,source_temperature_k=node.temp_k)
                    own_energy -= joules
                    out_j += joules
                parcel.gas.moles[species] = max(0.,parcel.gas.moles[species]-amount)
                self.diagnostics.gas_moles_released += amount
        final_capacity = parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link,allow_empty=True)
        if final_capacity == 0:
            # The final gas parcel can be emitted after the last solid has
            # reacted. The old body's remaining heat has no material owner:
            # transfer it to its exposed heat cells before retiring the body.
            if not areas or not math.isfinite(own_energy) or own_energy < -1e-7:
                raise FloatingPointError('empty parcel has no valid energy sink')
            stranded = max(0., own_energy)
            area_sum = sum(areas.values())
            for cell,area in areas.items():
                heat.add_cell_heat_j(cell,stranded*area/area_sum)
            out_j += stranded
            own_energy = 0.
            # Retiring a zero-capacity parcel needs no fictitious temperature.
        else:
            node.temp_k = own_energy / final_capacity
            if not math.isfinite(node.temp_k) or node.temp_k <= 0:
                raise FloatingPointError('reactive parcel energy transfer depleted all sensible energy')
        residual = (final_capacity*node.temp_k + heat.energy_j) - (
            own_before + grid_before + heat_source)
        self.diagnostics.reactive_sensible_from_grid_j += in_j
        self.diagnostics.reactive_sensible_into_grid_j += out_j
        self.diagnostics.reactive_sensible_energy_residual_j += residual
        return events

    def _surface_areas(self, body_id, link):
        body = self.world.mechanics.bodies[body_id]
        flow = self.fluid_fields[link.flow_id]
        return exposed_face_area_by_cell(body, self.world.geometry[body_id],
                                         flow.shape, flow.dx, link.origin_xyz)

    def _take_surface_oxygen(self, body_id, link, areas, dt):
        if not areas or link.oxygen_flux_mol_m2_s == 0:
            return []
        field = self.gas_fields[link.flow_id]
        withdrawals = []
        for cell, area in sorted(areas.items()):
            taken = field.withdraw('O2', cell, link.oxygen_flux_mol_m2_s * area * dt)
            if taken:
                withdrawals.append((cell, taken))
                self.reactive_objects[body_id].gas.moles['O2'] = (
                    self.reactive_objects[body_id].gas.moles.get('O2', 0.) + taken)
                self.diagnostics.oxygen_uptake_mol += taken
                self.diagnostics.surface_oxygen_uptake_mol += taken
        return withdrawals

    def _return_surface_oxygen(self, body_id, link, withdrawals):
        if not withdrawals:
            return
        parcel = self.reactive_objects[body_id]
        total = sum(q for _, q in withdrawals)
        available = parcel.gas.moles.get('O2', 0.)
        returned = min(total, available)
        for cell, amount in withdrawals:
            self.gas_fields[link.flow_id].deposit('O2', cell, returned * amount / total)
        parcel.gas.moles['O2'] = max(0., available - returned)
        self.diagnostics.oxygen_consumed_from_field_mol += total - returned

    def _apply_surface_heat(self, body_id, link, areas, joules):
        transferred = 0.
        if link.heat_field_id is not None and areas:
            transferred = joules * link.heat_fraction
            total = sum(areas.values())
            for cell, area in areas.items():
                self.heat_fields[link.heat_field_id].add_cell_heat_j(cell, transferred * area / total)
            self.diagnostics.reaction_heat_to_field_j += transferred
        remaining = joules - transferred
        if remaining:
            self.thermal[body_id].add_energy(remaining)

    def _release_surface_gas(self, body_id, link, areas, dt):
        if not areas:
            return
        parcel = self.reactive_objects[body_id]
        field = self.gas_fields[link.flow_id]
        total_area = sum(areas.values())
        fraction = release_fraction(link.release_rate_per_s, dt)
        for species in link.product_species:
            amount = parcel.gas.moles.get(species, 0.) * fraction
            if amount <= 0:
                continue
            for cell, area in areas.items():
                field.deposit(species, cell, amount * area / total_area)
            parcel.gas.moles[species] = max(0., parcel.gas.moles[species] - amount)
            self.diagnostics.gas_moles_released += amount

    def _gas_heat_step(self, dt):
        for link in self.mixture_thermal_links:
            n, exchange_j = transport_mixture_heat(
                self.gas_fields[link.flow_id], self.heat_fields[link.heat_field_id],
                self.fluid_fields[link.flow_id], link, dt)
            self.diagnostics.mixture_thermal_substeps += n
            self.diagnostics.species_exchange_sensible_enthalpy_j += exchange_j
        for flow_id, heat_field_id in self.gas_heat_links:
            self.diagnostics.gas_heat_advection_substeps += (
                self.heat_fields[heat_field_id].advect_sensible_heat(self.fluid_fields[flow_id], dt))

    def _take_oxygen(self, body_id, dt):
        for body, fluid, cell, rate in self.oxygen_links:
            if body != body_id:
                continue
            taken = self.gas_fields[fluid].withdraw('O2', cell, rate * dt)
            if taken:
                parcel = self.reactive_objects[body_id]
                parcel.gas.moles['O2'] = parcel.gas.moles.get('O2', 0.) + taken
                self.diagnostics.oxygen_uptake_mol += taken
            return (fluid, cell, taken)
        return None

    def _return_unused_oxygen(self, body_id, withdrawal):
        if withdrawal is None:
            return
        fluid, cell, taken = withdrawal
        if not taken:
            return
        parcel = self.reactive_objects[body_id]
        leftover = parcel.gas.moles.get('O2', 0.)
        returned = min(taken, leftover)
        parcel.gas.moles['O2'] = max(0., leftover - returned)
        if returned:
            self.gas_fields[fluid].deposit('O2', cell, returned)
        self.diagnostics.oxygen_consumed_from_field_mol += taken - returned

    def _apply_reaction_heat(self, body_id, joules):
        remainder = joules
        for body, field_id, cell, fraction in self.reaction_heat_links:
            if body != body_id:
                continue
            transferred = joules * fraction
            if transferred:
                self.heat_fields[field_id].add_cell_heat_j(cell, transferred)
                self.diagnostics.reaction_heat_to_field_j += transferred
            remainder -= transferred
            break
        if remainder:
            self.thermal[body_id].add_energy(remainder)

    def release_retired_gas(self, body_id, cell, species=None, fraction=1., *,
                            source_temperature_k=None):
        """Explicitly relocate a retired solid's gas to its linked 3D gas/heat cell.

        This is a conservative *ownership transfer*, not a new reaction, a
        transport front, or a pressure/volume equation of state. The source
        parcel has no live rigid body: the caller chooses a spatial cell.
        Its sensible energy leaves the retained owner's ledger and enters the
        mixture heat cell at the original source temperature. Chemical reference
        potential is carried by the moved species; fusion reservoirs stay owned.
        Older (v9) snapshots without a stored temperature need an explicitly
        supplied `source_temperature_k`, since energy alone doesn't identify T
        when the retired solid's heat capacity is no longer known.

        All inputs and the resulting cell state are checked before modification.
        Returns a machine-readable record of the actual transfer.
        """
        if body_id not in self.retired_reactive_energy:
            raise ValueError('retired gas transfer requires a retired energy owner')
        record = self.retired_reactive_energy[body_id]
        parcel = self.reactive_objects[body_id]
        if body_id in self.world.mechanics.bodies or body_id in self.thermal:
            raise ValueError('retired owner unexpectedly has a live body')
        frac = float(fraction)
        if not math.isfinite(frac) or not 0. <= frac <= 1.:
            raise ValueError('release fraction must be finite and in [0, 1]')
        if species is None:
            selected = tuple(name for name, amount in parcel.gas.moles.items() if amount > 0)
        elif isinstance(species, str):
            selected = (species,)
        else:
            try:
                selected = tuple(species)
            except TypeError as exc:
                raise ValueError('species must be gas name(s)') from exc
        if not selected or len(set(selected)) != len(selected) or any(name not in GASEOUS for name in selected):
            raise ValueError('release requires unique supported gaseous species')
        gas = self.gas_fields[record.flow_id]
        heat = self.heat_fields[record.heat_field_id]
        mixture = next(m for m in self.mixture_thermal_links
                       if m.flow_id == record.flow_id and m.heat_field_id == record.heat_field_id)
        pos = gas._valid_cell(cell)
        if heat.temperature.shape != gas.shape or not math.isclose(heat.dx, gas.dx, rel_tol=1e-12):
            raise ValueError('retired gas and heat grid misaligned')
        # Do not transfer into a heat grid whose composition has changed behind
        # the mixture link's back; an invalid request leaves inventories intact.
        from systema.t_thermal.mixture_thermal import mixture_capacity_density
        expected = mixture_capacity_density(gas, mixture)
        if not np.allclose(heat.density * heat.cp, expected, atol=1e-9, rtol=1e-9):
            raise ValueError('gas and heat capacities are not synchronized')
        t_source = record.temperature_k if source_temperature_k is None else float(source_temperature_k)
        if record.temperature_k is not None and source_temperature_k is not None and not math.isclose(
                float(source_temperature_k), record.temperature_k, rel_tol=1e-12):
            raise ValueError('retired source temperature cannot be overridden')
        if t_source is None or not math.isfinite(t_source) or t_source <= 0:
            raise ValueError('legacy retired snapshot requires a positive source_temperature_k')
        quantities = {}
        for name in selected:
            amount = float(parcel.gas.moles.get(name, 0.))
            if not math.isfinite(amount) or amount < 0:
                raise ValueError('invalid gas parcel inventory')
            transfer = amount * frac
            if not math.isfinite(transfer):
                raise ValueError('nonfinite gas transfer')
            if transfer > 0:
                quantities[name] = transfer
        if not quantities:
            return dict(body_id=body_id, flow_id=record.flow_id, cell=list(pos),
                        species_moles={}, sensible_to_field_j=0.,
                        reference_to_field_j=0., source_temperature_k=t_source,
                        stranded_heat_j=0.)
        capacity_delta = sum(q * mixture.species_cv_j_mol_k[name]
                             for name, q in quantities.items())
        outgoing_j = capacity_delta * t_source
        old_capacity = float(heat.capacity[pos])
        old_temp = float(heat.temperature[pos])
        remaining_j = record.sensible_j - outgoing_j
        if (not math.isfinite(outgoing_j) or not math.isfinite(remaining_j) or
                remaining_j < -1e-8 or not math.isfinite(old_capacity) or
                old_capacity <= 0 or not math.isfinite(old_temp) or old_temp <= 0):
            raise ValueError('retired sensible energy cannot support requested transfer')
        # When all gas and condensed matter truly vanish, any tiny accumulated
        # sensible residual no longer has a material owner. Move it to the cell.
        last_gas = all(parcel.gas.moles.get(name, 0.) - quantities.get(name, 0.) <= 1e-15
                       for name in parcel.gas.moles)
        leftover_heat = max(0., remaining_j) if last_gas and parcel.condensed.mass_kg == 0 else 0.
        to_field_j = outgoing_j + leftover_heat
        new_capacity = old_capacity + capacity_delta
        new_temp = (old_capacity * old_temp + to_field_j) / new_capacity
        if not math.isfinite(new_temp) or new_temp <= 0 or not math.isfinite(new_capacity):
            raise ValueError('invalid destination thermal state')
        for name, amount in quantities.items():
            concentration = float(gas.concentrations[name][pos]) if name in gas.concentrations else 0.
            if not math.isfinite(concentration + amount / gas.cell_volume_m3):
                raise ValueError('gas deposit would overflow destination concentration')
        # Commit only after every precondition and candidate value was checked.
        for name, amount in quantities.items():
            gas.deposit(name, pos, amount)
            parcel.gas.moles[name] = max(0., parcel.gas.moles[name] - amount)
        heat.cp[pos] = new_capacity / (float(heat.density[pos]) * gas.cell_volume_m3)
        heat.temperature[pos] = new_temp
        self.retired_reactive_energy[body_id] = replace(
            record, sensible_j=max(0., remaining_j - leftover_heat),
            temperature_k=t_source)
        reference_j = sum(q * CHEMICAL_POTENTIAL_J_MOL[name]
                          for name, q in quantities.items())
        self.diagnostics.retired_gas_moles_released += sum(quantities.values())
        self.diagnostics.retired_gas_sensible_to_field_j += to_field_j
        self.diagnostics.retired_gas_reference_to_field_j += reference_j
        return dict(body_id=body_id, flow_id=record.flow_id, cell=list(pos),
                    species_moles=quantities, sensible_to_field_j=to_field_j,
                    reference_to_field_j=reference_j,
                    source_temperature_k=t_source, stranded_heat_j=leftover_heat)

    def tracked_reactive_sensible_energy_j(self):
        """Sensible energy of opt-in reactive parcels and linked MAC heat fields.

        Each grid is counted once even when multiple bodies share it. This is a
        *subsystem* total; chemical formation energy, unlinked matter and
        exchanges with the ambient/other subsystems are not included.
        """
        total = 0.
        grids = set()
        for link in self.reactive_sensible_links:
            node=self.thermal[link.body_id]
            mixture=next(m for m in self.mixture_thermal_links if m.flow_id==link.flow_id)
            total += parcel_capacity_j_k(self.reactive_objects[link.body_id],node.heat_capacity,mixture)*node.temp_k
            grids.add(link.heat_field_id)
        total += sum(record.sensible_j for record in self.retired_reactive_energy.values())
        grids.update(record.heat_field_id for record in self.retired_reactive_energy.values())
        total += sum(self.heat_fields[heat_id].energy_j for heat_id in grids)
        return total

    def tracked_reactive_mass_kg(self):
        """Inventory in reactive parcels plus their spatially released gas.

        World.mixture and unrelated physical matter are not in this subtotal.
        """
        return sum(x.total_mass() for x in self.reactive_objects.values())+sum(x.total_mass_kg for x in self.gas_fields.values())

    def tracked_reactive_elements(self):
        result={}
        for parcel in self.reactive_objects.values():
            for element,amount in parcel.total_elements().items():
                result[element]=result.get(element,0.)+amount
        for field in self.gas_fields.values():
            for element,amount in field.elemental_moles().items():
                result[element]=result.get(element,0.)+amount
        return result

    def _release_gas(self,body_id):
        parcel=self.reactive_objects[body_id]
        for source,fluid_id,cell,species,fraction in self.gas_source_links:
            if source!=body_id:continue
            field=self.gas_fields[fluid_id]
            for name in species:
                amount=parcel.gas.moles.get(name,0.)*fraction
                if amount<=0:continue
                field.deposit(name,cell,amount)
                parcel.gas.moles[name]-=amount
                self.diagnostics.gas_moles_released+=amount

    def _gas_transport_step(self,dt):
        combined={link.flow_id for link in self.mixture_thermal_links}
        for fluid_id,field in self.gas_fields.items():
            if fluid_id not in combined:
                self.diagnostics.gas_transport_substeps+=field.step(self.fluid_fields[fluid_id],dt)
    def _chemical_step(self,dt):
        for key,parcel in list(self.reactive_objects.items()):
            if key not in self.world.mechanics.bodies:continue
            t=self.thermal[key]
            old_mass=parcel.condensed.mass_kg
            surface_link = next((link for link in self.surface_exchange_links if link.body_id == key), None)
            surface_areas = self._surface_areas(key, surface_link) if surface_link is not None else {}
            if surface_areas:
                self.diagnostics.surface_exposed_area_m2 += sum(surface_areas.values())
            energy_link = next((link for link in self.reactive_sensible_links if link.body_id == key),None)
            if energy_link is not None:
                mixture_link = next(link for link in self.mixture_thermal_links
                                    if link.flow_id == energy_link.flow_id)
                self._linked_reactive_sensible_step(key,surface_link,surface_areas,dt,mixture_link)
            else:
                surface_withdrawals = (self._take_surface_oxygen(key, surface_link, surface_areas, dt)
                                       if surface_link is not None else [])
                withdrawal=self._take_oxygen(key,dt)
                events=parcel.step(t.temp_k,dt,self.reactor)
                self._return_unused_oxygen(key,withdrawal)
                if surface_link is not None:
                    self._return_surface_oxygen(key, surface_link, surface_withdrawals)
                q=sum(e.energy_j for e in events)
                self.diagnostics.chemical_events+=len(events)
                self.diagnostics.reaction_heat_j+=q
                if q:
                    if surface_link is None:
                        self._apply_reaction_heat(key,q)
                    else:
                        self._apply_surface_heat(key, surface_link, surface_areas, q)
                if surface_link is None:
                    self._release_gas(key)
                else:
                    self._release_surface_gas(key, surface_link, surface_areas, dt)
            b=self.world.mechanics.bodies[key]
            if key in self.world.geometry:
                solid=self.world.geometry[key]
                parcel.adapt_solid_geometry(solid,old_mass)
                if solid.occupied and parcel.condensed.mass_kg>1e-12:
                    self.world.refresh_body_geometry(key)
                else:
                    b.mass=max(1e-12,parcel.condensed.mass_kg)
            else:
                b.mass=max(1e-12,parcel.condensed.mass_kg)
            t.mass=b.mass
            if parcel.condensed.mass_kg<=1e-12:
                # The rigid body disappears, NOT its remaining chemical inventory
                # or thermodynamic energy. Preserve those owners before deleting
                # their live thermal/phase interfaces.
                live_link=next((link for link in self.reactive_sensible_links
                                if link.body_id==key),None)
                if live_link is not None:
                    mixture=next(link for link in self.mixture_thermal_links
                                 if link.flow_id==live_link.flow_id)
                    capacity=parcel_capacity_j_k(parcel,t.heat_capacity,mixture,allow_empty=True)
                    water_ids=tuple(wid for body,wid,_ in self.phase_water_links if body==key)
                    self.retired_reactive_energy[key]=RetiredReactiveEnergy(
                        live_link.flow_id,live_link.heat_field_id,
                        capacity*t.temp_k,water_ids,temperature_k=t.temp_k)
                # Even untracked reservoirs must not hold a dangling live link.
                self.phase_water_links=[link for link in self.phase_water_links if link[0]!=key]
                # No structural solid remains. Chemical gas stays in the parcel;
                # it will not react again until a future explicit transfer API.
                self.world.mechanics.remove(key)
                self.world.geometry.pop(key,None)
                self.thermal.pop(key,None)
                self.thermal_edges=[(a,c,g) for a,c,g in self.thermal_edges if a!=key and c!=key]
                self.heat_field_links=[(a,f,c,g) for a,f,c,g in self.heat_field_links if a!=key]
                # Links requiring a live structural body cannot be restored once
                # that body has been consumed. The parcel/gas mass remains owned.
                self.oxygen_links=[link for link in self.oxygen_links if link[0]!=key]
                self.reaction_heat_links=[link for link in self.reaction_heat_links if link[0]!=key]
                self.gas_source_links=[link for link in self.gas_source_links if link[0]!=key]
                self.surface_exchange_links=[link for link in self.surface_exchange_links if link.body_id!=key]
                self.reactive_sensible_links=[link for link in self.reactive_sensible_links if link.body_id!=key]
        for key,m in list(self.world.mixture.items()):
            if key not in self.thermal:continue
            t=self.thermal[key]
            events=self.reactor.step(m,t.temp_k,dt)
            q=sum(e.energy_j for e in events)
            t.add_energy(q)
            self.diagnostics.chemical_events+=len(events)
            self.diagnostics.reaction_heat_j+=q
