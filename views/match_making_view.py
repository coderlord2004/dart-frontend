from threading import Lock
from typing import Any

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtCore import QEvent
from PyQt5.QtGui import QFontDatabase, QFont, QColor
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QApplication,
)
from qasync import asyncSlot
from utils.client_event_helper import ClientEventHelper
from utils.client_helper import ClientHelper
from utils.sync_await import sync_await
from utils.tcp_client import TCPClient


class PlayerTable(QTableWidget):
    new_player_signal: Any = pyqtSignal(dict)
    player_offline_signal: Any = pyqtSignal(dict)

    def __init__(self, client: TCPClient, username: str, on_challenge_sent=None):
        super().__init__()
        self._current_username = username
        self._on_challenge_sent = on_challenge_sent

        self._client_helper = ClientHelper(client)
        self._client_event_helper = ClientEventHelper(client)

        self.setColumnCount(6)
        self.setHorizontalHeaderLabels(
            ["Tên", "Trận", "Thắng", "Thua", "Điểm", "Thách đấu"]
        )
        # Set column widths
        self.setColumnWidth(0, 120)  # Username
        self.setColumnWidth(1, 50)  # Total matches
        self.setColumnWidth(2, 50)  # Wins
        self.setColumnWidth(3, 50)  # Losses
        self.setColumnWidth(4, 70)  # Score
        self.setColumnWidth(5, 100)  # Challenge button

        self._table_lock = Lock()
        self._table_content: set[str] = set()

        self._new_player_online_event = self._client_event_helper.on_new_player_online(
            lambda player: self.new_player_signal.emit(player)
        )

        self._player_offline_event = self._client_event_helper.on_player_go_offline(
            lambda player: self.player_offline_signal.emit(player)
        )

        self.new_player_signal.connect(self._on_new_player)
        self.player_offline_signal.connect(self._on_player_offline)

        self._init_content()

        # Enable hover tracking and install event filter for neon hover effect
        try:
            self.setMouseTracking(True)
            self.viewport().setMouseTracking(True)
            self.installEventFilter(self)
        except Exception:
            pass

        # Keep track of current hovered row for styling
        self._hovered_row = -1

    def _refresh_content(self, players: list[dict]):
        self.setRowCount(len(players))

        for index, player in enumerate(players):
            username = player["username"]
            total_matches = player.get("totalMatches", 0)
            wins = player.get("wins", 0)
            losses = player.get("losses", 0)
            total_score = player.get("totalScore", 0)
            win_rate = player.get("winRate", 0)

            challenge_button = QPushButton("Thách đấu")
            challenge_button.clicked.connect(
                lambda checked=False, u=username: self.send_challenge(u),
            )

            # Set player info
            self.setItem(index, 0, QTableWidgetItem(username))
            self.setItem(index, 1, QTableWidgetItem(str(total_matches)))
            self.setItem(index, 2, QTableWidgetItem(f"{wins} ({win_rate}%)"))
            self.setItem(index, 3, QTableWidgetItem(str(losses)))
            self.setItem(index, 4, QTableWidgetItem(str(total_score)))
            self.setCellWidget(index, 5, challenge_button)

            # Center align numeric columns
            for col in [1, 2, 3, 4]:
                item = self.item(index, col)
                if item:
                    item.setTextAlignment(4 | 128)  # AlignCenter

    @asyncSlot()
    async def send_challenge(self, username: str):
        await self._client_helper.send_challenge(username)
        if self._on_challenge_sent:
            self._on_challenge_sent(username)

    def _init_content(self):
        online_players = sync_await(self._client_helper.get_online_players())
        with self._table_lock:
            # Filter out current user and store full player objects
            filtered_players = [
                player
                for player in online_players
                if player["username"] != self._current_username
            ]

            self._table_content = {player["username"] for player in filtered_players}

            # Sort by win rate descending, then by total score
            sorted_players = sorted(
                filtered_players,
                key=lambda p: (p.get("winRate", 0), p.get("totalScore", 0)),
                reverse=True,
            )

            self._refresh_content(sorted_players)

    def _on_new_player(self, player: dict):
        # Refresh full list to get updated stats
        self._init_content()

    def _on_player_offline(self, player: dict):
        # Refresh full list to get updated stats
        self._init_content()

    def eventFilter(self, obj, event):
        # Handle mouse move over viewport to determine hovered row
        try:
            if event.type() == QEvent.MouseMove:
                pos = event.pos()
                # Map to viewport coordinates if needed
                if obj is self.viewport():
                    table_pos = pos
                else:
                    table_pos = self.viewport().mapFromGlobal(obj.mapToGlobal(pos))
                row = self.rowAt(table_pos.y())
                if row != self._hovered_row:
                    # Clear previous
                    if 0 <= self._hovered_row < self.rowCount():
                        for col in range(self.columnCount()):
                            it = self.item(self._hovered_row, col)
                            if it:
                                it.setBackground(QColor(0,0,0,0))
                    self._hovered_row = row
                    # Highlight new
                    if 0 <= row < self.rowCount():
                        for col in range(self.columnCount()):
                            it = self.item(row, col)
                            if it:
                                it.setBackground(QColor(0,40,60,120))
            elif event.type() in (QEvent.Leave,):
                # Clear highlight on leave
                if 0 <= self._hovered_row < self.rowCount():
                    for col in range(self.columnCount()):
                        it = self.item(self._hovered_row, col)
                        if it:
                            it.setBackground(QColor(0,0,0,0))
                self._hovered_row = -1
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def cleanup(self):
        self._client_event_helper.remove_event(self._player_offline_event)
        self._client_event_helper.remove_event(self._new_player_online_event)


class MatchMakingView(QWidget):
    new_challenge_signal: Any = pyqtSignal(dict)
    start_game_signal: Any = pyqtSignal(dict)

    def __init__(self, client: TCPClient, username: str):
        super().__init__()
        self._tcp_client = client
        self._username = username
        self._last_opponent = None  # Track opponent for game start
        self._is_challenger = False  # Track if we sent the challenge
        self.setWindowTitle("Người chơi online")
        self.resize(900, 560)
        # Apply blue cyberpunk gradient for the whole view
        self.setStyleSheet(
            "QWidget { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #001428, stop:1 #003a7a); color: #e6f7ff; }"
        )

        self._table = PlayerTable(
            self._tcp_client, username, on_challenge_sent=self._on_challenge_sent
        )
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)  # type: ignore
        # Make the table expand to fill the parent's width
        from PyQt5.QtWidgets import QSizePolicy, QHeaderView

        self._table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        try:
            self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        except Exception:
            # Older PyQt versions may use different API; ignore safely
            pass

        # Stats panel for current user
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QGroupBox, QLabel, QSizePolicy

        # The main stats label (info row)
        self.stats_label = QLabel("Đang tải...")
        self.stats_label.setAlignment(Qt.AlignCenter)
        # Neon panel for stats
        self.stats_label.setStyleSheet(
            "font-family: 'Rajdhani', sans-serif; font-size: 14px; padding: 12px;"
            "background: rgba(2,18,34,0.6); border: 1px solid rgba(0,200,255,0.12); border-radius: 8px;"
            "color: #cfeef9;"
        )

        # Header row: left title (stats label for username) and right history button
        header_row = QHBoxLayout()
        header_title = QLabel(f"📊 Thống kê của {username}")
        header_title.setStyleSheet(
            "font-weight: 700; font-size: 18px; font-family: 'Orbitron', sans-serif; color: #9ff7ff;"
        )
        # Try to load embedded fonts from assets/fonts and apply if available
        try:
            import os

            fonts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "fonts"))
            candidates = [
                "Orbitron-Regular.ttf",
                "Rajdhani-Regular.ttf",
                "RobotoMono-Bold.ttf",
            ]
            loaded_family = None
            for fname in candidates:
                path = os.path.join(fonts_dir, fname)
                if os.path.exists(path):
                    id_ = QFontDatabase.addApplicationFont(path)
                    if id_ != -1:
                        families = QFontDatabase.applicationFontFamilies(id_)
                        if families:
                            loaded_family = families[0]
                            break
            if loaded_family:
                header_title.setFont(QFont(loaded_family, 16, QFont.Bold))
        except Exception:
            pass
        header_row.addWidget(header_title)
        header_row.addStretch(1)

        # Neon-styled history button
        self.history_button = QPushButton("🕘 Xem lịch sử đấu")
        self.history_button.setFixedHeight(40)
        self.history_button.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #021627, stop:1 #002a36);"
            " color: #bff7ff; border: 1px solid #00e5ff; padding: 8px; border-radius: 8px; font-weight: 700; }"
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #022a36, stop:1 #003d4a); border: 1px solid #66f0ff; }"
            "QPushButton:pressed { background: #00141a; padding-top: 10px; padding-bottom: 6px; }"
        )
        self.history_button.clicked.connect(self._on_view_history)  # type: ignore
        header_row.addWidget(self.history_button)

        # Stats info row: put stats_label inside a group box for visual separation
        stats_group = QGroupBox()
        stats_layout = QHBoxLayout()
        stats_layout.addWidget(self.stats_label)
        stats_group.setLayout(stats_layout)
        stats_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        stats_group.setStyleSheet(
            "QGroupBox { background: rgba(1,8,12,0.45); border: 1px solid rgba(0,200,255,0.06); border-radius: 10px; padding: 6px; }"
        )

        # Title for player list (next row)
        title_label = QLabel("Danh sách người chơi online")
        title_label.setStyleSheet(
            "font-weight: 700; font-size: 18px; font-family: 'Rajdhani', sans-serif; color: #9ff7ff;"
        )

        # Compose final layout: header_row, stats_group, title_label, then table
        layout = QVBoxLayout()
        layout.addLayout(header_row)
        layout.addWidget(stats_group)
        layout.addWidget(title_label)
        # Add a subtle neon frame around the table
        from PyQt5.QtWidgets import QFrame

        table_frame = QFrame()
        table_frame.setStyleSheet(
            "QFrame { background: rgba(0,0,0,0); border: 1px solid rgba(0,150,255,0.10); border-radius: 8px; }"
        )
        table_layout = QVBoxLayout()
        table_layout.setContentsMargins(6, 6, 6, 6)
        table_layout.addWidget(self._table)
        table_frame.setLayout(table_layout)

        # Style the player table: dark header with white text to stand out
        try:
            self._table.setStyleSheet(
                "QTableWidget { background: rgba(2,12,22,0.55); color: #e6f7ff; gridline-color: rgba(0,150,255,0.06); }"
                "QHeaderView::section { background-color: #041424; color: white; font-weight: 700; padding: 6px; border: none; }"
                "QTableWidget::item { padding: 6px; }"
            )
        except Exception:
            pass

        layout.addWidget(table_frame)
        self.setLayout(layout)

        self._client_event_helper = ClientEventHelper(self._tcp_client)
        self._client_helper = ClientHelper(self._tcp_client)

        # Update stats (after _client_helper is initialized)
        self._update_user_stats()

        self.new_challenge_signal.connect(self.on_new_challenge)
        self.start_game_signal.connect(self.on_start_game)

        self._on_received_challenge_event = (
            self._client_event_helper.on_received_challenge(
                lambda player: self.new_challenge_signal.emit(player)
            )
        )

        self._on_start_game_event = self._client_event_helper.on_start_game(
            lambda body: self.start_game_signal.emit(body)
        )

    def on_new_challenge(self, body: dict):
        from_username, challenge_id = body["from"], body["challengeId"]
        reply = QMessageBox.question(
            self,
            "Lời thách đấu",
            f"Bạn nhận được lời thách đấu từ {from_username}!\nBạn có muốn chấp nhận?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        new_status = "declined"
        if reply == QMessageBox.Yes:
            new_status = "accepted"
            self._last_opponent = from_username  # Store for game start
            self._is_challenger = False  # We are the receiver

        try:
            sync_await(self._client_helper.answer_challenge(challenge_id, new_status))
        except Exception as e:
            print(f"Lỗi khi trả lời thách đấu: {e}")
            QMessageBox.warning(self, "Lỗi", f"Không thể trả lời thách đấu: {e}")

    def _on_challenge_sent(self, opponent: str):
        """Callback khi gửi challenge để lưu opponent info"""
        self._last_opponent = opponent
        self._is_challenger = True  # We sent the challenge

    def on_start_game(self, body):
        from .dart_board_view import DartBoardView

        print(f"[DEBUG] startGame event received")
        print(f"[DEBUG] body = {body}, type = {type(body)}")
        print(f"[DEBUG] _last_opponent = {self._last_opponent}")
        print(f"[DEBUG] _is_challenger = {self._is_challenger}")

        # Backend có thể gửi body dạng dict {"id": match_id} hoặc trực tiếp là match_id
        if isinstance(body, dict):
            match_id = body.get("id")
        else:
            match_id = body

        if match_id is None:
            print(f"[ERROR] No match_id in startGame body: {body}")
            QMessageBox.warning(self, "Lỗi", "Không nhận được ID trận đấu!")
            return

        # Opponent được track từ lúc gửi/nhận challenge
        opponent = self._last_opponent
        if not opponent:
            print(f"[ERROR] No opponent tracked")
            QMessageBox.warning(self, "Lỗi", "Không xác định được đối thủ!")
            return

        # Người gửi challenge (from) sẽ đi trước
        is_first = self._is_challenger

        self.game_view = DartBoardView(
            client=self._tcp_client,
            username=self._username,
            opponent=opponent,
            is_first=is_first,
            match_id=match_id,
        )
        # Kết nối signal để quay lại lobby khi game kết thúc
        self.game_view.game_ended_signal.connect(self._on_game_ended)
        self.game_view.show()
        self.hide()

        # Reset opponent tracking
        self._last_opponent = None
        self._is_challenger = False

    def _update_user_stats(self):
        """Cập nhật thống kê của user hiện tại"""
        try:
            print(f"[DEBUG] Fetching online players for stats...")
            online_players = sync_await(self._client_helper.get_online_players())
            print(f"[DEBUG] Got {len(online_players)} players")

            # Tìm stats của current user
            user_stats = None
            for player in online_players:
                if player.get("username") == self._username:
                    user_stats = player
                    print(f"[DEBUG] Found current user stats: {user_stats}")
                    break

            if user_stats:
                total_matches = user_stats.get("totalMatches", 0)
                wins = user_stats.get("wins", 0)
                losses = user_stats.get("losses", 0)
                total_score = user_stats.get("totalScore", 0)
                win_rate = user_stats.get("winRate", 0)

                stats_text = (
                    f"🎯 Trận: {total_matches} | "
                    f"✅ Thắng: {wins} ({win_rate}%) | "
                    f"❌ Thua: {losses} | "
                    f"⭐ Tổng điểm: {total_score}"
                )
                print(f"[DEBUG] Setting stats text: {stats_text}")
                self.stats_label.setText(stats_text)
            else:
                # User chưa có trong online list hoặc chưa chơi trận nào
                print(
                    f"[DEBUG] User {self._username} not found in online players, showing default"
                )
                self.stats_label.setText(
                    "🎯 Trận: 0 | ✅ Thắng: 0 (0%) | ❌ Thua: 0 | ⭐ Tổng điểm: 0"
                )
        except Exception as e:
            import traceback

            print(f"[ERROR] Error loading user stats: {e}")
            print(traceback.format_exc())
            self.stats_label.setText(f"Lỗi tải thống kê: {str(e)[:50]}")

    def _on_view_history(self):
        """Fetch match history from backend and display it in a dialog."""
        try:
            history = sync_await(self._client_helper.get_match_history())
        except Exception as e:
            QMessageBox.warning(self, "Lỗi", f"Không thể tải lịch sử đấu: {e}")
            return

        # Create a dialog to show history
        from PyQt5.QtWidgets import QDialog, QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout

        dialog = QDialog(self)
        dialog.setWindowTitle("Lịch sử đấu")
        dialog.resize(700, 400)

        # Apply blue cyberpunk style to the history dialog and table header
        dialog.setStyleSheet(
            "QWidget { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #001428, stop:1 #003a7a); color: #e6f7ff; }"
            "QTableWidget { background: rgba(2,12,22,0.60); color: #e6f7ff; gridline-color: rgba(0,150,255,0.06); }"
            "QHeaderView::section { background-color: #041424; color: white; font-weight: 700; padding: 6px; border: none; }"
            "QTableWidget::item { padding: 6px; }"
            "QTableWidget::item:selected { background: rgba(0,150,255,120); color: #00141a; }"
        )

        table = QTableWidget()
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels([
            "Match ID",
            "Thời gian (VN)",
            "Đối thủ",
            "Kết quả",
            "Điểm bạn",
            "Điểm đối thủ",
        ])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        # Ensure the table header and rows use the same theme explicitly
        try:
            table.setStyleSheet(
                "QTableWidget { background: rgba(2,12,22,0.60); color: #e6f7ff; }"
                "QHeaderView::section { background-color: #041424; color: white; font-weight: 700; padding: 6px; border: none; }"
                "QTableWidget::item { padding: 6px; }"
                "QTableWidget::item:selected { background: rgba(0,150,255,120); color: #00141a; }"
            )
        except Exception:
            pass

        table.setRowCount(len(history))
        for i, match in enumerate(history):
            match_id = match.get("matchId")
            played_at = match.get("playedAt")
            opponent = match.get("opponent")
            forfeited_by = match.get("forfeitedBy")
            totals = match.get("totals", {})

            # Determine scores for current user and opponent
            my_score = totals.get(self._username, 0)
            opp_score = totals.get(opponent, 0)

            if forfeited_by is not None:
                if forfeited_by == self._username:
                    result = "Bạn đầu hàng"
                else:
                    result = "Đối thủ đầu hàng"
            else:
                if my_score > opp_score:
                    result = "Thắng"
                elif my_score < opp_score:
                    result = "Thua"
                else:
                    result = "Hòa"

            # Convert played_at (assume UTC string) to VN timezone (+7)
            try:
                from datetime import datetime, timedelta

                # Try parsing common ISO formats, fallback to raw string
                try:
                    dt = datetime.fromisoformat(played_at)
                except Exception:
                    try:
                        # remove Z if present
                        ds = played_at.rstrip('Z')
                        dt = datetime.fromisoformat(ds)
                    except Exception:
                        dt = None

                if dt is not None:
                    dt_vn = dt + timedelta(hours=7)
                    played_at_str = dt_vn.strftime('%Y-%m-%d %H:%M:%S')
                else:
                    played_at_str = str(played_at)
            except Exception:
                played_at_str = str(played_at)

            table.setItem(i, 0, QTableWidgetItem(str(match_id)))
            table.setItem(i, 1, QTableWidgetItem(played_at_str))
            table.setItem(i, 2, QTableWidgetItem(str(opponent)))
            table.setItem(i, 3, QTableWidgetItem(result))
            table.setItem(i, 4, QTableWidgetItem(str(my_score)))
            table.setItem(i, 5, QTableWidgetItem(str(opp_score)))

        layout = QVBoxLayout()
        layout.addWidget(table)
        dialog.setLayout(layout)

        dialog.exec_()

    def _on_game_ended(self):
        """Xử lý khi game kết thúc - quay lại lobby"""
        print("[DEBUG] Game ended, returning to lobby")
        # Đóng game view
        if hasattr(self, "game_view") and self.game_view:
            self.game_view.close()
            self.game_view = None
        # Hiển thị lại lobby
        self.show()
        # Refresh danh sách người chơi và stats
        self._table._init_content()
        self._update_user_stats()

    def cleanup(self):
        self._table.cleanup()
        self._client_event_helper.remove_event(self._on_received_challenge_event)
        self._client_event_helper.remove_event(self._on_start_game_event)

    def closeEvent(self, event):
        """Ensure proper cleanup when the matchmaking window is closed via the window X button."""
        try:
            # run internal cleanup
            try:
                self.cleanup()
            except Exception:
                pass

            # Close the TCP client if we own it
            try:
                if hasattr(self, '_tcp_client') and self._tcp_client:
                    if hasattr(self._tcp_client, 'close'):
                        try:
                            self._tcp_client.close()
                        except Exception:
                            pass
            except Exception:
                pass

            # Quit the QApplication to stop the event loop and allow process exit
            try:
                app = QApplication.instance()
                if app is not None:
                    app.quit()
            except Exception:
                pass
        finally:
            super().closeEvent(event)
