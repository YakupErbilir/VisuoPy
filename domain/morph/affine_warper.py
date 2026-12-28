import cv2
import numpy as np


def apply_affine_transform(src, src_tri, dst_tri, size):
    warp_mat = cv2.getAffineTransform(np.float32(src_tri), np.float32(dst_tri))
    return cv2.warpAffine(
        src,
        warp_mat,
        (size[0], size[1]),
        None,
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )


def _clamp_rect(rect, w: int, h: int):
    x, y, rw, rh = rect
    x0 = max(0, min(w - 1, int(x)))
    y0 = max(0, min(h - 1, int(y)))
    x1 = max(x0 + 1, min(w, int(x + rw)))
    y1 = max(y0 + 1, min(h, int(y + rh)))
    return x0, y0, x1 - x0, y1 - y0


def morph_triangle(img1, img2, img, t1, t2, t, alpha):
    h1, w1 = img1.shape[:2]
    h2, w2 = img2.shape[:2]
    h, w = img.shape[:2]

    r1 = _clamp_rect(cv2.boundingRect(np.float32([t1])), w1, h1)
    r2 = _clamp_rect(cv2.boundingRect(np.float32([t2])), w2, h2)
    r = _clamp_rect(cv2.boundingRect(np.float32([t])), w, h)

    if r[2] <= 0 or r[3] <= 0 or r1[2] <= 0 or r1[3] <= 0 or r2[2] <= 0 or r2[3] <= 0:
        return

    t1_rect, t2_rect, t_rect = [], [], []
    for i in range(3):
        t_rect.append((t[i][0] - r[0], t[i][1] - r[1]))
        t1_rect.append((t1[i][0] - r1[0], t1[i][1] - r1[1]))
        t2_rect.append((t2[i][0] - r2[0], t2[i][1] - r2[1]))

    def _tri_area(pts) -> float:
        (x1, y1), (x2, y2), (x3, y3) = pts
        return 0.5 * abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))

    if _tri_area(t1_rect) < 1e-4 or _tri_area(t2_rect) < 1e-4 or _tri_area(t_rect) < 1e-4:
        return

    mask = np.zeros((r[3], r[2], 3), dtype=np.float32)
    cv2.fillConvexPoly(mask, np.int32(np.round(t_rect)), (1.0, 1.0, 1.0), 16, 0)

    img1_rect = img1[r1[1] : r1[1] + r1[3], r1[0] : r1[0] + r1[2]]
    img2_rect = img2[r2[1] : r2[1] + r2[3], r2[0] : r2[0] + r2[2]]
    if img1_rect.size == 0 or img2_rect.size == 0:
        return

    size = (r[2], r[3])
    warp_img1 = apply_affine_transform(img1_rect, t1_rect, t_rect, size)
    warp_img2 = apply_affine_transform(img2_rect, t2_rect, t_rect, size)
    img_rect = (1.0 - alpha) * warp_img1 + alpha * warp_img2

    roi = img[r[1] : r[1] + r[3], r[0] : r[0] + r[2]]
    if roi.shape != mask.shape:
        return
    img[r[1] : r[1] + r[3], r[0] : r[0] + r[2]] = roi * (1.0 - mask) + img_rect * mask
