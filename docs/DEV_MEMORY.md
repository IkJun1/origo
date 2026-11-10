# 개발 기억 (DEV_MEMORY)

세션이 바뀌거나 context가 압축돼도 잃으면 안 되는 내용만 둔다.
**읽기:** 세션 시작 시, context 압축 직후. **쓰기:** 결정을 내린 즉시. 끝난 항목은 지운다. 200줄 이하.
이력은 git, 작업 목록은 [진행표](SYSTEM_A_IMPLEMENTATION_PROGRESS.md), 설계는 [ARCHITECTURE](ARCHITECTURE.md), 수치 기준은 [NUMERICS](NUMERICS.md).

## 결정 (이유와 함께)

- **System B = Human Body, System C = Human Intelligence** (2026-11-09 사용자 정정). SA-1.0 2~3절의 역전 표기는 0절 정정으로 해석하고 원문은 고치지 않는다. 이유: 2~3절은 `check_final_acceptance.py`가 SHA-256으로 고정.
- **`main` 직접 개발, 로컬/Docker 검증을 병합 근거로 인정** (2026-11-09 사용자 승인). 이유: GitHub Actions가 계정 결제·사용 한도로 시작되지 않음. 위험한 구조 변경·병렬 작업만 브랜치/PR.
- **네이티브 주 엔진 후보는 Chrono 우선.** Newton은 독립 구형 실험, Cantera는 독립 반응기, preCICE는 모의 계약 수준. 한 강체를 두 엔진이 동시에 적분하지 않는다.
- **동적 FEM(`DynamicTetSolid`)은 자기 질량·운동량·탄성에너지의 유일 소유자.** 같은 물체를 `Mechanics`에 중복 등록하지 않는다. 이유: 이중 지출·이중 적분 방지.
- **등가 정적 해석(`contact_structure_response`)은 동적 충돌 에너지의 근거가 아니다.** World 에너지에 입금하지 않는다.
- **짝 임펄스의 운동에너지 차이는 진단값.** 열·파괴 에너지 소유자가 생기기 전까지 자동 입금하지 않는다.
- **B1 굽힘 0.05 m 실패(17.65%)는 기록으로 보존**, 임계값 10%를 완화하지 않는다.
- **문서 구조** (2026-11-10 사용자 요청): 현재 문서는 `docs/` 최상위 9개만 둔다. 버전별 노트는 `docs/history/versions/`, 그 밖의 과거 문서는 `docs/history/`에 동결. 한 사실은 한 문서에만 쓴다.
- **AGENTS.md는 목적·System A 목표·참고 문서·체크리스트 지침·단위 규약만 둔다** (2026-11-11 사용자 결정). Git 절차·보고 형식·안전 규칙은 넣지 않는다.
- **진행표 = 작업 목록.** `[ ]`를 골라 시작하고 끝나면 `[x]` + 테스트 경로. 게이트 승인은 EVIDENCE.json만.

## 함정

- `tests/test_implementation_progress.py`: 진행표의 모든 `[x]` 줄에 실제 존재하는 `tests/`·`scripts/` 경로가 있어야 한다. 서술문에 존재하지 않는 테스트 파일명을 쓰면 실패한다.
- `tests/test_system_roles_documentation.py`: AGENTS.md, README.md, ARCHITECTURE.md의 A/B/C 역할 문구를 검사한다. 이 문구를 바꿀 때 같이 고친다.
- 과거 F1a/F1b/F3 검증은 저장소가 아닌 ZIP 작업 트리에서 `PYTHONPATH=src uv run --no-project ...`로 돌린 부분 실행이었다. 저장소에서는 `uv run python -m pytest -q`로 전체를 돌린다.
- 활성 변형체가 있으면 `World.use_native_mechanics`와 ballistic CCD 경로는 거부된다(의도된 동작).
- `DynamicTetSolid.geometry_revision`은 적분 스텝 수다. 노드 변위를 외부에서 직접 바꾸면 추적되지 않는다(F3 잔여 과제).
- `coupling.py`는 2,858줄 단일 클래스다. 수정 시 영향 범위가 넓으니 관련 테스트를 넓게 돌린다.
- 셸 glob `docs/V*.md`는 `VALIDATION*.md`도 잡는다.

## 환경 메모 (개발 PC, 2026-11-10 확인)

- Linux, Docker 29.9 사용 가능. 로컬에는 Chrono/Newton/Cantera가 **없다** → 네이티브 시험은 Docker `chrono` 타깃 ([VALIDATION.md](VALIDATION.md) 2절).
- 전체 pytest 약 30초.

## 현재 작업

- 없음. 다음 물리 작업부터 진행.

## 다음 물리 작업 (진행표 기준)

1. **S01 F3 잔여:** 노드 변위의 단일 변경 경로 강제, revision 기반 충돌/센서 geometry 생성과 캐시 무효화. 시작점 `src/systema/dynamic_fem.py`, `src/systema/world.py::step_mechanics`.
2. **K03 F2:** 강체–FEM 자동 접촉 solver(비관통·마찰·반발·회전 결산). 작용·반작용과 지지 반력·마찰열·외력 일이 같은 원장으로 닫히는 시험을 먼저 정의.
3. **S02 F4:** 보정된 강도 모델로 실패 요소를 파편·물질·열·운동량 소유자로 전환. 선형 FEM 소변형 범위를 넘으면 다른 솔버를 먼저 고른다.

## 열린 질문 (사용자 결정 필요)

- `uv.lock` 커밋 여부 (현재 미추적).
- `coupling.py` 분리 리팩터 여부와 시점.
- 루트 `MANIFEST_SHA256.json`은 v0.3 이후 갱신되지 않음 → 삭제하거나 릴리스 때만 생성.
