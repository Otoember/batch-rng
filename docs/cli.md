# 批量随机数生成器

Python 3.8 及以上版本。只用标准库。输出为十进制文本，每行一个整数，包含上下限，允许重复。默认生成 10 万个 1 到 100 的整数。联合模式需要 Python 自带的 ssl 模块。

## 快速运行

在解压目录中打开 PowerShell 或终端，选择一行运行。Windows 也可把 python 换成 py。

```powershell
python batch_rng.py
python batch_rng.py --mode xor --low 1 --high 100 --count 1000000 --out xor.txt
python batch_rng.py --mode add --low 0 --high 255 --count 10000 --out add.txt
python batch_rng.py --mode shake256 --low 0 --high 999999 --count 1000000 --out mix.txt
python batch_rng.py --help
python -m unittest -v test_batch_rng
```

输出只允许写入新文件。若文件已存在，换一个 --out 文件名。生成过程中遇到读写错误或正常的键盘中断时，程序会尝试删除本次未完成的文件。断电或强制结束进程可能留下部分输出。

## 选择混合方式

| 模式 | 每批的处理方式 | 外部文件 |
| --- | --- | --- |
| system | 直接获取系统安全随机字节，默认选项 | 不接受 |
| xor | 系统随机字节、OpenSSL 随机字节和附加数据逐位异或 | 可选，每个文件按批读取等长数据 |
| add | 各块视为大端整数相加，保留最低的 8n 位，n 是该批字节数 | 可选，读取规则同 xor |
| shake256 | 每批从系统和 OpenSSL 各取新的 32 字节，连同固定版本标识及可选的各文件 SHA3-256 摘要交给 SHAKE256 输出所需字节 | 可选，每个文件至少 32 字节，完整读取一次 |

所有模式最后都使用拒绝采样。以 1 到 100 为例，每个候选值占 1 字节，接受 0 到 199，舍弃 200 到 255，再对 100 取余并加 1。这样每个结果都有两个等概率的候选值。

## 加入硬件采样文件

准备好其他设备采集的二进制文件，再运行下面的示例。文件名可替换，只有一份文件时可省略第二个 --source。

```powershell
python batch_rng.py --mode shake256 --source board1.bin --source board2.bin --count 1000000 --out boards.txt
```

xor 和 add 模式在一次运行内顺序读取，不会自动循环或降级。生成 100 万个 1 到 100 的数，每个附加文件平均消耗 128 万字节，实际用量会波动。文件耗尽时程序报错。下次启动会从头读取，若需要新的采样数据应更换文件。shake256 适合短输入。32 字节是程序设定的长度下限，无法证明文件拥有多少熵。程序不负责采集或认证硬件数据。

## 作为 Python 模块

```python
from batch_rng import random_integers

for number in random_integers(1, 100, 10, mode="xor"):
    print(number)
```

## 安全边界

- 三种联合模式供对比实验使用，未经独立安全审计。OpenSSL 默认也依赖操作系统提供种子，两个接口可能共享底层熵源。混合方式的数量不能直接换算为安全强度。
- 安全凭据优先使用标准库 secrets 的专用接口。明文输出和原始采样文件要妥善保管，不要提交到公开仓库。
- 单元测试验证输入组合、范围映射和错误处理。它们不能证明不可预测性或抽奖公平性。
- 参考 [Python secrets](https://docs.python.org/3/library/secrets.html)、[OpenSSL RAND](https://docs.openssl.org/3.5/man7/RAND/)、[Python hashlib](https://docs.python.org/3/library/hashlib.html)。
