# Origo

[English](README.md) · **한국어**

사람이 사는 자연 세계를 3D 물리로 돌리는 시뮬레이션이다. 사람은 감각과 생리를 가지고, 힘·토크와 쥐기 명령으로만 움직인다. 명령은 스크립트 제어기나 직접 짠 코드가 보낸다.

| | | |
|---|---|---|
| ![시드로 만든 자연 세계: 나무, 돌, 사람 둘과 동물](docs/images/world.jpg) | ![마찰로 불 피우기: 불판에 막대를 비비는 불 쟁기](docs/images/fire_drill.jpg) | ![작업대에서 석기 떼기](docs/images/stone_knapping.jpg) |
| 시드로 만든 자연 세계 | 마찰로 불 피우기(EXP03) | 석기 떼기(EXP01) |

## 구현된 것

- **물리:** 강체(Jolt Physics), 재료 물성에 따른 깨짐·자르기·닳음, 젖은 점토 빚기, 끈으로 묶기와 송진으로 붙이기.
- **지형과 기후:** 시드로 만드는 8 km 세계와 청크 스트리밍, 땅 파기, 날씨·해·계절, 빨리감기.
- **물·열·불:** 지표수, 부력과 항력, 토양 수분, 그릇 속 물, 얼기와 녹기, 열 전달, 발화, 번지는 불, 숯과 재.
- **생물:** 자라는 식물, 베어 넘길 수 있는 나무, 수가 돌아오는 야생 동물, 켜고 끄는 포식자, 익고 썩는 음식.
- **사람:** 두 팔과 쥐고 놓고 묶는 손이 달린 캡슐 몸, 걷기·쪼그리기·눕기, 눈(렌더 카메라)·귀·촉각·고유감각·냄새·맛, 발성, 배고픔·목마름·체온·피로·부상·잠·죽음. 감각 사양 셋(낮음·기본·사람). 고개 돌리기는 선택이고 기본으로 꺼져 있다.
- **제어 API:** `Env`가 세계를 진행하고, 관측을 주고, 행동을 받고, 저장·복원·기록·재생한다. 세계를 만들 때 사람 둘레에 먹을 것·물 등을 놓고 사람마다 시작 배고픔·목마름·체온·졸림을 정할 수 있다(`scene`, `body`. `src/origo/b_body/env.py`의 `build_world`).
- **관찰 화면:** 브라우저에서 자유 시점과 사람의 눈, 정지와 배속, 물체 찌르기, 물건을 놓는 놀이터.
- **실험:** 스크립트 실험 11개가 통과한다: 석기, 목재, 불, 건축, 토기, 농경, 수렵, 소리, 문양, 묶기, 자루 붙이기.

결과는 재료 물성, 형상, 가한 힘과 열에서 나온다. 레시피, 순간이동식 상호작용, 미리 정해 둔 성공 사건은 없다.

문서 목록은 [docs/README.md](docs/README.md)에 있다.

## 의존성

**컴퓨터에 미리 있어야 하는 것**(이 저장소가 설치하지 않는다)

- Linux x86_64
- Vulkan을 지원하는 NVIDIA GPU와 드라이버(화면과 개체의 눈을 렌더한다)
- C++ 컴파일러(g++ 13에서 확인), `git`, `curl`, `tar`, `bzip2`, `patch`
- `libGL.so.1`(Debian/Ubuntu 패키지 `libgl1`. OpenCV가 쓴다. 화면 없는 서버에는 보통 없다)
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
- 직접 짠 코드로 `Env`를 거쳐 사람을 움직이기: [examples/c_example.py](examples/c_example.py)(화면 없음), [examples/c_view.py](examples/c_view.py)(브라우저 화면). 돌리기: `PYTHONPATH=src .wsenv/ws-a/bin/python examples/c_example.py`. 다른 저장소에서 `origo`를 쓰려면 C++ 코어를 먼저 빌드한 뒤, `environment.yml`의 패키지가 있는 Python 환경에 이 저장소를 편집 모드로 설치한다: `pip install -e /이/저장소/경로`.
- 전체 시험(약 12분, GPU를 쓴다): `.wsenv/ws-a/bin/python -m pytest -q`
- 속도 시험(P08)만: `.wsenv/ws-a/bin/python bench/p03.py`
- 여러 잡음 시드에서 실험 성공률 보기: `PYTHONPATH=src .wsenv/ws-a/bin/python -m origo.experiments.seeds exp01 exp07 --seeds 0 1 2 3 4`

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `src/origo/` | 파이썬 패키지. 분야마다 폴더 하나: `w_world`(세계 루프·청크·하늘·실행기), `k_mech`(몸체·관절), `s_solids`(깨짐·점토), `m_matter`(재료), `f_fluids`(물·공기·흙), `t_thermal`(열·불), `c_chem`(음식·먹기·익히기), `o_optics`(렌더·겉모습), `a_acoustics`(소리), `g_ecology`(식물·동물·포식자), `b_body`(몸·감각·생리, 제어 API `Env`), `i_interface`(관찰자·계약), `experiments`(스크립트 실험 장면) |
| `cpp/` | C++ 코어: Jolt Physics, 접촉 패치, 스텝 훅, 스냅숏 |
| `tests/` | pytest 시험. 요구 번호마다 파일 하나(예: `test_g06_predator.py`) |
| `tools/` | 브라우저 보기: `exp_view.py`(실험), `world_view.py`(자연 세계·놀이터) |
| `bench/` | 속도 측정(`p03.py`가 P08 속도 회귀) |
| `examples/` | 직접 짠 코드로 `Env`를 거쳐 사람을 움직이는 예 |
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
