# 인간시뮬레이션 — System A (Artificial World)

초기 인류 수준의 AI 개체가 살아가며 실험할 수 있는 **지속적 3D 물리 세계**를 만드는 연구 저장소입니다. 그래픽 품질보다 물리 인과성·보존·재현성을 우선합니다.
원자·분자를 직접 계산하지 않고 고전역학, 고체/재료, 유체, 열, 화학, 광학, 음향, 전자기학의 거시적 상호작용을 다룹니다.

**System A = Artificial World**(이 저장소), **System B = Human Body**(인간 신체·생리·감각기관), **System C = Human Intelligence**(인간 지능·학습·언어 발달)입니다. B와 C는 별도 범위입니다. B의 신체가 A 세계에서 감각·운동을 담당하고, C는 B를 통해 감각을 받아 신체를 제어합니다. 동물은 규칙 기반 행동 제어를 씁니다.

> **현재 상태:** 8개 물리 분야의 일부 현상을 실제로 계산하는 연결된 CPU 레퍼런스입니다. 현실 수준의 범용 3D 다중물리 세계는 아직 아닙니다.
> 최종 완료 기준은 [SA-1.0](docs/SYSTEM_A_FINAL_ACCEPTANCE.md)(48개 게이트 + 10개 통합 실험)이고, 승인은 [증거 등록부](docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json)에만 기록합니다. 무엇이 되었고 무엇이 남았는지는 [진행표](docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md)에 있습니다.

## 설치와 검증

conda 계열 도구(Miniforge의 `conda`/`mamba` 또는 `micromamba`)가 필요합니다. 환경 하나에 Python 3.12, NumPy/SciPy/Pillow, 네이티브 엔진(Chrono 10.0.0, Cantera, Newton)이 모두 들어갑니다. GPU는 필요 없습니다.

```bash
conda env create -f environment.yml
conda activate world-simulator
python -m pytest -q
python scripts/run_validation.py --profile quick   # 결과 ZIP은 verification_results/
```

이 문서의 명령은 모두 `conda activate world-simulator` 상태에서 실행합니다. Docker·CI 검증은 [docs/VALIDATION.md](docs/VALIDATION.md).

## 3D 관찰자 실행

```bash
python -m systema serve --scene nature --port 8765
```

브라우저에서 http://127.0.0.1:8765/ 를 엽니다. 장면은 `nature`(기본), `living`, `living-gripper`, `reference`.

| 조작 | 기능 |
|---|---|
| 재생/정지/배속 | 실제 물리 시간 진행. 배속은 0.25×~8× 요청이며 CPU가 못 따라가면 실제 진행은 느립니다. 상단 시간은 실제 계산한 `World.time` |
| `F` | 자유 관찰자 ↔ 캐릭터 1인칭 |
| `W A S D` | 관찰자 카메라 이동 / 캐릭터의 힘 기반 이동 |
| 마우스 드래그·휠 | 카메라 회전·줌 (캐릭터 시점은 캔버스 클릭 후 Pointer Lock, `Esc` 해제) |
| `Space` / `E` | 캐릭터 점프 / 정면 동적 물체를 반작용 있는 힘으로 밀기 |

터치 기기에서는 가상 조이스틱과 `밀기`·`점프` 버튼이 나옵니다.

**정직한 표시:** 실제 지형 높이장, 등록된 식물·돌·통나무, 표면수, 움직이는 강체는 물리 모델이 소유합니다. 먼 산·배경 숲·강·동굴 입구·잎·동물 실루엣은 **시각 프록시**로 충돌·수문·생태 물리가 없습니다. `explorer_avatar`는 70 kg 구형 CPU 강체이고, 사람 모양은 시각 근사입니다(인체 골격·보행 모델 아님).

관찰자 서버는 **127.0.0.1 전용, 인증 없는 디버그 뷰**입니다. 세계 내부 정답이 들어 있으므로 외부에 공개하거나 System B/C 입력으로 연결하지 마세요.

## 주요 명령

| 명령 | 내용 |
|---|---|
| `python -m systema demo --out output/demo` | 역학·열·화학·음향·수문·전기 통합 실행 |
| `python -m systema living-demo --out output/living --steps 30` | 생태·물리 통합 세계 일괄 실행, 체크포인트·재현성 보고 |
| `python -m systema living-agent-demo --steps 10` | 별도 프로세스 에이전트의 감각/행동 경계 (`--agent-script examples/agent_forward.py`) |
| `python -m systema tool-demo --out output/tool_work` | 목재 복셀 가공과 질량·RGB·음향 감사 |
| `python -m systema timeline-demo --out output/timeline.json` | 조작 순서·상태 해시·재실행 일치 기록 |
| `python -m systema scenarios` | 10개 대표 물리 행동 실험 |
| `python -m systema background --days 3650` | 10년 지연 지역 갱신 |
| `python -m systema export-glb --out output/scene.glb` | 장면 GLB 내보내기 |
| `python -m systema benchmark` / `inspect <path>` | CPU 처리량 / 저장된 월드 읽기 |

그 밖의 시연: `shape-demo`, `surface-demo`, `mixture-demo`, `reactive-energy-demo`, `thermochemical-demo`, `retirement-demo`, `retired-gas-demo`, `composite-demo`, `living-gripper-demo`, `cooperative-grip-demo`, `physics-audit`, `export-engine`, `agent-demo` (`python -m systema <명령> --help`).

## 저장·재시작

`World.save()/load()`, `CoupledSimulator.save()/load()`가 JSON 스냅샷을 원자적 rename으로 씁니다. 대규모 청크는 디스크 저장소(SHA-256 블롭)를 씁니다. 세부 계약은 [ARCHITECTURE](docs/ARCHITECTURE.md#저장재시작).

## 문서

| 문서 | 내용 |
|---|---|
| [AGENTS.md](AGENTS.md) | 개발 세션 작업 규칙 (사람·에이전트 공통) |
| [SYSTEM_A_FINAL_ACCEPTANCE.md](docs/SYSTEM_A_FINAL_ACCEPTANCE.md) | 최종 요구·합격 기준 SA-1.0 (잠금) |
| [SYSTEM_A_IMPLEMENTATION_PROGRESS.md](docs/SYSTEM_A_IMPLEMENTATION_PROGRESS.md) | 개발 체크리스트 |
| [SYSTEM_A_ACCEPTANCE_EVIDENCE.json](docs/SYSTEM_A_ACCEPTANCE_EVIDENCE.json) | 정식 승인 증거 |
| [DEV_MEMORY.md](docs/DEV_MEMORY.md) | 결정·함정·현재 작업 |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 코드 구조, 상태 소유자, 실행 순서 |
| [NUMERICS.md](docs/NUMERICS.md) | 수치 모델, 유효 범위, 사전 고정 시험 기준 |
| [VALIDATION.md](docs/VALIDATION.md) | 로컬·Docker·CI·네이티브 엔진 검증 |
| [docs/history/](docs/history/) | 과거 문서 보관(동결). 버전별 노트는 `docs/history/versions/` |

## 안전·라이선스

결과를 현실의 건축·생체손상·화재·감염병 의사결정에 쓰면 안 됩니다. 물성과 축약 모델은 대부분 실측 검증되지 않았습니다. 시나리오가 실행된다고 창발적 발명·의사소통이나 정밀한 재료 파괴가 검증된 것은 아닙니다.

직접 작성한 소스는 MIT(`LICENSE`). 외부 엔진·데이터는 포함하지 않으며 각 라이선스를 따로 확인해야 합니다.
