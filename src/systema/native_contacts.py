"""Strict, observation-only Chrono contact boundary.

Contact reactions are reported by Chrono in its contact-plane frame.  They
are NOT interchangeable with the CPU solver's ``Contact.impulse`` in N*s.
Consequently no wear/sound/energy transfer uses this data without an
independently calibrated impulse conversion.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


def _xyz(vec):
    values = (float(vec.x), float(vec.y), float(vec.z))
    if not all(math.isfinite(value) for value in values):
        raise ValueError('nonfinite Chrono contact vector')
    return values


@dataclass(frozen=True)
class NativeContactObservation:
    body_a: str | None
    body_b: str | None
    point_a_m: tuple[float, float, float]
    point_b_m: tuple[float, float, float]
    normal_a_to_b: tuple[float, float, float]
    reaction_local: tuple[float, float, float]
    reaction_torque_local: tuple[float, float, float]
    separation_m: float
    substep_dt_s: float
    substep_index: int
    backend: str = 'chrono_nsc'

    @property
    def has_calibrated_impulse(self):
        return False  # NSC reaction reporting is not a calibrated CPU impact impulse.

    def to_dict(self):
        return dict(body_a=self.body_a, body_b=self.body_b,
                    point_a_m=list(self.point_a_m), point_b_m=list(self.point_b_m),
                    normal_a_to_b=list(self.normal_a_to_b),
                    reaction_local=list(self.reaction_local),
                    reaction_torque_local=list(self.reaction_torque_local),
                    separation_m=self.separation_m, substep_dt_s=self.substep_dt_s,
                    substep_index=self.substep_index, backend=self.backend,
                    has_calibrated_impulse=False)


def decode_contact(values, resolve_body, dt, substep_index):
    """Decode both 9-arg and 10-arg Chrono report callback signatures.

    The optional tenth argument is the constraint offset in newer bindings.
    ``resolve_body`` MUST recognize each non-null contactable, including ground.
    """
    if len(values) not in (9, 10):
        raise RuntimeError(f'unsupported Chrono contact callback arity: {len(values)}')
    a_pos,b_pos,frame,distance,_radius,force,torque,a_obj,b_obj = values[:9]
    a=resolve_body(a_obj)
    b=resolve_body(b_obj)
    if a is None and b is None:
        raise RuntimeError('native contact does not reference an identified World body')
    xaxis = getattr(frame, 'GetAxisX', None) or getattr(frame, 'Get_A_Xaxis', None)
    if not callable(xaxis):
        raise RuntimeError('Chrono contact frame does not expose its normal axis')
    normal=_xyz(xaxis())
    norm=math.sqrt(sum(x*x for x in normal))
    if not math.isfinite(norm) or abs(norm-1.)>1.e-5:
        raise ValueError('native contact normal must be unit length')
    separation=float(distance)
    if not math.isfinite(separation):
        raise ValueError('nonfinite Chrono contact distance')
    return NativeContactObservation(a,b,_xyz(a_pos),_xyz(b_pos),normal,
                                    _xyz(force),_xyz(torque),separation,float(dt),int(substep_index))


def create_reporter(chrono, collector):
    """Instantiate the SWIG Python subclass required by ReportAllContacts."""
    base=getattr(chrono,'ReportContactCallback', None)
    if base is None:
        container=getattr(chrono,'ChContactContainer',None)
        base=getattr(container,'ReportContactCallback',None)
    if base is None:
        return None

    class Reporter(base):
        def __init__(self):
            super().__init__()
            self.callback_error = None

        def OnReportContact(self, *args):
            # This is called by SWIG/C++. An escaping Python exception may
            # terminate the entire process as Swig::DirectorMethodException.
            # Stop scanning and re-raise on the Python side after returning.
            if self.callback_error is not None:
                return False
            try:
                collector(*args)
            except BaseException as exc:
                self.callback_error = exc
                return False
            return True

    return Reporter()
