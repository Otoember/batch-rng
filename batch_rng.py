"""批量生成闭区间随机整数。Python 3.8+，仅用标准库。
默认 system，实验性联合模式可选 xor、add、shake256。用 --help 查看参数。
"""
import argparse
import hashlib
import os
import secrets
from contextlib import ExitStack
from pathlib import Path

MODES = ("system", "xor", "add", "shake256")
BLOCK = 65536


def openssl_bytes(n):
    try:
        import ssl
        data = ssl.RAND_bytes(n)
    except (ImportError, AttributeError, OSError, NotImplementedError) as exc:
        raise RuntimeError("OpenSSL 随机源不可用，已停止生成") from exc
    if len(data) != n:
        raise RuntimeError("OpenSSL 返回长度异常")
    return data


def file_digest(stream):
    """流式读取有限文件，固定长度摘要保留各文件的边界。"""
    digest = hashlib.sha3_256()
    size = 0
    for part in iter(lambda: stream.read(BLOCK), b""):
        digest.update(part)
        size += len(part)
    if size < 32:
        raise ValueError(f"{stream.name} 少于 32 字节，不满足本模式的输入要求")
    return digest.digest()


def make_reader(mode, files):
    if mode not in MODES:
        raise ValueError("未知模式")
    if mode == "system":
        if files:
            raise ValueError("system 不使用附加文件，请显式选择联合模式")
        return secrets.token_bytes

    if mode == "shake256":
        # 每批有新鲜的系统和 OpenSSL 输入。文件摘要只作补充，不充当唯一种子。
        prefix = hashlib.shake_256(b"batch_rng/shake256/v1\x00")
        for stream in files:
            prefix.update(file_digest(stream))

        def shake_block(n):
            state = prefix.copy()
            state.update(secrets.token_bytes(32))
            state.update(openssl_bytes(32))
            return state.digest(n)
        return shake_block

    def combine_block(n):
        value = int.from_bytes(secrets.token_bytes(n), "big")

        def merge(current, data):
            other = int.from_bytes(data, "big")
            if mode == "xor":
                return current ^ other
            # 把整块视为大端无符号整数，丢弃最高位溢出。
            return (current + other) & ((1 << (8 * n)) - 1)

        value = merge(value, openssl_bytes(n))
        for stream in files:
            data = stream.read(n)
            if len(data) != n:
                raise ValueError(f"{stream.name} 数据不足，未循环使用。短文件可选 shake256")
            value = merge(value, data)
        return value.to_bytes(n, "big")
    return combine_block


def random_integers(low, high, count, *, mode="system", sources=(), unique_group=0):
    """生成闭区间整数。unique_group 为零时允许重复，否则每组内不重复。"""
    if low > high or count < 0:
        raise ValueError("下限不能大于上限，数量不能为负")
    span = high - low + 1
    if not isinstance(unique_group, int) or not 0 <= unique_group <= span:
        raise ValueError("每组不重复的数量不能超过可选值数量")
    remaining = span
    swaps = {}
    width = max(1, ((span - 1).bit_length() + 7) // 8)
    space = 1 << (8 * width)
    limit = space - space % span
    batch = max(1, BLOCK // width)
    with ExitStack() as stack:
        files = []
        for source in sources:
            path = Path(source)
            if not path.is_file():
                raise ValueError(f"需要普通二进制文件，无法使用 {path}")
            if any(path.samefile(f.name) for f in files):
                raise ValueError(f"重复的附加文件 {path}")
            files.append(stack.enter_context(path.open("rb")))
        read = make_reader(mode, files)
        while count:
            n = min(count, batch) * width
            data = read(n)
            if len(data) != n:
                raise RuntimeError("随机源返回长度异常")
            # 常见的小范围直接遍历字节，避免每个候选值都切片并转换。
            candidates = data if width == 1 else (
                int.from_bytes(data[offset:offset + width], "big")
                for offset in range(0, n, width)
            )
            if unique_group:
                # 稀疏 Fisher-Yates。只保存移动过的位置，每次从剩余位置中等概率抽取。
                # 各组共享同一个文件读取器，组间不重读采样文件。
                for x in candidates:
                    if x >= space - space % remaining:
                        continue
                    pos = x % remaining
                    remaining -= 1
                    value = swaps.pop(pos, pos)
                    if pos != remaining:
                        swaps[pos] = swaps.pop(remaining, remaining)
                    if span - remaining == unique_group:
                        swaps.clear()
                        remaining = span
                    count -= 1
                    yield low + value
                continue
            for x in candidates:
                # 拒绝不完整的尾段，避免取模偏差。
                if x < limit:
                    yield low + x % span
                    count -= 1


def save_numbers(path, low, high, count, **options):
    """只新建文件。如果生成中断，清理本次未完成的结果。"""
    path = Path(path)
    values = random_integers(low, high, count, **options)
    output = open(path, "x", encoding="ascii",
                       opener=lambda p, flags: os.open(p, flags, 0o600))
    try:
        with output:
            for value in values:
                output.write(f"{value}\n")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        values.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--low", type=int, default=1, help="下限（含），默认 1")
    parser.add_argument("--high", type=int, default=100, help="上限（含），默认 100")
    parser.add_argument("--count", type=int, default=100000, help="生成数量，默认 100000")
    parser.add_argument("--out", type=Path, default=Path("numbers.txt"), help="新文件路径")
    parser.add_argument("--mode", choices=MODES, default="system",
                        help="默认 system。联合模式均使用系统和 OpenSSL 随机源")
    parser.add_argument("--source", type=Path, action="append", default=[],
                        help="可重复指定附加二进制文件。shake256 每份至少 32 字节，xor/add 按实际用量读取")
    args = parser.parse_args()
    if args.low > args.high or args.count < 1:
        parser.error("下限不能大于上限，数量必须是正整数")
    try:
        save_numbers(args.out, args.low, args.high, args.count,
                     mode=args.mode, sources=args.source)
    except FileExistsError:
        parser.error("输出文件已存在，请用 --out 指定新的文件名")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(f"生成失败，{exc}")
    print(f"{args.mode} 模式已生成 {args.count} 个整数，保存到 {args.out.resolve()}")


if __name__ == "__main__":
    main()
