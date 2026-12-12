"""Flet UI backed exclusively by the local SQLite app service layer."""
import asyncio
from datetime import date, datetime, timedelta
import logging
import os
from typing import Any
import flet as ft
try:
    import flet_camera as fc
except ImportError:
    fc = None
from dotenv import load_dotenv
from app.api_client import build_tts_url, lookup_word
from app import services
from app.services import PermissionDenied
from baybayin import (
    BAYBAYIN_CONSONANT_CHART,
    BAYBAYIN_VOWEL_CHART,
    breakdown_text,
    from_baybayin,
    generate_quiz_question,
    get_word_of_the_day,
    to_baybayin,
)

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
        self.username = None
        self.role = 'guest'
        self.token = None
    @property
    def is_admin(self): return self.role == 'admin'
    @property
    def is_registered(self): return self.user is not None
    async def refresh_profile(self):
        """Refresh the signed-in user and current database-assigned role."""
        profile = services.get_session_profile(self.db, self.token)
        if profile:
            self.user = profile["user_id"]
            self.username = profile["username"]
            self.role = profile["role"]
            return
        self.user=None; self.username=None; self.role='guest'; self.token=None
    async def sign_in(self, username, password):
        """Authenticate an account and retain its short-lived token in memory."""
        uid,token=services.login_account(self.db,username,password)
        if not uid: raise ValueError(token)
        self.user,self.token=uid,token
        await self.refresh_profile()
    async def sign_up(self, username, password):
        """Register a least-privilege translator account through the auth service."""
        services.register_account(self.db,username,password)
    async def sign_out(self):
        """Revoke the session token and clear the local UI identity."""
        if self.token: services.logout_account(self.db, self.token)
        self.user,self.username,self.role,self.token=None,None,'guest',None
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
    async def audit_rows(self):
        """Return audit trail rows for an auditor or administrator."""
        return services.audit_rows(self.db,self.token)
    async def verify_audit(self):
        """Verify the HMAC-chained audit log for an auditor or administrator."""
        return services.verify_audit_chain(self.db,self.token)
    async def toggle_favorite(self, item_id):
        """Toggle the favorite flag on an owned translation."""
        return services.toggle_favorite(self.db, self.token, int(item_id))
    async def record_quiz_score(self, score, total):
        """Record a completed practice quiz score for the signed-in user."""
        return services.record_quiz_score(self.db, self.token, score, total)
    async def quiz_scores(self):
        """Return recent practice quiz scores for the signed-in user."""
        return services.list_quiz_scores(self.db, self.token)
    async def list_word_of_day(self):
        """Return custom Word of the Day entries."""
        return services.list_word_of_day(self.db)
    async def add_word_of_day(self, word, meaning):
        """Create a custom Word of the Day entry."""
        return services.add_word_of_day(self.db, self.token, word, meaning)
    async def delete_word_of_day(self, item_id):
        """Delete a custom Word of the Day entry."""
        services.delete_word_of_day(self.db, self.token, int(item_id))
    async def list_quiz_questions(self):
        """Return custom quiz questions."""
        return services.list_quiz_questions(self.db)
    async def add_quiz_question(self, prompt, answer, wrong1, wrong2, wrong3, explanation=""):
        """Create a custom 4-choice quiz question."""
        return services.add_quiz_question(self.db, self.token, prompt, answer, wrong1, wrong2, wrong3, explanation)
    async def delete_quiz_question(self, item_id):
        """Delete a custom quiz question."""
        services.delete_quiz_question(self.db, self.token, int(item_id))
    async def analytics(self):
        """Return aggregate usage analytics for administrators."""
        return services.analytics_summary(self.db, self.token)

async def main(page: ft.Page) -> None:
    page.title = "ISALIN – Filipino to Baybayin"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = GREEN_SURFACE
    page.padding = 0
    db, db_path = services.open_database()
    print("ISALIN database:", db_path)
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
        width=245,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    direction = ft.Dropdown(
        label="Direction",
        value="fil_to_bay",
        options=[
            ft.dropdown.Option("fil_to_bay", "Filipino → Baybayin"),
            ft.dropdown.Option("bay_to_fil", "Baybayin → Filipino"),
        ],
        width=245,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    input_panel_title = ft.Text("Filipino text", size=15, weight=ft.FontWeight.BOLD, color=TEXT_DARK)
    output_panel_title = ft.Text("Baybayin result", size=15, weight=ft.FontWeight.BOLD, color=TEXT_DARK)

    def sync_direction_labels() -> None:
        is_reverse = (direction.value or "fil_to_bay") == "bay_to_fil"
        input_panel_title.value = "Baybayin text" if is_reverse else "Filipino text"
        output_panel_title.value = "Filipino reading" if is_reverse else "Baybayin result"
        input_text.label = "Paste Baybayin text here..." if is_reverse else "Type your Filipino text here..."
        output_text.label = "Filipino reading" if is_reverse else "Baybayin output"
        mode.visible = not is_reverse
    auto_translate = ft.Switch(label="Live translate", value=True, active_color=GREEN_PRIMARY)
    content = ft.Column(expand=True)
    content_panel: ft.Container | None = None
    breakdown_list = ft.Column(spacing=10)
    breakdown_panel = ft.Container(
        visible=False,
        padding=16,
        border_radius=20,
        bgcolor=WHITE,
        border=ft.Border.all(1, GREEN_BORDER),
        content=ft.Column([
            ft.Text("Syllable breakdown", size=16, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
            ft.Text(
                "See how each word splits into syllables and which Baybayin character each syllable becomes.",
                size=12,
                color=TEXT_MUTED,
            ),
            breakdown_list,
        ], spacing=8),
    )
    image_preview = ft.Image(src=b"", width=320, height=220, fit=ft.BoxFit.CONTAIN, visible=False)
    image_name = ft.Text("Step 1: choose an image or take a photo.", color=TEXT_MUTED, size=13)
    image_bytes: bytes | None = None
    extract_button: ft.Button | None = None
    capture_button: ft.OutlinedButton | None = None
    # Use the device camera on web and native mobile; Windows desktop uses OpenCV.
    use_device_camera = bool(
        fc
        and (
            page.web
            or (page.platform is not None and page.platform.is_mobile())
        )
    )
    camera = fc.Camera(
        preview_enabled=True,
        width=280,
        height=160,
    ) if use_device_camera else None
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
    clipboard = ft.Clipboard()
    url_launcher = ft.UrlLauncher()
    page.services.extend([file_picker, clipboard, url_launcher])

    def set_image(data: bytes, name: str) -> None:
        nonlocal image_bytes
        image_bytes = data
        image_preview.src = data
        image_preview.visible = True
        image_name.value = f"Image ready: {name} · Tap Extract text when ready."
        if extract_button is not None:
            extract_button.disabled = False
        if hasattr(page, '_preview_area'):
            page._preview_area.visible = True
        page.update()

    async def handle_image_result(e: ft.FilePickerResultEvent) -> None:
        if e.files and e.files[0].bytes:
            selected = e.files[0]
            set_image(selected.bytes, selected.name)
        else:
            notice("No image selected.")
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
                capture_button.visible = False
                capture_button.disabled = True
                notice("Camera closed.")
                page.update()
                return
            try:
                camera_host.visible = True
                camera_hint.value = "Starting camera preview..."
                capture_button.visible = True
                capture_button.disabled = True
                capture_button.content = "Starting camera…"
                page.update()
                cap = await asyncio.to_thread(open_best_capture)
                if cap is None:
                    camera_hint.value = "No camera found or camera is in use."
                    capture_button.content = "Camera unavailable"
                    notice("No camera was found on this device. Check Windows camera privacy settings.", True)
                    page.update()
                    return
                cam_cap = cap
                cam_running = True
                camera_hint.value = "Preview active. Position the page in the frame, then capture."
                capture_button.visible = True
                capture_button.disabled = False
                capture_button.content = "Capture photo"
                notice("Camera ready. Capture a photo when the preview appears.")
                page.update()
                cam_task = asyncio.create_task(stream_desktop_camera())
            except Exception as exc:
                camera_hint.value = "Camera could not start."
                capture_button.content = "Camera unavailable"
                capture_button.disabled = True
                notice("Camera is unavailable. Check that it is connected and permitted.", True)
                page.update()
            return
        try:
            # Mount the Camera control in the visible tree before calling any
            # method on it, otherwise Flet's invoke-method listener times out.
            camera_host.visible = True
            camera_hint.value = "Starting camera preview..."
            capture_button.visible = True
            capture_button.disabled = True
            capture_button.content = "Starting camera…"
            page.update()
            await asyncio.sleep(0.35)
            cameras = await camera.get_available_cameras()
            if not cameras:
                notice("No camera was found on this device.", True)
                camera_hint.value = "No camera was found. Choose an image from your device instead."
                capture_button.content = "Camera unavailable"
                page.update()
                return
            selected_camera = next(
                (
                    available
                    for available in cameras
                    if available.lens_direction == fc.CameraLensDirection.BACK
                ),
                None,
            )
            rear_camera_available = selected_camera is not None
            if selected_camera is None:
                selected_camera = cameras[0]
            await camera.initialize(
                selected_camera,
                fc.ResolutionPreset.MEDIUM,
                enable_audio=False,
            )
            if rear_camera_available:
                camera_hint.value = "Rear camera ready. Position the page in the frame, then capture."
                notice("Rear camera ready. Capture a photo when the preview appears.")
            else:
                camera_hint.value = "Rear camera unavailable; using the available camera. Position the page in the frame, then capture."
                notice("Rear camera unavailable. Using the available camera.", True)
            capture_button.visible = True
            capture_button.disabled = False
            capture_button.content = "Capture photo"
            page.update()
            await asyncio.sleep(0.2)
            camera.update()
        except Exception as exc:
            camera_hint.value = "Camera could not start. Check browser camera permission."
            capture_button.visible = True
            capture_button.disabled = True
            capture_button.content = "Camera unavailable"
            notice("Camera is unavailable. Check browser camera permission.", True)
        page.update()

    async def capture_image(_: Any) -> None:
        if camera is None:
            if not cam_running or latest_frame is None:
                notice("Open the camera first.", True)
                page.update()
                return
            set_image(latest_frame, "camera-capture.png")
            camera_hint.value = "Photo captured. Tap Extract text below to read the page."
            page.update()
            return
        if not camera_host.visible:
            notice("Open the camera first.", True)
            page.update()
            return
        try:
            captured = await camera.take_picture()
            set_image(captured, "camera-capture.png")
            camera_hint.value = "Photo captured. Tap Extract text below to read the page."
        except Exception as exc:
            notice("Could not capture the photo.", True)
        page.update()

    async def process_image() -> None:
        if not image_bytes:
            notice("Insert or capture an image first.", True)
            page.update()
            return
        if extract_button is not None:
            extract_button.disabled = True
            extract_button.content = "Extracting text…"
            page.update()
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
                refresh_breakdown("")
                image_name.value = "No readable text found. Try a clearer, well-lit photo."
                notice("No readable text was found in the image.", True)
            else:
                direction.value = "fil_to_bay"
                sync_direction_labels()
                output_text.value = to_baybayin(input_text.value, mode.value or "virama")
                refresh_breakdown(input_text.value)
                image_name.value = "Text extracted. Review it in the Filipino text box below."
                notice("Text extracted and translated automatically.")
        except Exception:
            image_name.value = "Could not read this image. Try a clearer, well-lit photo."
            notice("OCR could not process the image.", True)
        finally:
            if extract_button is not None:
                extract_button.disabled = False
                extract_button.content = "Extract text"
        page.update()

    async def extract_image_text(_: Any = None) -> None:
        await process_image()

    async def play_pronunciation(text: str) -> None:
        """Open the Text-to-Speech API audio stream for the given Filipino text."""
        try:
            tts_url = build_tts_url(text, "tl")
            await url_launcher.launch_url(tts_url)
            notice(f"Pronouncing '{text.strip()[:30]}'...")
        except ValueError as exc:
            notice(str(exc), True)
        except Exception:
            notice("Could not open audio pronunciation.", True)
        page.update()

    async def show_word_meaning(word: str) -> None:
        """Look up a word's definition and examples using the Dictionary API."""
        clean = (word or "").strip()
        if not clean:
            return
        body = ft.Column([
            ft.Row([ft.ProgressRing(width=18, height=18), ft.Text(f"Looking up '{clean}'...", color=TEXT_MID)], spacing=10),
        ], tight=True, spacing=8)
        dialog = ft.AlertDialog(
            title=ft.Row([
                ft.Text(clean, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Text(to_baybayin(clean, mode.value or "virama"), size=20, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
            ], spacing=10),
            content=ft.Container(width=440, content=body),
            actions=[
                ft.TextButton("Listen", icon=ft.Icons.VOLUME_UP, on_click=lambda _: page.run_task(play_pronunciation, clean)),
                ft.TextButton("Close", on_click=lambda _: page.pop_dialog()),
            ],
        )
        page.show_dialog(dialog)
        try:
            data = await asyncio.to_thread(lookup_word, clean)
            body.controls.clear()
            body.controls.append(
                ft.Text(f"{data['language']} · Source: {data['source']}", size=12, color=TEXT_MUTED)
            )
            for entry in data["entries"]:
                items = [ft.Text(f"• {d}", size=13, color=TEXT_DARK) for d in entry["definitions"]]
                for ex in entry["examples"]:
                    items.append(ft.Text(f"   \"{ex}\"", size=12, italic=True, color=TEXT_MID))
                body.controls.append(
                    ft.Container(
                        padding=10,
                        border_radius=10,
                        bgcolor=GREEN_SURFACE,
                        border=ft.Border.all(1, GREEN_BORDER),
                        content=ft.Column([
                            ft.Text(entry["part_of_speech"], size=12, weight=ft.FontWeight.BOLD, color=GREEN_PRIMARY),
                            *items,
                        ], spacing=4),
                    )
                )
        except LookupError as exc:
            body.controls.clear()
            body.controls.append(ft.Text(str(exc), size=13, color=MAROON))
        except Exception:
            body.controls.clear()
            body.controls.append(ft.Text("Dictionary API unavailable. Check your internet connection.", size=13, color=MAROON))
        page.update()

    def refresh_breakdown(source_text: str) -> None:
        """Populate the syllable-by-syllable Baybayin breakdown for the current input."""
        breakdown_list.controls.clear()
        words = breakdown_text(source_text, mode.value or "virama")
        if not words:
            breakdown_panel.visible = False
            return
        for item in words:
            chips = [
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                    border_radius=12,
                    bgcolor=GREEN_LIGHT,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Text(syl, size=11, color=TEXT_MID, weight=ft.FontWeight.W_600),
                        ft.Text(glyph, size=20, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                )
                for syl, glyph in item["syllables"]
            ]
            breakdown_list.controls.append(
                ft.Container(
                    padding=12,
                    border_radius=14,
                    bgcolor=GREEN_SURFACE,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Row([
                            ft.Row([
                                ft.Text(str(item["word"]), size=14, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                ft.Text("→", size=14, color=TEXT_MUTED),
                                ft.Text(str(item["baybayin"]), size=18, weight=ft.FontWeight.BOLD, color=GREEN_PRIMARY),
                            ], wrap=True, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                            ft.TextButton(
                                "Meaning",
                                icon=ft.Icons.MENU_BOOK_OUTLINED,
                                on_click=lambda _, w=str(item["word"]): page.run_task(show_word_meaning, w),
                            ),
                        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Row(chips, wrap=True, spacing=8, run_spacing=8),
                    ], spacing=8),
                )
            )
        breakdown_panel.visible = True

    def show_baybayin_info(_: Any = None) -> None:
        """Open a modal dialog explaining how Baybayin script and kudlit marks work."""
        info_points = [
            ("1. Consonant + inherent 'a'", "Each consonant character naturally includes the vowel 'a' (for example, ᜊ = ba, ᜃ = ka)."),
            ("2. Kudlit marks (e/i and o/u)", "Add a kudlit above (◌ᜒ) for e/i (ᜊᜒ = be/bi), or below (◌ᜓ) for o/u (ᜊᜓ = bo/bu)."),
            ("3. Final consonants (Virama ◌᜔)", "A consonant without a following vowel gets a virama (ᜌ᜔ = y) to cancel 'a', or is left unmarked in 'Drop final consonant marker' mode."),
            ("4. Standalone vowels", "Use ᜀ (a), ᜁ (e/i), and ᜂ (o/u) when a vowel stands alone or starts a word (e.g., ᜀᜃᜓ = ako)."),
            ("5. Shared & special sounds", "'ng' is one letter (ᜅ), and 'd' and 'r' share one letter (ᜇ). Loan letters (c, q, f, v, z, j, x, ñ) map to Filipino sounds, while 'mga' (manga) and 'ng' (nang) follow pronunciation."),
        ]
        dialog = ft.AlertDialog(
            title=ft.Row([
                ft.Icon(ft.Icons.INFO_OUTLINE, color=GREEN_PRIMARY),
                ft.Text("How Baybayin works", weight=ft.FontWeight.BOLD, color=TEXT_DARK),
            ], spacing=8),
            content=ft.Container(
                width=460,
                content=ft.Column([
                    ft.Text(
                        "Baybayin is an abugida (syllabic script) where each character represents a syllable rather than a single letter.",
                        size=13,
                        color=TEXT_MID,
                    ),
                    *[
                        ft.Container(
                            padding=10,
                            border_radius=10,
                            bgcolor=GREEN_SURFACE,
                            border=ft.Border.all(1, GREEN_BORDER),
                            content=ft.Column([
                                ft.Text(heading, size=13, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                ft.Text(body, size=12, color=TEXT_MID),
                            ], spacing=2),
                        )
                        for heading, body in info_points
                    ],
                ], spacing=8, tight=True, scroll=ft.ScrollMode.AUTO),
            ),
            actions=[
                ft.TextButton("Close", on_click=lambda _: page.pop_dialog()),
            ],
        )
        page.show_dialog(dialog)

    def notice(message: str, error: bool = False) -> None:
        status.value = ""
        page.show_dialog(ft.SnackBar(
            content=ft.Text(message, color=WHITE),
            bgcolor=MAROON if error else GREEN_DARK,
            behavior=ft.SnackBarBehavior.FLOATING,
            show_close_icon=True,
        ))

    async def translate(_: Any = None) -> None:
        try:
            text_value = input_text.value or ""
            if (direction.value or "fil_to_bay") == "bay_to_fil":
                output_text.value = from_baybayin(text_value)
                refresh_breakdown("")
            else:
                output_text.value = to_baybayin(text_value, mode.value or "virama")
                refresh_breakdown(text_value)
            if text_value.strip():
                notice("Translated.")
            else:
                status.value = ""
        except ValueError as exc:
            notice(str(exc), True)
        page.update()

    async def handle_live_change(_: Any) -> None:
        if auto_translate.value:
            await translate(None)

    def handle_direction_change(_: Any) -> None:
        sync_direction_labels()
        page.run_task(translate, None)
        if (direction.value or "fil_to_bay") == "bay_to_fil":
            open_keyboard(None)

    keyboard_preview = ft.Text(
        "",
        size=18,
        color=WHITE,
        weight=ft.FontWeight.W_600,
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
        expand=True,
    )

    def sync_keyboard_preview() -> None:
        val = input_text.value or ""
        keyboard_preview.value = val if val else "Tap keys below to type Baybayin..."

    async def insert_baybayin_char(char: str) -> None:
        input_text.value = (input_text.value or "") + char
        sync_keyboard_preview()
        if auto_translate.value:
            await translate(None)
        else:
            page.update()

    async def backspace_input(_: Any) -> None:
        current = input_text.value or ""
        input_text.value = current[:-1]
        sync_keyboard_preview()
        if auto_translate.value:
            await translate(None)
        else:
            page.update()

    def keycap(
        glyph: str,
        sub: str = "",
        on_tap: Any = None,
        width: int = 44,
        height: int = 48,
        bg: str = "#2B3040",
    ) -> ft.Container:
        content_col = (
            ft.Column(
                [
                    ft.Text(glyph, size=18, color=WHITE, weight=ft.FontWeight.W_600),
                    ft.Text(sub, size=9, color="#9AA3B8"),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=0,
            )
            if sub
            else ft.Text(glyph, size=15, color=WHITE, weight=ft.FontWeight.W_600)
        )
        return ft.Container(
            width=width,
            height=height,
            bgcolor=bg,
            border_radius=8,
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=on_tap,
            content=content_col,
        )

    def open_keyboard(_: Any = None) -> None:
        sync_keyboard_preview()
        mobile = is_mobile()
        kw = 38 if mobile else 48
        kh = 46 if mobile else 50
        row1 = [
            keycap("\u1700", "a", lambda _: page.run_task(insert_baybayin_char, "\u1700"), kw, kh),
            keycap("\u1701", "e/i", lambda _: page.run_task(insert_baybayin_char, "\u1701"), kw, kh),
            keycap("\u1702", "o/u", lambda _: page.run_task(insert_baybayin_char, "\u1702"), kw, kh),
            keycap("\u1712", "e/i", lambda _: page.run_task(insert_baybayin_char, "\u1712"), kw, kh, "#3A4156"),
            keycap("\u1713", "o/u", lambda _: page.run_task(insert_baybayin_char, "\u1713"), kw, kh, "#3A4156"),
            keycap("\u1714", "vir", lambda _: page.run_task(insert_baybayin_char, "\u1714"), kw, kh, "#3A4156"),
        ]
        row2 = [
            keycap(g, lbl, lambda _, ch=g: page.run_task(insert_baybayin_char, ch), kw, kh)
            for lbl, g in (("ka", "\u1703"), ("ga", "\u1704"), ("nga", "\u1705"), ("ta", "\u1706"), ("da", "\u1707"), ("na", "\u1708"), ("pa", "\u1709"))
        ]
        row3 = [
            *[
                keycap(g, lbl, lambda _, ch=g: page.run_task(insert_baybayin_char, ch), kw, kh)
                for lbl, g in (("ba", "\u170A"), ("ma", "\u170B"), ("ya", "\u170C"), ("la", "\u170E"), ("wa", "\u170F"), ("sa", "\u1710"), ("ha", "\u1711"))
            ],
            keycap("⌫", "", backspace_input, kw + 8, kh, "#3A4156"),
        ]
        row4 = [
            keycap(",", "", lambda _: page.run_task(insert_baybayin_char, ","), kw, kh, "#3A4156"),
            keycap("space", "", lambda _: page.run_task(insert_baybayin_char, " "), 140 if mobile else 200, kh, "#2B3040"),
            keycap(".", "", lambda _: page.run_task(insert_baybayin_char, "."), kw, kh, "#3A4156"),
            keycap("↵", "", lambda _: page.pop_dialog(), kw + 16, kh, GREEN_PRIMARY),
        ]
        sheet = ft.BottomSheet(
            bgcolor="#181B24",
            show_drag_handle=True,
            content=ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                bgcolor="#181B24",
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                keyboard_preview,
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE,
                                    icon_color="#9AA3B8",
                                    on_click=lambda _: page.pop_dialog(),
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Row(row1, alignment=ft.MainAxisAlignment.CENTER, spacing=5, wrap=True, run_spacing=5),
                        ft.Row(row2, alignment=ft.MainAxisAlignment.CENTER, spacing=5, wrap=True, run_spacing=5),
                        ft.Row(row3, alignment=ft.MainAxisAlignment.CENTER, spacing=5, wrap=True, run_spacing=5),
                        ft.Row(row4, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
                    ],
                    tight=True,
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ),
        )
        page.show_dialog(sheet)

    input_text.on_change = handle_live_change
    mode.on_select = lambda _: page.run_task(translate, None)
    direction.on_select = handle_direction_change

    async def copy_output(_: Any) -> None:
        value = output_text.value or ""
        if not value.strip():
            notice("Translate some text first before copying.", True)
            page.update()
            return
        await clipboard.set(value)
        notice("Copied output to clipboard.")
        page.update()

    def build_baybayin_card_png(source_text: str, baybayin_text: str) -> bytes:
        """Render a clean green-and-gold ISALIN card PNG in memory."""
        import io
        from PIL import Image, ImageDraw, ImageFont

        width, height = 840, 440
        img = Image.new("RGB", (width, height), (13, 59, 30))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([(24, 24), (width - 24, height - 24)], radius=24, fill=(244, 250, 246), outline=(232, 182, 23), width=4)

        def load_font(candidates: tuple[str, ...], size: int) -> ImageFont.ImageFont:
            for path in candidates:
                if os.path.exists(path):
                    try:
                        return ImageFont.truetype(path, size)
                    except OSError:
                        pass
            return ImageFont.load_default()

        title_font = load_font((r"C:\Windows\Fonts\seguisb.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"), 24)
        tagalog_font = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "NotoSansTagalog-Regular.ttf")
        bay_font = load_font((tagalog_font, r"C:\Windows\Fonts\seguihis.ttf", r"C:\Windows\Fonts\seguisym.ttf", "/usr/share/fonts/truetype/noto/NotoSansTagalog-Regular.ttf"), 46)
        body_font = load_font((r"C:\Windows\Fonts\segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), 24)

        draw.text((52, 46), "ISALIN  |  Filipino to Baybayin", fill=(26, 122, 61), font=title_font)
        draw.line([(52, 88), (width - 52, 88)], fill=(200, 230, 207), width=2)
        draw.text((52, 118), baybayin_text[:60], fill=(13, 40, 24), font=bay_font)
        draw.text((52, 250), source_text[:90], fill=(58, 107, 74), font=body_font)
        draw.text((52, height - 68), "Generated with ISALIN", fill=(107, 154, 123), font=body_font)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    async def export_card(_: Any) -> None:
        source_val = (input_text.value or "").strip()
        output_val = (output_text.value or "").strip()
        if not output_val:
            notice("Translate some text first before exporting.", True)
            page.update()
            return
        bay_text = source_val if (direction.value or "fil_to_bay") == "bay_to_fil" else output_val
        fil_text = output_val if (direction.value or "fil_to_bay") == "bay_to_fil" else source_val
        try:
            png_bytes = await asyncio.to_thread(build_baybayin_card_png, fil_text, bay_text)
            await file_picker.save_file(
                dialog_title="Save Baybayin card",
                file_name="isalin-baybayin.png",
                file_type=ft.FilePickerFileType.IMAGE,
                allowed_extensions=["png"],
                src_bytes=png_bytes,
            )
            notice("Baybayin card PNG ready.")
        except Exception:
            notice("Could not export the Baybayin card image.", True)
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

    def build_about_cards(mobile: bool) -> ft.ResponsiveRow:
        align = ft.CrossAxisAlignment.CENTER if mobile else ft.CrossAxisAlignment.START
        t_align = ft.TextAlign.CENTER if mobile else ft.TextAlign.START
        items = [
            ("Our Mission", "Make learning Baybayin approachable and interactive for students, educators, and anyone exploring Philippine writing heritage.", ft.Icons.SCHOOL_OUTLINED, GREEN_LIGHT, GREEN_PRIMARY),
            ("What ISALIN Offers", "Filipino ↔ Baybayin conversion (virama & drop), camera OCR, Wiktionary word meanings, Tagalog TTS audio, and daily Word of the Day.", ft.Icons.AUTO_AWESOME_OUTLINED, GOLD_LIGHT, GOLD_HOVER),
            ("Account & Security", "Signed-in learners unlock saved history, the Character Guide, and Practice Quiz tracking, backed by role-based access and audit logs.", ft.Icons.VERIFIED_USER_OUTLINED, MAROON_LIGHT, MAROON),
        ]
        return ft.ResponsiveRow([
            ft.Container(
                col={"xs": 12, "md": 4},
                padding=16 if mobile else 20,
                border_radius=18,
                bgcolor=WHITE,
                border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Column([
                    ft.Container(
                        width=40, height=40, border_radius=12,
                        bgcolor=bg, alignment=ft.Alignment.CENTER,
                        content=ft.Icon(ic, size=20, color=fg),
                    ),
                    ft.Text(title, size=16, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=t_align),
                    ft.Text(desc, size=13, color=TEXT_MUTED, text_align=t_align),
                ], spacing=8, horizontal_alignment=align),
            )
            for title, desc, ic, bg, fg in items
        ], spacing=12, run_spacing=12)

    async def show_about(_: Any = None) -> None:
        """Render the About Us page inside the workspace."""
        nonlocal workspace_tab
        workspace_tab = "about"
        status.value = ""
        render()
        mobile = is_mobile()
        content.controls.clear()
        content.controls.extend([
            ft.Container(
                padding=18 if mobile else 24,
                border_radius=18,
                bgcolor=GREEN_PRIMARY,
                content=ft.Column([
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                        border_radius=16,
                        bgcolor=GREEN_MID,
                        content=ft.Text("ABOUT ISALIN", size=10, color=GOLD, weight=ft.FontWeight.BOLD),
                    ),
                    ft.Text("Preserving Baybayin for modern learners.", size=22 if mobile else 26, weight=ft.FontWeight.BOLD, color=WHITE),
                    ft.Text(
                        "ISALIN bridges everyday Filipino with the traditional Baybayin script through instant transliteration, OCR scanning, dictionary lookups, audio pronunciation, and guided practice.",
                        size=13 if mobile else 14,
                        color=GREEN_LIGHT,
                    ),
                ], spacing=8),
            ),
            build_about_cards(mobile),
        ])
        if content_panel:
            content_panel.visible = True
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
            history_search = ft.TextField(label="Search history", width=260, prefix_icon=ft.Icons.SEARCH)
            fav_only = ft.Switch(label="Favorites only", value=False, active_color=GOLD)
            cards_host = ft.Column(spacing=8)

            def render_history_cards(_: Any = None) -> None:
                cards_host.controls.clear()
                query = (history_search.value or "").strip().lower()
                filtered = [
                    r for r in rows
                    if (not fav_only.value or r.get("favorite"))
                    and (not query or query in str(r["source_text"]).lower() or query in str(r["result_text"]).lower())
                ]
                if not rows:
                    cards_host.controls.append(ft.Text(
                        "No saved translations yet. Translate a phrase, then tap Save translation.",
                        color=TEXT_MUTED,
                        size=14,
                        text_align=ft.TextAlign.CENTER if is_mobile() else ft.TextAlign.START,
                    ))
                    page.update()
                    return
                if not filtered:
                    cards_host.controls.append(ft.Text(
                        "No matching translations. Try another search or clear the favorites filter.",
                        color=TEXT_MUTED,
                        size=14,
                        text_align=ft.TextAlign.CENTER if is_mobile() else ft.TextAlign.START,
                    ))
                    page.update()
                    return
                for row in filtered:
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

                    async def toggle_fav(item_id: int) -> None:
                        try:
                            is_fav = await state.toggle_favorite(item_id)
                            notice("Added to favorites." if is_fav else "Removed from favorites.")
                            await show_history(None)
                        except Exception:
                            notice("Could not update favorite status.", True)
                            page.update()

                    actions = []
                    if state.role in {"user", "contributor", "admin"}:
                        actions.extend([
                            ft.IconButton(
                                icon=ft.Icons.STAR if row.get("favorite") else ft.Icons.STAR_BORDER,
                                icon_color=GOLD if row.get("favorite") else TEXT_MUTED,
                                tooltip="Favorite",
                                on_click=lambda _, rid=row["id"]: page.run_task(toggle_fav, rid),
                            ),
                            ft.TextButton("Save changes", on_click=lambda _, rid=row["id"], src=source_field, dst=result_field, mode=row["final_consonant"]: page.run_task(save_row, rid, src, dst, mode)),
                            ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(delete_row, rid)),
                        ])
                    if state.role in {"contributor", "admin"}:
                        actions.append(ft.TextButton("Request review", on_click=lambda _, rid=row["id"]: page.run_task(request_review_ui, rid)))
                    cards_host.controls.append(ft.Container(
                        padding=14,
                        border_radius=14,
                        bgcolor=GREEN_SURFACE,
                        border=ft.Border.all(1, GREEN_BORDER),
                        content=ft.Column([
                            source_field,
                            result_field,
                            ft.Text(row.get("created_at", ""), size=11, color=TEXT_MUTED),
                            ft.Row(actions, wrap=True),
                        ], spacing=4),
                    ))
                page.update()

            history_search.on_change = render_history_cards
            fav_only.on_change = render_history_cards
            if not rows:
                content.controls.append(ft.Text("No saved translations yet.", color=TEXT_MUTED, size=14))
            else:
                content.controls.append(
                    ft.Row([history_search, fav_only], wrap=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
                )
                content.controls.append(cards_host)
                render_history_cards()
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
        mobile = is_mobile()
        content.controls.clear()
        if not state.is_registered:
            content.controls.extend([
                ft.Text("Baybayin Character Guide", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Text("Sign in or create an account to explore the interactive Baybayin character guide.", color=TEXT_MUTED, size=14),
                ft.Row([
                    pill_button("Sign in / Create account", enter_auth),
                    pill_button("Back to Translator", show_translator, primary=False),
                ], wrap=True, spacing=8),
            ])
            if content_panel:
                content_panel.visible = True
            page.update()
            return

        vowel_cards = [
            ft.Container(
                padding=12,
                border_radius=14,
                bgcolor=GREEN_SURFACE,
                border=ft.Border.all(1, GREEN_BORDER),
                width=165 if mobile else 190,
                content=ft.Column([
                    ft.Row([
                        ft.Text(item["glyph"], size=26, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
                        ft.Text(item["label"], size=15, color=TEXT_DARK, weight=ft.FontWeight.BOLD, expand=True),
                        ft.IconButton(
                            icon=ft.Icons.VOLUME_UP,
                            icon_size=18,
                            icon_color=GREEN_PRIMARY,
                            tooltip="Listen",
                            on_click=lambda _, s=item["label"].split("/")[0].strip().lower(): page.run_task(play_pronunciation, s),
                        ),
                    ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Text(item["pronunciation"], size=12, color=TEXT_MID),
                ], spacing=4),
            )
            for item in BAYBAYIN_VOWEL_CHART
        ]

        guide_search = ft.TextField(label="Search characters or notes", width=280, prefix_icon=ft.Icons.SEARCH)
        guide_host = ft.Column(spacing=10)
        custom_rows = await state.guide()

        def render_guide_sections(_: Any = None) -> None:
            guide_host.controls.clear()
            query = (guide_search.value or "").strip().lower()
            filtered_consonants = [
                item for item in BAYBAYIN_CONSONANT_CHART
                if not query or query in item["label"].lower() or query in item["pronunciation"].lower()
            ]
            if mobile:
                consonant_view = ft.Column([
                    ft.Container(
                        padding=12,
                        border_radius=14,
                        bgcolor=GREEN_SURFACE,
                        border=ft.Border.all(1, GREEN_BORDER),
                        content=ft.Column([
                            ft.Row([
                                ft.Text(item["label"], size=15, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                ft.Text(item["pronunciation"], size=12, color=TEXT_MUTED, expand=True),
                                ft.IconButton(
                                    icon=ft.Icons.VOLUME_UP,
                                    icon_size=18,
                                    icon_color=GREEN_PRIMARY,
                                    tooltip="Listen",
                                    on_click=lambda _, s=item["label"].split("/")[0].strip().lower(): page.run_task(play_pronunciation, s),
                                ),
                            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            ft.Row([
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    border_radius=10,
                                    bgcolor=WHITE,
                                    border=ft.Border.all(1, GREEN_BORDER),
                                    content=ft.Column([
                                        ft.Text(lbl, size=10, color=TEXT_MUTED),
                                        ft.Text(val, size=20, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
                                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                                )
                                for lbl, val in (
                                    ("a", item["a"]),
                                    ("e / i", item["ei"]),
                                    ("o / u", item["ou"]),
                                    ("final", item["final"]),
                                )
                            ], wrap=True, spacing=8, run_spacing=8),
                        ], spacing=8),
                    )
                    for item in filtered_consonants
                ], spacing=8)
            else:
                consonant_view = ft.Row([
                    ft.DataTable(
                        heading_row_color=GREEN_LIGHT,
                        border_radius=12,
                        columns=[
                            ft.DataColumn(ft.Text("Consonant", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Inherent (a)", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Kudlit above (e/i)", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Kudlit below (o/u)", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Virama (final)", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Pronunciation", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ft.DataColumn(ft.Text("Listen", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                        ],
                        rows=[
                            ft.DataRow(cells=[
                                ft.DataCell(ft.Text(item["label"], color=TEXT_DARK, weight=ft.FontWeight.W_600)),
                                ft.DataCell(ft.Text(item["a"], size=20, color=GREEN_PRIMARY)),
                                ft.DataCell(ft.Text(item["ei"], size=20, color=GREEN_PRIMARY)),
                                ft.DataCell(ft.Text(item["ou"], size=20, color=GREEN_PRIMARY)),
                                ft.DataCell(ft.Text(item["final"], size=20, color=GREEN_PRIMARY)),
                                ft.DataCell(ft.Text(item["pronunciation"], size=12, color=TEXT_MID)),
                                ft.DataCell(ft.IconButton(
                                    icon=ft.Icons.VOLUME_UP,
                                    icon_size=18,
                                    icon_color=GREEN_PRIMARY,
                                    tooltip="Listen",
                                    on_click=lambda _, s=item["label"].split("/")[0].strip().lower(): page.run_task(play_pronunciation, s),
                                )),
                            ])
                            for item in filtered_consonants
                        ],
                    ),
                ], scroll=ft.ScrollMode.AUTO)

            filtered_custom = [
                row for row in custom_rows
                if not query or query in str(row["latin"]).lower() or query in str(row["description"]).lower()
            ]
            guide_host.controls.extend([
                ft.Text("Consonants & kudlit variations", size=15, weight=ft.FontWeight.W_600, color=TEXT_MID),
                consonant_view if filtered_consonants else ft.Text("No matching characters.", color=TEXT_MUTED),
                ft.Divider(height=12, color=GREEN_BORDER),
                ft.Text("Custom character notes", size=18, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Row([
                    ft.DataTable(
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
                            ]) for row in filtered_custom
                        ],
                    )
                ], scroll=ft.ScrollMode.AUTO) if filtered_custom else ft.Text("No matching custom notes.", color=TEXT_MUTED),
            ])
            page.update()

        guide_search.on_change = render_guide_sections
        content.controls.extend([
            ft.Row([
                ft.Text("Baybayin chart", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.OutlinedButton("How Baybayin works", icon=ft.Icons.INFO_OUTLINE, on_click=show_baybayin_info),
            ], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(
                "Every consonant carries an inherent 'a'. Add a kudlit above for e/i, below for o/u, or a virama (+) for a final consonant.",
                size=12,
                color=TEXT_MUTED,
            ),
            guide_search,
            ft.Text("Vowels", size=15, weight=ft.FontWeight.W_600, color=TEXT_MID),
            ft.Row(vowel_cards, wrap=True, spacing=10, run_spacing=10),
            guide_host,
        ])
        render_guide_sections()
        if content_panel:
            content_panel.visible = True
        page.update()

    quiz_score = 0
    quiz_total = 0

    async def show_quiz(_: Any = None) -> None:
        """Render an interactive Baybayin practice quiz with score tracking."""
        nonlocal workspace_tab, quiz_score, quiz_total
        workspace_tab = "quiz"
        status.value = ""
        render()
        content.controls.clear()
        if not state.is_registered:
            content.controls.extend([
                ft.Text("Baybayin Practice Quiz", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Text("Sign in or create an account to take the practice quiz and track your scores.", color=TEXT_MUTED, size=14),
                ft.Row([
                    pill_button("Sign in / Create account", enter_auth),
                    pill_button("Back to Translator", show_translator, primary=False),
                ], wrap=True, spacing=8),
            ])
            if content_panel:
                content_panel.visible = True
            page.update()
            return

        import random

        custom_questions = await state.list_quiz_questions()
        if custom_questions and random.random() < 0.5:
            cq = random.choice(custom_questions)
            opts = [cq["answer"], cq["wrong1"], cq["wrong2"], cq["wrong3"]]
            random.shuffle(opts)
            question = {
                "prompt": cq["prompt"],
                "options": opts,
                "answer": cq["answer"],
                "explanation": cq["explanation"] or f"Correct answer: {cq['answer']}.",
            }
        else:
            question = generate_quiz_question()
        feedback = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        score_text = ft.Text(f"Session score: {quiz_score} / {quiz_total}", size=13, color=TEXT_MID, weight=ft.FontWeight.W_600)
        answered = False
        option_buttons: list[ft.Button] = []

        async def answer_question(chosen: str) -> None:
            nonlocal quiz_score, quiz_total, answered
            if answered:
                return
            answered = True
            quiz_total += 1
            if chosen == question["answer"]:
                quiz_score += 1
                feedback.value = f"Correct! {question['explanation']}"
                feedback.color = GREEN_PRIMARY
            else:
                feedback.value = f"Not quite — answer: {question['answer']}. {question['explanation']}"
                feedback.color = MAROON
            score_text.value = f"Session score: {quiz_score} / {quiz_total}"
            for btn in option_buttons:
                btn.disabled = True
            page.update()

        async def save_quiz(_: Any) -> None:
            nonlocal quiz_score, quiz_total
            if not state.is_registered:
                notice("Sign in to save your quiz progress.", True)
                page.update()
                return
            if quiz_total == 0:
                notice("Answer at least one question first.", True)
                page.update()
                return
            try:
                await state.record_quiz_score(quiz_score, quiz_total)
                notice(f"Saved quiz score ({quiz_score}/{quiz_total}).")
                quiz_score = 0
                quiz_total = 0
                await show_quiz(None)
            except Exception:
                notice("Could not save quiz score.", True)
                page.update()

        for opt in question["options"]:
            btn = ft.Button(
                str(opt),
                bgcolor=GREEN_LIGHT,
                color=TEXT_DARK,
                on_click=lambda _, choice=str(opt): page.run_task(answer_question, choice),
            )
            option_buttons.append(btn)

        content.controls.extend([
            ft.Row([
                ft.Text("Baybayin practice quiz", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                score_text,
            ], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(
                "Questions are generated each round. Admin-added questions are shared in the practice pool.",
                size=12,
                color=TEXT_MUTED,
            ),
            ft.Container(
                padding=16,
                border_radius=16,
                bgcolor=GREEN_SURFACE,
                border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Column([
                    ft.Text(str(question["prompt"]), size=16, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                    ft.Row(option_buttons, wrap=True, spacing=10, run_spacing=10),
                    feedback,
                    ft.Row([
                        pill_button("Next question", show_quiz),
                        pill_button("Save score", save_quiz, primary=False),
                    ], wrap=True, spacing=10),
                ], spacing=12),
            ),
        ])

        if state.is_registered:
            try:
                past = await state.quiz_scores()
                if past:
                    content.controls.append(ft.Text("Recent saved scores", size=15, weight=ft.FontWeight.W_600, color=TEXT_MID))
                    content.controls.append(
                        ft.Row([
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                border_radius=12,
                                bgcolor=GOLD_LIGHT,
                                content=ft.Text(f"{row['score']}/{row['total']}", size=12, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                            )
                            for row in past[:6]
                        ], wrap=True, spacing=8)
                    )
            except Exception:
                pass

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
                note = ft.TextField(
                    label="Private review note",
                    width=220,
                    value=row.get("notes", ""),
                    read_only=state.role not in {"editor", "admin"},
                )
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

                review_buttons = []
                if state.role in {"editor", "admin"}:
                    review_buttons.extend([
                        ft.TextButton("Approve", on_click=lambda _, rid=row["id"], field=note: page.run_task(decide, "approved", rid, field), disabled=not pending),
                        ft.TextButton("Reject", on_click=lambda _, rid=row["id"], field=note: page.run_task(decide, "rejected", rid, field), disabled=not pending),
                    ])
                review_buttons.append(
                    ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(remove_review, rid))
                )
                actions = ft.Row(review_buttons, wrap=True)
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

        if state.role in {"editor", "admin"}:
            wotd_word = ft.TextField(label="Filipino word", width=160)
            wotd_meaning = ft.TextField(label="Meaning", width=240)

            async def create_wotd(_: Any) -> None:
                try:
                    await state.add_word_of_day(wotd_word.value or "", wotd_meaning.value or "")
                    notice("Word of the day added.")
                    await show_reviews(None)
                except Exception as exc:
                    notice(str(exc) if isinstance(exc, ValueError) else "Could not add word of the day.", True)
                    page.update()

            async def remove_wotd(item_id: int) -> None:
                try:
                    await state.delete_word_of_day(item_id)
                    notice("Word of the day deleted.")
                    await show_reviews(None)
                except Exception:
                    notice("Could not delete word of the day.", True)
                    page.update()

            q_prompt = ft.TextField(label="Quiz prompt", width=260)
            q_answer = ft.TextField(label="Correct answer", width=140)
            q_w1 = ft.TextField(label="Wrong option 1", width=140)
            q_w2 = ft.TextField(label="Wrong option 2", width=140)
            q_w3 = ft.TextField(label="Wrong option 3", width=140)
            q_exp = ft.TextField(label="Explanation (optional)", width=260)

            async def create_quiz_q(_: Any) -> None:
                try:
                    await state.add_quiz_question(
                        q_prompt.value or "", q_answer.value or "",
                        q_w1.value or "", q_w2.value or "", q_w3.value or "", q_exp.value or "",
                    )
                    notice("Quiz question added.")
                    await show_reviews(None)
                except Exception as exc:
                    notice(str(exc) if isinstance(exc, ValueError) else "Could not add quiz question.", True)
                    page.update()

            async def remove_quiz_q(item_id: int) -> None:
                try:
                    await state.delete_quiz_question(item_id)
                    notice("Quiz question deleted.")
                    await show_reviews(None)
                except Exception:
                    notice("Could not delete quiz question.", True)
                    page.update()

            wotd_rows = await state.list_word_of_day()
            quiz_rows = await state.list_quiz_questions()
            content.controls.extend([
                ft.Divider(height=16, color=GREEN_BORDER),
                ft.Text("Editor content management", size=18, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Text("Custom Word of the Day", size=14, weight=ft.FontWeight.W_600, color=TEXT_MID),
                ft.Row([wotd_word, wotd_meaning, pill_button("Add word", create_wotd)], wrap=True, spacing=8, run_spacing=8),
                *[
                    ft.Row([
                        ft.Text(f"{r['word']} ({to_baybayin(r['word'])}) — {r['meaning']}", color=TEXT_DARK, expand=True),
                        ft.TextButton("Delete", on_click=lambda _, rid=r["id"]: page.run_task(remove_wotd, rid)),
                    ])
                    for r in wotd_rows
                ],
                ft.Text("Custom Quiz Questions", size=14, weight=ft.FontWeight.W_600, color=TEXT_MID),
                ft.Row([q_prompt, q_answer, q_w1, q_w2, q_w3, q_exp, pill_button("Add question", create_quiz_q)], wrap=True, spacing=8, run_spacing=8),
                *[
                    ft.Row([
                        ft.Text(f"{r['prompt']} → {r['answer']}", color=TEXT_DARK, expand=True),
                        ft.TextButton("Delete", on_click=lambda _, rid=r["id"]: page.run_task(remove_quiz_q, rid)),
                    ])
                    for r in quiz_rows
                ],
            ])

        if content_panel:
            content_panel.visible = True
        page.update()

    async def show_audit(_: Any = None) -> None:
        """Render the tamper-evident audit trail for auditors and administrators."""
        nonlocal workspace_tab
        if state.role not in {"auditor", "admin"}:
            notice("Audit access required.", True)
            page.update()
            return
        workspace_tab = "audit"
        status.value = ""
        render()
        mobile = is_mobile()
        content.controls.clear()

        async def run_verify(_: Any) -> None:
            try:
                ok, bad_id = await state.verify_audit()
                if ok:
                    notice("Audit chain intact.")
                else:
                    notice(f"Audit chain invalid at entry {bad_id}.", True)
            except Exception:
                notice("Audit verification failed.", True)
            page.update()

        content.controls.append(
            ft.Row([
                ft.Text("Audit trail", size=20, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                pill_button("Verify audit chain", run_verify),
            ], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        )
        try:
            rows = await state.audit_rows()
            if not rows:
                content.controls.append(ft.Text("No audit events recorded yet.", color=TEXT_MUTED))
            elif mobile:
                for row in rows[:50]:
                    content.controls.append(
                        ft.Container(
                            padding=12,
                            border_radius=12,
                            bgcolor=GREEN_SURFACE,
                            border=ft.Border.all(1, GREEN_BORDER),
                            content=ft.Column([
                                ft.Row([
                                    ft.Text(str(row.get("action", "")), weight=ft.FontWeight.BOLD, color=TEXT_DARK, expand=True),
                                    ft.Text(str(row.get("outcome", "")), size=12, color=GREEN_PRIMARY if row.get("outcome") == "OK" else MAROON),
                                ]),
                                ft.Text(f"Target: {row.get('target', '')} | User ID: {row.get('actor_id', '')}", size=12, color=TEXT_MID),
                                ft.Text(str(row.get("stamp", "")), size=11, color=TEXT_MUTED),
                            ], spacing=4),
                        )
                    )
            else:
                content.controls.append(
                    ft.Row([
                        ft.DataTable(
                            heading_row_color=GREEN_LIGHT,
                            border_radius=12,
                            columns=[
                                ft.DataColumn(ft.Text("ID", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                                ft.DataColumn(ft.Text("Actor", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                                ft.DataColumn(ft.Text("Action", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                                ft.DataColumn(ft.Text("Target", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                                ft.DataColumn(ft.Text("Outcome", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                                ft.DataColumn(ft.Text("Time", color=TEXT_DARK, weight=ft.FontWeight.BOLD)),
                            ],
                            rows=[
                                ft.DataRow(cells=[
                                    ft.DataCell(ft.Text(str(row.get("id", "")), color=TEXT_MID)),
                                    ft.DataCell(ft.Text(str(row.get("actor_id", "")), color=TEXT_MID)),
                                    ft.DataCell(ft.Text(str(row.get("action", "")), color=TEXT_DARK)),
                                    ft.DataCell(ft.Text(str(row.get("target", "")), color=TEXT_MID)),
                                    ft.DataCell(ft.Text(str(row.get("outcome", "")), color=GREEN_PRIMARY if row.get("outcome") == "OK" else MAROON)),
                                    ft.DataCell(ft.Text(str(row.get("stamp", "")), size=11, color=TEXT_MUTED)),
                                ])
                                for row in rows[:50]
                            ],
                        )
                    ], scroll=ft.ScrollMode.AUTO)
                )
        except Exception:
            content.controls.append(ft.Text("Audit trail is unavailable for this account.", color=MAROON))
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
    confirm_password = ft.TextField(
        label="Re-enter password", password=True, can_reveal_password=True,
        border=input_border(GREEN_BORDER, GREEN_PRIMARY),
        fill_color=WHITE, filled=True,
        label_style=ft.TextStyle(color=TEXT_MUTED),
        color=TEXT_DARK,
    )
    BLOCKED_PASSWORDS = services.BLOCKED_PASSWORDS

    strength_label = ft.Text("Enter a password", size=12, weight=ft.FontWeight.W_600, color=TEXT_MUTED)
    strength_bar = ft.ProgressBar(value=0, color=GREEN_PRIMARY, bgcolor=GREEN_BORDER, height=6, border_radius=4)

    def make_check_row(label: str) -> tuple[ft.Row, ft.Icon, ft.Text]:
        icon = ft.Icon(ft.Icons.RADIO_BUTTON_UNCHECKED, size=16, color=TEXT_MUTED)
        text = ft.Text(label, size=12, color=TEXT_MUTED)
        return ft.Row([icon, text], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER), icon, text

    chk_len_row, chk_len_icon, chk_len_text = make_check_row("At least 12 characters (max 72 UTF-8 bytes)")
    chk_case_row, chk_case_icon, chk_case_text = make_check_row("Lower and uppercase letters")
    chk_num_row, chk_num_icon, chk_num_text = make_check_row("At least 1 number")
    chk_sym_row, chk_sym_icon, chk_sym_text = make_check_row("At least 1 symbol")
    chk_common_row, chk_common_icon, chk_common_text = make_check_row("Not a common blocked password")

    def update_password_strength(event: Any = None) -> None:
        if view != "signup":
            return
        # Use the event's value directly; some Flet clients dispatch on_change
        # before the TextField model has synchronized its .value property.
        event_control = getattr(event, "control", None)
        val = getattr(event_control, "value", None)
        if val is None:
            val = password.value or ""
        has_len = len(val) >= 12 and len(val.encode("utf-8")) <= 72
        has_case = any(c.islower() for c in val) and any(c.isupper() for c in val)
        has_num = any(c.isdigit() for c in val)
        has_sym = any(not c.isalnum() for c in val)
        not_common = bool(val) and val.casefold() not in BLOCKED_PASSWORDS

        for ok, icon, text in (
            (has_len, chk_len_icon, chk_len_text),
            (has_case, chk_case_icon, chk_case_text),
            (has_num, chk_num_icon, chk_num_text),
            (has_sym, chk_sym_icon, chk_sym_text),
            (not_common, chk_common_icon, chk_common_text),
        ):
            icon.icon = ft.Icons.CHECK_CIRCLE if ok else ft.Icons.RADIO_BUTTON_UNCHECKED
            icon.color = GREEN_PRIMARY if ok else TEXT_MUTED
            text.color = TEXT_DARK if ok else TEXT_MUTED

        if not val:
            strength_bar.value = 0
            strength_bar.color = GREEN_BORDER
            strength_label.value = "Enter a password"
            strength_label.color = TEXT_MUTED
        else:
            score = sum((has_len, has_case, has_num, has_sym, not_common))
            if not has_len or not not_common or score <= 2:
                strength_bar.value = 0.25
                strength_bar.color = MAROON
                strength_label.value = "Weak"
                strength_label.color = MAROON
            elif score == 3:
                strength_bar.value = 0.5
                strength_bar.color = GOLD_HOVER
                strength_label.value = "Fair"
                strength_label.color = GOLD_HOVER
            elif score == 4:
                strength_bar.value = 0.75
                strength_bar.color = GREEN_MID
                strength_label.value = "Good"
                strength_label.color = GREEN_MID
            else:
                strength_bar.value = 1.0
                strength_bar.color = GREEN_PRIMARY
                strength_label.value = "Very Strong"
                strength_label.color = GREEN_PRIMARY
        page.update()

    password.on_change = update_password_strength
    password.on_blur = update_password_strength

    signup_requirements = ft.Column([
        ft.Row([
            ft.Text("Password strength", size=12, color=TEXT_MUTED),
            strength_label,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        strength_bar,
        ft.Column([chk_len_row, chk_case_row, chk_num_row, chk_sym_row, chk_common_row], spacing=4),
    ], spacing=6)

    async def login(_: Any) -> None:
        nonlocal view, workspace_tab, quiz_score, quiz_total
        update_password_strength()
        try:
            await state.sign_in(email.value or "", password.value or "")
            status.value = ""
            password.value = ""
            confirm_password.value = ""
            quiz_score = 0
            quiz_total = 0
            workspace_tab = "translator"
            view = "workspace"
            render()
            notice(f"Welcome back, {state.username}.")
        except ValueError:
            notice("Sign-in failed. Check your username and password.", True)
            page.update()
        except Exception:
            logging.exception("Sign-in processing failed")
            notice("Sign-in could not complete. Check the Flet terminal for setup details.", True)
            page.update()

    async def signup(_: Any) -> None:
        nonlocal view
        update_password_strength()
        if (password.value or "") != (confirm_password.value or ""):
            notice("The passwords do not match. Please re-enter them.", True)
            page.update()
            return
        try:
            await state.sign_up(email.value or "", password.value or "")
            password.value = ""
            confirm_password.value = ""
            view = "login"
            render()
            notice("Account created. You can now sign in.")
        except ValueError as exc:
            notice(str(exc), True)
        except Exception:
            logging.exception("Account registration failed")
            notice(
                "Account creation could not save to the local database or security audit. "
                "Check the terminal running Flet for setup details.",
                True,
            )
        page.update()

    async def logout(_: Any) -> None:
        nonlocal view, workspace_tab, quiz_score, quiz_total, image_bytes
        await state.sign_out()
        email.value = ""
        password.value = ""
        confirm_password.value = ""
        input_text.value = ""
        output_text.value = ""
        direction.value = "fil_to_bay"
        mode.value = "virama"
        quiz_score = 0
        quiz_total = 0
        image_bytes = None
        image_preview.src = b""
        image_preview.visible = False
        image_name.value = "Step 1: choose an image or take a photo."
        camera_host.visible = False
        stop_desktop_camera()
        if hasattr(page, "_preview_area"):
            page._preview_area.visible = False
        refresh_breakdown("")
        status.value = ""
        workspace_tab = "translator"
        view = "landing"
        render()
        notice("Signed out.")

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
        mobile = is_mobile()
        admin_password = ft.TextField(
            label="Re-enter admin password",
            password=True,
            can_reveal_password=True,
            width=None if mobile else 260,
        )
        new_username = ft.TextField(label="New username", width=None if mobile else 180)
        new_user_password = ft.TextField(
            label="Temporary password",
            password=True,
            can_reveal_password=True,
            width=None if mobile else 220,
        )
        new_user_role = ft.Dropdown(
            label="New account role", value="user", width=None if mobile else 180,
            options=[ft.dropdown.Option(r) for r in ("user", "contributor", "editor", "auditor", "admin")],
        )

        async def add_account(_: Any) -> None:
            if not (admin_password.value or ""):
                notice("Enter your current admin password in 'Re-enter admin password' first.", True)
                page.update()
                return
            try:
                await state.create_user(
                    admin_password.value or "", new_username.value or "",
                    new_user_password.value or "", new_user_role.value or "user",
                )
                admin_password.value = ""
                new_user_password.value = ""
                notice("Account created.")
                await admin_panel(None)
            except (ValueError, PermissionDenied) as exc:
                notice(str(exc), True)
                page.update()
            except Exception:
                notice("Account could not be created. Check the values and current admin password.", True)
                page.update()

        async def change_account_role(user_id: int, role: str) -> None:
            if not (admin_password.value or ""):
                notice("Enter your current admin password in 'Re-enter admin password' first.", True)
                page.update()
                return
            try:
                await state.set_role(user_id, role, admin_password.value or "")
                admin_password.value = ""
                notice("Role updated.")
                await admin_panel(None)
            except (ValueError, PermissionDenied) as exc:
                notice(str(exc), True)
                page.update()
            except Exception:
                notice("Role change was denied. Check the current admin password and target account.", True)
                page.update()

        async def toggle_account(user_id: int, active: bool) -> None:
            if not (admin_password.value or ""):
                notice("Enter your current admin password in 'Re-enter admin password' first.", True)
                page.update()
                return
            try:
                if active:
                    await state.deactivate_user(admin_password.value or "", user_id)
                else:
                    await state.reactivate_user(admin_password.value or "", user_id)
                admin_password.value = ""
                notice("Account status updated.")
                await admin_panel(None)
            except (ValueError, PermissionDenied) as exc:
                notice(str(exc), True)
                page.update()
            except Exception:
                notice("Account status change was denied. Check the current admin password.", True)
                page.update()

        async def reset_account_password(user_id: int, new_password: str) -> None:
            if not (admin_password.value or ""):
                notice("Enter your current admin password in 'Re-enter admin password' first.", True)
                page.update()
                return
            try:
                await state.reset_password(admin_password.value or "", user_id, new_password)
                admin_password.value = ""
                notice("Password reset.")
                await admin_panel(None)
            except (ValueError, PermissionDenied) as exc:
                notice(str(exc), True)
                page.update()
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
        guide_cards = []
        for row in guides:
            latin_edit = ft.TextField(label="Latin" if mobile else None, value=str(row["latin"]), width=None if mobile else 120)
            bay_edit = ft.TextField(label="Baybayin" if mobile else None, value=str(row["baybayin"]), width=None if mobile else 120)
            description_edit = ft.TextField(label="Description" if mobile else None, value=str(row["description"]), width=None if mobile else 200)
            guide_actions = ft.Row([
                ft.TextButton("Save", on_click=lambda _, rid=row["id"], a=latin_edit, b=bay_edit, d=description_edit: page.run_task(save_guide, rid, a, b, d)),
                ft.TextButton("Delete", on_click=lambda _, rid=row["id"]: page.run_task(delete_guide, rid)),
            ], spacing=6)
            if mobile:
                guide_cards.append(ft.Container(
                    padding=12,
                    border_radius=14,
                    bgcolor=GREEN_SURFACE,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Text(f"Guide entry #{row['id']}", size=12, color=TEXT_MUTED),
                        latin_edit,
                        bay_edit,
                        description_edit,
                        ft.Row([
                            ft.Button("Save changes", icon=ft.Icons.SAVE_OUTLINED,
                                      on_click=lambda _, rid=row["id"], a=latin_edit, b=bay_edit, d=description_edit: page.run_task(save_guide, rid, a, b, d),
                                      bgcolor=GREEN_PRIMARY, color=WHITE),
                            ft.OutlinedButton("Delete", icon=ft.Icons.DELETE_OUTLINE,
                                              on_click=lambda _, rid=row["id"]: page.run_task(delete_guide, rid)),
                        ], wrap=True, spacing=8, run_spacing=8),
                    ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                ))
            else:
                guide_rows.append(ft.DataRow(cells=[
                    ft.DataCell(latin_edit),
                    ft.DataCell(bay_edit),
                    ft.DataCell(description_edit),
                    ft.DataCell(guide_actions),
                ]))

        profile_rows = []
        profile_cards = []
        for row in profiles:
            role = row["role"] or "user"
            reset_field = ft.TextField(label="New password", password=True, can_reveal_password=True, width=None if mobile else 150)
            role_dropdown = ft.Dropdown(
                label="Role" if mobile else None,
                value=role,
                options=[ft.dropdown.Option(r) for r in ("user", "contributor", "editor", "auditor", "admin")],
                on_select=lambda e, uid=row["id"]: page.run_task(change_account_role, uid, e.control.value),
                width=None if mobile else 150,
            )
            toggle_btn = ft.TextButton(
                "Deactivate" if row["active"] else "Reactivate",
                on_click=lambda _, uid=row["id"], active=row["active"]: page.run_task(toggle_account, uid, active),
            )
            reset_btn = ft.TextButton(
                "Reset password",
                on_click=lambda _, uid=row["id"], field=reset_field: page.run_task(reset_account_password, uid, field.value or ""),
            )
            if mobile:
                status_text = "Active" if row["active"] else "Inactive"
                profile_cards.append(ft.Container(
                    padding=14,
                    border_radius=14,
                    bgcolor=GREEN_SURFACE,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Row([
                            ft.Text(str(row.get("username", "")), weight=ft.FontWeight.BOLD, color=TEXT_DARK, expand=True),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                border_radius=10,
                                bgcolor=GREEN_LIGHT if row["active"] else MAROON_LIGHT,
                                content=ft.Text(
                                    status_text,
                                    size=11,
                                    color=GREEN_PRIMARY if row["active"] else MAROON,
                                    weight=ft.FontWeight.W_600,
                                ),
                            ),
                        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        role_dropdown,
                        ft.Row([
                            ft.OutlinedButton(
                                "Deactivate" if row["active"] else "Reactivate",
                                icon=ft.Icons.BLOCK if row["active"] else ft.Icons.CHECK_CIRCLE_OUTLINE,
                                on_click=lambda _, uid=row["id"], active=row["active"]: page.run_task(toggle_account, uid, active),
                            ),
                        ], wrap=True),
                        ft.Divider(height=1, color=GREEN_BORDER),
                        reset_field,
                        ft.Button(
                            "Reset password",
                            icon=ft.Icons.LOCK_RESET,
                            on_click=lambda _, uid=row["id"], field=reset_field: page.run_task(reset_account_password, uid, field.value or ""),
                            bgcolor=GREEN_PRIMARY,
                            color=WHITE,
                        ),
                    ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                ))
            else:
                profile_rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(row.get("username", "")), color=TEXT_DARK)),
                    ft.DataCell(ft.Text(str(role), color=TEXT_MID)),
                    ft.DataCell(ft.Text("Active" if row["active"] else "Inactive", color=TEXT_MID)),
                    ft.DataCell(role_dropdown),
                    ft.DataCell(ft.Row(
                        [toggle_btn, reset_field, reset_btn],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )),
                ]))

        latin = ft.TextField(label="Latin", border=input_border(GREEN_BORDER), color=TEXT_DARK, width=140 if mobile else None)
        bay = ft.TextField(label="Baybayin", border=input_border(GREEN_BORDER), color=TEXT_DARK, width=140 if mobile else None)
        description = ft.TextField(label="Description", border=input_border(GREEN_BORDER), color=TEXT_DARK, width=220 if mobile else None)

        async def add(_: Any) -> None:
            try:
                await state.add_guide(latin.value or "", bay.value or "", description.value or "")
                notice("Guide entry added.")
                await admin_panel(None)
            except (ValueError, PermissionDenied) as exc:
                notice(str(exc), True)
                page.update()
            except Exception:
                notice("Guide entry could not be added. Check the field values.", True)
                page.update()

        guides_section = (
            ft.Column(guide_cards, spacing=10)
            if mobile
            else ft.Row([
                ft.DataTable(
                    heading_row_color=GREEN_LIGHT,
                    border_radius=12,
                    data_row_min_height=60,
                    data_row_max_height=76,
                    columns=[ft.DataColumn(ft.Text("Latin")), ft.DataColumn(ft.Text("Baybayin")),
                             ft.DataColumn(ft.Text("Description")), ft.DataColumn(ft.Text("Actions"))],
                    rows=guide_rows,
                ),
            ], scroll=ft.ScrollMode.AUTO)
        )
        profiles_section = (
            ft.Column(profile_cards, spacing=10)
            if mobile
            else ft.Row([
                ft.DataTable(
                    heading_row_color=GREEN_LIGHT,
                    border_radius=12,
                    data_row_min_height=60,
                    data_row_max_height=76,
                    columns=[ft.DataColumn(ft.Text("Username")), ft.DataColumn(ft.Text("Role")),
                             ft.DataColumn(ft.Text("Status")), ft.DataColumn(ft.Text("Set role")),
                             ft.DataColumn(ft.Text("Account actions"))],
                    rows=profile_rows,
                ),
            ], scroll=ft.ScrollMode.AUTO)
        )

        stats = await state.analytics()
        try:
            audit_items = await state.audit()
        except Exception:
            audit_items = []
        role_counts = {"admin": 0, "editor": 0, "auditor": 0, "contributor": 0, "user": 0}
        inactive_count = 0
        for p in profiles:
            if not p.get("active", 1):
                inactive_count += 1
                continue
            r = p.get("role") or "user"
            if r in role_counts:
                role_counts[r] += 1

        stat_cards = ft.ResponsiveRow([
            ft.Container(
                col={"xs": 6, "sm": 4, "md": 2},
                padding=12,
                border_radius=14,
                bgcolor=GREEN_SURFACE,
                border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Column([
                    ft.Text(label, size=11, color=TEXT_MUTED, weight=ft.FontWeight.W_600),
                    ft.Text(str(value), size=20, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
                ], spacing=2),
            )
            for label, value in (
                ("Active users", f"{stats['active_users']}/{stats['users']}"),
                ("Translations", stats["translations"]),
                ("Favorites", stats["favorites"]),
                ("Pending reviews", stats["pending_reviews"]),
                ("Quiz attempts", stats["quiz_attempts"]),
                ("Guide entries", stats["glossaries"]),
            )
        ], spacing=10, run_spacing=10)

        role_pills = ft.Row([
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=10,
                bgcolor=GREEN_SURFACE,
                border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Text(f"{r.capitalize()}: {cnt}", size=12, weight=ft.FontWeight.W_600, color=TEXT_DARK),
            )
            for r, cnt in role_counts.items()
        ] + [
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=10,
                bgcolor=MAROON_LIGHT if inactive_count else GREEN_LIGHT,
                content=ft.Text(f"Inactive: {inactive_count}", size=12, weight=ft.FontWeight.W_600, color=MAROON if inactive_count else GREEN_PRIMARY),
            )
        ], wrap=True, spacing=8, run_spacing=8)

        recent_rows = [
            ft.Container(
                padding=10,
                border_radius=10,
                bgcolor=GREEN_SURFACE,
                border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Row([
                    ft.Text(f"#{a['id']} · {a['action']}", size=12, weight=ft.FontWeight.W_600, color=TEXT_DARK, expand=True),
                    ft.Text(str(a.get("result", "")), size=11, color=GREEN_PRIMARY if a.get("result") == "OK" else MAROON, weight=ft.FontWeight.BOLD),
                    ft.Text(str(a.get("created_at", ""))[:19], size=11, color=TEXT_MUTED),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            )
            for a in audit_items[:5]
        ] or [ft.Text("No recent audit events recorded yet.", size=12, color=TEXT_MUTED)]

        content.controls.clear()
        content.controls.append(ft.Text("Admin Dashboard", size=22 if mobile else 20, weight=ft.FontWeight.BOLD, color=TEXT_DARK))
        if mobile:
            def mobile_admin_section(title: str, description: str, child: ft.Control) -> ft.Container:
                return ft.Container(
                    padding=14,
                    border_radius=16,
                    bgcolor=WHITE,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Text(title, size=16, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                        ft.Text(description, size=12, color=TEXT_MUTED),
                        child,
                    ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                )

            guide_form = ft.Column([
                latin,
                bay,
                description,
                ft.Button("Add guide entry", icon=ft.Icons.ADD,
                          on_click=add, bgcolor=GREEN_PRIMARY, color=WHITE),
            ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            create_user_form = ft.Column([
                new_username,
                new_user_password,
                new_user_role,
                ft.Button("Create user", icon=ft.Icons.PERSON_ADD_ALT_1,
                          on_click=add_account, bgcolor=GREEN_PRIMARY, color=WHITE),
            ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            user_management = ft.Column([
                ft.Text("Re-enter your current admin password before changing accounts.", size=12, color=TEXT_MUTED),
                admin_password,
                create_user_form,
                ft.Divider(height=1, color=GREEN_BORDER),
                ft.Text("Accounts", size=14, weight=ft.FontWeight.W_600, color=TEXT_DARK),
                profiles_section,
            ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            content.controls.extend([
                mobile_admin_section("Overview", "System summary, role distribution, and recent activity.", ft.Column([
                    stat_cards,
                    role_pills,
                    ft.Row([
                        pill_button("Reviews", show_reviews, primary=False, icon=ft.Icons.RATE_REVIEW),
                        pill_button("Audit trail", show_audit, primary=False, icon=ft.Icons.FACT_CHECK),
                    ], wrap=True, spacing=8, run_spacing=8),
                    ft.Divider(height=1, color=GREEN_BORDER),
                    ft.Text("Recent activity", size=13, weight=ft.FontWeight.W_600, color=TEXT_DARK),
                    ft.Column(recent_rows, spacing=6),
                ], spacing=10)),
                mobile_admin_section("Character guide", "Add, edit, or remove Baybayin guide entries.", ft.Column([
                    guide_form,
                    ft.Divider(height=1, color=GREEN_BORDER),
                    ft.Text("Guide entries", size=14, weight=ft.FontWeight.W_600, color=TEXT_DARK),
                    guides_section,
                ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
                mobile_admin_section("User management", "Create accounts and manage roles, status, and passwords.", user_management),
            ])
        else:
            content.controls.extend([
                ft.Text("Overview & analytics", color=TEXT_MID, weight=ft.FontWeight.W_600),
                stat_cards,
                role_pills,
                ft.Container(
                    padding=14,
                    border_radius=14,
                    bgcolor=GREEN_SURFACE,
                    border=ft.Border.all(1, GREEN_BORDER),
                    content=ft.Column([
                        ft.Text("Recent activity", size=13, weight=ft.FontWeight.W_600, color=TEXT_DARK),
                        ft.Column(recent_rows, spacing=6),
                    ], spacing=8),
                ),
                ft.Text("Character guide CRUD", color=TEXT_MID, weight=ft.FontWeight.W_600),
                ft.Row(
                    [latin, bay, description, ft.Button("Add", on_click=add, bgcolor=GREEN_PRIMARY, color=WHITE)],
                    wrap=True,
                    spacing=10,
                    run_spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                guides_section,
                ft.Text("User role management", color=TEXT_MID, weight=ft.FontWeight.W_600),
                ft.Text(
                    "Enter your current admin password first before creating users, changing roles, deactivating, or resetting passwords (12+ chars).",
                    size=12,
                    color=TEXT_MUTED,
                ),
                ft.Row([admin_password], wrap=True),
                ft.Text("Create a user account", color=TEXT_MID),
                ft.Row(
                    [new_username, new_user_password, new_user_role,
                     ft.Button("Create user", on_click=add_account, bgcolor=GREEN_PRIMARY, color=WHITE)],
                    wrap=True,
                    spacing=10,
                    run_spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                profiles_section,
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
        password.value = ""
        confirm_password.value = ""
        view = "login"
        render()

    async def enter_signup(_: Any) -> None:
        nonlocal view
        password.value = ""
        confirm_password.value = ""
        view = "signup"
        update_password_strength()
        render()

    async def back_to_landing(_: Any) -> None:
        nonlocal view
        view = "landing"
        render()

    async def enter_about(_: Any) -> None:
        nonlocal view
        view = "about"
        render()

    # ─── Shared UI helpers ────────────────────────────────────────────────────
    def logo_row(size: int = 48, text_size: int = 16) -> ft.Container:
        """Clickable logo and wordmark that return to the landing page."""
        return ft.Container(
            on_click=back_to_landing,
            tooltip="Go to homepage",
            content=ft.Row([
                ft.Image(src="logo.jpg", width=size, height=size, border_radius=12),
                ft.Text("ISALIN", size=text_size, weight=ft.FontWeight.BOLD, color=GREEN_PRIMARY),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def pill_button(
        label: str,
        on_click,
        *,
        primary: bool = True,
        icon: str | None = None,
        width: float | None = None,
        height: float | None = None,
    ) -> ft.Button:
        """Rounded pill button in the brand palette."""
        return ft.Button(
            label,
            on_click=on_click,
            icon=icon,
            bgcolor=GOLD if primary else WHITE,
            color=GREEN_DARK if primary else TEXT_DARK,
            width=width,
            height=height,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=24)),
        )

    # ─── RENDER (Mobile-First) ────────────────────────────────────────────────
    def render() -> None:
        nonlocal content_panel, last_is_mobile, extract_button, capture_button
        mobile = is_mobile()
        last_is_mobile = mobile
        if mobile:
            scan_preview_width = max(220, min(320, (page.width or 400) - 80))
            image_preview.width = scan_preview_width
            camera_host.width = scan_preview_width
            desktop_preview.width = scan_preview_width - 20
            camera_hint.width = scan_preview_width - 20
            image_name.width = max(220, (page.width or 400) - 60)
            image_name.text_align = ft.TextAlign.CENTER
            if camera is not None:
                camera.width = scan_preview_width - 20
        else:
            image_preview.width = 320
            camera_host.width = 320
            desktop_preview.width = 300
            camera_hint.width = None
            image_name.width = None
            image_name.text_align = ft.TextAlign.START
            if camera is not None:
                camera.width = 280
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
            hero_logo_size = 88 if mobile else 160
            hero_circle_size = 112 if mobile else 200
            landing_nav = [
                logo_row(36 if mobile else 42, 16 if mobile else 18),
                ft.Container(expand=True),
            ]
            if mobile:
                landing_nav.append(pill_button("Sign in", enter_auth, primary=False, icon=ft.Icons.LOGIN))
            else:
                landing_nav.extend([
                    pill_button("Try as Guest", enter_guest, primary=False),
                    pill_button("Sign in", enter_auth),
                ])
            hero_align = ft.CrossAxisAlignment.CENTER if mobile else ft.CrossAxisAlignment.START
            hero_text_align = ft.TextAlign.CENTER if mobile else ft.TextAlign.START
            hero_actions = (
                ft.Column([
                    pill_button("Continue as guest", enter_guest, icon=ft.Icons.ARROW_FORWARD, width=None, height=48),
                    pill_button("Create account", enter_signup, primary=False, width=None, height=48),
                ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
                if mobile else ft.Row([
                    pill_button("Get started free", enter_guest),
                    pill_button("Sign in", enter_auth, primary=False),
                ], wrap=True, spacing=10, alignment=ft.MainAxisAlignment.START)
            )
            page.add(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=12 if mobile else pad_x, vertical=12 if mobile else pad_y),
                    bgcolor=GREEN_SURFACE,
                    content=ft.Column([
                        # ── top nav ──
                        ft.Row(landing_nav, vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),

                        # ── hero banner ──
                        ft.Container(
                            margin=ft.Margin.only(top=8 if mobile else 16),
                            padding=ft.Padding.symmetric(horizontal=18 if mobile else 44, vertical=20 if mobile else 40),
                            border_radius=20 if mobile else 28,
                            bgcolor=GREEN_PRIMARY,
                            content=ft.ResponsiveRow([
                                ft.Column([
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=12, vertical=5),
                                        border_radius=20,
                                        bgcolor=GREEN_MID,
                                        content=ft.Text("FILIPINO → BAYBAYIN", size=10 if mobile else 11, color=GOLD, weight=ft.FontWeight.BOLD),
                                    ),
                                    ft.Text("Words, reimagined.", size=27 if mobile else 44, weight=ft.FontWeight.BOLD, color=WHITE, text_align=hero_text_align),
                                    ft.Text(
                                        "Turn Filipino words into beautiful Baybayin characters in seconds.",
                                        size=14 if mobile else 17, color=GREEN_LIGHT,
                                        text_align=hero_text_align,
                                    ),
                                    hero_actions,
                                ], spacing=12 if mobile else 16, col={"xs": 12, "md": 8}, horizontal_alignment=hero_align),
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
                                ft.Text("Everything you need", size=20 if mobile else 22, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=hero_text_align),
                                ft.ResponsiveRow([
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=16 if mobile else 22, border_radius=18 if mobile else 20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=GREEN_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("✦", size=20, color=GREEN_PRIMARY),
                                            ),
                                            ft.Text("Translate", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=hero_text_align),
                                            ft.Text("Convert Filipino words and sentences into readable Unicode Baybayin.", color=TEXT_MUTED, size=13, text_align=hero_text_align),
                                        ], spacing=8, horizontal_alignment=hero_align),
                                    ),
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=16 if mobile else 22, border_radius=18 if mobile else 20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=GOLD_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("⎙", size=20, color=GOLD_HOVER),
                                            ),
                                            ft.Text("Scan & save", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=hero_text_align),
                                            ft.Text("Use OCR to scan an image, then save translations to your private history.", color=TEXT_MUTED, size=13, text_align=hero_text_align),
                                        ], spacing=8, horizontal_alignment=hero_align),
                                    ),
                                    ft.Container(
                                        col={"xs": 12, "md": 4},
                                        padding=16 if mobile else 22, border_radius=18 if mobile else 20,
                                        bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                        content=ft.Column([
                                            ft.Container(
                                                width=42, height=42, border_radius=12,
                                                bgcolor=MAROON_LIGHT,
                                                alignment=ft.Alignment.CENTER,
                                                content=ft.Text("ᜊ", size=20, color=MAROON),
                                            ),
                                            ft.Text("Learn Baybayin", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=hero_text_align),
                                            ft.Text("Explore the character guide and learn the script at your own pace.", color=TEXT_MUTED, size=13, text_align=hero_text_align),
                                        ], spacing=8, horizontal_alignment=hero_align),
                                    ),
                                ], spacing=14, run_spacing=14),
                            ], spacing=12, horizontal_alignment=hero_align),
                        ),

                        # ── about us section ──
                        ft.Container(
                            margin=ft.Margin.only(top=8 if mobile else 14),
                            content=ft.Column([
                                ft.Text("About Us", size=20 if mobile else 22, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=hero_text_align),
                                ft.Text(
                                    "ISALIN bridges everyday Filipino with the traditional Baybayin script through instant transliteration, OCR scanning, dictionary lookups, audio pronunciation, and guided practice.",
                                    size=13 if mobile else 14,
                                    color=TEXT_MID,
                                    text_align=hero_text_align,
                                ),
                                build_about_cards(mobile),
                            ], spacing=12, horizontal_alignment=hero_align),
                        ),

                        # ── footer tagline ──
                        ft.Container(
                            padding=ft.Padding.only(top=8, bottom=12),
                            content=ft.Text(
                                "A simple way to connect today's Filipino with an important writing system.",
                                color=TEXT_MUTED, text_align=hero_text_align, size=13,
                            ),
                        ),
                    ], spacing=16, scroll=ft.ScrollMode.AUTO),
                )
            )
            return

        # ══════════════════════════════════════════════════════════════════════
        # ABOUT US
        # ══════════════════════════════════════════════════════════════════════
        if view == "about":
            about_nav = [
                logo_row(36 if mobile else 42, 16 if mobile else 18),
                ft.Container(expand=True),
                pill_button("Home", back_to_landing, primary=False),
            ]
            if not mobile:
                about_nav.extend([
                    pill_button("Try as Guest", enter_guest, primary=False),
                    pill_button("Sign in", enter_auth),
                ])
            about_align = ft.CrossAxisAlignment.CENTER if mobile else ft.CrossAxisAlignment.START
            about_text_align = ft.TextAlign.CENTER if mobile else ft.TextAlign.START
            page.add(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=12 if mobile else pad_x, vertical=12 if mobile else pad_y),
                    bgcolor=GREEN_SURFACE,
                    content=ft.Column([
                        ft.Row(about_nav, vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                        ft.Container(
                            margin=ft.Margin.only(top=8 if mobile else 16),
                            padding=ft.Padding.symmetric(horizontal=18 if mobile else 40, vertical=22 if mobile else 36),
                            border_radius=20 if mobile else 28,
                            bgcolor=GREEN_PRIMARY,
                            content=ft.Column([
                                ft.Container(
                                    padding=ft.Padding.symmetric(horizontal=12, vertical=5),
                                    border_radius=20,
                                    bgcolor=GREEN_MID,
                                    content=ft.Text("ABOUT ISALIN", size=11, color=GOLD, weight=ft.FontWeight.BOLD),
                                ),
                                ft.Text("Preserving Baybayin for modern learners.", size=26 if mobile else 38, weight=ft.FontWeight.BOLD, color=WHITE, text_align=about_text_align),
                                ft.Text(
                                    "ISALIN bridges everyday Filipino with the traditional Baybayin script through instant transliteration, OCR scanning, dictionary lookups, audio pronunciation, and guided practice.",
                                    size=14 if mobile else 16,
                                    color=GREEN_LIGHT,
                                    text_align=about_text_align,
                                ),
                            ], spacing=12, horizontal_alignment=about_align),
                        ),
                        ft.ResponsiveRow([
                            ft.Container(
                                col={"xs": 12, "md": 4},
                                padding=18, border_radius=18, bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                content=ft.Column([
                                    ft.Text("Our Mission", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                    ft.Text("Make learning Baybayin approachable and interactive for students, educators, and anyone curious about Philippine writing heritage.", size=13, color=TEXT_MUTED),
                                ], spacing=6),
                            ),
                            ft.Container(
                                col={"xs": 12, "md": 4},
                                padding=18, border_radius=18, bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                content=ft.Column([
                                    ft.Text("Key Capabilities", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                    ft.Text("Supports Filipino ↔ Baybayin conversion (virama and drop modes), camera/image OCR, Wiktionary word definitions, Tagalog TTS audio, and daily Word of the Day.", size=13, color=TEXT_MUTED),
                                ], spacing=6),
                            ),
                            ft.Container(
                                col={"xs": 12, "md": 4},
                                padding=18, border_radius=18, bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                                content=ft.Column([
                                    ft.Text("Account & Security", size=17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                                    ft.Text("Signed-in learners unlock saved history, the Character Guide, and Practice Quiz tracking, backed by role-based access control and tamper-evident audit logs.", size=13, color=TEXT_MUTED),
                                ], spacing=6),
                            ),
                        ], spacing=14, run_spacing=14),
                        ft.Row([
                            pill_button("Get started free", enter_guest),
                            pill_button("Create account", enter_signup, primary=False),
                            pill_button("Back to home", back_to_landing, primary=False),
                        ], wrap=True, spacing=10, run_spacing=8),
                    ], spacing=16, scroll=ft.ScrollMode.AUTO),
                )
            )
            return

        # ══════════════════════════════════════════════════════════════════════
        # AUTH
        # ══════════════════════════════════════════════════════════════════════
        if view in {"login", "signup"}:
            is_signup = view == "signup"
            auth_primary = pill_button(
                "Create account" if is_signup else "Sign in",
                signup if is_signup else login,
                width=max(180, (page.width or 400) - 100) if mobile else None,
                height=48 if mobile else None,
            )
            auth_switch = ft.TextButton(
                "Already have an account? Sign in" if is_signup else "New here? Create an account",
                on_click=enter_auth if is_signup else enter_signup,
            )
            auth_actions = ft.Column([
                auth_primary,
                auth_switch,
                ft.OutlinedButton("Continue as guest", icon=ft.Icons.ARROW_FORWARD, on_click=enter_guest, width=max(180, (page.width or 400) - 100) if mobile else None, height=48 if mobile else None),
                ft.TextButton("Back to home", on_click=back_to_landing),
            ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            page.add(
                ft.Container(
                    expand=True,
                    padding=16 if mobile else 28,
                    bgcolor=GREEN_SURFACE,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column([
                        ft.Container(
                            width=max(240, (page.width or 400) - 28) if mobile else 800,
                            content=ft.ResponsiveRow([
                                # brand panel
                                ft.Container(
                                    col={"xs": 12, "md": 5},
                                    padding=18 if mobile else 32,
                                    border_radius=24,
                                    bgcolor=GREEN_PRIMARY,
                                    content=ft.Column([
                                        ft.Container(
                                            on_click=back_to_landing,
                                            tooltip="Go to homepage",
                                            content=ft.Row([
                                            ft.Image(src="logo.jpg", width=56 if mobile else 72, height=56 if mobile else 72, border_radius=14),
                                            ft.Column([
                                                ft.Text("ISALIN", size=13, weight=ft.FontWeight.BOLD, color=GOLD),
                                                ft.Text("ᜊᜌ᜔ᜊᜌᜒᜈ᜔", size=22, color=GOLD),
                                            ], spacing=2),
                                            ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                        ),
                                        ft.Text("Your words deserve a beautiful script.", size=22 if mobile else 26, weight=ft.FontWeight.BOLD, color=WHITE, text_align=ft.TextAlign.CENTER if mobile else ft.TextAlign.START),
                                        ft.Text("Create an account to save translations." if is_signup else "Sign in to keep your translations close.", color=GREEN_LIGHT, size=13, text_align=ft.TextAlign.CENTER if mobile else ft.TextAlign.START),
                                    ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER if mobile else ft.CrossAxisAlignment.START),
                                ),
                                # form panel
                                ft.Container(
                                    col={"xs": 12, "md": 7},
                                    padding=20 if mobile else 32,
                                    border_radius=24,
                                    bgcolor=WHITE,
                                    border=ft.Border.all(1, GREEN_BORDER),
                                    content=ft.Column([
                                        ft.Text("Create your account" if is_signup else "Welcome back", size=24 if mobile else 28, weight=ft.FontWeight.BOLD, color=TEXT_DARK, text_align=ft.TextAlign.CENTER),
                                        ft.Text("Sign up to save your translations" if is_signup else "Sign in to your account", color=TEXT_MUTED, size=13, text_align=ft.TextAlign.CENTER),
                                        email,
                                        password,
                                        *([confirm_password, signup_requirements] if is_signup else []),
                                        auth_actions,
                                    ], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                                ),
                            ], spacing=16, run_spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ),
                    ], scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER),
                ),
            )
            return

        # ══════════════════════════════════════════════════════════════════════
        # WORKSPACE
        # ══════════════════════════════════════════════════════════════════════
        actions = [pill_button("Translate", translate)]
        if state.role in {"user", "contributor", "admin"} or not state.is_registered:
            actions.append(pill_button("Save translation", save, primary=False))
        role_badge = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            border_radius=20,
            bgcolor=GREEN_LIGHT,
            content=ft.Text(state.username or "GUEST", size=10 if mobile else 11, color=GREEN_PRIMARY, weight=ft.FontWeight.BOLD),
        )

        # ── image / OCR panel (hidden by default, toggled by button) ──
        choose_image_button = ft.Button(
            "Choose image" if mobile else "Insert image",
            icon=ft.Icons.PHOTO_LIBRARY_OUTLINED,
            bgcolor=GREEN_LIGHT,
            color=GREEN_PRIMARY,
            height=44,
            expand=mobile,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
            action=ft.PickFiles(
                file_picker,
                file_type=ft.FilePickerFileType.IMAGE,
                allow_multiple=False,
                with_data=True,
            ),
        )
        open_camera_button = ft.Button(
            "Rear camera" if mobile else "Open camera",
            icon=ft.Icons.CAMERA_ALT_OUTLINED,
            bgcolor=GREEN_LIGHT,
            color=GREEN_PRIMARY,
            on_click=open_camera,
            height=44,
            expand=mobile,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        )
        capture_button = ft.Button(
            "Capture photo",
            icon=ft.Icons.CAMERA,
            bgcolor=GOLD,
            color=TEXT_DARK,
            on_click=capture_image,
            visible=cam_running or (camera is not None and camera_host.visible),
            disabled=not cam_running and not (camera is not None and camera_host.visible),
            height=44,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        )
        camera_host.height = 300 if mobile else 280
        camera_host.content = ft.Column(
            [camera if camera is not None else desktop_preview, camera_hint],
            expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        )
        preview_area = ft.Container(
            visible=False,
            alignment=ft.Alignment.CENTER,
            content=ft.Column([
                ft.Row(
                    [image_preview, camera_host],
                    wrap=True,
                    spacing=12,
                    alignment=ft.MainAxisAlignment.CENTER,
                    run_alignment=ft.MainAxisAlignment.CENTER,
                ),
                capture_button,
            ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        )
        page._preview_area = preview_area
        extract_button = ft.Button(
            "Extract text",
            icon=ft.Icons.TEXT_FIELDS,
            on_click=extract_image_text,
            bgcolor=GREEN_PRIMARY,
            color=WHITE,
            disabled=image_bytes is None,
            height=44,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        )
        scan_actions = (
            ft.Row([choose_image_button, open_camera_button], spacing=8)
            if mobile else ft.Row([
                choose_image_button,
                open_camera_button,
            ], wrap=True, spacing=8)
        )
        image_panel = ft.Container(
            visible=False,
            padding=16 if mobile else 20, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
            content=ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text("Scan text from a page", size=16 if mobile else 17, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                        ft.Text(
                            "Upload an image or snap a photo, then tap Extract text below.",
                            color=TEXT_MUTED,
                            size=12,
                        ),
                    ], spacing=2, expand=True),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=18,
                        icon_color=TEXT_MUTED,
                        tooltip="Close scanner",
                        on_click=lambda _: toggle_scan_panel(None),
                    ),
                ], vertical_alignment=ft.CrossAxisAlignment.START),
                scan_actions,
                image_name,
                preview_area,
                extract_button,
            ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        )

        def toggle_scan_panel(_: Any) -> None:
            image_panel.visible = not image_panel.visible
            if not image_panel.visible:
                stop_desktop_camera()
                camera_host.visible = False
                capture_button.visible = False
                capture_button.disabled = True
            page.update()

        # ── input / output cards (stack on mobile, side-by-side on desktop) ──
        input_panel = ft.Container(
            col={"xs": 12, "md": 6},
            padding=16 if mobile else 22, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
            content=ft.Column([
                input_panel_title,
                input_text,
            ], spacing=10),
        )
        output_panel = ft.Container(
            col={"xs": 12, "md": 6},
            padding=16 if mobile else 22, border_radius=20,
            bgcolor=WHITE, border=ft.Border.all(2, GOLD),
            content=ft.Column([
                ft.Row([
                    ft.Row([
                        output_panel_title,
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                            border_radius=10,
                            bgcolor=GOLD_LIGHT,
                            content=ft.Text("OUTPUT", size=9, color=GOLD_HOVER, weight=ft.FontWeight.BOLD),
                        ),
                    ], spacing=8),
                    ft.Row([
                        ft.IconButton(
                            icon=ft.Icons.VOLUME_UP,
                            icon_size=18,
                            padding=4,
                            visual_density=ft.VisualDensity.COMPACT,
                            tooltip="Listen (Filipino pronunciation)",
                            icon_color=GREEN_PRIMARY,
                            on_click=lambda _: page.run_task(
                                play_pronunciation,
                                (output_text.value if (direction.value or "fil_to_bay") == "bay_to_fil" else input_text.value) or "",
                            ),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.COPY,
                            icon_size=18,
                            padding=4,
                            visual_density=ft.VisualDensity.COMPACT,
                            tooltip="Copy output",
                            icon_color=GREEN_PRIMARY,
                            on_click=copy_output,
                        ),
                        ft.IconButton(
                            icon=ft.Icons.IMAGE,
                            icon_size=18,
                            padding=4,
                            visual_density=ft.VisualDensity.COMPACT,
                            tooltip="Export PNG card",
                            icon_color=GREEN_PRIMARY,
                            on_click=export_card,
                        ),
                    ], spacing=0),
                ], wrap=True, spacing=6, run_spacing=6, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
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

        today = date.today()
        custom_wotd = services.list_word_of_day(db)
        wotd = get_word_of_the_day(day_index=today.toordinal(), custom_words=custom_wotd)

        async def load_wotd(_: Any) -> None:
            direction.value = "fil_to_bay"
            sync_direction_labels()
            input_text.value = wotd["word"]
            await translate(None)

        wotd_info = ft.Column([
            ft.Text(f"WORD OF THE DAY · {today.strftime('%b %d, %Y').upper()}", size=10, weight=ft.FontWeight.BOLD, color=GOLD_HOVER),
            ft.Row([
                ft.Text(wotd["word"], size=16, weight=ft.FontWeight.BOLD, color=TEXT_DARK),
                ft.Text("→", size=14, color=TEXT_MUTED),
                ft.Text(wotd["baybayin"], size=20, weight=ft.FontWeight.BOLD, color=GREEN_PRIMARY),
            ], wrap=True, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(wotd["meaning"], size=12, color=TEXT_MID),
        ], spacing=3, expand=not mobile)

        wotd_actions = ft.Row([
            ft.IconButton(
                icon=ft.Icons.VOLUME_UP,
                tooltip="Listen",
                icon_color=GREEN_PRIMARY,
                on_click=lambda _: page.run_task(play_pronunciation, wotd["word"]),
            ),
            pill_button("Meaning", lambda _: page.run_task(show_word_meaning, wotd["word"]), primary=False, icon=ft.Icons.MENU_BOOK_OUTLINED),
            pill_button("Try word", load_wotd, primary=False),
        ], wrap=True, spacing=6, run_spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        wotd_card = ft.Container(
            padding=14,
            border_radius=16,
            bgcolor=GOLD_LIGHT,
            border=ft.Border.all(1, GOLD),
            content=(
                ft.Column([wotd_info, wotd_actions], spacing=10)
                if mobile
                else ft.Row([wotd_info, wotd_actions], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER)
            ),
        )

        translator_body = ft.Column([
            welcome_banner,
            wotd_card,
            ft.Row([
                pill_button("Scan image", toggle_scan_panel, primary=False, icon=ft.Icons.DOCUMENT_SCANNER_OUTLINED),
                pill_button("Baybayin keyboard", open_keyboard, primary=False, icon=ft.Icons.KEYBOARD_ALT_OUTLINED),
                pill_button("How Baybayin works", show_baybayin_info, primary=False, icon=ft.Icons.INFO_OUTLINE),
            ], wrap=True, spacing=8, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            image_panel,
            ft.ResponsiveRow([input_panel, output_panel], spacing=14, run_spacing=14),
            ft.Container(
                padding=14, border_radius=18,
                bgcolor=WHITE, border=ft.Border.all(1, GREEN_BORDER),
                content=ft.Row(
                    [direction, mode, auto_translate, *actions],
                    wrap=True,
                    spacing=10,
                    run_spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ),
            breakdown_panel,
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
            ]
            tab_handlers = [show_translator]
            tab_order = ["translator"]
            if state.role in {"user", "contributor", "editor", "admin"} or not state.is_registered:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.HISTORY, label="History"))
                tab_handlers.append(show_history)
                tab_order.append("history")
            if state.is_registered:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.MENU_BOOK, label="Guide"))
                tab_handlers.append(show_guide)
                tab_order.append("guide")
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.QUIZ, label="Practice"))
                tab_handlers.append(show_quiz)
                tab_order.append("quiz")
            if state.role == "editor":
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.RATE_REVIEW, label="Reviews"))
                tab_handlers.append(show_reviews)
                tab_order.append("reviews")
            if state.is_admin:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.DASHBOARD, label="Admin"))
                tab_handlers.append(admin_panel)
                tab_order.append("admin")
            elif state.role == "auditor":
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.FACT_CHECK, label="Audit"))
                tab_handlers.append(show_audit)
                tab_order.append("audit")
            if len(destinations) < 5:
                destinations.append(ft.NavigationBarDestination(icon=ft.Icons.INFO_OUTLINE, label="About"))
                tab_handlers.append(show_about)
                tab_order.append("about")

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
            def nav_item(label: str, icon: Any, handler: Any, active: bool = False) -> ft.Container:
                return ft.Container(
                    border_radius=12,
                    bgcolor=GOLD if active else ft.Colors.TRANSPARENT,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    ink=True,
                    on_click=handler,
                    content=ft.Row([
                        ft.Icon(icon, size=18, color=GREEN_DARK if active else GREEN_LIGHT),
                        ft.Text(
                            label,
                            size=13,
                            weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500,
                            color=GREEN_DARK if active else WHITE,
                            expand=True,
                        ),
                    ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                )

            def nav_section(title: str) -> ft.Container:
                return ft.Container(
                    padding=ft.Padding.only(left=8, top=8, bottom=2),
                    content=ft.Text(title, size=10, color=GREEN_LIGHT, weight=ft.FontWeight.W_700),
                )

            sidebar_controls = [
                ft.Container(
                    on_click=back_to_landing,
                    tooltip="Go to homepage",
                    padding=ft.Padding.only(bottom=4),
                    content=ft.Row([
                        ft.Image(src="logo.jpg", width=40, height=40, border_radius=10),
                        ft.Column([
                            ft.Text("ISALIN", size=15, weight=ft.FontWeight.BOLD, color=GOLD),
                            ft.Text("Baybayin Studio", size=10, color=GREEN_LIGHT),
                        ], spacing=0),
                    ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ),
                ft.Divider(height=1, color="#2A8F4F"),
                nav_section("WORKSPACE"),
                nav_item("Translator", ft.Icons.TRANSLATE, show_translator, active=workspace_tab == "translator"),
            ]
            if state.role in {"user", "contributor", "editor", "admin"} or not state.is_registered:
                sidebar_controls.append(nav_item("My history", ft.Icons.HISTORY, show_history, active=workspace_tab == "history"))
            if state.is_registered:
                sidebar_controls.append(nav_item("Character guide", ft.Icons.MENU_BOOK, show_guide, active=workspace_tab == "guide"))
                sidebar_controls.append(nav_item("Practice quiz", ft.Icons.QUIZ, show_quiz, active=workspace_tab == "quiz"))
            sidebar_controls.append(nav_item("About us", ft.Icons.INFO_OUTLINE, show_about, active=workspace_tab == "about"))
            if state.role in {"editor", "admin"}:
                sidebar_controls.append(nav_section("MODERATION"))
                sidebar_controls.append(nav_item("Reviews", ft.Icons.RATE_REVIEW, show_reviews, active=workspace_tab == "reviews"))
            if state.is_admin:
                sidebar_controls.append(nav_section("ADMINISTRATION"))
                sidebar_controls.append(nav_item("Audit trail", ft.Icons.FACT_CHECK, show_audit, active=workspace_tab == "audit"))
                sidebar_controls.append(nav_item("Admin dashboard", ft.Icons.DASHBOARD, admin_panel, active=workspace_tab == "admin"))
            elif state.role == "auditor":
                sidebar_controls.append(nav_section("AUDIT"))
                sidebar_controls.append(nav_item("Audit trail", ft.Icons.FACT_CHECK, show_audit, active=workspace_tab == "audit"))
            sidebar_controls.extend([
                ft.Container(expand=True),
                ft.Divider(height=1, color="#2A8F4F"),
                ft.Text(
                    f"Signed in as {state.username}" if state.is_registered else "Guest mode",
                    color=GREEN_LIGHT,
                    size=12,
                ),
                nav_item(
                    "Sign out" if state.is_registered else "Sign in",
                    ft.Icons.LOGOUT if state.is_registered else ft.Icons.LOGIN,
                    logout if state.is_registered else enter_auth,
                    active=False,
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

    session_closed = False
    last_wotd_day = date.today().toordinal()

    async def wotd_daily_watcher() -> None:
        nonlocal last_wotd_day
        while not session_closed:
            now = datetime.now()
            next_midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
            wait_seconds = max(1.0, (next_midnight - now).total_seconds() + 1.0)
            try:
                await asyncio.sleep(min(wait_seconds, 3600.0))
            except asyncio.CancelledError:
                return
            if session_closed:
                return
            current_day = date.today().toordinal()
            if current_day != last_wotd_day:
                last_wotd_day = current_day
                if view == "app" and tab == "translate":
                    render()

    def handle_close(_: Any) -> None:
        nonlocal session_closed
        session_closed = True
        stop_desktop_camera()
        try:
            db.close()
        except Exception:
            pass

    page.on_resize = handle_resize
    page.on_close = handle_close

    try:
        await state.refresh_profile()
    except Exception as exc:
        notice(f"Local database unavailable: {exc}", True)
    render()
    page.run_task(wotd_daily_watcher)


if __name__ == "__main__":
    ft.run(main)




