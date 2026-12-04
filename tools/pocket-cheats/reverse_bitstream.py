#!/usr/bin/env python3
"""把 Quartus 生成的 .rbf 转成 Pocket 用的 .rev（每个字节的位顺序反转）。

用法: python reverse_bitstream.py nes_pocket.rbf nes.rev
"""
import sys

TABLE = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))

data = open(sys.argv[1], "rb").read()
open(sys.argv[2], "wb").write(data.translate(TABLE))
print(f"{sys.argv[2]}: {len(data)} bytes")
