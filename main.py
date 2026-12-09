import os
import sys
import threading
from core.config import Config

if os.path.isdir(Config.ENGINE_OVERRIDE_DIR) and Config.ENGINE_OVERRIDE_DIR not in sys.path:
    sys.path.insert(0, Config.ENGINE_OVERRIDE_DIR)

from ui.main_window import MainWindow
from core.downloader import get_ydl_class


def main():
    app = MainWindow()
    app.after(300, lambda: threading.Thread(target=get_ydl_class, daemon=True).start())
    app.mainloop()


if __name__ == "__main__":
    main()
