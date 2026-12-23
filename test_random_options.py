import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from batch_rng import MODES, random_integers
from matrix import Settings, Matrix


class RandomOptionTests(unittest.TestCase):
    def test_full_per_batch_in_all_modes(self):
        pool = {f"{i/100:.2f}" for i in range(-50, 51)}
        for mode in MODES:
            with self.subTest(mode=mode):
                s = Settings(low="-0.509", high=".501", decimals=2, rows=101, cols=1,
                             batches=3, repeat=1, mode=mode)
                with closing(Matrix.generate(s)) as m:
                    for b in range(3):
                        self.assertEqual({row[0] for row in m.iter_rows(b)}, pool)

    def test_no_duplicates_across_batches_and_pages(self):
        s = Settings(low=1, high=100000, rows=1250, cols=20, batches=4, repeat=2)
        with closing(Matrix.generate(s)) as m:
            values = [v for b in range(4) for row in m.iter_rows(b) for v in row]
            self.assertEqual(sorted(values), list(range(1,100001)))
            for k in (0,8192,65536,99999,1):
                self.assertEqual(m.cell(k//25000, k%25000//20, k%20), str(values[k]))

    def test_invalid_precision_and_capacity(self):
        for args in (dict(decimals=-1),dict(decimals=16),dict(low="0.011",high="0.019",decimals=2),
                     dict(low=0, high=1, decimals=2, rows=102, cols=1, repeat=1),
                     dict(low=0, high=1, decimals=2, rows=51, cols=1, batches=2, repeat=2)):
            with self.assertRaises(ValueError):
                Settings(**args)

    def test_decimal_bounds_and_fixed_digits(self):
        for low, high, d, expected in [("-1.209", "-1.199",2,"-1.20"),
                                       ("-.0001",".0001",3,"0.000"),
                                       ("1.2","1.20",2,"1.20"),
                                       ("0.000000000000001","0.000000000000001",15,"0.000000000000001")]:
            with closing(Matrix.generate(Settings(low=low,high=high,decimals=d,rows=2,cols=2))) as m:
                self.assertEqual(m.cell(0,0,0), expected)
                self.assertEqual(list(m.iter_rows(0)), [[expected]*2]*2)

    def test_excel_decimal_numbers_and_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/"精度.xlsx"
            for value, places, kind in (("1.20",2,"n"), ("-0.010",3,"n"),
                                         ("0.000000000000001",15,"n"),
                                         ("12345678901234.56",2,"s")):
                s = Settings(low=value, high=value, decimals=places, rows=1, cols=2, batches=2)
                with closing(Matrix.generate(s)) as m:
                    m.export(target, overwrite=True)
                with closing(load_workbook(target,read_only=True)) as book:
                    for sheet in book:
                        for cell in next(sheet.rows):
                            self.assertEqual(cell.data_type,kind)
                            if kind == "n":
                                self.assertEqual(cell.number_format, "0."+"0"*places)
                                self.assertEqual(format(cell.value, f".{places}f"),value)
                            else:
                                self.assertEqual(cell.value,value)

    def test_sparse_sampling_huge_range(self):
        data = list(random_integers(-10**90,10**90,1000,unique_group=1000))
        self.assertEqual(len(set(data)),1000)

    def test_rejection_and_group_reset(self):
        with patch("secrets.token_bytes", side_effect=[bytes([255,0,0,0,0,0]),bytes([0])]):
            self.assertEqual(list(random_integers(1,3,6,unique_group=3)), [1,3,2,1,3,2])

    def test_file_is_consumed_across_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"short.bin"
            source.write_bytes(b"\x00"*2)
            for mode in ("xor","add"):
                with self.assertRaisesRegex(ValueError, "数据不足"):
                    list(random_integers(0,1,4,mode=mode,sources=[source],unique_group=2))
