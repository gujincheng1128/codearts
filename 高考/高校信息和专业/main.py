import sys
from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget, QStatusBar
from PyQt6.QtCore import QTimer

from database import init_db, APP_VERSION, get_db_path
from ui import HomeTab, SchoolTab, MajorTab, FavoriteTab


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"高考院校专业查询工具 {APP_VERSION}")
        self.resize(1100, 750)
        self.tab_widget = QTabWidget()
        self.tab_home = HomeTab(parent_window=self)
        self.tab_school = SchoolTab()
        self.tab_major = MajorTab()
        self.tab_fav = FavoriteTab()
        self.tab_widget.addTab(self.tab_home, "首页")
        self.tab_widget.addTab(self.tab_school, "院校库")
        self.tab_widget.addTab(self.tab_major, "专业库")
        self.tab_widget.addTab(self.tab_fav, "我的收藏")
        self.setCentralWidget(self.tab_widget)
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(f"数据库路径: {get_db_path()}")
        self.tab_widget.currentChanged.connect(self.on_tab_changed)

    def on_tab_changed(self, index):
        if index == 3:
            self.tab_fav.load_favorites()
        elif index == 0:
            self.tab_home.load_hot_data()


def main():
    init_db()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
