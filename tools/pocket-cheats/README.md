# pocket-cheats — offline cheat sync tool / 离线金手指同步工具

Python 3 (standard library only). Matches every ROM on the Analogue Pocket SD card to a cheat
database, writes the cheat file (`Saves/<platform>/common/<game>.gg`) and a per-game menu
(`Presets/<core>/Interact/...`) for the cheat-enabled cores.

只用 Python 3 标准库。按 CRC / 游戏名把 SD 卡上的每个 ROM 和金手指库对应起来，写出金手指文件和每个游戏的菜单。

| File | What it does / 作用 |
|---|---|
| `update_cheatdb.bat` | Download the cheat databases into `cheatdb/` (the only online step) / 下载金手指库（唯一需要联网的一步） |
| `sync_cheats.bat` | Sync the SD card (asks for the drive letter). Games that already have a cheat file are skipped unless you edited their list / 同步 SD 卡（会询问盘符）。已经有金手指的游戏会跳过，除非改过它的勾选清单 |
| `resync_all_cheats.bat` | Rewrite every game's cheat file (use after updating the database) / 所有游戏都重新写入（更新金手指库后用） |
| `reset_cheats.bat` | Same as sync, but resets every game's selection to the default / 同步并把勾选恢复默认 |
| `selections/<platform>/<game>.txt` | Which cheats go into the menu; edit `[x]`, add your own codes, sync again / 改 `[x]`、加自定义码后再同步 |

Databases / 金手指库:
- [MiSTer-devel/Cheats_MiSTer](https://github.com/MiSTer-devel/Cheats_MiSTer) — matched by CRC (`cheatdb/<system>/`).
- [libretro/libretro-database](https://github.com/libretro/libretro-database) `cht/` (RetroArch cheats) —
  matched by No-Intro game name, used when MiSTer has no cheats for the game (`cheatdb/libretro/<system>/`).

Both come from GameHacking.org and community contributors. 两个库都来自 GameHacking.org 和社区贡献者。

Supported cores / 支持的核心: NES, SNES, GB, GBC, GBA, PC Engine, SMS, Game Gear, SG-1000, Lynx,
Mega Drive, 32X, Jaguar, Virtual Boy, Atari 2600 / 5200 / 7800, Intellivision, WonderSwan, NGPC, Pokémon mini, PC Engine CD
(the `...Cheats` cores of this project).
