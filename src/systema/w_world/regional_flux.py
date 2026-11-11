"""Chronological conservative transfers between persistent regional stores.

This ledger does not invent a physical water flux. A hydrology/ecology solver
computes a nonnegative transfer and registers it here, at a declared arrival
time. A transfer has one debit and one credit, is applied exactly once, and is
independent of observer chunk-loading order. SI units are determined by the
resource key (e.g. water_m3, carbon_kg, energy_j).
"""
from __future__ import annotations
from dataclasses import dataclass,field
import math

@dataclass(frozen=True)
class Transfer:
    source:tuple[int,int]
    target:tuple[int,int]
    resource:str
    quantity:float
    day:int
    transfer_id:str

@dataclass
class RegionalFluxLedger:
    balances:dict[tuple[int,int],dict[str,float]]=field(default_factory=dict)
    pending:list[Transfer]=field(default_factory=list)
    current_day:int=0
    applied_ids:set[str]=field(default_factory=set)
    def seed(self,region,resource,quantity):
        if self.current_day!=0 or self.pending or self.applied_ids:
            raise RuntimeError('initial conditions must be defined before transport starts')
        self._validate(region,resource,quantity)
        previous=self.balances.get(tuple(region),{}).get(resource,0.)
        if not math.isfinite(previous) or previous<0:raise ValueError('invalid seed inventory')
        new=previous+quantity
        if not math.isfinite(new):raise ValueError('seed inventory overflow')
        self.balances.setdefault(tuple(region),{})[resource]=new
    @staticmethod
    def _validate(region,resource,quantity):
        if len(region)!=2 or not all(isinstance(i,int) and 0<=i<64 for i in region):
            raise ValueError('invalid region')
        if not isinstance(resource,str) or not resource:raise ValueError('invalid resource')
        if not math.isfinite(quantity) or quantity<0:raise ValueError('nonnegative finite quantity required')
    def plan(self,source,target,resource,quantity,day,transfer_id):
        self._validate(source,resource,quantity);self._validate(target,resource,quantity)
        if tuple(source)==tuple(target):raise ValueError('self transfer is unnecessary')
        if int(day)!=day or day<self.current_day:raise ValueError('cannot transfer to the past')
        if not transfer_id or transfer_id in self.applied_ids or any(x.transfer_id==transfer_id for x in self.pending):
            raise ValueError('duplicate or invalid transfer id')
        tx=Transfer(tuple(source),tuple(target),resource,float(quantity),int(day),str(transfer_id))
        self.pending.append(tx)
        return tx
    def catch_up(self,target_day):
        if int(target_day)!=target_day or target_day<self.current_day:raise ValueError('time must advance')
        # Transactional commit: a later overdraw may not partially apply earlier
        # transfers. The whole chronological batch either commits or rolls back.
        due=sorted((x for x in self.pending if x.day<target_day),key=lambda x:(x.day,x.transfer_id))
        staged={key:dict(data) for key,data in self.balances.items()}
        applied=set(self.applied_ids)
        for tx in due:
            available=staged.get(tx.source,{}).get(tx.resource,0.)
            if not math.isfinite(available) or available<0:
                raise ValueError('invalid source inventory')
            if tx.quantity>available+1e-10*max(1.,available):
                raise ValueError(f'insufficient {tx.resource} at {tx.source} for {tx.transfer_id}')
            # Tiny tolerated source overdraw from floating point rounding must
            # never mint inventory: credit only what was actually debited.
            debit=min(tx.quantity,available)
            if not math.isfinite(debit) or debit<0:
                raise ValueError('invalid source inventory')
            dest=staged.setdefault(tx.target,{})
            new_target=dest.get(tx.resource,0.)+debit
            if not math.isfinite(new_target):
                raise ValueError('recipient inventory overflow')
            staged.setdefault(tx.source,{})[tx.resource]=available-debit
            dest[tx.resource]=new_target
            applied.add(tx.transfer_id)
        self.balances=staged
        self.applied_ids=applied
        self.pending=[x for x in self.pending if x.transfer_id not in applied]
        self.current_day=int(target_day)
    def total(self,resource):return sum(b.get(resource,0.) for b in self.balances.values())
    def to_dict(self):
        return dict(current_day=self.current_day,
                    balances=[dict(x=x,y=y,resources=b) for (x,y),b in sorted(self.balances.items())],
                    pending=[dict(source=list(t.source),target=list(t.target),resource=t.resource,
                                  quantity=t.quantity,day=t.day,transfer_id=t.transfer_id) for t in self.pending],
                    applied_ids=sorted(self.applied_ids))
    @classmethod
    def from_dict(cls,d):
        obj=cls(current_day=int(d.get('current_day',0)))
        obj.balances={(x['x'],x['y']):dict(x['resources']) for x in d.get('balances',[])}
        obj.pending=[Transfer(tuple(x['source']),tuple(x['target']),x['resource'],x['quantity'],x['day'],x['transfer_id']) for x in d.get('pending',[])]
        obj.applied_ids=set(d.get('applied_ids',[]))
        return obj
