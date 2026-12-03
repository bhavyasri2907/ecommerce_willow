"""Body keypoints and the try-on mask for garments longer than the waist.

IDM-VTON's automatic mask (OpenPose + human parsing) covers a top only down to the
waistband of whatever the shopper is wearing, so long tops, kurtis and frocks come
out "tucked in". For those we draw the mask ourselves from body keypoints: torso and
arms like the automatic mask, plus the area from the hips down to where the hem falls.

Keypoints come from MediaPipe Pose (CPU, ~9 MB model, downloaded on first use). If it
isn't installed or finds no person, callers fall back to the automatic mask.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from app.services.garments import LengthSpec

log = logging.getLogger(__name__)

POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_full/float16/latest/pose_landmarker_full.task"
)

# MediaPipe Pose landmark indices.
NOSE, L_EAR, R_EAR, MOUTH_L, MOUTH_R = 0, 7, 8, 9, 10
L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE = 23, 24, 25, 26, 27, 28
_NEEDED = (NOSE, L_EAR, R_EAR, MOUTH_L, MOUTH_R, L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)


@dataclass(frozen=True)
class Pose:
    """Keypoints in pixels of the image they were detected on."""

    points: dict[int, tuple[float, float]]
    visibility: dict[int, float]

    def p(self, i: int) -> tuple[float, float]:
        return self.points[i]

    def mid(self, a: int, b: int) -> tuple[float, float]:
        (ax, ay), (bx, by) = self.points[a], self.points[b]
        return (ax + bx) / 2, (ay + by) / 2

    def seen(self, *ids: int, threshold: float = 0.5) -> bool:
        return all(self.visibility.get(i, 0) >= threshold for i in ids)


class PoseDetector:
    """Thread-safe, lazily loaded MediaPipe pose landmarker."""

    def __init__(self, model_path: Path, model_url: str = POSE_MODEL_URL):
        self.model_path = Path(model_path)
        self.model_url = model_url
        self._landmarker = None
        self._unavailable = False
        self._lock = threading.Lock()

    def _load(self):
        if self._landmarker is not None or self._unavailable:
            return self._landmarker
        try:
            import mediapipe  # noqa: F401
            from mediapipe.tasks.python import BaseOptions
            from mediapipe.tasks.python.vision import PoseLandmarker, PoseLandmarkerOptions, RunningMode
        except ImportError:
            log.warning("mediapipe is not installed: long tops and dresses will use the automatic mask")
            self._unavailable = True
            return None
        try:
            if not self.model_path.exists():
                log.info("Downloading pose model to %s", self.model_path)
                self.model_path.parent.mkdir(parents=True, exist_ok=True)
                resp = httpx.get(self.model_url, timeout=60, follow_redirects=True)
                resp.raise_for_status()
                tmp = self.model_path.with_suffix(".part")
                tmp.write_bytes(resp.content)
                tmp.replace(self.model_path)
            opts = PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=RunningMode.IMAGE,
                num_poses=1,
            )
            self._landmarker = PoseLandmarker.create_from_options(opts)
        except Exception:
            log.warning("Could not load the pose model; using the automatic mask", exc_info=True)
            self._unavailable = True
        return self._landmarker

    def detect(self, img: Image.Image) -> Pose | None:
        with self._lock:
            landmarker = self._load()
            if landmarker is None:
                return None
            import mediapipe as mp
            import numpy as np

            rgb = np.ascontiguousarray(np.asarray(img.convert("RGB")))
            try:
                result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
            except Exception:
                log.warning("Pose detection failed", exc_info=True)
                return None
        if not result.pose_landmarks:
            return None
        lms = result.pose_landmarks[0]
        w, h = img.size
        pose = Pose(
            points={i: (lm.x * w, lm.y * h) for i, lm in enumerate(lms)},
            visibility={i: float(lm.visibility or 0) for i, lm in enumerate(lms)},
        )
        return pose if pose.seen(*_NEEDED) else None




def _skin(image: Image.Image) -> Image.Image:
    """L mask of skin-coloured pixels (classic YCbCr range), lightly cleaned up."""
    _, cb, cr = image.convert("YCbCr").split()
    cb_ok = cb.point(lambda v: 255 if 77 <= v <= 127 else 0)
    cr_ok = cr.point(lambda v: 255 if 133 <= v <= 173 else 0)
    skin = ImageChops.multiply(cb_ok, cr_ok)
    return skin.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(7))


def long_garment_mask(
    size: tuple[int, int], pose: Pose, length: LengthSpec, image: Image.Image | None = None
) -> Image.Image | None:
    """L mask (255 = garment) for a top/dress whose hem falls at `length`: `fraction` of the
    way from body point `body_from` to `body_to`, `flare` times the hip width at the hem
    (all from the backend's garment_lengths table).

    Covers torso and arms (so old sleeves and necklines are replaced) and everything
    from the hips down to the hem, flaring for dresses. Head, neck and hands are left
    out (with `image`, only the skin of the hands, not what's around them).
    Returns None if the keypoints needed for this length aren't visible.
    """
    levels_known = ("hip", "knee", "ankle")
    if (not length.needs_drawn_mask or length.body_from not in levels_known
            or length.body_to not in levels_known or length.fraction is None or length.flare is None):
        return None
    w, h = size
    lsh, rsh = pose.p(L_SHOULDER), pose.p(R_SHOULDER)
    lhip, rhip = pose.p(L_HIP), pose.p(R_HIP)
    sh_x, sh_y = pose.mid(L_SHOULDER, R_SHOULDER)
    hip_x, hip_y = pose.mid(L_HIP, R_HIP)
    sw = abs(lsh[0] - rsh[0])  # shoulder width
    if sw < 10 or hip_y <= sh_y:
        return None

    torso = hip_y - sh_y
    levels = {"hip": hip_y}
    if pose.seen(L_KNEE, R_KNEE, threshold=0.3):
        levels["knee"] = pose.mid(L_KNEE, R_KNEE)[1]
    else:
        levels["knee"] = hip_y + 0.95 * torso  # typical proportions when the knees are cut off
    if pose.seen(L_ANKLE, R_ANKLE, threshold=0.3):
        levels["ankle"] = pose.mid(L_ANKLE, R_ANKLE)[1]
    else:
        levels["ankle"] = levels["knee"] + 0.95 * torso

    start, end, frac, flare = length.body_from, length.body_to, length.fraction, length.flare
    hem_y = min(levels[start] + frac * (levels[end] - levels[start]), h - 1)

    # Body half-widths. MediaPipe's hip points are the joints, inside the body outline.
    half_sh = sw / 2 + 0.14 * sw
    half_hip = max(abs(lhip[0] - rhip[0]) / 2 * 1.75, 0.5 * sw)
    half_hem = half_hip * flare

    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    top = sh_y - 0.1 * sw  # straps / neckline area between the shoulders
    d.polygon(
        [
            (sh_x - half_sh * 0.55, top), (sh_x + half_sh * 0.55, top),
            (sh_x + half_sh, sh_y), (hip_x + half_hip, hip_y), (hip_x + half_hem, hem_y),
            (hip_x - half_hem, hem_y), (hip_x - half_hip, hip_y), (sh_x - half_sh, sh_y),
        ],
        fill=255,
    )
    # Arms down to the wrists, wide enough to cover whatever sleeves the photo has.
    # Wide enough to also cover loose or bell sleeves in the photo.
    arm_w = max(int(0.46 * sw), 6)
    hands: list[tuple[float, float]] = []
    for shoulder, elbow, wrist in ((L_SHOULDER, L_ELBOW, L_WRIST), (R_SHOULDER, R_ELBOW, R_WRIST)):
        if pose.seen(elbow, threshold=0.3):
            pts = [pose.p(shoulder), pose.p(elbow)]
            if pose.seen(wrist, threshold=0.3):
                pts.append(pose.p(wrist))
            d.line(pts, fill=255, width=arm_w, joint="curve")
            for x, y in pts[:-1]:
                d.ellipse((x - arm_w / 2, y - arm_w / 2, x + arm_w / 2, y + arm_w / 2), fill=255)
            if len(pts) == 3:
                hands.append(pts[-1])

    # Keep the hands (they often hang over a frock's skirt). Only skin inside the hand zone
    # is kept, so the old pants around the hand are still replaced by the garment.
    if hands:
        zone = Image.new("L", size, 0)
        zd = ImageDraw.Draw(zone)
        for x, y in hands:
            r = 0.2 * sw
            zd.ellipse((x - r, y - r * 0.5, x + r, y + r * 2.6), fill=255)
        keep = zone if image is None else ImageChops.multiply(zone, _skin(image))
        mask = ImageChops.subtract(mask, keep)
        d = ImageDraw.Draw(mask)

    # Keep the head and neck: everything above the chin, and a neck column below it.
    nose_x, nose_y = pose.p(NOSE)
    mouth_y = pose.mid(MOUTH_L, MOUTH_R)[1]
    chin_y = mouth_y + 1.1 * max(mouth_y - nose_y, 1)
    ear_half = abs(pose.p(L_EAR)[0] - pose.p(R_EAR)[0]) / 2
    head_half = max(ear_half * 1.25, 0.18 * sw)
    d.rectangle((nose_x - head_half, 0, nose_x + head_half, chin_y), fill=0)
    neck_half = max(ear_half * 0.75, 0.12 * sw)
    d.rectangle((nose_x - neck_half, chin_y, nose_x + neck_half, sh_y - 0.12 * sw), fill=0)

    return mask.filter(ImageFilter.MaxFilter(5))


def _body_levels(pose: Pose, h: int) -> dict[str, float] | None:
    """Heights (y) of the hips, knees and ankles; estimated from torso length when cut off."""
    sh_y = pose.mid(L_SHOULDER, R_SHOULDER)[1]
    hip_y = pose.mid(L_HIP, R_HIP)[1]
    if hip_y <= sh_y:
        return None
    torso = hip_y - sh_y
    levels = {"shoulder": sh_y, "hip": hip_y}
    levels["knee"] = pose.mid(L_KNEE, R_KNEE)[1] if pose.seen(L_KNEE, R_KNEE, threshold=0.3) else hip_y + 0.95 * torso
    levels["ankle"] = (pose.mid(L_ANKLE, R_ANKLE)[1] if pose.seen(L_ANKLE, R_ANKLE, threshold=0.3)
                       else levels["knee"] + 0.95 * torso)
    return levels


def _keep_hands(mask: Image.Image, pose: Pose, sw: float, image: Image.Image | None) -> Image.Image:
    """Removes the forearms and hands (only skin, when `image` is given) from `mask`:
    arms hanging by the hips overlap the waistband area of bottoms."""
    zone = Image.new("L", mask.size, 0)
    zd = ImageDraw.Draw(zone)
    for elbow, wrist in ((L_ELBOW, L_WRIST), (R_ELBOW, R_WRIST)):
        if pose.seen(wrist, threshold=0.3):
            x, y = pose.p(wrist)
            r = 0.2 * sw
            zd.ellipse((x - r, y - r * 0.5, x + r, y + r * 2.6), fill=255)
            if pose.seen(elbow, threshold=0.3):
                zd.line([pose.p(elbow), (x, y)], fill=255, width=max(int(0.34 * sw), 4))
    keep = zone if image is None else ImageChops.multiply(zone, _skin(image))
    return ImageChops.subtract(mask, keep)


def lower_garment_mask(
    size: tuple[int, int], pose: Pose, length: LengthSpec, shape: str = "LEGS",
    image: Image.Image | None = None,
) -> Image.Image | None:
    """L mask (255 = garment) for bottoms: from just above the waistband down to the hem
    (`length` from the backend's garment_lengths table).

    shape LEGS (jeans, trousers, shorts): the pelvis plus each leg, generous enough to cover
    wide-leg pants in the photo. shape SKIRT: one panel flaring to `length.flare` times the
    hip width. The top, arms, hands, head and the feet below the hem are left alone.
    Returns None when the legs can't be located.
    """
    levels_known = ("hip", "knee", "ankle")
    if length.body_from not in levels_known or length.body_to not in levels_known or length.fraction is None:
        return None
    w, h = size
    sw = abs(pose.p(L_SHOULDER)[0] - pose.p(R_SHOULDER)[0])
    levels = _body_levels(pose, h)
    if sw < 10 or levels is None:
        return None
    lhip, rhip = pose.p(L_HIP), pose.p(R_HIP)
    hip_x, hip_y = pose.mid(L_HIP, R_HIP)
    torso = hip_y - levels["shoulder"]
    hip_gap = max(abs(lhip[0] - rhip[0]), 0.3 * sw)
    half_hip = max(hip_gap / 2 * 1.75, 0.5 * sw)

    waist_y = hip_y - 0.28 * torso  # a little above the waistband, so the old one is replaced
    hem_y = min(levels[length.body_from] + length.fraction * (levels[length.body_to] - levels[length.body_from]),
                h - 1)
    if hem_y <= hip_y:
        return None
    if shape != "SKIRT" and length.body_to == "ankle" and length.fraction >= 0.9:
        # Full-length pants reach the shoes, a little past the ankle joint.
        hem_y = min(levels["ankle"] + 0.1 * (levels["ankle"] - levels["knee"]), h - 1)

    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    if shape == "SKIRT":
        half_hem = half_hip * (length.flare or 1.4)
        d.polygon([(hip_x - half_hip * 0.95, waist_y), (hip_x + half_hip * 0.95, waist_y),
                   (hip_x + half_hip, hip_y), (hip_x + half_hem, hem_y),
                   (hip_x - half_hem, hem_y), (hip_x - half_hip, hip_y)], fill=255)
    else:
        crotch_y = min(hip_y + 0.3 * (levels["knee"] - hip_y), hem_y)
        hw = half_hip * 1.08
        d.polygon([(hip_x - hw * 0.95, waist_y), (hip_x + hw * 0.95, waist_y),
                   (hip_x + hw, hip_y), (hip_x + hw, crotch_y),
                   (hip_x - hw, crotch_y), (hip_x - hw, hip_y)], fill=255)
        # Each leg: hip joint -> knee -> hem, wide at the thigh, still generous at the hem.
        for hip_i, knee_i, ankle_i, side in ((L_HIP, L_KNEE, L_ANKLE, 1), (R_HIP, R_KNEE, R_ANKLE, -1)):
            hx, hy = pose.p(hip_i)
            kx = pose.p(knee_i)[0] if pose.seen(knee_i, threshold=0.3) else hx
            ax = pose.p(ankle_i)[0] if pose.seen(ankle_i, threshold=0.3) else kx
            knee_y, ankle_y = levels["knee"], levels["ankle"]
            # x of the leg's centre at a given height (straight segments between joints).
            def leg_x(y, hx=hx, kx=kx, ax=ax, hy=hy, knee_y=knee_y, ankle_y=ankle_y):
                if y <= knee_y:
                    t = (y - hy) / max(knee_y - hy, 1)
                    return hx + t * (kx - hx)
                t = (y - knee_y) / max(ankle_y - knee_y, 1)
                return kx + min(t, 1.2) * (ax - kx)
            top_half, knee_half, hem_half = 0.95 * hip_gap, 0.7 * hip_gap, 0.72 * hip_gap
            pts_out, pts_in = [], []
            for y, half in ((hip_y, top_half), (min(knee_y, hem_y), knee_half), (hem_y, hem_half)):
                cx = leg_x(y)
                pts_out.append((cx + side * half, y))
                pts_in.append((cx - side * half, y))
            d.polygon(pts_out + pts_in[::-1], fill=255)

    mask = _keep_hands(mask, pose, sw, image)
    return mask.filter(ImageFilter.MaxFilter(5))
