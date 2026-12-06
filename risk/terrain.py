import heapq

import numpy as np

FLAT_SLOPE_DEG = 0.5
TPI_RADIUS_M = 150.0
RELIEF_WINDOW = 7
STREAM_KM2 = 0.5

_NB8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def _pad(z: np.ndarray) -> np.ndarray:
    return np.pad(z, 1, mode="edge")


def slope_aspect(dem: np.ndarray, cs: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    z = _pad(dem.astype("float64"))
    a, b, c = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    d, f = z[1:-1, :-2], z[1:-1, 2:]
    g, h, i = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cs)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * cs)
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    aspect = (np.degrees(np.arctan2(-dzdx, dzdy)) + 360.0) % 360.0
    flat = slope < FLAT_SLOPE_DEG
    return slope, aspect, flat


def curvature(dem: np.ndarray, cs: float) -> np.ndarray:
    z = _pad(dem.astype("float64"))
    z5 = z[1:-1, 1:-1]
    d = ((z[1:-1, :-2] + z[1:-1, 2:]) / 2 - z5) / cs**2
    e = ((z[:-2, 1:-1] + z[2:, 1:-1]) / 2 - z5) / cs**2
    return -2.0 * (d + e) * 100.0


def _disk_offsets(radius_cells: int) -> list[tuple[int, int]]:
    r = radius_cells
    return [
        (dy, dx) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dy * dy + dx * dx <= r * r
    ]


def tpi(dem: np.ndarray, cs: float, radius_m: float = TPI_RADIUS_M) -> np.ndarray:
    r = int(round(radius_m / cs))
    z = np.pad(dem.astype("float64"), r, mode="edge")
    h, w = dem.shape
    acc = np.zeros((h, w))
    offs = _disk_offsets(r)
    for dy, dx in offs:
        acc += z[r + dy : r + dy + h, r + dx : r + dx + w]
    return dem - acc / len(offs)


def _sliding(a: np.ndarray, n: int, axis: int, fn) -> np.ndarray:
    k = n // 2
    pad = [(0, 0), (0, 0)]
    pad[axis] = (k, k)
    view = np.lib.stride_tricks.sliding_window_view(np.pad(a, pad, mode="edge"), n, axis=axis)
    return fn(view, axis=-1)


def relief(dem: np.ndarray, window: int = RELIEF_WINDOW) -> np.ndarray:
    z = dem.astype("float64")
    hi = _sliding(_sliding(z, window, 1, np.max), window, 0, np.max)
    lo = _sliding(_sliding(z, window, 1, np.min), window, 0, np.min)
    return hi - lo


def fill_order(dem: np.ndarray, eps: float = 1e-4) -> tuple[np.ndarray, np.ndarray]:
    h, w = dem.shape
    filled = dem.astype("float64").copy()
    done = np.zeros((h, w), dtype=bool)
    pq: list[tuple[float, int, int]] = []
    for r in range(h):
        for c in (0, w - 1):
            if not done[r, c]:
                done[r, c] = True
                heapq.heappush(pq, (filled[r, c], r, c))
    for c in range(1, w - 1):
        for r in (0, h - 1):
            if not done[r, c]:
                done[r, c] = True
                heapq.heappush(pq, (filled[r, c], r, c))
    order = np.empty(h * w, dtype=np.int64)
    n = 0
    push, pop = heapq.heappush, heapq.heappop
    while pq:
        zc, r, c = pop(pq)
        order[n] = r * w + c
        n += 1
        for dr, dc in _NB8:
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and not done[rr, cc]:
                done[rr, cc] = True
                if filled[rr, cc] <= zc:
                    filled[rr, cc] = zc + eps
                push(pq, (filled[rr, cc], rr, cc))
    return filled, order[:n]


def flow_accumulation_km2(dem: np.ndarray, cs: float) -> np.ndarray:
    h, w = dem.shape
    filled, order = fill_order(dem)
    z = _pad(filled)
    best = np.zeros((h, w))
    target = np.full((h, w), -1, dtype=np.int64)
    rows, cols = np.mgrid[0:h, 0:w]
    for dr, dc in _NB8:
        drop = (filled - z[1 + dr : 1 + dr + h, 1 + dc : 1 + dc + w]) / (
            cs * (np.sqrt(2.0) if dr and dc else 1.0)
        )
        rr, cc = rows + dr, cols + dc
        ok = (drop > best) & (rr >= 0) & (rr < h) & (cc >= 0) & (cc < w)
        best[ok] = drop[ok]
        target[ok] = (rr * w + cc)[ok]
    tgt = target.ravel().tolist()
    acc = [1.0] * (h * w)
    for i in order[::-1].tolist():
        j = tgt[i]
        if j >= 0:
            acc[j] += acc[i]
    return np.asarray(acc).reshape(h, w) * cs * cs / 1e6


def distance_km(mask: np.ndarray, cs: float) -> np.ndarray:
    if not mask.any():
        return np.full(mask.shape, np.nan)
    from scipy import ndimage

    return ndimage.distance_transform_edt(~mask) * cs / 1000.0


def water_distance_km(
    dem: np.ndarray, cs: float, water: np.ndarray | None = None, stream_km2: float = STREAM_KM2
) -> tuple[np.ndarray, np.ndarray]:
    streams = flow_accumulation_km2(dem, cs) >= stream_km2
    mask = streams if water is None else (streams | water.astype(bool))
    return distance_km(mask, cs), streams
