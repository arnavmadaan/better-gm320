"""Trace the GM320 outline, buttons and RGB strips from a product photo.

    python tools/trace_mouse.py path/to/gm320_photo.png

Produces better_gm320/ui/mouse_shape.json: vector polygons in a 0..1000-high
coordinate space. Only the traced geometry is stored; the photo itself is not
part of the repo. Needs: pip install opencv-python-headless numpy

Button regions are measured on the 2560x2560 top-down Ant Esports product
render (white background). Another photo needs the BOX_* values re-measured.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parents[1] / "better_gm320" / "ui" / "mouse_shape.json"

# Hand-measured regions on the 2560px render (x0, y0, x1, y1).
BOX_WHEEL = (1236, 520, 1400, 925)
BOX_TOPBTN = (1262, 1000, 1374, 1286)
SPLIT_TOPBTN_Y = 1141
# Side buttons, polygons in image px (traced from a zoomed crop).
SIDE = {
    "6": [(823, 958), (840, 955), (852, 980), (853, 1042), (832, 1048), (825, 1030)],
    "7": [(850, 1175), (878, 1160), (890, 1175), (894, 1380), (860, 1392), (852, 1380)],
    "8": [(860, 1392), (894, 1380), (898, 1560), (888, 1620), (872, 1630), (865, 1610)],
}
# Main-button seams: (x, y) points where the shells end, left and right.
LEFT_SEAM = [(600, 975), (850, 965), (905, 940), (1236, 925)]
RIGHT_SEAM = [(1400, 925), (1735, 905), (1900, 860)]
NOTCH_X = (1236, 1400)
CABLE_CLIP = (980, 320, 1200)  # x0, y_max, x1: cable band to cut away
SHELL_TOP = ((900, 439), (1236, 302))  # left shell's top edge, endpoints
SHADOW_BAND_Y = 1950  # rows below this sit on the floor shadow
SMOOTH_SIGMA = 7.0  # px of contour smoothing (straightens the pixel staircase)  # gap between the two main buttons / wheel well


def simplify(contour: np.ndarray, eps: float, sigma: float = SMOOTH_SIGMA) -> list[list[float]]:
    """Smooth the pixel staircase along the contour, then drop redundant points.

    Gaussian smoothing over arc length straightens jagged edges without moving
    them; the polygon fit afterwards keeps curves round and lines straight."""
    pts = contour[:, 0, :].astype(np.float32) if contour.ndim == 3 else contour.astype(np.float32)
    n = len(pts)
    if n > 8 and sigma > 0:
        r = int(3 * sigma)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
        k /= k.sum()
        pad = np.concatenate([pts[-r:], pts, pts[:r]])
        pts = np.stack([np.convolve(pad[:, i], k, mode="valid") for i in (0, 1)], axis=1)
    c = cv2.approxPolyDP(np.ascontiguousarray(pts, np.float32).reshape(-1, 1, 2), eps, True)[:, 0, :]
    return c.astype(float).tolist()


def largest(mask: np.ndarray) -> np.ndarray:
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return max(cs, key=cv2.contourArea)


def main(path: str) -> None:
    im = cv2.imread(path)
    if im is None:
        sys.exit(f"can't read {path}")
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    sat = (hsv[..., 1] > 110) & (hsv[..., 2] > 110)
    led = (hsv[..., 1] > 185) & (hsv[..., 2] > 140)   # lit strips, not the pastel floor glow

    # --- body silhouette (dark plastic + lit strips), cable and floor glow removed
    plastic = gray < 110
    # Under the rear of the mouse the floor shadow is dark purple: keep only neutral plastic there.
    plastic[SHADOW_BAND_Y:] &= (hsv[SHADOW_BAND_Y:, :, 1] < 90) & (gray[SHADOW_BAND_Y:] < 72)
    body = (plastic | led).astype(np.uint8) * 255
    body[:CABLE_CLIP[1], CABLE_CLIP[0]:CABLE_CLIP[2]] = 0   # cable above the shells
    # cut along the left shell's top edge so no stub of the cable survives
    yy0, xx0 = np.mgrid[0:body.shape[0], 0:body.shape[1]]
    (ax, ay), (bx, by) = SHELL_TOP
    above = (xx0 > ax) & (xx0 < bx) & (yy0 < ay + (by - ay) * (xx0 - ax) / (bx - ax))
    body[above] = 0
    body = cv2.morphologyEx(body, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    body = cv2.morphologyEx(body, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(body)
    body = ((lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])) * 255).astype(np.uint8)
    body_c = largest(body)
    filled = np.zeros_like(body)
    cv2.drawContours(filled, [body_c], -1, 255, -1)
    x0, y0, w, h = cv2.boundingRect(body_c)
    s = 1000.0 / h

    def norm(pts):
        return [[round((x - x0) * s, 1), round((y - y0) * s, 1)] for x, y in pts]

    yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]

    def below(seam):  # mask of pixels above a polyline seam
        sx = np.array([p[0] for p in seam], float)
        sy = np.array([p[1] for p in seam], float)
        return yy < np.interp(xx, sx, sy)

    def region(mask) -> list[list[float]]:
        m = (mask & (filled > 0)).astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        return norm(simplify(largest(m), 1.2))

    shapes: dict[str, list] = {}
    shapes["body"] = norm(simplify(body_c, 1.2, 9.0))
    shapes["1"] = region(below(LEFT_SEAM) & (xx < NOTCH_X[0]) & (xx > 860))
    shapes["2"] = region(below(RIGHT_SEAM) & (xx > NOTCH_X[1]))

    # wheel: red pixels in the wheel box, filled
    wx0, wy0, wx1, wy1 = BOX_WHEEL
    red = ((hsv[..., 0] < 8) | (hsv[..., 0] > 170)) & (hsv[..., 1] > 120)
    wm = np.zeros_like(body)
    wm[wy0:wy1, wx0:wx1] = 255
    wheel = (red | (gray < 90)) & (wm > 0)
    wheel = cv2.morphologyEx(wheel.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    shapes["3"] = norm(simplify(largest(wheel), 1.2))
    # wheel grooves: dark ribs inside the tyre
    ribs = []
    for y in range(wy0 + 70, wy1 - 90, 46):
        ribs.append(norm([(wx0 + 50, y), (wx1 - 50, y)]))
    shapes["wheel_ribs"] = ribs

    bx0, by0, bx1, by1 = BOX_TOPBTN
    r = 14
    shapes["4"] = norm([(bx0, by0 + r), (bx0 + r, by0), (bx1 - r, by0), (bx1, by0 + r),
                        (bx1, SPLIT_TOPBTN_Y - 3), (bx0, SPLIT_TOPBTN_Y - 3)])
    shapes["5"] = norm([(bx0, SPLIT_TOPBTN_Y + 3), (bx1, SPLIT_TOPBTN_Y + 3), (bx1, by1 - r),
                        (bx1 - r, by1), (bx0 + r, by1), (bx0, by1 - r)])
    for k, pts in SIDE.items():
        shapes[k] = norm(pts)

    # thumb rest: body left of the side-button seam
    thumb = (xx < 845) & (yy > 860) & (yy < 1800)
    shapes["thumb"] = region(thumb)

    # RGB strips: saturated components, minus logo / wheel / top button glow
    strip = sat.astype(np.uint8) * 255
    strip[:, :] &= filled
    strip[wy0 - 20:by1 + 40, wx0 - 30:wx1 + 30] = 0         # wheel + connector + top button
    strip[1700:2010, 1050:1600] = 0                          # logo
    n, lab, st, _ = cv2.connectedComponentsWithStats(strip)
    strips = []
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 4000:
            continue
        c = largest(((lab == i) * 255).astype(np.uint8))
        strips.append(norm(simplify(c, 1.0, 8.0)))
    shapes["strips"] = strips

    # badge anchor points (where the numbered markers sit)
    def centre(poly):
        a = np.array(poly)
        return [round(float(a[:, 0].mean()), 1), round(float(a[:, 1].mean()), 1)]
    shapes["anchors"] = {k: centre(shapes[k]) for k in ("1", "2", "3", "4", "5", "6", "7", "8")}
    shapes["size"] = [round(w * s, 1), 1000.0]
    shapes["source"] = {"x0": int(x0), "y0": int(y0), "scale": s}
    OUT.write_text(json.dumps(shapes, separators=(",", ":")))
    print("wrote", OUT, "strips:", len(strips))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
