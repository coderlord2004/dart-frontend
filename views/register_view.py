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
from qasync import asyncSlot
from utils.client_helper import ClientHelper
from utils.tcp_client import TCPClient
from utils.validators import (
    translate_error_message,
    validate_password,
    validate_password_match,
    validate_username,
)


class RegisterView(QWidget):
    go_to_login = pyqtSignal()

    def __init__(self, client: TCPClient):
        super().__init__()
        self._add_component()

        # When user clicks 'Đăng nhập ngay', open LoginView and hide this register view.
        # Use lazy import to avoid circular import issues.
        self.button_login.clicked.connect(self._open_login_view)

        # Keep reference to raw TCP client for navigation
        self._tcp_client = client
        self._client_helper = ClientHelper(client)

        # Set background image on root widget and scale to cover (like CSS object-fit: cover)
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

    @asyncSlot()
    async def handle_register(self):
        username = self.input_username.text().strip()
        password = self.input_password.text()
        confirm_password = self.input_confirm_password.text()

        # Validation using validators utility
        is_valid, error_msg = validate_username(username)
        if not is_valid:
            QMessageBox.warning(self, "Lỗi", error_msg)
            self.input_username.setFocus()
            return

        is_valid, error_msg = validate_password(password)
        if not is_valid:
            QMessageBox.warning(self, "Lỗi", error_msg)
            self.input_password.setFocus()
            return

        if not confirm_password:
            QMessageBox.warning(self, "Lỗi", "Vui lòng xác nhận password!")
            self.input_confirm_password.setFocus()
            return

        is_valid, error_msg = validate_password_match(password, confirm_password)
        if not is_valid:
            QMessageBox.warning(self, "Lỗi", error_msg)
            self.input_confirm_password.clear()
            self.input_confirm_password.setFocus()
            return

        # Disable button during registration
        self.button_register.setEnabled(False)
        self.button_register.setText("Đang đăng ký...")

        try:
            await self._client_helper.sign_up(
                username=username,
                password=password,
            )

            QMessageBox.information(
                self,
                "Thành công",
                "Đăng ký thành công! Bạn có thể đăng nhập ngay bây giờ.",
            )

            self.close()
            self.go_to_login.emit()

        except ValueError as e:
            error_message = translate_error_message(str(e))
            QMessageBox.warning(self, "Đăng ký thất bại", error_message)
            self.input_password.clear()
            self.input_confirm_password.clear()
            self.input_username.setFocus()
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi kết nối: {str(e)}")
        finally:
            # Re-enable button
            self.button_register.setEnabled(True)
            self.button_register.setText("Đăng ký")

    def center_container(self):
        parent_width = self.width()
        parent_height = self.height()
        container_x = (parent_width - self.container_width) // 2
        container_y = (parent_height - self.container_height) // 2
        self.container.setGeometry(
            container_x, container_y, self.container_width, self.container_height
        )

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

    def _add_component(self):
        self.setWindowTitle("Register Form")

        self.label_username = QLabel("Username:")
        self.input_username = QLineEdit()
        self.input_username.setPlaceholderText("Nhập username (3-20 ký tự)")
        self.input_username.setFixedHeight(40)

        self.label_password = QLabel("Password:")
        self.input_password = QLineEdit()
        self.input_password.setPlaceholderText("Nhập password (tối thiểu 6 ký tự)")
        self.input_password.setFixedHeight(40)
        self.input_password.setEchoMode(QLineEdit.Password)

        self.label_confirm_password = QLabel("Xác nhận:")
        self.input_confirm_password = QLineEdit()
        self.input_confirm_password.setPlaceholderText("Nhập lại password")
        self.input_confirm_password.setFixedHeight(40)
        self.input_confirm_password.setEchoMode(QLineEdit.Password)

        self.button_register = QPushButton("Đăng ký")
        self.button_register.setStyleSheet("background-color: #4CAF50; color: white;")
        self.button_register.setFixedWidth(100)
        self.button_register.setFixedHeight(40)
        self.button_register.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.button_register.clicked.connect(self.handle_register)  # type: ignore

        self.label_button_login = QLabel("Đã có tài khoản?")
        self.button_login = QPushButton("Đăng nhập ngay")
        self.button_login.setStyleSheet("background-color: #2196F3; color: white;")
        self.button_login.setFixedWidth(120)
        self.button_login.setFixedHeight(40)
        self.button_login.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    # Note: click handler connected in __init__ to avoid import cycles

        layout = QVBoxLayout()

        username_row = QHBoxLayout()
        username_row.addWidget(self.label_username)
        username_row.addWidget(self.input_username)
        layout.addLayout(username_row)

        password_row = QHBoxLayout()
        password_row.addWidget(self.label_password)
        password_row.addWidget(self.input_password)
        layout.addLayout(password_row)

        confirm_password_row = QHBoxLayout()
        confirm_password_row.addWidget(self.label_confirm_password)
        confirm_password_row.addWidget(self.input_confirm_password)
        layout.addLayout(confirm_password_row)

        register_row = QHBoxLayout()
        register_row.addStretch(1)
        register_row.addWidget(self.button_register)
        register_row.addStretch(1)
        layout.addLayout(register_row)

        login_row = QHBoxLayout()
        login_row.addStretch(1)
        login_row.addWidget(self.label_button_login)
        login_row.addWidget(self.button_login)
        login_row.addStretch(1)
        layout.addLayout(login_row)

        self.container_width = 400
        self.container_height = 300
        self.container = QWidget(self)
        self.container.setLayout(layout)
        self.container.setObjectName("registerContainer")
        self.container.setStyleSheet("""
            #registerContainer {
                background-color: rgba(0, 0, 0, 0.7);
                color: white;
                border-radius: 8px;
            }
            #registerContainer QLabel, #registerContainer QPushButton {
                color: white;
                font-size: 14px;
            }
            #registerContainer QLineEdit {
                background-color: rgba(0, 0, 0, 0.3);
                color: white;
                border-radius: 5px;
                padding: 5px;
                font-size: 14px;
            }
        """)
        self.center_container()

    def _open_login_view(self):
        # Lazy import to avoid circular import
        from views.login_view import LoginView

        # Disable the login button to prevent multiple windows
        self.button_login.setEnabled(False)

        # Create login view and wire navigation back to register view
        self.login_view = LoginView(self._tcp_client)

        # Give the login view a callback it can call when the user wants to
        # go back to the original register view. This avoids circular signal
        # wiring and creating a fresh RegisterView instance.
        self.login_view._on_go_to_register = self._open_register_from_login

        # Show login and hide register
        self.hide()
        self.login_view.show()

    def _open_register_from_login(self):
        # When LoginView emits go_to_register, close it and show this register view again
        try:
            if hasattr(self, 'login_view') and self.login_view:
                self.login_view.close()
        except Exception:
            pass
        self.button_login.setEnabled(True)
        self.show()
