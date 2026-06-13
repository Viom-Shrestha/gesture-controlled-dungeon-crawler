import os
import random
import time
from typing import Dict, List, Optional, Tuple

import pygame

from game_engine import TileType
from mvc.constants import (
    ASSETS_DIR,
    BLACK,
    BLUE,
    BROWN,
    DARK_GRAY,
    GOLD,
    GREEN,
    LIGHT_GRAY,
    MAX_LEVELS,
    ORANGE,
    PURPLE,
    RED,
    TILE_SIZE,
    UI_PANEL_WIDTH,
    WHITE,
    YELLOW,
    GameState,
)
from mvc.model import GameModel


class Button:
    def __init__(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        text: str,
        color: Tuple[int, int, int],
        hover_color: Tuple[int, int, int],
        font_size: int = 24,
    ):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.color = color
        self.hover_color = hover_color
        self.current_color = color
        self.font = pygame.font.Font(None, font_size)
        self.hovered = False

    def draw(self, screen: pygame.Surface) -> None:
        pygame.draw.rect(screen, self.current_color, self.rect, border_radius=8)
        pygame.draw.rect(screen, BLACK, self.rect, 2, border_radius=8)
        text_surface = self.font.render(self.text, True, BLACK)
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            if self.rect.collidepoint(event.pos):
                self.current_color = self.hover_color
                self.hovered = True
            else:
                self.current_color = self.color
                self.hovered = False
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1 and self.rect.collidepoint(event.pos):
                return True
        return False


def safe_load_sprite(
    path: str,
    fallback_color: Tuple[int, int, int] = (0, 0, 255),
    size: Optional[Tuple[int, int]] = (TILE_SIZE, TILE_SIZE),
) -> pygame.Surface:
    try:
        img = pygame.image.load(path)
        has_per_pixel_alpha = (img.get_alpha() is not None) or (img.get_masks()[3] != 0)
        img = img.convert_alpha() if has_per_pixel_alpha else img.convert()
        if not has_per_pixel_alpha:
            img.set_colorkey(img.get_at((0, 0)))
        if size:
            img = pygame.transform.smoothscale(img, size)
        return img
    except Exception:
        surface = pygame.Surface(size or (TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        surface.fill(fallback_color)
        return surface


class GameView:
    """View layer: all rendering and UI hit-testing."""

    def __init__(self, model: GameModel):
        self.model = model

        self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        self.width, self.height = self.screen.get_size()
        pygame.display.set_caption("Dungeon Crawler - GUI Version (MVC)")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 24)
        self.large_font = pygame.font.Font(None, 48)
        self.title_font = pygame.font.Font(None, 64)

        self.menu_buttons: List[Button] = []
        self.play_buttons: List[Button] = []
        self.quit_button: Optional[Button] = None

        self.menu_bg = pygame.Surface((self.width, self.height))
        self.menu_bg.fill((18, 18, 24))
        self.floor_tiles: List[pygame.Surface] = []
        self.tile_variants: List[List[int]] = []
        self.wall_solid = pygame.Surface((TILE_SIZE, TILE_SIZE))
        self.monster_sprite = pygame.Surface((TILE_SIZE, TILE_SIZE))
        self.monster_sprite.fill(RED)
        self.chest_sprite = pygame.Surface((TILE_SIZE, TILE_SIZE))
        self.stairs_sprite = pygame.Surface((TILE_SIZE, TILE_SIZE))

        self.player_sprites: Dict[str, pygame.Surface] = {}
        self.player_sprite = pygame.Surface((TILE_SIZE, TILE_SIZE))
        self.monster_sprites: Dict[str, pygame.Surface] = {}
        self.menu_focus_index = 0
        self.play_focus_index = 0
        self.pause_focus_index = 0
        self.inventory_focus_index = 0
        self.gesture_frame_surface: Optional[pygame.Surface] = None
        self.gesture_prediction: Dict[str, object] = {}
        self.gesture_status: str = "idle"
        self.gesture_history: List[str] = []   # recent high-confidence gesture labels

        # Gesture test back button (positioned in the right info panel at the bottom)
        _panel_w = int(self.width * 0.35)
        _panel_x = self.width - _panel_w
        _btn_w, _btn_h = 200, 44
        self.gesture_test_back_btn = Button(
            _panel_x + (_panel_w - 10) // 2 - _btn_w // 2,
            self.height - _btn_h - 18,
            _btn_w, _btn_h,
            "Back to Menu", RED, (200, 0, 0), 30,
        )

        self.load_sprites()
        self.create_menu_buttons()
        self.create_play_buttons()
        self.rebuild_tile_variants()

    # ---------- Setup ----------
    def load_sprites(self) -> None:
        bg_path = os.path.join(ASSETS_DIR, "background.jpg")
        self.menu_bg = safe_load_sprite(bg_path, (18, 18, 24), size=(self.width, self.height))

        self.floor_tiles = []
        for i in range(1, 4):
            path = os.path.join(ASSETS_DIR, f"tile{i}.png")
            tile = safe_load_sprite(path, LIGHT_GRAY, (TILE_SIZE, TILE_SIZE))
            self.floor_tiles.append(tile)

        self.wall_solid = safe_load_sprite(os.path.join(ASSETS_DIR, "wall.png"), BROWN, (TILE_SIZE, TILE_SIZE))
        self.chest_sprite = safe_load_sprite(os.path.join(ASSETS_DIR, "chest.png"), YELLOW, (TILE_SIZE, TILE_SIZE))
        self.stairs_sprite = safe_load_sprite(os.path.join(ASSETS_DIR, "stairs.png"), PURPLE, (TILE_SIZE, TILE_SIZE))

        for direction in ["up", "down", "left", "right"]:
            p1_path = os.path.join(ASSETS_DIR, f"player_{direction}.png")
            self.player_sprites[direction] = safe_load_sprite(p1_path, BLUE, (TILE_SIZE, TILE_SIZE))

        fallback_p1 = safe_load_sprite(os.path.join(ASSETS_DIR, "player.png"), BLUE, (TILE_SIZE, TILE_SIZE))
        for direction in ["up", "down", "left", "right"]:
            self.player_sprites[direction] = self.player_sprites.get(direction) or fallback_p1
        self.player_sprite = self.player_sprites["down"]

        self.reload_monster_sprites()

    def reload_monster_sprites(self) -> None:
        self.monster_sprites = {}
        for name, monster in self.model.monsters.items():
            sprite_name = getattr(monster, "sprite", None)
            if sprite_name:
                path = os.path.join(ASSETS_DIR, sprite_name)
                surface = safe_load_sprite(path, RED, (TILE_SIZE, TILE_SIZE))
            else:
                surface = self.monster_sprite
            self.monster_sprites[name] = pygame.transform.scale(surface, (TILE_SIZE, TILE_SIZE))

    def rebuild_tile_variants(self) -> None:
        tile_count = max(1, len(self.floor_tiles))
        self.tile_variants = [
            [random.randint(0, tile_count - 1) for _ in range(self.model.game_map.width)]
            for _ in range(self.model.game_map.height)
        ]

    def create_menu_buttons(self) -> None:
        cx = self.width // 2
        btn_w, btn_h, gap = 280, 56, 14
        # 4 buttons — anchor so the group sits comfortably in the lower-centre
        first_y = self.height // 2 - (4 * btn_h + 3 * gap) // 2
        self.menu_buttons = [
            Button(cx - btn_w // 2, first_y, btn_w, btn_h, "Start Game", GREEN, (0, 200, 0), 38),
            Button(
                cx - btn_w // 2,
                first_y + btn_h + gap,
                btn_w,
                btn_h,
                f"Difficulty: {self.model.difficulties[self.model.difficulty_index].capitalize()}",
                BLUE,
                (0, 0, 200),
                30,
            ),
            Button(cx - btn_w // 2, first_y + 2 * (btn_h + gap), btn_w, btn_h,
                   "Gesture Test", (80, 0, 120), (130, 0, 180), 34),
            Button(cx - btn_w // 2, first_y + 3 * (btn_h + gap), btn_w, btn_h,
                   "Quit", RED, (200, 0, 0), 38),
        ]

    def create_play_buttons(self) -> None:
        btn_y = self.height - 100
        self.play_buttons = [
            Button(50, btn_y, 120, 40, "Inventory", BLUE, (0, 0, 200)),
            Button(180, btn_y, 100, 40, "Quests", PURPLE, (150, 0, 150)),
            Button(290, btn_y, 100, 40, "Undo", ORANGE, (220, 140, 0)),
        ]
        self.quit_button = Button(self.width - 110, self.height - 60, 90, 40, "Quit", RED, (200, 0, 0))

    def set_actor_direction(self, actor_index: int, dx: int, dy: int) -> None:
        if dx == 1:
            direction = "right"
        elif dx == -1:
            direction = "left"
        elif dy == -1:
            direction = "up"
        else:
            direction = "down"

        self.player_sprite = self.player_sprites[direction]

    def set_focus_state(self, menu_focus: int, play_focus: int, pause_focus: int, inventory_focus: int) -> None:
        self.menu_focus_index = menu_focus
        self.play_focus_index = play_focus
        self.pause_focus_index = pause_focus
        self.inventory_focus_index = inventory_focus

    def set_gesture_runtime(
        self,
        frame_surface: Optional[pygame.Surface],
        prediction: Optional[Dict[str, object]],
        status: str,
    ) -> None:
        self.gesture_frame_surface = frame_surface
        self.gesture_prediction = prediction or {}
        self.gesture_status = status

        # Track history of distinct high-confidence gestures (for gesture test screen)
        pred = self.gesture_prediction
        lbl  = str(pred.get("label") or "")
        conf = float(pred.get("confidence") or 0.0)
        if lbl and lbl != "-" and conf >= 0.70:
            if not self.gesture_history or self.gesture_history[-1] != lbl:
                self.gesture_history.append(lbl)
                if len(self.gesture_history) > 30:
                    self.gesture_history.pop(0)

    # ---------- Hit Testing ----------
    def get_pause_layout(self) -> Dict[str, int]:
        box_w, box_h = 320, 260
        box_x = self.width // 2 - box_w // 2
        box_y = self.height // 2 - box_h // 2
        return {"box_x": box_x, "box_y": box_y, "box_w": box_w, "box_h": box_h}

    def get_inventory_layout(self) -> Dict[str, int]:
        panel_x = self.width // 2 - 250
        panel_y = self.height // 2 - 250
        panel_w = 500
        panel_h = 550
        eq_y = panel_y + 110
        viewport_y = eq_y + 70
        viewport_h = panel_h - (viewport_y - panel_y) - 40
        return {
            "panel_x": panel_x,
            "panel_y": panel_y,
            "panel_w": panel_w,
            "panel_h": panel_h,
            "eq_y": eq_y,
            "viewport_y": viewport_y,
            "viewport_h": viewport_h,
        }

    def max_inventory_scroll(self) -> int:
        item_count = len(self.model.player.inventory)
        viewport_h = self.get_inventory_layout()["viewport_h"]
        return max(0, item_count * self.model.inventory_row_height - viewport_h)

    def inventory_item_index_at(self, mouse_pos: Tuple[int, int]) -> Optional[int]:
        if not self.model.show_inventory:
            return None

        layout = self.get_inventory_layout()
        panel_x = layout["panel_x"]
        panel_w = layout["panel_w"]
        viewport_y = layout["viewport_y"]
        viewport_h = layout["viewport_h"]

        if not (panel_x <= mouse_pos[0] <= panel_x + panel_w and viewport_y <= mouse_pos[1] <= viewport_y + viewport_h):
            return None

        items = self.model.player.inventory
        if not items:
            return None

        start_index = max(0, self.model.scroll_offset // self.model.inventory_row_height)
        visible_rows = viewport_h // self.model.inventory_row_height + 1
        end_index = min(len(items), start_index + visible_rows)

        for idx in range(start_index, end_index):
            row_y = viewport_y + (idx - start_index) * self.model.inventory_row_height
            row_rect = pygame.Rect(panel_x + 20, row_y, panel_w - 40, self.model.inventory_row_height - 8)
            if row_rect.collidepoint(mouse_pos):
                return idx
        return None

    # ---------- Drawing ----------
    def _draw_tile_at_screen(self, x: int, y: int, tile_type: str, visible: bool, screen_x: int, screen_y: int) -> None:
        if not visible:
            pygame.draw.rect(self.screen, DARK_GRAY, (screen_x, screen_y, TILE_SIZE, TILE_SIZE))
            return

        idx = self.tile_variants[y][x]
        self.screen.blit(self.floor_tiles[idx], (screen_x, screen_y))

        if tile_type == TileType.WALL.value:
            self.screen.blit(self.wall_solid, (screen_x, screen_y))
            return

        if tile_type == TileType.TREASURE.value:
            self.screen.blit(self.chest_sprite, (screen_x, screen_y))
            return

        if tile_type.startswith(TileType.MONSTER.value):
            parts = tile_type.split(":")
            if len(parts) > 1:
                monster_name = parts[1]
            else:
                pool = [k for k in self.model.monsters.keys() if k != "dragon"] or list(self.model.monsters.keys())
                monster_name = random.choice(pool)
                self.model.game_map.set_tile(x, y, f"{TileType.MONSTER.value}:{monster_name}")

            sprite = self.monster_sprites.get(monster_name, self.monster_sprite)
            self.screen.blit(sprite, (screen_x, screen_y))
            return

        if tile_type == TileType.STAIRS_DOWN.value:
            self.screen.blit(self.stairs_sprite, (screen_x, screen_y))

    def draw_map(self) -> None:
        map_width = self.width - UI_PANEL_WIDTH
        tiles_x = map_width // TILE_SIZE + 2
        tiles_y = self.height // TILE_SIZE + 2

        cam_x = self.model.player.x * TILE_SIZE - map_width // 2 + TILE_SIZE // 2
        cam_y = self.model.player.y * TILE_SIZE - self.height // 2 + TILE_SIZE // 2

        max_cam_x = self.model.game_map.width * TILE_SIZE - map_width
        max_cam_y = self.model.game_map.height * TILE_SIZE - self.height
        cam_x = max(0, min(cam_x, max_cam_x))
        cam_y = max(0, min(cam_y, max_cam_y))

        start_x = max(0, cam_x // TILE_SIZE)
        end_x = min(self.model.game_map.width, start_x + tiles_x)
        start_y = max(0, cam_y // TILE_SIZE)
        end_y = min(self.model.game_map.height, start_y + tiles_y)

        for y in range(start_y, end_y):
            for x in range(start_x, end_x):
                tile_type = self.model.game_map.get_tile(x, y)
                visible = self.model.game_map.visible_map[y][x]
                screen_x = x * TILE_SIZE - cam_x
                screen_y = y * TILE_SIZE - cam_y
                self._draw_tile_at_screen(x, y, tile_type, visible, screen_x, screen_y)

        px = self.model.player.x * TILE_SIZE - cam_x
        py = self.model.player.y * TILE_SIZE - cam_y
        self.screen.blit(self.player_sprite, (px, py))

    def draw_ui_panel(self) -> None:
        px = self.width - UI_PANEL_WIDTH
        pygame.draw.rect(self.screen, DARK_GRAY, (px, 0, UI_PANEL_WIDTH, self.height))
        pygame.draw.rect(self.screen, WHITE, (px, 0, UI_PANEL_WIDTH, self.height), 2)

        pad = 10   # inner horizontal padding

        # ── TOP: level title ─────────────────────────────────────────────────
        title = self.large_font.render(
            f"Level {self.model.game_map.current_level}/{MAX_LEVELS}", True, WHITE)
        self.screen.blit(title, (px + pad, 10))

        # ── CAMERA FEED (fixed top-right block) ──────────────────────────────
        cam_w = UI_PANEL_WIDTH - pad * 2
        cam_h = 220
        cam_y = 52
        cam_rect = pygame.Rect(px + pad, cam_y, cam_w, cam_h)
        pygame.draw.rect(self.screen, BLACK, cam_rect)
        pygame.draw.rect(self.screen, WHITE, cam_rect, 1)

        if self.gesture_frame_surface is not None:
            cam_surf = pygame.transform.smoothscale(
                self.gesture_frame_surface, (cam_w - 2, cam_h - 2))
            self.screen.blit(cam_surf, (cam_rect.x + 1, cam_rect.y + 1))
        else:
            no_cam = self.font.render("No camera", True, LIGHT_GRAY)
            self.screen.blit(no_cam, no_cam.get_rect(center=cam_rect.center))

        # ── GESTURE INFO (below camera) ──────────────────────────────────────
        gest_y = cam_y + cam_h + 6
        label      = str(self.gesture_prediction.get("label") or "-")
        cmd_str    = str(self.gesture_prediction.get("command") or "-")
        confidence = float(self.gesture_prediction.get("confidence") or 0.0)
        hand_on    = bool(self.gesture_prediction.get("hand_present", False))

        gest_col = GREEN if hand_on and confidence >= 0.60 else LIGHT_GRAY
        self.screen.blit(
            self.font.render(f"Gesture: {label}  {confidence*100:.0f}%", True, gest_col),
            (px + pad, gest_y))
        self.screen.blit(
            self.font.render(f"Command: {cmd_str}", True, YELLOW),
            (px + pad, gest_y + 18))
        self.screen.blit(
            self.font.render(f"Status:  {self.gesture_status}", True, LIGHT_GRAY),
            (px + pad, gest_y + 36))

        # ── CONTROLS REFERENCE ───────────────────────────────────────────────
        ref_y = gest_y + 62
        pygame.draw.line(self.screen, (90, 90, 90),
                         (px + pad, ref_y - 4), (px + UI_PANEL_WIDTH - pad, ref_y - 4))
        controls = [
            ("Play",  "WASD/arrows = move"),
            ("",      "ESC/Palm    = pause"),
            ("Menu",  "W/S = navigate"),
            ("",      "D   = confirm"),
            ("",      "A   = back/cancel"),
        ]
        for label_part, desc in controls:
            lbl_surf = self.font.render(label_part, True, GOLD)
            dsc_surf = self.font.render(desc, True, LIGHT_GRAY)
            self.screen.blit(lbl_surf, (px + pad, ref_y))
            self.screen.blit(dsc_surf, (px + pad + 44, ref_y))
            ref_y += 17

        # ── MESSAGES (middle, fixed region) ──────────────────────────────────
        msg_top = ref_y + 8
        pygame.draw.line(self.screen, (90, 90, 90),
                         (px + pad, msg_top - 4), (px + UI_PANEL_WIDTH - pad, msg_top - 4))
        self.screen.blit(self.font.render("Messages:", True, WHITE), (px + pad, msg_top))
        msg_y = msg_top + 20
        msg_max_y = self.height - 215   # stop before the stats section

        if self.model.message_log:
            for message in reversed(self.model.message_log):
                if msg_y >= msg_max_y:
                    break
                words, line = message.split(), ""
                lines_for_msg = []
                for word in words:
                    test = line + word + " "
                    if self.font.size(test)[0] > UI_PANEL_WIDTH - pad * 2 - 8:
                        lines_for_msg.append(line.strip())
                        line = word + " "
                    else:
                        line = test
                if line:
                    lines_for_msg.append(line.strip())
                for ln in lines_for_msg:
                    if msg_y >= msg_max_y:
                        break
                    self.screen.blit(
                        self.font.render(f"- {ln}", True, LIGHT_GRAY),
                        (px + pad, msg_y))
                    msg_y += 17

        # ── STATS (pinned to bottom) ──────────────────────────────────────────
        if self.model.start_time and self.model.state == GameState.PLAYING:
            self.model.run_time = time.time() - self.model.start_time

        stats_y = self.height - 200
        pygame.draw.line(self.screen, (90, 90, 90),
                         (px + pad, stats_y - 6), (px + UI_PANEL_WIDTH - pad, stats_y - 6))
        for stat in [
            f"Lvl {self.model.player.level}   EXP {self.model.player.experience}",
            f"Gold:  {self.model.player.gold}",
            f"ATK {self.model.player.attack}   DEF {self.model.player.defense}",
            f"Time:  {self.model.run_time:.1f}s",
        ]:
            self.screen.blit(self.font.render(stat, True, WHITE), (px + pad, stats_y))
            stats_y += 22

        # ── HEALTH BAR (very bottom) ──────────────────────────────────────────
        bar_x = px + pad
        bar_y = self.height - 100
        bar_w = UI_PANEL_WIDTH - pad * 2
        bar_h = 24

        pygame.draw.rect(self.screen, RED,   (bar_x, bar_y, bar_w, bar_h))
        fill_w = int((self.model.player.health / max(1, self.model.player.max_health)) * bar_w)
        pygame.draw.rect(self.screen, GREEN, (bar_x, bar_y, fill_w, bar_h))
        pygame.draw.rect(self.screen, BLACK, (bar_x, bar_y, bar_w, bar_h), 2)
        hp_lbl = self.font.render(
            f"HP  {self.model.player.health} / {self.model.player.max_health}", True, BLACK)
        self.screen.blit(hp_lbl, hp_lbl.get_rect(center=(bar_x + bar_w // 2, bar_y + bar_h // 2)))

    def draw_buttons(self) -> None:
        for idx, button in enumerate(self.play_buttons):
            button.draw(self.screen)
            if idx == self.play_focus_index:
                pygame.draw.rect(self.screen, YELLOW, button.rect, 3, border_radius=8)
        if self.quit_button:
            self.quit_button.draw(self.screen)
            if self.play_focus_index == len(self.play_buttons):
                pygame.draw.rect(self.screen, YELLOW, self.quit_button.rect, 3, border_radius=8)

    def draw_inventory(self) -> None:
        if not self.model.show_inventory:
            return

        layout = self.get_inventory_layout()
        panel_x = layout["panel_x"]
        panel_y = layout["panel_y"]
        panel_w = layout["panel_w"]
        panel_h = layout["panel_h"]
        eq_y = layout["eq_y"]
        viewport_y = layout["viewport_y"]
        viewport_h = layout["viewport_h"]

        pygame.draw.rect(self.screen, DARK_GRAY, (panel_x, panel_y, panel_w, panel_h), border_radius=10)
        pygame.draw.rect(self.screen, WHITE, (panel_x, panel_y, panel_w, panel_h), 2, border_radius=10)

        title = self.large_font.render("Inventory", True, WHITE)
        self.screen.blit(title, (panel_x + 20, panel_y + 15))

        hint1 = self.font.render("W/S: navigate  |  Enter/Fist: use/equip  |  ESC/Palm: back", True, LIGHT_GRAY)
        self.screen.blit(hint1, (panel_x + 20, panel_y + 58))

        target_label = "Left-click: use/equip  |  Right-click: sell"
        self.screen.blit(self.font.render(target_label, True, YELLOW), (panel_x + 20, panel_y + 80))

        p1_weapon = self.model.player.equipped_weapon.name if self.model.player.equipped_weapon else "None"
        p1_armor = self.model.player.equipped_armor.name if self.model.player.equipped_armor else "None"
        self.screen.blit(self.font.render(f"P1 Weapon: {p1_weapon}", True, WHITE), (panel_x + 20, eq_y))
        self.screen.blit(self.font.render(f"P1 Armor:  {p1_armor}", True, WHITE), (panel_x + 20, eq_y + 20))

        items = self.model.player.inventory
        start_index = max(0, self.model.scroll_offset // self.model.inventory_row_height)
        visible_rows = viewport_h // self.model.inventory_row_height + 1
        end_index = min(len(items), start_index + visible_rows)

        for idx in range(start_index, end_index):
            item = items[idx]
            row_y = viewport_y + (idx - start_index) * self.model.inventory_row_height
            row_rect = pygame.Rect(panel_x + 20, row_y, panel_w - 40, self.model.inventory_row_height - 8)
            pygame.draw.rect(self.screen, (80, 80, 80), row_rect, border_radius=6)
            pygame.draw.rect(self.screen, BLACK, row_rect, 1, border_radius=6)
            if idx == self.inventory_focus_index:
                pygame.draw.rect(self.screen, YELLOW, row_rect, 2, border_radius=6)

            name = f"{item.name} ({item.item_type})"
            desc = item.description
            if item.item_type == "weapon":
                desc += f" | +{getattr(item, 'effect_value', 0)} ATK"
            elif item.item_type == "armor":
                desc += f" | +{getattr(item, 'effect_value', 0)} DEF"
            elif item.item_type == "consumable":
                desc += f" | Restores {getattr(item, 'effect_value', item.value)} HP"
            elif item.item_type == "treasure":
                desc += f" | Sell for {item.value} gold"

            text1 = self.font.render(name, True, WHITE)
            text2 = self.font.render(desc, True, LIGHT_GRAY)
            self.screen.blit(text1, (row_rect.x + 10, row_rect.y + 6))
            self.screen.blit(text2, (row_rect.x + 10, row_rect.y + 28))

        if len(items) * self.model.inventory_row_height > viewport_h:
            bar_h = max(30, int(viewport_h * viewport_h / (len(items) * self.model.inventory_row_height)))
            max_scroll = self.max_inventory_scroll()
            bar_y = viewport_y + int((self.model.scroll_offset / max(1, max_scroll)) * (viewport_h - bar_h))
            pygame.draw.rect(self.screen, LIGHT_GRAY, (panel_x + panel_w - 18, bar_y, 6, bar_h), border_radius=3)

    def draw_quests(self) -> None:
        if not self.model.show_quests:
            return

        panel_x = self.width // 2 - 250
        panel_y = self.height // 2 - 200
        panel_w = 500
        panel_h = 400
        pygame.draw.rect(self.screen, DARK_GRAY, (panel_x, panel_y, panel_w, panel_h), border_radius=10)
        pygame.draw.rect(self.screen, WHITE, (panel_x, panel_y, panel_w, panel_h), 2, border_radius=10)
        self.screen.blit(self.large_font.render("Quests", True, WHITE), (panel_x + 20, panel_y + 15))

        quests_y = panel_y + 70
        for i, quest in enumerate(self.model.quest_log.get_quests()):
            status = "Completed" if getattr(quest, "completed", False) else "In progress"
            qtext = f"{i + 1}. {quest.title} - {status}"
            self.screen.blit(self.font.render(qtext, True, WHITE), (panel_x + 20, quests_y))
            self.screen.blit(self.font.render(f"   {quest.description}", True, LIGHT_GRAY), (panel_x + 20, quests_y + 22))
            self.screen.blit(self.font.render(f"   Reward: {quest.reward}", True, YELLOW), (panel_x + 20, quests_y + 42))
            quests_y += 70

    def draw_loading(self) -> None:
        self.screen.fill(BLACK)
        text = self.title_font.render("Loading...", True, WHITE)
        self.screen.blit(text, text.get_rect(center=(self.width // 2, self.height // 2)))

    def draw_menu(self) -> None:
        self.screen.blit(self.menu_bg, (0, 0))
        title = self.title_font.render("Dungeon Crawler", True, GOLD)
        self.screen.blit(title, title.get_rect(center=(self.width // 2, 140)))

        if self.model.highscore is not None:
            hs = self.font.render(f"Best Time: {self.model.highscore:.1f}s", True, LIGHT_GRAY)
            self.screen.blit(hs, hs.get_rect(center=(self.width // 2, 200)))

        for idx, button in enumerate(self.menu_buttons):
            button.draw(self.screen)
            if idx == self.menu_focus_index:
                pygame.draw.rect(self.screen, YELLOW, button.rect, 3, border_radius=8)

        hint = self.font.render("W/S: Navigate  |  Fist: Select  |  Palm: Start/Pause/Menu", True, LIGHT_GRAY)
        self.screen.blit(hint, hint.get_rect(center=(self.width // 2, self.height - 60)))

        notice = self.font.render("Gesture camera activates when you press Start Game", True, LIGHT_GRAY)
        self.screen.blit(notice, notice.get_rect(center=(self.width // 2, self.height - 85)))

    def draw_game_over(self) -> None:
        self.screen.fill((30, 0, 0))
        line1 = self.title_font.render("You have fallen.", True, RED)
        line2 = self.font.render("Click or press any key to return to Main Menu", True, WHITE)
        self.screen.blit(line1, line1.get_rect(center=(self.width // 2, self.height // 2 - 40)))
        self.screen.blit(line2, line2.get_rect(center=(self.width // 2, self.height // 2 + 20)))

    def draw_victory(self) -> None:
        self.screen.fill((0, 30, 0))
        line1 = self.title_font.render("Dungeon Completed!", True, GOLD)
        if self.model.highscore:
            line2_text = f"Time: {self.model.run_time:.1f}s   Best: {self.model.highscore:.1f}s"
        else:
            line2_text = f"Time: {self.model.run_time:.1f}s"
        line2 = self.font.render(line2_text, True, WHITE)
        line3 = self.font.render("Click or press any key to return to Main Menu", True, WHITE)
        self.screen.blit(line1, line1.get_rect(center=(self.width // 2, self.height // 2 - 60)))
        self.screen.blit(line2, line2.get_rect(center=(self.width // 2, self.height // 2)))
        self.screen.blit(line3, line3.get_rect(center=(self.width // 2, self.height // 2 + 40)))

    def draw_playing(self, paused: bool = False) -> None:
        self.screen.fill(BLACK)
        self.draw_map()
        self.draw_ui_panel()

        if not paused:
            # Active gameplay
            self.draw_buttons()
            if self.model.show_inventory:
                self.draw_inventory()
            if self.model.show_quests:
                self.draw_quests()
            controls_text = "WASD/arrows: move  |  fist: confirm  |  palm/ESC: pause"
            controls = self.font.render(controls_text, True, LIGHT_GRAY)
            self.screen.blit(controls, (20, self.height - 30))
        else:
            # Paused — three exclusive layers: inventory sub-page, quest sub-page, or main menu
            if self.model.show_inventory:
                self.draw_inventory()
                hint = self.font.render("W/S: navigate  |  Enter/Fist: use/equip  |  ESC/Palm: back to pause menu", True, LIGHT_GRAY)
                self.screen.blit(hint, (20, self.height - 30))

            elif self.model.show_quests:
                self.draw_quests()
                hint = self.font.render("ESC/Palm: back to pause menu", True, LIGHT_GRAY)
                self.screen.blit(hint, (20, self.height - 30))

            else:
                # Main pause menu overlay
                overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
                overlay.fill((0, 0, 0, 150))
                self.screen.blit(overlay, (0, 0))

                pause_title = self.title_font.render("PAUSED", True, WHITE)
                self.screen.blit(pause_title, pause_title.get_rect(center=(self.width // 2, self.height // 2 - 130)))

                actions = ["Resume", "Inventory", "Quests", "Main Menu"]
                pl = self.get_pause_layout()
                box_x, box_y, box_w, box_h = pl["box_x"], pl["box_y"], pl["box_w"], pl["box_h"]
                pygame.draw.rect(self.screen, (30, 30, 30), (box_x, box_y, box_w, box_h), border_radius=10)
                pygame.draw.rect(self.screen, WHITE, (box_x, box_y, box_w, box_h), 2, border_radius=10)

                for idx, action in enumerate(actions):
                    y = box_y + 24 + idx * 58
                    color = YELLOW if idx == self.pause_focus_index else WHITE
                    action_text = self.large_font.render(action, True, color)
                    self.screen.blit(action_text, (box_x + 20, y))

                hint = self.font.render("W/S: navigate  |  Enter/Fist: confirm  |  ESC/Palm: resume", True, LIGHT_GRAY)
                self.screen.blit(hint, (20, self.height - 30))

    # ------------------------------------------------------------------ gesture test screen

    def draw_gesture_test(self) -> None:
        self.screen.blit(self.menu_bg, (0, 0))

        CONF_THRESHOLD = 0.70

        # Layout split: 65 % camera | 35 % info panel
        panel_w = int(self.width * 0.35)
        panel_x = self.width - panel_w
        cam_rect = pygame.Rect(10, 10, panel_x - 20, self.height - 20)

        # ── Camera feed (left) ───────────────────────────────────────────────
        pygame.draw.rect(self.screen, (20, 20, 30), cam_rect, border_radius=8)
        pygame.draw.rect(self.screen, WHITE, cam_rect, 1, border_radius=8)

        if self.gesture_frame_surface is not None:
            cam_surf = pygame.transform.smoothscale(
                self.gesture_frame_surface, (cam_rect.width - 2, cam_rect.height - 2))
            self.screen.blit(cam_surf, (cam_rect.x + 1, cam_rect.y + 1))
        else:
            no_cam = self.large_font.render("No Camera Feed", True, LIGHT_GRAY)
            self.screen.blit(no_cam, no_cam.get_rect(center=cam_rect.center))

        # ── Info panel (right) — semi-transparent dark backing ───────────────
        panel_surf = pygame.Surface((panel_w - 10, self.height - 20), pygame.SRCALPHA)
        panel_surf.fill((12, 12, 22, 225))
        self.screen.blit(panel_surf, (panel_x, 10))
        pygame.draw.rect(self.screen, (55, 55, 80),
                         (panel_x, 10, panel_w - 10, self.height - 20), 1, border_radius=6)

        cx_panel = panel_x + (panel_w - 10) // 2
        pad = 14
        y = 22

        # Title
        title = self.title_font.render("Gesture Test", True, GOLD)
        self.screen.blit(title, title.get_rect(centerx=cx_panel, top=y))
        y += title.get_height() + 6

        esc_hint = self.font.render("ESC = back to menu", True, LIGHT_GRAY)
        self.screen.blit(esc_hint, esc_hint.get_rect(centerx=cx_panel, top=y))
        y += esc_hint.get_height() + 2

        disabled_notice = self.font.render("Gesture commands DISABLED during test", True, ORANGE)
        self.screen.blit(disabled_notice, disabled_notice.get_rect(centerx=cx_panel, top=y))
        y += disabled_notice.get_height() + 8

        pygame.draw.line(self.screen, (55, 55, 80),
                         (panel_x + pad, y), (self.width - 14, y))
        y += 10

        # ── Current prediction ───────────────────────────────────────────────
        label      = str(self.gesture_prediction.get("label") or "-")
        confidence = float(self.gesture_prediction.get("confidence") or 0.0)
        hand_on    = bool(self.gesture_prediction.get("hand_present", False))
        cmd_now    = str(self.gesture_prediction.get("command") or "-")

        hdr = self.font.render("Current Gesture", True, WHITE)
        self.screen.blit(hdr, hdr.get_rect(centerx=cx_panel, top=y))
        y += hdr.get_height() + 4

        lbl_col = GREEN if (hand_on and confidence >= CONF_THRESHOLD) else (
                  LIGHT_GRAY if hand_on else (80, 80, 80))
        lbl_surf = self.large_font.render(label.upper(), True, lbl_col)
        self.screen.blit(lbl_surf, lbl_surf.get_rect(centerx=cx_panel, top=y))
        y += lbl_surf.get_height() + 6

        # Confidence bar
        bar_w = panel_w - 10 - pad * 2
        bar_h = 20
        bar_x = panel_x + pad
        pygame.draw.rect(self.screen, DARK_GRAY, (bar_x, y, bar_w, bar_h), border_radius=5)
        fill_px = int(confidence * bar_w)
        if fill_px > 0:
            bar_col = GREEN if confidence >= CONF_THRESHOLD else (
                      ORANGE if confidence >= 0.50 else RED)
            pygame.draw.rect(self.screen, bar_col, (bar_x, y, fill_px, bar_h), border_radius=5)
        pygame.draw.rect(self.screen, WHITE, (bar_x, y, bar_w, bar_h), 1, border_radius=5)
        pct_surf = self.font.render(f"{confidence * 100:.1f}%", True, BLACK)
        self.screen.blit(pct_surf, pct_surf.get_rect(center=(bar_x + bar_w // 2, y + bar_h // 2)))
        y += bar_h + 6

        cmd_surf = self.font.render(f"Command:  {cmd_now}", True, YELLOW)
        self.screen.blit(cmd_surf, cmd_surf.get_rect(centerx=cx_panel, top=y))
        y += cmd_surf.get_height() + 10

        pygame.draw.line(self.screen, (55, 55, 80),
                         (panel_x + pad, y), (self.width - 14, y))
        y += 10

        # ── Gesture → Command mapping table ─────────────────────────────────
        map_hdr = self.font.render("Gesture  >>  Command", True, WHITE)
        self.screen.blit(map_hdr, map_hdr.get_rect(centerx=cx_panel, top=y))
        y += map_hdr.get_height() + 6

        mapping = [
            ("like",    "Thumbs Up",    "UP       move north"),
            ("dislike", "Thumbs Down",  "DOWN     move south"),
            ("one",     "Index Finger", "LEFT     move west"),
            ("fist",    "Fist",         "RIGHT  / Confirm"),
            ("palm",    "Open Palm",    "PAUSE  / Resume"),
        ]
        row_h = 28
        for gesture_key, name, command_desc in mapping:
            is_active = (label == gesture_key and hand_on and confidence >= CONF_THRESHOLD)
            row_rect = pygame.Rect(panel_x + pad - 4, y - 3, panel_w - 10 - pad * 2 + 8, row_h)
            if is_active:
                pygame.draw.rect(self.screen, (30, 80, 30), row_rect, border_radius=5)
                pygame.draw.rect(self.screen, GREEN, row_rect, 1, border_radius=5)
            name_col = GREEN if is_active else WHITE
            desc_col = GREEN if is_active else YELLOW
            self.screen.blit(self.font.render(name,         True, name_col), (panel_x + pad, y))
            self.screen.blit(self.font.render(command_desc, True, desc_col), (panel_x + pad + 130, y))
            y += row_h

        y += 6
        pygame.draw.line(self.screen, (55, 55, 80),
                         (panel_x + pad, y), (self.width - 14, y))
        y += 10

        # ── Recent gesture history (chips) ───────────────────────────────────
        hist_hdr = self.font.render("Recent Gestures (last 30)", True, WHITE)
        self.screen.blit(hist_hdr, hist_hdr.get_rect(centerx=cx_panel, top=y))
        y += hist_hdr.get_height() + 8

        chip_colors = {
            "like":    (0, 160, 0),
            "dislike": (180, 0, 0),
            "one":     (0, 80, 200),
            "fist":    (200, 110, 0),
            "palm":    (100, 0, 160),
        }
        chip_x = panel_x + pad
        chip_y = y
        for hist_lbl in self.gesture_history[-30:]:
            chip_col  = chip_colors.get(hist_lbl, (80, 80, 80))
            chip_surf = self.font.render(hist_lbl, True, WHITE)
            chip_w    = chip_surf.get_width() + 10
            if chip_x + chip_w > self.width - 14:
                chip_x  = panel_x + pad
                chip_y += 24
            pygame.draw.rect(self.screen, chip_col,
                             (chip_x, chip_y, chip_w, 20), border_radius=4)
            self.screen.blit(chip_surf, (chip_x + 5, chip_y + 2))
            chip_x += chip_w + 5

        # ── Back button (always visible at the bottom of the panel) ─────────
        self.gesture_test_back_btn.draw(self.screen)
