import os
from enum import Enum, auto

TILE_SIZE = 52
UI_PANEL_WIDTH = 360
MAX_LEVELS = 5
ASSETS_DIR = "assets"
HIGHSCORE_FILE = "highscore.txt"
DEFAULT_MODEL_PATH = os.getenv("GESTURE_MODEL_PATH", "..\\mobilenet_model_bestv3.pth")
DEFAULT_CAMERA_INDEX = int(os.getenv("GESTURE_CAMERA_INDEX", "0"))
GESTURE_CONFIDENCE_THRESHOLD = float(os.getenv("GESTURE_CONF_THRESHOLD", "0.60"))
GESTURE_COMMAND_COOLDOWN_MS = int(os.getenv("GESTURE_COMMAND_COOLDOWN_MS", "220"))

# Colors
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY = (128, 128, 128)
DARK_GRAY = (64, 64, 64)
LIGHT_GRAY = (192, 192, 192)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 255, 0)
ORANGE = (255, 165, 0)
PURPLE = (128, 0, 128)
BROWN = (139, 69, 19)
GOLD = (255, 215, 0)


class GameState(Enum):
    LOADING = auto()
    MENU = auto()
    PLAYING = auto()
    PAUSED = auto()
    GAME_OVER = auto()
    VICTORY = auto()
    GESTURE_TEST = auto()
    QUIT = auto()


class Command(Enum):
    UP = auto()
    DOWN = auto()
    LEFT = auto()
    RIGHT = auto()
    SELECT = auto()
    MASTER_TOGGLE = auto()
