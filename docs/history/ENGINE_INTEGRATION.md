# 전문 엔진 통합 명세 — 검증 전 필수 체크

## 선정 방향

핵심 역학 엔진 후보는 **Project Chrono 10.x** 및 **Newton Physics 1.7+**. 단일 강체의 위치/속도를 두 엔진이 동시에 적분하게 하지 않습니다. 현재 `engines.py`의 두 클래스는 각자 독립 sphere 비교 실험이며, 메인 월드 동역학 전체 교체 경로는 미검증입니다.

### Chrono
- 실제 설치: Conda `conda install projectchrono::pychrono -c conda-forge`; PyPI `projectchrono 0.0.0`는 실제 시뮬레이터가 아닌 placeholder.
- 목표 API: `ChSystemNSC`, `ChContactMaterialNSC`, `ChBodyEasySphere`, `SetPos`, `SetPosDt`, `DoStepDynamics`, `GetPos`, `GetPosDt`.
- `engines.ChronoSpheres`는 본 API 기반으로 작성했으나 현재 환경에서는 설치/실행하지 못함.
- 실제 토폴로지 교체시에는 collision shape를 해제·재생성하고 contact cache를 갱신하며 질량/관성/COM을 일관되게 업데이트해야 함.
- Chrono의 Peridynamics/FEA/FSI/sensor 모듈은 별도로 빌드되어야 할 수 있음. Conda PyChrono wheel에 모든 최신 C++ 모듈이 포함된다고 가정하지 말 것.

### Newton
- 실제 설치: `pip install 'newton>=1.7,<1.9'`; 1.18+ Warp의 공식 CUDA 13.4 표준 휠은 NVIDIA 드라이버 R580 이상이 요구되는 조합이 있음. 하위 드라이버에서는 공식 호환성 표 참조.
- 확인 API: `ModelBuilder.add_body`, `add_shape_sphere`, `add_ground_plane`, `ModelBuilder.finalize`, `SolverXPBD`, `CollisionPipeline.collide`, `state.body_q`, `body_qd`.
- `engines.NewtonSpheres`는 독립 비교 실험. `ModelBuilder` 기반의 정적 GPU 모델은 가공 후 동적 topology 재등록 전략이 별도 필요하며 GPU 메모리/graph capture 조건을 확인해야 함.
- CUDA 접근이 없어 Newton GPU 성능/동적 생성 비용을 본 프로젝트에서 측정하지 못함.

### 분야별 외부 도구 역할

| 분야 | 후보 | 연결 형태 | 구현 전 체크 |
|---|---|---|---|
| 파괴/구성 | MOOSE/XFEM·phase-field, SOFA/Carving, Chrono Peridynamics | 분리 실험 솔버 → 메시/응력/손상 교환 | 강성/질량, API 라이선스, crack mesh 재생성, 응력 매핑 |
| FEM/전기장 | MFEM, MOOSE | 메시/경계/전위/에너지 교환 | 경계의 전하/에너지 수지, 필요한 Python/C++ API |
| 유체·열 | OpenFOAM, Chrono FSI | region/subdomain coupling, 필요시 preCICE | 열/운동량/유량 보존, 적응형 dt, 경계 조건 |
| 화학 | Cantera, RMG-Py(오프라인 메커니즘) | 온도/조성/반응열/농도 | 지원하는 종·반응 메커니즘 범위, 고체 phase coupling |
| 음향 | Steam Audio SDK | 음원·지형/재질 mesh → 청각 수음 | 라이선스, 실시간 음향 계산/센서 파형 차이 |
| 지형·수문 | Landlab | 레퍼런스 모델 / 자체 솔버 검증 | 물질수지, 참조 모델의 물리 유효 범위 |
| 다중물리 결합 | preCICE | 기존 솔버의 이종 mesh mapping | 강결합 반복, sync, rollback, interpolation 및 보존성 |
| 3D 형상 | OpenVDB/Trimesh/Manifold | 희소 voxel/level set → contact/render mesh | 볼륨/질량 보존, topology revision, 재메시 수치 오차 |

## 꼭 피해야 할 통합 결함

1. **Dual integration:** 두 엔진이 같은 강체에 각각 중력을 적분해 두 배 가속되는 오류.
2. **Stale geometry:** 파괴 후 충돌 형상은 원래 형상인데 렌더 메시만 바뀌는 오류.
3. **Lost conservation:** 산소를 사용한 연소에서 질량이 사라지거나 화학 반응열이 중복 추가되는 오류.
4. **Unstable splitting:** 열→화학→열→재료 결합이 매우 강할 때 단일 explicit step이 발산하는 오류.
5. **Chunk causal inconsistency:** 사용자 방문 순서가 산불 결과를 바꾸거나, 비활성 지역의 지하수/동물이 순간이동하는 오류.
6. **Misleading sensor:** C에 `entity_id`, 강도/밀도 정답을 숨기더라도 RGB 영상과 실제 geometry가 다르면 학습 인과관계 훼손.
7. **Hidden hardware assumption:** Linux/macOS/Windows, Python, CUDA/driver, CPU fallback의 실제 지원 범위를 확인하기 전에 해당 GPU가 작동한다고 선언하지 말 것.

## 실제 고성능 PC에서 실행하는 검증 스크립트

```bash
bash scripts/setup_hpc.sh                     # 기본 CPU 테스트
WITH_NEWTON=1 bash scripts/setup_hpc.sh        # 드라이버 호환 확인 후 설치
python scripts/check_backends.py               # Chrono/Newton 각각 실행
bash scripts/test_all.sh                       # 통합/수치/장기 시나리오
```

Chrono는 Conda 전용 환경을 별도로 설정해야 합니다. 두 엔진을 한 프로세스에 넣을 때 바이너리 종속성 충돌 위험이 있으므로 **각 엔진별 가상 환경/개별 테스트를 권장**합니다.

## 엔진 선정의 최소 벤치마크 표준

- 동일 초기 조건: 10/100/1000강체 및 접촉 지형, 중력/밀도/마찰/시간 간격 고정.
- 공학적 모델: 작은 진동, 정지/미끄럼/충돌, mass drift, energy loss, stability.
- 형상 변화: 재료 파괴 후 충돌체 교체·COM·관성·파편 생성, API 실행 시간/메모리 재할당.
- GPU: VRAM 피크, 단일/다중 world 처리량, CUDA graph compatibility.
- 다중물리: 열/유체/화학 joint benchmark and convergence.
- 장기 world: dormant days update versus active equivalent, snapshot/replay, event causality.

이 체크리스트는 미래 테스트를 위한 준비이며, 현재 외부 엔진 성능을 실측했다고 주장하지 않습니다.

---

## v0.2: Added executable interface code, native integration still pending

- `external_coupling.PreciceCoupler`: creates mesh vertex IDs, initializes, reads/writes named arrays, advances the coupling window and restores local checkpoint if implicit iteration rejects. Uses current Python Participant method naming. **Mocked interface tests only**. To run with actual preCICE, a compatible `precice-config.xml` and a second participant are mandatory. https://api.precice.org/python/latest/
- `external_coupling.CanteraClosedGas`: creates `Solution`, `IdealGasReactor`, `ReactorNet`, integrates a **closed constant-volume gas reactor**, returns pressure/temperature/composition and mass error; requires installed Cantera and kinetics mechanism. Fake API tests passed, actual native gas chemistry not checked. https://cantera.org/stable/python/zerodim.html
- `mesh_interchange.export_engine_scene`: creates OBJ triangle meshes and JSON collision candidate reconstruction manifest. Mesh revisions and geometric mass properties are included. **This is an export path, not a completed Chrono/Newton dynamic collider registration.** https://newton-physics.github.io/newton/stable/concepts/collisions.html
- `scripts/smoke_optional_backends.py`: exits nonzero if native package is unavailable or smoke run fails. Use it separately in dedicated installed environments for `--backend chrono`, `--backend newton` and `--backend cantera`. These are not marked green based on mock tests.

CPU fallback is still authoritative for the runnable baseline. Future dynamic engine updates must explicitly transfer inertia tensors, external forces, body rotations and contact response; never integrate the same body twice or assume mesh creation implies a correct rigid-body collision response.


## v0.15 native geometry handoff precondition (not a native solver)

`GeometrySync.prepare(world)` creates deterministic add/update/remove intents for the current geometry; a separate native engine must actually register those shapes before `GeometrySync.acknowledge(world)` is called. Failed registrations call `cancel()`. ACK rejects geometry modified during the handoff. `export_engine_scene` adds per-triangle material IDs and material mass summaries. The installed Chrono/Newton sphere adapters are not yet authoritative for general deforming heterogeneous solids, and these changes **do not** claim to make native triangle-mesh collision or dynamic remeshing work. A follow-up must implement an engine-backed scene ownership loop and validate the actual native API on the workstation.

## v0.16: 실제 월드 시간 적분 경로의 연결

- `World.use_native_mechanics('chrono')`는 현재 등록된 **구형 강체만** Chrono의 주 상태로 실행하고, `World.step_mechanics`는 CPU/Chrono 중 하나만 적분한다. 표면 충돌/관절/메시에는 절대 암묵적으로 구를 대체하지 않는다.
- `NativeMechanicsRuntime`은 `GeometrySync`와 월드 상태 fingerprint에 따라 네이티브 인스턴스를 재구성하고 전체 상태 검증 후 월드에 커밋한다. 재시작 시 재설정 필요.
- `CoupledSimulator` 네이티브 결합은 정확한 접촉 impulse/event 입력이 없어 **현재 차단**. 앞으로의 대규모 작업: ChTriangleMesh/다중재료 형상·실제 등록, 정확한 native 물성, 관절, contact event reporting, 변형 형상 갱신, 교차 엔진 타당성 벤치마크.
- `scripts/smoke_native_world.py`는 실제 설치된 PyChrono 환경에서 World 경로를 검사. 설치되지 않은 경우 runner에 건너뜀으로 표시. 스텁/계약 테스트 통과를 네이티브 검증으로 간주하지 말 것.

## v0.17: Chrono 원시 충돌 형태(native rigid compound shapes)

`native_collision.voxel_collision_boxes()`는 물체 점유 복셀을 정확히 타일링하는 재료별 박스 리스트를 생성한다. `ChronoCompoundBodies`는 네이티브 `ChBody`와 `ChCollisionShapeBox`, `ChFramed`에 이를 전달하고 `SetMass`/`SetInertiaXX`/`SetInertiaXY`로 COM 기준 물성을 지정한다. 물체 변경/파괴 시 기존 `GeometrySync`에 의해 런타임을 재구축한다. 큐브 개수 한도는 4096, 초과 시 실패. 연결된 단면은 분리 프록시 없이 유지되고, 내부 빈 공간도 유지된다.

**현재 PyChrono 네이티브 실제 호출 결과는 미검증.** `scripts/smoke_native_voxels.py`와 `native_voxel_chrono` 로그가 다음 PC 검증 게이트. 본 경로는 네이티브 단일 강체의 복셀 충돌이고, 임의 삼각 메시·FEM·관절·접촉 impulse callback을 제공하지 않는다. `CoupledSimulator`의 네이티브 모드는 계속 안전하게 차단되어 있다.



## v0.18 네이티브 접촉·관절 계약

- `ChContactContainer.ReportAllContacts`에서 9-arg/10-arg Python callback을 받는다. 보고하는 `react_forces`는 CPU `Contact.impulse`의 SI 충격량과 동일하다고 가정하지 않는다. World의 관찰 인터페이스는 읽기용이며 일시적이다.
- `ChLinkTSDA`는 World `DistanceJoint`의 중심-중심 스프링/댐퍼를 나타내며, 정확한 고정 길이 조인트가 아니다. World 관절 목록·계수 변경 시 native 재구축.
- `CoupledSimulator`는 명시적 `native_contact_mode='observe_only'`에서만 네이티브 시간 진행을 허용. 충돌 마모·음향 생성은 비활성, solver callback/report API 미지원 시 시간 변경 전에 거부.
- 반드시 사용자 Mac에서 `native_contact_chrono`, `native_joint_chrono`를 실제 실행해 API 호환성 및 접촉 방향을 확인.
