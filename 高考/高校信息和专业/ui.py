from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QLabel, QComboBox, QGroupBox,
    QDialog, QTextEdit, QMessageBox,
    QSplitter, QListWidget, QListWidgetItem, QGridLayout,
    QTabWidget
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QFont

import database as db
from crawler import crawl_data, CrawlControl


class CrawlErrorSignal(Exception):
    pass


class CrawlWorker(QThread):
    log = pyqtSignal(str)
    status = pyqtSignal(dict)
    finished = pyqtSignal()

    def __init__(self, control, resume=False):
        super().__init__()
        self.control = control
        self.resume = resume

    def run(self):
        try:
            crawl_data(
                progress_callback=self.log.emit,
                status_callback=self.status.emit,
                control=self.control,
                resume=self.resume
            )
        except Exception as e:
            import traceback
            self.log.emit(f"采集出错: {e}")
            for line in traceback.format_exc().splitlines():
                self.log.emit(line)
        finally:
            self.finished.emit()


class DataCrawlDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("数据采集更新")
        self.resize(600, 450)
        self.worker = None
        self.control = CrawlControl()

        layout = QVBoxLayout()

        layout.addWidget(QLabel("采集日志："))
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        layout.addWidget(self.log_area)

        self.progress_label = QLabel("")
        layout.addWidget(self.progress_label)

        btn_layout = QHBoxLayout()
        self.btn_start = QPushButton("开始采集")
        self.btn_pause = QPushButton("暂停")
        self.btn_cancel = QPushButton("取消")
        self.btn_close = QPushButton("关闭")

        self.btn_pause.setVisible(False)
        self.btn_cancel.setVisible(False)

        self.btn_start.clicked.connect(self.on_start)
        self.btn_pause.clicked.connect(self.on_pause)
        self.btn_cancel.clicked.connect(self.on_cancel)
        self.btn_close.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_pause)
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

        QTimer.singleShot(0, self.check_resume)

    def check_resume(self):
        if not hasattr(self, "_checked"):
            self._checked = True
        else:
            return
        phase = db.get_crawl_state("phase")
        if phase in ("schools", "specials"):
            label = "院校" if phase == "schools" else "专业"
            reply = QMessageBox.question(
                self, "检测到未完成的任务",
                f"上次采集在「{label}」阶段中断，是否继续？",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No |
                QMessageBox.StandardButton.Cancel
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.start_crawl(resume=True)
            elif reply == QMessageBox.StandardButton.No:
                self.start_crawl(resume=False)

    def start_crawl(self, resume=False):
        self.btn_start.setEnabled(False)
        self.btn_pause.setVisible(True)
        self.btn_pause.setText("暂停")
        self.btn_cancel.setVisible(True)
        self.btn_cancel.setEnabled(True)
        self.btn_close.setEnabled(False)
        self.log_area.clear()
        self.progress_label.setText("")
        self.control = CrawlControl()
        self.worker = CrawlWorker(self.control, resume=resume)
        self.worker.log.connect(self.log_area.append)
        self.worker.status.connect(self.on_status)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    def on_start(self):
        self.start_crawl(resume=False)

    def on_pause(self):
        if self.control is None:
            return
        if self.btn_pause.text() == "暂停":
            self.control.pause()
            self.btn_pause.setText("继续")
        else:
            self.control.resume()
            self.btn_pause.setText("暂停")

    def on_cancel(self):
        if self.control:
            self.control.cancel()
            self.btn_cancel.setEnabled(False)
            self.log_area.append("正在取消，请等待...")

    def on_status(self, data):
        phase = data.get("phase", "")
        if phase in ("schools", "specials"):
            cur = data.get("current", "")
            tot = data.get("total", "")
            ok = data.get("fetched", "")
            err = data.get("errors", "")
            label = "院校" if phase == "schools" else "专业"
            self.progress_label.setText(f"{label}: {cur}/{tot}  成功 {ok}  失败 {err}")
        elif phase == "done":
            self.progress_label.setText("采集完成！")
        elif phase == "idle":
            self.progress_label.setText("")

    def on_finished(self):
        self.log_area.append("采集线程已结束")
        self.btn_start.setEnabled(True)
        self.btn_pause.setVisible(False)
        self.btn_cancel.setVisible(False)
        self.btn_close.setEnabled(True)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            reply = QMessageBox.question(
                self, "确认关闭",
                "采集正在进行中，关闭将中断任务进度。\n下次打开可继续采集。\n\n确定关闭？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.control.cancel()
                self.worker.wait(5000)
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()


class SchoolDetailDialog(QDialog):
    def __init__(self, school_id, parent=None):
        super().__init__(parent)
        self.school_id = school_id
        self.setWindowTitle("院校详情")
        self.resize(750, 650)
        layout = QVBoxLayout()
        data = db.get_school_detail(school_id)
        if not data:
            layout.addWidget(QLabel("未找到该院校"))
            self.setLayout(layout)
            return
        info_layout = QGridLayout()
        fields = [
            ("名称", data.get("name", "")),
            ("城市", data.get("city", "")),
            ("层次", data.get("level", "")),
            ("类型", data.get("type", "")),
            ("办学性质", data.get("nature", "")),
            ("主管单位", data.get("belong", "")),
            ("建校年份", data.get("founded_year", "")),
            ("标签", data.get("tags", "")),
        ]
        for i, (label, value) in enumerate(fields):
            info_layout.addWidget(QLabel(label + "："), i, 0)
            val_label = QLabel(value if value else "暂无")
            val_label.setWordWrap(True)
            val_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            info_layout.addWidget(val_label, i, 1)
        layout.addLayout(info_layout)
        self.btn_fav = QPushButton(
            "取消收藏" if db.is_favorite("school", school_id) else "添加收藏"
        )
        self.btn_fav.clicked.connect(self.toggle_fav)
        layout.addWidget(self.btn_fav)

        tab_widget = QTabWidget()
        major_tab = QWidget()
        major_layout = QVBoxLayout()
        major_layout.addWidget(QLabel("开设专业："))
        major_table = QTableWidget()
        major_table.setColumnCount(4)
        major_table.setHorizontalHeaderLabels(["专业名称", "专业代码", "学制", "学位"])
        major_list = data.get("majors", [])
        major_table.setRowCount(len(major_list))
        for r, m in enumerate(major_list):
            major_table.setItem(r, 0, QTableWidgetItem(m.get("name", "")))
            major_table.setItem(r, 1, QTableWidgetItem(m.get("code", "")))
            major_table.setItem(r, 2, QTableWidgetItem(m.get("year", "")))
            major_table.setItem(r, 3, QTableWidgetItem(m.get("degree", "")))
        major_table.horizontalHeader().setStretchLastSection(True)
        major_layout.addWidget(major_table)
        major_tab.setLayout(major_layout)
        tab_widget.addTab(major_tab, "开设专业")

        score_tab = QWidget()
        score_layout = QVBoxLayout()
        score_layout.addWidget(QLabel("黑龙江录取分数（2020-2024年）："))
        score_table = QTableWidget()
        score_table.setColumnCount(8)
        score_table.setHorizontalHeaderLabels(
            ["年份", "专业名称", "科类", "批次", "最低分", "最高分", "平均分", "最低位次"]
        )
        score_list = db.get_school_scores(school_id)
        score_table.setRowCount(len(score_list))
        for r, s in enumerate(score_list):
            score_table.setItem(r, 0, QTableWidgetItem(str(s.get("year", ""))))
            score_table.setItem(r, 1, QTableWidgetItem(str(s.get("sp_name", ""))))
            score_table.setItem(r, 2, QTableWidgetItem(str(s.get("type", ""))))
            score_table.setItem(r, 3, QTableWidgetItem(str(s.get("local_batch_name", ""))))
            score_table.setItem(r, 4, QTableWidgetItem(str(s.get("min_score", ""))))
            score_table.setItem(r, 5, QTableWidgetItem(str(s.get("max_score", ""))))
            score_table.setItem(r, 6, QTableWidgetItem(str(s.get("average", ""))))
            score_table.setItem(r, 7, QTableWidgetItem(str(s.get("min_section", ""))))
        score_table.horizontalHeader().setStretchLastSection(True)
        score_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        score_layout.addWidget(score_table)
        if not score_list:
            score_layout.addWidget(QLabel("（暂无录取分数数据，请先采集）"))
        score_tab.setLayout(score_layout)
        tab_widget.addTab(score_tab, "黑龙江录取分数")

        layout.addWidget(tab_widget)
        self.setLayout(layout)

    def toggle_fav(self):
        is_fav = db.toggle_favorite("school", self.school_id)
        self.btn_fav.setText("取消收藏" if is_fav else "添加收藏")


class MajorDetailDialog(QDialog):
    def __init__(self, major_id, parent=None):
        super().__init__(parent)
        self.major_id = major_id
        self.setWindowTitle("专业详情")
        self.resize(700, 500)
        layout = QVBoxLayout()
        data = db.get_major_detail(major_id)
        if not data:
            layout.addWidget(QLabel("未找到该专业"))
            self.setLayout(layout)
            return
        info_layout = QGridLayout()
        fields = [
            ("专业名称", data.get("name", "")),
            ("专业代码", data.get("code", "")),
            ("修业年限", data.get("year", "")),
            ("授予学位", data.get("degree", "")),
            ("学科门类", data.get("category", "")),
            ("平均月薪", data.get("salary", "")),
            ("男生比例", f"{data.get('male_ratio', 0)*100:.1f}%"),
            ("女生比例", f"{data.get('female_ratio', 0)*100:.1f}%"),
        ]
        for i, (label, value) in enumerate(fields):
            info_layout.addWidget(QLabel(label + "："), i, 0)
            val_label = QLabel(value)
            val_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            info_layout.addWidget(val_label, i, 1)
        layout.addLayout(info_layout)
        self.btn_fav = QPushButton(
            "取消收藏" if db.is_favorite("major", major_id) else "添加收藏"
        )
        self.btn_fav.clicked.connect(self.toggle_fav)
        layout.addWidget(self.btn_fav)
        layout.addWidget(QLabel("开设院校："))
        school_table = QTableWidget()
        school_table.setColumnCount(4)
        school_table.setHorizontalHeaderLabels(["院校名称", "城市", "类型", "标签"])
        school_list = data.get("schools", [])
        school_table.setRowCount(len(school_list))
        for r, s in enumerate(school_list):
            school_table.setItem(r, 0, QTableWidgetItem(s.get("name", "")))
            school_table.setItem(r, 1, QTableWidgetItem(s.get("city", "")))
            school_table.setItem(r, 2, QTableWidgetItem(s.get("type", "")))
            school_table.setItem(r, 3, QTableWidgetItem(s.get("tags", "")))
        school_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(school_table)
        self.setLayout(layout)

    def toggle_fav(self):
        is_fav = db.toggle_favorite("major", self.major_id)
        self.btn_fav.setText("取消收藏" if is_fav else "添加收藏")


class HomeTab(QWidget):
    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        layout = QVBoxLayout()
        title = QLabel("高考院校专业查询工具")
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        layout.addSpacing(10)
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("输入院校或专业名称快速搜索...")
        self.search_input.returnPressed.connect(self.do_quick_search)
        self.btn_search = QPushButton("搜索")
        self.btn_search.clicked.connect(self.do_quick_search)
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.btn_search)
        layout.addLayout(search_layout)
        layout.addSpacing(10)
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        left_widget = QWidget()
        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("热门院校（TOP10）"))
        self.hot_school_list = QListWidget()
        self.hot_school_list.itemDoubleClicked.connect(self.on_hot_school_click)
        left_layout.addWidget(self.hot_school_list)
        left_widget.setLayout(left_layout)
        right_widget = QWidget()
        right_layout = QVBoxLayout()
        right_layout.addWidget(QLabel("高薪专业推荐（TOP8）"))
        self.hot_major_list = QListWidget()
        self.hot_major_list.itemDoubleClicked.connect(self.on_hot_major_click)
        right_layout.addWidget(self.hot_major_list)
        right_widget.setLayout(right_layout)
        content_splitter.addWidget(left_widget)
        content_splitter.addWidget(right_widget)
        layout.addWidget(content_splitter)
        self.setLayout(layout)
        self.load_hot_data()

    def load_hot_data(self):
        self.hot_school_list.clear()
        schools = db.get_hot_schools(10)
        for s in schools:
            item = QListWidgetItem(f"{s['name']}  ({s.get('city','')})")
            item.setData(Qt.ItemDataRole.UserRole, s["id"])
            self.hot_school_list.addItem(item)
        self.hot_major_list.clear()
        majors = db.get_hot_majors(8)
        for m in majors:
            item = QListWidgetItem(f"{m['name']}  - {m.get('salary','')}")
            item.setData(Qt.ItemDataRole.UserRole, m["id"])
            self.hot_major_list.addItem(item)

    def do_quick_search(self):
        kw = self.search_input.text().strip()
        if not kw:
            QMessageBox.information(self, "提示", "请输入搜索关键词")
            return
        if not self.parent_window:
            return
        schools = db.search_schools(keyword=kw)
        majors = db.search_majors(keyword=kw)
        parent = self.parent_window
        if schools and majors:
            result = QMessageBox.question(
                self, "搜索结果",
                f"找到 {len(schools)} 所院校、{len(majors)} 个专业。\n"
                "打开院校页面查看？",
                QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No |
                QMessageBox.StandardButton.Cancel
            )
            if result == QMessageBox.StandardButton.Yes:
                parent.tab_widget.setCurrentIndex(1)
                parent.tab_school.load_search(kw)
            elif result == QMessageBox.StandardButton.No:
                parent.tab_widget.setCurrentIndex(2)
                parent.tab_major.load_search(kw)
        elif schools:
            parent.tab_widget.setCurrentIndex(1)
            parent.tab_school.load_search(kw)
        elif majors:
            parent.tab_widget.setCurrentIndex(2)
            parent.tab_major.load_search(kw)
        else:
            QMessageBox.information(self, "搜索结果", "未找到匹配内容")

    def on_hot_school_click(self, item):
        school_id = item.data(Qt.ItemDataRole.UserRole)
        dlg = SchoolDetailDialog(school_id, self)
        dlg.exec()

    def on_hot_major_click(self, item):
        major_id = item.data(Qt.ItemDataRole.UserRole)
        dlg = MajorDetailDialog(major_id, self)
        dlg.exec()


class SchoolTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        search_layout = QHBoxLayout()
        self.edit_keyword = QLineEdit()
        self.edit_keyword.setPlaceholderText("输入学校名称/城市搜索")
        self.btn_search = QPushButton("查询")
        self.btn_search.clicked.connect(self.search)
        self.btn_crawl = QPushButton("更新数据")
        self.btn_crawl.clicked.connect(self.open_crawl)
        search_layout.addWidget(self.edit_keyword)
        search_layout.addWidget(self.btn_search)
        search_layout.addWidget(self.btn_crawl)
        layout.addLayout(search_layout)
        filter_box = QGroupBox("筛选条件")
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("标签："))
        self.cb_tag = QComboBox()
        self.cb_tag.addItems(["全部", "985", "211", "双一流", "C9", "国防七子", "建筑老八校"])
        filter_layout.addWidget(self.cb_tag)
        filter_layout.addWidget(QLabel("城市："))
        self.edit_city = QLineEdit()
        self.edit_city.setPlaceholderText("输入城市名")
        filter_layout.addWidget(self.edit_city)
        filter_layout.addWidget(QLabel("类型："))
        self.cb_type = QComboBox()
        self.cb_type.addItems(["全部", "综合类", "理工类", "师范类", "农林类", "医药类", "财经类", "政法类", "语言类", "军事类"])
        filter_layout.addWidget(self.cb_type)
        filter_box.setLayout(filter_layout)
        layout.addWidget(filter_box)
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(["ID", "校名", "城市", "层次", "类型", "办学性质", "主管单位", "标签"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.doubleClicked.connect(self.on_row_double_click)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        self.setLayout(layout)

    def open_crawl(self):
        dlg = DataCrawlDialog(self)
        dlg.exec()
        self.search()

    def search(self):
        kw = self.edit_keyword.text().strip()
        tag = self.cb_tag.currentText()
        city = self.edit_city.text().strip()
        type_ = self.cb_type.currentText()
        if tag == "全部":
            tag = ""
        if type_ == "全部":
            type_ = ""
        results = db.search_schools(keyword=kw, tag=tag, city=city, type_=type_)
        self.table.setRowCount(len(results))
        for r, row in enumerate(results):
            self.table.setItem(r, 0, QTableWidgetItem(str(row.get("id", ""))))
            self.table.setItem(r, 1, QTableWidgetItem(row.get("name", "")))
            self.table.setItem(r, 2, QTableWidgetItem(row.get("city", "")))
            self.table.setItem(r, 3, QTableWidgetItem(row.get("level", "")))
            self.table.setItem(r, 4, QTableWidgetItem(row.get("type", "")))
            self.table.setItem(r, 5, QTableWidgetItem(row.get("nature", "")))
            self.table.setItem(r, 6, QTableWidgetItem(row.get("belong", "")))
            self.table.setItem(r, 7, QTableWidgetItem(row.get("tags", "")))

    def load_search(self, keyword):
        self.edit_keyword.setText(keyword)
        self.search()

    def on_row_double_click(self, index):
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            school_id = int(item.text())
            dlg = SchoolDetailDialog(school_id, self)
            dlg.exec()


class MajorTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        search_layout = QHBoxLayout()
        self.edit_keyword = QLineEdit()
        self.edit_keyword.setPlaceholderText("输入专业名称/代码搜索")
        self.btn_search = QPushButton("查询")
        self.btn_search.clicked.connect(self.search)
        search_layout.addWidget(self.edit_keyword)
        search_layout.addWidget(self.btn_search)
        layout.addLayout(search_layout)
        filter_box = QGroupBox("筛选条件")
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("学科门类："))
        self.cb_category = QComboBox()
        self.cb_category.addItems(["全部", "工学", "理学", "医学", "经济学", "法学", "管理学", "文学", "教育学"])
        filter_layout.addWidget(self.cb_category)
        filter_layout.addWidget(QLabel("排序："))
        self.cb_sort = QComboBox()
        self.cb_sort.addItems(["名称升序", "名称降序", "薪资从高到低", "薪资从低到高"])
        filter_layout.addWidget(self.cb_sort)
        filter_box.setLayout(filter_layout)
        layout.addWidget(filter_box)
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "专业名称", "专业代码", "修业年限", "授予学位", "平均月薪"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.doubleClicked.connect(self.on_row_double_click)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        self.setLayout(layout)

    def search(self):
        kw = self.edit_keyword.text().strip()
        category = self.cb_category.currentText()
        sort_text = self.cb_sort.currentText()
        if category == "全部":
            category = ""
        sort_map = {
            "名称升序": ("name", "ASC"),
            "名称降序": ("name", "DESC"),
            "薪资从高到低": ("salary", "DESC"),
            "薪资从低到高": ("salary", "ASC"),
        }
        sort_by, sort_order = sort_map.get(sort_text, ("name", "ASC"))
        results = db.search_majors(keyword=kw, category=category, sort_by=sort_by, sort_order=sort_order)
        self.table.setRowCount(len(results))
        for r, row in enumerate(results):
            self.table.setItem(r, 0, QTableWidgetItem(str(row.get("id", ""))))
            self.table.setItem(r, 1, QTableWidgetItem(row.get("name", "")))
            self.table.setItem(r, 2, QTableWidgetItem(row.get("code", "")))
            self.table.setItem(r, 3, QTableWidgetItem(row.get("year", "")))
            self.table.setItem(r, 4, QTableWidgetItem(row.get("degree", "")))
            self.table.setItem(r, 5, QTableWidgetItem(row.get("salary", "")))

    def load_search(self, keyword):
        self.edit_keyword.setText(keyword)
        self.search()

    def on_row_double_click(self, index):
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            major_id = int(item.text())
            dlg = MajorDetailDialog(major_id, self)
            dlg.exec()


class FavoriteTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        layout.addWidget(QLabel("我的收藏"))
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        left_widget = QWidget()
        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("收藏的院校（双击查看详情）"))
        self.school_list = QListWidget()
        self.school_list.itemDoubleClicked.connect(self.on_school_click)
        left_layout.addWidget(self.school_list)
        left_widget.setLayout(left_layout)
        right_widget = QWidget()
        right_layout = QVBoxLayout()
        right_layout.addWidget(QLabel("收藏的专业（双击查看详情）"))
        self.major_list = QListWidget()
        self.major_list.itemDoubleClicked.connect(self.on_major_click)
        right_layout.addWidget(self.major_list)
        right_widget.setLayout(right_layout)
        content_splitter.addWidget(left_widget)
        content_splitter.addWidget(right_widget)
        layout.addWidget(content_splitter)
        self.btn_refresh = QPushButton("刷新列表")
        self.btn_refresh.clicked.connect(self.load_favorites)
        layout.addWidget(self.btn_refresh)
        self.setLayout(layout)

    def load_favorites(self):
        self.school_list.clear()
        self.major_list.clear()
        schools, majors = db.get_favorites()
        for s in schools:
            item = QListWidgetItem(f"{s['name']}  ({s.get('city','')})")
            item.setData(Qt.ItemDataRole.UserRole, s["id"])
            self.school_list.addItem(item)
        for m in majors:
            item = QListWidgetItem(f"{m['name']}  - {m.get('salary','')}")
            item.setData(Qt.ItemDataRole.UserRole, m["id"])
            self.major_list.addItem(item)

    def on_school_click(self, item):
        school_id = item.data(Qt.ItemDataRole.UserRole)
        dlg = SchoolDetailDialog(school_id, self)
        dlg.exec()
        self.load_favorites()

    def on_major_click(self, item):
        major_id = item.data(Qt.ItemDataRole.UserRole)
        dlg = MajorDetailDialog(major_id, self)
        dlg.exec()
        self.load_favorites()
