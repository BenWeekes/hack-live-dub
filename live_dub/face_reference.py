"""Reusable screen/UV correspondence for the opt-in passive-mouth experiment.

This calibrates the existing mesh once, using its own neutral render. It does not
require a photograph or hand-authored tracking/calibration for the incoming person.
"""
import cv2
import numpy as np


class LandmarkMap:
    """Piecewise affine reference → observed landmarks, with explicit coverage."""

    def __init__(self, points, queries, size=512, *, hull_prefilter=True):
        self.points = np.asarray(points, np.float32)[:, :2]
        queries = np.asarray(queries, np.float32).reshape(-1, 2)
        if not np.isfinite(self.points).all() or not np.isfinite(queries).all():
            raise ValueError('Non-finite landmark geometry')
        lower = np.minimum(np.floor(self.points.min(0))-2, 0).astype(int)
        upper = np.maximum(np.ceil(self.points.max(0))+2, size).astype(int)
        subdivision = cv2.Subdiv2D((*map(int, lower), *map(int, upper-lower)))
        for point in self.points:
            subdivision.insert(tuple(map(float, point)))
        triangles = []
        # OpenCV returns the same float32 coordinates supplied at insertion.
        # Preserve first-index duplicate semantics without a 468-point nearest
        # search for every vertex of every triangle.
        point_ids = {}
        for i, point in enumerate(self.points):
            point_ids.setdefault(tuple(map(float, point)), i)
        for triangle in subdivision.getTriangleList().reshape(-1, 3, 2):
            ids = [point_ids.get(tuple(map(float, point))) for point in triangle]
            if None not in ids and len(set(ids)) == 3:
                triangles.append(ids)
        triangles = np.asarray(triangles, np.int32)
        if not len(triangles):
            raise ValueError('Degenerate landmark triangulation')
        self.ids = np.zeros((len(queries), 3), np.int32)
        self.weights = np.zeros((len(queries), 3), np.float32)
        self.valid = np.zeros(len(queries), bool)
        width, height = upper-lower
        if width*height > 4096**2:
            raise ValueError('Landmark map exceeds bounded coordinate grid')
        # A pixel triangle-ID raster turns O(queries × triangles) searches into
        # O(queries), while barycentrics still use the original float landmarks.
        raster = np.full((height, width), -1, np.int32)
        for i, ids in enumerate(triangles):
            cv2.fillConvexPoly(raster, np.rint((self.points[ids]-lower)*16).astype('i4'), i, shift=4)
        pixels = np.rint(queries-lower).astype(int)
        inside = (pixels >= 0).all(1) & (pixels < [width,height]).all(1)
        # Adjacent raster IDs resolve subpixel triangle boundaries without
        # extrapolating across them, particularly at closed inner lips.
        for dx,dy in [(0,0),(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,1),(-1,1),(1,-1)]:
            chosen = np.nonzero(inside & ~self.valid)[0]
            q = (pixels[chosen]+[dx,dy]).clip([0,0],[width-1,height-1])
            tid = raster[q[:,1],q[:,0]]
            have = tid >= 0
            chosen,tid = chosen[have],tid[have]
            ids = triangles[tid]
            a,b,c = self.points[ids[:,0]],self.points[ids[:,1]],self.points[ids[:,2]]
            determinant = (b-a)[:,0]*(c-a)[:,1]-(b-a)[:,1]*(c-a)[:,0]
            nonzero = abs(determinant) > 1e-6
            chosen,ids,a,b,c,determinant = [v[nonzero] for v in (chosen,ids,a,b,c,determinant)]
            delta = queries[chosen]-a
            u = (delta[:,0]*(c-a)[:,1]-delta[:,1]*(c-a)[:,0])/determinant
            v = ((b-a)[:,0]*delta[:,1]-(b-a)[:,1]*delta[:,0])/determinant
            weights = np.column_stack((1-u-v,u,v))
            good = (weights >= -.002).all(1)
            chosen,ids,weights = chosen[good],ids[good],weights[good]
            self.ids[chosen],self.weights[chosen],self.valid[chosen] = ids,weights,True
        # Closed-lip triangulations can contain subpixel slivers which never win
        # a raster pixel. Resolve just those remaining in-hull queries exactly.
        missing = np.nonzero(inside & ~self.valid)[0]
        hull = cv2.convexHull(self.points)
        # Most unresolved points are well outside the face hull. A padded raster
        # rejects them before the exact point-in-polygon boundary test. The
        # padding retains fractional-coordinate boundary points.
        if hull_prefilter and min(cv2.minAreaRect(hull)[1]) >= 2:
            hull_raster = np.zeros((height, width), np.uint8)
            cv2.fillConvexPoly(hull_raster, np.rint((hull[:, 0]-lower)*16).astype('i4'), 1, shift=4)
            hull_raster = cv2.dilate(hull_raster, np.ones((3, 3), np.uint8))
            missing = missing[hull_raster[pixels[missing, 1], pixels[missing, 0]] > 0]
        missing = np.array([i for i in missing if cv2.pointPolygonTest(hull,tuple(map(float,queries[i])),False)>=0],dtype=int)
        for ids in triangles:
            if not len(missing):
                break
            a,b,c = self.points[ids]
            lo,hi = self.points[ids].min(0)-.01,self.points[ids].max(0)+.01
            selected = missing[(queries[missing]>=lo).all(1)&(queries[missing]<=hi).all(1)]
            if not len(selected):
                continue
            matrix = np.column_stack((b-a,c-a))
            if abs(np.linalg.det(matrix)) < 1e-6:
                continue
            uv = (queries[selected]-a) @ np.linalg.inv(matrix).T
            weights = np.column_stack((1-uv.sum(1),uv))
            good = (weights>=-.002).all(1)
            chosen,weights = selected[good],weights[good]
            self.ids[chosen],self.weights[chosen],self.valid[chosen] = ids,weights,True
            missing = missing[~self.valid[missing]]

    def apply(self, destination):
        return (np.asarray(destination)[self.ids, :2]*self.weights[:, :, None]).sum(1)


def uv_screen_table(renderer, size=512, *, depth_test=True):
    """Reference UV coordinates; optional front-surface domain for offline skin masks.

    Capture keeps depth testing. The unoccluded surface domain is not evidence.
    """
    points, triangles, uv = [], [], []
    offset = 0
    for primitive in renderer.face_prims:
        points.append(primitive['V'])
        triangles.append(primitive['F']+offset)
        uv.append(primitive['U'])
        offset += len(primitive['V'])
    points, triangles, uv = map(np.concatenate, (points, triangles, uv))
    rotation = cv2.Rodrigues(renderer.rvec)[0]
    camera = points @ rotation.T + renderer.tvec
    grid = uv*size-.5  # GL normalized sampling: texel centres, not align_corners.
    ids = np.full((size, size), -1, np.int32)
    for i, triangle in enumerate(triangles):
        cv2.fillConvexPoly(ids, np.rint(grid[triangle]*16).astype(np.int32), i, shift=4)
    ys, xs = np.nonzero(ids >= 0)
    selected = triangles[ids[ys, xs]]
    a, b, c = grid[selected[:, 0]], grid[selected[:, 1]], grid[selected[:, 2]]
    q = np.column_stack((xs, ys))
    determinant = (b-a)[:, 0]*(c-a)[:, 1]-(b-a)[:, 1]*(c-a)[:, 0]
    good = abs(determinant) > 1e-6
    ys, xs, selected, a, b, c, q, determinant = [v[good] for v in (ys, xs, selected, a, b, c, q, determinant)]
    u = ((q-a)[:, 0]*(c-a)[:, 1]-(q-a)[:, 1]*(c-a)[:, 0])/determinant
    v = ((b-a)[:, 0]*(q-a)[:, 1]-(b-a)[:, 1]*(q-a)[:, 0])/determinant
    bary = np.clip(np.column_stack((1-u-v, u, v)), 0, 1)
    bary /= bary.sum(1)[:, None]
    # UV barycentrics are linear in mesh space, not projected screen space.
    position = (camera[selected]*bary[:, :, None]).sum(1)
    screen = position[:, :2]/position[:, 2:] * renderer.focal + [renderer.W/2, renderer.H/2]
    # Use the actual neutral GL depth buffer, including the other primitives.
    depth = np.frombuffer(renderer.fbo.read(attachment=-1, components=1, dtype='f4'),
                          np.float32).reshape(renderer.H, renderer.W)[::-1].copy()
    near, far = renderer.prog['near'].value, renderer.prog['far'].value
    zbuffer = near*far/(far-depth*(far-near))
    q = np.rint(screen).astype(int)
    inside = (q[:, 0] >= 0) & (q[:, 0] < renderer.W) & (q[:, 1] >= 0) & (q[:, 1] < renderer.H)
    clipped = q.clip([0, 0], [renderer.W-1, renderer.H-1])
    vertices = camera[selected]
    normal = np.cross(vertices[:, 1]-vertices[:, 0], vertices[:, 2]-vertices[:, 0])
    facing = (normal * -position).sum(1) > 0
    visible = inside & facing
    if depth_test:visible &= abs(position[:, 2]-zbuffer[clipped[:, 1], clipped[:, 0]]) < .03
    return ys[visible], xs[visible], screen[visible].astype(np.float32)
