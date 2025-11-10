from typing import override

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtGui import QPixmap
from utils.client_helper import ClientHelper
from utils.sync_await import sync_await
from utils.tcp_client import TCPClient
from utils.validators import translate_error_message

from views.match_making_view import MatchMakingView


class LoginView(QWidget):
    go_to_register = pyqtSignal()

    def __init__(self, client: TCPClient):
        super().__init__()
        self._add_component()

        # Add a QLabel that displays the background pixmap scaled to cover the window
        self._bg_pixmap = None
        self._bg_label = None
        try:
            import os

            bg_path = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "assets", "demo_background.jpg")
            )
            if os.path.exists(bg_path):
                self._bg_pixmap = QPixmap(bg_path)
                if not self._bg_pixmap.isNull():
                    self._bg_label = QLabel(self)
                    self._bg_label.setScaledContents(False)
                    self._bg_label.setPixmap(
                        self._bg_pixmap.scaled(
                            self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                        )
                    )
                    self._bg_label.setGeometry(0, 0, self.width(), self.height())
                    self._bg_label.setAttribute(Qt.WA_TransparentForMouseEvents)
                    self._bg_label.lower()
        except Exception:
            self._bg_pixmap = None
            self._bg_label = None

        self.setWindowTitle("Login Form")

        self.button_login.clicked.connect(self.handle_login)  # type: ignore
        # When user clicks 'Đăng ký ngay', open RegisterView and hide this login view.
        # Use lazy import to avoid circular import issues.
        self.button_register.clicked.connect(self._open_register_view)  # type: ignore

        self._tcp_client = client
        self._client_helper = ClientHelper(self._tcp_client)

        self.match_making_view = None

    def handle_login(self):
        username = self.input_username.text().strip()
        password = self.input_password.text()

        try:
            sync_await(self._client_helper.login(username, password))

            QMessageBox.information(self, "Thành công", "Đăng nhập thành công!")

            self.close()

            self.match_making_view = MatchMakingView(self._tcp_client, username)
            self.match_making_view.show()

        except Exception as e:
            error_message = translate_error_message(str(e))
            QMessageBox.warning(self, "Đăng nhập thất bại", error_message)
            self.input_password.clear()
            self.input_password.setFocus()

        finally:
            # Re-enable button
            self.button_login.setEnabled(True)
            self.button_login.setText("Đăng nhập")

    def _open_register_view(self):
        # Lazy import to avoid circular import
        from views.register_view import RegisterView

        # If this LoginView was opened by an existing RegisterView, that
        # RegisterView may have attached a callback on this instance named
        # `_on_go_to_register`. Call it to return to the original RegisterView
        # instead of creating a fresh one.
        if hasattr(self, "_on_go_to_register") and callable(self._on_go_to_register):
            # Disable register button to avoid re-entrance
            self.button_register.setEnabled(False)
            # Hide login and call the register callback which will show it
            self.hide()
            try:
                self._on_go_to_register()
            finally:
                self.button_register.setEnabled(True)
            return

        # Otherwise create a new RegisterView instance as before
        self.button_register.setEnabled(False)
        self.register_view = RegisterView(self._tcp_client)

        # When register view requests to go back to login, show this window again
        def _on_go_to_login():
            try:
                self.register_view.close()
            except Exception:
                pass
            self.button_register.setEnabled(True)
            self.show()

        self.register_view.go_to_login.connect(_on_go_to_login)  # type: ignore

        # Hide login and show register
        self.hide()
        self.register_view.show()

    @override
    def resizeEvent(self, a0):
        # Rescale background pixmap to cover
        try:
            if self._bg_pixmap and self._bg_label:
                scaled = self._bg_pixmap.scaled(
                    self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                )
                self._bg_label.setPixmap(scaled)
                self._bg_label.setGeometry(0, 0, self.width(), self.height())
                self._bg_label.lower()
        except Exception:
            pass
        self.center_container()
        super().resizeEvent(a0)

    def center_container(self):
        parent_width = self.width()
        parent_height = self.height()
        container_x = (parent_width - self.container_width) // 2
        container_y = (parent_height - self.container_height) // 2
        self.container.setGeometry(
            container_x, container_y, self.container_width, self.container_height
        )

    def _add_component(self):
        self.label_username = QLabel("Username:")
        self.input_username = QLineEdit()
        self.input_username.setPlaceholderText("Nhập username")
        self.input_username.setFixedHeight(40)

        self.label_password = QLabel("Password:")
        self.input_password = QLineEdit()
        self.input_password.setPlaceholderText("Nhập password")
        self.input_password.setFixedHeight(40)
        self.input_password.setEchoMode(QLineEdit.Password)

        self.button_login = QPushButton("Đăng nhập")
        self.button_login.setStyleSheet("background-color: #2196F3; color: white;")
        self.button_login.setFixedWidth(100)
        self.button_login.setFixedHeight(40)
        self.button_login.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.label_button_register = QLabel("Chưa có tài khoản?")
        self.button_register = QPushButton("Đăng ký ngay")
        self.button_register.setStyleSheet("background-color: #4CAF50; color: white;")
        self.button_register.setFixedWidth(100)
        self.button_register.setFixedHeight(40)
        self.button_register.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        layout = QVBoxLayout()

        username_row = QHBoxLayout()
        username_row.addWidget(self.label_username)
        username_row.addWidget(self.input_username)
        layout.addLayout(username_row)

        password_row = QHBoxLayout()
        password_row.addWidget(self.label_password)
        password_row.addWidget(self.input_password)
        layout.addLayout(password_row)

        login_row = QHBoxLayout()
        login_row.addStretch(1)
        login_row.addWidget(self.button_login)
        login_row.addStretch(1)
        layout.addLayout(login_row)

        register_row = QHBoxLayout()
        register_row.addStretch(1)
        register_row.addWidget(self.label_button_register)
        register_row.addWidget(self.button_register)
        register_row.addStretch(1)
        layout.addLayout(register_row)

        self.container_width = 380
        self.container_height = 250
        self.container = QWidget(self)
        self.container.setObjectName("loginContainer")
        self.container.setStyleSheet("""
            #loginContainer {
                background-color: rgba(0, 0, 0, 0.7);
                color: white;
                border-radius: 8px;
            }
            #loginContainer QLabel, #loginContainer QPushButton {
                color: white;
                font-size: 14px;
            }
            #loginContainer QLineEdit {
                background-color: rgba(0, 0, 0, 0.3);
                color: white;
                border-radius: 5px;
                padding: 5px;
                font-size: 14px;
            }
        """)
        self.container.setLayout(layout)
        self.center_container()
