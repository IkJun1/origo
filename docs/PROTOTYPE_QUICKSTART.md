# System A / 실행 가능한 통합 프로토타입 Quickstart (v0.58)

## 설치

Python 3.11 이상과 uv를 준비하고 저장소 루트에서 실행:

    uv sync

GPU는 필요 없습니다. 이 프로토타입은 CPU NumPy/Scipy 참조
경로를 사용합니다. 기본 명령은 PyChrono/Newton/Cantera 네이티브
패키지를 요구하지 않습니다. \`--export-glb\` 사용 시 trimesh가
필요하며 기본 dev 환경에 포함돼 있습니다.

## 1. 로컬 인터랙티브 시뮬레이터

    uv run python -m systema serve --scene living --port 8765

브라우저에서 **http://127.0.0.1:8765/** 열기.

- 동일 실제 높이장/복셀을 렌더하는 원시 RGB 카메라와 XY 지도.
- 물체·식물·동물의 현재 상태 및 물/탄소 총량(관찰자 전용).
- 0.2초 또는 2초 시뮬레이션 진행, 실제 돌에 힘 적용,
  통나무 복셀 가공, 소리 생성, 사슴 이동 목표.
- 인메모리 체크포인트 저장/복원/리셋.
- 행동별 전후 SHA-256 상태 해시 기록 및 동일 입력 재현 버튼.

이 인터페이스는 의도적으로 **127.0.0.1(로컬호스트)에만**
바인딩됩니다. 공개 네트워크에 연결하는 인증 서버가 아닙니다.
민감한 World 내부 상태가 포함돼 있으므로 System C AI에는
이 HTTP 관찰자 API를 연결하지 마세요.

## 2. 기록 가능한 일괄 시뮬레이션

    uv run python -m systema living-demo --out output/living_prototype --steps 30 --export-glb

산출:
- \`before.png\` / \`after.png\`: 실제 물리 지형·복셀을 보는 RGB.
- \`world.glb\`: 선택적 지형 및 물체 형상 시각화.
- \`checkpoint.json\`: 물리·생태·탄소·물 연동 상태.
- \`report.json\`: 대상 세계의 장부, 스텝 수, 재현성 검증 결과.

## 3. 외부 AI 프로세스 / 감각 경계 검증

    uv run python -m systema living-agent-demo --steps 10
    uv run python -m systema living-agent-demo --agent-script examples/agent_forward.py --steps 10

에이전트 프로세스는 RGB, 음압, 접촉 충격량, 체온 및
몸 기준 자이로·중력 방향만 관찰합니다. 예제는 **학습되지
않은 기준 행동**이며 실제 발달 지능을 구현한 것이 아닙니다.
새 행동 프로토콜 v3은 세계 좌표가 아닌 몸 기준 힘을 허용합니다.
임의의 제3자 코드는 별도 OS/컨테이너 격리가 필요합니다.

## 4. 실제 재료 변화와 반복 실험

    uv run python -m systema tool-demo --out output/tool_work
    uv run python -m systema timeline-demo --out output/prototype_timeline.json

\`tool-demo\`는 목재 복셀을 제거해 질량을 잔해 장부로 옮기고
RGB·음향 변화를 검사합니다. \`timeline-demo\`는 조작 순서,
전후 상태 해시 및 새 실행에서의 단계별 재현 일치 여부를 저장합니다.

## 5. 전체 검증

    uv run python scripts/run_validation.py --profile full

Actions에서 Python 3.11/3.12/3.13 기본 회귀와 실제 설치된
선택적 네이티브 엔진을 검증합니다.

## 엄격한 현실성 한계

이 장면은 **실행 가능한 통합 연구 프로토타입**입니다.
기하학적 충돌 및 일부 물/탄소 장부의 일관성은 검사하지만,
실제 세계와 동일한 정확도의 복잡한 툴 제작, 전 물리 강결합,
지능 및 인체 운동계는 미구현입니다. 시스템 전체의
48개 엄격 완료 조건은 충족되지 않았습니다.

## v0.62 — 브라우저 물리 그리퍼 조작

    uv run python -m systema serve --scene living-gripper --port 8765

기존 지형·물·식물·사슴이 함께 움직이는 장면에서 돌 앞에 신체가 추가됩니다. 몸 앞의 물체 잡기, 몸 기준 힘 적용, 놓기, 스텝 실행, 재생·복원을 브라우저에서 수행할 수 있습니다. 실제 돌의 위치는 외부 에이전트가 조작하는 직접 텔레포트가 아니라 신체와 물체 사이에 작용하는 물리 힘쌍으로 변화합니다. System C는 내부 ID에 접근할 수 없고, 이 화면의 식별자는 관찰자 전용입니다.
