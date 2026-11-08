# v0.70 — inspectable measured physics acceptance suite

Run:

    uv run python -m systema physics-audit --out output/physics_audit.json

This command runs independent small CPU simulations for off-axis
nonspherical voxel rotation and angular momentum, body motor work through
an actual spring grip, the energy lost by a real collision, and an
ecological climate/plant/deer/water scene with closed water and carbon
inventories plus exact checkpoint restore. By default it additionally
runs TWO separate sensory-only agent processes carrying one real object.
Each reported residual includes units, measured magnitude and the
per-test acceptance threshold. Violations raise immediately. Pass
--no-agent to skip the subprocess portion.

These tests measure numerical self-consistency only. They DO NOT
establish real-world model accuracy, fully correct fracture, human
anatomy, chemical reactions or a mature ecosystem.
