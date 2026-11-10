# System A — implementation journal (2026-11-07)

## Objectives / non-negotiables
- Physics-first persistent 3D world; visualization merely object-identifiable.
- Eight fields: rigid/classical, deformable/materials, fluid, thermal, chemical, optics, acoustics, electromagnetism.
- Materials change and retain history; no predefined crafting success recipes.
- Deterministic 8192m x 8192m lazily generated regions; neglected regions advanced on revisit.
- Plants, animals, microbes, representative pathogens. Animal controller rule-based, no independently trained animal intelligence.
- Body/C boundaries support raw sensory channels, no environment ground-truth labels to C.

## Work done
1. Read previous technical survey; checked current Chrono/Newton installation. PyChrono prefers conda; `projectchrono` on PyPI is placeholder. Newton PyPI available with Warp dependency, GPU runtime depends on driver version.
2. Host observed: 5 CPU cores, approximately 5.8 GiB RAM, Python 3.13.5, no accessible NVIDIA GPU, numpy/scipy/trimesh/pytest/PIL installed.
3. Built Python 3.11+ installable source package, per-field physics modules, world state/regions/save restore, sensory ports, demo CLI.
4. Initial validation: 35 tests passed, 2s integrated CPU run: 240 steps, 309 contacts; 2500-step benchmark about 8.1k lightweight steps/s on the container. This is NOT a high-fidelity solver benchmark.
5. Added conditional PyChrono and Newton sphere adapters, plus HPC probe and setup scripts. Neither external engine installed or smoke-tested here.

## Current blockers / remaining work
- Reduced-order voxel wear / plane fracture is an implemented geometric proxy, not calibrated damage mechanics (FEM/XFEM/MPM/Peridynamics).
- Sphere-based reference rigid contact is not suitable for unconstrained arbitrary re-meshed geometry, articulated humans, or dynamic contact topology.
- 2D conservative surface flow is not CFD/FSI; domain boundary exchange not implemented.
- Lumped heat model, finite reaction network, RGB raycasting, simple acoustic propagation and lumped DC circuit: usable reference implementations, not full field solvers.
- Mixture chemistry does not yet transport gas/ash or update entire solid geometry according to reacted mass; thermal/electrical world coupling incomplete.
- World long-term climate and regional ecology computed lazily, but inter-region fire/hydrological spreading and replay of uncomputed arbitrary histories remain approximations.
- External Chrono/Newton adapter compatibility cannot be asserted without actual package installation and tests on user workstation.

## Continue from here
1. Run `bash scripts/test_all.sh`, read `docs/STATUS.md` for verified vs unverified matrix.
2. Compare candidate external engines using `python scripts/check_backends.py` in conda/PyChrono and venv/Newton separately.
3. Improve shape-to-collision solver integration and material phase transport.
4. Add realistic biome/ecosystem individual geometry, nontrivial 3D scene export.
5. Implement cross-tile deterministic event/flux scheduler and strengthen invariants.

## Implementation continuation (same session, 2026-11-07)
6. Implemented optional engine adapters based on current official APIs and a smoke-probe script. Attempted `pip install newton` in current container; failed because package registry DNS/name resolution unavailable. No claimed GPU tests.
7. Added tetrahedral small-strain FEM and stress/strain-energy failure indicators, tested on 2x2x2 tetrahedral cube.
8. Corrected mass/COM distribution at voxel fracture and material-dust ledger at engraving; chemical parcel splitting on fracture.
9. Added 45 representative material definitions, 10 agreed scenario executable probes, mineral/clay process, impact/biology approximations, audio/B/C boundary, persistent combined snapshot.
10. Added global broadphase sweep/prune, reduced 100-body 60-step reference CPU case by about 8x in this container (rough timing; no full workload claims).
11. Added 1mm on-demand 2.5D surface wear patch and save/load.
12. Implemented offline GLB export and local HTTP observer with RGB sensor, JSON state, action controls. UI is privileged observer, not System C sensor path.
13. Numerical verification script includes free-fall convergence, mass conservation, thermo/chemical conservation, FEM, KCL, audio delay, 10-year lazy visit-order invariance and snapshot replay.
14. Prepared executable scripts, CI workflow, complete source + requirements + sources + limitation matrices; final test results stored under `output/`.

## Architecture decisions
- CPU reference simulator owns current authoritative rigid state; Chrono/Newton are optional independent experiments only until API tested and topology integration proven.
- No forced simplified scope of agreed requirements: all eight fields and biology remain as requirements, with full high-fidelity implementation explicitly listed as outstanding rather than falsely certified.
- Every advanced numerical shortcut (2D water routing, finite chemical reactions, spherical collision proxies, 2.5D wear) labeled and bounded to prevent false inferences about fidelity.

## Next developer starting point
`docs/STATUS.md` is the canonical current completeness report. Highest-priority engineering path: dynamic and material-consistent contact/geometry -> real deformable fracture/topology -> conservative multiphase/heat/chem coupling -> cross-region event/flux causality -> System B skeletal sensor coupling. Re-run `bash scripts/test_all.sh` after changes. Keep future model/experiment version tags in each snapshot.

## 2026-11-08 — v0.2 continuation (same conversation, code executed)
15. Prior `SystemA_Implementation_v0.1.zip` was unpacked and inspected; all original baseline 46 tests passed.
16. Implemented 3D conservative finite-volume heat conduction, variable-permittivity electrostatic Poisson solver, 3D MAC incompressible projection plus local advection/viscosity. Coupled local heat field with ThermalNode via energy-conserving 2-DOF exchange; added full serialized snapshots.
17. Added a closed condensed+gas reaction parcel, elemental/mass checks and reactive object→rigid body→voxel mass/shape (coarse) update; tested snapshot and chemistry integrity.
18. Added timed regional disturbance planning (fire, rain, flood, pathogens) with deterministic arrival times and visit-independent regional catchup. Added transactional conservation ledger for cross-chunk resources with rollback on overdraw.
19. Implemented a reduced quasi-static element-damage FEM layer with irreversible damage, degrading stiffness and graph-connected survivors; added mass/debris ledger and exportable snapshots.
20. Implemented `PreciceCoupler` and `CanteraClosedGas` import-on-demand wrappers and fake API compatibility tests. Native libraries not installed and not claimed tested.
21. Added engine-neutral collision mesh export (OBJ with SHA256, mesh revision, SI units, mass properties) and corrected World fracture child rotation, angular velocity, charge, and linear-velocity field.
22. Added CLI `advanced-demo` and `export-engine`, advanced numeric validation, backend smoke script, 0.2 package version, CI/script updates. All source remains bundled in release ZIP.

**Restart entry:** run `bash scripts/test_all.sh` and read `docs/V02_TECHNICAL_NOTES.md` and `docs/STATUS.md`. Highest-risk remaining integration: dynamic arbitrary 3D topology in chosen real rigid backend, free-surface multiphase CFD/FSI, geologically meaningful material property data, cross-region physically derived water/fire fronts, and overall energy-enthalpy budgets. Native engine integration must be tested against exact package versions, no assertion of verified compatibility is warranted.

## 2026-11-08 — v0.3 verification-driven changes

- Imported user workstation `fixes.patch`: Chrono Bullet collision system, native contact smoke check, rotated GLB geometry export and regression test.
- Added separate-process agent sensory/action protocol (`agent_boundary.py`), strict message validation and timeout handling; agent example and CLI end-to-end test.
- Local result: 84/84 tests pass, agent-demo 10 steps pass. Native engine execution not repeated on this CPU-only environment.
- Security note: API separation is not an OS sandbox; sandboxing and body motor model remain future requirements. See `docs/V03_IMPLEMENTATION.md`.


### v0.4 (2026-11-08)

Applied v0.3 workstation regression patch, strengthened agent pipe lifecycle, replaced 3D MAC projection with cached sparse preconditioned CG, and added tests. See V04_IMPLEMENTATION.md.


### v0.5 (2026-11-08)
- v0.4 PC 검증 로그 확인: Chrono 0.5초 정착 실패 및 Newton CUDA 미검증 상태 유지.
- 3D MAC 면속도 기반 보존형 수동 밀도 수송, 셀별 CFL 및 4개 회귀 테스트 추가.
- 로컬 91 Pytest, 11 기본/7 고급 수치 검증 통과. 자세한 범위: docs/V05_IMPLEMENTATION.md.


### v0.6 (2026-11-08) — feature-first physics integration

- Added `GasSpeciesField3D`: conservative molar species upwind advection, explicit 6-neighbor Fick diffusion, positivity checks, persistent state.
- `CoupledSimulator` now transfers selected reaction gas inventory into spatial gas cells without duplicate counting; tracks elements and mass across reaction + gas domain; snapshots upgraded to v3 with v1/v2 loading.
- Added real reaction-to-flow `advanced-demo`, 6 new unit tests, 2 new advanced numeric checks.
- Local CPU: **110/110 pytest**, **9/9 advanced numerical checks**, basic/scenario/demo pass. Native engine and realistic reacting CFD still not verified; see `docs/V06_IMPLEMENTATION.md`.


### v0.7 (2026-11-08) — geometry/physical contact integration

- Replaced the shape-bearing body's sphere narrowphase with oriented occupied-voxel ground/sphere/voxel queries. Kept conservative bounding-sphere broadphase only.
- Added local inertia tensor, COM recentering with rigid velocity field, synchronized mutation/reactive/snapshot paths, voxel-volume buoyancy and debris momentum for rotating carving.
- Added the shape demo and 17 tests, expanded advanced invariants to 15. Local CPU integration passed; native backends remain unverified. See `docs/V07_IMPLEMENTATION.md`.


### v0.8 (2026-11-08) — oxygen supplied from 3D field and local heat deposition

- User's v0.7 PC ZIP: 127 pytest, 15 advanced numeric, eight runner tasks passed, zero errors. Optional native backends skipped. No blocking regression.
- Added inventory-bounded spatial O₂ withdrawal, unused intake return, step-rate oxygen link, reaction heat split into a 3D thermal cell, lifecycle cleanup, snapshot v4 compatibility.
- Added tests, advanced numeric invariants and expanded demonstration. Full details `docs/V08_IMPLEMENTATION.md`.


### v0.9 (2026-11-08)
- PC v0.8 ZIP: pytest 138/138, advanced 20/20, numeric 11/11, 8/8 executed full checks, 3 optional engines skipped; no blocking regression.
- Added live exposed voxel surface area mapping; per-cell finite O₂ intake and gas/heat distribution; time-invariant optional gas emission-rate law.
- Added closed-box conservative sensible heat advection under uniform volumetric heat capacity, Boussinesq vertical buoyancy and pressure projection.
- Coupling snapshot v5, standalone `surface-demo`, 12 new tests and 7 new advanced checks. Local 150/150 pytest, 27/27 advanced, 9/9 executed runner checks passed.
- Limits: voxel-face centre approximation, species enthalpy/real density & EOS/fully coupled flow unimplemented. See `docs/V09_IMPLEMENTATION.md`.


### v0.10 (2026-11-08) — composition-dependent sensible energy

- v0.9 macOS ARM64 검증 ZIP: 150 pytest, 27 advanced, 9 execution commands passed, 3 native optional skipped.
- Added closed-box molar-cv species/energy joint FV transport, effective cell capacity sync, explicit boundary sensible enthalpy diagnostic, coupled snapshot v6, mixture-demo and regression/invariant checks.
- High-fidelity formation enthalpy, owner-paired mass/enthalpy transfer, pressure/density feedback, real temperature-dependent species thermodynamics remain future work.


### v0.11 (2026-11-08) — reactive parcel/grid sensible-energy ownership

User v0.10 workstation validation: 161/161 tests, 31/31 advanced numeric, 10/10 command passes, native extras absent. Added opt-in paired energy transfer across moving voxel surface O₂ uptake/return and reaction-product release, parcel reduced thermal capacity including gas inventory, chemical source separation and global-to-linked-subsystem energy diagnostics; snapshot v7, new demo and regressions. Includes `docs/V11_IMPLEMENTATION.md`. This is not total-world energy conservation.


### v0.12 (2026-11-08) — thermochemical reference + fusion energy
- User v0.11 macOS `verification_results_20261108T021551Z.zip`: 169 pytest passed, 11 basic, 34 advanced numeric, 11 runner tasks passed; Chrono/Newton/Cantera skipped. No reported regression.
- Added fitted (NOT experimentally calibrated) species reference energies, checked against all reference reaction heat coefficients; existing `Q_reaction` classified as internal potential-to-sensible conversion rather than an additional source for the combined subsystem ledger.
- Added implicit conservative heat transfer to the existing `PhaseWater` fusion plateau, opt-in coupled ownership, reference potential + sensible + fusion tally, snapshot v8 and v1–v7 reading.
- Fixed the in-memory chemical Mixture dict alias after ReactiveObject snapshot roundtrips. Added standalone `thermochemical-demo`, dedicated tests and advanced numeric invariants.
- Next priority: eliminate untracked energy at complete solid consumption and generalize chemical/phase owner bookkeeping; temperature-dependent heat capacity, vaporization/condensation and real EOS remain unimplemented.


### v0.13 (2026-11-08)

- 사용자 검증 결과는 v0.11 기반(169개 단위 테스트, 34개 고급 검사)이었음. 원격에는 v0.12가 이미 반영되어 있어 최신 Mac 검증으로 오인하지 않음.
- v0.12 코드 감사를 통해 고체 소멸 시 화학/감열/잠열 소유권 단절 및 dangling phase-water link 발견. 퇴역 에너지 소유자 기록, 전체 장부 추적, 폐쇄계 열 전달, 스냅샷 v9 추가.
- 소모 전후, 정확히 빈 화학 재고, 저장/복원 및 legacy snapshot 회귀 검증 6개 추가. 로컬 187/187 pytest 및 42/42 고급 수치 검증.
- 다음 계획: 퇴역 화학 물질의 공간적 재등록/물질 상태 자동 전환, 임의 재료 상변화/비열 및 전역 보존 장부.

### v0.14 (2026-11-08) — post-retirement gas ownership

- User Mac v0.13 validation ZIP: 187/187 pytest, 11 basic, 42 advanced, 13 executed jobs pass; native Chrono/Newton/Cantera uninstalled.
- Added explicit `release_retired_gas` for selected finite species and grid cells. Moves retained gas/energy/chemical potentials together, validates thermal capacity before committing, audits source and destination.
- Added source temperature to retired snapshot record, v10 schema; legacy v9 read compatibility with explicit temperature required when transferring.
- Added 14 new parameterized regression tests, four advanced numeric checks and a `retired-gas-demo` job; isolated CPU: 201/201 pytest, 46/46 advanced, 14/14 runner jobs pass.
- Remaining priorities: generic condensed/inert material ownership and spatial rematerialization, state-dependent physical properties and whole-world mass/energy closure; no claim of completion of the 48 acceptance requirements.


### v0.15 (2026-11-08) — macro integration A+B, phase 1

- Added heterogeneous material labels in one volumetric body and density-weighted bulk rigid properties, wear, fracture composition and collision-contact sampling.
- Reused a single parent-to-components path for mechanical disconnection and plane cut; added provenance-aware debris and guarded deletion when coupled owners are active.
- Added material-resolved exported triangle metadata and ack/cancel/revision handshake for future external native collision backends (actual native execution pending).
- New composite demo and numerical invariants run automatically; local CPU 216 pytest, 50 advanced checks, 15 validation jobs passed.
- Next: implement and verify a **real** native engine as the authoritative stepping backend with dynamic collision-body rebuild, then correctly transfer thermo-chemical owners when topology changes.

### v0.16 — authoritative native sphere world path

- Enabled World-level Chrono sphere-only integration (without double CPU stepping), revision-aware topology rebuild, force/torque and full rigid-state mirroring, fail-closed capability checks, isolated mock API regressions and an actual optional native World smoke probe.
- Native contact point reports, arbitrary meshes, joints, the coupled simulation native clock and direct Chrono API verification are still outstanding; see `docs/V16_IMPLEMENTATION.md`.

### v0.17 (2026-11-08) — 실제 네이티브 복셀 등록 코드

- 사용자 Mac의 v0.16 ZIP: 229 pytest, 50 advanced numeric, 15 commands passed. 네이티브 4건은 모두 미설치로 건너뜀.
- 원본 점유 복셀을 재료별 충돌 박스 집합으로 변환하는 결정론적 코드와 Chrono `ChBody` / collision shapes / 관성텐서 / 재료별 마찰 연결.
- 원클릭 스크립트에 `native_voxel_chrono` 신규 검증 포함. CPU 테스트 235개 통과, 실제 PyChrono는 별도 PC 검증 필요.
- 네이티브 접촉 callback/관절은 계속 미구현. 상세: `docs/V17_IMPLEMENTATION.md`.



## 2026-11-08 v0.18

- Apple Silicon v0.17 ZIP: 네이티브 Chrono/Newton/Cantera 5건 포함 전체 성공. pychrono 메타데이터 null은 실행 결함 아님.
- ReportAllContacts 9/10-arity 접촉 관찰·World ID/ground 매핑·실패 원자성 구현; CPU 임펄스와 구분.
- Chrono compliant `ChLinkTSDA` 거리 관절과 연결/속성 변경 시 재등록; 네이티브 선택적 다중물리 관찰 모드 추가.
- Native contact/joint 스모크를 자동화, 실제 Chrono 재검증 보류. `docs/V18_IMPLEMENTATION.md` 참고.
