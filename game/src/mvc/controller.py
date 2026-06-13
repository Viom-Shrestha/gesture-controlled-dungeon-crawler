import time
from typing import Optional

import pygame

from gesture import GestureInferenceService
from mvc.constants import (
    DEFAULT_CAMERA_INDEX,
    DEFAULT_MODEL_PATH,
    GESTURE_COMMAND_COOLDOWN_MS,
    GESTURE_CONFIDENCE_THRESHOLD,
    Command,
    GameState,
)
from mvc.model import GameModel
from mvc.view import GameView


class DungeonCrawlerController:
    """Controller layer: unified keyboard + gesture command handling and game loop."""

    def __init__(self, difficulty: str = "normal"):
        pygame.init()
        try:
            pygame.mixer.init()
        except Exception:
            pass

        self.model = GameModel(difficulty)
        self.view = GameView(self.model)

        self.menu_focus_index = 0
        self.play_focus_index = 0
        self.pause_focus_index = 0
        self.inventory_focus_index = 0

        self.gesture_service = GestureInferenceService(
            model_path=DEFAULT_MODEL_PATH,
            camera_index=DEFAULT_CAMERA_INDEX,
            confidence_threshold=GESTURE_CONFIDENCE_THRESHOLD,
            cooldown_ms=GESTURE_COMMAND_COOLDOWN_MS,
        )
        # Camera starts when the player presses Start Game, not at launch

    def _start_new_run(self) -> None:
        self.gesture_service.start()  # no-op if already running
        self.model.start_new_run()
        self.view.reload_monster_sprites()
        self.view.rebuild_tile_variants()
        self.play_focus_index = 0
        self.inventory_focus_index = 0

    def _menu_actions_count(self) -> int:
        return len(self.view.menu_buttons)

    def _play_actions_count(self) -> int:
        return len(self.view.play_buttons) + (1 if self.view.quit_button else 0)

    def _ensure_inventory_focus_visible(self) -> None:
        row_h = self.model.inventory_row_height
        layout = self.view.get_inventory_layout()
        viewport_h = layout["viewport_h"]
        top_px = self.model.scroll_offset
        bottom_px = top_px + viewport_h - row_h
        focus_px = self.inventory_focus_index * row_h

        if focus_px < top_px:
            self.model.scroll_offset = max(0, focus_px)
        elif focus_px > bottom_px:
            max_scroll = self.view.max_inventory_scroll()
            self.model.scroll_offset = min(max_scroll, max(0, focus_px - viewport_h + row_h))

    def _map_key_to_command(self, event: pygame.event.Event) -> Optional[Command]:
        if event.type != pygame.KEYDOWN:
            return None

        if event.key in (pygame.K_w, pygame.K_UP):
            return Command.UP
        if event.key in (pygame.K_s, pygame.K_DOWN):
            return Command.DOWN
        if event.key in (pygame.K_a, pygame.K_LEFT):
            return Command.LEFT
        if event.key in (pygame.K_d, pygame.K_RIGHT):
            return Command.RIGHT
        if event.key in (pygame.K_RETURN, pygame.K_SPACE):
            return Command.SELECT
        if event.key == pygame.K_ESCAPE:
            return Command.MASTER_TOGGLE
        return None

    def _command_from_string(self, command_name: str) -> Optional[Command]:
        try:
            return Command[command_name]
        except Exception:
            return None

    def _apply_menu_command(self, command: Command) -> None:
        count = self._menu_actions_count()
        if count <= 0:
            return

        if command == Command.UP:
            self.menu_focus_index = (self.menu_focus_index - 1) % count
        elif command == Command.DOWN:
            self.menu_focus_index = (self.menu_focus_index + 1) % count
        elif command in (Command.LEFT, Command.RIGHT):
            focused = self.view.menu_buttons[self.menu_focus_index]
            if focused.text.startswith("Difficulty"):
                focused.text = f"Difficulty: {self.model.cycle_difficulty().capitalize()}"
        elif command == Command.SELECT:
            focused = self.view.menu_buttons[self.menu_focus_index]
            if focused.text.startswith("Start"):
                self._start_new_run()
            elif focused.text.startswith("Difficulty"):
                focused.text = f"Difficulty: {self.model.cycle_difficulty().capitalize()}"
            elif focused.text == "Gesture Test":
                self.gesture_service.start()  # camera needed for testing
                self.model.state = GameState.GESTURE_TEST
            elif focused.text == "Quit":
                self.model.state = GameState.QUIT
        elif command == Command.MASTER_TOGGLE:
            # A on main menu = jump focus to Quit (the natural "back" destination)
            quit_idx = next(
                (i for i, b in enumerate(self.view.menu_buttons) if b.text == "Quit"), -1
            )
            if quit_idx >= 0:
                self.menu_focus_index = quit_idx

    def _apply_play_command(self, command: Command, source_label: Optional[str] = None) -> None:
        if self.model.show_inventory:
            items_count = len(self.model.player.inventory)
            if items_count > 0:
                if command == Command.UP:
                    self.inventory_focus_index = max(0, self.inventory_focus_index - 1)
                    self._ensure_inventory_focus_visible()
                elif command == Command.DOWN:
                    self.inventory_focus_index = min(items_count - 1, self.inventory_focus_index + 1)
                    self._ensure_inventory_focus_visible()
                elif command == Command.SELECT:
                    self.model.use_inventory_item(self.inventory_focus_index, mouse_button=1)
                elif command in (Command.RIGHT, Command.LEFT):
                    self.model.use_inventory_item(self.inventory_focus_index, mouse_button=3)
            if command == Command.MASTER_TOGGLE:
                self.model.show_inventory = False
            return

        if self.model.show_quests:
            if command == Command.MASTER_TOGGLE:
                self.model.show_quests = False
            return

        if command == Command.MASTER_TOGGLE:
            self.pause_focus_index = 0
            self.model.state = GameState.PAUSED
            return

        if command == Command.UP:
            self.view.set_actor_direction(1, 0, -1)
            self.model.move_actor(self.model.player, 0, -1)
        elif command == Command.DOWN:
            self.view.set_actor_direction(1, 0, 1)
            self.model.move_actor(self.model.player, 0, 1)
        elif command == Command.LEFT:
            self.view.set_actor_direction(1, -1, 0)
            self.model.move_actor(self.model.player, -1, 0)
        elif command == Command.RIGHT:
            self.view.set_actor_direction(1, 1, 0)
            self.model.move_actor(self.model.player, 1, 0)
        elif command == Command.SELECT:
            action_count = self._play_actions_count()
            if action_count <= 0:
                return
            focused_index = self.play_focus_index % action_count
            if focused_index < len(self.view.play_buttons):
                button = self.view.play_buttons[focused_index]
                if button.text == "Inventory":
                    self.model.show_inventory = not self.model.show_inventory
                    self.model.show_quests = False
                    if self.model.show_inventory:
                        self.inventory_focus_index = min(self.inventory_focus_index, max(0, len(self.model.player.inventory) - 1))
                        self._ensure_inventory_focus_visible()
                elif button.text == "Quests":
                    self.model.show_quests = not self.model.show_quests
                    self.model.show_inventory = False
                elif button.text == "Undo":
                    self.model.undo_move()
            else:
                self._start_new_run()
                self.model.state = GameState.MENU

    def _apply_paused_command(self, command: Command) -> None:
        pause_actions = ["Resume", "Inventory", "Quests", "Main Menu"]
        count = len(pause_actions)

        # Inventory sub-page (opened from pause menu)
        if self.model.show_inventory:
            items_count = len(self.model.player.inventory)
            if items_count > 0:
                if command == Command.UP:
                    self.inventory_focus_index = max(0, self.inventory_focus_index - 1)
                    self._ensure_inventory_focus_visible()
                elif command == Command.DOWN:
                    self.inventory_focus_index = min(items_count - 1, self.inventory_focus_index + 1)
                    self._ensure_inventory_focus_visible()
                elif command == Command.SELECT:
                    self.model.use_inventory_item(self.inventory_focus_index, mouse_button=1)
            # ESC/palm closes sub-page and returns to pause menu, not to playing
            if command == Command.MASTER_TOGGLE:
                self.model.show_inventory = False
            return

        # Quests sub-page (opened from pause menu)
        if self.model.show_quests:
            if command in (Command.MASTER_TOGGLE, Command.SELECT):
                self.model.show_quests = False
            return

        # Main pause menu — W/S navigate, Enter/Fist confirm, ESC/Palm resume
        if command == Command.UP:
            self.pause_focus_index = (self.pause_focus_index - 1) % count
        elif command == Command.DOWN:
            self.pause_focus_index = (self.pause_focus_index + 1) % count
        elif command == Command.MASTER_TOGGLE:
            self.model.state = GameState.PLAYING
        elif command == Command.SELECT:
            current = pause_actions[self.pause_focus_index]
            if current == "Resume":
                self.model.state = GameState.PLAYING
            elif current == "Inventory":
                self.model.show_inventory = True
                self.model.show_quests = False
                self.inventory_focus_index = min(self.inventory_focus_index, max(0, len(self.model.player.inventory) - 1))
                self._ensure_inventory_focus_visible()
            elif current == "Quests":
                self.model.show_quests = True
                self.model.show_inventory = False
            elif current == "Main Menu":
                self.model.show_inventory = False
                self.model.show_quests = False
                self.model.state = GameState.MENU

    def _apply_end_screen_command(self, command: Command) -> None:
        if command in (Command.SELECT, Command.MASTER_TOGGLE, Command.UP, Command.DOWN, Command.LEFT, Command.RIGHT):
            self.model.state = GameState.MENU

    def _normalize_command(self, command: Command, label: Optional[str]) -> Command:
        if label == "fist" and (self.model.show_inventory or self.model.show_quests):
            return Command.SELECT
        if label == "fist" and self.model.state in (
            GameState.MENU, GameState.PAUSED, GameState.GESTURE_TEST,
            GameState.GAME_OVER, GameState.VICTORY,
        ):
            return Command.SELECT
        return command

    def _dispatch_command(self, command: Command, label: Optional[str] = None) -> None:
        command = self._normalize_command(command, label)

        # A (LEFT) = back/cancel, D (RIGHT) = confirm/select — everywhere except
        # pure gameplay movement (no overlay open).
        in_pure_movement = (
            self.model.state == GameState.PLAYING
            and not self.model.show_inventory
            and not self.model.show_quests
        )
        if not in_pure_movement:
            if command == Command.RIGHT:
                command = Command.SELECT
            elif command == Command.LEFT:
                command = Command.MASTER_TOGGLE

        if self.model.state == GameState.MENU:
            self._apply_menu_command(command)
        elif self.model.state == GameState.PLAYING:
            self._apply_play_command(command, label)
        elif self.model.state == GameState.PAUSED:
            self._apply_paused_command(command)
        elif self.model.state == GameState.GESTURE_TEST:
            # Gesture commands are fully blocked in test mode.
            # label is None only for keyboard events; gestures always carry a label string.
            if label is None and command == Command.MASTER_TOGGLE:
                self.model.state = GameState.MENU
        elif self.model.state in (GameState.GAME_OVER, GameState.VICTORY):
            self._apply_end_screen_command(command)

    def _handle_pause_mouse(self, event: pygame.event.Event) -> None:
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if self.model.show_inventory or self.model.show_quests:
            return
        layout = self.view.get_pause_layout()
        box_x, box_y, box_w = layout["box_x"], layout["box_y"], layout["box_w"]
        pause_actions = ["Resume", "Inventory", "Quests", "Main Menu"]
        for idx in range(len(pause_actions)):
            item_rect = pygame.Rect(box_x + 10, box_y + 24 + idx * 58, box_w - 20, 58)
            if item_rect.collidepoint(event.pos):
                self.pause_focus_index = idx
                self._dispatch_command(Command.SELECT)
                return

    def _handle_mouse_events(self, event: pygame.event.Event) -> None:
        if self.model.state == GameState.GESTURE_TEST:
            if self.view.gesture_test_back_btn.handle_event(event):
                self.model.state = GameState.MENU
            return

        if self.model.state == GameState.PAUSED:
            self._handle_pause_mouse(event)
            return

        if self.model.state == GameState.MENU:
            for idx, button in enumerate(self.view.menu_buttons):
                clicked = button.handle_event(event)
                if clicked:
                    self.menu_focus_index = idx
                    self._dispatch_command(Command.SELECT)

        elif self.model.state == GameState.PLAYING:
            if event.type == pygame.MOUSEMOTION:
                for button in self.view.play_buttons:
                    button.handle_event(event)
                if self.view.quit_button:
                    self.view.quit_button.handle_event(event)
                return

            if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
                return

            for i, button in enumerate(self.view.play_buttons):
                if button.handle_event(event):
                    self.play_focus_index = i
                    self._dispatch_command(Command.SELECT)
                    return

            if self.view.quit_button and self.view.quit_button.handle_event(event):
                self.play_focus_index = len(self.view.play_buttons)
                self._dispatch_command(Command.SELECT)
                return

            item_index = self.view.inventory_item_index_at(event.pos)
            if item_index is not None:
                self.inventory_focus_index = item_index
                self.model.use_inventory_item(item_index, mouse_button=1)

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.model.state = GameState.QUIT
                continue

            if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                self._handle_mouse_events(event)
                continue

            command = self._map_key_to_command(event)
            if command is not None:
                self._dispatch_command(command)

        for g_event in self.gesture_service.poll_commands():
            cmd = self._command_from_string(g_event.get("command", ""))
            if cmd is not None:
                self._dispatch_command(cmd, g_event.get("label"))

    def _update_view_runtime_context(self) -> None:
        prediction = self.gesture_service.get_prediction()
        self.view.set_focus_state(
            menu_focus=self.menu_focus_index,
            play_focus=self.play_focus_index,
            pause_focus=self.pause_focus_index,
            inventory_focus=self.inventory_focus_index,
        )
        self.view.set_gesture_runtime(
            frame_surface=self.gesture_service.get_frame_surface(),
            prediction=prediction,
            status=self.gesture_service.status,
        )

    def run(self) -> None:
        while True:
            self._handle_events()
            if self.model.state == GameState.QUIT:
                break

            self._update_view_runtime_context()

            if self.model.state == GameState.LOADING:
                self.view.draw_loading()
                if time.time() - self.model.loading_start >= self.model.loading_duration:
                    pygame.display.flip()
                    pygame.time.delay(700)
                    self.model.state = GameState.MENU
            elif self.model.state == GameState.MENU:
                self.view.draw_menu()
            elif self.model.state == GameState.PLAYING:
                if not self.model.player.is_alive():
                    self.model.state = GameState.GAME_OVER
                    self.view.draw_game_over()
                else:
                    self.view.draw_playing()
            elif self.model.state == GameState.PAUSED:
                self.view.draw_playing(paused=True)
            elif self.model.state == GameState.GESTURE_TEST:
                self.view.draw_gesture_test()
            elif self.model.state == GameState.GAME_OVER:
                self.view.draw_game_over()
            elif self.model.state == GameState.VICTORY:
                self.view.draw_victory()

            pygame.display.flip()
            self.view.clock.tick(60)

        self.gesture_service.stop()
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        pygame.quit()


def main() -> None:
    controller = DungeonCrawlerController("normal")
    controller.run()


if __name__ == "__main__":
    main()
