import os
import urllib.request
import threading
import time
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"

class GestureDetector:
    """
    Real-time Hand Gesture Detector for:
    1. Finger Snap: Pinch & fast release of Thumb + Middle/Index finger -> Cycles Shader Mode
    2. Hand Clap: 2 Hands coming together -> Toggles 2D / 3D Shape Mode
    3. Hand Wave: Open hand moving side-to-side -> Removes / Toggles HUD Coordinate Numbers
    """
    def __init__(self):
        self.snap_pinched = {}
        self.last_snap_time = 0.0

        self.clap_contact = False
        self.last_clap_time = 0.0

        self.wave_history = []
        self.last_wave_time = 0.0

    def update(self, hands_data, orig_w=640, orig_h=360):
        now = time.time()
        snap_detected = False
        clap_detected = False
        wave_detected = False

        if not hands_data:
            self.snap_pinched.clear()
            self.clap_contact = False
            return {"snap": False, "clap": False, "wave": False}

        # ----------------------------------------------------
        # 1. FINGER SNAP GESTURE DETECTION
        # ----------------------------------------------------
        if now - self.last_snap_time > 0.5:
            for idx, hand in enumerate(hands_data):
                lm = hand["landmarks"]
                p_wrist = np.array(lm[0][:2], dtype=np.float32)
                p_thumb = np.array(lm[4][:2], dtype=np.float32)
                p_index = np.array(lm[8][:2], dtype=np.float32)
                p_middle_mcp = np.array(lm[9][:2], dtype=np.float32)
                p_middle = np.array(lm[12][:2], dtype=np.float32)

                h_size = max(20.0, float(np.linalg.norm(p_wrist - p_middle_mcp)))
                d_tm = float(np.linalg.norm(p_thumb - p_middle)) / h_size
                d_ti = float(np.linalg.norm(p_thumb - p_index)) / h_size

                min_dist = min(d_tm, d_ti)

                if min_dist < 0.45:
                    self.snap_pinched[idx] = now
                elif idx in self.snap_pinched:
                    time_since_pinch = now - self.snap_pinched[idx]
                    if time_since_pinch < 0.4 and min_dist > 0.65:
                        snap_detected = True
                        self.last_snap_time = now
                        self.snap_pinched.clear()
                        break
                    elif time_since_pinch >= 0.4:
                        del self.snap_pinched[idx]

        # ----------------------------------------------------
        # 2. HAND CLAP GESTURE DETECTION (2D <-> 3D Toggle)
        # ----------------------------------------------------
        if len(hands_data) >= 2:
            hl = hands_data[0]["landmarks"]
            hr = hands_data[1]["landmarks"]

            wl, wr = np.array(hl[0][:2], dtype=np.float32), np.array(hr[0][:2], dtype=np.float32)
            pl, pr = np.array(hl[9][:2], dtype=np.float32), np.array(hr[9][:2], dtype=np.float32)

            h_size_l = max(20.0, float(np.linalg.norm(wl - pl)))
            h_size_r = max(20.0, float(np.linalg.norm(wr - pr)))
            avg_h_size = (h_size_l + h_size_r) / 2.0

            d_wrist = float(np.linalg.norm(wl - wr)) / avg_h_size
            d_palm = float(np.linalg.norm(pl - pr)) / avg_h_size

            min_hand_dist = min(d_wrist, d_palm)

            if min_hand_dist < 0.9:
                if not self.clap_contact and (now - self.last_clap_time > 0.7):
                    self.clap_contact = True
                    clap_detected = True
                    self.last_clap_time = now
            elif min_hand_dist > 1.2:
                self.clap_contact = False
        else:
            self.clap_contact = False

        # ----------------------------------------------------
        # 3. HAND WAVE GESTURE DETECTION
        # ----------------------------------------------------
        if now - self.last_wave_time > 0.8:
            primary_hand = hands_data[0]["landmarks"]
            p_wrist = np.array(primary_hand[0][:2], dtype=np.float32)
            p_middle_mcp = np.array(primary_hand[9][:2], dtype=np.float32)
            h_size = max(20.0, float(np.linalg.norm(p_wrist - p_middle_mcp)))

            tips = [primary_hand[8][:2], primary_hand[12][:2], primary_hand[16][:2], primary_hand[20][:2]]
            avg_tip_dist = float(np.mean([np.linalg.norm(np.array(t, dtype=np.float32) - p_wrist) for t in tips])) / h_size

            if avg_tip_dist > 1.2:  # Open hand posture
                palm_x = float(p_middle_mcp[0])
                self.wave_history.append((now, palm_x))

                self.wave_history = [item for item in self.wave_history if now - item[0] <= 0.75]

                if len(self.wave_history) >= 5:
                    dxs = []
                    for i in range(1, len(self.wave_history)):
                        dt = self.wave_history[i][0] - self.wave_history[i-1][0]
                        if dt > 0:
                            dx = self.wave_history[i][1] - self.wave_history[i-1][1]
                            if abs(dx) > 10.0:
                                dxs.append(dx)

                    flips = 0
                    for i in range(1, len(dxs)):
                        if (dxs[i] > 0 and dxs[i-1] < 0) or (dxs[i] < 0 and dxs[i-1] > 0):
                            flips += 1

                    if flips >= 2:
                        wave_detected = True
                        self.last_wave_time = now
                        self.wave_history.clear()

        return {
            "snap": snap_detected,
            "clap": clap_detected,
            "wave": wave_detected
        }


class AsyncHandTracker:
    """
    High-performance Threaded Hand Tracker that runs MediaPipe Landmarker
    asynchronously in a background thread to maintain 60+ FPS buttery smooth UI rendering.
    """
    def __init__(self, model_dir=None, num_hands=2, min_detection_confidence=0.5):
        if model_dir is None:
            model_dir = os.path.dirname(os.path.abspath(__file__))
        self.model_path = os.path.join(model_dir, "hand_landmarker.task")

        if not os.path.exists(self.model_path):
            print("[AsyncHandTracker] Downloading model...")
            urllib.request.urlretrieve(MODEL_URL, self.model_path)

        base_options = python.BaseOptions(model_asset_path=self.model_path)
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_detection_confidence
        )
        self.detector = vision.HandLandmarker.create_from_options(options)

        # Threading & Gesture State
        self.gesture_detector = GestureDetector()
        self.latest_frame = None
        self.latest_timestamp_ms = 0
        self.latest_hands_data = []
        self.latest_quad_pts = None
        self.latest_faces_data = None
        self.latest_shape_data = None
        self.latest_gestures = {"snap": False, "clap": False, "wave": False}
        self.lock = threading.Lock()
        self.running = True
        self.frame_event = threading.Event()

        self.prev_quad = None
        self.prev_faces = None
        self.prev_circle = None
        self.prev_heart = None
        self.active_shape_type = "quad"

        # Start worker thread
        self.thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.thread.start()

    def process_frame_async(self, frame_bgr, timestamp_ms):
        """Passes new frame to background thread for tracking without blocking main UI."""
        with self.lock:
            # Downscale frame for fast inference
            self.latest_frame = cv2.resize(frame_bgr, (640, 360))
            self.orig_size = (frame_bgr.shape[1], frame_bgr.shape[0])
            self.latest_timestamp_ms = timestamp_ms
        self.frame_event.set()

    def get_latest_results(self):
        """Returns non-blocking latest hand tracking results, shapes & gestures."""
        with self.lock:
            return (
                self.latest_hands_data,
                self.latest_quad_pts,
                self.latest_faces_data,
                self.latest_gestures,
                self.latest_shape_data,
            )

    def _worker_loop(self):
        while self.running:
            self.frame_event.wait(timeout=0.05)
            self.frame_event.clear()

            with self.lock:
                frame_small = self.latest_frame
                ts = self.latest_timestamp_ms
                orig_w, orig_h = getattr(self, 'orig_size', (640, 360))

            if frame_small is None:
                continue

            rgb = cv2.cvtColor(frame_small, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            try:
                res = self.detector.detect_for_video(mp_image, ts)
            except Exception:
                continue

            hands_data = []
            if res.hand_landmarks:
                for idx, landmarks in enumerate(res.hand_landmarks):
                    label = "Hand"
                    if res.handedness and idx < len(res.handedness):
                        label = res.handedness[idx][0].category_name

                    pixel_pts = []
                    for lm in landmarks:
                        px = int(lm.x * orig_w)
                        py = int(lm.y * orig_h)
                        pixel_pts.append((px, py, lm.z))

                    hands_data.append({
                        "label": label,
                        "landmarks": pixel_pts,
                        "raw": landmarks
                    })

            quad_pts, faces_data, shape_data = self._extract_shapes(hands_data, orig_w, orig_h)
            gestures = self.gesture_detector.update(hands_data, orig_w, orig_h)

            with self.lock:
                self.latest_hands_data = hands_data
                self.latest_quad_pts = quad_pts
                self.latest_faces_data = faces_data
                self.latest_shape_data = shape_data
                self.latest_gestures = gestures

    @staticmethod
    def _build_circle_contour(cx, cy, radius, num_pts=64):
        angles = np.linspace(0.0, 2.0 * np.pi, num_pts, endpoint=False)
        pts = np.stack([cx + radius * np.cos(angles), cy + radius * np.sin(angles)], axis=1)
        return np.round(pts).astype(np.int32)

    @staticmethod
    def _build_heart_contour(cx, cy, scale, num_pts=72):
        t = np.linspace(0.0, 2.0 * np.pi, num_pts, endpoint=False)
        x = (16.0 * (np.sin(t) ** 3)) / 16.0
        y = -(13.0 * np.cos(t) - 5.0 * np.cos(2.0 * t) - 2.0 * np.cos(3.0 * t) - np.cos(4.0 * t)) / 16.0
        pts = np.stack([cx + scale * x, cy + scale * y], axis=1)
        return np.round(pts).astype(np.int32)

    def _detect_single_hand_shape(self, lm):
        """Detects 1-hand Finger Heart or 1-hand 'O' Circle from a single hand's landmarks."""
        p0 = np.array(lm[0][:2], dtype=np.float32)
        p2 = np.array(lm[2][:2], dtype=np.float32)
        p3 = np.array(lm[3][:2], dtype=np.float32)
        p4 = np.array(lm[4][:2], dtype=np.float32)
        p5 = np.array(lm[5][:2], dtype=np.float32)
        p6 = np.array(lm[6][:2], dtype=np.float32)
        p7 = np.array(lm[7][:2], dtype=np.float32)
        p8 = np.array(lm[8][:2], dtype=np.float32)
        p9 = np.array(lm[9][:2], dtype=np.float32)
        p12 = np.array(lm[12][:2], dtype=np.float32)
        p16 = np.array(lm[16][:2], dtype=np.float32)
        p20 = np.array(lm[20][:2], dtype=np.float32)

        h_size = max(20.0, float(np.linalg.norm(p0 - p9)))
        d_ti = float(np.linalg.norm(p4 - p8)) / h_size
        d_loop = float(np.linalg.norm(p3 - p6)) / h_size
        d_dip_ip = float(np.linalg.norm(p3 - p7)) / h_size
        d_idx = float(np.linalg.norm(p8 - p0)) / h_size
        d_mid = float(np.linalg.norm(p12 - p0)) / h_size
        d_ring = float(np.linalg.norm(p16 - p0)) / h_size
        d_pinky = float(np.linalg.norm(p20 - p0)) / h_size

        ti_thresh = 0.50 if self.active_shape_type in ("circle", "heart") else 0.42

        if d_ti < ti_thresh and d_idx > 0.80:
            # 1-Hand Finger Heart: middle/ring/pinky curled, thumb & index raised and crossed or tightly pinched
            others_curled = (d_mid < 1.32 and d_ring < 1.22 and d_pinky < 1.15)
            tips_up = (p8[1] < p5[1] + 0.12 * h_size) and (p4[1] < p2[1] + 0.12 * h_size)
            crossed = ((p4[0] - p8[0]) * (p2[0] - p5[0])) <= 0.03 * (h_size ** 2)

            if others_curled and tips_up and (crossed or d_dip_ip < 0.26 or d_loop < 0.30):
                cx = float(0.5 * (p4[0] + p8[0]))
                bot_y = float(max(p4[1], p8[1]) + 0.08 * h_size)
                scale = max(28.0, 0.48 * h_size)
                cy = bot_y - 1.0625 * scale
                return {
                    "type": "heart",
                    "cx": cx,
                    "cy": cy,
                    "scale": scale,
                    "anchors": [(int(p4[0]), int(p4[1])), (int(p8[0]), int(p8[1])), (int(cx), int(cy - 0.3125 * scale))],
                }

            # 1-Hand 'O' Circle: thumb + index tips meet while forming an open circular loop
            loop_thresh = 0.20 if self.active_shape_type == "circle" else 0.25
            if d_loop >= loop_thresh:
                loop_pts = np.array([p2, p3, p4, p8, p7, p6, p5], dtype=np.float32)
                center = np.mean(loop_pts, axis=0)
                radius = max(24.0, float(np.mean(np.linalg.norm(loop_pts - center, axis=1))) * 1.08)
                return {
                    "type": "circle",
                    "cx": float(center[0]),
                    "cy": float(center[1]),
                    "radius": radius,
                    "anchors": [(int(p4[0]), int(p4[1])), (int(p8[0]), int(p8[1])), (int(p6[0]), int(p6[1])), (int(p3[0]), int(p3[1]))],
                }

        return None

    def _detect_two_hand_shape(self, hl, hr):
        """Detects 2-hand Heart or 2-hand 'O' Circle formed across both hands."""
        w_l, m_l = np.array(hl[0][:2], dtype=np.float32), np.array(hl[9][:2], dtype=np.float32)
        w_r, m_r = np.array(hr[0][:2], dtype=np.float32), np.array(hr[9][:2], dtype=np.float32)
        avg_h_size = max(20.0, 0.5 * (float(np.linalg.norm(w_l - m_l)) + float(np.linalg.norm(w_r - m_r))))

        l_idx_tip, r_idx_tip = np.array(hl[8][:2], dtype=np.float32), np.array(hr[8][:2], dtype=np.float32)
        l_mid_tip, r_mid_tip = np.array(hl[12][:2], dtype=np.float32), np.array(hr[12][:2], dtype=np.float32)

        d_idx_top = float(np.linalg.norm(l_idx_tip - r_idx_tip)) / avg_h_size
        d_mid_top = float(np.linalg.norm(l_mid_tip - r_mid_tip)) / avg_h_size

        if d_idx_top <= d_mid_top * 1.15:
            l_top, r_top = l_idx_tip, r_idx_tip
            l_arch_y = float(min(hl[6][1], hl[7][1]))
            r_arch_y = float(min(hr[6][1], hr[7][1]))
            l_outer_x, r_outer_x = float(hl[6][0]), float(hr[6][0])
            d_top = d_idx_top
        else:
            l_top, r_top = l_mid_tip, r_mid_tip
            l_arch_y = float(min(hl[10][1], hl[11][1]))
            r_arch_y = float(min(hr[10][1], hr[11][1]))
            l_outer_x, r_outer_x = float(hl[10][0]), float(hr[10][0])
            d_top = d_mid_top

        l_thumb, r_thumb = np.array(hl[4][:2], dtype=np.float32), np.array(hr[4][:2], dtype=np.float32)
        d_thumbs = float(np.linalg.norm(l_thumb - r_thumb)) / avg_h_size
        d_wrists = float(np.linalg.norm(w_l - w_r)) / avg_h_size

        span_knuckles = float(np.linalg.norm(np.array(hl[5][:2]) - np.array(hr[5][:2]))) / avg_h_size
        span_pips = float(np.linalg.norm(np.array(hl[6][:2]) - np.array(hr[6][:2]))) / avg_h_size
        horiz_span = max(span_knuckles, span_pips)

        top_thresh = 0.85 if self.active_shape_type in ("circle", "heart") else 0.72
        bot_thresh = 0.90 if self.active_shape_type in ("circle", "heart") else 0.76
        wrist_thresh = 1.10 if self.active_shape_type == "heart" else 0.95

        if d_top < top_thresh and horiz_span > 0.55:
            mid_top = 0.5 * (l_top + r_top)
            avg_arch_y = 0.5 * (l_arch_y + r_arch_y)
            cleft_depth = (float(mid_top[1]) - avg_arch_y) / avg_h_size

            # Heart check: top fingers dip into cleft below finger arches, bottom thumbs or wrists meet below
            has_heart_bottom = (d_thumbs < bot_thresh) or (d_wrists < wrist_thresh)
            cleft_thresh = 0.00 if self.active_shape_type == "heart" else 0.04
            if has_heart_bottom:
                bot_pt = 0.5 * (l_thumb + r_thumb) if d_thumbs <= d_wrists else 0.5 * (w_l + w_r)
                vert_span = (float(bot_pt[1]) - avg_arch_y) / avg_h_size
                if vert_span > 0.40 and cleft_depth > cleft_thresh:
                    cx = float(0.5 * (mid_top[0] + bot_pt[0]))
                    height_px = max(44.0, float(bot_pt[1]) - avg_arch_y)
                    width_px = max(44.0, abs(r_outer_x - l_outer_x))
                    scale = 0.5 * (height_px / 1.81 + width_px / 2.0)
                    cy = float(bot_pt[1]) - 1.0625 * scale
                    return {
                        "type": "heart",
                        "cx": cx,
                        "cy": cy,
                        "scale": scale,
                        "anchors": [
                            (int(l_outer_x), int(l_arch_y)),
                            (int(r_outer_x), int(r_arch_y)),
                            (int(mid_top[0]), int(mid_top[1])),
                            (int(bot_pt[0]), int(bot_pt[1])),
                        ],
                    }

            # Circle ('O') check: top tips & bottom thumbs meet in a rounded arch without a downward cleft
            if d_thumbs < bot_thresh:
                bot_pt = 0.5 * (l_thumb + r_thumb)
                vert_span = (float(bot_pt[1]) - float(mid_top[1])) / avg_h_size
                if vert_span > 0.45:
                    cx = float(0.5 * (mid_top[0] + bot_pt[0]))
                    cy = float(0.5 * (mid_top[1] + bot_pt[1]))
                    vert_r = 0.5 * max(32.0, float(bot_pt[1]) - float(mid_top[1]))
                    horiz_r = 0.5 * max(32.0, abs(float(hr[5][0]) - float(hl[5][0])))
                    radius = 0.5 * (vert_r + horiz_r)
                    return {
                        "type": "circle",
                        "cx": cx,
                        "cy": cy,
                        "radius": radius,
                        "anchors": [
                            (int(mid_top[0]), int(mid_top[1])),
                            (int(bot_pt[0]), int(bot_pt[1])),
                            (int(hl[5][0]), int(hl[5][1])),
                            (int(hr[5][0]), int(hr[5][1])),
                        ],
                    }

        return None

    def _extract_shapes(self, hands_data, w, h):
        """
        Extracts Quad, 3D Double-Hand Bunch Prism Box, Circle ('O'), and Heart shapes.
        """
        quad_pts = None
        faces_data = None
        raw_special = None

        if len(hands_data) >= 2:
            sorted_hands = sorted(hands_data, key=lambda hd: hd["landmarks"][0][0])
            hl, hr = sorted_hands[0]["landmarks"], sorted_hands[1]["landmarks"]

            raw_special = self._detect_two_hand_shape(hl, hr)
            if raw_special is None:
                # Fallback: check if one hand is actively forming a single-hand O or finger heart
                raw_special = self._detect_single_hand_shape(hl) or self._detect_single_hand_shape(hr)

            l_index, l_thumb = hl[8][:2], hl[4][:2]
            r_index, r_thumb = hr[8][:2], hr[4][:2]

            # Primary Quad
            raw_quad = np.array([l_index, r_index, r_thumb, l_thumb], dtype=np.float32)
            quad_pts = raw_quad

            # 28s Double-Hand Bunch 3D Holographic Box/Prism
            front_face = np.array([l_index, r_index, r_thumb, l_thumb], dtype=np.float32)

            depth_dx = int((r_index[0] - l_index[0]) * 0.25)
            depth_dy = -int(h * 0.18)

            top_face = np.array([
                [l_index[0] + depth_dx, l_index[1] + depth_dy],
                [r_index[0] + depth_dx, r_index[1] + depth_dy],
                r_index,
                l_index
            ], dtype=np.float32)

            side_face = np.array([
                r_index,
                [r_index[0] + depth_dx, r_index[1] + depth_dy],
                [r_thumb[0] + depth_dx, r_thumb[1] + depth_dy],
                r_thumb
            ], dtype=np.float32)

            faces_data = {
                "front": front_face.astype(np.int32),
                "top": top_face.astype(np.int32),
                "side": side_face.astype(np.int32)
            }

        elif len(hands_data) == 1:
            lm = hands_data[0]["landmarks"]
            raw_special = self._detect_single_hand_shape(lm)

            p_index = np.array(lm[8][:2], dtype=np.float32)  # Index Fingertip (8)
            p_thumb = np.array(lm[4][:2], dtype=np.float32)  # Thumb Tip (4)

            # Shape strictly controlled by Thumb Tip and Index Fingertip
            top_right = np.array([p_thumb[0], p_index[1]], dtype=np.float32)
            bottom_left = np.array([p_index[0], p_thumb[1]], dtype=np.float32)

            raw_quad = np.array([p_index, top_right, p_thumb, bottom_left], dtype=np.float32)
            quad_pts = raw_quad

            # 3D Holographic Prism Box for single hand anchored between Index Tip & Thumb Tip
            depth_dx = int((p_thumb[0] - p_index[0]) * 0.25)
            depth_dy = -int(h * 0.15)

            front_face = raw_quad
            top_face = np.array([
                [p_index[0] + depth_dx, p_index[1] + depth_dy],
                [top_right[0] + depth_dx, top_right[1] + depth_dy],
                top_right,
                p_index
            ], dtype=np.float32)

            side_face = np.array([
                top_right,
                [top_right[0] + depth_dx, top_right[1] + depth_dy],
                [p_thumb[0] + depth_dx, p_thumb[1] + depth_dy],
                p_thumb
            ], dtype=np.float32)

            faces_data = {
                "front": front_face.astype(np.int32),
                "top": top_face.astype(np.int32),
                "side": side_face.astype(np.int32)
            }
        else:
            self.prev_quad = None
            self.prev_circle = None
            self.prev_heart = None
            self.active_shape_type = "quad"
            return None, None, None

        # Smooth quad positions with Exponential Moving Average (EMA)
        if quad_pts is not None:
            if self.prev_quad is None:
                self.prev_quad = quad_pts
            else:
                alpha = 0.5
                self.prev_quad = alpha * quad_pts + (1 - alpha) * self.prev_quad
            quad_pts = self.prev_quad.astype(np.int32)

        # Build smoothed shape_data for Circle / Heart / Quad
        shape_data = None
        if raw_special is not None:
            stype = raw_special["type"]
            if stype != self.active_shape_type:
                if stype == "circle":
                    self.prev_circle = None
                elif stype == "heart":
                    self.prev_heart = None
            self.active_shape_type = stype

            alpha = 0.45
            if stype == "circle":
                curr = np.array([raw_special["cx"], raw_special["cy"], raw_special["radius"]], dtype=np.float32)
                if self.prev_circle is None:
                    self.prev_circle = curr
                else:
                    self.prev_circle = alpha * curr + (1 - alpha) * self.prev_circle
                cx, cy, rad = float(self.prev_circle[0]), float(self.prev_circle[1]), max(20.0, float(self.prev_circle[2]))
                contour = self._build_circle_contour(cx, cy, rad)
                shape_data = {
                    "type": "circle",
                    "center": (int(round(cx)), int(round(cy))),
                    "radius": int(round(rad)),
                    "points": contour,
                    "anchors": raw_special["anchors"],
                    "depth_dx": int(max(18, rad * 0.35)),
                    "depth_dy": -int(max(18, rad * 0.35)),
                }
            elif stype == "heart":
                curr = np.array([raw_special["cx"], raw_special["cy"], raw_special["scale"]], dtype=np.float32)
                if self.prev_heart is None:
                    self.prev_heart = curr
                else:
                    self.prev_heart = alpha * curr + (1 - alpha) * self.prev_heart
                cx, cy, scl = float(self.prev_heart[0]), float(self.prev_heart[1]), max(24.0, float(self.prev_heart[2]))
                contour = self._build_heart_contour(cx, cy, scl)
                shape_data = {
                    "type": "heart",
                    "center": (int(round(cx)), int(round(cy))),
                    "scale": int(round(scl)),
                    "points": contour,
                    "anchors": raw_special["anchors"],
                    "depth_dx": int(max(18, scl * 0.30)),
                    "depth_dy": -int(max(18, scl * 0.30)),
                }
        else:
            self.active_shape_type = "quad"
            self.prev_circle = None
            self.prev_heart = None
            shape_data = {
                "type": "quad",
                "points": quad_pts,
            }

        return quad_pts, faces_data, shape_data

    def stop(self):
        self.running = False
        self.frame_event.set()
        self.detector.close()
