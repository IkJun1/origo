from pathlib import Path
p=Path(__file__).parents[1]/'src/systema/coupling.py'
s=p.read_text()
s=s.replace('from .ecology import AnimalController','from .ecology import AnimalController\nfrom .field_solvers import HeatField3D, ElectrostaticField3D, IncompressibleMAC3D')
s=s.replace('        self.ambient_k=293.15','''        self.ambient_k=293.15
        # Optional local 3D fields. They complement, rather than overwrite,
        # global reduced-order region and lumped-object solvers.
        self.heat_fields:dict[str,HeatField3D]={}
        self.electro_fields:dict[str,ElectrostaticField3D]={}
        self.fluid_fields:dict[str,IncompressibleMAC3D]={}
        self.heat_field_links:list[tuple[str,str,tuple[int,int,int],float]]=[]''')
s=s.replace('    def _thermal_step(self,dt):','''    def link_heat_field(self,body_id,field_id,cell,conductance_w_k):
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

    def _thermal_step(self,dt):''')
s=s.replace('        self._thermal_step(dt*.5)\n        self._chemical_step(dt)','        self._thermal_step(dt*.5)\n        self._field_step(dt)\n        self._chemical_step(dt)')
s=s.replace('            diagnostics=vars(self.diagnostics),ambient_k=self.ambient_k)','''            diagnostics=vars(self.diagnostics),ambient_k=self.ambient_k,
            heat_fields={k:v.to_dict() for k,v in self.heat_fields.items()},
            electro_fields={k:v.to_dict() for k,v in self.electro_fields.items()},
            fluid_fields={k:v.to_dict() for k,v in self.fluid_fields.items()},
            heat_field_links=[[b,f,list(cell),g] for b,f,cell,g in self.heat_field_links])''')
s=s.replace("        x.ambient_k=d.get('ambient_k',293.15)\n        return x","""        x.ambient_k=d.get('ambient_k',293.15)
        x.heat_fields={k:HeatField3D.from_dict(v) for k,v in d.get('heat_fields',{}).items()}
        x.electro_fields={k:ElectrostaticField3D.from_dict(v) for k,v in d.get('electro_fields',{}).items()}
        x.fluid_fields={k:IncompressibleMAC3D.from_dict(v) for k,v in d.get('fluid_fields',{}).items()}
        x.heat_field_links=[(b,f,tuple(cell),g) for b,f,cell,g in d.get('heat_field_links',[])]
        return x""")
p.write_text(s)
