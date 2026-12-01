"""Distance-domain analysis. All distances metres; geometry is (longitude, latitude)."""
import copy
import hashlib
import json
import math
from bisect import bisect_right

import numpy as np
import rasterio
from pyproj import Geod

GEOD = Geod(ellps="WGS84")
PARAMS = dict(step_m=25, smooth_radius_m=50, hysteresis_m=3,
              grade_window_m=100, climb_min_length_m=300, climb_min_ascent_m=20,
              merge_descent_m=8, merge_distance_m=150)
VERSION = "m0-v0.1"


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
    """Nearest pixel sampling; nodata/masks/nonfinite/outside are unknown."""
    def __init__(self, paths):
        self.tiles = []
        try:
            for p in paths:
                ds = rasterio.open(p)
                self.tiles.append(ds)
                if ds.crs != rasterio.crs.CRS.from_epsg(4326):
                    raise ValueError("DEM must be EPSG:4326")
        except Exception:
            self.close()
            raise

    def close(self):
        for ds in self.tiles:
            ds.close()

    def __call__(self, geometry):
        result = []
        for x, y in geometry:
            value = None
            for ds in self.tiles:
                if ds.bounds.left <= x < ds.bounds.right and ds.bounds.bottom < y <= ds.bounds.top:
                    v = next(ds.sample([(x, y)], masked=True))[0]
                    if not np.ma.is_masked(v) and math.isfinite(float(v)):
                        value = float(v)
                        break
            result.append(value)
        return result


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
    left = right = a
    total = 0.0
    smooth = []
    for i in range(a, b):
        while right < b and d[right]-d[i] <= PARAMS['smooth_radius_m']:
            total += raw[right]
            right += 1
        while left < right and d[i]-d[left] > PARAMS['smooth_radius_m']:
            total -= raw[left]
            left += 1
        smooth.append(total/(right-left))
    return smooth


def process(d, raw):
    out = [None]*len(raw)
    for a, b in runs(raw):
        smooth = smooth_window(d, raw, a, b)
        # Confirm extrema only after a 3m reversal; interpolate retained extrema.
        # Unlike a dead-band staircase, this does not create artificial grade jumps.
        knots, extreme, direction = [0], 0, 0
        for i in range(1,len(smooth)):
            delta = smooth[i]-smooth[extreme]
            if direction == 0:
                if abs(smooth[i]-smooth[0]) >= PARAMS['hysteresis_m']:
                    direction = 1 if smooth[i] > smooth[0] else -1
                    extreme = i
            elif delta*direction >= 0:
                extreme = i
            elif abs(delta) >= PARAMS['hysteresis_m']:
                knots.append(extreme)
                direction *= -1
                extreme = i
        if extreme > knots[-1]:
            knots.append(extreme)
        if len(smooth)-1 > knots[-1]:
            knots.append(len(smooth)-1)
        filtered = np.interp(d[a:b], [d[a+k] for k in knots], [smooth[k] for k in knots])
        out[a:b] = [float(v) for v in filtered]
    return out


def ascent(values):
    return sum(max(0, y-x) for x, y in zip(values, values[1:]) if x is not None and y is not None)


def grade_at(d, z, start, end):
    if start < d[0] or end > d[-1] or end <= start:
        return None
    a = max(0, bisect_right(d, start)-1)
    b = min(len(d)-1, bisect_right(d, end))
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
        gain = ascent(z[a:b+1])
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
    r['summary'] = dict(distance_m=d[-1], known_ascent_m=ascent(z),
                        known_descent_m=ascent([None if x is None else -x for x in z]),
                        steepest_100m=steepest(d,z,0,d[-1]),
                        elevation_status='partial_estimate' if uncertain else 'DEM_estimate',
                        note='GLO-30 DSM ~30m; not measured road altitude; unknown intervals excluded')
    r.pop('route_version_id', None)
    r['route_version_id'] = 'm0-'+hashlib.sha256(json.dumps(r,sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]
    return r
