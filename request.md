# System A 고성능 PC 실제 실행·검증 요청서

- 대상: `IkJun1/world-simulator` GitHub 저장소의 **현재 `main` 커밋**.
- 요청자: System A 개발 담당 / 검증 수행자: 사용자 PC의 로컬 개발 에이전트.
- 목적: 로컬 CPU 기준 구현의 재현성 검증, 선택적 전문 엔진(Chrono/Newton/Cantera/preCICE) **실제 API 호출과 호환성 확인**, 성능 측정, 결과 및 수정 필요사항 기록.
- **중요:** v0.2는 연구용 다중물리 **부분 구현**이다. 테스트의 통과는 실제 물리적 타당성·임의 물체 파괴·완전 CFD/FSI·System B/C 통합의 완성을 뜻하지 않는다. `docs/STATUS.md`와 `docs/ENGINE_INTEGRATION.md`를 먼저 읽는다.
- 작업 결과를 사용자에게 전달해 ChatGPT에 다시 공유한다. 로컬 실행할 수 없는 항목은 `NOT_RUN`, 설치 불가나 버전 문제는 `BLOCKED`, 실행 실패는 `FAIL`로 구분한다. **검증하지 않은 항목을 PASS 처리하지 않는다.**

## 0. 로컬 에이전트의 작업 원칙

1. 이 저장소를 복제하고 `git rev-parse HEAD`로 정확한 커밋 SHA를 기록한다. 기존 작업이 있다면 새 검증 브랜치를 만들어 변경을 분리한다. 민감 정보·토큰은 결과물에 넣지 않는다.
2. 실패한 명령은 **종료 코드·표준출력·표준오류·설치된 의존성 버전**을 저장한 뒤, 원인을 조사해 해결을 시도한다. 결과를 숨기기 위해 테스트 코드를 삭제하거나 허용 오차를 임의로 완화하지 않는다.
3. CPU 기준 구현을 검증한 다음 **각 전문 엔진은 별도 가상환경**에서 확인한다. Chrono와 Newton을 같은 물체에 동시에 적용하지 않는다.
4. `output/`와 `verification_results/`는 생성물이므로 소스코드에 무작정 커밋하지 않는다. 결과는 별도 ZIP 또는 리포트로 전달한다. 버그를 수정했다면 코드 diff/커밋 SHA와 변경 사유를 함께 제출한다.
5. 각 항목은 `PASS` / `FAIL` / `BLOCKED` / `NOT_RUN` 중 하나로 보고한다. PASS는 해당 **명령이 실제로 성공**했고 필요한 수치·산출물을 확인했을 때만 표시한다.

## 1. 컴퓨터·소프트웨어 환경 기록

Linux (Ubuntu 24.04 권장), Windows 11, macOS 중 가능한 환경에서 실행한다. 우선 Python 3.11 또는 3.12를 권장한다. NVIDIA GPU가 있는 PC는 드라이버/VRAM/CUDA도 기록한다.

기록 필수:
- OS 이름/버전, CPU 모델·스레드 수, RAM GiB, GPU/VRAM, NVIDIA 드라이버 버전, CUDA 런타임 및 CUDA Toolkit(있다면), Python/컴파일러 버전, 시뮬레이터 커밋 SHA.
- 의존성 설치 결과와 `python -m pip freeze` (개인 경로나 자격증명은 제거).
- 각 검증 명령의 종료 코드, 벽시계, 로그, 사용된 백엔드, 생성된 결과 파일.
- 전문 엔진의 **실제 설치 여부와 버전, 별도의 기동 테스트 결과**.

## 2. CPU 레퍼런스 검증 — 반드시 실행

### Linux/macOS

```bash
 git clone https://github.com/IkJun1/world-simulator.git
 cd world-simulator
 python3.12 -m venv .venv
 source .venv/bin/activate
 python -m pip install --upgrade pip
 python -m pip install -e '.[test,visualize]'
 python scripts/collect_pc_validation.py --suite baseline
```

Python 3.12 명령이 없다면 Python 3.11 이상으로 대체한다.

### Windows PowerShell

```powershell
 git clone https://github.com/IkJun1/world-simulator.git
 cd world-simulator
 py -3.12 -m venv .venv
 .\.venv\Scripts\Activate.ps1
 python -m pip install --upgrade pip
 python -m pip install -e ".[test,visualize]"
 python scripts/collect_pc_validation.py --suite baseline
```

PowerShell에서 가상환경 실행 정책 제약이 있으면 `./.venv/Scripts/python.exe`를 직접 사용한다.

위 검증 스크립트는 로그, 명령별 종료 코드, 환경 정보, JSON 요약을 `verification_results/<UTC 타임스탬프>/`에 저장한다. 동일 작업을 수동으로 실행하려면 아래 명령을 사용한다.

```bash
python -m pytest -q tests --junitxml=output/pytest_pc.xml
python scripts/validate_numeric.py
python scripts/validate_advanced_numeric.py
python -m systema scenarios --out output/scenarios.json
python -m systema demo --seconds 2 --out output/demo
python -m systema advanced-demo --out output/advanced_demo
python -m systema export-engine --out output/engine_scene
python -m systema export-glb --out output/scene.glb
python -m systema background --days 3650 --out output/background.json
python -m systema benchmark --steps 2500
python scripts/check_backends.py
```

### CPU 판정 기준

- Pytest: 모든 현재 테스트 통과 (기준: v0.2 당시 **78개**, 테스트 수 변경 시 실제 수 기록). 실패/오류/skip을 구분.
- `validate_numeric.py`: **11개** 수치 항목 성공 여부와 실제 오차값 기록.
- `validate_advanced_numeric.py`: **7개** 수치 항목 성공 여부와 실제 오차값 기록.
- `scenarios`: 기존 **10개** 시나리오의 결과 JSON 기록. 실행 가능과 물리 정확도 입증을 구분.
- 데모 2종, 3,650일 배경 갱신: 명령 정상 종료, 결과 JSON이 파싱되고, NaN/inf·음수 수량·오류가 없는지 점검. `World.save/load` 및 `CoupledSimulator.save/load` 테스트도 확인.
- OBJ+JSON 내보내기: 메시와 관성·질량·자세 데이터 동시 생성; `scene.glb`는 `trimesh`로 열어 기본 형상 확인. **시각화/메시 생성 성공을 실제 엔진 충돌체 등록 성공으로 간주하지 않음**.
- `benchmark`: 실제 벽시계, CPU 사용량, 처리한 물체/요소/격자 수, RSS 메모리 기록. 초당 스텝 수는 시험 장면에 한정된 수치로 취급.

## 3. 실제 네이티브 엔진 검증 — 별도 환경에서 수행

**이 항목이 최우선 미검증 사항 중 하나다.** 패키지가 설치되지 않았다면 반드시 '미설치'로 기록하고 실제 설치를 시도한다. 현재 드라이버와 패키지 호환성을 확인하고, 실패 시 원본 오류와 버전을 남긴다. 자동으로 무관한 패키지를 설치하지 않는다.

### 3-A. Project Chrono / PyChrono

가능하면 Linux Conda 환경에서 (Conda 채널 및 실제 설치 방법은 공식 문서와 비교):

```bash
conda create -n system-a-chrono python=3.12 -y
conda activate system-a-chrono
conda install -c conda-forge -c projectchrono pychrono
python -m pip install -e '.[test,visualize]'
python scripts/smoke_optional_backends.py --backend chrono
python scripts/check_backends.py
```

`projectchrono`라는 PyPI 자리표시자 패키지를 설치하지 말 것. 위 Conda 설치가 실패하면 공식 `projectchrono::pychrono` 안내와 해당 OS/파이썬 호환 패키지를 우선 확인하고, 정확한 성공 명령 또는 오류를 기록할 것.

확인: 실제 PyChrono 버전/객체 생성, 중력 적용, 60Hz/120Hz 구 낙하, 바닥 충돌·접촉, 여러 강체/관절의 안정성, 결과 단위와 좌표계(+Z 위), 컴파일/모듈 제공 여부. **동적 절단 메시 재등록·Peridynamics/FSI는 현재 소스에 완성된 구현이 없으므로 PASS 표시 금지**, 시도 결과만 남길 것.

### 3-B. Newton Physics + NVIDIA Warp

별도 Python 3.12 가상환경에서:

```bash
python -m pip install -e '.[test,visualize]'
python -m pip install 'newton>=1.7,<1.9'
python scripts/smoke_optional_backends.py --backend newton
python scripts/check_backends.py
```

먼저 `nvidia-smi`, NVIDIA Driver, CUDA 지원 여부, `warp-lang` 실제 설치 버전 및 장치 목록을 기록한다. CUDA 지원이 안 되면 CPU fallback 동작 여부를 별도 표시한다.

확인: Newton 모델 구성·XPBD 단계·접촉 계산·state readback; 60/120Hz 비교, 다수 강체 테스트, GPU 장치 실제 활용 여부, 물체 수에 따른 벽시계 및 VRAM. **동적 topology 변경, GPU 그래프 재컴파일 비용은 별도 실험 필요**, 현 코드의 미구현 여부를 반드시 보고.

### 3-C. Cantera

또 다른 Python 가상환경(또는 CPU 기본 환경)에 `cantera>=3.1,<4`를 설치한다.

```bash
python -m pip install 'cantera>=3.1,<4'
python scripts/smoke_optional_backends.py --backend cantera
```

확인: 실제 메커니즘 로드, 밀폐 정적 부피 반응기의 압력·온도·화학종 변화, 총 질량 보존, 반응 기구 파일/버전. 지금 통합 모델이 고체 열분해/기체 유동까지 Cantera로 실제 결합된 것은 아니다.

### 3-D. preCICE

현재 `src/systema/external_coupling.py`의 preCICE Participant 어댑터는 **모의 객체 기반 테스트만 완료**. 실제로 검증하려면:
1. 설치 가능한 preCICE Python 바인딩 버전 및 해당 OS의 네이티브 라이브러리를 기록한다.
2. 실제 `precice-config.xml`과 **두 참여자(participant)** 및 간단한 열유속/온도 필드 교환 케이스를 구성한다.
3. `initialize / read / write / advance / finalize`, mesh vertex ID와 단위, 교환 시간 간격을 검사한다.
4. 강결합 반복 중 체크포인트 롤백이 동작하는지 별도로 테스트한다.
5. **현재 저장소에는 두 참여자를 완성한 실행 예제가 없으므로, 이것은 현 단계에서 PENDING/NOT_IMPLEMENTED이며, 어댑터 mock 통과만으로 PASS 금지.**

### 3-E. 나머지 전문 솔버 후보

MOOSE, SOFA, OpenFOAM, MFEM, Steam Audio 등은 **현재 저장소에 통합된 실행 코드가 없다**. 설치/조사 여부와 실제 연결 여부를 분리해서 보고한다. 사용자가 이들을 실제 실행하려면 독립적인 설치, 설정 및 연동 코드 개발이 먼저 필요하다. '전문 솔버 통합 완료'로 보고하지 말 것.

## 4. 하드웨어 규모·경계·장시간 검증

소스가 지원하는 범위 내에서 수행한다. 비활성 세계 전체가 고충실로 계산되는 것으로 간주하지 않는다.

1. **규모 단계**: 강체 10/100/1000개(가능한 경우), 지형/3D 열·유체 격자 8³/16³/32³(메모리와 시간 기록), 각 단계의 물체/격자 수, 평균/최대 스텝 시간 기록. 큰 규모에서 OOM이나 시간 초과가 나면 실패 로그와 한계 규모를 기록.
2. **시간 수렴**: 자유낙하·충돌·전도·유동에서 dt 또는 격자 간격을 절반으로 줄였을 때 결과와 오차 비교. 스텝이 작을수록 항상 정확하다는 전제를 두지 말고 실측 오차와 경계 조건 보고.
3. **보존 법칙**: 폐쇄계 물/화학 원소/열/분리 질량·운동량. 실제로 열린 계나 감쇠계인 경우 이론적 유입·유출·일·손실을 포함한 오차를 보고.
4. **시간 지속성**: 1일, 30일, 1년, 10년 지연 갱신; 동일 시드·초기 상태에서 방문 순서를 변경해 동일성 검사; 시간 이동에 따른 사건 유입과 자원 장부 점검.
5. **저장·복원**: 중간 스냅샷 저장→로드→재개와 연속 실행의 비교. 월드 상태/재료/물리량/이벤트/시드가 보존되는지 점검.
6. **물체 형상 변경**: OBJ/GLB의 유효성, 파편의 질량 합, COM/관성, 변화 후 렌더와 물리 충돌 메시가 일치하는지 확인. 현재 엔진 재등록 미구현이라면 그 사실을 기록.
7. **관찰자/센서**: `python -m systema serve --port 8765`를 로컬에서 실행해 브라우저 접근 확인(필요시 SSH 터널). 시스템 C에 진실값(`material_strength`, 세계 ID 등)이 노출되지 않는지 인터페이스를 확인.

**시스템 A가 아직 구현하지 않은 고충실 기능을 테스트할 수 없으면, 없던 기능을 테스트 통과로 기록하지 말 것.** 해당 실패는 검증 실패인지 구현 누락인지 분류한다.

## 5. 반드시 돌려보낼 결과물

`verification_results/<machine>_<YYYYMMDDTHHMMSSZ>/` 아래에 최소 다음을 넣는다.

```text
verification_results/
└── <timestamp>/
    ├── summary.json                # 자동 검증 스크립트 결과 / 실제 종료 코드
    ├── environment.json            # OS, CPU, Python, 메모리, GPU 정보
    ├── pip_freeze.txt              # 버전 목록 (민감 값 제거)
    ├── git_status.txt              # 커밋 SHA, 브랜치, 수정 상태
    ├── *.stdout.txt                # 각 실행 명령 표준 출력
    ├── *.stderr.txt                # 각 실행 명령 표준 오류
    ├── issues.md                   # FAIL / BLOCKED / NOT_RUN 원인·재현·수정 제안
    └── report.md                   # 최종 판정 표 / 모듈별 문제 목록
```

`python scripts/collect_pc_validation.py --suite baseline`는 위 일부 파일을 자동 생성한다. 전문 엔진별 검증은 `--suite native --backend chrono` 등으로 **각 엔진이 설치된 해당 가상환경에서 따로 실행**하여 결과 디렉터리를 별도로 제출한다.

추가로 있으면 유용한 결과: `output/numeric_validation.json`, `output/advanced_validation.json`, `output/scenarios.json`, `output/advanced_demo/report.json`, `output/backends.json`, `output/engine_scene/engine_scene.json`, `output/pytest_pc.xml`, `output/scene.glb`, 스크린샷, CPU/GPU 프로파일, 결함 수정의 `git diff`와 새 커밋 SHA.

최종 `report.md`에는 다음 표를 작성한다.

| 항목 | PASS/FAIL/BLOCKED/NOT_RUN | 사용 환경 및 버전 | 실측 오차·성능/재현 방법 | 로그 파일 | 수정/후속 조치 |
|---|---|---|---|---|---|
| CPU 레퍼런스 | | | | | |
| 11개 기본 수치 검증 | | | | | |
| 7개 고급 수치 검증 | | | | | |
| 10개 시나리오 | | | | | |
| 3D export / 저장복원 | | | | | |
| Chrono 실제 호출 | | | | | |
| Newton 실제 호출 / CUDA | | | | | |
| Cantera 실제 호출 | | | | | |
| preCICE 두 참여자 결합 | | | | | |
| 장기간 세계 갱신 | | | | | |
| 그 외 미구현 기능 | | | | | |

마지막으로 다음을 ChatGPT에 전달한다: **(1) repo 커밋 SHA, (2) `summary.json`, `report.md`, `issues.md`의 내용, (3) 실패 로그, (4) 재현 명령과 수정 diff/커밋, (5) `verification_results/` 압축 파일**. 결과만 보고 물리적 정확도가 증명되었다고 선언하지 말고, 미검증 기능을 명시한다.
