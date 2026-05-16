"""
APEX v8 — Personal Expert AI
- Expert in medicine, law, finance, coding, science, assignments
- Fast camera vision (3-5 sec)
- Screen analysis
- Voice activated: say "apex"
- Apple Music, Calendar, all Mac controls
"""
import sys, os, threading, time
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui     import QIcon, QPixmap, QColor, QPainter
from PyQt6.QtCore    import QTimer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apex.config import USER_NAME, APEX_NAME

CAMERA_WORDS = [
    "what is this", "what's this", "what is it", "what am i holding",
    "look at this", "identify this", "scan this", "what do you see",
    "what's in my hand", "tell me about this", "analyze this",
    "what kind", "what type", "describe this", "recognize this",
    "what object", "look", "see this", "check this",
]

SCREEN_WORDS = [
    "what's on my screen", "what is on my screen", "what's playing",
    "what am i watching", "tell me about this video", "what's this video",
    "explain what's on screen", "what does my screen show",
    "analyze my screen", "look at my screen", "what's on screen",
    "describe my screen", "what's happening on screen",
    "what is this video about", "summarize what i'm watching",
    "who is that on screen", "what movie is this", "what show is this",
    "what song is this", "what's playing on my screen",
]

STOP_WORDS = ["stop", "cancel", "shut up", "be quiet", "enough", "silence"]


def _icon():
    pix = QPixmap(22, 22)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(0, 200, 240))
    p.setPen(QColor(0, 0, 0, 0))
    p.drawEllipse(3, 3, 16, 16)
    p.end()
    return QIcon(pix)


class Apex:
    def __init__(self, app):
        self.app     = app
        self._cam_on = False
        self._busy   = False

        from apex import hud
        self.hud = hud.init()

        tray = QSystemTrayIcon(_icon(), app)
        m = QMenu()
        m.addAction(f"APEX  ·  Say '{APEX_NAME}' to activate")
        m.addSeparator()
        m.addAction("📸 Analyze Screen",   self._do_screen)
        m.addAction("📷 Toggle Camera",    self._toggle_cam)
        m.addAction("⏹ Stop Speaking",    self._stop)
        m.addAction("🧹 Clear Memory",     self._clear)
        m.addAction("🔊 Test Voice",       lambda: self._say(f"APEX online, {USER_NAME}."))
        m.addSeparator()
        m.addAction("Quit APEX", app.quit)
        tray.setContextMenu(m)
        tray.setToolTip(f"APEX — Say {APEX_NAME}")
        tray.show()
        self._tray = tray

        self._start_listener()
        QTimer.singleShot(1000, self._boot)

    def _boot(self):
        from apex.brain import online
        if not online():
            self._say("Ollama is not running. Open a new Terminal tab and run: ollama serve")
            return
        h = int(time.strftime("%H"))
        g = "morning" if h < 12 else "afternoon" if h < 17 else "evening"
        self.hud.sig_show.emit()
        self._say(
            f"APEX online. Good {g}, {USER_NAME}. "
            f"I'm your personal expert assistant. "
            f"I can help with medicine, law, finance, coding, assignments, and anything else. "
            f"Say APEX to activate me anytime.",
            done=lambda: (
                self.hud.sig_state.emit("idle"),
                self.hud.sig_hide.emit()
            )
        )

    def _start_listener(self):
        from apex import voice
        voice.start(on_wake=self._on_wake, on_command=self._on_command)

    def _on_wake(self):
        if self._busy:
            self._stop()
            time.sleep(0.2)
        self.hud.sig_show.emit()
        self.hud.sig_state.emit("listen")

    def _on_command(self, text):
        if any(w in text.lower() for w in STOP_WORDS):
            self._stop()
            return
        self._process(text)

    def _stop(self):
        from apex.voice import stop as vstop
        vstop()
        self._busy = False
        self.hud.sig_state.emit("idle")
        self.hud.sig_hide.emit()

    def _process(self, text):
        if self._busy:
            return
        self._busy = True
        self.hud.sig_show.emit()
        self.hud.sig_you.emit(text)
        self.hud.sig_state.emit("think")

        def _go():
            try:
                t = text.lower().strip()

                if any(w in t for w in STOP_WORDS):
                    self._stop(); return

                # Screen analysis
                if any(p in t for p in SCREEN_WORDS):
                    self._screen(text); return

                # Camera vision
                if any(p in t for p in CAMERA_WORDS):
                    self._vision(text); return

                # Mac skills
                from apex.skills.mac import route
                result, handled = route(text)
                if handled:
                    self._deliver(str(result))
                else:
                    self._query(text)

            except Exception as e:
                self._deliver(f"Error: {e}")
            finally:
                self._busy = False

        threading.Thread(target=_go, daemon=True).start()

    def _screen(self, question):
        """Screenshot → vision model → answer."""
        self.hud.sig_state.emit("vision")
        self.hud.sig_notify.emit("📸 Capturing screen...")

        from apex.voice import speak
        speak("Looking at your screen.", blocking=True)

        from apex.screen import screenshot
        path = screenshot()
        if not path:
            self._deliver("Could not capture the screen.")
            return

        self.hud.sig_notify.emit("🔍 Analysing...")

        q = (
            f"The user asked: '{question}'. "
            f"This is a screenshot of their Mac screen. "
            f"Answer their question based on what you see. "
            f"If there is a video or media playing, describe it in detail — "
            f"what it shows, who appears, what's happening. "
            f"If it's a website, app, document or code, explain what it contains. "
            f"Be specific and direct."
        )

        parts = []
        def on_tok(t):
            parts.append(t)
            self.hud.sig_token.emit(t)

        from apex.brain import think
        full = think(q, on_token=on_tok, image_path=path)
        self.hud.sig_done.emit(full)
        self._deliver(full)
        try: os.remove(path)
        except: pass

    def _vision(self, text):
        """Camera snapshot → vision model → detailed analysis."""
        from apex import camera
        self.hud.sig_state.emit("vision")

        if not self._cam_on:
            self.hud.sig_notify.emit("📷 Starting camera...")
            ok = camera.start()
            if not ok:
                self._deliver("Camera not available. Please check it is connected.")
                return
            self._cam_on = True
            self.hud.sig_cam.emit(True)
            time.sleep(1.2)

        from apex.voice import speak
        speak("Let me identify that.", blocking=True)

        # Take snapshot at high quality for better AI recognition
        path = camera.snapshot(quality=92)
        if not path:
            self._deliver("Could not capture the frame. Please try again.")
            return

        self.hud.sig_notify.emit("🔍 Identifying object...")

        parts = []
        def on_tok(t):
            parts.append(t)
            self.hud.sig_token.emit(t)

        from apex.brain import think
        full = think(text, on_token=on_tok, image_path=path)
        self.hud.sig_done.emit(full)
        self._deliver(full)

    def _query(self, text):
        """General AI query — expert in everything."""
        parts = []
        def on_tok(t):
            parts.append(t)
            self.hud.sig_token.emit(t)
        from apex.brain import think
        full = think(text, on_token=on_tok)
        self.hud.sig_done.emit(full)
        self._deliver(full)

    def _do_screen(self):
        if self._busy: return
        self._busy = True
        self.hud.sig_show.emit()
        self.hud.sig_you.emit("Analyze my screen")
        threading.Thread(
            target=self._screen,
            args=("What is on my screen? Describe everything in detail.",),
            daemon=True
        ).start()

    def _deliver(self, text):
        self.hud.sig_state.emit("speak")
        self.hud.sig_done.emit(str(text))
        from apex.voice import speak
        speak(str(text), on_done=self._on_done)

    def _on_done(self):
        self._busy = False
        self.hud.sig_state.emit("idle")
        self.hud.sig_hide.emit()

    def _say(self, text, done=None):
        self.hud.sig_state.emit("speak")
        self.hud.sig_done.emit(text)
        from apex.voice import speak
        speak(text, on_done=done or self._on_done)

    def _toggle_cam(self):
        from apex import camera
        if self._cam_on:
            camera.stop(); self._cam_on = False
            self.hud.sig_cam.emit(False)
            self._say("Camera off.")
        else:
            if camera.start():
                self._cam_on = True
                self.hud.sig_cam.emit(True)
                self._say("Camera on. Say: what is this, to identify anything.")
            else:
                self._say("Camera not available.")

    def _clear(self):
        from apex.brain import clear
        clear()
        self._say(f"Memory cleared.")


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("APEX")
    Apex(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
