/* Blackjack thermal twin - reduced-order steady-state model of the Arduino VENTUNO Q on the bench and in the rover bay.
   v0.2.1 - 2026-11-26. AI agents assisted with analysis and publication tooling; conservative board/heatsink coupling and input checks. SI units inside, millimetres for positions (Altium board frame of ABX00181 PCB.PcbDoc).
   Bay-air part: port of BJ-STU-002 rev C (assets/thermal-model.js of the notebook) with a fan-speed fraction added. */
(function (root) {
  'use strict';
  // ---------- geometry (mm), from PCB.PcbDoc: outline 25.4..125.4 x 25.4..185.4
  const X0 = 25.4, Y0 = 25.4, NX = 100, NY = 160;            // 1 mm cells
  const MOD = {x: 74.28, y: 133.84, w: 57.5, d: 57.5};        // MODULE1, BGA 57.5 x 57.5
  const HS = {x0: 25.8, x1: 110.8, y0: 91.14, y1: 176.14};    // heatsink plan, 85 x 85 around spacers H1..H4 (75 x 75 pattern) - ASSUMED outline
  const HNX = 85, HNY = 85;
  // heat sources on the carrier: [id, x, y, w(x), d(y), kind]
  const SRC = [
    ['U24', 100.0, 58.2, 9, 9, 'usb'],     // TUSB7340 USB 3.0 host controller
    ['U34', 67.0, 58.2, 10, 10, 'pcie'],   // PI7C9X2G304EV PCIe switch
    ['U1', 94.9, 33.2, 7, 7, 'phy'],       // QCA8081 Ethernet PHY
    ['U12', 45.3, 47.8, 12, 16, 'wifi'],   // NFA725B Wi-Fi module (bottom side)
    ['U3', 83.4, 39.9, 13, 13, 'mcu'],     // STM32H5F5 (bottom side)
    ['U11', 31.4, 132.6, 4, 5, 'buck'], ['U13', 31.4, 143.9, 4, 5, 'buck'], ['U14', 31.4, 118.4, 4, 5, 'buck'],
    ['L3', 38.8, 132.56, 7.3, 6.6, 'ind'], ['L4', 38.8, 143.86, 7.3, 6.6, 'ind'], ['L5', 38.8, 118.37, 7.3, 6.6, 'ind']
  ];
  // ---------- parameters. A = assumed effective model parameters, C = bench-informed selected effective values (parameter-provenance.json)
  const P = {
    kt_pcb: 0.045,        // C  in-plane sheet conductance of the board, W/K (bench-informed effective spreading conductance)
    h_pcb: 22.0,          // A  both faces of the board to the air, W/m2K (natural convection + radiation)
    h_gap: 9.0,           // A  board face under the heatsink, to the heatsink base, W/m2K
    g_bga: 500.0,         // A  module to board through the BGA field, W/m2K
    kt_hs: 0.80,          // A  heatsink base, aluminium 200 W/mK x 4 mm, W/K
    R_jh: 0.45,           // A  module hot zone to heatsink base (lid + interface), K/W
    R_die: 0.25,          // A  logged thermal zone above the module mean, K/W
    G_hs_nat: 0.210,      // C  heatsink to air with the fan stopped, W/K
    G_hs_max: 1.70,       // A  heatsink to air at full fan speed, W/K (0.59 K/W, typical for an 85 mm blower sink)
    q_usb: 0.75, q_pcie: 0.70, // C  always-on carrier chips, W each
    q_phy: 0.30, q_wifi: 0.35, q_mcu: 0.15, q_misc: 0.45, // A  W; q_misc is spread over the whole board
    buck_c0: 1.20, buck_c1: 0.090, // C  loss of the three module converters: c0 + c1 x module power, W
    ind_share: 0.35,      // A  share of the converter loss released in the inductors
    patch: 40,            // A  side of the module-to-heatsink contact patch, mm
    R_top: 5.0,           // A  top of a chip above the board under it, K per W of its own heat
    R_top_buck: 8.0,     // C  same for the converter chips (small packages)
    R_top_ind: 10.0       // C  same for the converter inductors
  };
  // ---------- BJ-STU-002 rev C bay model, with fan speed fraction s (fan laws: flow ~ s, pressure ~ s^2)
  const rho = 101325 / (287.05 * 303.15), cp = 1007;
  const holes = 37 * Math.PI * 1.75 ** 2, slots = 667.3;
  const ua = 0.052565 / (1 / 5 + 1 / (5 + 4 * .9 * 5.670e-8 * 308.15 ** 3));
  function bay({ambient = 25, watts = 15, grille = 'slots', fanSpeed = 1, sun = false} = {}) {
    const area = grille === 'holes' ? holes : slots, heat = watts + (sun ? 12 : 0);
    // Compare independently calculated passive and forced scenarios. Preserve an
    // available passive path at low command; do not claim mixed-convection physics.
    const eff = 1 / Math.sqrt(1 / (970 + 1257.6) ** 2 + 1 / (holes + area) ** 2) * 1e-6;
    const naturalFlow = d => .61 * eff * Math.sqrt(2 * 9.80665 * .02 * d / 303.15);
    let low = 0, high = 1000;
    for (let i = 0; i < 80; i++) { const d = (low + high) / 2; if ((rho * cp * naturalFlow(d) + (sun ? 0 : ua)) * d < heat) low = d; else high = d; }
    const passiveRise = heat === 0 ? 0 : (low + high) / 2;
    let forcedFlow = 0, forcedRise = Infinity;
    if (fanSpeed > 0) {
      const s = Math.min(1, fanSpeed), res = a => rho / 2 / (.61 * a * 1e-6) ** 2;
      const k = res(area) + res(holes + 970 + 1257.6), qmax = 8.9 / 3600 * s;
      let lo = 0, hi = qmax;
      for (let i = 0; i < 70; i++) { const q = (lo + hi) / 2; if (1.95 * 9.80665 * s * s * (1 - q / qmax) ** 2 > k * q * q) lo = q; else hi = q; }
      forcedFlow = (lo + hi) / 2; forcedRise = heat / (rho * cp * forcedFlow);
    }
    const mode = forcedRise < passiveRise ? 'forced-scenario' : 'passive-scenario';
    const rise = Math.min(passiveRise, forcedRise), flow = mode === 'forced-scenario' ? forcedFlow : naturalFlow(passiveRise);
    return {temperature: ambient + rise, rise, airflow: flow * 3600, heat, mode, passiveRise, forcedRise: Number.isFinite(forcedRise) ? forcedRise : null};
  }

  // ---------- static maps
  const inHS = new Uint8Array(NX * NY), inMOD = new Uint8Array(NX * NY), onBoard = new Uint8Array(NX * NY);
  for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
    const x = X0 + i + .5, y = Y0 + j + .5, k = j * NX + i;
    onBoard[k] = !(x > 119.4 && y > 151.4 - Math.max(0, 125.4 - x)) ? 1 : 0;   // chamfered notch near the DC jack
    inHS[k] = (x > HS.x0 && x < HS.x1 && y > HS.y0 && y < HS.y1) ? 1 : 0;
    inMOD[k] = (Math.abs(x - MOD.x) < MOD.w / 2 && Math.abs(y - MOD.y) < MOD.d / 2) ? 1 : 0;
  }
  // ---------- linear algebra: the board and the heatsink base are linear in their sources, so unit responses are computed once
  function cg(n, apply, rhs, tol, maxit) {          // conjugate gradient for a symmetric positive definite operator
    const x = new Float64Array(n), r = Float64Array.from(rhs), d = Float64Array.from(rhs), q = new Float64Array(n);
    let rr = 0; for (let k = 0; k < n; k++) rr += r[k] * r[k]; const stop = rr * tol * tol + 1e-30;
    for (let it = 0; it < maxit && rr > stop; it++) {
      apply(d, q); let dq = 0; for (let k = 0; k < n; k++) dq += d[k] * q[k]; const al = rr / dq;
      let rn = 0; for (let k = 0; k < n; k++) { x[k] += al * d[k]; r[k] -= al * q[k]; rn += r[k] * r[k]; }
      const be = rn / rr; rr = rn; for (let k = 0; k < n; k++) d[k] = r[k] + be * d[k];
    }
    return x;
  }
  const dA = 1e-6, NB = NX * NY, NH = HNX * HNY;
  function boardOp(p) {                               // A t = q, t = rise over the air
    const gp = p.h_pcb * dA, gg = p.h_gap * dA, gb = p.g_bga * dA, kt = p.kt_pcb;
    const diag = new Float64Array(NB);
    for (let k = 0; k < NB; k++) diag[k] = onBoard[k] ? (inHS[k] ? gp * .5 + gg : gp) + (inMOD[k] ? gb : 0) : 1;
    return (t, out) => {
      for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
        const k = j * NX + i; if (!onBoard[k]) { out[k] = t[k]; continue; }
        let s = diag[k] * t[k];
        if (i > 0 && onBoard[k - 1]) s += kt * (t[k] - t[k - 1]); if (i < NX - 1 && onBoard[k + 1]) s += kt * (t[k] - t[k + 1]);
        if (j > 0 && onBoard[k - NX]) s += kt * (t[k] - t[k - NX]); if (j < NY - 1 && onBoard[k + NX]) s += kt * (t[k] - t[k + NX]);
        out[k] = s;
      }
    };
  }
  function rect(x, y, w, d) { return [Math.max(0, Math.round(x - w / 2 - X0)), Math.min(NX, Math.round(x + w / 2 - X0)), Math.max(0, Math.round(y - d / 2 - Y0)), Math.min(NY, Math.round(y + d / 2 - Y0))]; }
  const KINDS = ['usb', 'pcie', 'phy', 'wifi', 'mcu', 'buck', 'ind', 'misc', 'mod', 'gap'];
  let cache = null, hsCache = {};
  function basis(p) {
    const key = [p.kt_pcb, p.h_pcb, p.h_gap, p.g_bga].join();
    if (cache && cache.key === key) return cache;
    const op = boardOp(p), B = {}, S = {}, C = {}; let nb = 0; for (let k = 0; k < NB; k++) nb += onBoard[k];
    for (const kind of KINDS) {
      const q = new Float64Array(NB);
      if (kind === 'misc') { for (let k = 0; k < NB; k++) if (onBoard[k]) q[k] = 1 / nb; }
      else if (kind === 'mod') { for (let k = 0; k < NB; k++) if (onBoard[k] && inMOD[k]) q[k] = p.g_bga * dA; }
      else if (kind === 'gap') { for (let k = 0; k < NB; k++) if (onBoard[k] && inHS[k]) q[k] = p.h_gap * dA; }
      else { const list = SRC.filter(s => s[5] === kind); for (const [, x, y, w, d] of list) { const [i0, i1, j0, j1] = rect(x, y, w, d), n = (i1 - i0) * (j1 - j0); for (let j = j0; j < j1; j++) for (let i = i0; i < i1; i++) q[j * NX + i] += 1 / n / list.length; } }
      B[kind] = cg(NB, op, q, 1e-7, 800);
      let s = 0; for (let k = 0; k < NB; k++) if (onBoard[k] && inMOD[k]) s += p.g_bga * dA * B[kind][k]; S[kind] = s;
      let c = 0; for (let k = 0; k < NB; k++) if (onBoard[k] && inHS[k]) c += p.h_gap * dA * B[kind][k]; C[kind] = c;
    }
    let Gb = 0; for (let k = 0; k < NB; k++) if (onBoard[k] && inMOD[k]) Gb += p.g_bga * dA;
    let Gg = 0; for (let k = 0; k < NB; k++) if (onBoard[k] && inHS[k]) Gg += p.h_gap * dA;
    cache = {key, B, S, C, Gb, Gg}; hsCache = {}; return cache;
  }
  function patchRect(p) {
    const cx = MOD.x - HS.x0, cy = MOD.y - HS.y0;
    return [Math.round(cx - p.patch / 2), Math.round(cy - p.patch / 2)];
  }
  function hsBasis(p, Ghs) {                          // unit response of the heatsink base to 1 W on the contact patch
    const key = [p.kt_hs, p.patch, Ghs.toFixed(4)].join(); if (hsCache[key]) return hsCache[key];
    const hh = Ghs / NH, kt = p.kt_hs, [pi0, pj0] = patchRect(p), np = p.patch * p.patch;
    const op = (t, out) => { for (let j = 0; j < HNY; j++) for (let i = 0; i < HNX; i++) { const k = j * HNX + i; let s = hh * t[k];
      if (i > 0) s += kt * (t[k] - t[k - 1]); if (i < HNX - 1) s += kt * (t[k] - t[k + 1]); if (j > 0) s += kt * (t[k] - t[k - HNX]); if (j < HNY - 1) s += kt * (t[k] - t[k + HNX]); out[k] = s; } };
    const q = new Float64Array(NH); for (let j = pj0; j < pj0 + p.patch; j++) for (let i = pi0; i < pi0 + p.patch; i++) q[j * HNX + i] = 1 / np;
    const H = cg(NH, op, q, 1e-7, 600); let a = 0, m = 0;
    for (let j = pj0; j < pj0 + p.patch; j++) for (let i = pi0; i < pi0 + p.patch; i++) a += H[j * HNX + i]; a /= np;
    for (let k = 0; k < NH; k++) m += H[k]; m /= NH;
    const keys = Object.keys(hsCache); if (keys.length > 40) hsCache = {};
    return (hsCache[key] = {H, a, m});
  }
  const Tp = new Float32Array(NB), Th = new Float32Array(NH);
  function split(total, p) {            // where the input power goes
    p = p || P;
    const fixed = p.q_usb + p.q_pcie + p.q_phy + p.q_wifi + p.q_mcu + p.q_misc;
    const som = Math.max(0, (total - fixed - p.buck_c0) / (1 + p.buck_c1));
    const buck = Math.min(Math.max(0, total - fixed), p.buck_c0 + p.buck_c1 * som);
    return {fixed, som, buck};
  }
  function solve(inp, par) {
    const p = Object.assign({}, P, par || {});
    const o = Object.assign({watts: 15.18, hsFan: 0.3, ambient: 19, cover: false, grille: 'slots', bayFan: 1, sun: false, extra: 0}, inp || {});
    if (![o.watts,o.ambient,o.hsFan,o.bayFan,o.extra].every(Number.isFinite) || o.watts < 5 || o.watts > 27 || o.extra < 0 || o.hsFan < 0 || o.hsFan > 1 || o.bayFan < 0 || o.bayFan > 1 || !['slots','holes'].includes(o.grille)) throw new RangeError('Thermal twin inputs outside supported domain');
    const sp = split(o.watts, p);
    const b = o.cover ? bay({ambient: o.ambient, watts: o.watts + o.extra, grille: o.grille, fanSpeed: o.bayFan, sun: o.sun}) : null;
    const Ta = b ? b.temperature : o.ambient;
    const f = Math.min(1, Math.max(0, o.hsFan));
    const Ghs = p.G_hs_nat + (p.G_hs_max - p.G_hs_nat) * Math.pow(f, 0.8);
    const {B, S, C, Gb, Gg} = basis(p), hb = hsBasis(p, Ghs);
    const q = {usb: p.q_usb, pcie: p.q_pcie, phy: p.q_phy, wifi: p.q_wifi, mcu: p.q_mcu, misc: p.q_misc, buck: sp.buck * (1 - p.ind_share), ind: sp.buck * p.ind_share};
    let sq = 0; for (const k in q) sq += q[k] * S[k];
    // Solve module and net heatsink balances together. Gap transfer appears with opposite signs.
    let cq = 0; for (const k in q) cq += q[k] * C[k];
    const A = 1 / p.R_jh + Gb - S.mod, Bc = -hb.a / p.R_jh - S.gap * hb.m;
    const Cc = -1 / p.R_jh - C.mod, D = 1 + hb.a / p.R_jh + (Gg - C.gap) * hb.m;
    const determinant = A * D - Bc * Cc;
    const u = ((sp.som + sq) * D - Bc * cq) / determinant;
    const Qhs = (A * cq - Cc * (sp.som + sq)) / determinant, tg = Qhs * hb.m;
    const Qjh = (u - hb.a * Qhs) / p.R_jh;
    for (let k = 0; k < NB; k++) { let t = u * B.mod[k] + tg * B.gap[k]; for (const kk in q) t += q[kk] * B[kk][k]; Tp[k] = Ta + (onBoard[k] ? t : 0); }
    for (let k = 0; k < NH; k++) Th[k] = Ta + Qhs * hb.H[k];
    const at = (x, y) => Tp[Math.min(NY - 1, Math.max(0, Math.floor(y - Y0))) * NX + Math.min(NX - 1, Math.max(0, Math.floor(x - X0)))];
    // tops of the parts, as an infrared camera sees them: local board temperature + R_top x own heat
    const parts = {}; const nk = {}; for (const s of SRC) nk[s[5]] = (nk[s[5]] || 0) + 1;
    for (const [id, x, y, , , kind] of SRC) parts[id] = at(x, y) + (kind === 'ind' ? p.R_top_ind : kind === 'buck' ? p.R_top_buck : p.R_top) * q[kind] / nk[kind];
    let hot = -1e9, hx = 0, hy = 0;
    for (let k = 0; k < NB; k++) if (onBoard[k] && Tp[k] > hot) { hot = Tp[k]; hx = X0 + (k % NX) + .5; hy = Y0 + Math.floor(k / NX) + .5; }
    let hsMean = Ta + Qhs * hb.m, hsMax = -1e9; for (let k = 0; k < NH; k++) if (Th[k] > hsMax) hsMax = Th[k];
    const converters = Math.max(parts.U11, parts.U13, parts.U14, parts.L3, parts.L4, parts.L5);
    let boardToAir = 0;
    for (let k = 0; k < NB; k++) if (onBoard[k]) boardToAir += p.h_pcb * dA * (inHS[k] ? .5 : 1) * (Tp[k] - Ta);
    const balance = {input: o.watts, boardToAir, heatsinkToAir: Qhs, gapToBoard: Qjh - Qhs, residual: boardToAir + Qhs - o.watts};
    return {balance, Tp, Th, air: Ta, bay: b, split: sp, Ghs, module: Ta + u, sensor: Ta + u + p.R_die * sp.som, toHeatsink: Qjh, heatsinkToAir: Qhs, hot, hotAt: [hx, hy], parts, converters,
            u24: parts.U24, u34: parts.U34, hsMean, hsMax, at};
  }
  const api = {solve, bay, split, P, SRC, MOD, HS, X0, Y0, NX, NY, HNX, HNY, onBoard, inHS, reset() { cache = null; hsCache = {}; }, version: '0.2.1'};
  if (typeof module === 'object' && module.exports) module.exports = api; else root.BlackjackTwin = api;
})(globalThis);
