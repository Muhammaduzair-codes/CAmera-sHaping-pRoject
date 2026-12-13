import sys
import os
import time
import cv2
import numpy as np

from hand_tracker import AsyncHandTracker
from hud_renderer import HUDRenderer
from shaders import ShaderRenderer

def main():
    print("=" * 65)
    print("  Sci-Fi Hand-Tracking AR Camera System (Ultra-Smooth Edition)")
    print("  Reference Project Replica + 3D Hologram Prism & Mid-Air Freeze")
    print("=" * 65)
    print("  Controls:")
    print("    [SPACE / R] : Freeze / Leave Shape Floating in Mid-Air!")
    print("    [C]         : Clear All Mid-Air Shapes")
    print("    [B]         : Toggle 3D Double-Hand Bunch Prism Box (28s Shape)")
    print("    [1 - 4]     : Switch Shader Modes")
    print("    [A]         : Toggle Auto-cycling Modes")
    print("    [F]         : Toggle Full-Screen Thermal Vision")
    print("    [H]         : Toggle HUD Overlay")
    print("    [S]         : Save Screenshot")
    print("    [Q / ESC]   : Quit")
    print("=" * 65)

    video_source = 0
    ref_video_path = os.path.join(os.path.dirname(__file__), "project refrence.mp4")

    print("[Main] Attempting to open webcam (0)...")
    cap = cv2.VideoCapture(video_source, cv2.CAP_DSHOW)
    if not cap.isOpened() or not cap.read()[0]:
        print(f"[Main] Webcam unavailable. Falling back to reference video: {ref_video_path}")
        video_source = ref_video_path
        cap = cv2.VideoCapture(video_source)

    if not cap.isOpened():
        print("[Error] Could not open video capture device or file!")
        return

    # Initialize modules
    tracker = AsyncHandTracker()
    hud = HUDRenderer()
    shader = ShaderRenderer()

    current_mode = 1
    full_screen_thermal = False
    show_hud = True
    show_3d_prism = False  # Start in 2D Surface Quad mode by default!
    auto_cycle = False
    last_cycle_time = time.time()

    win_name = "Sci-Fi Hand Tracking Camera AR (60+ FPS)"
    cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win_name, 1280, 720)

    frame_count = 0
    start_time = time.time()
    fps = 0.0
    prev_shape_type = "quad"
    last_shape_notify_time = 0.0
    notification_msg = ""
    notification_time = 0.0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                if isinstance(video_source, str):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                else:
                    break

            if isinstance(video_source, int):
                frame = cv2.flip(frame, 1)

            timestamp_ms = int(time.time() * 1000)
            
            # Send frame to background tracking thread (Non-blocking!)
            tracker.process_frame_async(frame, timestamp_ms)

            # Get latest tracking results & gesture triggers without blocking rendering
            hands_data, quad_pts, faces_data, gestures, shape_data = tracker.get_latest_results()

            # FPS calculation
            frame_count += 1
            elapsed = time.time() - start_time
            if elapsed >= 1.0:
                fps = frame_count / elapsed
                frame_count = 0
                start_time = time.time()

            # -----------------------------------------------------------
            # GESTURE ACTIONS:
            # 1. Finger Snap -> Change Shader Mode
            # 2. Hand Clap   -> Convert 2D to 3D until second clap is made
            # 3. Hand Wave   -> Remove / Toggle Coordinate Numbers
            # -----------------------------------------------------------
            if gestures.get("snap"):
                current_mode = (current_mode % shader.total_modes) + 1
                shader.set_mode(current_mode)
                notification_msg = f"SNAP DETECTED -> Shader Mode {current_mode}"
                notification_time = time.time()
                print(f"[Gesture] Finger Snap! Changed mode to {current_mode}")

            if gestures.get("clap"):
                show_3d_prism = not show_3d_prism
                if show_3d_prism:
                    notification_msg = "CLAP DETECTED -> Converted 2D to 3D Hologram Box"
                    print("[Gesture] Hand Clap! Converted 2D to 3D Hologram Box (active until next clap)")
                else:
                    notification_msg = "CLAP DETECTED -> Converted 3D back to 2D Surface Quad"
                    print("[Gesture] Hand Clap! Converted 3D back to 2D Surface Quad")
                notification_time = time.time()

            if gestures.get("wave"):
                hud.show_numbers = not hud.show_numbers
                status_label = "VISIBLE" if hud.show_numbers else "REMOVED"
                notification_msg = f"WAVE DETECTED -> Numbers {status_label}"
                notification_time = time.time()
                print(f"[Gesture] Hand Wave! Numbers {status_label}")

            # Auto-cycle mode
            if auto_cycle and time.time() - last_cycle_time > 4.0:
                current_mode = (current_mode % shader.total_modes) + 1
                shader.set_mode(current_mode)
                last_cycle_time = time.time()

            # 1. Full-screen Thermal if active
            if full_screen_thermal:
                output_frame = shader.apply_full_screen_thermal(frame)
            else:
                output_frame = frame.copy()

            # 2. Render Frozen Shapes Floating in Mid-Air
            output_frame = shader.render_all_frozen_shapes(output_frame)

            active_shape_type = shape_data.get("type") if shape_data is not None else "quad"
            if active_shape_type in ("circle", "heart") and active_shape_type != prev_shape_type:
                if time.time() - last_shape_notify_time > 1.2:
                    notification_msg = "CIRCLE (O) DETECTED" if active_shape_type == "circle" else "HEART SHAPE DETECTED"
                    notification_time = time.time()
                    last_shape_notify_time = notification_time
            prev_shape_type = active_shape_type

            # 3. Render Active Hand Hologram (Circle / Heart / 3D Prism Box / Quad)
            is_special_shape = shape_data is not None and active_shape_type in ("circle", "heart")
            if is_special_shape:
                if show_3d_prism:
                    output_frame = shader.render_3d_shape(output_frame, shape_data, mode=current_mode)
                else:
                    output_frame = shader.render_shape(output_frame, shape_data, mode=current_mode)
            elif show_3d_prism and faces_data is not None:
                output_frame = shader.render_3d_prism(output_frame, faces_data, mode=current_mode)
            elif quad_pts is not None:
                output_frame = shader.render_quad(output_frame, quad_pts, mode=current_mode)

            # 4. Render HUD overlay
            if show_hud:
                hud.draw_screen_hud(output_frame)
                hud.draw_hand_hud(
                    output_frame,
                    hands_data,
                    quad_pts=quad_pts if (not show_3d_prism and not is_special_shape) else None,
                    faces_data=faces_data if (show_3d_prism and not is_special_shape) else None,
                    frozen_shapes=shader.frozen_shapes,
                    shape_data=shape_data if is_special_shape else None,
                    is_3d=show_3d_prism
                )

                mode_names = {
                    1: "1: Diagonal Stripes",
                    2: "2: Halftone Polka Dots",
                    3: "3: Neon Gradient",
                    4: "4: Thermal Heatmap Warp"
                }
                if is_special_shape and active_shape_type == "circle":
                    shape_name = "3D Circle (O) Disc" if show_3d_prism else "Circle (O) Hologram"
                elif is_special_shape and active_shape_type == "heart":
                    shape_name = "3D Heart Hologram" if show_3d_prism else "Heart Hologram"
                else:
                    shape_name = "3D Holographic Prism Box (28s)" if (show_3d_prism and faces_data) else "2D Quad Surface"
                frozen_cnt = len(shader.frozen_shapes)
                num_status = "ON" if hud.show_numbers else "REMOVED"
                status_txt = f"FPS: {fps:.1f} | SHADER: {mode_names.get(current_mode, '')} | SHAPE: {shape_name} | NUMBERS: {num_status}"
                
                cv2.putText(output_frame, status_txt, (35, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(output_frame, status_txt, (35, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)

                ctrl_txt = "SHAPES: O=Circle | Heart=Heart || GESTURES: Snap=Mode | Clap=2D/3D | Wave=Numbers || [SPACE]: Freeze | [Q]: Quit"
                h_out, w_out, _ = output_frame.shape
                cv2.putText(output_frame, ctrl_txt, (35, h_out - 35), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(output_frame, ctrl_txt, (35, h_out - 35), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (245, 245, 245), 1, cv2.LINE_AA)

            # Render Gesture Notification Pill OSD Banner
            if notification_msg and time.time() - notification_time < 2.0:
                h_out, w_out, _ = output_frame.shape
                banner_txt = f"  {notification_msg}  "
                (tw, th), _ = cv2.getTextSize(banner_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                bx = (w_out - tw) // 2
                by = 75
                overlay = output_frame.copy()
                cv2.rectangle(overlay, (bx - 12, by - th - 8), (bx + tw + 12, by + 8), (20, 25, 35), -1)
                cv2.rectangle(overlay, (bx - 12, by - th - 8), (bx + tw + 12, by + 8), (0, 243, 255), 1)
                cv2.addWeighted(overlay, 0.75, output_frame, 0.25, 0, output_frame)
                cv2.putText(output_frame, banner_txt, (bx, by), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 243, 255), 1, cv2.LINE_AA)

            cv2.imshow(win_name, output_frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == 27:
                break
            elif key == ord(' ') or key == ord('r') or key == ord('R'):
                # FREEZE / LEAVE SHAPE FLOATING IN MID-AIR!
                if is_special_shape:
                    shader.freeze_shape(None, shape_data=shape_data, is_3d=show_3d_prism, mode=current_mode)
                elif show_3d_prism and faces_data is not None:
                    shader.freeze_shape(None, faces_data=faces_data, mode=current_mode)
                elif quad_pts is not None:
                    shader.freeze_shape(quad_pts, mode=current_mode)
            elif key == ord('c') or key == ord('C'):
                shader.clear_frozen_shapes()
            elif key == ord('b') or key == ord('B'):
                show_3d_prism = not show_3d_prism
                print(f"[Main] 3D Prism Box mode: {show_3d_prism}")
            elif ord('1') <= key <= ord('4'):
                current_mode = key - ord('0')
                shader.set_mode(current_mode)
            elif key == ord('a') or key == ord('A'):
                auto_cycle = not auto_cycle
            elif key == ord('f') or key == ord('F'):
                full_screen_thermal = not full_screen_thermal
            elif key == ord('h') or key == ord('H'):
                show_hud = not show_hud
            elif key == ord('s') or key == ord('S'):
                filename = f"screenshot_{int(time.time())}.jpg"
                cv2.imwrite(filename, output_frame)
                print(f"[Main] Saved screenshot: {filename}")

    finally:
        tracker.stop()
        cap.release()
        cv2.destroyAllWindows()
        print("[Main] Exited cleanly.")

if __name__ == "__main__":
    main()
