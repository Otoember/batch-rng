import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
from matrix import Matrix, Settings, MAX_ROWS, MAX_COLS, MAX_BATCHES


class MatrixTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "验证导出.xlsx"

    def build(self, **options):
        matrix = Matrix.generate(Settings(**options))
        self.addCleanup(matrix.close)
        return matrix

    def test_all_sheets_match_preview(self):
        matrix = self.build(low=-300, high=100, batches=3, rows=125, cols=31)
        with patch("matrix.random_integers", side_effect=AssertionError("重新取数")):
            matrix.export(self.path)
        book = load_workbook(self.path, read_only=True)
        self.addCleanup(book.close)
        self.assertEqual(book.sheetnames, ["第 1 批", "第 2 批", "第 3 批"])
        for b, sheet in enumerate(book):
            self.assertEqual((sheet.max_row, sheet.max_column), (125, 31))
            for i, row in enumerate(sheet.values):
                self.assertEqual(list(row), [int(matrix.cell(b, i, j)) for j in range(31)])
                self.assertTrue(all(-300 <= n <= 100 for n in row))

    def test_number_precision(self):
        values = [-10**15, 10**15-1, 10**15, 0, -(10**70)]
        with patch("matrix.random_integers", return_value=(n for n in values)):
            data = self.build(rows=1, cols=5, low=min(values), high=max(values))
        data.export(self.path)
        book = load_workbook(self.path, read_only=True)
        self.addCleanup(book.close)
        row = next(book.active.rows)
        self.assertEqual([cell.data_type for cell in row], ["s","n","s","n","s"])
        self.assertEqual([int(cell.value) for cell in row], values)

    def test_limits(self):
        Settings(rows=MAX_ROWS, cols=MAX_COLS, batches=MAX_BATCHES)
        for values in (dict(rows=0), dict(cols=-1), dict(batches=0),
                       dict(rows=MAX_ROWS+1), dict(cols=MAX_COLS+1),
                       dict(batches=MAX_BATCHES+1), dict(low=10, high=1)):
            with self.assertRaises(ValueError):
                Settings(**values)

    def test_rectangle(self):
        with patch("matrix.random_integers", return_value=(n for n in range(24))):
            matrix = self.build(rows=3, cols=4, batches=2)
        self.assertEqual(list(matrix.iter_rows(1, 1, 1, 3, 3)), [[17,18],[21,22]])

    def test_cancel_and_existing_target(self):
        matrix = self.build(rows=5, batches=3)
        self.path.write_bytes(b"original")
        def cancel(done, total):
            if done >= 6:
                raise InterruptedError()
        with self.assertRaises(FileExistsError):
            matrix.export(self.path)
        with self.assertRaises(InterruptedError):
            matrix.export(self.path, cancel, overwrite=True)
        self.assertEqual(self.path.read_bytes(), b"original")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        matrix.export(self.path, overwrite=True)
        self.assertTrue(self.path.read_bytes().startswith(b"PK"))

    def test_large_generation_and_close(self):
        matrix = self.build(rows=100000, cols=10, low=-1, high=-1)
        self.assertEqual(matrix.cell(0, 99999, 9), "-1")
        self.assertEqual(matrix.cell(0, 0, 0), "-1")
        matrix.close()
        self.assertFalse(matrix.path.exists())


if __name__ == "__main__":
    unittest.main()
