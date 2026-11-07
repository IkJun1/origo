
## v0.3 추가 검증 (2026-11-08)

`docs/V03_IMPLEMENTATION.md`를 읽고 기존 검증을 반복할 때 다음도 수행한다.

```bash
python -m pytest -q tests/test_agent_boundary.py tests/test_visualize.py
python -m systema agent-demo --steps 100 --out output/agent_demo.json
python scripts/smoke_optional_backends.py --backend chrono
```

- `agent-demo`는 **별도 프로세스의 감각/행동 통신** 검증이며 악성 에이전트에 대한 OS 보안 격리 검증은 아니다.
- Chrono 충돌 초기화 패치가 실제 PyChrono 10.0 환경에서 정상 작동하는지, 120스텝 뒤 구의 높이와 접촉 수를 기록한다.
- 회전된 GLB 형상의 좌표가 실제 강체 방향과 일치하는지 확인한다.
- 이전에 미완성이었던 고충실 파괴·FSI·GPU 동적 topology 검증을 이번 수정만으로 PASS 처리하지 않는다.
