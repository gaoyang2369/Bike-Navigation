"""Distance-domain analysis. All distances metres; geometry is (longitude, latitude)."""
import copy
import hashlib
import json
import math
from bisect import bisect_left, bisect_right

import numpy as np
import rasterio
from pyproj import Geod

GEOD = Geod(ellps="WGS84")
PARAMS = dict(step_m=25, smooth_radius_m=75, hysteresis_m=3,
              grade_window_m=100, climb_min_length_m=300, climb_min_ascent_m=20,
              merge_descent_m=8, merge_distance_m=150)
VERSION = "m1-v0.3"


def distances(geometry):
    out = [0.0]
    for a, b in zip(geometry, geometry[1:]):
        out.append(out[-1] + GEOD.inv(*a, *b)[2])
    return out


def resample(geometry, intervals=()):
    d = distances(geometry)
    if d[-1] <= 0:
        raise ValueError("Route must have positive length")
    # Keep every original vertex: no corner cutting on hairpins or structures.
    targets = sorted(set(d + list(np.arange(0, d[-1], PARAMS['step_m'])) +
                         [v for s in intervals for v in (s['start_m'], s['end_m'])]))
    out = []
    for t in targets:
        i = min(bisect_right(d, t)-1, len(d)-2)
        az = GEOD.inv(*geometry[i], *geometry[i+1])[0]
        out.append(list(GEOD.fwd(*geometry[i], az, t-d[i])[:2]))
    return out, targets


class DEM:
    """Bilinear interpolation on aligned WGS84 pixel centres, including seams."""
    def __init__(self, paths):
        self.tiles = []
        self.offsets = []
        try:
            for p in paths:
                ds = rasterio.open(p)
                self.tiles.append(ds)
                t = ds.transform
                if ds.crs != rasterio.crs.CRS.from_epsg(4326):
                    raise ValueError("DEM must be EPSG:4326")
                if t.b or t.d or t.a <= 0 or t.e >= 0:
                    raise ValueError("DEM requires a north-up pixel grid")
                reference = self.tiles[0].transform
                col, row = (t.c-reference.c)/reference.a, (t.f-reference.f)/reference.e
                if (not np.allclose([t.a,t.e],[reference.a,reference.e], rtol=1e-10, atol=0)
                        or not np.allclose([col,row], np.rint([col,row]), atol=1e-7, rtol=0)):
                    raise ValueError("DEM tiles must share an aligned grid")
                self.offsets.append((round(col), round(row)))
        except Exception:
            self.close()
            raise

    def close(self):
        for ds in self.tiles:
            ds.close()

    def __call__(self, geometry):
        if not self.tiles or not len(geometry):
            return [None] * len(geometry)
        x, y = np.asarray(geometry, dtype=float).T
        t = self.tiles[0].transform
        cols, rows = (x-t.c)/t.a-.5, (y-t.f)/t.e-.5
        valid = np.isfinite(cols) & np.isfinite(rows)
        # At exact pixel centres, ignore zero-weight neighbours even at a mask
        # or tile boundary. Tolerance is in pixels, not geographic degrees.
        def axes(values):
            values = np.where(valid, values, 0)
            values = np.where(abs(values-np.rint(values)) < 1e-9, np.rint(values), values)
            base = np.floor(values).astype(np.int64)
            return base, values-base
        col, fx = axes(cols)
        row, fy = axes(rows)
        total = np.zeros(len(x))
        for dx, wx in ((0, 1-fx), (1, fx)):
            for dy, wy in ((0, 1-fy), (1, fy)):
                weight = wx * wy
                needed = valid & (weight > 0)
                values = np.full(len(x), np.nan)
                for ds, (left, top) in zip(self.tiles, self.offsets):
                    c, r = col+dx-left, row+dy-top
                    hit = needed & (c >= 0) & (r >= 0) & (c < ds.width) & (r < ds.height)
                    if hit.any():
                        cc, rr = c[hit], r[hit]
                        window = ((rr.min(), rr.max()+1), (cc.min(), cc.max()+1))
                        band = ds.read(1, window=window, masked=True, out_dtype='float64')
                        values[hit] = band[rr-rr.min(), cc-cc.min()].filled(np.nan)
                valid &= ~needed | np.isfinite(values)
                total[needed] += weight[needed] * values[needed]
        return [float(v) if ok else None for v, ok in zip(total, valid)]


def runs(values):
    start = None
    for i in range(len(values)+1):
        valid = i < len(values) and values[i] is not None
        if valid and start is None:
            start = i
        if not valid and start is not None:
            yield start, i
            start = None


def smooth_window(d, raw, a, b):
    """Integrate a piecewise-linear profile in metres on the 25 m analysis grid.

    Evaluate the smoothed curve at fixed grid knots and interpolate it back
    onto the untouched track geometry. Extra corner vertices get no extra vote.
    """
    if b-a <= 1:
        return list(raw[a:b])
    positions = np.asarray(d[a:b], dtype=float)
    start, end = positions[0], positions[-1]
    step = PARAMS['step_m']
    interior = np.arange((math.floor(start/step)+1)*step, end, step)
    grid = np.r_[start, interior[interior < end], end]
    heights = np.interp(grid, positions, raw[a:b])
    origin_height = heights[0]
    heights -= origin_height
    grid -= start
    widths = np.diff(grid)
    slopes = np.diff(heights)/widths
    areas = np.r_[0., np.cumsum(widths*(heights[1:]+heights[:-1])/2)]

    def integral(at):
        i = np.clip(np.searchsorted(grid, at, side='right')-1, 0, len(widths)-1)
        delta = at-grid[i]
        return areas[i] + delta*(heights[i]+.5*slopes[i]*delta)

    radius = PARAMS['smooth_radius_m']
    left, right = np.maximum(0, grid-radius), np.minimum(grid[-1], grid+radius)
    means = origin_height + (integral(right)-integral(left))/(right-left)
    return np.interp(positions-start, grid, means).tolist()


def process(d, raw):
    out = [None]*len(raw)
    for a, b in runs(raw):
        out[a:b] = smooth_window(d, raw, a, b)
    return out


def ascent_hysteresis(values, threshold=PARAMS['hysteresis_m']):
    """Return (ascent, descent), confirming excursions strictly > threshold.

    Unknown intervals reset anchors. An unconfirmed terminal reversal is
    excluded; a confirmed trend includes its last extreme. Never alters z.
    """
    if threshold < 0:
        raise ValueError('Negative hysteresis threshold')
    up = down = 0.0
    for a, b in runs(values):
        low = high = anchor = extreme = values[a]
        direction = 0
        for value in values[a+1:b]:
            if direction == 0:
                low, high = min(low, value), max(high, value)
                if value-low > threshold:
                    anchor, extreme, direction = low, value, 1
                elif high-value > threshold:
                    anchor, extreme, direction = high, value, -1
            elif (value-extreme)*direction >= 0:
                extreme = value
            elif abs(value-extreme) > threshold:
                if direction == 1:
                    up += extreme-anchor
                else:
                    down += anchor-extreme
                anchor, extreme, direction = extreme, value, -direction
        if direction == 1:
            up += extreme-anchor
        elif direction == -1:
            down += anchor-extreme
    return up, down


def ascent(values):
    return sum(max(0, y-x) for x, y in zip(values, values[1:]) if x is not None and y is not None)


def grade_at(d, z, start, end):
    if start < d[0] or end > d[-1] or end <= start:
        return None
    a = max(0, bisect_right(d, start)-1)
    b = min(len(d)-1, bisect_left(d, end))
    if any(v is None for v in z[a:b+1]):
        return None
    return float((np.interp(end, d[a:b+1], z[a:b+1])-np.interp(start, d[a:b+1], z[a:b+1]))*100/(end-start))


def steepest(d, z, lo, hi):
    # A piecewise linear profile's exact 100m maximum occurs at a vertex
    # or at a vertex shifted by the window length.
    starts = {lo, hi-100} | {t for x in d for t in (x, x-100) if lo <= t <= hi-100}
    vals = [grade_at(d, z, t, t+100) for t in starts if lo <= t <= hi-100]
    return max((v for v in vals if v is not None), default=None)


def climbs(d, z):
    found = []
    def emit(a, b):
        length = d[b]-d[a]
        gain = ascent_hysteresis(z[a:b+1])[0]
        if length >= PARAMS['climb_min_length_m'] and gain >= PARAMS['climb_min_ascent_m']:
            found.append(dict(start_m=d[a], end_m=d[b], length_m=length,
                              cumulative_ascent=gain, net_elevation_gain=z[b]-z[a],
                              average_grade=(z[b]-z[a])*100/length,
                              steepest_100m=steepest(d, z, d[a], d[b])))
    for a, end in runs(z):
        peak = a
        for i in range(a+1, end):
            if z[i] >= z[peak]:
                peak = i
            if z[peak]-z[i] > PARAMS['merge_descent_m'] or d[i]-d[peak] > PARAMS['merge_distance_m']:
                emit(a, peak)
                a = peak = i
            elif peak == a and z[i] < z[a]:
                a = peak = i
        emit(a, peak)
    return found


def validate_sample(s):
    if s['crs'] != 'EPSG:4326' or not s['export_rights'].get('gpx'):
        raise ValueError('WGS84 and explicit GPX export rights required')
    for key in ('source', 'direction', 'data_updated_at', 'export_rights'):
        if not s.get(key):
            raise ValueError(f'Missing {key}')
    g = s['geometry_wgs84']
    if len(g) < 2 or any(len(p) != 2 or not all(math.isfinite(x) for x in p)
                        or not (-180 <= p[0] <= 180 and -90 <= p[1] <= 90) for p in g):
        raise ValueError('Invalid WGS84 geometry')
    total = distances(g)[-1]
    for seg in s.get('uncertain_segments', []):
        if not 0 <= seg['start_m'] <= seg['end_m'] <= total:
            raise ValueError('Invalid uncertain interval')


def analyze(sample, sampler):
    validate_sample(sample)
    r = copy.deepcopy(sample)
    uncertain = r.setdefault('uncertain_segments', [])
    g, d = resample(r['geometry_wgs84'], uncertain)
    raw = sampler(g)
    if len(raw) != len(g):
        raise ValueError('Sampler length mismatch')
    raw = [float(x) if x is not None and math.isfinite(x) else None for x in raw]
    masked = list(raw)
    validity = []
    for i, t in enumerate(d):
        reason = next((s['reason'] for s in uncertain if s['start_m'] <= t <= s['end_m']), None)
        validity.append(reason or ('valid' if raw[i] is not None else 'nodata'))
        if validity[-1] != 'valid':
            masked[i] = None
    for a, b in runs([1 if v == 'nodata' else None for v in validity]):
        uncertain.append(dict(start_m=d[max(0,a-1)], end_m=d[min(len(d)-1,b)],
                              reason='nodata', treatment='omit elevation and break grade'))
    z = process(d, masked)
    r.update(geometry_wgs84=g, cumulative_distance=d, elevation_raw=raw,
             elevation_processed=z, elevation_validity=validity,
             analysis_params_version=VERSION, analysis_params=PARAMS.copy(),
             grade_100m=[grade_at(d,z,t-50,t+50) for t in d], climbs=climbs(d,z))
    gain, loss = ascent_hysteresis(z)
    merged = []
    for s in sorted(uncertain, key=lambda s: s['start_m']):
        if merged and s['start_m'] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], s['end_m'])
        else:
            merged.append([s['start_m'], s['end_m']])
    r['summary'] = dict(distance_m=d[-1], known_ascent_m=gain,
                        known_descent_m=loss,
                        uncertain_distance_m=sum(b-a for a,b in merged),
                        steepest_100m=steepest(d,z,0,d[-1]),
                        elevation_status='partial_estimate' if uncertain else 'DEM_estimate',
                        note='GLO-30 DSM ~30m; not measured road altitude; unknown intervals excluded')
    identify(r)
    return r


def identify(route):
    route.pop('route_version_id', None)
    route['route_version_id'] = 'v1-'+hashlib.sha256(json.dumps(route,sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]
    return route
