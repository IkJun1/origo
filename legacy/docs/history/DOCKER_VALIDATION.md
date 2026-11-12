# Docker Linux 검증

기존 `scripts/run_validation.py`를 Linux에서 실행한다. 결과 ZIP에는
각 작업의 성공/실패/건너뜀, pytest 사례 수, 패키지 버전과 환경이 기록된다.
실험 기준과 SA-1.0 승인 절차는 PHYSICS_DEVELOPMENT_PLAN.md를 따른다.

## 이미지 구성

`Dockerfile.validation`에 다음 빌드 타깃이 있다.

| 타깃 | 환경 |
| --- | --- |
| reference | Python slim, NumPy/SciPy/Pillow, pytest, 시각화 의존성, Git/Node.js |
| native | reference와 Cantera, Newton, Warp 1.17.0 |
| chrono | micromamba Python 3.12와 Chrono 10.0.0, Cantera, Newton, Warp 1.17.0 |

reference/native의 Python은 `--build-arg PYTHON_VERSION=3.12`로 지정한다.
chrono는 현재 네이티브 CI와 같은 Python 3.12를 사용한다.
소스와 별도 프로세스 시험에 필요한 `examples/`를 포함한다.
프로젝트는 CI와 같이 editable 설치한다. `.dockerignore`는 프로젝트 소스·
시험·문서만 빌드 컨텍스트로 전달한다.

## 재현 명령

저장소 루트에서 실행한다. 이미지 빌드에는 의존성 다운로드를 위한 네트워크가
필요하며 검증 컨테이너에는 외부 네트워크가 필요하지 않다.

```bash
docker build -f Dockerfile.validation --target chrono -t systema-validation:chrono-py312 .
mkdir -p verification_results/docker-chrono-py312
docker run --rm --network none --cpus 2 --memory 4g \
  --mount "type=bind,source=$(pwd)/.git,target=/app/.git,readonly" \
  --mount "type=bind,source=$(pwd)/verification_results/docker-chrono-py312,target=/results" \
  systema-validation:chrono-py312 sh -c \
  'git config --global --add safe.directory /app && python scripts/check_final_acceptance.py && node scripts/smoke_observer_interaction.js && python scripts/run_validation.py --profile full --output /results/validation.zip'
```

reference/native를 실행할 때는 빌드 타깃과 이미지 태그, 결과 디렉터리를 함께
바꾼다. 기존 ZIP을 보존하려면 다른 결과 디렉터리나 출력 파일명을 사용한다.
Dockerfile의 기본 CMD는 full 검증기를 실행한다. 위 명령은 명세 검사와
Node 관찰자 스모크도 추가로 실행한다.

다음 독립 수치 시험도 기본 GitHub workflow와 같이 실행할 수 있다.

```bash
python scripts/validate_radiative_heat.py
python scripts/validate_contact_heat.py
python scripts/validate_contact_heat_grid.py
python scripts/validate_grasp_damping_heat.py
```

빌드 시점의 소스가 이미지에 들어가므로 코드 수정 후 다시 빌드한다.
`.git`은 SHA 조회를 위해 읽기 전용으로 마운트한다. 이미지 빌드와 실행
사이에 HEAD를 바꾸지 않고, 결과와 함께 이미지 ID와 `git rev-parse HEAD`를
기록한다. 기본 이미지 태그와 의존성 범위는 이후 빌드에서 달라질 수 있어
실제 실행의 이미지 ID와 ZIP 환경 정보를 함께 확인한다.

## 플랫폼과 판정

- 현재 호스트 Docker 엔진은 Colima의 Linux ARM64다. native 실행 여부는
  ZIP의 각 `native_*` 작업 결과로 확인한다. import 가능 여부만으로 통과
  처리하지 않는다. Newton CPU 실행과 실제 CUDA GPU 실행은 별도로 기록한다.
- GitHub의 Ubuntu x86-64, Python 3.11/3.12/3.13 환경은 별도 검증 대상이다.
  `--platform linux/amd64`는 에뮬레이션 설치·지원 여부를 먼저 확인한 뒤
  사용할 수 있고, 성능 비교에는 에뮬레이션 여부를 명시한다.
- Docker 결과는 이 환경에서의 재현 가능한 실행 증거로 기록한다.
  변경에 필요한 검증을 통과하고 실행 기록을 보존하면 AGENTS.md에 따라 병합할 수 있다.
- 초기 reference 이미지에서 examples 누락으로 발생한 실패 ZIP은
  `verification_results/docker-py312/validation-packaging-failure.zip`에 남겼다.
  예제 포함과 editable 설치로 보완한 뒤 아래 검증을 통과했다.

## 2026-11-09 실행 결과

검증한 시뮬레이터 소스는 `cd861be8e9efdd075d59c217a51cd83d873f6997`이다.
Docker 설정·본 문서는 검증 뒤 기본적으로 최신 `main`에서 직접 커밋한다. 위험한 구조 변경·병렬 작업·브랜치 보호 정책상 필요한 경우에만 별도 작업 브랜치와 PR을 사용한다.
이미지는 모두 Linux ARM64 / Python 3.12.16, CPU 2개·메모리 4GB 제한으로 실행했다.

| 이미지 타깃 | pytest | full 작업 성공 | skipped |
| --- | --- | --- | --- |
| native | 1046 | 84 | Chrono 7개 |
| chrono | 1046 | 91 | 0 |

chrono 타깃에서 실제 Chrono 10.0.0·Newton 1.7.0·Warp 1.17.0·Cantera 3.2.0를
사용했다. 네이티브 스모크 9개 전부 성공했다. Chrono의 World 전진·복셀 등록·
접촉 콜백·거리 관절·지형·원자적 실행을 포함한다. Newton은 Warp의 CPU 장치로
실행했다. 명세 무결성, Node 관찰자 모의 스모크, 복사/접촉/그리퍼 열 독립
수치 시험도 성공했다.

원시 로그·환경은 `verification_results/docker-chrono-py312/validation.zip`,
추가 명령 콘솔은 같은 디렉터리의 `console.log`에 있다. 버전·이미지 ID·상태
요약은 [DOCKER_VALIDATION_RESULTS.json](DOCKER_VALIDATION_RESULTS.json)에 보존한다.
Conda의 pychrono 배포는 Python distribution metadata가 없어 ZIP의 패키지
버전이 null이다. 별도 Conda 패키지 목록과 실제 네이티브 작업 결과를 함께 기록했다.

2026-11-09 사용자 승인으로 로컬/Docker 검증 통과를 병합 근거로 인정한다.
GitHub CI의 계정 차단 사유와 실제 Docker 검증 결과를 함께 기록한다.
Ubuntu x86-64·다른 Python 버전·CUDA GPU·실제 브라우저 GPU는 추가 검증 대상이다.
