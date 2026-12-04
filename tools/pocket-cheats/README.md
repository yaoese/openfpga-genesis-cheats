# pocket-cheats — offline cheat sync tool / 离线金手指同步工具

Python 3 (standard library only). Matches every ROM on the Analogue Pocket SD card to the
MiSTer cheat database by CRC, writes the cheat file (`Saves/<platform>/common/<game>.gg`)
and a per-game menu (`Presets/<core>/Interact/...`) for the cheat-enabled cores.

只用 Python 3 标准库。按 CRC 把 SD 卡上的每个 ROM 和 MiSTer 金手指库对应起来，
写出金手指文件和每个游戏的菜单。

| File | What it does / 作用 |
|---|---|
| `update_cheatdb.bat` | Download the cheat database once into `cheatdb/` (the only online step) / 下载金手指库（唯一需要联网的一步） |
| `sync_cheats.bat` | Sync the SD card (asks for the drive letter) / 同步 SD 卡（会询问盘符） |
| `reset_cheats.bat` | Same as sync, but resets every game's selection to the default / 同步并把勾选恢复默认 |
| `selections/<platform>/<game>.txt` | Which cheats go into the menu; edit `[x]` and sync again / 改 `[x]` 后再同步 |

Cheat database: [MiSTer-devel/Cheats_MiSTer](https://github.com/MiSTer-devel/Cheats_MiSTer)
(codes from GameHacking.org contributors). It is not included in this repository.
金手指库来自 MiSTer-devel/Cheats_MiSTer（GameHacking.org 贡献者），本仓库不包含金手指库本身。

Supported cores / 支持的核心: agg23.NESCheats, agg23.SNESCheats, ericlewis.GenesisCheats
(and budude2.GBCheats / budude2.GBCCheats when released).
