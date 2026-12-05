# openfpga-genesis — Cheats mod / 金手指修改版

> **This is NOT the original core.** It is a modified version of
> [openfpga-genesis](https://github.com/ericlewis/openfpga-genesis) by **Eric Lewis (ericlewis)**, with MiSTer-style cheat code support added.
> All credit for the core itself goes to the original author(s) and the MiSTer project.
> I (yaoese) only added the cheat feature. License: the same terms as the original project (the original repository has no license file; the MiSTer code it is based on is GPL).
>
> **这不是原版核心。** 这是 **Eric Lewis (ericlewis)** 的 [openfpga-genesis](https://github.com/ericlewis/openfpga-genesis) 的修改版，只加了类似 MiSTer 的金手指功能。
> 核心本身的功劳全部属于原作者和 MiSTer 项目，我（yaoese）只是做了金手指的修改。协议：与原版项目相同（原仓库没有 LICENSE 文件；它所基于的 MiSTer 代码是 GPL）。

## What was added / 新增内容

- Cheat codes in MiSTer `.gg` format, matched to each game by CRC by an offline PC tool.
  使用 MiSTer `.gg` 格式金手指，由离线 PC 工具按 CRC 自动匹配游戏。
- Per-game menu on the Pocket with a master switch and up to 14 per-cheat on/off switches.
  Pocket 上每个游戏一个菜单：一个总开关 + 最多 14 个逐条开关。
- Codes live in a block-RAM table (`cheat_lookup.sv`, a replacement for Kitrinx's `CODES`
  module that uses far less logic) and are fed by `cheat_manager.sv`.
  金手指表放在块 RAM 里（`cheat_lookup.sv`，替代 Kitrinx 的 `CODES` 模块，省大量逻辑），由 `cheat_manager.sv` 管理。
- The cheat file is a nonvolatile, read-only data slot (id 12, bridge address `0x50000000`)
  loaded from `Saves/genesis/common/<game>.gg`. Master switch register `0x300`
  (bit0 on, bit1 use per-cheat switches), per-cheat switches `0x400`–`0x43C`.
  金手指文件是只读的 nonvolatile 数据槽（id 12，地址 `0x50000000`），从 `Saves/genesis/common/<游戏名>.gg` 自动加载。
- 16-bit bus: odd-address single-byte codes only patch that byte. To make room in the 16-entry menu, "Show Crosshair" was removed (crosshair stays on).
  16 位总线：奇数地址的单字节码只改那一个字节。为了给总开关腾位置，去掉了菜单里的 Show Crosshair（准星默认显示）。

The core is installed as a separate core (`ericlewis.GenesisCheats`) and can live next to the original.
新核心名为 `ericlewis.GenesisCheats`，可以和原版核心同时安装。

## Usage / 使用

Download the release zip, copy `Cores/` to the SD card, then run `sync_cheats.bat` from the
sync tool in [`tools/pocket-cheats`](tools/pocket-cheats) (the release zip includes it with the
cheat database, so it works fully offline)
with the SD card in your PC. Open the game on the Pocket and turn on **Cheats** in the menu.

下载 Release 里的 zip，把 `Cores/` 拷到 SD 卡；SD 卡插电脑运行同步工具 `sync_cheats.bat`（在 `tools/pocket-cheats` 里，Release 里的版本自带金手指库，完全离线）；
回到 Pocket 打开游戏，在菜单里打开 **Cheats** 总开关，再勾选想要的金手指。

## Credits / 致谢

- **Eric Lewis (ericlewis)** — original openFPGA core / 原版 openFPGA 核心
- **MiSTer project and core authors** — the emulation core this is based on / 移植来源
- **Kitrinx** — original MiSTer `CODES` cheat engine design / MiSTer 金手指模块原设计
- **MiSTer-devel/Cheats_MiSTer** and **GameHacking.org** contributors — cheat database / 金手指库
- yaoese — cheat mod only / 仅金手指修改

---

*Original README follows / 以下是原版 README：*

# Genesis for Analogue Pocket

This is a port of a mister port of the [fpgagen](https://github.com/Torlus/fpgagen) core for Analogue Pocket.
I am sure I am forgetting something else here... I know some JT and Kitrinx modules are used. So, shout out to them.

- Various modules by [Jotego](https://www.patreon.com/topapate) are used
- Composite mode module is by [Kitrinx](https://github.com/Kitrinx)
- Many improvements from [sorgelig](https://github.com/sorgelig)
- Many improvements from [srg320](https://github.com/srg320)
- Various modules by [agg23](https://github.com/agg23)
- Special thanks to [tpwrules](https://github.com/tpwrules)

fpgagen - a SEGA Megadrive/Genesis clone in a FPGA.
Copyright (c) 2010-2013 Gregory Estrade (greg@torlus.com)
All rights reserved

## Important to read this first!
- This core is far from complete and I am aware of most issues.
- No PAL.