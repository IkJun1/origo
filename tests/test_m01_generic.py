"""M01·REQUIREMENTS 6절 4(일반성 검사): 모델 코드에 재료 이름으로 갈리는 분기가 없다. 기준은 돌리기 전에 적었다:
- `src/wsim`(재료 표 `materials.py`와 실험 장면 `experiments/` 밖)의 코드 줄에서 재료 이름 문자열을 `==`·`!=`·`in (…)`로 견주는 곳이 0이다.
  (재료를 정하는 곳 — 지형은 흙, 몸은 피부, 새 점토 덩이는 점토 — 은 분기가 아니라 장면 정의라 허용한다.)
- 재료 표의 모든 재료에 밀도·마찰·반발·구름 저항·색·출처가 있다."""
import pathlib
import re
from wsim.m_matter.materials import MATERIALS

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'src' / 'wsim'


def test_no_material_name_branches():
    names = '|'.join(MATERIALS); bad = []
    cmp = re.compile(r"""(==|!=)\s*['"](%s)['"]|['"](%s)['"]\s*(==|!=)""" % (names, names))
    member = re.compile(r"""\bin\s*[\(\[\{][^)\]\}]*['"](%s)['"]""" % names)
    for f in sorted(ROOT.rglob('*.py')):
        if 'experiments' in f.parts or f.name == 'materials.py': continue
        for i, line in enumerate(f.read_text().split('\n'), 1):
            code = line.split('#')[0]
            if cmp.search(code) or ('material' in code and member.search(code)): bad.append(f'{f.relative_to(ROOT)}:{i}: {code.strip()[:100]}')
    assert not bad, bad


def test_material_table_complete():
    for name, m in MATERIALS.items():
        for k in ('density', 'friction', 'restitution', 'rolling', 'color', 'source'):
            assert k in m, (name, k)
