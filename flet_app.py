"""Flet UI backed exclusively by the local SQLite app service layer."""
import asyncio
import logging
import os
import sqlite3
from typing import Any
import flet as ft
try:
    import flet_camera as fc
except ImportError:
    fc = None
from dotenv import load_dotenv
from app.auth import login, register_user, logout, user_from_token
from app.db import get_connection, init_db
from app import services
from app.rbac import PermissionDenied, seed_rbac
from baybayin import to_baybayin

load_dotenv()
# ─── Color palette (derived from ISALIN logo) ────────────────────────────────
GREEN_DARK = "#0D3B1E"       # Deep forest – page bg
GREEN_PRIMARY = "#1A7A3D"    # Primary green
GREEN_MID = "#24964A"        # Brighter green for accents
GREEN_LIGHT = "#E9F5EC"      # Very light green – card bg
GREEN_SURFACE = "#F4FAF6"    # Almost-white green tint
GREEN_BORDER = "#C8E6CF"     # Subtle border
GOLD = "#E8B617"             # Logo gold
GOLD_LIGHT = "#FFF3CC"       # Light gold tint
GOLD_HOVER = "#D4A20F"       # Darker gold for pressed
MAROON = "#6B1A2A"           # Logo maroon
MAROON_LIGHT = "#F5E0E5"     # Light maroon tint
WHITE = "#FFFFFF"
TEXT_DARK = "#0D2818"        # Almost-black green
TEXT_MID = "#3A6B4A"         # Medium green text
TEXT_MUTED = "#6B9A7B"       # Muted green

def input_border(
    color: str,
    focused_color: str | None = None,
    radius: int = 12,
) -> dict[ft.ControlState, ft.OutlineInputBorder]:
    focused_color = focused_color or color
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=radius,
            side=ft.BorderSide(color=color),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=radius,
            side=ft.BorderSide(color=focused_color),
        ),
    }


class AppState:
    """Async UI adapter; all protected reads/writes go through app services."""
    def __init__(self, db):
        self.db = db
        self.user = None
        self.role = 'guest'
        self.token = None
    @property
    def is_admin(self): return self.role == 'admin'
    @property
    def is_registered(self): return self.user is not None
    async def refresh_profile(self):
        """Refresh the signed-in user and current database-assigned role."""
        if self.token:
            uid=user_from_token(self.token, self.db)
            if uid:
                self.user=uid
                row=self.db.execute('SELECT r.name FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=?',(uid,)).fetchone()
                self.role=row['name'] if row else 'guest'
                return
        self.user=None; self.role='guest'; self.token=None
    async def sign_in(self, username, password):
        """Authenticate an account and retain its short-lived token in memory."""
        uid,token=login(self.db,username,password)
        if not uid: raise ValueError(token)
        self.user,self.token=uid,token
        await self.refresh_profile()
    async def sign_up(self, username, password):
        """Register a least-privilege translator account through the auth service."""
        register_user(self.db,username,password)
    async def sign_out(self):
        """Revoke the session token and clear the local UI identity."""
        if self.token: logout(self.token, self.db)
        self.user,self.role,self.token=None,'guest',None
    async def save_translation(self, source, result, mode):
        """Save an owned translation through the protected service layer."""
        services.create_translation(self.db,self.token,source,result,mode)
    async def update_translation(self,item_id,source,result,mode):
        """Update an owned translation through its protected service."""
        services.update_translation(self.db,self.token,int(item_id),source,result,mode)
    async def delete_translation(self,item_id):
        """Delete an owned translation through its protected service."""
        services.delete_translation(self.db,self.token,int(item_id))
    async def history(self):
        """Return translations authorized for the signed-in account."""
        return services.list_translations(self.db,self.token)
    async def request_review(self,translation_id):
        """Submit one owned translation to the review queue."""
        return services.create_review(self.db,self.token,int(translation_id))
    async def reviews(self):
        """Return review requests for a reviewer or administrator."""
        return services.list_reviews(self.db,self.token)
    async def decide_review(self,review_id,status,notes):
        """Record an independent review decision and encrypted note."""
        services.review_request(self.db,self.token,int(review_id),status,notes)
    async def delete_review(self,review_id):
        """Delete a review request through its permission-checked service."""
        services.delete_review(self.db,self.token,int(review_id))
    async def guide(self):
        """Return the public character guide."""
        return services.list_glossaries(self.db,None)
    async def add_guide(self,latin,baybayin,description):
        """Add a guide entry through the reviewer/admin permission check."""
        services.create_glossary(self.db,self.token,latin,baybayin,description)
    async def update_guide(self,item_id,latin,baybayin,description):
        """Edit a guide entry through the reviewer/admin permission check."""
        services.update_glossary(self.db,self.token,int(item_id),latin,baybayin,description)
    async def delete_guide(self,item_id):
        """Delete a guide entry through the protected service."""
        services.delete_glossary(self.db,self.token,item_id)
    async def profiles(self):
        """List user accounts for the administrator interface."""
        return services.list_users(self.db,self.token)
    async def set_role(self,user_id,role,password):
        """Replace an account role after administrator reauthentication."""
        services.set_role(self.db,self.token,int(user_id),role,password)
    async def create_user(self,password,username,user_password,role):
        """Create an account through the administrator service."""
        services.create_user(self.db,self.token,password,username,user_password,role)
    async def deactivate_user(self,password,user_id):
        """Deactivate an account through the administrator service."""
        services.deactivate_user(self.db,self.token,int(user_id),password)
    async def reactivate_user(self,password,user_id):
        """Reactivate an account through the administrator service."""
        services.reactivate_user(self.db,self.token,int(user_id),password)
    async def reset_password(self,password,user_id,new_password):
        """Reset an account password through the administrator service."""
        services.reset_password(self.db,self.token,int(user_id),password,new_password)

async def main(page: ft.Page) -> None:
    page.title = "ISALIN – Filipino to Baybayin"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = GREEN_SURFACE
    page.padding = 0
    db = get_connection()
    database_row = db.execute("PRAGMA database_list").fetchone()
    print("ISALIN database:", os.path.abspath(database_row["file"]))
    init_db(db)
    seed_rbac(db)
    try:
        from data.seed_demo import ensure_admin

        ensure_admin(db)
    except RuntimeError as exc:
        logging.warning("Configured admin account was not seeded: %s", exc)
    state = AppState(db)
    view = "landing"
    workspace_tab = "translator"
    last_is_mobile: bool | None = None

    def is_mobile() -> bool:
        return (page.width or 400) < 768

    status = ft.Text()
    input_text = ft.TextField(
        label="Type your Filipino text here...",
        multiline=True, min_lines=5, max_lines=8,
        filled=True,
        fill_color=GREEN_SURFACE,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    output_text = ft.TextField(
        label="Baybayin output",
        multiline=True, min_lines=5, max_lines=8,
        read_only=True,
        filled=True,
        fill_color=GOLD_LIGHT,
        border=input_border(GOLD, GOLD_HOVER),
        label_style=ft.TextStyle(color=GOLD_HOVER),
        color=TEXT_DARK,
    )
    mode = ft.Dropdown(
        label="Final consonant",
        value="virama",
        options=[
            ft.dropdown.Option("virama", "Use virama"),
            ft.dropdown.Option("drop", "Drop final consonant marker"),
        ],
        width=240,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    content = ft.Column(expand=True)
    content_panel: ft.Container | None = None
    image_preview = ft.Image(src=b"", width=320, height=220, fit=ft.BoxFit.CONTAIN, visible=False)
    image_name = ft.Text("No image selected", color=TEXT_MUTED, size=13)
    image_bytes: bytes | None = None
    # Flet Camera is available on Web, Android, and iOS; Windows desktop uses OpenCV.
    camera = fc.Camera(
        preview_enabled=True,
        width=280,
        height=160,
    ) if fc and page.web else None
    desktop_preview = ft.Image(
        src=b"",
        width=300,
        height=170,
        fit=ft.BoxFit.CONTAIN,
        gapless_playback=True,
        visible=False,
    )
    cam_cap: Any = None
    cam_running = False
    cam_task: asyncio.Task[None] | None = None
    latest_frame: bytes | None = None
    camera_hint = ft.Text(
        "Click Open camera to start the live preview.",
        color=TEXT_MUTED,
        text_align=ft.TextAlign.CENTER,
        size=13,
    )
    camera_host = ft.Container(
        width=320,
        height=230,
        padding=10,
        bgcolor=GREEN_LIGHT,
        border_radius=16,
        border=ft.Border.all(1, GREEN_BORDER),
        visible=False,
        content=ft.Column(
            [camera, camera_hint] if camera is not None else [
                desktop_preview,
                camera_hint,
            ],
            expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
    )
    file_picker = ft.FilePicker()
    page.services.append(file_picker)

    def set_image(data: bytes, name: str) -> None:
        nonlocal image_bytes
        image_bytes = data
        image_preview.src = data
        image_preview.visible = True
        image_name.value = f"{name} ({len(data):,} bytes)"
        if hasattr(page, '_preview_area'):
            page._preview_area.visible = True
        page.update()

    async def handle_image_result(e: ft.FilePickerResultEvent) -> None:
        if e.files and e.files[0].bytes:
            selected = e.files[0]
            set_image(selected.bytes, selected.name)
            await process_image()
        else:
            notice("No image selected.", True)
        page.update()

    file_picker.on_result = handle_image_result

    async def pick_image(_: Any) -> None:
        files = await file_picker.pick_files(
            file_type=ft.FilePickerFileType.IMAGE,
            allow_multiple=False,
            with_data=True,
        )
        if files and files[0].bytes:
            set_image(files[0].bytes, files[0].name)
            await process_image()
        page.update()

    def stop_desktop_camera() -> None:
        nonlocal cam_cap, cam_running, cam_task
        cam_running = False
        if cam_task is not None and not cam_task.done():
            cam_task.cancel()
        cam_task = None
        if cam_cap is not None:
            try:
                cam_cap.release()
            except Exception:
                pass
            cam_cap = None
        desktop_preview.visible = False

    def open_best_capture() -> Any:
        import cv2
        backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]
        for idx in (0, 1):
            for backend in backends:
                cap = cv2.VideoCapture(idx, backend)
                if cap is not None and cap.isOpened():
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        return cap
                if cap is not None:
                    cap.release()
        return None

    async def stream_desktop_camera() -> None:
        nonlocal cam_running, latest_frame
        import cv2
        try:
            while cam_running and cam_cap is not None:
                ok, frame = await asyncio.to_thread(cam_cap.read)
                if not ok or frame is None:
                    await asyncio.sleep(0.05)
                    continue
                ok_enc, buf = await asyncio.to_thread(cv2.imencode, ".jpg", frame)
                if ok_enc:
                    jpg = buf.tobytes()
                    latest_frame = jpg
                    desktop_preview.src = jpg
                    desktop_preview.visible = True
                    page.update()
                await asyncio.sleep(0.066)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            notice("Camera stream stopped unexpectedly.", True)
            stop_desktop_camera()
            page.update()

    async def open_camera(_: Any) -> None:
        nonlocal cam_cap, cam_running, cam_task
        if hasattr(page, "_preview_area"):
            page._preview_area.visible = True
        if camera is None:
            if cam_running:
                stop_desktop_camera()
                camera_host.visible = False
                notice("Camera closed.")
                page.update()
                return
            try:
                camera_host.visible = True
                camera_hint.value = "Starting camera preview..."
                page.update()
                cap = await asyncio.to_thread(open_best_capture)
                if cap is None:
                    camera_hint.value = "No camera found or camera is in use."
                    notice("No camera was found on this device. Check Windows camera privacy settings.", True)
                    page.update()
                    return
                cam_cap = cap
                cam_running = True
                camera_hint.value = "Preview active. Click Capture photo when ready."
                notice("Camera ready. Capture a photo when the preview appears.")
                page.update()
                cam_task = asyncio.create_task(stream_desktop_camera())
            except Exception as exc:
                camera_hint.value = "Camera could not start."
                notice("Camera is unavailable. Check that it is connected and permitted.", True)
                page.update()
            return
        try:
            # Mount the Camera control in the visible tree before calling any
            # method on it, otherwise Flet's invoke-method listener times out.
            camera_host.visible = True
            camera_hint.value = "Starting camera preview..."
            page.update()
            await asyncio.sleep(0.35)
            cameras = await camera.get_available_cameras()
            if not cameras:
                notice("No camera was found on this device.", True)
                page.update()
                return
            await camera.initialize(
                cameras[0],
                fc.ResolutionPreset.MEDIUM,
                enable_audio=False,
            )
            camera_hint.value = "Preview active. Position the text inside the frame, then capture."
            notice("Camera ready. Capture a photo when the preview appears.")
            page.update()
            await asyncio.sleep(0.2)
            camera.update()
        except Exception as exc:
            camera_hint.value = "Camera could not start. Check browser camera permission."
            notice("Camera is unavailable. Check browser camera permission.", True)
        page.update()

    async def capture_image(_: Any) -> None:
        if camera is None:
            if not cam_running or latest_frame is None:
                notice("Open the camera first.", True)
                page.update()
                return
            set_image(latest_frame, "camera-capture.png")
            camera_hint.value = "Photo captured. You can capture another image or use the uploaded photo."
            await process_image()
            page.update()
            return
        if not camera_host.visible:
            notice("Open the camera first.", True)
            page.update()
            return
        try:
            captured = await camera.take_picture()
            set_image(captured, "camera-capture.png")
            camera_hint.value = "Photo captured. You can capture another image or use the uploaded photo."
            await process_image()
        except Exception as exc:
            notice("Could not capture the photo.", True)
        page.update()

    async def process_image() -> None:
        if not image_bytes:
            notice("Insert or capture an image first.", True)
            page.update()
            return
        try:
            import cv2
            import numpy as np
            import pytesseract
            from ocr_test import WINDOWS_TESSERACT, preprocess, run_ocr

            if os.name == "nt" and os.path.exists(WINDOWS_TESSERACT):
                pytesseract.pytesseract.tesseract_cmd = WINDOWS_TESSERACT

            def read_image() -> str:
                array = np.frombuffer(image_bytes, dtype=np.uint8)
                image = cv2.imdecode(array, cv2.IMREAD_COLOR)
                if image is None:
                    raise ValueError("The image could not be decoded.")
                raw_text, raw_conf = run_ocr(image, "eng")
                processed_text, processed_conf = run_ocr(preprocess(image), "eng")
                return (
                    processed_text
                    if processed_conf >= raw_conf
                    else raw_text
                )

            input_text.value = await asyncio.to_thread(read_image)
            if not input_text.value.strip():
                output_text.value = ""
                notice("No readable text was found in the image.", True)
            else:
                output_text.value = to_baybayin(input_text.value, mode.value or "virama")
                notice("Text extracted and translated automatically.")
        except Exception as exc:
            notice("OCR could not process the image.", True)
        page.update()

    async def extract_image_text(_: Any = None) -> None:
        await process_image()

    def notice(message: str, error: bool = False) -> None:
        status.value = message
        status.color = MAROON if error else GREEN_PRIMARY

    async def translate(_: Any) -> None:
        try:
            output_text.value = to_baybayin(input_text.value or "", mode.value or "virama")
            notice("Translated.")
        except ValueError as exc:
            notice(str(exc), True)
        page.update()

    async def save(_: Any) -> None:
        try:
            if not state.is_registered:
                notice("Sign in as a Registered User before saving.", True)
            else:
                await state.save_translation(input_text.value or "", output_text.value or "", mode.value or "virama")
                notice("Translation saved to your history.")
        except Exception:
            notice("Could not save this translation. Check the input and account access.", True)
        page.update()

    async def show_translator(_: Any = None) -> None:
        nonlocal workspace_tab
        workspace_tab = "translator"
        status.value = ""
        render()

    async def show_history(_: Any = None) -> None:
        nonlocal workspace_tab
        workspace_tab = "history"
        status.value = ""
        render()
        content.controls.clear()
        content.controls.append(ft.Text("Your translation history", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK))
        if not state.is_registered:
            content.controls.extend([
                ft.Text("Sign in as a registered user to save and view your translation history.", color=TEXT_MUTED, size=14),
                pill_button("Sign in / Create account", enter_auth),
            ])
            if content_panel:
                content_panel.visible = True
            page.update()
            return
        try:
            rows = await state.history()
            if not rows:
                content.controls.append(ft.Text("No saved translations yet.", color=TEXT_MUTED, size=14))
            else:
                history_cards = []
                for row in rows:
                    source_field = ft.TextField(label="Source", value=row["source_text"], multiline=True, width=340)
                    result_field = ft.TextField(label="Baybayin", value=row["result_text"], multiline=True, width=340)

                    async def save_row(item_id: int, source_control, result_control, consonant: str) -> None:
                        try:
                            await state.update_translation(item_id, source_control.value or "", result_control.value or "", consonant)
                            notice("Translation updated.")
                            await show_history(None)
                        except Exception:
                            notice("Translation could not be updated. Check the input and your account access.", True)
                            page.update()

                    async def delete_row(item_id: int) -> None:
                        try:
                            await state.delete_translation(item_id)
                            notice("Translation deleted.")
                            await show_history(None)
                        except Exception:
                            notice("Translation could not be deleted.", True)
                            page.update()

                    actions = []
                    if state.role == "translator":
                        actions.extend([
                            ft.TextButton("Save changes", on_click=lambda _, rid=row["id"], src=source_field, dst=result_field, mode=row["final_consonant"]: page.run_task(save_row, rid, src, dst, mode)),
                            ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(delete_row, rid)),
                        ])
                        actions.append(ft.TextButton("Request review", on_click=lambda _, rid=row["id"]: page.run_task(request_review_ui, rid)))
                    history_cards.append(ft.Container(
                        padding=14,
                        border_radius=14,
                        bgcolor=GREEN_SURFACE,
                        border=ft.Border.all(1, GREEN_BORDER),
                        margin=ft.Margin.only(bottom=8),
                        content=ft.Column([
                            source_field,
                            result_field,
                            ft.Text(row.get("created_at", ""), size=11, color=TEXT_MUTED),
                            ft.Row(actions, wrap=True),
                        ], spacing=4),
                    ))
                content.controls.extend(history_cards)
        except Exception:
            content.controls.append(ft.Text("Could not load history. Sign in again or try later.", color=MAROON, size=13))
        if content_panel:
            content_panel.visible = True
        page.update()

    async def request_review_ui(translation_id: int) -> None:
        """Submit the selected owned translation and show a short result."""
        try:
            await state.request_review(translation_id)
            notice("Review requested.")
        except Exception:
            notice("The review request could not be created.", True)
        page.update()

    async def show_guide(_: Any = None) -> None:
        nonlocal workspace_tab
        workspace_tab = "guide"
        status.value = ""
        render()
        content.controls.clear()
        content.controls.append(ft.Text("Character guide", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK))
        try:
            rows = await state.guide()
            table = ft.DataTable(
                heading_row_color=GREEN_LIGHT,
                border_radius=12,
                columns=[
                    ft.DataColumn(ft.Text("Latin", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                    ft.DataColumn(ft.Text("Baybayin", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                    ft.DataColumn(ft.Text("Description", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                ],
                rows=[
                    ft.DataRow(cells=[
                        ft.DataCell(ft.Text(str(row["latin"]), color=TEXT_DARK)),
                        ft.DataCell(ft.Text(str(row["baybayin"]), size=18, color=GREEN_PRIMARY)),
                        ft.DataCell(ft.Text(str(row["description"]), color=TEXT_MID)),
                    ]) for row in rows
                ],
            )
            content.controls.append(ft.Row([table], scroll=ft.ScrollMode.AUTO))
        except Exception:
            content.controls.append(ft.Text("Could not load the character guide.", color=MAROON, size=13))
        if content_panel:
            content_panel.visible = True
        page.update()

    async def show_reviews(_: Any = None) -> None:
        """Render the reviewer queue with approve, reject, and delete actions."""
        nonlocal workspace_tab
        workspace_tab = "reviews"
        status.value = ""
        render()
        content.controls.clear()
        content.controls.append(ft.Text("Review requests", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK))
        try:
            rows = await state.reviews()
            table_rows = []
            for row in rows:
                note = ft.TextField(label="Private review note", width=220, value=row.get("notes", ""))
                pending = row["status"] == "pending"

                async def decide(status_value: str, review_id: int, note_field: ft.TextField) -> None:
                    try:
                        await state.decide_review(review_id, status_value, note_field.value or "")
                        notice("Review decision saved.")
                        await show_reviews(None)
                    except Exception:
                        notice("Review decision could not be saved.", True)
                        page.update()

                async def remove_review(review_id: int) -> None:
                    try:
                        await state.delete_review(review_id)
                        notice("Review request deleted.")
                        await show_reviews(None)
                    except Exception:
                        notice("Review request could not be deleted.", True)
                        page.update()

                actions = ft.Row([
                    ft.TextButton("Approve", on_click=lambda _, rid=row["id"], field=note: page.run_task(decide, "approved", rid, field), disabled=not pending),
                    ft.TextButton("Reject", on_click=lambda _, rid=row["id"], field=note: page.run_task(decide, "rejected", rid, field), disabled=not pending),
                    ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(remove_review, rid)),
                ], wrap=True)
                table_rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(row["source_text"]), color=TEXT_DARK)),
                    ft.DataCell(ft.Text(str(row["result_text"]), color=GREEN_PRIMARY)),
                    ft.DataCell(ft.Text(str(row["status"]), color=TEXT_MID)),
                    ft.DataCell(note),
                    ft.DataCell(actions),
                ]))
            if table_rows:
                content.controls.append(ft.Row([ft.DataTable(
                    columns=[ft.DataColumn(ft.Text(label)) for label in ("Source", "Baybayin", "Status", "Review note", "Actions")],
                    rows=table_rows,
                )], scroll=ft.ScrollMode.AUTO))
            else:
                content.controls.append(ft.Text("No review requests yet.", color=TEXT_MUTED))
        except Exception:
            content.controls.append(ft.Text("Review requests are unavailable for this account.", color=MAROON))
        if content_panel:
            content_panel.visible = True
        page.update()

    email = ft.TextField(
        label="Username",
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE, filled=True,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    password = ft.TextField(
        label="Password", password=True, can_reveal_password=True,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE, filled=True,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    signup_requirements = ft.Text(
        "Create account: choose an available username (1–80 printable characters). "
        "Password: at least 12 characters, no more than 72 UTF-8 bytes, and not a common password.",
        size=11,
        color=TEXT_MUTED,
    )

    async def login(_: Any) -> None:
        nonlocal view, workspace_tab
        try:
            await state.sign_in(email.value or "", password.value or "")
            status.value = ""
            workspace_tab = "translator"
            view = "workspace"
            render()
        except ValueError:
            notice("Sign-in failed. Check your username and password.", True)
            page.update()
        except Exception:
            logging.exception("Sign-in processing failed")
            notice("Sign-in could not complete. Check the Flet terminal for setup details.", True)
            page.update()

    async def signup(_: Any) -> None:
        try:
            await state.sign_up(email.value or "", password.value or "")
            notice("Account created. You can now sign in.")
        except ValueError as exc:
            notice(str(exc), True)
        except sqlite3.IntegrityError:
            notice("That username is unavailable. Choose a different username.", True)
        except Exception:
            logging.exception("Account registration failed")
            notice(
                "Account creation could not save to the local database or security audit. "
                "Check the terminal running Flet for setup details.",
                True,
            )
        page.update()

    async def logout(_: Any) -> None:
        nonlocal view, workspace_tab
        await state.sign_out()
        status.value = ""
        workspace_tab = "translator"
        view = "landing"
        render()

    async def admin_panel(_: Any = None) -> None:
        nonlocal workspace_tab
        if not state.is_admin:
            notice("Admin access required.", True)
            page.update()
            return
        workspace_tab = "admin"
        render()
        guides = await state.guide()
        profiles = await state.profiles()
        admin_password = ft.TextField(label="Re-enter admin password", password=True, can_reveal_password=True, width=260)
        new_username = ft.TextField(label="New username", width=180)
        new_user_password = ft.TextField(label="Temporary password", password=True, can_reveal_password=True, width=220)
        new_user_role = ft.Dropdown(
            label="New account role", value="translator", width=180,
            options=[ft.dropdown.Option(r) for r in ("translator", "reviewer", "auditor", "admin")],
        )

        async def add_account(_: Any) -> None:
            try:
                await state.create_user(
                    admin_password.value or "", new_username.value or "",
                    new_user_password.value or "", new_user_role.value or "translator",
                )
                admin_password.value = ""
                new_user_password.value = ""
                notice("Account created.")
                await admin_panel(None)
            except Exception:
                notice("Account could not be created. Check the values and current admin password.", True)
                page.update()

        async def change_account_role(user_id: int, role: str) -> None:
            try:
                await state.set_role(user_id, role, admin_password.value or "")
                admin_password.value = ""
                notice("Role updated.")
                await admin_panel(None)
            except Exception:
                notice("Role change was denied. Check the current admin password and target account.", True)
                page.update()

        async def toggle_account(user_id: int, active: bool) -> None:
            try:
                if active:
                    await state.deactivate_user(admin_password.value or "", user_id)
                else:
                    await state.reactivate_user(admin_password.value or "", user_id)
                admin_password.value = ""
                notice("Account status updated.")
                await admin_panel(None)
            except Exception:
                notice("Account status change was denied. Check the current admin password.", True)
                page.update()

        async def reset_account_password(user_id: int, new_password: str) -> None:
            try:
                await state.reset_password(admin_password.value or "", user_id, new_password)
                admin_password.value = ""
                notice("Password reset.")
                await admin_panel(None)
            except Exception:
                notice("Password reset was denied. Check the password policy and current admin password.", True)
                page.update()

        async def save_guide(item_id: int, latin_field, bay_field, description_field) -> None:
            try:
                await state.update_guide(item_id, latin_field.value or "", bay_field.value or "", description_field.value or "")
                notice("Guide entry updated.")
                await admin_panel(None)
            except Exception:
                notice("Guide entry could not be updated. Check the field values.", True)
                page.update()

        guide_rows = []
        for row in guides:
            latin_edit = ft.TextField(value=str(row["latin"]), width=120)
            bay_edit = ft.TextField(value=str(row["baybayin"]), width=120)
            description_edit = ft.TextField(value=str(row["description"]), width=200)
            guide_rows.append(ft.DataRow(cells=[
                ft.DataCell(latin_edit),
                ft.DataCell(bay_edit),
                ft.DataCell(description_edit),
                ft.DataCell(ft.Row([
                    ft.TextButton("Save", on_click=lambda _, rid=row["id"], a=latin_edit, b=bay_edit, d=description_edit: page.run_task(save_guide, rid, a, b, d)),
                    ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(delete_guide, rid)),
                ])),
            ]))
        profile_rows = []
        for row in profiles:
            role = row["role"] or "translator"
            reset_field = ft.TextField(label="New password", password=True, width=150)
            profile_rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(str(row.get("username", "")), color=TEXT_DARK)),
                ft.DataCell(ft.Text(str(role), color=TEXT_MID)),
                ft.DataCell(ft.Text("Active" if row["active"] else "Inactive", color=TEXT_MID)),
                ft.DataCell(ft.Dropdown(
                    value=role,
                    options=[ft.dropdown.Option(r) for r in ("admin", "translator", "reviewer", "auditor")],
                    on_select=lambda e, uid=row["id"]: page.run_task(change_account_role, uid, e.control.value),
                    width=150,
                )),
                ft.DataCell(ft.Row([
                    ft.TextButton("Deactivate" if row["active"] else "Reactivate",
                                  on_click=lambda _, uid=row["id"], active=row["active"]: page.run_task(toggle_account, uid, active)),
                    reset_field,
                    ft.TextButton("Reset password",
                                  on_click=lambda _, uid=row["id"], field=reset_field: page.run_task(reset_account_password, uid, field.value or "")),
                ], wrap=True)),
            ]))
        latin = ft.TextField(label="Latin", border=input_border(GREEN_BORDER), color=TEXT_DARK)
        bay = ft.TextField(label="Baybayin", border=input_border(GREEN_BORDER), color=TEXT_DARK)
        description = ft.TextField(label="Description", border=input_border(GREEN_BORDER), color=TEXT_DARK)

        async def add(_: Any) -> None:
            await state.add_guide(latin.value or "", bay.value or "", description.value or "")
            await admin_panel(None)

        content.controls.clear()
        content.controls.append(ft.Text("Admin panel", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK))
        content.controls.extend([
            ft.Text("Character guide CRUD", color=TEXT_MID, weight=ft.FontWeight.W_600),
            ft.Row([latin, bay, description, ft.Button("Add", on_click=add, bgcolor=GREEN_PRIMARY, color=WHITE)], scroll=ft.ScrollMode.AUTO),
            ft.Row([
                ft.DataTable(
                    heading_row_color=GREEN_LIGHT,
                    border_radius=12,
                    columns=[ft.DataColumn(ft.Text("Latin")), ft.DataColumn(ft.Text("Baybayin")),
                             ft.DataColumn(ft.Text("Description")), ft.DataColumn(ft.Text("Actions"))],
                    rows=guide_rows,
                ),
            ], scroll=ft.ScrollMode.AUTO),
            ft.Text("User role management", color=TEXT_MID, weight=ft.FontWeight.W_600),
            ft.Row([admin_password], wrap=True),
            ft.Text("Create a user account", color=TEXT_MID),
            ft.Row([new_username, new_user_password, new_user_role,
                    ft.Button("Create user", on_click=add_account, bgcolor=GREEN_PRIMARY, color=WHITE)],
                   scroll=ft.ScrollMode.AUTO),
            ft.Row([
                ft.DataTable(
                    heading_row_color=GREEN_LIGHT,
                    border_radius=12,
                    columns=[ft.DataColumn(ft.Text("Username")), ft.DataColumn(ft.Text("Role")),
                             ft.DataColumn(ft.Text("Status")), ft.DataColumn(ft.Text("Set role")),
                             ft.DataColumn(ft.Text("Account actions"))],
                    rows=profile_rows,
                ),
            ], scroll=ft.ScrollMode.AUTO),
        ])
        if content_panel:
            content_panel.visible = True
        page.update()

    async def delete_guide(item_id: int) -> None:
        await state.delete_guide(item_id)
        await admin_panel(None)

    async def enter_guest(_: Any) -> None:
        nonlocal view
        view = "workspace"
        render()

    async def enter_auth(_: Any) -> None:
        nonlocal view
        view = "auth"
        render()

    async def back_to_landing(_: Any) -> None:
        nonlocal view
        view = "landing"
        render()

    # ─── Shared UI helpers ────────────────────────────────────────────────────
    def logo_row(size: int = 48, text_size: int = 16) -> ft.Row:
        """Logo image + ISALIN wordmark."""
        return ft.Row([
            ft.Image(src="logo.jpg", width=size, height=size, border_radius=12),
            ft.Text("ISALIN", size=text_size, weight=ft.FontWeight.BOLD, color=GREEN_PRIMARY),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def pill_button(label: str, on_click, *, primary: bool = True, icon: str | None = None) -> ft.Button:
        """Rounded pill button in the brand palette."""
        return ft.Button(
            label,
            on_click=on_click,
            icon=icon,
            bgcolor=GOLD if primary else WHITE,
            color=GREEN_DARK if primary else TEXT_DARK,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=24)),
        )

    # ─── RENDER (Mobile-First) ────────────────────────────────────────────────
    def render() -> None:
        nonlocal content_panel, last_is_mobile
        mobile = is_mobile()
        last_is_mobile = mobile
        content.controls.clear()
        page.controls.clear()
        page.navigation_bar = None
        page.bgcolor = GREEN_SURFACE

        pad_x = 16 if mobile else 40
        pad_y = 14 if mobile else 28

        # ══════════════════════════════════════════════════════════════════════
        # LANDING
        # ══════════════════════════════════════════════════════════════════════
        if view == "landing":
            hero_logo_size = 110 if mobile else 160
            hero_circle_size = 140 if mobile else 200
            page.add(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=pad_x, vertical=pad_y),
                    bgcolor=GREEN_SURFACE,
                    content=ft.Column([
                        # ── top nav ──
                        ft.Row([
                            logo_row(36 if mobile else 42, 16 if mobile else 18),
                            ft.Container(expand=True),
                            pill_button("Guest" if mobile else "Try as Guest", enter_guest, primary=False),
                            pill_button("Sign in", enter_auth),
                        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),

                        # ── hero banner ──
                        ft.Container(
                            margin=ft.Margin.only(top=8 if mobile else 16),
                            padding=ft.Padding.symmetric(horizontal=20 if mobile else 36, vertical=24 if mobile else 36),
                            border_radius=24 if mobile else 28,
                            bgcolor=GREEN_PRIMARY,
                            content=ft.ResponsiveRow([
                                ft.Column([
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=12, vertical=5),
                                        border_radius=20,
                                        bgcolor=GREEN_MID,
                                        content=ft.Text("FILIPINO → BAYBAYIN", size=10 if mobile else 11, color=GOLD, weight=ft.FontWeight.BOLD),
                                    ),
                                    ft.Text("Words, reimagined.", size=28 if mobile else 42, weight=ft.FontWeight.BOLD, color=WHITE),
                                    ft.Text(
                                        "Turn Filipino words into beautiful Baybayin characters in seconds.",
                                        size=15 if mobile else 17, color=GREEN_LIGHT,
                                    ),
                                    ft.Row([
                                        pill_button("Get started free", enter_guest),
                                        pill_button("Sign in", enter_auth, primary=False),
                                    ], wrap=True, spacing=10),
                                ], spacing=14, col={"xs": 12, "md": 8}),
                                ft.Container(
                                    col={"xs": 12, "md": 4},
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Container(
                                        width=hero_circle_size, height=hero_circle_size,
                                        border_radius=hero_circle_size // 2,
                                        bgcolor=GREEN_MID,
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Image(src="logo.jpg", width=hero_logo_size, height=hero_logo_size, border_radius=hero_logo_size // 2),
                                    ),
                                ),
                            ], spacing=20, run_spacing=20, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ),

                        # ── feature cards ──
                        ft.Container(
                            margin=ft.Margin.only(top=4 if mobile else 8),
                            content=ft.Column([
                                ft.Text("Everything you need", size=20 if mobile else 22, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                ft.ResponsiveRow([
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=20, border_radius=20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=GREEN_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("✦", size=20, color=GREEN_PRIMARY),
                                            ),
                                            ft.Text("Translate", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                            ft.Text("Convert Filipino words and sentences into readable Unicode Baybayin.", color=TEXT_MUTED, size=13),
                                        ], spacing=8),
                                    ),
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=20, border_radius=20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=GOLD_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("⎙", size=20, color=GOLD_HOVER),
                                            ),
                                            ft.Text("Scan & save", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                            ft.Text("Use OCR to scan an image, then save translations to your private history.", color=TEXT_MUTED, size=13),
                                        ], spacing=8),
                                    ),
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=20, border_radius=20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=MAROON_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("ᜊ", size=20, color=MAROON),
                                            ),
                                            ft.Text("Learn Baybayin", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                            ft.Text("Explore the character guide and learn the script at your own pace.", color=TEXT_MUTED, size=13),
                                        ], spacing=8),
                                    ),
                                ], spacing=14, run_spacing=14),
                            ], spacing=12),
                        ),

                        # ── footer tagline ──
                        ft.Container(
                            padding=ft.Padding.only(top=8, bottom=12),
                            content=ft.Text(
                                "A simple way to connect today's Filipino with an important writing system.",
                                color=TEXT_MUTED, text_align=ft.TextAlign.CENTER, size=13,
                            ),
                        ),
                    ], spacing=16, scroll=ft.ScrollMode.AUTO),
                )
            )
            return

        # ══════════════════════════════════════════════════════════════════════
        # AUTH
        # ══════════════════════════════════════════════════════════════════════
        if view == "auth":
            page.add(
                ft.Container(
                    expand=True,
                    padding=16 if mobile else 28,
                    bgcolor=GREEN_SURFACE,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column([
                        ft.Container(
                            width=800,
                            content=ft.ResponsiveRow([
                                # brand panel
                                ft.Container(
                                    col={"xs": 12, "md": 5},
                                    padding=24 if mobile else 32,
                                    border_radius=24,
                                    bgcolor=GREEN_PRIMARY,
                                    content=ft.Column([
                                        ft.Row([
                                            ft.Image(src="logo.jpg", width=56 if mobile else 72, height=56 if mobile else 72, border_radius=14),
                                            ft.Column([
                                                ft.Text("ISALIN", size=13, weight=ft.FontWeight.BOLD, color=GOLD),
                                                ft.Text("ᜊᜌ᜔ᜊᜌᜒᜈ᜔", size=22, color=GOLD),
                                            ], spacing=2),
                                        ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                        ft.Text("Your words deserve a beautiful script.", size=22 if mobile else 26, weight=ft.FontWeight.BOLD, color=WHITE),
                                        ft.Text("Sign in to keep your translations close, or create a free account to begin.", color=GREEN_LIGHT, size=13),
                                    ], spacing=12),
                                ),
                                # form panel
                                ft.Container(
                                    col={"xs": 12, "md": 7},
                                    padding=24 if mobile else 32,
                                    border_radius=24,
                                    bgcolor=WHITE,
                                    border=ft.Border.all(1, GREEN_BORDER),
                                    content=ft.Column([
                                        ft.Text("Welcome back", size=24 if mobile else 28, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                        ft.Text("Sign in or create an account", color=TEXT_MUTED, size=13),
                                        email,
                                        password,
                                        signup_requirements,
                                        ft.Row([
                                            pill_button("Sign in", login),
                                            pill_button("Create account", signup, primary=False),
                                        ], wrap=True, spacing=10),
                                        ft.Row([
                                            pill_button("Continue as guest →", enter_guest, primary=False),
                                            pill_button("← Home", back_to_landing, primary=False),
                                        ], wrap=True, spacing=10),
                                        status,
                                    ], spacing=14),
                                ),
                            ], spacing=16, run_spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ),
                    ], scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ),
            )
            return

        # ══════════════════════════════════════════════════════════════════════
        # WORKSPACE
        # ══════════════════════════════════════════════════════════════════════
        actions = [
            pill_button("Translate", translate),
            pill_button("Save translation", save, primary=False),
        ]
        role_badge = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            border_radius=20,
            bgcolor=GREEN_LIGHT,
            content=ft.Text(state.role.upper(), size=10 if mobile else 11, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
        )

        # ── image / OCR panel (hidden by default, toggled by button) ──
        preview_area = ft.Container(
            visible=False,
            content=ft.Row([image_preview, camera_host], wrap=True, spacing=12),
        )
        page._preview_area = preview_area
        image_panel = ft.Container(
            visible=False,
            padding=16 if mobile else 20, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
            content=ft.Column([
                ft.Column([
                    ft.Text("Scan a page", size=16 if mobile else 17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                    ft.Text("Upload or capture an image and extract the text automatically.", color=TEXT_MUTED, size=13),
                ], spacing=4),
                ft.Row([
                    ft.Button(
                        "Insert image",
                        bgcolor=GREEN_LIGHT, color=GREEN_PRIMARY,
                        action=ft.PickFiles(
                            file_picker,
                            file_type=ft.FilePickerFileType.IMAGE,
                            allow_multiple=False,
                            with_data=True,
                        ),
                    ),
                    ft.Button("Open camera", on_click=open_camera,
                              bgcolor=GREEN_LIGHT, color=GREEN_PRIMARY),
                    ft.Button("Capture photo", on_click=capture_image,
                              bgcolor=GREEN_LIGHT, color=GREEN_PRIMARY),
                    pill_button("Extract text", extract_image_text),
                ], wrap=True, spacing=8),
                ft.Container(padding=ft.Padding.only(top=4), content=image_name),
                preview_area,
            ], spacing=10),
        )

        def toggle_scan_panel(_: Any) -> None:
            image_panel.visible = not image_panel.visible
            if not image_panel.visible:
                stop_desktop_camera()
                camera_host.visible = False
            page.update()

        # ── input / output cards (stack on mobile, side-by-side on desktop) ──
        input_panel = ft.Container(
            col={"xs": 12, "md": 6},
            padding=16 if mobile else 22, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
            content=ft.Column([
                ft.Text("Filipino text", size=15, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                input_text,
            ], spacing=10),
        )
        output_panel = ft.Container(
            col={"xs": 12, "md": 6},
            padding=16 if mobile else 22, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(2, GOLD),
            content=ft.Column([
                ft.Row([
                    ft.Text("Baybayin result", size=15, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                        border_radius=10,
                        bgcolor=GOLD_LIGHT,
                        content=ft.Text("OUTPUT", size=9, color=GOLD_HOVER, weight=ft.FontWeight.BOLD),
                    ),
                ], spacing=8),
                output_text,
            ], spacing=10),
        )

        # ── welcome banner (compact) ──
        welcome_banner = ft.Container(
            padding=ft.Padding.symmetric(horizontal=18 if mobile else 24, vertical=14 if mobile else 18),
            border_radius=20,
            bgcolor=GREEN_PRIMARY,
            content=ft.Row([
                ft.Column([
                    ft.Text("Welcome to your studio" if mobile else "Welcome to your translation studio",
                            size=16 if mobile else 18, weight=ft.FontWeight.BOLD, color=WHITE),
                    ft.Text("Translate, scan, and learn Baybayin.", color=GREEN_LIGHT, size=12 if mobile else 13),
                ], spacing=3, expand=True),
                ft.Text("ᜊᜌᜒᜈ᜔", size=24 if mobile else 28, color=GOLD),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

        content_panel = ft.Container(
            visible=workspace_tab != "translator",
            padding=16 if mobile else 20, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
            content=content,
        )

        # ── mobile top bar vs desktop header ──
        if mobile:
            header = ft.Row([
                logo_row(34, 15),
                ft.Container(expand=True),
                role_badge,
                pill_button(
                    "Sign out" if state.is_registered else "Sign in",
                    logout if state.is_registered else enter_auth,
                    primary=False,
                ),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=6)
        else:
            header = ft.Row([
                ft.Column([
                    ft.Text("Translator workspace", size=24, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                    ft.Text("A calm place to turn Filipino text into Baybayin.", color=TEXT_MUTED, size=14),
                ], spacing=4),
                role_badge,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

        translator_body = ft.Column([
            welcome_banner,
            pill_button("📷  Scan image", toggle_scan_panel, primary=False),
            image_panel,
            ft.ResponsiveRow([input_panel, output_panel], spacing=14, run_spacing=14),
            ft.Container(
                padding=14, border_radius=18,
                bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Row([mode, *actions], wrap=True, spacing=10),
            ),
        ], spacing=14, visible=workspace_tab == "translator")

        workspace_main = ft.Column([
            header,
            translator_body,
            content_panel,
            status,
        ], spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)

        if mobile:
            # Bottom NavigationBar for thumb-friendly mobile navigation
            destinations = [
                ft.NavigationBarDestination(icon=ft.Icons.TRANSLATE, label="Translate"),
                ft.NavigationBarDestination(icon=ft.Icons.HISTORY, label="History"),
                ft.NavigationBarDestination(icon=ft.Icons.MENU_BOOK, label="Guide"),
            ]
            tab_handlers = [show_translator, show_history, show_guide]
            tab_order = ["translator", "history", "guide"]
            if state.role in {"reviewer", "admin"}:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.RATE_REVIEW, label="Reviews"))
                tab_handlers.append(show_reviews)
                tab_order.append("reviews")
            if state.is_admin:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.ADMIN_PANEL_SETTINGS, label="Admin"))
                tab_handlers.append(admin_panel)
                tab_order.append("admin")

            async def on_nav_change(e: Any) -> None:
                idx = e.control.selected_index
                if 0 <= idx < len(tab_handlers):
                    await tab_handlers[idx](None)

            selected_idx = tab_order.index(workspace_tab) if workspace_tab in tab_order else 0
            page.navigation_bar = ft.NavigationBar(
                selected_index=selected_idx,
                bgcolor=WHITE,
                indicator_color=GREEN_LIGHT,
                destinations=destinations,
                on_change=on_nav_change,
            )
            page.add(
                ft.Container(
                    expand=True, padding=14,
                    bgcolor=GREEN_SURFACE,
                    content=workspace_main,
                )
            )
        else:
            # Desktop sidebar
            sidebar_controls = [
                ft.Image(src="logo.jpg", width=52, height=52, border_radius=12),
                ft.Text("ISALIN", size=13, weight=ft.FontWeight.BOLD, color=GOLD),
                ft.Divider(height=1, color="#2A8F4F"),
                ft.Text("WORKSPACE", size=10, color=GREEN_LIGHT, weight=ft.FontWeight.W_600),
                pill_button("Translator", show_translator, primary=workspace_tab == "translator"),
                pill_button("My history", show_history, primary=workspace_tab == "history"),
                pill_button("Character guide", show_guide, primary=workspace_tab == "guide"),
            ]
            if state.role in {"reviewer", "admin"}:
                sidebar_controls.append(pill_button("Reviews", show_reviews, primary=workspace_tab == "reviews"))
            if state.is_admin:
                sidebar_controls.append(pill_button("Admin panel", admin_panel, primary=workspace_tab == "admin"))
            sidebar_controls.extend([
                ft.Container(expand=True),
                ft.Text(f"Signed in as {state.role}" if state.is_registered else "Guest mode",
                        color=GREEN_LIGHT, size=12),
                pill_button(
                    "Sign out" if state.is_registered else "Sign in / Create account",
                    logout if state.is_registered else enter_auth,
                    primary=False,
                ),
            ])
            sidebar = ft.Container(
                width=200, padding=20, border_radius=24,
                bgcolor=GREEN_DARK,
                content=ft.Column(sidebar_controls, spacing=10),
            )
            page.add(
                ft.Container(
                    expand=True, padding=20,
                    bgcolor=GREEN_SURFACE, border_radius=28,
                    content=ft.Row([sidebar, workspace_main], expand=True, spacing=20),
                )
            )

    def handle_resize(_: Any) -> None:
        if last_is_mobile is not None and is_mobile() != last_is_mobile:
            render()

    page.on_resize = handle_resize
    page.on_close = lambda _: stop_desktop_camera()

    try:
        await state.refresh_profile()
    except Exception as exc:
        notice(f"Local database unavailable: {exc}", True)
    render()


if __name__ == "__main__":
    ft.run(main)




