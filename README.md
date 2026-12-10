# Origo

**English** · [한국어](README.ko.md)

A research testbed in which AI agents with early-human bodies live in a 3D physics world. The question it is built to study is whether such agents learn to survive, make stone tools, start fires, fire pottery, build shelters, hunt and pass on sounds without being told how. Whether language or culture emerges is the research question. The code does not script that outcome.

| | | |
|---|---|---|
| ![A seeded natural world with trees, stones, two people and animals](docs/images/world.jpg) | ![Fire by friction: rubbing a stick along a fireboard (fire plough)](docs/images/fire_drill.jpg) | ![Stone knapping at a workbench](docs/images/stone_knapping.jpg) |
| Natural world from a seed | Fire by friction (EXP03) | Stone knapping (EXP01) |

## What it is

The project has three parts. This repository holds the world (A) and the body (B).

| Part | What it does | Where |
|---|---|---|
| A — World | Rigid bodies and fracture, terrain and digging, weather, sun and seasons, water, heat and fire, materials, plants, animals and a predator, cooking and decay, observation, recording and replay | this repository |
| B — Body | Body and joint drive, senses (eyes, ears, touch, proprioception, smell, taste), voice, physiology (hunger, thirst, temperature, fatigue, injury, sleep, death) | this repository |
| C — Mind | Perception, learning, memory, decisions, language (neural networks) | separate repository (`origo-mind`, not started) |

- Senses flow world → body → mind. The mind acts only through the body, as forces, torques and grip, release and bind commands. It never edits world state.
- Physical cause comes before graphics. Results come from material properties, shape and applied force and heat. There are no recipes, teleporting interactions or scripted success events.
- Until C exists, scripted controllers drive the bodies. Eleven experiments pass this way: stone tools, wood splitting, fire, building, pottery, farming, hunting, sound, marking, binding and hafting.

## Requirements

**Must already be on the machine** (this repository does not install them)

- Linux x86_64
- An NVIDIA GPU and driver with Vulkan (renders the observer view and the agents' eyes)
- A C++ compiler (tested with g++ 13), `git`, `curl`, `tar`, `bzip2`, `patch`
- Internet access during setup (conda-forge, PyPI, the Jolt source)

**Installed inside the repository** (exact versions in [environment.yml](environment.yml) and [cpp/CMakeLists.txt](cpp/CMakeLists.txt))

| Name | Used for |
|---|---|
| Python 3.12, CMake, Ninja | running and building the C++ core |
| Jolt Physics (C++) | rigid-body physics. The build fetches a pinned commit and applies [cpp/patches/](cpp/patches/) |
| pybind11 | binds the C++ core to Python |
| SAPIEN | rendering (observer view, agents' eyes) |
| NumPy, SciPy | numerics |
| manifold3d, trimesh | geometry (breaking, cutting, shaping clay) |
| pvlib | sun position and sunlight |
| pytest | tests |

## Getting started

Everything installed goes into `.wsenv/` (Python environment, tools, download cache) and `build/` (C++ build) inside the repository. Both are git-ignored. Nothing is installed globally and no shell settings change. Run every command from the repository root.

1. Clone
   ```bash
   git clone https://github.com/IkJun1/origo-world.git
   ```
   ```bash
   cd origo-world
   ```

2. Get micromamba (a single-file conda tool) into `.wsenv/bin/`
   ```bash
   mkdir -p .wsenv && curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C .wsenv bin/micromamba
   ```

3. Create the Python environment in `.wsenv/ws-a` (a few minutes, about 2.3 GB)
   ```bash
   HOME=$PWD/.wsenv/home XDG_CACHE_HOME=$PWD/.wsenv/cache MAMBA_ROOT_PREFIX=$PWD/.wsenv/mamba .wsenv/bin/micromamba create -y -p $PWD/.wsenv/ws-a -f environment.yml
   ```
   The three variables keep micromamba inside the repository. Removing the cache afterwards brings the environment down to 1.7 GB:
   ```bash
   rm -rf .wsenv/cache .wsenv/mamba/pkgs
   ```

4. Build the C++ core (output `src/origo/_core*.so`). After changing C++ code, rerun only the second command.
   ```bash
   PATH=$PWD/.wsenv/ws-a/bin:$PATH cmake -S cpp -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DPython_EXECUTABLE=$PWD/.wsenv/ws-a/bin/python
   ```
   ```bash
   PATH=$PWD/.wsenv/ws-a/bin:$PATH cmake --build build -j "$(nproc)"
   ```

5. Check that it works (observer tests, under a minute)
   ```bash
   .wsenv/ws-a/bin/python -m pytest -q tests/test_i03_observer.py
   ```

6. Watch the experiments in a browser, then open http://127.0.0.1:8000/
   ```bash
   .wsenv/ws-a/bin/python tools/exp_view.py --web 8000
   ```
   - Switch experiments from the list at the top left. Controls are the buttons at the bottom and `?` (key list). Double-click pokes the object under the cursor.
   - From another computer, use an SSH tunnel (`ssh -L 8000:127.0.0.1:8000 <this machine>`) or VS Code port forwarding.
   - Options: an experiment number to start with (for example `tools/exp_view.py 07 --web 8000`), `--sim 600` simulated seconds (default 3600), `--size 1280x720`, `--noise-seed N`.

### More commands

- Walk around a seeded natural world (map at `/map`): `.wsenv/ws-a/bin/python tools/world_view.py --web 8000`. `--seed N` gives a different world and `--speed 8` runs faster. Use "Place" at the top left to put people, animals, stones or trees on the ground, and "My character" (`j`) to steer one person (`w s a d` walk, Shift run, drag to look, `e` pick up or drop, `z` crouch, `j` stop).
- Drive agents from your own code, the way C will: [examples/c_example.py](examples/c_example.py) (no screen) and [examples/c_view.py](examples/c_view.py) (browser view).
- Full test suite (about 12 minutes, uses the GPU): `.wsenv/ws-a/bin/python -m pytest -q`
- Speed regression (P08): `.wsenv/ws-a/bin/python bench/p03.py`
- Experiment success over several noise seeds: `PYTHONPATH=src .wsenv/ws-a/bin/python -m origo.experiments.seeds exp01 exp07 --seeds 0 1 2 3 4`

## Repository layout

| Path | Contents |
|---|---|
| `src/origo/` | Python package. One folder per field: `w_world` (world loop, chunks, sky, runner), `k_mech` (bodies and joints), `s_solids` (fracture, clay), `m_matter` (materials), `f_fluids` (water, air, soil), `t_thermal` (heat, fire), `c_chem` (food, eating, cooking), `o_optics` (rendering, skins), `a_acoustics` (sound), `g_ecology` (plants, animals, predators), `b_body` (body, senses, physiology, the `Env` API for C), `i_interface` (observer, contracts), `experiments` (scripted scenes) |
| `cpp/` | C++ core: Jolt Physics, contact patch, per-step hooks, snapshots |
| `tests/` | pytest suite, one file per requirement ID (for example `test_g06_predator.py`) |
| `tools/` | browser viewers: `exp_view.py` (experiments), `world_view.py` (natural world and sandbox) |
| `bench/` | speed measurements (`p03.py` is the P08 regression run) |
| `examples/` | how a mind (C) connects through `Env` |
| `docs/` | design documents, in Korean (index: [docs/README.md](docs/README.md)) |

The previous implementation and the engine-survey code are kept under the git tag `archive`.

## Documentation

The design documents are written in Korean. Start at [docs/README.md](docs/README.md). The main ones:

- [REQUIREMENTS.md](docs/REQUIREMENTS.md): experiments, requirements and pass criteria
- [ARCHITECTURE.md](docs/ARCHITECTURE.md): structure, measurements and the decision log (A1–A143)
- [B_REQUIREMENTS.md](docs/B_REQUIREMENTS.md): the body, senses and the body-to-mind contract
- [ACCURACY_TARGET.md](docs/ACCURACY_TARGET.md): accuracy grades used for test tolerances

## Removing it

Deleting the repository folder removes everything. To keep the repository and remove only the installation:

```bash
rm -rf .wsenv build src/origo/_core*.so
```

The only file left outside the repository is `~/.sapien/imgui.ini`, written when SAPIEN's window mode is used (window-mode tests use it, the browser view does not). The GPU driver may keep its own shader cache under your home directory.

## License

[MIT](LICENSE)
