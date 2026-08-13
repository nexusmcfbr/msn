"""
MSN Revival - Cliente multiplataforma (Flet)
"""

import asyncio
import json
import os
from datetime import datetime
from typing import Optional, Dict, List

import flet as ft
import socketio
import httpx

# ============================================================
# Config
# ============================================================

# Altere para o IP/URL do seu servidor quando for usar com outras pessoas
# Ou defina a variável de ambiente MSN_SERVER_URL
SERVER_URL = os.getenv("MSN_SERVER_URL", "http://localhost:8000")
SOCKET_URL = SERVER_URL

# Cores nostálgicas do MSN
MSN_BLUE = "#0055A5"
MSN_LIGHT_BLUE = "#E8F4FC"
MSN_GREEN = "#5CB85C"
MSN_YELLOW = "#F0AD4E"
MSN_RED = "#D9534F"
MSN_GRAY = "#6C757D"
MSN_DARK = "#2C3E50"


# ============================================================
# App State
# ============================================================
class AppState:
    def __init__(self):
        self.token: Optional[str] = None
        self.username: Optional[str] = None
        self.display_name: Optional[str] = None
        self.personal_message: str = ""
        self.status: str = "online"
        self.online_users: List[dict] = []
        self.current_chat_with: Optional[str] = None
        self.messages: Dict[str, List[dict]] = {}  # username -> list of msgs
        self.sio: Optional[socketio.AsyncClient] = None
        self.page: Optional[ft.Page] = None
        self.typing_users: Dict[str, bool] = {}


state = AppState()


# ============================================================
# Socket.IO Client
# ============================================================
async def connect_socket():
    if state.sio and state.sio.connected:
        return

    state.sio = socketio.AsyncClient(
        reconnection=True,
        reconnection_attempts=10,
        reconnection_delay=1,
    )

    @state.sio.event
    async def connect():
        print("🔌 Conectado ao servidor Socket.IO")
        await state.sio.emit("authenticate", {"token": state.token})

    @state.sio.event
    async def disconnect():
        print("❌ Desconectado do servidor")

    @state.sio.on("authenticated")
    async def on_authenticated(data):
        print(f"✅ Autenticado como {data.get('username')}")
        state.display_name = data.get("display_name")
        state.personal_message = data.get("personal_message", "")
        if state.page:
            state.page.snack_bar = ft.SnackBar(
                content=ft.Text(f"Conectado como {state.display_name}"),
                bgcolor=MSN_GREEN,
            )
            state.page.snack_bar.open = True
            state.page.update()

    @state.sio.on("auth_error")
    async def on_auth_error(data):
        print("Auth error:", data)
        if state.page:
            show_error(state.page, data.get("message", "Erro de autenticação"))

    @state.sio.on("online_users")
    async def on_online_users(data):
        state.online_users = data.get("users", [])
        if state.page and hasattr(state.page, "update_contacts"):
            state.page.update_contacts()

    @state.sio.on("private_message")
    async def on_private_message(data):
        sender = data.get("from")
        receiver = data.get("to")
        other = receiver if sender == state.username else sender

        if other not in state.messages:
            state.messages[other] = []
        state.messages[other].append(data)

        if state.page and hasattr(state.page, "on_new_message"):
            state.page.on_new_message(data)

    @state.sio.on("nudge")
    async def on_nudge(data):
        from_user = data.get("from")
        if state.page and hasattr(state.page, "on_nudge_received"):
            state.page.on_nudge_received(from_user)

    @state.sio.on("nudge_sent")
    async def on_nudge_sent(data):
        if state.page:
            state.page.snack_bar = ft.SnackBar(
                content=ft.Text(f"Você cutucou {data.get('to')} 👋"),
                bgcolor=MSN_BLUE,
            )
            state.page.snack_bar.open = True
            state.page.update()

    @state.sio.on("typing")
    async def on_typing(data):
        from_user = data.get("from")
        is_typing = data.get("typing", False)
        state.typing_users[from_user] = is_typing
        if state.page and hasattr(state.page, "update_typing"):
            state.page.update_typing()

    try:
        await state.sio.connect(SOCKET_URL, socketio_path="/socket.io")
    except Exception as e:
        print(f"Erro ao conectar Socket.IO: {e}")
        if state.page:
            show_error(state.page, f"Não foi possível conectar ao servidor: {e}")


async def disconnect_socket():
    if state.sio and state.sio.connected:
        await state.sio.disconnect()


# ============================================================
# API Helpers
# ============================================================
async def api_register(username: str, password: str, display_name: str = None):
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{SERVER_URL}/register",
            json={
                "username": username,
                "password": password,
                "display_name": display_name or username,
            },
            timeout=10.0,
        )
        if resp.status_code != 200:
            detail = resp.json().get("detail", "Erro ao registrar")
            raise Exception(detail)
        return resp.json()


async def api_login(username: str, password: str):
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{SERVER_URL}/login",
            json={"username": username, "password": password},
            timeout=10.0,
        )
        if resp.status_code != 200:
            detail = resp.json().get("detail", "Erro ao fazer login")
            raise Exception(detail)
        return resp.json()


async def api_get_history(other_user: str):
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{SERVER_URL}/history/{other_user}",
            params={"token": state.token, "limit": 50},
            timeout=10.0,
        )
        if resp.status_code == 200:
            return resp.json().get("messages", [])
        return []


# ============================================================
# UI Helpers
# ============================================================
def show_error(page: ft.Page, message: str):
    page.snack_bar = ft.SnackBar(content=ft.Text(message), bgcolor=MSN_RED)
    page.snack_bar.open = True
    page.update()


def status_color(status: str) -> str:
    return {
        "online": MSN_GREEN,
        "away": MSN_YELLOW,
        "busy": MSN_RED,
        "offline": MSN_GRAY,
        "invisible": MSN_GRAY,
    }.get(status, MSN_GRAY)


def status_icon(status: str) -> str:
    return {
        "online": "🟢",
        "away": "🟡",
        "busy": "🔴",
        "offline": "⚫",
        "invisible": "👻",
    }.get(status, "⚫")


# ============================================================
# Screens
# ============================================================
def login_screen(page: ft.Page):
    username_field = ft.TextField(
        label="Usuário",
        autofocus=True,
        width=320,
        border_color=MSN_BLUE,
        focused_border_color=MSN_BLUE,
    )
    password_field = ft.TextField(
        label="Senha",
        password=True,
        can_reveal_password=True,
        width=320,
        border_color=MSN_BLUE,
        focused_border_color=MSN_BLUE,
    )
    display_name_field = ft.TextField(
        label="Nome de exibição (opcional)",
        width=320,
        border_color=MSN_BLUE,
        visible=False,
    )

    is_register = ft.Ref[bool]()
    is_register.current = False

    status_text = ft.Text("", color=MSN_RED, size=13)

    async def do_login(e):
        status_text.value = "Entrando..."
        status_text.color = MSN_BLUE
        page.update()

        try:
            if is_register.current:
                data = await api_register(
                    username_field.value.strip(),
                    password_field.value,
                    display_name_field.value.strip() or None,
                )
            else:
                data = await api_login(
                    username_field.value.strip(),
                    password_field.value,
                )

            state.token = data["access_token"]
            state.username = data["username"]
            state.display_name = data["display_name"]

            await connect_socket()
            page.clean()
            main_screen(page)

        except Exception as ex:
            status_text.value = str(ex)
            status_text.color = MSN_RED
            page.update()

    def toggle_mode(e):
        is_register.current = not is_register.current
        if is_register.current:
            title.value = "Criar conta no MSN Revival"
            btn_action.text = "Criar conta"
            toggle_btn.text = "Já tenho conta → Entrar"
            display_name_field.visible = True
        else:
            title.value = "MSN Revival"
            btn_action.text = "Entrar"
            toggle_btn.text = "Não tem conta? → Criar"
            display_name_field.visible = False
        page.update()

    title = ft.Text(
        "MSN Revival",
        size=32,
        weight=ft.FontWeight.BOLD,
        color=MSN_BLUE,
    )

    btn_action = ft.ElevatedButton(
        "Entrar",
        on_click=do_login,
        bgcolor=MSN_BLUE,
        color="white",
        width=320,
        height=45,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
    )

    toggle_btn = ft.TextButton(
        "Não tem conta? → Criar",
        on_click=toggle_mode,
    )

    page.add(
        ft.Container(
            content=ft.Column(
                [
                    ft.Container(height=40),
                    ft.Icon(ft.Icons.CHAT_BUBBLE, size=64, color=MSN_BLUE),
                    title,
                    ft.Text(
                        "A saudade do MSN em forma de app",
                        size=14,
                        color=MSN_GRAY,
                        italic=True,
                    ),
                    ft.Container(height=20),
                    username_field,
                    password_field,
                    display_name_field,
                    status_text,
                    ft.Container(height=10),
                    btn_action,
                    toggle_btn,
                    ft.Container(height=20),
                    ft.Text(
                        f"Servidor: {SERVER_URL}",
                        size=11,
                        color=MSN_GRAY,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                tight=True,
            ),
            alignment=ft.alignment.center,
            expand=True,
            bgcolor=MSN_LIGHT_BLUE,
        )
    )


def main_screen(page: ft.Page):
    page.title = f"MSN Revival — {state.display_name}"
    page.bgcolor = MSN_LIGHT_BLUE
    page.padding = 0

    # ---- Contacts list ----
    contacts_list = ft.ListView(expand=True, spacing=2, padding=8)

    def build_contact_tile(user: dict) -> ft.Control:
        is_me = user["username"] == state.username
        status = user.get("status", "offline")
        pm = user.get("personal_message", "")

        def open_chat(e, uname=user["username"]):
            open_chat_with(uname)

        return ft.Container(
            content=ft.Row(
                [
                    ft.Text(status_icon(status), size=16),
                    ft.Column(
                        [
                            ft.Text(
                                user["display_name"] + (" (você)" if is_me else ""),
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=MSN_DARK,
                            ),
                            ft.Text(
                                pm or status.capitalize(),
                                size=11,
                                color=MSN_GRAY,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                        spacing=1,
                        expand=True,
                    ),
                ],
                spacing=10,
            ),
            padding=ft.padding.symmetric(horizontal=10, vertical=8),
            border_radius=8,
            bgcolor="white" if not is_me else "#F0F7FF",
            on_click=None if is_me else open_chat,
            ink=not is_me,
        )

    def update_contacts():
        contacts_list.controls.clear()
        for u in state.online_users:
            contacts_list.controls.append(build_contact_tile(u))
        if not state.online_users:
            contacts_list.controls.append(
                ft.Container(
                    content=ft.Text(
                        "Ninguém online ainda...\nChame seus amigos!",
                        text_align=ft.TextAlign.CENTER,
                        color=MSN_GRAY,
                    ),
                    padding=20,
                    alignment=ft.alignment.center,
                )
            )
        page.update()

    page.update_contacts = update_contacts

    # ---- Chat area ----
    chat_title = ft.Text("Selecione um contato", size=16, weight=ft.FontWeight.BOLD, color=MSN_DARK)
    chat_subtitle = ft.Text("", size=12, color=MSN_GRAY)
    messages_list = ft.ListView(expand=True, spacing=6, padding=12, auto_scroll=True)
    message_input = ft.TextField(
        hint_text="Digite sua mensagem...",
        expand=True,
        border_color=MSN_BLUE,
        focused_border_color=MSN_BLUE,
        multiline=False,
        shift_enter=True,
        on_submit=lambda e: page.run_task(send_message),
    )
    typing_indicator = ft.Text("", size=11, color=MSN_GRAY, italic=True)

    chat_area = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column([chat_title, chat_subtitle], spacing=2, expand=True),
                            ft.IconButton(
                                icon=ft.Icons.WAVING_HAND,
                                icon_color=MSN_BLUE,
                                tooltip="Cutucar!",
                                on_click=lambda e: page.run_task(send_nudge),
                                visible=False,
                            ),
                        ]
                    ),
                    padding=ft.padding.symmetric(horizontal=16, vertical=12),
                    bgcolor="white",
                    border=ft.border.only(bottom=ft.BorderSide(1, "#E0E0E0")),
                ),
                ft.Container(
                    content=messages_list,
                    expand=True,
                    bgcolor="#F8FBFF",
                ),
                typing_indicator,
                ft.Container(
                    content=ft.Row(
                        [
                            message_input,
                            ft.IconButton(
                                icon=ft.Icons.SEND,
                                icon_color="white",
                                bgcolor=MSN_BLUE,
                                on_click=lambda e: page.run_task(send_message),
                            ),
                        ],
                        spacing=8,
                    ),
                    padding=12,
                    bgcolor="white",
                    border=ft.border.only(top=ft.BorderSide(1, "#E0E0E0")),
                ),
            ],
            spacing=0,
            expand=True,
        ),
        expand=True,
        bgcolor="white",
        border_radius=ft.border_radius.only(top_left=12, bottom_left=12),
    )

    nudge_btn = chat_area.content.controls[0].content.controls[1]

    def open_chat_with(username: str):
        state.current_chat_with = username
        user_info = next((u for u in state.online_users if u["username"] == username), None)
        display = user_info["display_name"] if user_info else username
        status = user_info["status"] if user_info else "offline"

        chat_title.value = display
        chat_subtitle.value = f"{status_icon(status)} {status.capitalize()}"
        nudge_btn.visible = True

        # Load messages
        messages_list.controls.clear()
        if username in state.messages:
            for msg in state.messages[username]:
                messages_list.controls.append(build_message_bubble(msg))
        else:
            # Load history from server
            page.run_task(load_history, username)

        page.update()

    async def load_history(username: str):
        msgs = await api_get_history(username)
        state.messages[username] = msgs
        messages_list.controls.clear()
        for msg in msgs:
            messages_list.controls.append(build_message_bubble(msg))
        page.update()

    def build_message_bubble(msg: dict) -> ft.Control:
        is_me = msg.get("from") == state.username or msg.get("sender") == state.username
        content = msg.get("content", "")
        ts = msg.get("timestamp", "")
        if ts:
            try:
                dt = datetime.fromisoformat(ts)
                time_str = dt.strftime("%H:%M")
            except Exception:
                time_str = ""
        else:
            time_str = ""

        return ft.Row(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(content, size=14, color=MSN_DARK, selectable=True),
                            ft.Text(time_str, size=10, color=MSN_GRAY),
                        ],
                        spacing=2,
                        tight=True,
                    ),
                    bgcolor="#DCF0FF" if is_me else "white",
                    padding=ft.padding.symmetric(horizontal=12, vertical=8),
                    border_radius=12,
                    border=ft.border.all(1, "#E0E8F0"),
                )
            ],
            alignment=ft.MainAxisAlignment.END if is_me else ft.MainAxisAlignment.START,
        )

    def on_new_message(data: dict):
        sender = data.get("from")
        receiver = data.get("to")
        other = receiver if sender == state.username else sender

        if state.current_chat_with == other:
            messages_list.controls.append(build_message_bubble(data))
            page.update()
        else:
            # Notification for other chats
            page.snack_bar = ft.SnackBar(
                content=ft.Text(f"Nova mensagem de {sender}"),
                bgcolor=MSN_BLUE,
            )
            page.snack_bar.open = True
            page.update()

    page.on_new_message = on_new_message

    def on_nudge_received(from_user: str):
        page.snack_bar = ft.SnackBar(
            content=ft.Text(f"👋 {from_user} te cutucou!"),
            bgcolor=MSN_YELLOW,
            duration=3000,
        )
        page.snack_bar.open = True
        # Simple "shake" effect by changing bgcolor briefly
        page.bgcolor = "#FFF3CD"
        page.update()

        async def restore():
            await asyncio.sleep(0.4)
            page.bgcolor = MSN_LIGHT_BLUE
            page.update()

        page.run_task(restore)

    page.on_nudge_received = on_nudge_received

    def update_typing():
        if state.current_chat_with and state.typing_users.get(state.current_chat_with):
            typing_indicator.value = f"{state.current_chat_with} está digitando..."
        else:
            typing_indicator.value = ""
        page.update()

    page.update_typing = update_typing

    async def send_message():
        text = message_input.value.strip()
        if not text or not state.current_chat_with:
            return

        if state.sio and state.sio.connected:
            await state.sio.emit("private_message", {
                "to": state.current_chat_with,
                "content": text,
                "type": "text",
            })
            message_input.value = ""
            page.update()

    async def send_nudge():
        if not state.current_chat_with:
            return
        if state.sio and state.sio.connected:
            await state.sio.emit("nudge", {"to": state.current_chat_with})

    # Status selector
    async def change_status(e):
        new_status = e.control.value
        state.status = new_status
        if state.sio and state.sio.connected:
            await state.sio.emit("set_status", {"status": new_status})

    status_dropdown = ft.Dropdown(
        value="online",
        options=[
            ft.dropdown.Option("online", "🟢 Online"),
            ft.dropdown.Option("away", "🟡 Ausente"),
            ft.dropdown.Option("busy", "🔴 Ocupado"),
            ft.dropdown.Option("invisible", "👻 Invisível"),
        ],
        width=150,
        dense=True,
        on_change=change_status,
        border_color=MSN_BLUE,
    )

    # Layout
    sidebar = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                state.display_name or state.username,
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color="white",
                            ),
                            status_dropdown,
                        ],
                        spacing=8,
                    ),
                    padding=16,
                    bgcolor=MSN_BLUE,
                ),
                ft.Container(
                    content=ft.Text("ONLINE AGORA", size=11, weight=ft.FontWeight.BOLD, color=MSN_GRAY),
                    padding=ft.padding.symmetric(horizontal=12, vertical=8),
                ),
                contacts_list,
            ],
            spacing=0,
            expand=True,
        ),
        width=280,
        bgcolor="white",
        border=ft.border.only(right=ft.BorderSide(1, "#E0E0E0")),
    )

    page.add(
        ft.Row(
            [sidebar, chat_area],
            spacing=0,
            expand=True,
        )
    )

    # Initial contacts
    update_contacts()


# ============================================================
# Entry point
# ============================================================
def main(page: ft.Page):
    page.title = "MSN Revival"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    page.window.width = 960
    page.window.height = 640
    page.window.min_width = 700
    page.window.min_height = 500

    state.page = page

    # Start with login
    login_screen(page)


if __name__ == "__main__":
    ft.app(target=main)
