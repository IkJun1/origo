"""Surface water, soil, sediment, snow and terrain excavation stages (F, W)."""
from __future__ import annotations
import math
import numpy as np
from systema.f_fluids.fluids import SurfaceWater
from systema.m_matter.materials import get_material
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.f_fluids.water_cycle import HydrologicCycle
from systema.f_fluids.sediment import TerrainSedimentLayer
from systema.f_fluids.snowpack import Snowpack2D
from systema.t_thermal.snow_thermal import SnowThermalLink, MELT_J_PER_M3, FUSION_K


class TerrainWaterStages:
    """Surface water, soil, sediment, snow and terrain excavation stages (F, W).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """

    def register_terrain_water(self, origin_xy, shape, dx, initial_depth_m=0.):
        """Sample World terrain onto a conservative local water routing grid.

        Water depth and sampled bed use identical X/Y cell indexing. Terrain
        remains read-only for routing; erosion and infiltration require an
        explicit future mass/energy owner and are not claimed here.
        """
        if self.world.terrain is None:
            raise RuntimeError('enable world terrain before registering terrain water')
        if self.water is not None:
            raise ValueError('water field already registered')
        if not math.isfinite(float(initial_depth_m)) or initial_depth_m<0:
            raise ValueError('invalid initial surface water depth')
        bed=self.world.terrain.grid(origin_xy,shape,dx)
        self.water=SurfaceWater(np.full(bed.shape,float(initial_depth_m)),bed,float(dx))
        self.water_origin_xy=tuple(float(v) for v in origin_xy)
        return self.water

    def register_terrain_sediment(self, *, initial_bed_depth_m=.08,
                                  dry_density_kg_m3=1600.,
                                  erosion_rate_m_s=2e-5,
                                  settling_rate_s=.02):
        """Opt-in finite sediment owner attached to authoritative terrain.

        Refuse mismatched water grids; a native engine follows the moving surface.
        The procedural geological substrate is not consumed by this model.
        """
        if self.world.terrain is None or self.water is None:
            raise RuntimeError('sediment requires shared terrain and surface water')
        if self.world.terrain.sediment_layer is not None:
            raise ValueError('sediment layer already registered')
        layer=TerrainSedimentLayer.uniform(
            self.water.depth.shape,self.water_origin_xy,self.water.dx,
            initial_bed_depth_m,dry_density_kg_m3=dry_density_kg_m3,
            erosion_rate_m_s=erosion_rate_m_s,
            settling_rate_s=settling_rate_s)
        self.world.terrain.sediment_layer=layer
        # All previously rooted plants and their static collision geometry
        # must move immediately to the raised soil surface, not on first rain.
        self._refresh_mobile_terrain()
        return layer

    def _refresh_mobile_terrain(self):
        """Keep water, local roots and existing static stem colliders in one world."""
        if (self.world.terrain is None or
            (self.world.terrain.sediment_layer is None
             and self.world.terrain.snowpack is None)):
            return
        if self.water is None:
            raise RuntimeError('mobile terrain lost its water field')
        self.water.terrain=self.world.terrain.grid(
            self.water_origin_xy,self.water.depth.shape,self.water.dx)
        if self.local_plants is not None:
            for plant in self.local_plants.plants.values():
                x,y,old_z=plant.position_m
                new_z=self.world.terrain.height(x,y)
                plant.position_m=(x,y,new_z)
                link=self.plant_colliders.get(plant.id)
                if link is not None:
                    self.world.mechanics.bodies[link.body_id].position[2]+=(new_z-old_z)

    def _mobile_soil(self):
        if (self.world.terrain is None
            or self.world.terrain.sediment_layer is None or self.water is None):
            raise RuntimeError('terrain material transfer needs a registered finite sediment owner')
        return self.world.terrain.sediment_layer

    def mobile_soil_and_debris_mass_kg(self):
        """Audit SAME-material soil in the mobile terrain and detached debris."""
        layer=self._mobile_soil()
        return layer.total_mass_kg+float(self.world.debris.get('soil',{}).get('mass_kg',0.))

    def excavate_soil(self,at_xy,radius_m,work_j,*,tool_material='iron'):
        """Remove finite, tool-work-limited loose soil; transfer to SOIL debris.

        This is a physical inventory operation for explicit tool/agent
        simulators, NOT a cognitive recipe or an instant agent action.
        Consolidated lithology below this finite deposit cannot be mined here.
        """
        layer=self._mobile_soil()
        xy=np.asarray(at_xy,dtype=float)
        radius=float(radius_m)
        work=float(work_j)
        if (xy.shape!=(2,) or not np.isfinite(xy).all() or
            not math.isfinite(radius) or radius<=0 or
            not math.isfinite(work) or work<0):
            raise ValueError('invalid finite terrain excavation coordinates/work')
        tool=get_material(tool_material)
        soil=get_material('soil')
        ratio=min(1.,tool.hardness/max(soil.hardness,1.))
        # Quasi-static shear resistance has dimensions Pa = J/m^3.
        # The pre-existing abrasion coefficient specific_wear (m^3/J)
        # represented high-energy surface wear, NOT loose soil digging.
        # A reference factor of 2 represents nonideal cutting/shear work.
        resistance_j_m3=max(1.,2.*soil.yield_strength)
        energy_limited_volume=work*ratio/resistance_j_m3
        if not math.isfinite(energy_limited_volume):
            raise ValueError('terrain removal energy budget is not finite')
        i,j=np.indices(layer.bed_m3.shape)
        cx=layer.origin_xy[0]+(i+.5)*layer.dx
        cy=layer.origin_xy[1]+(j+.5)*layer.dx
        mask=(cx-xy[0])**2+(cy-xy[1])**2<=radius**2
        if not mask.any():
            raise ValueError('excavation footprint is outside finite mobile soil')
        available=float(layer.bed_m3[mask].sum())
        if available<=0 or energy_limited_volume<=0:
            return 0.
        volume=min(available,energy_limited_volume)
        fraction=volume/available
        transfer=layer.bed_m3[mask]*fraction
        removed=float(transfer.sum())*layer.dry_density
        if not math.isfinite(removed):
            raise FloatingPointError('nonfinite loose soil excavation')
        # The source and destination quantities are both checked before
        # applying the paired mass transfer.
        debris=self.world.debris.get('soil',{'mass_kg':0.,'momentum_kg_m_s':[0.,0.,0.]})
        next_mass=float(debris['mass_kg'])+removed
        if not math.isfinite(next_mass):
            raise FloatingPointError('soil debris ledger overflow')
        layer.bed_m3[mask]-=transfer
        ledger=self.world.debris.setdefault('soil',{'mass_kg':0.,
                                                     'momentum_kg_m_s':[0.,0.,0.]})
        ledger['mass_kg']=next_mass
        self.diagnostics.terrain_excavated_mass_kg+=removed
        self.diagnostics.terrain_excavation_work_j+=work*(volume/energy_limited_volume)
        self._refresh_mobile_terrain()
        return removed

    def enable_terrain_impact_excavation(self, *, min_impact_speed_m_s=.5,
                                         dissipated_energy_fraction=.25):
        """Opt into CPU contact-driven loose soil disturbance.

        Ground impact energy is bounded by BOTH normal impulse energy and
        available preimpact translational kinetic energy. It is NOT measured
        fracture work. No excavation occurs for resting contact, snow, bedrock
        or unsupported native impacts.
        """
        self._mobile_soil()
        speed=float(min_impact_speed_m_s)
        fraction=float(dissipated_energy_fraction)
        if (not math.isfinite(speed) or speed<=0 or
            not math.isfinite(fraction) or not 0<fraction<=1):
            raise ValueError('invalid impact excavation threshold or energy fraction')
        self.terrain_impact_params=dict(
            min_impact_speed_m_s=speed,
            dissipated_energy_fraction=fraction)
        return dict(self.terrain_impact_params)

    def _terrain_contact_excavation(self,contacts):
        params=self.terrain_impact_params
        if params is None:
            return
        layer=self._mobile_soil()
        for c in contacts:
            if c.b is not None or c.impulse<=0:
                continue
            speed=abs(float(c.relative_speed))
            impulse=float(c.impulse)
            if not math.isfinite(speed) or not math.isfinite(impulse):
                raise FloatingPointError('nonfinite ground impact data')
            if speed<params['min_impact_speed_m_s']:
                continue
            body=self.world.mechanics.bodies.get(c.a)
            if body is None or body.static:
                continue
            xy=np.asarray(c.point,dtype=float)[:2]
            if (xy.shape!=(2,) or not np.isfinite(xy).all()
                or self.world.surface_at(float(xy[0]),float(xy[1])).material!='soil'):
                continue
            # Never attempt work outside the explicit mobile sediment patch.
            i=(xy[0]-layer.origin_xy[0])/layer.dx-.5
            j=(xy[1]-layer.origin_xy[1])/layer.dx-.5
            if not (-.5<=i<layer.bed_m3.shape[0]-.5 and
                    -.5<=j<layer.bed_m3.shape[1]-.5):
                continue
            energy=min(.5*body.mass*speed**2,
                       impulse**2/max(2*body.mass,1e-12),1e7)
            work=energy*params['dissipated_energy_fraction']
            if work<=0:
                continue
            radius=max(body.radius, .75*self.water.dx)
            removed=self.excavate_soil(xy,radius,work,
                                       tool_material=body.material)
            if removed>0:
                self.diagnostics.terrain_contact_excavations+=1

    def place_soil_debris(self,cell,mass_kg,*,suspended=False):
        """Put explicitly detached stationary soil into bed or wetted water.

        Unknown kinetic momentum is never silently discarded. A moving
        fragment needs an external collision/settling handoff before this API.
        """
        layer=self._mobile_soil()
        if (len(cell)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,np.integer))
                               for v in cell)):
            raise ValueError('invalid soil placement cell')
        i,j=map(int,cell)
        if not (0<=i<layer.bed_m3.shape[0] and 0<=j<layer.bed_m3.shape[1]):
            raise ValueError('soil placement outside finite terrain')
        mass=float(mass_kg)
        if not math.isfinite(mass) or mass<0:
            raise ValueError('invalid soil debris transfer mass')
        if mass==0:return 0.
        debris=self.world.debris.get('soil')
        if debris is None or mass>float(debris['mass_kg'])+1e-10:
            raise ValueError('not enough detached soil in debris owner')
        momentum=np.asarray(debris.get('momentum_kg_m_s',[0,0,0]),dtype=float)
        if momentum.shape!=(3,) or not np.isfinite(momentum).all() or np.linalg.norm(momentum)>1e-12:
            raise RuntimeError('cannot silently discard debris linear momentum during placement')
        if suspended and self.water.depth[i,j]<=1e-9:
            raise ValueError('cannot suspend detached soil in a dry cell')
        amount=mass/layer.dry_density
        array=layer.suspended_m3 if suspended else layer.bed_m3
        if not math.isfinite(float(array[i,j]+amount)) or (
            not suspended and (array[i,j]+amount)/layer.dx**2>10.):
            raise ValueError('placed soil exceeds finite supported layer thickness')
        array[i,j]+=amount
        debris['mass_kg']=max(0.,float(debris['mass_kg'])-mass)
        self.diagnostics.terrain_placed_mass_kg+=mass
        self._refresh_mobile_terrain()
        return mass

    def register_snowpack(self, *, initial_swe_depth_m=0.,
                          snow_density_kg_m3=300.,
                          melt_rate_m_s_k=2e-7):
        """Register winter snow as an additional finite water owner.

        Initial SWE is part of the initial inventory. Every later snowfall
        draws from the finite atmospheric reservoir of HydrologicCycle.
        """
        if (self.world.terrain is None or self.water is None
            or self.soil_water is None or self.hydrologic_cycle is None):
            raise RuntimeError('snowpack needs terrain and finite water cycle')
        if self.world.terrain.snowpack is not None:
            raise ValueError('snowpack already registered')
        snow=Snowpack2D.uniform(
            self.water.depth.shape,self.water_origin_xy,self.water.dx,
            initial_swe_depth_m=initial_swe_depth_m,
            snow_density_kg_m3=snow_density_kg_m3,
            melt_rate_m_s_k=melt_rate_m_s_k)
        self.world.terrain.snowpack=snow
        self._refresh_mobile_terrain()
        return snow

    def link_snow_thermal_melt(self,body_id,cell,*,conductance_w_k=100.,reach_m=.05):
        """A heat-owning physical body may melt only its adjacent finite snow."""
        if body_id not in self.thermal or body_id not in self.world.mechanics.bodies:
            raise ValueError('snow heat source needs a registered thermal body')
        if self.world.terrain is None or self.world.terrain.snowpack is None or self.water is None:
            raise ValueError('snow heat link requires finite snow and liquid water')
        link=SnowThermalLink(body_id,cell,conductance_w_k,reach_m)
        if link.cell[0]>=self.water.depth.shape[0] or link.cell[1]>=self.water.depth.shape[1]:
            raise ValueError('snow heat contact outside local grid')
        if any(l.body_id==body_id and l.cell==link.cell for l in self.snow_heat_links):
            raise ValueError('duplicate snow heat contact link')
        self.snow_heat_links.append(link)
        return link

    def _snow_heat_step(self,dt):
        """Paired body sensible heat -> snow fusion with finite staged budgets."""
        if not self.snow_heat_links:return
        seconds=float(dt)
        if not math.isfinite(seconds) or seconds<=0:
            raise ValueError('invalid snow heat integration time')
        if self.world.terrain is None or self.world.terrain.snowpack is None:
            raise RuntimeError('snow thermal links lost their snow owner')
        if self.water is None:
            raise RuntimeError('snow heat needs liquid/terrain owners')
        snow=self.world.terrain.snowpack
        staged_snow=snow.swe_m3.copy()
        staged_liquid=self.water.depth.copy()
        temps={key:float(self.thermal[key].temp_k)
               for key in {link.body_id for link in self.snow_heat_links}}
        heat_total=0.
        melt_total=0.
        for link in self.snow_heat_links:
            body=self.world.mechanics.bodies.get(link.body_id)
            node=self.thermal.get(link.body_id)
            if body is None or node is None:
                raise RuntimeError('snow heat link lost body or energy owner')
            i,j=link.cell
            if i>=staged_snow.shape[0] or j>=staged_snow.shape[1]:
                raise ValueError('snow thermal cell outside grid')
            x=snow.origin_xy[0]+(i+.5)*snow.dx
            y=snow.origin_xy[1]+(j+.5)*snow.dx
            ground=self.world.terrain.height(x,y)
            distance=float(np.linalg.norm(body.position-np.array((x,y,ground))))
            if not math.isfinite(distance):
                raise FloatingPointError('invalid snow heat source position')
            if distance>body.radius+link.reach_m:continue
            temp=temps[link.body_id]
            capacity=float(node.mass*node.heat_capacity)
            if not math.isfinite(capacity) or capacity<=0 or not math.isfinite(temp) or temp<=0:
                raise ValueError('invalid local heat capacity or temperature')
            if temp<=FUSION_K or staged_snow[i,j]<=0:continue
            q=min(link.conductance_w_k*(temp-FUSION_K)*seconds,
                  capacity*(temp-FUSION_K),staged_snow[i,j]*MELT_J_PER_M3)
            if not math.isfinite(q) or q<0:
                raise FloatingPointError('invalid snow fusion work')
            moved=q/MELT_J_PER_M3
            staged_snow[i,j]-=moved
            staged_liquid[i,j]+=moved/(self.water.dx**2)
            temps[link.body_id]=temp-q/capacity
            heat_total+=q
            melt_total+=moved
        if (not np.isfinite(staged_snow).all() or not np.isfinite(staged_liquid).all()
            or (staged_snow< -1e-12).any() or (staged_liquid<0).any()
            or not all(math.isfinite(x) and x>0 for x in temps.values())):
            raise FloatingPointError('invalid staged thermal snow owners')
        water_before=float(snow.swe_m3.sum()+self.water.depth.sum()*self.water.dx**2)
        water_after=float(staged_snow.sum()+staged_liquid.sum()*self.water.dx**2)
        if not math.isclose(water_before,water_after,rel_tol=1e-12,abs_tol=1e-10):
            raise ArithmeticError('heat-driven snow melting created or lost water')
        self.water.depth=staged_liquid
        snow.swe_m3=staged_snow
        snow.linked_thermal_melt_j+=heat_total
        snow.total_melt_m3+=melt_total
        self.diagnostics.snow_linked_thermal_melt_j+=heat_total
        self.diagnostics.snow_melted_m3+=melt_total
        for key,temp in temps.items():
            self.thermal[key].temp_k=temp
            self.world.mechanics.bodies[key].temperature=temp
        if melt_total>0:self._refresh_mobile_terrain()

    def register_terrain_soil(self, *, depth_m=1., porosity=.35, saturation=.3,
                              infiltration_m_s=2e-6,
                              hydraulic_diffusivity_m2_s=0.):
        """A conserved water owner with the same XY grid as SurfaceWater."""
        if self.world.terrain is None or self.water is None:
            raise RuntimeError('enable terrain and register terrain water first')
        if self.soil_water is not None:
            raise ValueError('soil water grid already registered')
        soil=SoilWaterGrid.uniform(self.water.depth.shape,self.water.dx,
                                   depth_m=depth_m,porosity=porosity,
                                   saturation=saturation,infiltration_m_s=infiltration_m_s,
                                   hydraulic_diffusivity_m2_s=hydraulic_diffusivity_m2_s)
        self.soil_water=soil
        return soil

    def register_hydrologic_cycle(self, *, rainfall_rate_m_s=0.,
                                  evaporation_rate_m_s=0.,
                                  initial_atmospheric_water_m3=0.):
        """Finite regional atmospheric water reservoir and explicit transfers.

        Water added to the atmospheric owner is part of the INITIAL budget;
        after enabling the model, rain never draws water from an infinite bath.
        """
        if self.water is None or self.soil_water is None:
            raise RuntimeError('surface and soil water owners must be registered first')
        if self.hydrologic_cycle is not None:
            raise ValueError('hydrologic cycle already registered')
        cycle=HydrologicCycle(rainfall_rate_m_s,evaporation_rate_m_s)
        initial=float(initial_atmospheric_water_m3)
        if not math.isfinite(initial) or initial<0:
            raise ValueError('initial atmospheric water must be finite and nonnegative')
        self.soil_water.atmospheric_water_m3+=initial
        self.hydrologic_cycle=cycle
        return cycle
            # Mixture is an isolated chemical parcel incl. gases. Does not imply
            # geometry/bulk-mass update until phase transport is implemented.
    def _water_step(self,dt):
        if self.water is None:return
        if self.hydrologic_cycle is not None:
            if self.soil_water is None:
                raise RuntimeError('hydrologic cycle missing soil owner')
            snow=(self.world.terrain.snowpack
                  if self.world.terrain is not None else None)
            report=self.hydrologic_cycle.exchange(
                self.water,self.soil_water,dt,snowpack=snow,
                ambient_k=self.ambient_k if snow is not None else None)
            self.diagnostics.atmosphere_rain_m3+=report['rain_m3']
            self.diagnostics.surface_evaporation_m3+=report['evaporation_m3']
            self.diagnostics.snow_accumulated_m3+=report['snowfall_m3']
            self.diagnostics.snow_melted_m3+=report['melt_m3']
            if snow is not None:
                self._refresh_mobile_terrain()
        sediment=(self.world.terrain.sediment_layer
                  if self.world.terrain is not None else None)
        prior_water=self.water.depth.copy() if sediment is not None else None
        fluxes=self.water.step(dt,return_flux=(sediment is not None))
        if sediment is not None:
            result=sediment.step(self.water,dt,prior_water,fluxes)
            self.diagnostics.sediment_entrained_kg+=result['eroded_m3']*sediment.dry_density
            self.diagnostics.sediment_settled_kg+=result['deposited_m3']*sediment.dry_density
            self.diagnostics.sediment_advected_kg+=result['advected_m3']*sediment.dry_density
            self._refresh_mobile_terrain()
        if self.soil_water is not None:
            amount=self.soil_water.infiltrate(self.water,dt)
            self.diagnostics.soil_infiltrated_m3+=amount
            self.diagnostics.soil_diffusion_substeps+=self.soil_water.lateral_diffusion(
                dt,self.water.dx)
            if self.local_plants is not None:
                flux=self.local_plants.step(self.soil_water,dt,ambient_k=self.ambient_k,
                                            insolation=self.local_insolation,
                                            per_plant_insolation=self._plant_light_for_step())
                self.diagnostics.plant_carbon_assimilated_kg+=flux['assimilated_kg']
                self.diagnostics.plant_water_transpired_m3+=flux['transpired_m3']
                self._sync_plant_colliders()
