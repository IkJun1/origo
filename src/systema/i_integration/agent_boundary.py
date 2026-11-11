"""A/B/C protocol boundary for out-of-process developmental agents.

The host owns World and BodyPort. The agent receives JSON-only sensory frames and
can request a bounded set of motor/acoustic actions. This is an API boundary,
NOT an operating-system sandbox; untrusted agents require OS/container isolation.
"""
from __future__ import annotations

import base64
import json
import math
import subprocess
import threading
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from systema.i_integration.interfaces import BodyPort, SensoryFrame
from systema.o_optics.optics import Camera

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 8 * 1024 * 1024
MAX_FORCE_N = 2000.0


class AgentProtocolError(ValueError):
    """Malformed or disallowed message from an agent process."""


def _finite_float(value, name: str, minimum=None, maximum=None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AgentProtocolError(f"{name} must be a number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise AgentProtocolError(f"{name} out of range") from exc
    if not math.isfinite(value) or (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise AgentProtocolError(f"{name} out of range")
    return value


def encode_frame(frame: SensoryFrame) -> dict:
    """Return only sensory data. No entity IDs, materials, world seed or handles."""
    rgb = np.asarray(frame.rgb)
    audio = np.asarray(frame.audio_pressure_pa, dtype=np.float32)
    contacts = np.asarray(frame.contact_impulses_ns, dtype=np.float32)
    if rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.dtype != np.uint8:
        raise ValueError("RGB sensor must be uint8 HxWx3")
    if audio.ndim != 1 or contacts.ndim != 1 or not np.isfinite(audio).all() or not np.isfinite(contacts).all():
        raise ValueError("invalid sensor arrays")
    msg = {
        "protocol": PROTOCOL_VERSION,
        "kind": "observation",
        "time_s": _finite_float(frame.time_s, "time_s"),
        "rgb_shape": list(rgb.shape),
        "rgb_u8_b64": base64.b64encode(rgb.tobytes()).decode("ascii"),
        "audio_f32_b64": base64.b64encode(audio.tobytes()).decode("ascii"),
        "contact_impulses_f32_b64": base64.b64encode(contacts.tobytes()).decode("ascii"),
        "body_temperature_k": None if frame.body_temperature_k is None else _finite_float(frame.body_temperature_k, "body_temperature_k"),
    }
    if frame.gyro_rad_s_local is not None or frame.gravity_direction_local is not None:
        gyro=np.asarray(frame.gyro_rad_s_local,dtype=float)
        gravity=np.asarray(frame.gravity_direction_local,dtype=float)
        if (gyro.shape!=(3,) or gravity.shape!=(3,)
            or not np.isfinite(gyro).all() or not np.isfinite(gravity).all()):
            raise ValueError('nonfinite local proprioception')
        msg['gyro_rad_s_local']=[float(x) for x in gyro]
        msg['gravity_direction_local']=[float(x) for x in gravity]
    if frame.grip_load_n is not None:
        msg['grip_load_n']=_finite_float(frame.grip_load_n,'grip_load_n',0.,1e7)
    if len(json.dumps(msg).encode()) > MAX_MESSAGE_BYTES:
        raise ValueError("sensory frame exceeds protocol limit")
    return msg


def validate_action(message: dict) -> dict:
    """Strict action schema: no hidden-state queries or arbitrary commands."""
    if not isinstance(message,dict):
        raise AgentProtocolError("unexpected action fields")
    protocol=message.get("protocol")
    if protocol==1 and type(protocol) is int:
        if set(message)!={"protocol","kind","force_n","sound"}:
            raise AgentProtocolError("unexpected version-1 action fields")
    elif protocol==2 and type(protocol) is int:
        if set(message)!={"protocol","kind","force_n","force_point_local_m","sound"}:
            raise AgentProtocolError("unexpected version-2 action fields")
    elif protocol==3 and type(protocol) is int:
        if set(message)!={"protocol","kind","force_n_local","force_point_local_m","sound"}:
            raise AgentProtocolError("unexpected version-3 action fields")
    elif protocol==4 and type(protocol) is int:
        if set(message)!={"protocol","kind","force_n_local","force_point_local_m","sound","grip"}:
            raise AgentProtocolError("unexpected version-4 action fields")
        if message["grip"] not in ("close","hold","open"):
            raise AgentProtocolError("grip must be close, hold, or open")
        if message["force_point_local_m"] is not None:
            raise AgentProtocolError("version-4 body gripper forces use COM, not arbitrary surface points")
    else:
        raise AgentProtocolError("unsupported protocol")
    if message["kind"]!="action":
        raise AgentProtocolError("unsupported action")
    force_key="force_n_local" if protocol in (3,4) else "force_n"
    force = message[force_key]
    if not isinstance(force, list) or len(force) != 3:
        raise AgentProtocolError(f"{force_key} must be a 3-vector")
    force = [_finite_float(v, "force component", -MAX_FORCE_N, MAX_FORCE_N) for v in force]
    if float(np.linalg.norm(force)) > MAX_FORCE_N:
        raise AgentProtocolError("force magnitude exceeds limit")
    sound = message["sound"]
    if sound is not None:
        if not isinstance(sound, dict) or set(sound) != {"frequency_hz", "amplitude_pa_m", "duration_s"}:
            raise AgentProtocolError("invalid sound schema")
        sound = {
            "frequency_hz": _finite_float(sound["frequency_hz"], "frequency_hz", 20, 20000),
            "amplitude_pa_m": _finite_float(sound["amplitude_pa_m"], "amplitude_pa_m", 0, 100),
            "duration_s": _finite_float(sound["duration_s"], "duration_s", 0.001, 10),
        }
    action={force_key:force,"sound":sound}
    if protocol in (2,3,4):
        local=message["force_point_local_m"]
        if local is not None:
            if not isinstance(local,list) or len(local)!=3:
                raise AgentProtocolError("force_point_local_m must be a 3-vector or null")
            local=[_finite_float(x,"local contact point",-4,4) for x in local]
        action["force_point_local_m"]=local
    if protocol==4:
        action["grip"]=message["grip"]
    return action


def apply_action(port: BodyPort, action: dict) -> None:
    """Validate before mutating world; malformed actions cannot partially apply."""
    validated = validate_action(action)
    if "grip" in validated:
        # This executes a physically limited target-free surface search.
        # V4 guarantees a COM-only motor, so surface-point errors cannot
        # mutate a successfully established grasp after validation.
        port.command_gripper(validated["grip"])
    if "force_n_local" in validated:
        port.apply_local_force(validated["force_n_local"],
                               validated["force_point_local_m"])
    elif "force_point_local_m" in validated and validated["force_point_local_m"] is not None:
        port.apply_surface_force(validated["force_n"],validated["force_point_local_m"])
    else:
        port.apply_force(validated["force_n"])
    if validated["sound"] is not None:
        port.produce_sound(**validated["sound"])


@dataclass
class AgentProcess:
    """Long-lived child process. The child never receives a World reference.

    The agent program must read one JSON line from stdin and write one JSON
    action line to stdout for each observation. Avoid noisy stdout logging.
    """
    argv: Sequence[str]
    timeout_s: float = 15.0

    def __post_init__(self):
        if not self.argv or not all(isinstance(x, str) and x for x in self.argv):
            raise ValueError("argv must be a nonempty sequence of strings")
        self.timeout_s = _finite_float(self.timeout_s, "timeout_s", 0.01, 3600)
        self._process = None
        self._act_lock = threading.Lock()

    def __enter__(self):
        # No shell; subprocess is not an OS sandbox. stdout is reserved for protocol.
        self._process = subprocess.Popen(list(self.argv), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         bufsize=0)
        return self

    def act(self, frame: SensoryFrame) -> dict:
        if not self._act_lock.acquire(blocking=False):
            raise AgentProtocolError("concurrent agent requests are not supported")
        try:
            return self._act_locked(frame)
        finally:
            self._act_lock.release()

    def _act_locked(self, frame: SensoryFrame) -> dict:
        process = self._process
        if process is None or process.poll() is not None:
            raise AgentProtocolError("agent process is not running")
        # Either pipe operation can block, so the same timeout covers both.
        import queue
        payload = (json.dumps(encode_frame(frame), separators=(",", ":")) + "\n").encode()
        replies = queue.Queue(maxsize=1)
        def exchange():
            error_message = "agent closed input"
            try:
                pending = memoryview(payload)
                while pending:
                    count = process.stdin.write(pending)
                    if count is None or count <= 0:
                        raise OSError("agent pipe write made no progress")
                    pending = pending[count:]
                error_message = "agent response read failed"
                replies.put((process.stdout.readline(MAX_MESSAGE_BYTES + 1), None, None))
            except (OSError, ValueError) as exc:
                replies.put((None, error_message, exc))
        threading.Thread(target=exchange, daemon=True).start()
        try:
            response, error_message, exchange_error = replies.get(timeout=self.timeout_s)
        except queue.Empty as exc:
            process.kill()
            process.wait(timeout=2)
            raise AgentProtocolError("agent response timed out") from exc
        if exchange_error is not None:
            raise AgentProtocolError(error_message) from exchange_error
        if not response or len(response) > MAX_MESSAGE_BYTES or not response.endswith(b"\n"):
            raise AgentProtocolError("empty, oversized, or unterminated response")
        try:
            return validate_action(json.loads(response))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AgentProtocolError("invalid agent JSON") from exc

    def __exit__(self, *_):
        if self._process is not None:
            self._process.terminate() if self._process.poll() is None else None
            try:
                self._process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.communicate()
            self._process = None


def observe_and_act(port: BodyPort, camera: Camera, agent: AgentProcess, **observe_options) -> dict:
    """Host-only bridge: observe via B, then apply bounded action to A."""
    action = agent.act(port.observe(camera, **observe_options))
    version=(4 if "grip" in action else
             3 if "force_n_local" in action else
             2 if "force_point_local_m" in action else PROTOCOL_VERSION)
    apply_action(port, {"protocol":version, "kind":"action", **action})
    return action
