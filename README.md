# Gesture-Controlled Dungeon Crawler

A real-time hand gesture recognition system integrated with a Pygame dungeon crawler game. Control your character using only your webcam — no keyboard or controller needed.

Built as coursework for **CT6057NI — Computer Vision** at Islington College / London Metropolitan University.

---

## How It Works

A webcam feed is processed in a background thread. Each frame is segmented using skin-colour detection (YCrCb colour space), the hand region is cropped and fed into a fine-tuned **MobileNetV2** model, and the predicted gesture is mapped to a directional movement command with a short cooldown. The game responds within ~400 ms.

---

## Gesture Controls

| Gesture | Command |
|---------|---------|
| Like (thumbs up) | Move Up |
| Dislike (thumbs down) | Move Down |
| One (index finger) | Move Left |
| Fist | Move Right |
| Palm (open hand) | Toggle gesture mode on/off |

---

## Project Structure

```
gesture-controlled-dungeon-crawler/
├── game/
│   ├── src/
│   │   ├── gesture/
│   │   │   └── inference.py      # GestureInferenceService — webcam + model pipeline
│   │   ├── mvc/
│   │   │   ├── constants.py      # Game config, env-var overrides, enums
│   │   │   ├── controller.py     # Main game loop
│   │   │   ├── model.py          # Game state (dungeon map, player, enemies)
│   │   │   └── view.py           # Pygame rendering
│   │   ├── game_engine.py
│   │   ├── dungeon_crawler_gui.py
│   │   └── main.py               # Entry point
│   └── assets/                   # Sprites (PNG) and audio (MP3)
├── notebooks/
│   ├── 01_Baseline_and_Improved_CNN.ipynb   # Baseline CNN + Improved CNN with grid-search tuning
│   ├── 02_Baseline_Model_v2.ipynb
│   ├── 03_Pretrained_MobileNetV2.ipynb      # Two-phase transfer learning
│   ├── 04_Model_Comparison.ipynb            # Side-by-side metrics comparison
│   └── 05_Live_Test_Inference.ipynb         # Webcam inference test
├── models/
│   └── mobilenet_model_bestv3.pth           # Fine-tuned MobileNetV2 (~8.7 MB)
├── data/
│   └── custom_data/                         # 800 custom hand gesture images (5 classes × 160)
├── requirements.txt
└── .gitignore
```

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/viom-shrestha/gesture-controlled-dungeon-crawler.git
cd gesture-controlled-dungeon-crawler
pip install -r requirements.txt
```

### 2. Run the game

```bash
cd game/src
python main.py
```

The model is loaded from `models/mobilenet_model_bestv3.pth` automatically. A webcam is required for gesture control; the game also accepts keyboard arrow keys as fallback.

### Environment variable overrides

| Variable | Default | Description |
|----------|---------|-------------|
| `GESTURE_MODEL_PATH` | `../../models/mobilenet_model_bestv3.pth` | Path to model checkpoint |
| `GESTURE_CAMERA_INDEX` | `0` | Webcam device index |
| `GESTURE_CONF_THRESHOLD` | `0.60` | Minimum confidence to emit a command |
| `GESTURE_COMMAND_COOLDOWN_MS` | `220` | Milliseconds between repeated commands |

---

## Models

Three architectures were trained and compared:

| Model | Architecture | Test Accuracy | Size |
|-------|-------------|---------------|------|
| Baseline CNN | 2 conv layers, no BN/dropout | ~87% | 49 MB |
| Improved CNN | 3 conv layers, BatchNorm, Dropout, grid-search tuning | ~92% | 98 MB |
| **MobileNetV2** (used) | Pretrained ImageNet backbone, 2-phase fine-tuning | **~96%** | **8.7 MB** |

Only `mobilenet_model_bestv3.pth` is committed to this repo due to size. The baseline and improved CNN checkpoints can be reproduced by running notebooks `01` and `02`.

### Re-training

The notebooks expect the following dataset layout at the repo root:

```
combined_final_dataset/
├── train/  (75 %)
├── val/    (15 %)
└── test/   (10 %)
```

The full training set was built by merging a subset of **HaGRID v2** (hand gesture crops) with `data/custom_data/`. Notebook `01` contains the full dataset preparation pipeline.

**HaGRID v2 dataset:** https://github.com/hukenovs/hagrid/tree/Hagrid_v2-1M

---

## Dataset

- **External:** HaGRID v2 — 554,800 full-HD images across 18 gesture classes. 5 classes used: `like`, `dislike`, `fist`, `palm`, `one`.
- **Custom:** 800 personally collected images (`data/custom_data/`) — 160 images per class under varied lighting and backgrounds.

---

## Tech Stack

- **PyTorch** + **torchvision** — model training and inference
- **OpenCV** — webcam capture, skin segmentation, bounding-box smoothing
- **Pygame** — game engine and rendering
- **NumPy / Pillow** — image preprocessing
- **scikit-learn / matplotlib / seaborn** — evaluation metrics and visualisations (notebooks)

---

## Author

**Viom Lal Shrestha**  
London Met ID: 23048612  
CT6057NI Computer Vision — Islington College, 2026
