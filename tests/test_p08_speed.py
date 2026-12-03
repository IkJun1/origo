"""P08: P03 장면(물리·렌더·소리 + B 프로세스 기본 사양 8명, 가짜 부하 포함)이 실시간 4배 이상(B BPF1: 2026-12-03부터 B 흉내 8개 대신 실제 B). 두 번 연속 미달이면 실패(ARCHITECTURE 8.3절).
P01: 렌더 프로세스의 GPU 메모리가 6 GB(A의 몫, 잠정) 이하다(nvidia-smi로 잰 값이 0보다 커야 잰 것이다)."""
import json, os, subprocess, sys
from conftest import ROOT


def test_p08_p03_at_least_4x():
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'bench', 'p03.py'), '--runs', '2', '--b-spec', 'basic'], capture_output=True, text=True, timeout=1800)
    rows = [json.loads(l) for l in r.stdout.splitlines() if l.startswith('{')]
    assert rows, r.stderr[-3000:]
    for row in rows: print(row['rtf'], row['over_budget_x1_5'])
    assert r.returncode == 0, f"P02 미달: {[round(x['rtf'], 2) for x in rows]}"
    assert all(x['e_bad'] == 0 for x in rows)          # 렌더 자세 = 물리 자세(E)
    assert all(x['rejected_cmds'] == 0 for x in rows)
    assert all(0 < x['render_gpu_mib'] <= 6144 for x in rows), [x['render_gpu_mib'] for x in rows]
