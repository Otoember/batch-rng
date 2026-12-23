import unittest
import tempfile
from time import monotonic
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt, QItemSelection, QItemSelectionModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from openpyxl import load_workbook
from app import Window, STYLE


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.win = Window()
        self.win.setAttribute(Qt.WA_DontShowOnScreen)
        self.win.show()
        self.addCleanup(self.win.close)
        self.wait_for_worker()

    def wait_for_worker(self):
        deadline = monotonic() + 12
        while self.win.worker:
            self.assertLess(monotonic(), deadline)
            QTest.qWait(10)
        self.app.processEvents()

    def test_generate_navigate_copy_and_save(self):
        w = self.win
        for key, value in dict(rows=17, cols=6, low=-10, high=10, batches=3).items():
            w.fields[key].setText(str(value))
        w.go.click()
        self.wait_for_worker()
        self.assertEqual(w.model.matrix.settings.count, 306)
        self.assertEqual(w.batch.count(), 3)
        w.next.click()
        self.assertEqual(w.model.batch, 1)
        w.table.selectionModel().select(
            QItemSelection(w.model.index(1, 2), w.model.index(3, 4)), QItemSelectionModel.ClearAndSelect)
        with patch("app.QApplication.clipboard") as clipboard:
            w.copy_btn.click()
            expected = "\n".join("\t".join(w.model.matrix.cell(1,r,c)
                                           for c in range(2,5)) for r in range(1,4))
            clipboard.return_value.setText.assert_called_once_with(expected)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "测试.xlsx"
            with patch("app.QFileDialog.getSaveFileName", return_value=(str(path), "")):
                w.save_btn.click()
                self.wait_for_worker()
            self.assertEqual(w.saved, path)
            book = load_workbook(path, read_only=True)
            try:
                self.assertEqual(len(book.worksheets), 3)
                for i, worksheet in enumerate(book):
                    self.assertEqual(list(worksheet.values), list(map(tuple, w.model.matrix.iter_rows(i))))
            finally:
                book.close()
        w.prev.click()
        self.assertEqual(w.model.batch, 0)

    def test_cancel_and_invalid(self):
        w = self.win
        previous = w.model.matrix
        w.fields["cols"].setText("0")
        with patch("app.QMessageBox.warning") as dialog:
            w.go.click()
            dialog.assert_called_once()
        w.fields["cols"].setText("10")
        w.fields["rows"].setText("500000")
        w.go.click()
        w.cancel.click()
        self.wait_for_worker()
        self.assertIs(w.model.matrix, previous)
        self.assertTrue(w.save_btn.isEnabled())

    def test_decimals_copy_and_reset(self):
        w = self.win
        for key, value in dict(rows=1, cols=2, low="-1.20", high="-1.19", decimals=2).items():
            w.fields[key].setText(str(value))
        w.repeat.setCurrentIndex(2)
        w.go.click()
        self.wait_for_worker()
        with patch("app.QApplication.clipboard") as clipboard:
            w.copy_btn.click()
            text = clipboard.return_value.setText.call_args.args[0]
            self.assertEqual(set(text.split("\t")), {"-1.20","-1.19"})
        w.reset()
        self.assertEqual(w.settings().decimals, 0)
        self.assertEqual(w.settings().repeat, 0)
        self.assertEqual(w.model.matrix.settings.repeat, 2)
