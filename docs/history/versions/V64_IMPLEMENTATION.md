System A v0.64 — optional scalar physical gripper load sensory feedback

The rigid-body spring/dashpot force calculation is now one PURE prediction shared by CPU Mechanics and an optional body-local tactile measurement. Its magnitude in Newtons can be read without modifying the World. BodyPort.observe exposes the scalar only when physical proprioception is requested. The strict, versioned sensory protocol includes the scalar grip_load_n but never the target object ID, global pose, object material or geometry. A separate agent_grip_feedback.py process adapts a local motor force based solely on observed tension while keeping a real 3D voxel attached.

This is a reduced virtual strain-gauge reading of a compliant spring, not a calibrated multi-sensor hand pressure map or somatosensory neurobiology. It does not itself close thermodynamic damping or motor work energy budgets.
