"""适用于预览、复制与 Excel 导出的同一份批量数据。"""
from contextlib import closing
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil

import xlsxwriter
from batch_rng import random_integers, MODES

MAX_ROWS, MAX_COLS = 1_048_576, 16_384
MAX_BATCHES = 999
PRECISION = 10**15
MAX_DECIMALS = 15
REPEATS = ("允许重复", "每批内不重复", "全部批次不重复")


def bound(value):
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("请输入有效的最小值和最大值")
        return value
    text = str(value).strip().replace("．", ".")
    digits = text[1:] if text.startswith(("+", "-")) else text
    if not digits.replace(".", "", 1).isdecimal():
        raise ValueError("最小值和最大值应为整数或小数")
    return Decimal(text)


def fixed(tick, places):
    """把整数刻度直接转换成十进制文本，保留末尾的零。"""
    if not places:
        return str(tick)
    digits = str(abs(tick)).zfill(places+1)
    return ("-" if tick < 0 else "") + digits[:-places] + "." + digits[-places:]


@dataclass(frozen=True)
class Settings:
    low: Decimal = Decimal(1)
    high: Decimal = Decimal(100)
    rows: int = 100
    cols: int = 8
    batches: int = 1
    mode: str = "system"
    sources: tuple = ()
    decimals: int = 0
    repeat: int = 0
    first: int = field(init=False)
    last: int = field(init=False)
    width: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "low", bound(self.low))
        object.__setattr__(self, "high", bound(self.high))
        if self.low > self.high:
            raise ValueError("最小值不能大于最大值")
        if max(self.low.adjusted(), self.high.adjusted()) >= 100:
            raise ValueError("整数部分最多支持 100 位数字")
        if not isinstance(self.decimals, int) or not 0 <= self.decimals <= MAX_DECIMALS:
            raise ValueError(f"小数位数应为 0 到 {MAX_DECIMALS} 之间的整数")
        if not isinstance(self.repeat, int) or self.repeat not in range(len(REPEATS)):
            raise ValueError("请选择重复规则")
        # 向区间内部取整。用精确分数避免浮点运算或 Decimal 上下文截断端点。
        scale = 10 ** self.decimals
        lo, ld = self.low.as_integer_ratio()
        hi, hd = self.high.as_integer_ratio()
        object.__setattr__(self, "first", -((-lo * scale) // ld))
        object.__setattr__(self, "last", (hi * scale) // hd)
        if self.first > self.last:
            raise ValueError("范围内没有符合精度的数，请增加小数位数或扩大范围")
        object.__setattr__(self, "width", max(len(fixed(n, self.decimals))
                                              for n in (self.first, self.last)))
        for number, name, limit in ((self.rows, "行数", MAX_ROWS),
                                    (self.cols, "列数", MAX_COLS),
                                    (self.batches, "批次数", MAX_BATCHES)):
            if not 1 <= number <= limit:
                raise ValueError(f"{name}应为 1 到 {limit:,} 之间的整数")
        if self.mode not in MODES:
            raise ValueError("请选择随机模式")
        if self.group > self.capacity:
            raise ValueError(f"需要 {self.group:,} 个不同的数，只有 {self.capacity:,} 个可选。"
                             "请增加小数位数、扩大范围或减少生成数量。")

    @property
    def count(self):
        return self.rows * self.cols * self.batches

    @property
    def group(self):
        return (0, self.rows * self.cols, self.count)[self.repeat]

    @property
    def capacity(self):
        return self.last - self.first + 1


def idle(done, total):
    pass


class Matrix:
    """等宽十进制缓存支持随机定位。导出单独打开只读句柄，避免影响界面滚动。"""
    def __init__(self, settings):
        self.settings = settings
        self.folder = TemporaryDirectory(prefix="batch_rng_")
        self.path = Path(self.folder.name) / "values"
        self.reader = None
        self.page = b""
        self.first = -1

    def close(self):
        if self.reader:
            self.reader.close()
        self.folder.cleanup()

    @classmethod
    def generate(cls, s, progress=idle):
        result = cls(s)
        try:
            if s.width * s.count > shutil.disk_usage(result.folder.name).free:
                raise ValueError("临时磁盘空间不足，请减少行列数或批次数")
            values = random_integers(s.first, s.last, s.count, mode=s.mode,
                                     sources=s.sources, unique_group=s.group)
            with result.path.open("wb") as output, closing(values):
                step = min(32768, 1048576 // s.width)
                for start in range(0, s.count, step):
                    stop = min(start + step, s.count)
                    chunk = "".join(fixed(n, s.decimals).rjust(s.width)
                                    for n in islice(values, stop - start))
                    if len(chunk) != (stop - start) * s.width:
                        raise RuntimeError("生成数量异常，请重新生成")
                    output.write(chunk.encode("ascii"))
                    progress(stop, s.count)
            result.reader = result.path.open("rb")
            return result
        except BaseException:
            result.close()
            raise

    def cell(self, batch, row, col):
        s = self.settings
        index = (batch * s.rows + row) * s.cols + col
        offset = (index - self.first) * s.width
        if self.first < 0 or offset < 0 or offset >= len(self.page):
            self.first = index // 8192 * 8192
            self.reader.seek(self.first * s.width)
            self.page = self.reader.read(8192 * s.width)
            offset = (index - self.first) * s.width
        return self.page[offset:offset + s.width].lstrip().decode("ascii")

    def iter_rows(self, batch, top=0, left=0, bottom=None, right=None):
        s = self.settings
        bottom = s.rows if bottom is None else bottom
        right = s.cols if right is None else right
        size = (right - left) * s.width
        with self.path.open("rb") as source:
            source.seek(((batch * s.rows + top) * s.cols + left) * s.width)
            for row in range(top, bottom):
                data = source.read(size)
                if len(data) != size:
                    raise OSError("生成数据不完整，请重新生成")
                if s.decimals:
                    yield [data[i:i+s.width].lstrip().decode("ascii") for i in range(0, size, s.width)]
                else:
                    yield [int(data[i:i+s.width]) for i in range(0, size, s.width)]
                if right - left != s.cols:
                    source.seek(s.cols * s.width - size, os.SEEK_CUR)

    def export(self, target, progress=idle, overwrite=False):
        target = Path(target).absolute()
        if target.suffix.lower() != ".xlsx":
            raise ValueError("请使用 .xlsx 扩展名")
        if target.exists() and not overwrite:
            raise FileExistsError("文件已存在，请换一个文件名")
        s = self.settings
        # 同盘暂存，取消、磁盘空间不足或文件被占用时保留原文件。
        with TemporaryDirectory(dir=target.parent, prefix=".rng-") as tmp:
            temp = Path(tmp) / "data.xlsx"
            options = {"constant_memory": True, "tmpdir": tmp, "use_zip64": True}
            total = s.rows * s.batches
            with xlsxwriter.Workbook(str(temp), options) as book:
                fmt = "0" + ("." + "0"*s.decimals if s.decimals else "")
                normal = book.add_format({"align": "center", "num_format": fmt})
                exact = book.add_format({"align": "center", "num_format": "@"})
                for b in range(s.batches):
                    sheet = book.add_worksheet(f"第 {b+1} 批")
                    sheet.set_column(0, s.cols-1, max(11, s.width + 3))
                    sheet.set_tab_color("#4F61DB")
                    for row, values in enumerate(self.iter_rows(b)):
                        for col, n in enumerate(values):
                            number = Decimal(n) if s.decimals else n
                            safe = -PRECISION < number < PRECISION
                            if s.decimals and safe:
                                digits = n.replace(".", "").lstrip("-0").rstrip("0")
                                safe = len(digits) <= 15
                            if safe:
                                sheet.write_number(row, col, number, normal)
                            else:
                                sheet.write_string(row, col, str(n), exact)
                        if row % max(1, 4096 // s.cols) == 0 or row == s.rows-1:
                            progress(b * s.rows + row + 1, total)
            progress(total, total)
            if overwrite:
                os.replace(temp, target)
            elif os.name == "nt":
                os.rename(temp, target)
            else:
                os.link(temp, target)
        return target
