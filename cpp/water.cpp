// 지표수 2.5D(F01): 얕은 물 방정식 1차 유한 체적. 정수압 재구성(Audusse 2004) + HLL + Manning 마찰(음해), 비분할, 전진 오일러, CFL 부분 스텝.
// f_fluids/water.py가 젖은 칸 상자를 잘라 넘긴다(상자·장부는 Python). numpy 작은 배열 연산의 고정 비용을 피하려고 C++에 둔다.
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace swe {
static const double G = 9.81, H_DRY = 1e-4;

struct Face { double F0, F1L, F1R, F2; };

// 면 하나: 왼쪽(hL, zL, uL 법선, tL 접선)·오른쪽 상태
static inline Face flux(double hL, double zL, double uL, double tL, double hR, double zR, double uR, double tR) {
	double zf = std::max(zL, zR), hLs = std::max(0.0, hL + zL - zf), hRs = std::max(0.0, hR + zR - zf);
	Face f{0, 0, 0, 0};
	double cL = std::sqrt(G * hLs), cR = std::sqrt(G * hRs);
	if (hLs > 0 || hRs > 0) {
		double sL = std::min(uL - cL, uR - cR), sR = std::max(uL + cL, uR + cR);
		if (hLs <= 0) { sL = uR - 2 * cR; sR = uR + cR; }          // 마른 쪽 앞머리 파속(Toro)
		else if (hRs <= 0) { sL = uL - cL; sR = uL + 2 * cL; }
		double FL0 = hLs * uL, FR0 = hRs * uR, FL1 = hLs * uL * uL + 0.5 * G * hLs * hLs, FR1 = hRs * uR * uR + 0.5 * G * hRs * hRs;
		if (sL >= 0) { f.F0 = FL0; f.F1L = FL1; }
		else if (sR <= 0) { f.F0 = FR0; f.F1L = FR1; }
		else {
			double den = sR - sL > 1e-12 ? sR - sL : 1.0;
			f.F0 = (sR * FL0 - sL * FR0 + sL * sR * (hRs - hLs)) / den;
			f.F1L = (sR * FL1 - sL * FR1 + sL * sR * (hRs * uR - hLs * uL)) / den;
		}
	}
	double F1 = f.F1L;
	f.F2 = f.F0 * (f.F0 >= 0 ? tL : tR);                              // 접선 운동량: 질량 유속의 풍상
	f.F1L = F1 + 0.5 * G * (hL * hL - hLs * hLs); f.F1R = F1 + 0.5 * G * (hR * hR - hRs * hRs);   // 정수압 재구성 보정
	return f;
}

// h hu hv(제자리 갱신), z: (ny, nx). open = (y0, y1, x0, x1) 열린 경계인지(아니면 그 변 밖은 마른 칸).
// 돌려줌: 부분 스텝 수, 열린 경계로 나간 부피(m³). 상자 안쪽 변에 유속이 생기면 예외(상자 여유가 모자람)
std::pair<int, double> step(double *h, double *hu, double *hv, const double *z, int ny, int nx, double cell, double n_man, double dt_total, const bool open[4], double cfl) {
	std::vector<double> u(ny * nx), v(ny * nx), dh(ny * nx), dq(ny * nx), dr(ny * nx);
	double t = 0, out = 0; int n = 0;
	auto vel = [&](int c, double &uu, double &vv) { if (h[c] > H_DRY) { uu = hu[c] / h[c]; vv = hv[c] / h[c]; } else uu = vv = 0; };
	while (t < dt_total - 1e-12) {
		double smax = 0;
		for (int c = 0; c < ny * nx; ++c) { vel(c, u[c], v[c]); smax = std::max(smax, std::max(std::fabs(u[c]), std::fabs(v[c])) + std::sqrt(G * std::max(h[c], 0.0))); }
		double dt = std::min(dt_total - t, cfl * cell / std::max(smax, 1e-9));
		std::fill(dh.begin(), dh.end(), 0.0); std::fill(dq.begin(), dq.end(), 0.0); std::fill(dr.begin(), dr.end(), 0.0);
		double o = 0;
		// x 방향 면(법선 u, 접선 v): 줄 j, 면 k = 0..nx(칸 k−1과 k 사이)
		for (int j = 0; j < ny; ++j) for (int k = 0; k <= nx; ++k) {
			int a = j * nx + k - 1, b = j * nx + k;
			double hL, zL, uL, tL, hR, zR, uR, tR;
			if (k == 0) { hR = h[b]; zR = z[b]; uR = u[b]; tR = v[b]; zL = zR; if (open[2]) { hL = hR; uL = std::min(uR, 0.0); tL = tR; } else { hL = uL = tL = 0; } }
			else { hL = h[a]; zL = z[a]; uL = u[a]; tL = v[a]; }
			if (k == nx) { zR = zL; if (open[3]) { hR = hL; uR = std::max(uL, 0.0); tR = tL; } else { hR = uR = tR = 0; } }
			else if (k > 0) { hR = h[b]; zR = z[b]; uR = u[b]; tR = v[b]; }
			Face f = flux(hL, zL, uL, tL, hR, zR, uR, tR);
			if (k > 0) { dh[a] -= f.F0; dq[a] -= f.F1L; dr[a] -= f.F2; }
			if (k < nx) { dh[b] += f.F0; dq[b] += f.F1R; dr[b] += f.F2; }
			if (k == 0) { if (!open[2] && f.F0 != 0) throw std::runtime_error("surface water reached the edge of its compute box"); o -= f.F0; }
			if (k == nx) { if (!open[3] && f.F0 != 0) throw std::runtime_error("surface water reached the edge of its compute box"); o += f.F0; }
		}
		std::vector<double> ex(dq), ey(dr);                            // x면의 법선 운동량 → hu, 접선 → hv
		std::fill(dq.begin(), dq.end(), 0.0); std::fill(dr.begin(), dr.end(), 0.0);
		// y 방향 면(법선 v, 접선 u): 열 i, 면 k = 0..ny
		for (int i = 0; i < nx; ++i) for (int k = 0; k <= ny; ++k) {
			int a = (k - 1) * nx + i, b = k * nx + i;
			double hL, zL, uL, tL, hR, zR, uR, tR;
			if (k == 0) { hR = h[b]; zR = z[b]; uR = v[b]; tR = u[b]; zL = zR; if (open[0]) { hL = hR; uL = std::min(uR, 0.0); tL = tR; } else { hL = uL = tL = 0; } }
			else { hL = h[a]; zL = z[a]; uL = v[a]; tL = u[a]; }
			if (k == ny) { zR = zL; if (open[1]) { hR = hL; uR = std::max(uL, 0.0); tR = tL; } else { hR = uR = tR = 0; } }
			else if (k > 0) { hR = h[b]; zR = z[b]; uR = v[b]; tR = u[b]; }
			Face f = flux(hL, zL, uL, tL, hR, zR, uR, tR);
			if (k > 0) { dh[a] -= f.F0; dq[a] -= f.F1L; dr[a] -= f.F2; }
			if (k < ny) { dh[b] += f.F0; dq[b] += f.F1R; dr[b] += f.F2; }
			if (k == 0) { if (!open[0] && f.F0 != 0) throw std::runtime_error("surface water reached the edge of its compute box"); o -= f.F0; }
			if (k == ny) { if (!open[1] && f.F0 != 0) throw std::runtime_error("surface water reached the edge of its compute box"); o += f.F0; }
		}
		double kk = dt / cell;
		for (int c = 0; c < ny * nx; ++c) {
			h[c] += kk * dh[c]; hu[c] += kk * (ex[c] + dr[c]); hv[c] += kk * (ey[c] + dq[c]);
			if (h[c] > H_DRY) {                                        // Manning(음해): q /= 1 + dt g n² |u| / h^(4/3)
				double sp = std::sqrt(hu[c] * hu[c] + hv[c] * hv[c]) / h[c], f = 1.0 + dt * G * n_man * n_man * sp / std::pow(h[c], 4.0 / 3.0);
				hu[c] /= f; hv[c] /= f;
			} else hu[c] = hv[c] = 0;
		}
		out += dt * cell * o; t += dt; ++n;
	}
	return {n, out};
}
}  // namespace swe
