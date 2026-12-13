import cv2
import numpy as np

class ShaderRenderer:
    def __init__(self):
        self.mode = 1
        self.total_modes = 4
        self.frame_counter = 0
        self.frozen_shapes = []  # List of frozen persistent holograms floating in air

    def set_mode(self, mode):
        self.mode = mode

    def freeze_shape(self, quad_pts, faces_data=None, mode=None, shape_data=None, is_3d=False):
        """Freezes the current shape/prism so it stays floating in the air!"""
        if mode is None:
            mode = self.mode

        copied_shape = None
        if shape_data is not None:
            copied_shape = {
                k: (np.copy(v) if isinstance(v, np.ndarray) else (list(v) if isinstance(v, list) else v))
                for k, v in shape_data.items()
            }

        shape_entry = {
            "quad_pts": np.copy(quad_pts) if quad_pts is not None else None,
            "faces_data": {k: np.copy(v) for k, v in faces_data.items()} if faces_data is not None else None,
            "shape_data": copied_shape,
            "is_3d": is_3d,
            "mode": mode,
            "id": len(self.frozen_shapes) + 1
        }
        self.frozen_shapes.append(shape_entry)
        print(f"[Shader] Frozen shape #{shape_entry['id']} in mid-air! Total frozen shapes: {len(self.frozen_shapes)}")

    def clear_frozen_shapes(self):
        self.frozen_shapes.clear()
        print("[Shader] Cleared all frozen shapes from air.")

    def apply_full_screen_thermal(self, img_bgr):
        """Applies fast full screen thermal/psychedelic heatmap shader."""
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        thermal = cv2.applyColorMap(gray, cv2.COLORMAP_JET)
        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        hsv[:, :, 0] = (hsv[:, :, 0] + 40) % 180
        accent = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        return cv2.addWeighted(thermal, 0.75, accent, 0.25, 0)

    def generate_pattern(self, mode, width=400, height=400, frame_bgr=None):
        self.frame_counter += 1
        tex = np.zeros((height, width, 3), dtype=np.uint8)

        if mode == 1:
            # Slanted Blue/White Diagonal Stripes (vectorized)
            stripe_w = 30
            offset = (self.frame_counter * 4) % (stripe_w * 2)
            xs = np.arange(width, dtype=np.int32)[None, :]
            ys = np.arange(height, dtype=np.int32)[:, None]
            even_mask = (((xs + ys + offset) // stripe_w) % 2) == 0
            tex[even_mask] = (245, 245, 245)
            tex[~even_mask] = (220, 100, 30)

        elif mode == 2:
            # Halftone Polka Dot Color Matrix
            tex[:] = (30, 20, 50)
            dot_spacing = 24
            radius = 8 + int(3 * np.sin(self.frame_counter * 0.12))
            for y in range(dot_spacing // 2, height, dot_spacing):
                for x in range(dot_spacing // 2, width, dot_spacing):
                    c_b = int(127 + 127 * np.sin(x * 0.03 + self.frame_counter * 0.08))
                    c_g = int(127 + 127 * np.cos(y * 0.03 + self.frame_counter * 0.08))
                    cv2.circle(tex, (x, y), radius, (c_b, c_g, 240), -1, cv2.LINE_AA)

        elif mode == 3:
            # Neon Hologram Magenta/Cyan Gradient
            X, Y = np.meshgrid(np.linspace(0, 1, width), np.linspace(0, 1, height))
            phase = self.frame_counter * 0.08
            r = np.clip((np.sin(X * 3 + phase) * 0.5 + 0.5) * 255, 0, 255).astype(np.uint8)
            g = np.clip((np.cos(Y * 3 - phase) * 0.5 + 0.5) * 150, 0, 255).astype(np.uint8)
            b = np.clip((np.sin((X + Y) * 3) * 0.5 + 0.5) * 255, 0, 255).astype(np.uint8)
            tex = cv2.merge([b, g, r])

        elif mode == 4:
            # Thermal Heatmap Camera Warp
            if frame_bgr is not None:
                resized_cam = cv2.resize(frame_bgr, (width, height))
                gray = cv2.cvtColor(resized_cam, cv2.COLOR_BGR2GRAY)
                tex = cv2.applyColorMap(gray, cv2.COLORMAP_JET)
            else:
                tex[:] = (255, 0, 200)

        return tex

    def render_quad(self, frame_bgr, quad_pts, mode=None, alpha=0.85):
        if quad_pts is None or len(quad_pts) != 4:
            return frame_bgr

        if mode is None:
            mode = self.mode

        h_frame, w_frame, _ = frame_bgr.shape
        tex_w, tex_h = 300, 300

        src_pts = np.array([[0, 0], [tex_w - 1, 0], [tex_w - 1, tex_h - 1], [0, tex_h - 1]], dtype=np.float32)
        dst_pts = quad_pts.astype(np.float32)

        matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
        tex_img = self.generate_pattern(mode, tex_w, tex_h, frame_bgr=frame_bgr)
        warped_tex = cv2.warpPerspective(tex_img, matrix, (w_frame, h_frame), flags=cv2.INTER_LINEAR)

        mask = np.zeros((h_frame, w_frame), dtype=np.uint8)
        cv2.fillConvexPoly(mask, dst_pts.astype(np.int32), 255, lineType=cv2.LINE_AA)

        inv_mask = cv2.bitwise_not(mask)
        bg = cv2.bitwise_and(frame_bgr, frame_bgr, mask=inv_mask)
        fg = cv2.bitwise_and(warped_tex, warped_tex, mask=mask)
        return cv2.add(bg, cv2.addWeighted(fg, alpha, cv2.bitwise_and(frame_bgr, frame_bgr, mask=mask), 1 - alpha, 0))

    def render_3d_prism(self, frame_bgr, faces_data, mode=None):
        """Renders 28s Double-Hand Bunch 3D Holographic Prism Box faces!"""
        if faces_data is None:
            return frame_bgr

        output = frame_bgr.copy()
        # Render faces with alternating patterns for 3D hologram effect
        if "top" in faces_data:
            output = self.render_quad(output, faces_data["top"], mode=1, alpha=0.9)
        if "side" in faces_data:
            output = self.render_quad(output, faces_data["side"], mode=2, alpha=0.95)
        if "front" in faces_data:
            output = self.render_quad(output, faces_data["front"], mode=4 if mode is None else mode, alpha=0.85)

        return output

    def render_polygon_shape(self, frame_bgr, contour_pts, mode=None, alpha=0.85):
        """Renders any closed polygon shape (Circle, Heart, etc.) filled with the active shader."""
        if contour_pts is None or len(contour_pts) < 3:
            return frame_bgr

        if mode is None:
            mode = self.mode

        h_frame, w_frame, _ = frame_bgr.shape
        pts = contour_pts.astype(np.int32)
        x, y, bw, bh = cv2.boundingRect(pts)

        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(w_frame, x + bw)
        y1 = min(h_frame, y + bh)
        roi_w = x1 - x0
        roi_h = y1 - y0
        if roi_w <= 1 or roi_h <= 1:
            return frame_bgr

        tex_img = self.generate_pattern(mode, max(bw, 16), max(bh, 16), frame_bgr=frame_bgr)
        if tex_img.shape[1] != bw or tex_img.shape[0] != bh:
            tex_img = cv2.resize(tex_img, (max(bw, 1), max(bh, 1)), interpolation=cv2.INTER_LINEAR)

        tx0 = x0 - x
        ty0 = y0 - y
        tex_roi = tex_img[ty0:ty0 + roi_h, tx0:tx0 + roi_w]

        local_pts = pts - np.array([x0, y0], dtype=np.int32)
        roi_mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
        cv2.fillPoly(roi_mask, [local_pts.reshape((-1, 1, 2))], 255, lineType=cv2.LINE_AA)

        output = frame_bgr.copy()
        frame_roi = output[y0:y1, x0:x1]
        blended = cv2.addWeighted(tex_roi, alpha, frame_roi, 1.0 - alpha, 0)
        mask_bool = roi_mask > 0
        frame_roi[mask_bool] = blended[mask_bool]
        return output

    def render_shape(self, frame_bgr, shape_data, mode=None, alpha=0.85):
        """Dispatches 2D shader rendering for Circle, Heart, or Quad shapes."""
        if shape_data is None:
            return frame_bgr
        stype = shape_data.get("type")
        pts = shape_data.get("points")
        if stype == "quad":
            return self.render_quad(frame_bgr, pts, mode=mode, alpha=alpha)
        return self.render_polygon_shape(frame_bgr, pts, mode=mode, alpha=alpha)

    def render_3d_shape(self, frame_bgr, shape_data, mode=None):
        """Renders 3D extruded hologram for Circle ('O') and Heart shapes."""
        if shape_data is None or shape_data.get("points") is None:
            return frame_bgr

        if mode is None:
            mode = self.mode

        front_pts = shape_data["points"].astype(np.int32)
        dx = int(shape_data.get("depth_dx", 24))
        dy = int(shape_data.get("depth_dy", -24))
        back_pts = front_pts + np.array([dx, dy], dtype=np.int32)

        # Back face
        output = self.render_polygon_shape(frame_bgr, back_pts, mode=1 if mode != 1 else 3, alpha=0.55)

        # Extruded side wall bands sampled along contour
        n = len(front_pts)
        step = max(1, n // 18)
        side_overlay = output.copy()
        for i in range(0, n, step):
            ni = (i + step) % n
            band = np.array([front_pts[i], front_pts[ni], back_pts[ni], back_pts[i]], dtype=np.int32)
            cv2.fillConvexPoly(side_overlay, band, (220, 180, 60) if shape_data.get("type") == "circle" else (180, 70, 255), lineType=cv2.LINE_AA)
        output = cv2.addWeighted(side_overlay, 0.28, output, 0.72, 0)

        # Front face
        output = self.render_polygon_shape(output, front_pts, mode=mode, alpha=0.85)
        return output

    def render_all_frozen_shapes(self, frame_bgr):
        """Renders all persistent shapes left floating in mid-air!"""
        output = frame_bgr.copy()
        for shape in self.frozen_shapes:
            sdata = shape.get("shape_data")
            if sdata is not None and sdata.get("type") in ("circle", "heart"):
                if shape.get("is_3d"):
                    output = self.render_3d_shape(output, sdata, mode=shape["mode"])
                else:
                    output = self.render_shape(output, sdata, mode=shape["mode"])
            elif shape["faces_data"] is not None:
                output = self.render_3d_prism(output, shape["faces_data"], mode=shape["mode"])
            elif shape["quad_pts"] is not None:
                output = self.render_quad(output, shape["quad_pts"], mode=shape["mode"])
        return output
