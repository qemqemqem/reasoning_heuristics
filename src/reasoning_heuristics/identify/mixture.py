"""The mixture fit: P(y | x) = sum_h pi_h P(y | h, x) + pi_0 q(y | x), per (model, condition, eval, domain).

**Estimator.** Maximum likelihood by EM over the weights pi (one per tie group, plus pi_0 for q),
the slip rate eps (capped at `EPS_MAX`, so slips cannot absorb everything; A/H §5.3) and, under the
near-miss model, the slip shape rho (a grid M-step). Members unavailable on an item (no
prediction on its channel) drop out there and the other weights are renormalised (a Luce choice
model: pi_h(x) = pi_h 1[h available on x] / sum over the available members); the M-step is
Hunter's (2004) MM update, which reduces to the usual EM update when every member is available.
Many bootstrap replicates are fitted at once as a batch.

**Intervals respect clustering.** Items that share a base or a counterfactual set are not
independent, so the 95% intervals are percentile intervals of a cluster bootstrap: clusters
(`units.clusters`) are resampled with replacement, the whole model (pi, eps, rho) is refitted on
each replicate (warm-started at the point estimate).

**Noise-model options** (`noise.py`, docs/NOISE_MODEL.md): when the tensors carry a non-default
`NoiseModel`, `em` and `fit` hand over to `_GeneralStepper`, the same EM with a per-member slip
rate, a free kernel over the tensors' cells, and the strata q's probabilities and special-token
mass as further M-steps (all closed form). The default model never reaches it, so its results are
unchanged.

**Per-item strategies** (docs/PER_ITEM_LIKELIHOOD.md): when the tensors carry `per_item`
(`UnitModel(per_item=True)`), an item's repeated samples share a strategy distribution
theta ~ Dirichlet(alpha pi(x)) instead of being independent draws; `_PerItemStepper` sums the
Polya urn exactly over the set partitions of each item's samples and estimates log alpha by one
more M-step. One sample per item is the current likelihood; alpha -> infinity is independent draws.

**Feature-dependent weights** (family I, strategy selection): `fit_softmax` fits
pi_h(x) = softmax_h(beta_h . phi(x)) over the available members and q (q is the reference, beta_0 = 0),
with a small ridge on beta, by L-BFGS on the marginal likelihood; the constant model is the special
case phi = 1. Its bootstrap refits each replicate in turn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.optimize import minimize

from reasoning_heuristics.identify.likelihood import Tensors
from reasoning_heuristics.identify.noise import NoiseModel, NoiseParams
from reasoning_heuristics.identify.spaces import AD_CELLS, DMAX, trunc_geom

EPS_MAX = 0.5
RHO_GRID = np.round(np.linspace(0.02, 0.9, 45), 4)
TINY = 1e-300
# the per-item likelihood's concentration alpha is estimated on a log scale between these bounds
# (alpha 0.001 to 10,000: two samples share a strategy draw with probability 1 / (1 + alpha), 0.999 to 0.0001)
LOG_ALPHA_MIN, LOG_ALPHA_MAX = math.log(1e-3), math.log(1e4)
MAX_SAMPLES = 6  # samples per item the per-item likelihood sums over (Bell(6) = 203 set partitions)
# a per-item point estimate starts log alpha at each of these and keeps the best likelihood: the likelihood can have
# more than one local optimum (C E5, Qwen3-14B direct, both samples: EM started at log alpha = -6, ..., 9 stops at
# alpha's lower bound from 11 of the 16 starts, 0.8 log-likelihood units below the optimum at log alpha = -4.5 that the
# starts 3 and 6 to 9 reach)
ALPHA_STARTS = (-4.0, 0.0, 4.0, 8.0)


@dataclass
class EMResult:
    pi: np.ndarray  # (B, G + 1); last column is q
    eps: np.ndarray  # (B,)
    rho: np.ndarray  # (B,)
    loglik: np.ndarray  # (B,)
    iters: int
    converged: np.ndarray  # (B,)
    state: dict[str, np.ndarray] | None = None  # non-default noise models: every parameter, batched


def _mixture_terms(T: Tensors, pi: np.ndarray, eps: np.ndarray, rho: np.ndarray, rho_free: bool):
    """Per-replicate likelihood pieces: L (B,N,G), S (slip part), num (B,N,G), numq (B,N), tot, Savail."""
    G = T.A.shape[1]
    if rho_free:
        S = T.B0[None]
    else:
        g = trunc_geom(rho)  # (B, D+1)
        S = T.B0[None] + np.einsum("ngd,bd->bng", T.C, g)
    L = (1 - eps)[:, None, None] * T.A[None] + eps[:, None, None] * S
    w = pi[:, None, :G] * T.avail[None]
    num = w * L
    numq = pi[:, None, G] * T.Q[None]
    tot = num.sum(-1) + numq
    savail = np.maximum(w.sum(-1) + pi[:, None, G], TINY)
    return L, S, num, numq, tot, savail


class _Stepper:
    """One EM (MM) update of (pi, eps, rho) for a batch of replicates; returns the log-likelihood at its input."""

    def __init__(self, T: Tensors, W: np.ndarray, fix_eps: float | None, fix_rho: float | None, eps_max: float):
        self.T, self.W = T, W
        self.fix_eps, self.fix_rho, self.eps_max = fix_eps, fix_rho, eps_max
        self.rho_free = T.rho_free
        self.slip_cols = T.slips.astype(float)
        self.avail = T.avail.astype(float)
        self.log_g_grid = np.log(np.maximum(trunc_geom(RHO_GRID), TINY))  # (grid, D+1)
        self.G = T.A.shape[1]

    def loglik(self, pi: np.ndarray, eps: np.ndarray, rho: np.ndarray) -> np.ndarray:
        _, _, _, _, tot, savail = _mixture_terms(self.T, pi, eps, rho, self.rho_free)
        return (self.W * (np.log(np.maximum(tot, TINY)) - np.log(savail) + self.T.log_scale[None])).sum(1)

    def __call__(self, pi: np.ndarray, eps: np.ndarray, rho: np.ndarray):
        T, W, G = self.T, self.W, self.G
        L, S, num, numq, tot, savail = _mixture_terms(T, pi, eps, rho, self.rho_free)
        tot_safe = np.maximum(tot, TINY)
        ll = (W * (np.log(tot_safe) - np.log(savail) + T.log_scale[None])).sum(1)
        R = num / tot_safe[..., None]
        Rq = numq / tot_safe
        # weights: Luce MM step
        numer = np.einsum("bn,bng->bg", W, R)
        numer_q = (W * Rq).sum(1)
        Wd = W / savail
        denom = Wd @ self.avail
        denom_q = Wd.sum(1)
        new = np.empty_like(pi)
        with np.errstate(invalid="ignore", divide="ignore"):
            new[:, :G] = np.where(denom > 0, numer / np.maximum(denom, TINY), pi[:, :G])
            new[:, G] = numer_q / np.maximum(denom_q, TINY)
        new = np.maximum(new, 0.0)
        new /= new.sum(1, keepdims=True)
        eps_new, rho_new = eps, rho
        if self.fix_eps is None:  # slip rate
            with np.errstate(invalid="ignore", divide="ignore"):
                share = np.where(L > 0, eps[:, None, None] * S / np.maximum(L, TINY), 0.0)
            Rs = R * self.slip_cols[None, None, :]
            top = np.einsum("bn,bng->b", W, Rs * share)
            bot = np.einsum("bn,bng->b", W, Rs)
            eps_new = np.where(bot > 0, np.minimum(top / np.maximum(bot, TINY), self.eps_max), eps)
        if self.fix_rho is None and not self.rho_free:  # slip shape: expected slips by distance, grid M-step
            g = trunc_geom(rho)
            with np.errstate(invalid="ignore", divide="ignore"):
                inv_L = np.where(L > 0, 1.0 / np.maximum(L, TINY), 0.0)
            Ed = np.einsum("bn,bng,ngd->bd", W, R * inv_L * self.slip_cols[None, None, :], T.C) * g * eps[:, None]
            has = Ed.sum(1) > 0
            if has.any():
                rho_new = np.where(has, RHO_GRID[np.argmax(Ed @ self.log_g_grid.T, 1)], rho)
        return new, eps_new, rho_new, ll


def em(T: Tensors, W: np.ndarray | None = None, pi0: np.ndarray | None = None, eps0: Any = 0.1, rho0: Any = 0.3,
       fix_eps: float | None = None, fix_rho: float | None = None, eps_max: float = EPS_MAX,
       max_iter: int = 3000, tol: float = 1e-8, accelerate: bool = True, fix_alpha: float | None = None) -> EMResult:
    """EM for (pi, eps, rho), batched over the rows of W (bootstrap weights; default one all-ones row).

    With `accelerate`, SQUAREM (Varadhan & Roland 2008): two EM steps give a direction, the step is
    extrapolated, projected back onto the simplex, stabilised with one more EM step, and kept only
    when it does not lower the likelihood (otherwise the plain second EM step is kept). tol is the
    largest log-likelihood gain per unit weight at which a replicate counts as converged; max_iter
    counts EM steps. Non-default noise models and the per-item likelihood (`T.per_item`, with
    `fix_alpha`) go to `em_general`."""
    N, G = T.A.shape
    if fix_eps is None and not T.slip_identified:
        fix_eps = 0.0
    if fix_alpha is not None and not T.per_item:
        raise ValueError("fix_alpha applies to the per-item likelihood only (UnitModel(per_item=True))")
    if not T.noise.is_default or T.per_item:
        if fix_rho is not None:
            raise ValueError("fix_rho applies to the default (geometric) noise model with independent draws only")
        return em_general(T, W, pi0, eps0=eps0, fix_eps=fix_eps, max_iter=max_iter, tol=tol, accelerate=accelerate,
                          fix_alpha=fix_alpha)
    W = np.ones((1, N)) if W is None else np.asarray(W, dtype=float)
    B = W.shape[0]
    if pi0 is None:
        pi = np.full((B, G + 1), 1.0 / (G + 1))
    else:
        pi = np.array(np.broadcast_to(pi0, (B, G + 1)), dtype=float)
    eps = np.full(B, float(fix_eps)) if fix_eps is not None else np.array(np.broadcast_to(np.asarray(eps0, dtype=float), (B,)))
    rho = np.array(np.broadcast_to(np.asarray(fix_rho if fix_rho is not None else rho0, dtype=float), (B,)))
    step = _Stepper(T, W, fix_eps, fix_rho, eps_max)
    wsum = W.sum(1)
    prev = np.full(B, -np.inf)
    converged = np.zeros(B, dtype=bool)
    steps = 0
    while steps < max_iter:
        p1, e1, r1, ll0 = step(pi, eps, rho)
        steps += 1
        converged = np.abs(ll0 - prev) / wsum < tol
        prev = ll0
        if converged.all():
            break
        if not accelerate:
            pi, eps, rho = p1, e1, r1
            continue
        p2, e2, r2, ll1 = step(p1, e1, r1)
        rp, vp = p1 - pi, p2 - 2 * p1 + pi
        re, ve = e1 - eps, e2 - 2 * e1 + eps
        nr = np.sqrt((rp ** 2).sum(1) + re ** 2)
        nv = np.sqrt((vp ** 2).sum(1) + ve ** 2)
        with np.errstate(invalid="ignore", divide="ignore"):
            alpha = np.where(nv > 0, -nr / np.maximum(nv, TINY), -1.0)
        alpha = np.clip(alpha, -64.0, -1.0)
        # project back onto the simplex with a floor: an exact zero could leave an item with no
        # available weight at all (and EM can never revive a zero)
        pe = np.maximum(pi - 2 * alpha[:, None] * rp + alpha[:, None] ** 2 * vp, 1e-12)
        pe /= pe.sum(1, keepdims=True)
        ee = np.clip(eps - 2 * alpha * re + alpha ** 2 * ve, 0.0, eps_max) if fix_eps is None else eps
        p3, e3, r3, ll_ext = step(pe, ee, r2)
        steps += 2
        ok = ll_ext >= ll1
        pi = np.where(ok[:, None], p3, p2)
        eps = np.where(ok, e3, e2)
        rho = np.where(ok, r3, r2)
    ll = step.loglik(pi, eps, rho)
    return EMResult(pi, eps, rho, ll, steps, converged)


def cluster_bootstrap(cluster: np.ndarray, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """(n_boot, N) row weights: each replicate resamples the clusters with replacement."""
    ids, inv = np.unique(cluster, return_inverse=True)
    k = len(ids)
    draws = rng.integers(k, size=(n_boot, k))
    counts = np.stack([np.bincount(d, minlength=k) for d in draws])  # (B, k)
    return counts[:, inv].astype(float)


@dataclass
class FitResult:
    labels: list[str]  # column groups, then the unexplained mass
    pi: np.ndarray  # (G + 1,)
    lo: np.ndarray
    hi: np.ndarray
    eps: float
    eps_ci: tuple[float, float]
    rho: float
    rho_ci: tuple[float, float]
    loglik: float
    n_rows: int
    n_clusters: int
    boot: np.ndarray | None = field(default=None, repr=False)  # (B, G + 1)
    iters: int = 0
    converged: bool = True
    extra: dict[str, Any] = field(default_factory=dict)
    jack: np.ndarray | None = field(default=None, repr=False)  # (clusters, G + 1) leave-one-cluster-out fits

    def weight(self, label: str) -> float:
        return float(self.pi[self.labels.index(label)])

    def to_json(self) -> dict[str, Any]:
        return {"weights": {l: {"pi": round(float(p), 4), "lo": round(float(a), 4), "hi": round(float(b), 4)}
                            for l, p, a, b in zip(self.labels, self.pi, self.lo, self.hi)},
                "eps": round(self.eps, 4), "eps_ci": [round(x, 4) for x in self.eps_ci],
                "rho": round(self.rho, 4), "rho_ci": [round(x, 4) for x in self.rho_ci],
                "loglik": round(self.loglik, 3), "n_rows": self.n_rows, "n_clusters": self.n_clusters,
                "iters": self.iters, "converged": self.converged, **self.extra}


UNEXPLAINED = "unexplained (q)"


def fit(T: Tensors, n_boot: int = 200, rng: np.random.Generator | None = None, chunk: int = 50,
        fix_eps: float | None = None, fix_rho: float | None = None, max_iter: int = 3000, tol: float = 1e-8,
        q_label: str = UNEXPLAINED, jackknife: bool = False, fix_alpha: float | None = None) -> FitResult:
    """Point estimate plus cluster-bootstrap percentile intervals. With `jackknife`, also the
    leave-one-cluster-out fits that BCa intervals need (`bca_interval`). Tensors with `per_item` fit the
    per-item strategy likelihood, alpha in `extra['per_item']` (`fix_alpha` holds it)."""
    rng = rng or np.random.default_rng(0)
    if fix_eps is None and not T.slip_identified:
        fix_eps = 0.0
    if fix_alpha is not None and not T.per_item:
        raise ValueError("fix_alpha applies to the per-item likelihood only (UnitModel(per_item=True))")
    if not T.noise.is_default or T.per_item:
        if fix_rho is not None:
            raise ValueError("fix_rho applies to the default (geometric) noise model with independent draws only")
        return _fit_general(T, n_boot, rng, chunk, fix_eps, max_iter, tol, q_label, jackknife, fix_alpha)
    point = em(T, fix_eps=fix_eps, fix_rho=fix_rho, max_iter=max_iter, tol=tol)
    pi_hat, eps_hat, rho_hat = point.pi[0], float(point.eps[0]), float(point.rho[0])
    labels = list(T.labels) + [q_label]
    if n_boot <= 0:
        z = np.full(len(labels), np.nan)
        return FitResult(labels, pi_hat, z, z, eps_hat, (np.nan, np.nan), rho_hat, (np.nan, np.nan),
                         float(point.loglik[0]), T.n, len(np.unique(T.cluster)), None, point.iters, bool(point.converged[0]))
    Wall = cluster_bootstrap(T.cluster, n_boot, rng)
    # Each replicate starts halfway between the point estimate and a random Dirichlet(1) draw: in
    # identified directions EM converges to the replicate's own MLE either way, while along a flat
    # ridge (members the data cannot separate) the split stays wherever it starts, so the interval
    # shows the ridge instead of the point estimate's arbitrary split.
    starts = 0.5 * pi_hat[None, :] + 0.5 * rng.dirichlet(np.ones(len(pi_hat)), size=n_boot)
    pis, epss, rhos = [], [], []
    for start in range(0, n_boot, chunk):
        Wb = Wall[start:start + chunk]
        r = em(T, Wb, pi0=starts[start:start + chunk], eps0=eps_hat, rho0=rho_hat, fix_eps=fix_eps, fix_rho=fix_rho,
               max_iter=min(max_iter, 1500), tol=tol)
        pis.append(r.pi)
        epss.append(r.eps)
        rhos.append(r.rho)
    boot = np.concatenate(pis)
    eb, rb = np.concatenate(epss), np.concatenate(rhos)
    lo, hi = np.percentile(boot, 2.5, 0), np.percentile(boot, 97.5, 0)
    jack = None
    if jackknife:
        ids, inv = np.unique(T.cluster, return_inverse=True)
        Wj = np.ones((len(ids), T.n))
        Wj[inv, np.arange(T.n)] = 0.0  # replicate k drops cluster k
        js = []
        for start in range(0, len(ids), chunk):
            r = em(T, Wj[start:start + chunk], pi0=pi_hat, eps0=eps_hat, rho0=rho_hat, fix_eps=fix_eps, fix_rho=fix_rho,
                   max_iter=min(max_iter, 1500), tol=tol)
            js.append(r.pi)
        jack = np.concatenate(js)
    return FitResult(labels, pi_hat, lo, hi, eps_hat, (float(np.percentile(eb, 2.5)), float(np.percentile(eb, 97.5))),
                     rho_hat, (float(np.percentile(rb, 2.5)), float(np.percentile(rb, 97.5))), float(point.loglik[0]),
                     T.n, len(np.unique(T.cluster)), boot, point.iters, bool(point.converged[0]),
                     {"data_ties": data_ties(T), "slip_identified": T.slip_identified}, jack)


def bca_interval(boot: np.ndarray, est: np.ndarray, jack: np.ndarray, alpha: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Bias-corrected and accelerated bootstrap interval (Efron 1987), per column: the bias correction
    z0 from the share of bootstrap values below the estimate, the acceleration from the
    leave-one-cluster-out jackknife. Works on any linear combination of weights (pass transformed
    boot / est / jack). Columns with no bootstrap spread get the degenerate interval [est, est]."""
    from scipy.stats import norm

    boot, est, jack = np.asarray(boot), np.asarray(est), np.asarray(jack)
    B = boot.shape[0]
    frac = ((boot < est[None, :]).sum(0) + 0.5 * (boot == est[None, :]).sum(0)) / B
    z0 = norm.ppf(np.clip(frac, 0.5 / B, 1 - 0.5 / B))
    d = jack.mean(0)[None, :] - jack
    den = 6.0 * np.power((d ** 2).sum(0), 1.5)
    a = np.where(den > 0, (d ** 3).sum(0) / np.where(den > 0, den, 1.0), 0.0)
    lo, hi = np.empty(boot.shape[1]), np.empty(boot.shape[1])
    for j in range(boot.shape[1]):
        qs = []
        for z in (norm.ppf(alpha / 2), norm.ppf(1 - alpha / 2)):
            adj = norm.cdf(z0[j] + (z0[j] + z) / (1 - a[j] * (z0[j] + z)))
            qs.append(float(np.quantile(boot[:, j], np.clip(adj, 0.0, 1.0))))
        lo[j], hi[j] = qs
    return lo, hi


def data_ties(T: Tensors) -> list[list[str]]:
    """Groups of columns with identical likelihood on every observed row: these data cannot split
    their weight, so only their sum is estimated (their split is wherever EM started)."""
    N, G = T.A.shape
    sig: dict[bytes, list[str]] = {}
    for g in range(G):
        key = np.concatenate([T.A[:, g], T.B0[:, g], T.C[:, g].ravel(), T.avail[:, g].astype(float)]).round(12).tobytes()
        sig.setdefault(key, []).append(T.labels[g])
    return [v for v in sig.values() if len(v) > 1]


# =============================================================================================
# Non-default noise models (noise.py)
# =============================================================================================


def default_kernel(cells: str, rho: float = 0.3, reach: int = DMAX) -> np.ndarray:
    """The geometric kernel g(rho) over a noise model's cells (adds-drops: g_d split evenly over the
    d + 1 cells with adds + drops = d), cut at `reach` and renormalised."""
    g = trunc_geom(rho)
    if cells != "distance":
        g = np.array([0.0] + [g[a + r] / (a + r + 1) for a, r in AD_CELLS[1:]])
    dist = np.arange(DMAX + 1) if cells == "distance" else np.array([a + r for a, r in AD_CELLS])
    g = np.where(dist <= reach, g, 0.0)
    return g / g.sum()


class _GeneralStepper:
    """One EM (MM) update of every parameter of a non-default noise model, batched over replicates.

    State (each batched over B): pi (B, G + 1); eps (B, G) per member or (B, 1) shared; g (B, K) the
    kernel over the tensors' cells (geometric: a grid M-step on rho as in the default; free and swap:
    expected slips per cell, normalised); P (B, S) the strata q's probabilities and tau (B,) its
    special-token mass (closed-form M-steps: q's responsibility per stratum, normalised within each
    group, and q's responsibility on special tokens over its responsibility on rows whose space has
    them)."""

    def __init__(self, T: Tensors, W: np.ndarray, fix_eps: float | None):
        self.T, self.W = T, W
        self.noise: NoiseModel = T.noise
        self.fix_eps = fix_eps
        self.eps_max = self.noise.eps_max
        self.G = T.A.shape[1]
        self.slip_cols = T.slips.astype(float)
        self.avail = T.avail.astype(float)
        self.log_g_grid = np.log(np.maximum(trunc_geom(RHO_GRID), TINY))
        self.qs = T.qs
        if self.qs is not None:
            q = self.qs
            self.structured = q.row >= 0
            self.row_idx = np.where(self.structured, q.row, 0)
            S = len(q.p0)
            self.onehot = np.zeros((T.n, S))
            self.onehot[np.arange(T.n)[self.structured], q.row[self.structured]] = 1.0
            ng = int(q.group.max()) + 1 if S else 0
            self.group_mat = np.zeros((S, ng))
            self.group_mat[np.arange(S), q.group] = 1.0

    def init(self, B: int, pi0: np.ndarray | None, eps0: Any) -> dict[str, np.ndarray]:
        G = self.G
        pi = np.full((B, G + 1), 1.0 / (G + 1)) if pi0 is None else np.array(np.broadcast_to(pi0, (B, G + 1)), dtype=float)
        Ge = G if self.noise.eps == "member" else 1
        eps = np.full((B, Ge), float(self.fix_eps if self.fix_eps is not None else np.mean(eps0)))
        g = np.tile(default_kernel(self.noise.cells, reach=self.T.reach), (B, 1))
        st = {"pi": pi, "eps": eps, "g": g, "rho": np.full(B, 0.3)}
        if self.qs is not None:
            st["P"] = np.tile(self.qs.p0, (B, 1))
            st["tau"] = np.full(B, self.qs.tau0)
        return st

    def q_rows(self, st: dict[str, np.ndarray]) -> np.ndarray:
        """(B, N) q at the state, on the tensors' row scale."""
        T = self.T
        if self.qs is None:
            return np.broadcast_to(T.Q[None], (st["pi"].shape[0], T.n))
        q = self.qs
        tau = st["tau"][:, None]
        with np.errstate(divide="ignore"):
            logP = np.log(np.maximum(st["P"], 0.0))
            log_tau, log_1mtau = np.log(tau), np.log1p(-tau)
        lq = np.broadcast_to(q.log_q_fixed[None], (len(tau), T.n)).copy()
        s_rows = self.structured
        lq[:, s_rows] = logP[:, self.row_idx[s_rows]] - q.logsize[None, s_rows] + np.where(
            q.has_special[None, s_rows], log_1mtau, 0.0)
        sp = q.special
        lq[:, sp] = log_tau - q.log_nspecial[None, sp]
        return np.exp(lq - T.log_scale[None])

    def terms(self, st):
        T, G = self.T, self.G
        S = T.B0[None] + np.einsum("ngk,bk->bng", T.C, st["g"])
        e = st["eps"][:, None, :]
        L = (1 - e) * T.A[None] + e * S
        w = st["pi"][:, None, :G] * T.avail[None]
        num = w * L
        Q = self.q_rows(st)
        numq = st["pi"][:, None, G] * Q
        tot = num.sum(-1) + numq
        savail = np.maximum(w.sum(-1) + st["pi"][:, None, G], TINY)
        return S, L, num, numq, tot, savail

    def loglik(self, st) -> np.ndarray:
        *_, tot, savail = self.terms(st)
        return (self.W * (np.log(np.maximum(tot, TINY)) - np.log(savail) + self.T.log_scale[None])).sum(1)

    def __call__(self, st):
        T, W, G = self.T, self.W, self.G
        S, L, num, numq, tot, savail = self.terms(st)
        tot_safe = np.maximum(tot, TINY)
        ll = (W * (np.log(tot_safe) - np.log(savail) + T.log_scale[None])).sum(1)
        R = num / tot_safe[..., None]
        Rq = numq / tot_safe
        numer = np.einsum("bn,bng->bg", W, R)
        numer_q = (W * Rq).sum(1)
        Wd = W / savail
        denom = Wd @ self.avail
        denom_q = Wd.sum(1)
        return self._m_step(st, S, L, R, Rq, numer, numer_q, denom, denom_q), ll

    def _m_step(self, st, S, L, R, Rq, numer, numer_q, denom, denom_q) -> dict[str, np.ndarray]:
        """Every parameter's update from the E-step's pieces: the weights' Luce MM step from the expected counts
        (numer: per column; denom: the MM denominators), then the slip rate, the kernel and the strata q from the
        rows' responsibilities R (B, N, G) and Rq (B, N)."""
        T, W, G = self.T, self.W, self.G
        pi = st["pi"]
        new_pi = np.empty_like(pi)
        with np.errstate(invalid="ignore", divide="ignore"):
            new_pi[:, :G] = np.where(denom > 0, numer / np.maximum(denom, TINY), pi[:, :G])
            new_pi[:, G] = numer_q / np.maximum(denom_q, TINY)
        new_pi = np.maximum(new_pi, 0.0)
        new_pi /= new_pi.sum(1, keepdims=True)
        new = dict(st)
        new["pi"] = new_pi
        e = st["eps"][:, None, :]
        Rs = R * self.slip_cols[None, None, :]
        if self.fix_eps is None:
            with np.errstate(invalid="ignore", divide="ignore"):
                share = np.where(L > 0, e * S / np.maximum(L, TINY), 0.0)
            top = np.einsum("bn,bng->bg", W, Rs * share)
            bot = np.einsum("bn,bng->bg", W, Rs)
            if self.noise.eps == "shared":
                top, bot = top.sum(1, keepdims=True), bot.sum(1, keepdims=True)
            new["eps"] = np.where(bot > 1e-12, np.minimum(top / np.maximum(bot, TINY), self.eps_max), st["eps"])
        # kernel: expected slips per cell
        with np.errstate(invalid="ignore", divide="ignore"):
            inv_L = np.where(L > 0, 1.0 / np.maximum(L, TINY), 0.0)
        Ed = np.einsum("bn,bng,ngk->bk", W, Rs * inv_L * e, T.C) * st["g"]
        has = Ed.sum(1) > 0
        if has.any():
            if self.noise.kernel == "geometric":
                rho = np.where(has, RHO_GRID[np.argmax(Ed @ self.log_g_grid.T, 1)], st["rho"])
                new["rho"] = rho
                new["g"] = np.where(has[:, None], trunc_geom(rho), st["g"])
            else:
                new["g"] = np.where(has[:, None], Ed / np.maximum(Ed.sum(1, keepdims=True), TINY), st["g"])
        # the strata q
        if self.qs is not None:
            WRq = W * Rq
            c = WRq @ self.onehot  # (B, S)
            gs = c @ self.group_mat  # (B, groups)
            per = gs @ self.group_mat.T  # (B, S): each stratum's group total
            new["P"] = np.where(per > 0, c / np.maximum(per, TINY), st["P"])
            if self.qs.tau_free:
                sp = (WRq * self.qs.special[None]).sum(1)
                den = (WRq * self.qs.has_special[None]).sum(1)
                new["tau"] = np.where(den > 0, sp / np.maximum(den, TINY), st["tau"])
        return new


# =============================================================================================
# The per-item strategy likelihood (docs/PER_ITEM_LIKELIHOOD.md)
# =============================================================================================


def set_partitions(n: int) -> list[list[tuple[int, ...]]]:
    """Every partition of the samples 0..n-1 into blocks (Bell(n) of them), each block in increasing order."""
    out: list[list[tuple[int, ...]]] = []

    def grow(k: int, blocks: list[list[int]]) -> None:
        if k == n:
            out.append([tuple(b) for b in blocks])
            return
        for b in blocks:
            b.append(k)
            grow(k + 1, blocks)
            b.pop()
        blocks.append([k])
        grow(k + 1, blocks)
        blocks.pop()

    grow(0, [])
    return out


@dataclass
class _SampleGroup:
    """The items with `n` usable samples: their rows (items, n), and the set partitions of n with each one's
    number of blocks and sum of log (|block| - 1)!."""

    n: int
    rows: np.ndarray
    partitions: list[list[tuple[int, ...]]]
    n_blocks: np.ndarray
    log_fact: np.ndarray


def sample_groups(item: np.ndarray) -> list[_SampleGroup]:
    """Rows grouped by item, the items grouped by how many rows (samples) they have; rows keep their order."""
    _, inv, counts = np.unique(item, return_inverse=True, return_counts=True)
    order = np.argsort(inv, kind="stable")
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    out = []
    for n in np.unique(counts):
        n = int(n)
        if n > MAX_SAMPLES:
            raise ValueError(f"the per-item likelihood sums over set partitions of each item's samples: {n} samples on "
                             f"one item is more than MAX_SAMPLES = {MAX_SAMPLES}")
        sel = np.where(counts == n)[0]
        rows = order[starts[sel][:, None] + np.arange(n)[None, :]]
        parts = set_partitions(n)
        out.append(_SampleGroup(n, rows, parts, np.array([len(p) for p in parts], dtype=float),
                                np.array([sum(math.lgamma(len(b)) for b in p) for p in parts])))
    return out


class _PerItemStepper(_GeneralStepper):
    """EM for the per-item strategy likelihood: on item x a strategy distribution theta_x ~ Dirichlet(alpha pi(x))
    over the available members and q (pi(x): pi renormalised over them, as in the Luce model), and each of the
    item's samples picks a strategy from theta_x and answers through the slip model, slips independent per sample.
    q is a strategy like the members: samples whose strategy is q are independent draws from q.

    Integrating theta out, the samples' strategies follow a Polya urn, P(z_k = h | z_<k) = (alpha pi_h + n_h) /
    (alpha + k - 1), which is a Chinese restaurant process: a partition of the samples into "tables" with
    probability alpha^|P| prod (|b| - 1)! / alpha^(N) (alpha^(N) the rising factorial), each table drawing its
    strategy from pi(x) independently. So, summed over the set partitions of the item's N samples,

        P(y_1..y_N | x) = sum_P alpha^|P| prod_b (|b| - 1)! / alpha^(N) * prod_b sum_h pi_h(x) prod_{k in b} P(y_k | h, x).

    N = 1 is the current likelihood; alpha -> infinity is independent draws, alpha -> 0 one strategy per item.

    The E-step gives the posterior over partitions and each table's strategy; the M-step is the general one with
    the rows' responsibilities (a sample's strategy given the item's data) for the slip rate, kernel and strata q
    (each sample slips, or draws from q, on its own), the expected number of tables per strategy for the weights'
    Luce MM step, and a one-dimensional concave M-step for log alpha (bisection) from the expected number of tables.
    `fix_alpha` holds alpha; with no item of two or more samples alpha is not identified and is not moved."""

    def __init__(self, T: Tensors, W: np.ndarray, fix_eps: float | None, fix_alpha: float | None = None):
        super().__init__(T, W, fix_eps)
        self.groups = sample_groups(T.item)
        self.fix_alpha = fix_alpha
        self.identified = any(g.n > 1 for g in self.groups)
        self.alpha_free = fix_alpha is None and self.identified
        self.avail_f = T.avail.astype(float)

    def init(self, B: int, pi0: np.ndarray | None, eps0: Any) -> dict[str, np.ndarray]:
        st = super().init(B, pi0, eps0)
        st["log_alpha"] = np.full(B, 0.0 if self.fix_alpha is None else math.log(self.fix_alpha))
        return st

    def _estep(self, st):
        """(S, L, R (B, N, G + 1) the rows' responsibilities, numer (B, G + 1) the expected tables per strategy,
        denom (B, G) and denom_q the Luce MM denominators, ll (B,), and per sample-count group the weighted expected
        tables and item weights for the alpha step)."""
        T, W, G = self.T, self.W, self.G
        S, L, *_ = self.terms(st)
        Q = self.q_rows(st)
        B = L.shape[0]
        pi = st["pi"]
        w = pi[:, None, :G] * T.avail[None]
        savail = np.maximum(w.sum(-1) + pi[:, None, G], TINY)  # (B, N)
        wx = np.concatenate([w, np.broadcast_to(pi[:, None, G:], (B, T.n, 1))], -1) / savail[..., None]
        comp = np.concatenate([L, Q[..., None]], -1)  # (B, N, G + 1): every component's likelihood of every row
        u = st["log_alpha"]
        R = np.zeros((B, T.n, G + 1))
        numer = np.zeros((B, G + 1))
        denom, denom_q = np.zeros((B, G)), np.zeros(B)
        ll = np.zeros(B)
        tables: list[tuple[int, np.ndarray, np.ndarray]] = []
        for grp in self.groups:
            idx, n = grp.rows, grp.n
            first = idx[:, 0]
            Wi = W[:, first]  # (B, I): an item's rows share its (cluster's) weight
            wi = wx[:, first, :]
            Ck = [comp[:, idx[:, k], :] for k in range(n)]
            log_rf = u + sum(np.logaddexp(u, math.log(j)) for j in range(1, n))  # log alpha^(n)
            terms, blocks = [], []
            for p, part in enumerate(grp.partitions):
                term = np.exp(grp.n_blocks[p] * u + grp.log_fact[p] - log_rf)[:, None]
                info = []
                for b in part:
                    prod = Ck[b[0]]
                    for k in b[1:]:
                        prod = prod * Ck[k]
                    wp = wi * prod  # (B, I, G + 1)
                    M = np.maximum(wp.sum(-1), TINY)
                    term = term * M
                    info.append((b, wp, M))
                terms.append(term)
                blocks.append(info)
            Px = np.maximum(sum(terms), TINY)
            ll += (Wi * (np.log(Px) + T.log_scale[idx].sum(1)[None])).sum(1)
            ET = np.zeros_like(Px)
            ETh = np.zeros_like(wi)
            for p, (term, info) in enumerate(zip(terms, blocks)):
                post = term / Px
                ET += post * grp.n_blocks[p]
                for b, wp, M in info:
                    r = post[..., None] * wp / M[..., None]
                    ETh += r
                    for k in b:
                        R[:, idx[:, k], :] += r
            numer += np.einsum("bi,big->bg", Wi, ETh)
            dw = Wi * ET / savail[:, first]
            denom += dw @ self.avail_f[first]
            denom_q += dw.sum(1)
            if n > 1:
                tables.append((n, (Wi * ET).sum(1), Wi.sum(1)))
        return S, L, R, numer, denom, denom_q, ll, tables

    def loglik(self, st) -> np.ndarray:
        return self._estep(st)[6]

    def __call__(self, st):
        S, L, R, numer, denom, denom_q, ll, tables = self._estep(st)
        G = self.G
        new = self._m_step(st, S, L, R[..., :G], R[..., G], numer[:, :G], numer[:, G], denom, denom_q)
        if self.alpha_free:
            new["log_alpha"] = self._alpha_step(tables, st["log_alpha"])
        return new, ll

    @staticmethod
    def _alpha_step(tables: list[tuple[int, np.ndarray, np.ndarray]], u0: np.ndarray) -> np.ndarray:
        """argmax over u = log alpha in [LOG_ALPHA_MIN, LOG_ALPHA_MAX] of sum_x w_x (E[tables_x] u - log alpha^(N_x)),
        which is concave in u: bisection on its derivative sum_x w_x (E[tables_x] - sum_{j < N_x} alpha / (alpha + j)).
        Replicates whose multi-sample items all have weight 0 keep their alpha."""
        has = sum(c for _, _, c in tables) > 0

        def grad(v: np.ndarray) -> np.ndarray:
            a = np.exp(v)
            return sum(et - c * sum(a / (a + j) for j in range(n)) for n, et, c in tables)

        lo, hi = np.full_like(u0, LOG_ALPHA_MIN), np.full_like(u0, LOG_ALPHA_MAX)
        for _ in range(50):
            mid = 0.5 * (lo + hi)
            up = grad(mid) > 0
            lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
        return np.where(has, 0.5 * (lo + hi), u0)


def loglik_at(T: Tensors, state: dict[str, Any]) -> float:
    """The log-likelihood of one replicate's parameters (a fit's `extra['state']`, or the default model's pi, eps
    and rho as `g`) under the tensors' model: per-item or independent draws, any noise model."""
    st = {k: np.atleast_1d(np.asarray(v, dtype=float)) if k in ("tau", "rho", "log_alpha") else np.atleast_2d(np.asarray(v, dtype=float))
          for k, v in state.items()}
    W = np.ones((1, T.n))
    step = _PerItemStepper(T, W, None) if T.per_item else _GeneralStepper(T, W, None)
    return float(step.loglik(st)[0])


def per_item_summary(T: Tensors, st: dict[str, np.ndarray], boot_log_alpha: np.ndarray | None,
                     fix_alpha: float | None) -> dict[str, Any]:
    """alpha with its bootstrap interval, on the log scale and as the share of two samples that share a strategy
    draw, 1 / (1 + alpha); `at_bound` when the estimate is at a bound (the interval then runs on to the limit).

    The bootstrap replicates start at the point estimate's log alpha (`_fit_general`; only the point estimate tries
    ALPHA_STARTS), so where the likelihood in alpha has more than one mode, or the estimate is at a bound, a replicate
    can stay at its start and the interval understates alpha's uncertainty (docs/PER_ITEM_LIKELIHOOD.md §2.2)."""
    groups = sample_groups(T.item)
    by = {str(g.n): int(len(g.rows)) for g in groups}
    identified = any(g.n > 1 for g in groups)
    out: dict[str, Any] = {"identified": identified, "fixed": fix_alpha is not None, "items_by_samples": by,
                           "bounds": [LOG_ALPHA_MIN, LOG_ALPHA_MAX], "log_alpha": None, "alpha": None, "log_alpha_ci": None,
                           "same_strategy": None, "same_strategy_ci": None, "at_bound": None}
    if not identified and fix_alpha is None:
        return out
    u = float(st["log_alpha"][0])
    out.update(log_alpha=u, alpha=math.exp(u), same_strategy=1 / (1 + math.exp(u)))
    if u <= LOG_ALPHA_MIN + 1e-6:
        out["at_bound"] = "lower"
    elif u >= LOG_ALPHA_MAX - 1e-6:
        out["at_bound"] = "upper"
    if boot_log_alpha is not None and fix_alpha is None:
        lo, hi = float(np.percentile(boot_log_alpha, 2.5)), float(np.percentile(boot_log_alpha, 97.5))
        out["log_alpha_ci"] = [lo, hi]
        out["same_strategy_ci"] = [1 / (1 + math.exp(hi)), 1 / (1 + math.exp(lo))]
    return out


def em_general(T: Tensors, W: np.ndarray | None = None, pi0: np.ndarray | None = None, eps0: Any = 0.1,
               fix_eps: float | None = None, init: dict[str, np.ndarray] | None = None, max_iter: int = 3000,
               tol: float = 1e-8, accelerate: bool = True, fix_alpha: float | None = None) -> EMResult:
    """`em` for a non-default noise model: the same batched EM with SQUAREM on (pi, eps); the kernel and
    q parameters take the plain EM step. `init` warm-starts every parameter (each (B, ...) or one row).
    Tensors with `per_item` take the per-item strategy likelihood (`_PerItemStepper`), with SQUAREM on log alpha
    too; `fix_alpha` holds alpha there, and a point estimate (no W) with alpha free starts from each of
    ALPHA_STARTS and keeps the best."""
    N, G = T.A.shape
    if fix_eps is None and not T.slip_identified:
        fix_eps = 0.0
    if fix_alpha is not None and not T.per_item:
        raise ValueError("fix_alpha applies to the per-item likelihood only (UnitModel(per_item=True))")
    if (T.per_item and fix_alpha is None and W is None and not (init and "log_alpha" in init)
            and any(g.n > 1 for g in sample_groups(T.item))):
        # a point estimate with alpha free: one start per ALPHA_STARTS, batched, the best kept
        k = len(ALPHA_STARTS)
        init_k = dict(init or {}, log_alpha=np.array(ALPHA_STARTS))
        r = em_general(T, np.ones((k, N)), pi0, eps0, fix_eps, init_k, max_iter, tol, accelerate)
        j = int(np.argmax(r.loglik))
        return EMResult(r.pi[j:j + 1], r.eps[j:j + 1], r.rho[j:j + 1], r.loglik[j:j + 1], r.iters, r.converged[j:j + 1],
                        {key: v[j:j + 1] for key, v in r.state.items()})
    W = np.ones((1, N)) if W is None else np.asarray(W, dtype=float)
    B = W.shape[0]
    step = _PerItemStepper(T, W, fix_eps, fix_alpha) if T.per_item else _GeneralStepper(T, W, fix_eps)
    st = step.init(B, pi0, eps0)
    if init is not None:
        for k, v in init.items():
            if k in st and not (k == "eps" and fix_eps is not None) and not (k == "log_alpha" and fix_alpha is not None):
                st[k] = np.array(np.broadcast_to(v, st[k].shape), dtype=float)
        if pi0 is not None:
            st["pi"] = np.array(np.broadcast_to(pi0, st["pi"].shape), dtype=float)
    wsum = W.sum(1)
    prev = np.full(B, -np.inf)
    converged = np.zeros(B, dtype=bool)
    steps = 0
    em_max = step.eps_max
    while steps < max_iter:
        s1, ll0 = step(st)
        steps += 1
        converged = np.abs(ll0 - prev) / wsum < tol
        prev = ll0
        if converged.all():
            break
        if not accelerate:
            st = s1
            continue
        s2, ll1 = step(s1)
        # SQUAREM over every simplex-valued parameter (pi, the free kernel, the strata q) and eps, tau;
        # the geometric kernel's rho is a grid M-step and takes the plain step
        keys = ["pi", "eps"] + (["g"] if T.noise.kernel != "geometric" else []) + (["P", "tau"] if "P" in st else [])
        if fix_eps is not None:
            keys.remove("eps")
        if T.per_item and step.alpha_free:
            keys.append("log_alpha")
        r1 = {k: (s1[k] - st[k]).reshape(B, -1) for k in keys}
        v1 = {k: (s2[k] - 2 * s1[k] + st[k]).reshape(B, -1) for k in keys}
        nr = np.sqrt(sum((r1[k] ** 2).sum(1) for k in keys))
        nv = np.sqrt(sum((v1[k] ** 2).sum(1) for k in keys))
        with np.errstate(invalid="ignore", divide="ignore"):
            alpha = np.where(nv > 0, -nr / np.maximum(nv, TINY), -1.0)
        alpha = np.clip(alpha, -64.0, -1.0)
        ext = dict(s2)
        for k in keys:
            x = st[k].reshape(B, -1) - 2 * alpha[:, None] * r1[k] + alpha[:, None] ** 2 * v1[k]
            if k == "pi":
                x = np.maximum(x, 1e-12)
                x /= x.sum(1, keepdims=True)
            elif k == "eps":
                x = np.clip(x, 0.0, em_max)
            elif k == "tau":
                x = np.clip(x, 0.0, 1.0) if step.qs.tau_free else st[k].reshape(B, -1)
            elif k == "log_alpha":
                x = np.clip(x, LOG_ALPHA_MIN, LOG_ALPHA_MAX)
            elif k == "g":  # cells that are empty (0, or beyond the reach) stay empty
                x = np.where(s2[k] > 0, np.maximum(x, 1e-12), 0.0)
                x /= np.maximum(x.sum(1, keepdims=True), TINY)
            elif k == "P":  # renormalise within each group; strata with no mass stay empty
                x = np.where(s2[k] > 0, np.maximum(x, 1e-12), 0.0)
                tot = (x @ step.group_mat) @ step.group_mat.T
                x = np.where(tot > 0, x / np.maximum(tot, TINY), s2[k])
            ext[k] = x.reshape(st[k].shape)
        s3, ll_ext = step(ext)
        steps += 2
        ok = ll_ext >= ll1
        st = {k: np.where(ok.reshape((-1,) + (1,) * (s3[k].ndim - 1)), s3[k], s2[k]) for k in s3}
    ll = step.loglik(st)
    eps_out = _eps_summary(st, T)
    return EMResult(st["pi"], eps_out, st["rho"] if T.noise.kernel == "geometric" else np.full(B, np.nan), ll, steps,
                    converged, st)


def _eps_summary(st: dict[str, np.ndarray], T: Tensors) -> np.ndarray:
    """One slip rate per replicate: the shared rate, or the per-member rates averaged with the weights
    of the slipping columns (a member that never slips does not count)."""
    eps = st["eps"]
    if eps.shape[1] == 1:
        return eps[:, 0]
    G = T.A.shape[1]
    w = st["pi"][:, :G] * T.slips[None, :]
    tot = w.sum(1)
    return np.where(tot > 0, (w * eps).sum(1) / np.maximum(tot, TINY), eps.mean(1))


def _fit_general(T: Tensors, n_boot: int, rng: np.random.Generator, chunk: int, fix_eps: float | None, max_iter: int,
                 tol: float, q_label: str, jackknife: bool, fix_alpha: float | None = None) -> FitResult:
    """`fit` for a non-default noise model: point estimate, cluster bootstrap with every parameter
    warm-started at the estimate (pi as in `fit`), optional jackknife. The kernel, the per-member slip
    rates and the q parameters are in `extra`, with bootstrap intervals; under the per-item likelihood,
    alpha too (`extra['per_item']`)."""
    point = em_general(T, fix_eps=fix_eps, max_iter=max_iter, tol=tol, fix_alpha=fix_alpha)
    st = {k: v[:1] for k, v in point.state.items()}
    pi_hat, eps_hat = point.pi[0], float(point.eps[0])
    labels = list(T.labels) + [q_label]
    extra = {"data_ties": data_ties(T), "slip_identified": T.slip_identified, "noise": T.noise.to_json(),
             "state": {k: v[0].tolist() for k, v in st.items()}}
    if T.per_item:
        extra["per_item"] = per_item_summary(T, st, None, fix_alpha)
    if n_boot <= 0:
        z = np.full(len(labels), np.nan)
        return FitResult(labels, pi_hat, z, z, eps_hat, (np.nan, np.nan), float(point.rho[0]), (np.nan, np.nan),
                         float(point.loglik[0]), T.n, len(np.unique(T.cluster)), None, point.iters,
                         bool(point.converged[0]), extra)
    Wall = cluster_bootstrap(T.cluster, n_boot, rng)
    starts = 0.5 * pi_hat[None, :] + 0.5 * rng.dirichlet(np.ones(len(pi_hat)), size=n_boot)
    pis, epss, states = [], [], []
    for start in range(0, n_boot, chunk):
        Wb = Wall[start:start + chunk]
        r = em_general(T, Wb, pi0=starts[start:start + chunk], fix_eps=fix_eps, init=st, max_iter=min(max_iter, 1500), tol=tol,
                       fix_alpha=fix_alpha)
        pis.append(r.pi)
        epss.append(r.eps)
        states.append(r.state)
    boot = np.concatenate(pis)
    eb = np.concatenate(epss)
    bst = {k: np.concatenate([s[k] for s in states]) for k in states[0]}
    lo, hi = np.percentile(boot, 2.5, 0), np.percentile(boot, 97.5, 0)
    extra["state_ci"] = {k: [np.percentile(v, 2.5, 0).tolist(), np.percentile(v, 97.5, 0).tolist()] for k, v in bst.items()}
    if T.per_item:
        extra["per_item"] = per_item_summary(T, st, bst["log_alpha"], fix_alpha)
    jack = None
    if jackknife:
        ids, inv = np.unique(T.cluster, return_inverse=True)
        Wj = np.ones((len(ids), T.n))
        Wj[inv, np.arange(T.n)] = 0.0
        js = []
        for start in range(0, len(ids), chunk):
            r = em_general(T, Wj[start:start + chunk], pi0=pi_hat, fix_eps=fix_eps, init=st, max_iter=min(max_iter, 1500),
                           tol=tol, fix_alpha=fix_alpha)
            js.append(r.pi)
        jack = np.concatenate(js)
    rho_hat = float(point.rho[0])
    rho_ci = (np.nan, np.nan) if np.isnan(rho_hat) else (float(np.percentile(bst["rho"], 2.5)), float(np.percentile(bst["rho"], 97.5)))
    return FitResult(labels, pi_hat, lo, hi, eps_hat, (float(np.percentile(eb, 2.5)), float(np.percentile(eb, 97.5))),
                     rho_hat, rho_ci, float(point.loglik[0]), T.n, len(np.unique(T.cluster)), boot, point.iters,
                     bool(point.converged[0]), extra, jack)


def noise_params(state: dict[str, Any], noise: NoiseModel, keys_by_column: list[str],
                 strata_keys: list[tuple[str, int, int]] | None = None) -> NoiseParams:
    """A fitted state (one replicate, e.g. `FitResult.extra['state']`) as `NoiseParams` for the fake
    models. Per-member rates are keyed by `keys_by_column` (e.g. each group's first member); the strata
    q's probabilities by `strata_keys` (`UnitModel.strata_index()[0]`)."""
    eps = np.asarray(state["eps"], dtype=float).ravel()
    e: float | dict[str, float] = float(eps[0]) if len(eps) == 1 else {c: float(x) for c, x in zip(keys_by_column, eps)}
    strata = None
    tau = None
    if "P" in state:
        P = np.asarray(state["P"], dtype=float).ravel()
        strata = {}
        for (kind, n, size), p in zip(strata_keys, P):
            strata.setdefault((kind, n), np.zeros(n + 1))[size] = p
        tau = float(np.asarray(state["tau"]).ravel()[0])
    return NoiseParams(e, np.asarray(state["g"], dtype=float).ravel(), tau, strata, cells=noise.cells)


# =============================================================================================
# Feature-dependent weights
# =============================================================================================


def _rho_of(v: float) -> float:
    return 0.01 + 0.94 / (1 + np.exp(-v))


@dataclass
class SoftmaxFit:
    beta: np.ndarray  # (G, F); q is the reference (beta = 0)
    eps: float
    rho: float
    loglik: float
    success: bool

    def weights(self, X: np.ndarray, avail: np.ndarray | None = None) -> np.ndarray:
        """(rows, G + 1) weights at feature rows X; with avail, renormalised over available members."""
        eta = np.asarray(X, dtype=float) @ self.beta.T
        e = np.exp(eta - np.maximum(eta.max(1, keepdims=True), 0))
        eq = np.exp(-np.maximum(eta.max(1, keepdims=True), 0))
        if avail is not None:
            e = e * avail
        tot = e.sum(1, keepdims=True) + eq
        return np.concatenate([e / tot, eq / tot], 1)


def fit_softmax(T: Tensors, X: np.ndarray, w: np.ndarray | None = None, ridge: float = 1e-3,
                init: SoftmaxFit | None = None, fix_eps: float | None = None, fix_rho: float | None = None,
                eps_max: float = EPS_MAX, maxiter: int = 2000) -> SoftmaxFit:
    """pi_h(x) = softmax over available members and q of beta_h . X[x] (q's beta = 0), by L-BFGS."""
    X = np.asarray(X, dtype=float)
    N, G = T.A.shape
    F = X.shape[1]
    if fix_eps is None and not T.slip_identified:
        fix_eps = 0.0
    w = np.ones(N) if w is None else np.asarray(w, dtype=float)
    avail = T.avail.astype(float)
    slip_cols = T.slips.astype(float)
    free_eps, free_rho = fix_eps is None, (fix_rho is None and not T.rho_free)
    d = np.arange(DMAX + 1)

    def unpack(theta):
        beta = theta[:G * F].reshape(G, F)
        j = G * F
        if free_eps:
            u = theta[j]
            j += 1
            eps = eps_max / (1 + np.exp(-u))
        else:
            u, eps = None, fix_eps
        if free_rho:
            v = theta[j]
            rho = _rho_of(v)
        else:
            v, rho = None, (fix_rho if fix_rho is not None else 0.3)
        return beta, u, eps, v, rho

    def objective(theta):
        beta, u, eps, v, rho = unpack(theta)
        eta = X @ beta.T  # (N, G)
        m = np.maximum(eta.max(1, keepdims=True), 0.0)
        e = np.exp(eta - m) * avail
        eq = np.exp(-m)[:, 0]
        Z = e.sum(1) + eq
        p = e / Z[:, None]
        pq = eq / Z
        if T.rho_free:
            S = T.B0
            dS = None
        else:
            g = trunc_geom(rho)
            S = T.B0 + T.C @ g
            # d g_d / d rho
            with np.errstate(divide="ignore", invalid="ignore"):
                dlog = np.where(d >= 1, -1 / (1 - rho) + (d - 1) / rho + DMAX * rho ** (DMAX - 1) / (1 - rho ** DMAX), 0.0)
            dS = T.C @ (g * dlog)
        L = (1 - eps) * T.A + eps * S
        mix = (p * L).sum(1) + pq * T.Q
        mix = np.maximum(mix, TINY)
        ll = float((w * np.log(mix)).sum()) - ridge * float((beta ** 2).sum())
        r = p * L / mix[:, None]
        grad_beta = ((w[:, None] * (r - p)).T @ X) - 2 * ridge * beta
        grads = [grad_beta.ravel()]
        if free_eps:
            dl_deps = (w * ((p * (S - T.A) * slip_cols).sum(1) / mix)).sum()
            sig = 1 / (1 + np.exp(-u))
            grads.append(np.array([dl_deps * eps_max * sig * (1 - sig)]))
        if free_rho:
            dl_drho = (w * ((p * eps * dS * slip_cols).sum(1) / mix)).sum()
            sig = 1 / (1 + np.exp(-v))
            grads.append(np.array([dl_drho * 0.94 * sig * (1 - sig)]))
        return -ll, -np.concatenate(grads)

    theta0 = [np.zeros(G * F) if init is None else init.beta.ravel()]
    if free_eps:
        e0 = 0.1 if init is None else min(max(init.eps, 1e-4), eps_max - 1e-4)
        theta0.append(np.array([np.log(e0 / (eps_max - e0))]))
    if free_rho:
        r0 = 0.3 if init is None else min(max(init.rho, 0.0101), 0.9499)
        theta0.append(np.array([np.log((r0 - 0.01) / (0.95 - r0))]))
    theta0 = np.concatenate(theta0)
    res = minimize(objective, theta0, jac=True, method="L-BFGS-B", options={"maxiter": maxiter})
    beta, u, eps, v, rho = unpack(res.x)
    return SoftmaxFit(beta, float(eps), float(rho), float(-res.fun), bool(res.success))


def fit_features(T: Tensors, X: np.ndarray, points: np.ndarray, n_boot: int = 100, rng: np.random.Generator | None = None,
                 ridge: float = 1e-3, q_label: str = UNEXPLAINED) -> dict[str, Any]:
    """Feature-dependent fit with cluster-bootstrap intervals for the weights at feature rows `points`."""
    rng = rng or np.random.default_rng(0)
    point = fit_softmax(T, X, ridge=ridge)
    pts = np.asarray(points, dtype=float)
    est = point.weights(pts)
    boots = []
    if n_boot > 0:
        Wall = cluster_bootstrap(T.cluster, n_boot, rng)
        for b in range(n_boot):
            fb = fit_softmax(T, X, w=Wall[b], ridge=ridge, init=point)
            boots.append(fb.weights(pts))
    boots = np.array(boots) if boots else None
    labels = list(T.labels) + [q_label]
    out = {"labels": labels, "points": pts.tolist(), "pi": est, "beta": point.beta, "eps": point.eps, "rho": point.rho,
           "loglik": point.loglik, "success": point.success}
    if boots is not None:
        out["lo"] = np.percentile(boots, 2.5, 0)
        out["hi"] = np.percentile(boots, 97.5, 0)
        out["boot"] = boots
    return out
