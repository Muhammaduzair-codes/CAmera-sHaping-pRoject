import cv2
import numpy as np

class HUDRenderer:
    def __init__(self):
        self.font = cv2.FONT_HERSHEY_SIMPLEX
        self.font_scale = 0.28  # Reduced font scale (small size)
        self.color_white = (245, 245, 245)
        self.color_cyan = (255, 235, 100)
        self.color_magenta = (255, 100, 255)
        self.show_numbers = True  # Toggled via hand wave gesture

    def draw_dashed_line(self, img, pt1, pt2, color, thickness=1, dash_len=8, gap_len=6):
        dist = np.hypot(pt2[0] - pt1[0], pt2[1] - pt1[1])
        if dist == 0:
            return
        dx = (pt2[0] - pt1[0]) / dist
        dy = (pt2[1] - pt1[1]) / dist

        curr_dist = 0
        draw = True
        while curr_dist < dist:
            step = dash_len if draw else gap_len
            next_dist = min(curr_dist + step, dist)
            if draw:
                p1 = (int(pt1[0] + dx * curr_dist), int(pt1[1] + dy * curr_dist))
                p2 = (int(pt1[0] + dx * next_dist), int(pt1[1] + dy * next_dist))
                cv2.line(img, p1, p2, color, thickness, cv2.LINE_AA)
            curr_dist = next_dist
            draw = not draw

    def draw_corner_brackets(self, img, pt, size=8, color=(240, 240, 240), thickness=1):
        x, y = pt
        s = size
        cv2.line(img, (x - s, y - s), (x - s + s // 2, y - s), color, thickness)
        cv2.line(img, (x - s, y - s), (x - s, y - s + s // 2), color, thickness)
        cv2.line(img, (x + s, y - s), (x + s - s // 2, y - s), color, thickness)
        cv2.line(img, (x + s, y - s), (x + s, y - s + s // 2), color, thickness)
        cv2.line(img, (x - s, y + s), (x - s + s // 2, y + s), color, thickness)
        cv2.line(img, (x - s, y + s), (x - s, y + s - s // 2), color, thickness)
        cv2.line(img, (x + s, y + s), (x + s - s // 2, y + s), color, thickness)
        cv2.line(img, (x + s, y + s), (x + s, y + s - s // 2), color, thickness)

    def draw_coord_label(self, img, pt, text=None, color=(220, 245, 255), alpha=0.35):
        """Draws small, sleek, low-opacity translucent coordinate label. Hidden when show_numbers is False."""
        if not self.show_numbers:
            return

        x, y = pt
        if text is None:
            # Short length representation: e.g. "64,36" instead of "x:640 y:360"
            text = f"{x//10:02d},{y//10:02d}"

        # Alpha overlay blending for sleek low-opacity appearance
        overlay = img.copy()
        cv2.putText(overlay, text, (x + 6, y - 4), self.font, self.font_scale, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(overlay, text, (x + 6, y - 4), self.font, self.font_scale, color, 1, cv2.LINE_AA)
        cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)

    def draw_screen_hud(self, img):
        h, w, c = img.shape
        margin = 25
        len_b = 30

        cv2.line(img, (margin, margin), (margin + len_b, margin), self.color_white, 2)
        cv2.line(img, (margin, margin), (margin, margin + len_b), self.color_white, 2)

        cv2.line(img, (w - margin, margin), (w - margin - len_b, margin), self.color_white, 2)
        cv2.line(img, (w - margin, margin), (w - margin, margin + len_b), self.color_white, 2)

        cv2.line(img, (margin, h - margin), (margin + len_b, h - margin), self.color_white, 2)
        cv2.line(img, (margin, h - margin), (margin, h - margin - len_b), self.color_white, 2)

        cv2.line(img, (w - margin, h - margin), (w - margin - len_b, h - margin), self.color_white, 2)
        cv2.line(img, (w - margin, h - margin), (w - margin, h - margin - len_b), self.color_white, 2)

    def draw_shape_hud(self, img, shape_data, is_3d=False, frozen=False):
        """Draws sci-fi HUD wireframe, crosshairs, brackets, and labels for Circle or Heart shapes."""
        if shape_data is None or shape_data.get("points") is None:
            return

        stype = shape_data.get("type")
        pts = shape_data["points"].astype(np.int32)
        if frozen:
            outline_color = (150, 255, 150)
            accent_color = (150, 255, 150)
        elif stype == "heart":
            outline_color = (220, 130, 255)
            accent_color = (255, 120, 220)
        else:
            outline_color = (255, 245, 150)
            accent_color = self.color_cyan

        if is_3d:
            dx = int(shape_data.get("depth_dx", 24))
            dy = int(shape_data.get("depth_dy", -24))
            back_pts = pts + np.array([dx, dy], dtype=np.int32)
            cv2.polylines(img, [back_pts.reshape((-1, 1, 2))], isClosed=True, color=accent_color, thickness=1, lineType=cv2.LINE_AA)
            step = max(1, len(pts) // 8)
            for i in range(0, len(pts), step):
                self.draw_dashed_line(img, tuple(pts[i]), tuple(back_pts[i]), color=accent_color, thickness=1, dash_len=5, gap_len=5)

        cv2.polylines(img, [pts.reshape((-1, 1, 2))], isClosed=True, color=(255, 255, 255), thickness=2, lineType=cv2.LINE_AA)
        cv2.polylines(img, [pts.reshape((-1, 1, 2))], isClosed=True, color=outline_color, thickness=1, lineType=cv2.LINE_AA)

        if stype == "circle":
            cx, cy = shape_data.get("center", (int(np.mean(pts[:, 0])), int(np.mean(pts[:, 1]))))
            rad = shape_data.get("radius", 30)
            # Center crosshair
            cv2.line(img, (cx - 8, cy), (cx + 8, cy), accent_color, 1, cv2.LINE_AA)
            cv2.line(img, (cx, cy - 8), (cx, cy + 8), accent_color, 1, cv2.LINE_AA)
            self.draw_dashed_line(img, (cx, cy), (cx + rad, cy), color=accent_color, thickness=1, dash_len=4, gap_len=4)
            for bx, by in [(cx - rad, cy - rad), (cx + rad, cy - rad), (cx + rad, cy + rad), (cx - rad, cy + rad)]:
                self.draw_corner_brackets(img, (int(bx), int(by)), size=7, color=accent_color, thickness=1)
            label = "[FROZEN O]" if frozen else f"O-CIRCLE R:{rad}"
            self.draw_coord_label(img, (cx + 6, cy - 6), text=label, color=accent_color, alpha=0.55)

        elif stype == "heart":
            cx, cy = shape_data.get("center", (int(np.mean(pts[:, 0])), int(np.mean(pts[:, 1]))))
            x, y, bw, bh = cv2.boundingRect(pts)
            for bx, by in [(x, y), (x + bw, y), (x + bw, y + bh), (x, y + bh)]:
                self.draw_corner_brackets(img, (bx, by), size=7, color=accent_color, thickness=1)
            for anchor in shape_data.get("anchors", []):
                self.draw_corner_brackets(img, (int(anchor[0]), int(anchor[1])), size=6, color=(255, 255, 255), thickness=1)
            label = "[FROZEN HEART]" if frozen else "HEART-HOLO"
            self.draw_coord_label(img, (x + 4, y - 4), text=label, color=accent_color, alpha=0.55)

    def draw_hand_hud(self, img, hands_data, quad_pts=None, faces_data=None, frozen_shapes=None, shape_data=None, is_3d=False):
        h, w, c = img.shape
        all_pts = []

        # Draw frozen shapes HUD brackets & lines
        if frozen_shapes:
            for s in frozen_shapes:
                sdata = s.get("shape_data")
                if sdata is not None and sdata.get("type") in ("circle", "heart"):
                    self.draw_shape_hud(img, sdata, is_3d=bool(s.get("is_3d")), frozen=True)
                elif s["quad_pts"] is not None:
                    pts_array = s["quad_pts"].reshape((-1, 1, 2))
                    cv2.polylines(img, [pts_array], isClosed=True, color=(150, 255, 150), thickness=1, lineType=cv2.LINE_AA)
                    for pt in s["quad_pts"]:
                        self.draw_coord_label(img, (pt[0], pt[1]), text="[FROZEN]", color=(150, 255, 150), alpha=0.4)

        # Draw active hands HUD
        for hand in hands_data:
            lm = hand["landmarks"]
            for idx in [0, 4, 8, 12, 20]:
                pt = lm[idx][:2]
                all_pts.append(pt)
                self.draw_corner_brackets(img, pt, size=8, color=self.color_white)
                self.draw_coord_label(img, pt)

        if len(all_pts) >= 2:
            for i in range(len(all_pts) - 1):
                self.draw_dashed_line(img, all_pts[i], all_pts[i+1], color=(200, 200, 200), thickness=1)

        # Draw active Circle / Heart HUD if detected
        if shape_data is not None and shape_data.get("type") in ("circle", "heart"):
            self.draw_shape_hud(img, shape_data, is_3d=is_3d, frozen=False)
            return

        # Draw 3D Prism Box HUD lines
        if faces_data:
            for name, f_pts in faces_data.items():
                pts_array = f_pts.reshape((-1, 1, 2))
                cv2.polylines(img, [pts_array], isClosed=True, color=(255, 255, 255), thickness=1, lineType=cv2.LINE_AA)
                for pt in f_pts:
                    self.draw_corner_brackets(img, (pt[0], pt[1]), size=8, color=(255, 255, 255))
                    self.draw_coord_label(img, (pt[0], pt[1]))
        elif quad_pts is not None:
            pts_array = quad_pts.reshape((-1, 1, 2))
            cv2.polylines(img, [pts_array], isClosed=True, color=(255, 255, 255), thickness=2, lineType=cv2.LINE_AA)
            for pt in quad_pts:
                self.draw_corner_brackets(img, (pt[0], pt[1]), size=8, color=(255, 255, 255), thickness=2)
                self.draw_coord_label(img, (pt[0], pt[1]))
