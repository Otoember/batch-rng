"""批量随机数生成器的 Windows 桌面入口。"""
import sys
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import (
    QAbstractTableModel, QModelIndex, Qt, QThread, Signal, QUrl,
    QStandardPaths, QSize, QEvent, QTranslator, QLibraryInfo
)
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut, QPainter
from PySide6.QtWidgets import (
    QApplication, QComboBox, QLineEdit, QMainWindow, QTableView, QWidget,
    QHeaderView, QProgressBar, QFileDialog, QMessageBox, QAbstractItemView,
    QStyledItemDelegate, QDialog, QTabWidget
)
from xlsxwriter.utility import xl_col_to_name
from matrix import Matrix, Settings, MODES, MAX_BATCHES, REPEATS
from design import icon, glyph, label, button, layout, frame, STYLE, BLUE, GRAY


class ModeHelp(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("随机模式说明")
        self.setFixedWidth(548)
        self.setStyleSheet("""
            QDialog, QTabWidget::pane {background:white; border:none;}
            QTabBar::tab {background:#f3f5fb;border-radius:7px;color:#56637b;
                          padding:8px 20px;margin-right:7px;font-size:13px;}
            QTabBar::tab:selected {background:#4b58d9;color:white;}
            QLabel#topic {color:#344387;font-size:14px;font-weight:600;}
            QLabel#intro {background:#eef1ff;color:#3d49aa;font-size:13px;
                          border-radius:7px;padding:10px 12px;}
        """)
        box = layout(self, True, (24, 20, 24, 20), 13)
        box.addWidget(label("随机数是怎么生成的？", "heading"))
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        box.addWidget(self.tabs)

        def page(title, intro, sections):
            panel = QWidget()
            content = layout(panel, True, (0,12,0,0), 12)
            banner = label(intro, "intro")
            banner.setWordWrap(True)
            content.addWidget(banner)
            for name, description in sections:
                group = layout(vertical=True, space=3)
                group.addWidget(label(name, "topic"))
                text = label(description, "status")
                text.setWordWrap(True)
                group.addWidget(text)
                content.addLayout(group)
            content.addStretch()
            self.tabs.addTab(panel, title)

        page("如何选择", "日常生成数据，推荐选「系统随机」。四种模式都支持小数和去重。", (
            ("系统随机", "直接使用操作系统提供的随机字节，不需要采样文件。适合批量生成测试数据、模拟数据或随机编号。"),
            ("XOR 联合模式", "将系统与 OpenSSL 的随机字节逐位异或。适合比较不同来源的数据按位混合后产生的结果。"),
            ("ADD 联合模式", "把同样的两路数据按块相加。加法会产生进位，适合与 XOR 的逐位运算做对比。"),
            ("SHAKE256 联合模式", "每次读取新的随机数据，用 SHAKE256 混合两路输入和可选的文件摘要。适合加入较短的采样文件。"),
            ("如何决定是否去重？", "模拟多次掷骰子时允许重复。抽取不同编号时选不重复。两种需求都可以用默认的系统随机模式。"),
        ))
        page("混合原理", "三种联合模式供实验使用。系统和 OpenSSL 可能依赖同一底层随机源，混合后不一定更安全。", (
            ("XOR  ·  逐位异或", "两位相同取 0，不同取 1。例如二进制 1010 与 1100 异或，结果是 0110。各位之间没有进位。"),
            ("ADD  ·  按块相加", "把每块看作一个无符号整数，相加后只保留原来的位数。例如用 1 个字节表示时，250 加 10 得 260，舍去溢出后得到 4。"),
            ("SHAKE256  ·  混合后输出", "程序先为每份采样文件计算 SHA3-256 摘要。每生成一块数据，再从系统和 OpenSSL 各取 32 字节，连同摘要一起交给 SHAKE256。"),
            ("采样文件怎么选？", "三种模式都可以不加文件。XOR 和 ADD 顺序读取等长数据，文件耗尽会报错。SHAKE256 每份文件至少 32 字节，只需完整读取一次。"),
        ))
        page("小数与去重", "本次生成的每一批对应一个 Excel 工作表。再次点击生成时，会重新抽取。", (
            ("范围和小数位数", "0 位生成整数。设为 2 位时，每隔 0.01 有一个可选值。0 到 1 包含 0.00 和 1.00，共 101 个值。上下限精度更高时，只选区间内符合精度的值。"),
            ("怎样让每个值机会相同？", "例如从 1 到 100 取整数，只接受随机字节中 0 到 199 的值，将其除以 100 取余再加 1。0 和 100 都对应 1，每个结果恰好有两个来源。200 到 255 会被舍弃并重抽。"),
            ("允许重复", "每次都从完整范围抽取。同一个数可能连续出现，出现重复是正常现象。"),
            ("每批内不重复  /  全部批次不重复", "抽中一个值后，就从该组的可选值中移除。例如生成 3 批、每批 50 个数。批内去重需要至少 50 个可选值，跨批去重则需要至少 150 个。"),
        ))
        ok = button("知道了", kind="primary")
        ok.clicked.connect(self.accept)
        box.addWidget(ok)


class Choice(QComboBox):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(38)
        self.setCursor(Qt.PointingHandCursor)
        self.setItemDelegate(QStyledItemDelegate(self))
        self.setMaxVisibleItems(10)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        icon("down").paint(painter, self.width()-28, (self.height()-16)//2, 16, 16)
        painter.end()

    def wheelEvent(self, event):
        event.ignore()


class Model(QAbstractTableModel):
    matrix = None
    batch = 0

    def show(self, matrix, batch=0):
        self.beginResetModel()
        self.matrix, self.batch = matrix, batch
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return self.matrix.settings.rows if self.matrix and not parent.isValid() else 0

    def columnCount(self, parent=QModelIndex()):
        return self.matrix.settings.cols if self.matrix and not parent.isValid() else 0

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not self.matrix:
            return None
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.matrix.cell(self.batch, index.row(), index.column())

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return xl_col_to_name(section) if orientation == Qt.Horizontal else str(section+1)


class Cancelled(Exception):
    pass


class Worker(QThread):
    changed = Signal(int)

    def __init__(self, action):
        super().__init__()
        self.action = action
        self.result = self.error = None
        self.percent = -1

    def update_progress(self, done, total):
        if self.isInterruptionRequested():
            raise Cancelled()
        value = min(99, 100 * done // total)
        if value != self.percent:
            self.percent = value
            self.changed.emit(value)

    def run(self):
        try:
            self.result = self.action(self.update_progress)
        except Exception as exc:
            self.error = exc


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("随机数生成器")
        self.setWindowIcon(icon("logo"))
        self.setMinimumSize(860, 632)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1100, screen.width()-40), min(700, screen.height()-64))
        self.model = Model(self)
        self.worker = None
        self.sources = ()
        self.fields = {}
        self.saved = None
        self.directory = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))
        self.closing = False
        root = frame("body")
        self.setCentralWidget(root)
        page = layout(root, True, space=0)
        header = frame("header")
        header.setFixedHeight(76)
        bar = layout(header, margins=(26, 0, 26, 0), space=12)
        bar.addWidget(glyph("logo", size=39))
        bar.addWidget(label("随机数生成器", "title"))
        bar.addStretch()
        self.copy_btn = button(" 复制本批", "copy")
        self.copy_btn.clicked.connect(self.copy_data)
        self.save_btn = button(" 导出 Excel", "excel", "export", "white")
        self.save_btn.clicked.connect(self.save_dialog)
        bar.addWidget(self.copy_btn)
        bar.addWidget(self.save_btn)
        page.addWidget(header)
        body = layout(margins=(24, 20, 24, 22), space=18)
        page.addLayout(body, 1)
        body.addWidget(self.settings_panel())
        body.addWidget(self.preview_panel(), 1)
        QShortcut(QKeySequence.Copy, self.table, activated=self.copy_data,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence.Save, self, activated=self.save_dialog)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.generate)
        self.reset()
        self.generate()

    def settings_panel(self):
        panel = frame("panel")
        panel.setFixedWidth(290)
        base = layout(panel, True, (21, 13, 21, 16), 7)
        self.settings_box = QWidget()
        box = layout(self.settings_box, True, space=7)
        base.addWidget(self.settings_box)
        head = layout()
        head.addWidget(glyph("sliders"))
        head.addWidget(label("生成设置", "heading"))
        head.addStretch()
        reset = button(" 重置", "reset", "flat", GRAY, 30)
        reset.setToolTip("恢复默认设置，保留当前预览")
        reset.clicked.connect(self.reset)
        head.addWidget(reset)
        box.addLayout(head)
        box.addSpacing(1)

        def field(key, name, stepper=False):
            block = layout(vertical=True, space=4)
            block.addWidget(label(name, "field"))
            row = layout(space=3)
            edit = QLineEdit()
            edit.setAccessibleName(name)
            edit.setFixedHeight(36)
            edit.setMinimumWidth(40)
            edit.setMaxLength(512)
            edit.textChanged.connect(self.edited)
            edit.returnPressed.connect(self.generate)
            self.fields[key] = edit
            if stepper:
                edit.setStyleSheet("padding:0 2px;")
                edit.setAlignment(Qt.AlignCenter)
                for delta, symbol in ((-1, "minus"), (1, "plus")):
                    btn = button("", symbol, "step", GRAY, 36)
                    btn.setAccessibleName("减少批次" if delta < 0 else "增加批次")
                    btn.setFixedWidth(30)
                    btn.setAutoRepeat(True)
                    btn.clicked.connect(lambda _, d=delta: self.step(d))
                    row.addWidget(btn)
                    if delta == -1:
                        row.addWidget(edit, 1)
            else:
                row.addWidget(edit)
            block.addLayout(row)
            return block

        for pair in ((("low", "最小值"), ("high", "最大值")),
                     (("rows", "行数"), ("cols", "列数"))):
            line = layout(space=14)
            for key, name in pair:
                line.addLayout(field(key, name), 1)
            box.addLayout(line)
        sizes = layout(space=14)
        sizes.addLayout(field("batches", "批次数", True), 1)
        sizes.addLayout(field("decimals", "小数位数"), 1)
        self.fields["decimals"].setToolTip("可填 0 至 15。0 生成整数，2 生成两位小数。")
        self.fields["batches"].setToolTip("每批导出为一张独立的工作表")
        box.addLayout(sizes)
        rule_row = layout()
        rule_row.addWidget(label("重复规则", "field"))
        self.repeat = Choice()
        self.repeat.setAccessibleName("重复规则")
        self.repeat.setFixedHeight(36)
        self.repeat.addItems(REPEATS)
        self.repeat.currentIndexChanged.connect(self.edited)
        rule_row.addWidget(self.repeat, 1)
        box.addSpacing(2)
        box.addLayout(rule_row)
        mode = layout(vertical=True, space=4)
        mode_title = layout()
        mode_title.addWidget(label("随机模式", "field"))
        mode_title.addStretch()
        self.mode_help = button(" 模式说明", "info", "link", BLUE, 21)
        self.mode_help.setIconSize(QSize(15, 15))
        self.mode_help.clicked.connect(lambda: ModeHelp(self).exec())
        mode_title.addWidget(self.mode_help)
        mode.addLayout(mode_title)
        self.mode = Choice()
        self.mode.setFixedHeight(36)
        self.mode.addItems(["系统随机（默认）", "XOR 联合模式", "ADD 联合模式", "SHAKE256 联合模式"])
        self.mode.currentIndexChanged.connect(self.change_mode)
        mode.addWidget(self.mode)
        box.addLayout(mode)
        self.files = button(" 添加采样文件（可选）", "folder", "link", BLUE, 26)
        self.files.clicked.connect(self.pick_sources)
        box.addWidget(self.files)
        self.files.hide()
        self.tip = label("", "hint")
        self.tip.setWordWrap(True)
        self.tip.setFixedWidth(244)
        box.addWidget(self.tip)
        base.addStretch(1)
        line = frame("rule")
        line.setFixedHeight(1)
        base.addWidget(line)
        total = layout()
        total.addWidget(label("预计生成", "field"))
        total.addStretch()
        self.total = label("", "count")
        total.addWidget(self.total)
        base.addLayout(total)
        self.go = button(" 生成随机数", "shuffle", "primary", "white", 44)
        self.go.setIconSize(QSize(20,20))
        self.go.setToolTip("按当前设置生成新数据  Ctrl + Enter")
        self.go.clicked.connect(self.generate)
        base.addWidget(self.go)
        return panel

    def preview_panel(self):
        panel = frame("panel")
        box = layout(panel, True, (1, 1, 1, 1), 0)
        head = layout(margins=(19, 14, 17, 14), space=9)
        head.addWidget(glyph("table"))
        head.addWidget(label("数据预览", "heading"))
        self.shape = label("", "badge")
        head.addWidget(self.shape)
        head.addStretch()
        self.prev = button("", "prev", "nav", GRAY, 32)
        self.next = button("", "next", "nav", GRAY, 32)
        self.prev.setToolTip("上一批")
        self.next.setToolTip("下一批")
        self.batch = Choice()
        self.batch.setFixedSize(116, 32)
        self.batch.currentIndexChanged.connect(self.select_batch)
        for btn, step in [(self.prev, -1), (self.next, 1)]:
            btn.setFixedWidth(32)
            btn.clicked.connect(lambda _, d=step: self.batch.setCurrentIndex(self.model.batch + d))
        for w in (self.prev, self.batch, self.next):
            head.addWidget(w)
        box.addLayout(head)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.ContiguousSelection)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.selectionModel().selectionChanged.connect(self.selection_changed)
        for header in (self.table.horizontalHeader(), self.table.verticalHeader()):
            header.setSectionResizeMode(QHeaderView.Fixed)
            header.setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setFixedHeight(33)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.viewport().installEventFilter(self)
        box.addWidget(self.table, 1)
        rule = frame("rule")
        rule.setFixedHeight(1)
        box.addWidget(rule)
        foot = layout(margins=(17, 8, 17, 8), space=7)
        self.dot = glyph("check", "#12805d", 17)
        self.status = label("", "status")
        self.progress = QProgressBar()
        self.progress.setFixedSize(135, 7)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.cancel = button("取消", kind="link", height=28)
        self.cancel.clicked.connect(self.request_stop)
        self.cancel.hide()
        self.open_btn = button("打开文件位置", kind="link", height=28)
        self.open_btn.clicked.connect(self.open_folder)
        self.open_btn.hide()
        self.summary = label("", "hint")
        self.summary.setFixedHeight(28)
        foot.addWidget(self.dot)
        foot.addWidget(self.status)
        foot.addStretch()
        for w in (self.progress, self.cancel, self.open_btn, self.summary):
            foot.addWidget(w)
        box.addLayout(foot)
        return panel

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and obj is self.table.viewport():
            self.fit_columns()
        return super().eventFilter(obj, event)

    def fit_columns(self):
        if not self.model.matrix:
            return
        s = self.model.matrix.settings
        width = max(66, 10*s.width + 24)
        header = self.table.horizontalHeader()
        available = self.table.viewport().width()
        if width * s.cols <= available:
            header.setSectionResizeMode(QHeaderView.Stretch)
        else:
            header.setSectionResizeMode(QHeaderView.Fixed)
            header.setDefaultSectionSize(width)

    def selection_changed(self):
        selected = self.table.selectionModel().hasSelection()
        self.copy_btn.setText(" 复制选区" if selected else " 复制本批")

    def step(self, amount):
        e = self.fields["batches"]
        try:
            value = int(e.text())
        except ValueError:
            value = 1
        e.setText(str(max(1, min(MAX_BATCHES, value + amount))))

    def reset(self):
        default = Settings()
        for name, edit in self.fields.items():
            edit.setText(str(getattr(default, name)))
        self.mode.setCurrentIndex(0)
        self.repeat.setCurrentIndex(0)
        self.change_mode()

    def change_mode(self):
        self.sources = ()
        self.files.setVisible(self.mode.currentIndex() != 0)
        self.files.setText(" 添加采样文件（可选）")
        self.files.setToolTip("联合模式用于实验。可选多个二进制采样文件。")
        self.edited()

    def pick_sources(self):
        if self.sources:
            self.change_mode()
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "选择采样文件", "", "所有文件 (*)")
        if paths:
            self.sources = tuple(paths)
            self.files.setText(f" 已选 {len(paths)} 个文件 · 清除")
            self.files.setToolTip("\n".join(paths))
            self.edited()

    def settings(self):
        values = {}
        for key, edit in self.fields.items():
            value = edit.text().strip().replace("−", "-").replace("－", "-")
            if key in ("low", "high"):
                values[key] = value
                continue
            digits = value[1:] if value.startswith(("-", "+")) else value
            if not digits.isdecimal():
                raise ValueError(f"请在“{edit.accessibleName()}”中输入整数")
            values[key] = int(value)
        return Settings(**values, mode=MODES[self.mode.currentIndex()], sources=self.sources,
                        repeat=self.repeat.currentIndex())

    def edited(self):
        try:
            s = self.settings()
            self.total.setText(f"{s.count:,} 个")
        except ValueError as exc:
            s = None
            self.total.setText("—")
            reason = str(exc).split("。")[0]
            self.tip.setToolTip(str(exc))
            self.tip.setStyleSheet("color:#ad5019;")
            self.tip.setText(reason if len(reason) < 38 else "当前范围无法满足生成设置")
            self.tip.show()
        else:
            self.tip.setToolTip("每批导出为一张独立的工作表")
            self.tip.setStyleSheet("")
            if s.group:
                scope = "每批" if s.repeat == 1 else "共"
                possible = f"{s.capacity:,}" if s.capacity <= 10**12 else "超过万亿"
                self.tip.setText(f"可选 {possible} 个，{scope}抽取 {s.group:,} 个")
            else:
                self.tip.setText("每批导出为一张独立的工作表")
            self.tip.setVisible(bool(s.group) or s.mode == "system")
        if self.model.matrix and not self.worker:
            if s != self.model.matrix.settings:
                self.message("设置已更改，导出仍使用当前预览", True)
            else:
                self.ready()

    def message(self, text, info=False):
        self.status.setText(text)
        self.status.setToolTip(text)
        self.dot.setPixmap(icon("info" if info else "check", BLUE if info else "#12805d")
                           .pixmap(QSize(17,17)))
        self.open_btn.hide()
        self.summary.setVisible(not info and self.worker is None)

    def ready(self):
        s = self.model.matrix.settings
        self.message(f"已生成 {s.batches} 批，共 {s.count:,} 个数")
        precision = f"{s.decimals} 位小数" if s.decimals else "整数"
        if not s.decimals and s.width <= 7:
            precision = f"范围 {s.first} 至 {s.last}"
        self.summary.setText(f"{precision}   ·   {REPEATS[s.repeat]}")
        self.summary.setToolTip(f"范围 {s.low:f} 至 {s.high:f}。超出 Excel 数值精度时按文本保存。")

    def select_batch(self, index):
        if not self.model.matrix or index < 0:
            return
        s = self.model.matrix.settings
        self.model.show(self.model.matrix, index)
        self.prev.setEnabled(index > 0)
        self.next.setEnabled(index < s.batches-1)
        self.table.scrollToTop()
        self.table.horizontalScrollBar().setValue(0)
        self.table.verticalHeader().setFixedWidth(max(45, len(str(s.rows))*9 + 16))
        self.fit_columns()
        self.selection_changed()

    def generate(self):
        if self.worker:
            return
        try:
            s = self.settings()
        except ValueError as exc:
            QMessageBox.warning(self, "请检查生成设置", str(exc))
            return
        memory = "不重复抽样需要额外内存。\n" if s.group else ""
        if (s.count > 10_000_000 or s.group > 2_000_000) and QMessageBox.question(
            self, "确认批量生成", f"共 {s.count:,} 个数，缓存约需 {s.count*s.width/1024**2:,.1f} MB。\n"
            f"{memory}生成和导出可能需要较长时间，继续吗？"
        ) != QMessageBox.Yes:
            return
        self.start("生成", lambda progress: Matrix.generate(s, progress))

    def save_dialog(self):
        if self.worker or not self.model.matrix:
            return
        data = self.model.matrix
        try:
            same = self.settings() == data.settings
        except ValueError:
            same = False
        if not same and QMessageBox.question(
            self, "导出当前预览", "新设置尚未生成，是否仍导出当前预览的全部批次？"
        ) != QMessageBox.Yes:
            return
        name = datetime.now().strftime("随机数_%Y%m%d_%H%M%S.xlsx")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出全部批次", str(self.directory / name), "Excel 工作簿 (*.xlsx)",
            options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        target = Path(path)
        exists = target.exists()
        if exists and QMessageBox.question(
            self, "确认替换", f"文件“{target.name}”已存在，是否替换？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        ) != QMessageBox.Yes:
            return
        self.start("导出", lambda progress: data.export(target, progress, exists))

    def start(self, what, action):
        self.what = what
        self.worker = Worker(action)
        self.worker.changed.connect(self.on_progress)
        self.worker.finished.connect(self.finished)
        self.toggle_busy(True)
        self.on_progress(0)
        self.worker.start()

    def toggle_busy(self, busy):
        for item in (self.go, self.settings_box, self.copy_btn, self.save_btn):
            item.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.cancel.setVisible(busy)
        self.cancel.setEnabled(busy)
        self.cancel.setText("取消")

    def on_progress(self, percent):
        self.progress.setValue(percent)
        self.message(f"正在{self.what}  {percent}%", True)

    def request_stop(self):
        if self.worker:
            self.worker.requestInterruption()
            self.cancel.setEnabled(False)
            self.cancel.setText("取消中…")

    def finished(self):
        worker = self.worker
        self.worker = None
        self.toggle_busy(False)
        worker.deleteLater()
        if isinstance(worker.error, Cancelled):
            self.message(f"已取消{self.what}", True)
        elif worker.error is not None:
            msg = str(worker.error)
            if isinstance(worker.error, PermissionError):
                msg = "文件可能正被占用或没有写入权限，请关闭工作簿或更换保存位置。"
            self.message(f"{self.what}失败", True)
            if not self.closing:
                QMessageBox.warning(self, self.what + "失败", msg)
        elif isinstance(worker.result, Matrix):
            old = self.model.matrix
            data = worker.result
            s = data.settings
            self.model.show(data)
            self.batch.blockSignals(True)
            self.batch.clear()
            self.batch.addItems([f"第 {i+1} 批" for i in range(s.batches)])
            self.batch.blockSignals(False)
            self.select_batch(0)
            self.shape.setText(f"{s.rows:,} 行 × {s.cols:,} 列")
            if old:
                old.close()
            self.ready()
        else:
            self.saved = worker.result
            self.directory = self.saved.parent
            self.message(f"已导出 {self.model.matrix.settings.batches} 个工作表")
            self.status.setToolTip(str(self.saved))
            self.summary.hide()
            self.open_btn.show()
        if not self.model.matrix:
            self.copy_btn.setEnabled(False)
            self.save_btn.setEnabled(False)
        if self.closing:
            self.close()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.directory)))

    def copy_data(self):
        if self.worker or not self.model.matrix:
            return
        m = self.model
        top = left = 0
        bottom, right = m.rowCount(), m.columnCount()
        selection = self.table.selectionModel().selection()
        if selection:
            rect = selection.first()
            top, left, bottom, right = rect.top(), rect.left(), rect.bottom()+1, rect.right()+1
        count = (bottom-top) * (right-left)
        if count > 200000:
            self.message("一次最多复制 20 万个数，请缩小选区或导出 Excel", True)
            return
        rows = m.matrix.iter_rows(m.batch, top, left, bottom, right)
        QApplication.clipboard().setText("\n".join("\t".join(map(str, row)) for row in rows))
        self.message(f"已复制 {count:,} 个数")

    def closeEvent(self, event):
        if self.worker:
            self.closing = True
            self.request_stop()
            event.ignore()
        else:
            if self.model.matrix:
                matrix = self.model.matrix
                self.model.show(None)
                matrix.close()
            event.accept()


def main():
    app = QApplication(sys.argv)
    translation = QTranslator(app)
    if translation.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translation)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setApplicationName("随机数生成器")
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
