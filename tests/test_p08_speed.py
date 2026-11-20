"""P08: P03 장면(물리·렌더·소리 + B 흉내 8개 프로세스, 가짜 부하 포함)이 실시간 4배 이상. 두 번 연속 미달이면 실패(ARCHITECTURE 8.3절)."""
import json, os, subprocess, sys
from conftest import ROOT


def test_p08_p03_at_least_4x():
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'bench', 'p03.py'), '--runs', '2'], capture_output=True, text=True, timeout=1800)
    rows = [json.loads(l) for l in r.stdout.splitlines() if l.startswith('{')]
    assert rows, r.stderr[-3000:]
    for row in rows: print(row['rtf'], row['over_budget_x1_5'])
    assert r.returncode == 0, f"P02 미달: {[round(x['rtf'], 2) for x in rows]}"
    assert all(x['e_bad'] == 0 for x in rows)          # 렌더 자세 = 물리 자세(E)
    assert all(x['rejected_cmds'] == 0 for x in rows)
