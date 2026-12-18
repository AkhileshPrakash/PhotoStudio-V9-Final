"""PhotoStudio application entrypoint."""
import signal
import sys
import time
from PySide6.QtWidgets import QApplication

from photostudio.core.config import Settings
from photostudio.ui.main_window import MainWindow
from photostudio.ui.theme import get_theme


def run_controller_only() -> int:
    """Run headless background Controller, Task Scheduler & Online Task Manager."""
    from photostudio.services.controller_server import (
        acquire_controller_lock,
        get_controller_server,
        release_controller_lock,
    )
    from photostudio.services.online_task_server import get_online_task_server, has_online_tm_password
    from photostudio.services.task_scheduler_service import get_task_scheduler

    if not acquire_controller_lock():
        print("Another authoritative PhotoStudio Controller is already running.", flush=True)
        return 0

    settings = Settings.load()
    ctrl = None
    online_srv = None
    try:
        ctrl = get_controller_server()
        ctrl.set_mode("service")
        ctrl_port = ctrl.start()
        sched = get_task_scheduler()
        if any(t.get("status") in ("Queued", "Scheduled") for t in sched.get_all_tasks()):
            sched.start_queue()

        if settings.online_tm_enabled and has_online_tm_password():
            online_srv = get_online_task_server()
            online_srv.start()

        stop_flag = [False]

        def _on_sig(_signum, _frame):
            stop_flag[0] = True

        signal.signal(signal.SIGINT, _on_sig)
        signal.signal(signal.SIGTERM, _on_sig)
        print(f"PhotoStudio Controller running headlessly on port {ctrl_port}", flush=True)
        while not stop_flag[0]:
            time.sleep(0.5)
    finally:
        if online_srv is not None:
            try:
                online_srv.stop()
            except Exception:
                pass
        if ctrl is not None:
            try:
                ctrl.stop()
            except Exception:
                pass
        release_controller_lock()
    return 0


def main():
    if "--controller-only" in sys.argv:
        sys.exit(run_controller_only())

    app = QApplication(sys.argv)
    app.setApplicationName("PhotoStudio")
    app.setOrganizationName("PhotoStudio")

    settings = Settings.load()
    app.setStyle("Fusion")
    app.setStyleSheet(get_theme(settings.theme))

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
