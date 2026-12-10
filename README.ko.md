# Origo

[English](README.md) · **한국어**

초기 인류 수준의 AI 개체가 3D 물리 세계에서 태어나 생존, 도구 만들기, 불, 토기, 건축, 사냥, 소리 전달을 스스로 익혀 가는지 보기 위한 **실험 기반**이다. 언어나 문명이 생겨나는지는 확인할 연구 질문이고, 코드가 미리 보장하는 결과가 아니다.

| | | |
|---|---|---|
| ![시드로 만든 자연 세계: 나무, 돌, 사람 둘과 동물](docs/images/world.jpg) | ![마찰로 불 피우기: 불판에 막대를 비비는 불 쟁기](docs/images/fire_drill.jpg) | ![작업대에서 석기 떼기](docs/images/stone_knapping.jpg) |
| 시드로 만든 자연 세계 | 마찰로 불 피우기(EXP03) | 석기 떼기(EXP01) |

## 무엇인가

세 부분으로 나뉜다. 이 저장소는 세계와 몸이다.

| 부분 | 하는 일 | 위치 |
|---|---|---|
| 세계 | 강체와 깨짐, 지형과 파기, 날씨·해·계절, 물, 열과 불, 재료, 식물·동물·포식자, 익힘과 썩음, 관찰·기록·재생 | 이 저장소 |
| 몸 | 몸과 관절 구동, 감각(눈, 귀, 촉각, 고유감각, 냄새, 맛), 발성, 생리(배고픔, 목마름, 체온, 피로, 부상, 잠, 죽음) | 이 저장소 |
| 지능 | 지각 해석, 학습, 기억, 결정, 언어(신경망) | 별도 저장소(`origo-mind`, 아직 시작 전) |

- 감각은 세계 → 몸 → 지능으로 간다. 지능은 몸을 거쳐 힘·토크와 쥐기·놓기 명령으로만 세계에 닿는다. 세계 상태를 직접 바꾸지 않는다.
- 그래픽보다 물리적 인과를 앞에 둔다. 순간이동식 상호작용이나 미리 정해 둔 정답 이벤트로 대신하지 않는다.
- 지능이 아직 없으니, 실험은 지금 스크립트 제어기가 몸을 움직여 돌린다. 석기, 목재, 불, 건축, 토기, 농경, 수렵, 소리, 문양, 묶기, 자루 붙이기 실험이 있다. 브라우저 관찰 화면으로 직접 볼 수 있다.

문서 목록은 [docs/README.md](docs/README.md)에 있다. 실험 목록과 완료 판정은 [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), 구조와 결정 기록은 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), 목표·진행 상황·작업 원칙은 [docs/WORKING.md](docs/WORKING.md)에 있다.

## 의존성

**컴퓨터에 미리 있어야 하는 것**(이 저장소가 설치하지 않는다)

- Linux x86_64
- Vulkan을 지원하는 NVIDIA GPU와 드라이버(화면과 개체의 눈을 렌더한다)
- C++ 컴파일러(g++ 13에서 확인), `git`, `curl`, `tar`, `bzip2`, `patch`
- 설치할 때 인터넷(conda-forge, PyPI, Jolt 소스를 받는다)

**저장소 안에 설치되는 것**(정확한 버전은 [environment.yml](environment.yml)과 [cpp/CMakeLists.txt](cpp/CMakeLists.txt))

| 이름 | 쓰는 곳 |
|---|---|
| Python 3.12, CMake, Ninja | 실행과 C++ 코어 빌드 |
| Jolt Physics (C++) | 강체 물리. 빌드 때 고정 커밋을 받아 [cpp/patches/](cpp/patches/)의 패치를 적용한다 |
| pybind11 | C++ 코어를 Python에 연결 |
| SAPIEN | 렌더(관찰 화면, 개체의 눈) |
| NumPy, SciPy | 수치 계산 |
| manifold3d, trimesh | 형상 연산(깨기, 자르기, 빚기) |
| Landlab | 토양 수분용으로 고정해 둔 부품(지금 코드는 쓰지 않고, 함께 설치되는지만 시험한다) |
| pvlib | 해의 위치와 햇빛 |
| pytest | 시험 |

## 실행 방법

설치되는 것은 모두 저장소 안의 `.wsenv/`(Python 환경, 도구, 내려받은 캐시)와 `build/`(C++ 빌드)에 들어간다. 둘 다 git 밖이다. 전역 설치나 셸 설정 변경은 없다.

아래 명령은 모두 저장소 루트에서 실행한다.

1. 받기
   ```bash
   git clone https://github.com/IkJun1/origo-world.git
   ```
   ```bash
   cd origo-world
   ```

2. micromamba(conda 환경 도구, 실행 파일 하나)를 `.wsenv/bin/`에 받기
   ```bash
   mkdir -p .wsenv && curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C .wsenv bin/micromamba
   ```

3. Python 환경을 `.wsenv/ws-a`에 만들기(몇 분, 약 2.3 GB)
   ```bash
   HOME=$PWD/.wsenv/home XDG_CACHE_HOME=$PWD/.wsenv/cache MAMBA_ROOT_PREFIX=$PWD/.wsenv/mamba .wsenv/bin/micromamba create -y -p $PWD/.wsenv/ws-a -f environment.yml
   ```
   앞에 붙인 세 변수는 저장소 밖을 건드리지 않게 한다. 그대로 두면 micromamba가 환경 목록을 `~/.conda/`에 적고, 패키지 캐시를 `~/.cache/`와 `~/micromamba/`에 둔다.

   다 만든 뒤 캐시를 지우면 1.7 GB로 준다(환경은 그대로 동작한다).
   ```bash
   rm -rf .wsenv/cache .wsenv/mamba/pkgs
   ```

4. C++ 코어 빌드(결과는 `src/origo/_core*.so`). C++ 코드를 고쳤거나 새로 받은 뒤에는 두 번째 줄만 다시 돌린다.
   ```bash
   PATH=$PWD/.wsenv/ws-a/bin:$PATH cmake -S cpp -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DPython_EXECUTABLE=$PWD/.wsenv/ws-a/bin/python
   ```
   ```bash
   PATH=$PWD/.wsenv/ws-a/bin:$PATH cmake --build build -j "$(nproc)"
   ```

5. 되는지 확인(관찰 화면 시험, 1분 안쪽)
   ```bash
   .wsenv/ws-a/bin/python -m pytest -q tests/test_i03_observer.py
   ```

6. 실험을 브라우저로 보기. 띄운 뒤 http://127.0.0.1:8000/ 을 연다.
   ```bash
   .wsenv/ws-a/bin/python tools/exp_view.py --web 8000
   ```
   - 실험은 화면 왼쪽 위 '실험' 목록에서 바꾼다. 조작은 화면 아래 버튼과 `?`(키 목록)에 있다. 화면을 두 번 누르면 그 자리의 물체를 찌른다.
   - 다른 컴퓨터에서 볼 때는 SSH 터널(`ssh -L 8000:127.0.0.1:8000 이 컴퓨터`)이나 VS Code 포트 전달로 연다.
   - 옵션: 실험 번호(예: `tools/exp_view.py 07 --web 8000`)로 그 실험부터 시작, `--sim 600` 모의 시간(기본 3600초 뒤 끝난다), `--size 1280x720` 화면 크기, `--noise-seed N` 실행 잡음 시드.

### 그 밖의 명령

- 자연 세계를 돌아다니며 보기(지도는 `/map`): `.wsenv/ws-a/bin/python tools/world_view.py --web 8000`. `--seed N`은 다른 세계, `--cam X Y Z YAW PITCH`는 첫 시점, `--speed 8`은 빨리 돌리기다. 화면 왼쪽 위 '놓기'에서 종류를 고르고 땅을 누르면 사람·동물·돌·나무를 놓고, '내 캐릭터'(j)로 사람 하나를 조종한다(w s a d 걷기, Shift 달리기, 끌기 둘러보기, e 집기/놓기, z 쪼그리기, j 그만).
- 지능처럼 내 코드로 개체를 움직이기: [examples/c_example.py](examples/c_example.py)(화면 없음), [examples/c_view.py](examples/c_view.py)(브라우저 화면).
- 전체 시험(약 12분, GPU를 쓴다): `.wsenv/ws-a/bin/python -m pytest -q`
- 속도 시험(P08)만: `.wsenv/ws-a/bin/python bench/p03.py`
- 여러 잡음 시드에서 실험 성공률 보기: `PYTHONPATH=src .wsenv/ws-a/bin/python -m origo.experiments.seeds exp01 exp07 --seeds 0 1 2 3 4`

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `src/origo/` | 파이썬 패키지. 분야마다 폴더 하나: `w_world`(세계 루프·청크·하늘·실행기), `k_mech`(몸체·관절), `s_solids`(깨짐·점토), `m_matter`(재료), `f_fluids`(물·공기·흙), `t_thermal`(열·불), `c_chem`(음식·먹기·익히기), `o_optics`(렌더·겉모습), `a_acoustics`(소리), `g_ecology`(식물·동물·포식자), `b_body`(몸·감각·생리, 지능이 쓰는 `Env`), `i_interface`(관찰자·계약), `experiments`(스크립트 실험 장면) |
| `cpp/` | C++ 코어: Jolt Physics, 접촉 패치, 스텝 훅, 스냅숏 |
| `tests/` | pytest 시험. 요구 번호마다 파일 하나(예: `test_g06_predator.py`) |
| `tools/` | 브라우저 보기: `exp_view.py`(실험), `world_view.py`(자연 세계·놀이터) |
| `bench/` | 속도 측정(`p03.py`가 P08 속도 회귀) |
| `examples/` | 지능이 `Env`로 붙는 예 |
| `docs/` | 설계 문서(목록: [docs/README.md](docs/README.md)) |

지난 구현과 엔진 조사 코드는 git 태그 `archive`에 있다.

## 지우기

저장소 폴더를 지우면 다 없어진다. 저장소는 두고 설치만 지우려면 이렇게 한다.

```bash
rm -rf .wsenv build src/origo/_core*.so
```

저장소 밖에 남는 것은 SAPIEN 창 모드를 쓸 때 생기는 `~/.sapien/imgui.ini` 하나다(창 모드 시험이 쓴다, 브라우저 보기는 쓰지 않는다). GPU 드라이버가 자기 셰이더 캐시를 홈 아래에 둘 수도 있다.

## 라이선스

[MIT](LICENSE)
