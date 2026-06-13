import os
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional

try:
    import cv2
except Exception:
    cv2 = None

try:
    import numpy as np
except Exception:
    np = None

try:
    import pygame
except Exception:
    pygame = None

try:
    import torch
    import torch.nn as nn
except Exception:
    torch = None
    nn = None


class GestureInferenceService:
    IDX_TO_LABEL = {0: "dislike", 1: "fist", 2: "like", 3: "one", 4: "palm"}
    LABEL_TO_COMMAND = {
        "like": "UP",
        "dislike": "DOWN",
        "one": "LEFT",
        "fist": "RIGHT",
        "palm": "MASTER_TOGGLE",
    }
    _COOLDOWNS: Dict[str, float] = {
        "UP": 0.40,
        "DOWN": 0.40,
        "LEFT": 0.40,
        "RIGHT": 0.40,
        "MASTER_TOGGLE": 1.20,
    }

    def __init__(
        self,
        model_path: str,
        camera_index: int = 0,
        confidence_threshold: float = 0.60,
        cooldown_ms: int = 400,
        smoothing_window: int = 12,
    ) -> None:
        self.model_path = model_path
        self.camera_index = camera_index
        self.confidence_threshold = confidence_threshold
        self.smoothing_window = max(4, smoothing_window)
        self.cooldown_s = cooldown_ms / 1000.0

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._model = None
        self._capture = None
        self._device = None

        self._status = "idle"
        self._latest_rgb_frame = None
        self._latest_prediction: Dict[str, Any] = {
            "label": None,
            "confidence": 0.0,
            "command": None,
            "hand_present": False,
            "ts": 0.0,
        }

        self._last_emit: Dict[str, float] = {}
        self._pending_events: List[Dict[str, Any]] = []
        self._lock = threading.Lock()

    @property
    def status(self) -> str:
        return self._status

    def start(self) -> None:
        if self._running:
            return

        missing = []
        if cv2 is None:
            missing.append("opencv-python")
        if np is None:
            missing.append("numpy")
        if torch is None or nn is None:
            missing.append("torch")
        if missing:
            self._status = f"Missing deps: {', '.join(missing)}"
            return

        self._capture = self._open_camera(self.camera_index)
        if not self._capture or not self._capture.isOpened():
            self._status = "Camera open failed (indexes 0-2 tried)"
            return

        try:
            self._model = self._load_model(self.model_path)
        except Exception as exc:
            self._status = f"Model load failed: {exc}"
            self._model = None

        self._running = True
        self._status = "running" if self._model is not None else "camera-only (model missing)"
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self._capture is not None:
            try:
                self._capture.release()
            except Exception:
                pass
            self._capture = None

    def poll_commands(self) -> List[Dict[str, Any]]:
        with self._lock:
            events = list(self._pending_events)
            self._pending_events.clear()
        return events

    def get_prediction(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._latest_prediction)

    def get_frame_surface(self, size: Optional[tuple] = None):
        if pygame is None or np is None:
            return None
        with self._lock:
            frame = None if self._latest_rgb_frame is None else self._latest_rgb_frame.copy()
        if frame is None:
            return None
        surface = pygame.surfarray.make_surface(frame.swapaxes(0, 1))
        if size is not None:
            surface = pygame.transform.smoothscale(surface, size)
        return surface

    def _build_model(self, num_classes: int = 5):
        from torchvision import models as _tv_models
        model = _tv_models.mobilenet_v2(weights=None)
        model.classifier[1] = nn.Linear(model.classifier[1].in_features, num_classes)
        return model

    def _resolve_model_path(self, path: str) -> str:
        candidates = [path]
        here = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(here, "..", ".."))
        candidates.append(os.path.abspath(os.path.join(project_root, path)))
        candidates.append(os.path.abspath(os.path.join(project_root, "..", "mobilenet_model_bestv3.pth")))
        for c in candidates:
            if c and os.path.exists(c):
                return c
        return path

    def _load_model(self, path: str):
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = self._build_model().to(device)
        resolved = self._resolve_model_path(path)
        ckpt = torch.load(resolved, map_location=device, weights_only=False)
        state = ckpt.get("model_state_dict") or ckpt.get("state_dict") or ckpt if isinstance(ckpt, dict) else ckpt
        model.load_state_dict(state, strict=False)
        model.eval()
        self._device = device
        return model

    def _open_camera(self, preferred_index: int):
        backends = []
        if hasattr(cv2, "CAP_DSHOW"):
            backends.append(cv2.CAP_DSHOW)
        backends.append(None)

        indexes: List[int] = []
        for i in [preferred_index, 0, 1, 2]:
            if i not in indexes:
                indexes.append(i)

        for backend in backends:
            for idx in indexes:
                for attempt in range(2):
                    cap = cv2.VideoCapture(idx, backend) if backend is not None else cv2.VideoCapture(idx)
                    if cap and cap.isOpened():
                        return cap
                    try:
                        cap.release()
                    except Exception:
                        pass
                    if attempt == 0:
                        time.sleep(0.20)
        return None

    def _preprocess_crop(self, bgr_crop):
        h, w = bgr_crop.shape[:2]
        diff = abs(h - w)
        if h > w:
            bgr_crop = cv2.copyMakeBorder(bgr_crop, 0, 0, diff // 2, diff - diff // 2, cv2.BORDER_REPLICATE)
        elif w > h:
            bgr_crop = cv2.copyMakeBorder(bgr_crop, diff // 2, diff - diff // 2, 0, 0, cv2.BORDER_REPLICATE)

        rgb = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(rgb, (224, 224))
        t = torch.from_numpy(resized).float().permute(2, 0, 1) / 255.0
        mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
        return ((t - mean) / std).unsqueeze(0).to(self._device)

    def _run_loop(self) -> None:
        roi_fraction = 0.45
        min_hand_area = 3000
        bbox_alpha = 0.30
        bbox_pad = 15

        skin_lower = np.array([0, 133, 77], dtype=np.uint8)
        skin_upper = np.array([255, 173, 127], dtype=np.uint8)
        morph_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

        prob_buffer: Deque[Any] = deque(maxlen=self.smoothing_window)
        prev_bbox = None

        while self._running and self._capture is not None:
            ok, frame = self._capture.read()
            if not ok:
                time.sleep(0.01)
                continue

            now = time.time()
            fh, fw = frame.shape[:2]

            box_size = int(min(fh, fw) * roi_fraction)
            rx1 = fw - box_size - 20
            ry1 = (fh - box_size) // 2
            rx2 = rx1 + box_size
            ry2 = ry1 + box_size
            roi = frame[ry1:ry2, rx1:rx2].copy()

            ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
            mask = cv2.inRange(ycrcb, skin_lower, skin_upper)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, morph_kernel, iterations=2)
            mask = cv2.morphologyEx(mask, cv2.MORPH_DILATE, morph_kernel, iterations=2)

            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            hand_present = False
            final_crop = None

            if contours:
                biggest = max(contours, key=cv2.contourArea)
                if cv2.contourArea(biggest) > min_hand_area:
                    hand_present = True
                    x, y, w, h = cv2.boundingRect(biggest)

                    if prev_bbox is None:
                        prev_bbox = (x, y, w, h)
                    else:
                        px, py, pw, ph = prev_bbox
                        x = int(bbox_alpha * x + (1 - bbox_alpha) * px)
                        y = int(bbox_alpha * y + (1 - bbox_alpha) * py)
                        w = int(bbox_alpha * w + (1 - bbox_alpha) * pw)
                        h = int(bbox_alpha * h + (1 - bbox_alpha) * ph)
                    prev_bbox = (x, y, w, h)

                    bx1 = max(0, x - bbox_pad)
                    by1 = max(0, y - bbox_pad)
                    bx2 = min(box_size, x + w + bbox_pad)
                    by2 = min(box_size, y + h + bbox_pad)
                    final_crop = roi[by1:by2, bx1:bx2]

            if not hand_present:
                prev_bbox = None
                prob_buffer.clear()

            label = None
            confidence = 0.0

            if hand_present and final_crop is not None and final_crop.size > 0 and self._model is not None:
                try:
                    tensor = self._preprocess_crop(final_crop)
                    with torch.no_grad():
                        logits = self._model(tensor)
                        probs = torch.softmax(logits, dim=1).cpu().numpy()[0]

                    prob_buffer.append(probs)
                    avg = np.mean(prob_buffer, axis=0)
                    idx = int(avg.argmax())
                    confidence = float(avg[idx])
                    label = self.IDX_TO_LABEL.get(idx, "unknown")
                except Exception as exc:
                    self._status = f"inference error: {exc}"

            display = cv2.flip(frame, 1)

            def fx(x: int) -> int:
                return fw - 1 - x

            guide_col = (0, 200, 0) if hand_present else (0, 0, 200)
            cv2.rectangle(display, (fx(rx2), ry1), (fx(rx1), ry2), guide_col, 2)
            cv2.putText(display, "Hand Zone", (fx(rx2) + 4, ry1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, guide_col, 1)

            if hand_present:
                cv2.rectangle(display, (fx(rx1 + bx2), ry1 + by1), (fx(rx1 + bx1), ry1 + by2), (0, 200, 0), 2)

            if label is not None:
                txt_col = (0, 255, 0) if confidence >= self.confidence_threshold else (180, 180, 180)
                cv2.putText(display, f"{label}  {confidence:.2f}", (fx(rx2) + 4, ry1 - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, txt_col, 2)

            rgb_frame = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
            prediction = {
                "label": label or "-",
                "confidence": confidence,
                "command": self.LABEL_TO_COMMAND.get(label) if label else None,
                "hand_present": hand_present,
                "ts": now,
            }

            with self._lock:
                self._latest_rgb_frame = rgb_frame
                self._latest_prediction = prediction

            if label is not None and confidence >= self.confidence_threshold:
                command = self.LABEL_TO_COMMAND.get(label)
                if command:
                    cooldown = self._COOLDOWNS.get(command, 0.40)
                    if now - self._last_emit.get(command, 0.0) >= cooldown:
                        with self._lock:
                            self._pending_events.append(
                                {
                                    "label": label,
                                    "confidence": confidence,
                                    "command": command,
                                    "ts": now,
                                }
                            )
                        self._last_emit[command] = now

        self._status = "stopped"
