# System A 검증 방법

로컬 → Docker → GitHub Actions 순서로 쓴다. 어떤 환경이든 **실제로 실행한 것만** 기록하고, `skipped`는 통과가 아니다.
테스트 성공은 회귀 증거일 뿐 물리 정확성이나 SA-1.0 게이트 승인이 아니다.

## 1. 로컬 (기본)

conda 단일 환경 하나를 쓴다. [`environment.yml`](../environment.yml)에 Python 3.12, CPU 레퍼런스 의존성, Node.js, 네이티브 엔진(Chrono 10.0.0, Cantera, Newton, Warp)이 모두 들어 있다.
conda 계열 도구면 된다(Miniforge의 `conda`/`mamba`, 또는 `micromamba`). 저장소 루트에서:

```bash
conda env create -f environment.yml              # 처음 한 번. 수정 후: conda env update -f environment.yml --prune
conda activate world-simulator
python -m pytest -q                              # 전체 회귀
python scripts/check_final_acceptance.py         # SA-1.0 무결성·승인 수
python scripts/check_backends.py                 # Chrono/Newton/Cantera import와 낙하 스모크
python scripts/validate_numeric.py
python scripts/validate_advanced_numeric.py
node scripts/smoke_observer_interaction.js       # 관찰자 UI 모의 스모크 (Node 가상 DOM)
python scripts/run_validation.py --profile quick # 또는 --profile full (네이티브 작업 포함)
```

의존성을 추가할 때는 `environment.yml`에 넣는다(conda-forge에 있으면 conda 목록, 없으면 `pip:` 목록). 패키지 런타임 의존성이면 `pyproject.toml`의 `dependencies`에도 넣는다. CI는 `pyproject.toml`로 설치한다.

`run_validation.py`는 등록된 테스트·수치 검증·시나리오·에이전트 프로세스·선택적 네이티브 스모크를 시간 제한과 함께 실행하고,
`verification_results/verification_results_YYYYMMDDTHHMMSSZ.zip`(git 제외)을 만든다.

- `summary.json`: 작업별 pass/fail/timeout/skipped·소요 시간, pytest 사례 수(스킵 포함)
- `pytest-junit.xml`: 테스트별 결과와 스킵 사유
- `environment.json`: Python·플랫폼·CPU·의존성 버전·git commit
- `logs/*.log`: 작업별 stdout/stderr

옵션: `--output path.zip`, `--skip-native`. 실패가 있어도 ZIP을 만들고 0이 아닌 코드로 끝난다.
ZIP에는 로컬 경로·예외 메시지가 들어갈 수 있으니 공유 전에 확인한다(보안 세정 도구가 아님).
새 기능은 기존 테스트에 추가하거나 이 실행기에 시간 제한이 있는 명령으로 등록한다.

**로컬이 맞지 않는 경우 → Docker:** 로컬에서 환경을 만들 수 없을 때, 다른 Python 버전·아키텍처 확인, 개발 PC 상태와 분리된 깨끗한 증거 실행이 필요할 때.

## 2. Docker (Linux 재현 환경)

`Dockerfile.validation`의 빌드 타깃:

| 타깃 | 환경 |
| --- | --- |
| `reference` | Python slim(기본 3.12, `--build-arg PYTHON_VERSION=`), NumPy/SciPy/Pillow, pytest, 시각화 의존성, Git/Node.js |
| `native` | reference + Cantera, Newton, Warp 1.17.0 |
| `chrono` | micromamba Python 3.12 + Chrono 10.0.0, Cantera, Newton, Warp 1.17.0 |

`reference`·`native` 이미지에는 Chrono가 없어 `SYSTEMA_MECHANICS=cpu`로 CPU 기준선을 돌린다(`chrono` 이미지는 `chrono`). pip 기반 GitHub Actions(`ci.yml`)도 job에 `env: SYSTEMA_MECHANICS: cpu`가 필요하다 — **아직 반영 안 됨**(푸시 토큰에 workflow 권한이 없음). 반영 전에는 그 CI가 World 생성에서 실패한다. 이미지 빌드에만 네트워크가 필요하고, 검증 컨테이너는 `--network none`으로 실행한다.

```bash
docker build -f Dockerfile.validation --target chrono -t systema-validation:chrono-py312 .
mkdir -p verification_results/docker-chrono-py312
docker run --rm --network none --cpus 2 --memory 4g \
  --mount "type=bind,source=$(pwd)/.git,target=/app/.git,readonly" \
  --mount "type=bind,source=$(pwd)/verification_results/docker-chrono-py312,target=/results" \
  systema-validation:chrono-py312 sh -c \
  'git config --global --add safe.directory /app && python scripts/check_final_acceptance.py && node scripts/smoke_observer_interaction.js && python scripts/run_validation.py --profile full --output /results/validation.zip'
```

- 소스는 빌드 시점에 이미지에 복사되므로 **코드를 고치면 다시 빌드**한다. 빌드와 실행 사이에 HEAD를 바꾸지 않는다.
- 기록: 이미지 ID, `git rev-parse HEAD`, ZIP 경로. 다른 타깃은 타깃·태그·결과 디렉터리를 함께 바꾼다.
- 네이티브 통과 여부는 ZIP의 각 `native_*` 작업 결과로 판단한다. import 성공만으로 통과 처리하지 않는다. Newton CPU 실행과 CUDA GPU 실행은 별도다.
- Conda pychrono는 Python 배포 메타데이터가 없어 ZIP의 버전이 null이다. Conda 패키지 목록과 실제 작업 결과를 같이 남긴다.
- `--platform linux/amd64` 에뮬레이션은 지원 여부를 먼저 확인하고, 성능 비교에는 에뮬레이션 사실을 적는다.
- 지난 Docker 실행 결과(이미지 ID·버전·작업 수): [DOCKER_VALIDATION_RESULTS.json](DOCKER_VALIDATION_RESULTS.json).

## 3. GitHub Actions (선택)

- `.github/workflows/ci.yml`: Python 3.11/3.12/3.13 회귀·수치·관찰자 검증.
- `.github/workflows/native-chrono.yml`: `main`의 코드/테스트/스크립트 변경 또는 수동 실행 시 Linux x86_64 + Python 3.12에서 Chrono/Cantera/Newton/Warp 설치 후 `run_validation.py --profile full`. 결과 ZIP은 `native-linux-validation` 아티팩트(14일).
- 계정 결제·사용 한도로 CI가 시작되지 않을 수 있다. 이 경우 로컬/Docker 검증 기록으로 대체할 수 있다(사용자 승인 2026-11-09). 시작되지 않은 CI를 통과로 쓰지 않는다.
- Linux 네이티브 스모크 통과는 macOS ARM64, CUDA GPU, 대규모·장기 정확도를 보증하지 않는다.

## 4. 네이티브 엔진 주의사항

- Chrono는 conda로만 설치된다(conda-forge `pychrono`). PyPI의 `projectchrono`는 실제 엔진이 아닌 자리표시자다. Newton은 conda-forge에 없어 `environment.yml`의 `pip:` 목록으로 설치한다.
- Chrono·Cantera·Newton을 한 환경에 두고 `run_validation.py --profile full`의 네이티브 작업이 모두 통과한 기록이 있다(Docker `chrono` 타깃, 로컬 x86_64). 엔진 버전을 바꾸면 이 조합을 다시 확인한다.
- Chrono의 Peridynamics/FEA/FSI/sensor 모듈은 별도 빌드가 필요할 수 있다. conda 패키지에 모두 들어 있다고 가정하지 않는다.
- Warp CUDA 휠은 드라이버 버전 조건이 있다(일부 조합은 NVIDIA R580 이상). 공식 호환표와 대조한다.
- 보조 스크립트: `scripts/setup_hpc.sh`는 conda 없는 서버용 pip venv 설치(`WITH_NEWTON=1`, `WITH_CANTERA=1` 옵션, Chrono 제외). `scripts/test_all.sh`는 현재 Python으로 주요 명령을 한 번에 실행해 `output/`에 남긴다.

## 5. 엔진 선정 벤치마크 기준 (미실측)

엔진을 주 경로로 채택하기 전에 같은 조건으로 비교한다. 아직 실측한 적 없다.

- 10/100/1000 강체와 접촉 지형, 중력·밀도·마찰·dt 고정
- 작은 진동, 정지/미끄럼/충돌, 질량 드리프트, 에너지 손실, 안정성
- 파괴 후 충돌체 교체·COM·관성·파편 생성의 API 시간과 메모리 재할당
- GPU: VRAM 피크, 단일/다중 world 처리량, CUDA graph 호환
- 열/유체/화학 결합 벤치마크와 수렴
- 휴면 일수 갱신 대 활성 동등 계산, 스냅샷/재생, 사건 인과성

## 6. 외부 도구 공식 출처

설치 시점에 버전·라이선스를 다시 확인한다. 프로젝트는 MIT이며 외부 엔진 코드는 포함하지 않는다(LGPL/GPL/BSD/Apache 의무는 사용 형태별로 검토).

- Project Chrono: https://projectchrono.org/ · https://api.projectchrono.org/pychrono_installation.html
- Newton: https://newton-physics.github.io/newton/latest/guide/installation.html
- NVIDIA Warp: https://nvidia.github.io/warp/
- Cantera: https://cantera.org/ · RMG-Py: https://reactionmechanismgenerator.github.io/
- SOFA: https://www.sofa-framework.org/ · MOOSE: https://mooseframework.inl.gov/ · MFEM: https://mfem.org/
- OpenFOAM: https://www.openfoam.com/ · preCICE: https://precice.org/ · Landlab: https://landlab.readthedocs.io/
- OpenVDB: https://www.openvdb.org/ · Steam Audio: https://valvesoftware.github.io/steam-audio/ · ngspice: https://ngspice.sourceforge.io/
