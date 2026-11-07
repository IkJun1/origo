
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

## v0.4 추가 검증 요청 (v0.3 재검증 결과 후속)

- `git rev-parse HEAD`를 기록하고 `python scripts/collect_pc_validation.py --suite baseline`을 재실행한다. Pytest 예상 기준은 **87개**다.
- `tests/test_agent_boundary.py`의 큰 관측 프레임·입력을 읽지 않는 자식·반복 요청 회귀 테스트를 재실행한다. 실패 시 표준 출력·오류·실제 시간·프로세스 생존 여부를 기록한다.
- `IncompressibleMAC3D.project`의 8³/16³/32³/64³ 압력 투영 단독 실행 시간과 전체 `step` 시간을 **구분**하여 측정한다. 첫 실행과 캐시 재사용 실행도 분리하고 `max_divergence`, RSS, 최대 반복 수/수렴 실패를 기록한다.
- v0.3의 기존 MAC 솔버와 동일한 초기 속도·경계·시간 간격에서 최종 속도 차이와 발산을 비교한다. 수렴 실패나 회귀가 있으면 FAIL로 표시한다.
- Chrono 1,000개 강체 0.5초 실패와 2초 정착 성공을 유지해 기록하고, 충돌 후 시간에 따른 높이 오차를 곡선으로 기록한다. 기준을 바꿔 통과시키지 않는다.
- NVIDIA GPU가 있는 경우에만 Newton CUDA·Warp 장치와 실제 GPU 사용을 재검증한다. 미보유 환경에서는 BLOCKED로 표시한다.
- 로컬 수정이 필요하면 `fixes.patch`, 변경된 테스트, 로그, `issues.md`, `report.md`를 ZIP으로 제출한다.


## v0.5 추가 PC 검증 요청

- 기준: v0.5 커밋 SHA 기록. `python -m pytest -q tests` (91개 예상), `python scripts/validate_numeric.py`, `python scripts/validate_advanced_numeric.py`.
- `IncompressibleMAC3D.advect_density`를 8³/16³/32³/64³에서 독립 성분 2종에 대해 실행. 입력과 출력의 총 질량 `sum(density)*dx**3`, 최소 밀도, 서브스텝, 메모리/시간 기록.
- 닫힌 경계에서 양/음 방향 유동, 비발산/비비발산 속도, 장시간 CFL 서브스텝, 저장·복원 후 재현성 확인.
- Chrono 1000개 0.5초 정착 실패를 숨기지 말고 0.2~2초 높이/접촉/속도 곡선, 충돌 solver 반복/공차/마찰 파라미터에 따른 민감도 측정. 기준 변경은 승인 없이 금지.
- NVIDIA GPU 사용 가능한 경우 Newton CUDA/VRAM 실제 측정. 없는 경우 BLOCKED.
- Cantera 반응과 이 수송 커널은 아직 연동되지 않았으므로 '화학-유동 결합 성공'으로 판정하지 말 것.
