#!/usr/bin/env python3
"""Analogue Pocket 金手指同步工具

扫描 SD 卡上的 ROM，按 CRC 在本地的 MiSTer 金手指库（GitHub: MiSTer-devel/Cheats_MiSTer）
里查找对应游戏的金手指，生成核心能自动加载的金手指文件，以及每个游戏专属的设置菜单
（菜单里直接显示金手指名字，可逐条开关）。

金手指库放在本工具旁边的 cheatdb 文件夹，同步时完全离线。

用法:
    python pocket_cheats.py sync F:\\            同步整张卡（离线）
    python pocket_cheats.py sync F:\\ --dry-run  只看匹配结果，不写入
    python pocket_cheats.py update               联网下载最新金手指库到 cheatdb

每个游戏的金手指清单保存在本工具旁边的 selections 文件夹里。打开对应的 .txt，
把想放进菜单的金手指前面改成 [x]，再运行一次 sync 即可。

只用 Python 标准库，需要 Python 3.8 或更新版本。
"""
import argparse
import json
import os
import re
import struct
import sys
import time
import urllib.request
import zipfile
import zlib
from pathlib import Path

REPO_ARCHIVE = "https://github.com/MiSTer-devel/Cheats_MiSTer/archive/refs/heads/main.zip"

# 支持金手指的核心。core_dir 是 SD 卡 Cores 下的文件夹名。
CORES = {
    "nes": {
        "libretro": ["Nintendo - Nintendo Entertainment System"],
        "legacy_cleanup": True,
        "core_dir": "agg23.NESCheats",
        "platform": "nes",
        "rom_exts": [".nes"],
        "db_folder": "NES",
        "max_codes": 64,
        "index_bits": 11,  # 核心按地址低 11 位存码，两个码的低位相同就不能同时使用
        "cheat_ext": ".gg",
        "mode_addr": 0x314,
        "switch_base": 0x400,
        # 菜单剩余空位按这个顺序补回核心原有选项
        "fill_options": ["Palette", "Hide Overscan", "Swap P1 & P2", "Turbo Speed", "Edge Masking",
                         "Square Pixels", "Extra Sprites"],
    },
    "snes": {
        "libretro": ["Nintendo - Super Nintendo Entertainment System"],
        "lr_code": lambda c: snes_par(c),
        "core_dir": "agg23.SNESCheats",
        "platform": "snes",
        "rom_exts": [".sfc", ".smc", ".bs"],
        "db_folder": "SNES",
        "max_codes": 64,
        "index_bits": 10,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "copier_header": 512,  # 有些 SNES ROM 前面带 512 字节的 SMC 文件头
        "fill_options": ["Swap P1 & P2", "CPU Turbo", "SuperFX Turbo", "Square Pixels",
                         "Pseudo Transparency"],
    },
    "gb": {
        "libretro": ["Nintendo - Game Boy"],
        "custom_example": "00A-17B-C49 01FF12C1",
        "core_dir": "budude2.GBCheats",
        "platform": "gb",
        "rom_exts": [".gb", ".gbc"],
        "db_folder": "GameBoy",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "fill_options": ["Enable SGB", "Enable Border", "Custom Palette", "Enable Rumble",
                         "Enable FF", "Enable FF Sound", "No Audio Pops"],
    },
    "gbc": {
        "libretro": ["Nintendo - Game Boy Color", "Nintendo - Game Boy"],
        "custom_example": "00A-17B-C49 01FF12C1",
        "core_dir": "budude2.GBCCheats",
        "platform": "gbc",
        "rom_exts": [".gbc", ".gb"],
        "db_folder": "GameBoy",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "fill_options": ["Enable GBA", "Original Colors", "Enable Rumble", "Enable FF",
                         "Enable FF Sound", "No Audio Pops"],
    },
    "gba": {
        "core_dir": "mincer_ray.GBACheats",
        "platform": "gba",
        "rom_exts": [".gba"],
        "db_folder": "GBA",
        "max_codes": 32,  # MiSTer GBA 金手指引擎最多 32 个码
        "index_bits": 28,  # 不是查表结构，没有存储位置冲突
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "custom_example": "02000100:63 03001234:03E7",
        "fill_options": ["Modify Colors", "Fast Forward Mode", "Button Turbo",
                         "Fast Forward Render"],
    },
    "pce": {
        "libretro": ["NEC - PC Engine - TurboGrafx 16", "NEC - PC Engine SuperGrafx"],
        "core_dir": "agg23.PCEngineCheats",
        "platform": "pce",
        "rom_exts": ['.pce', '.sgx'],
        "db_folder": "TGFX16",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x500,
        "switch_base": 0x400,
        "copier_header": 512,
        "custom_example": "1F0040:63 0E1234?A9:EA",
        "fill_options": ['Use Turbo Tap', 'Use 6 Button Ctrl', 'Button I Turbo', 'Button II Turbo', 'Extra Sprites', 'Raw RGB Color', 'Master Audio Boost'],
    },
    "sms": {
        "libretro": ["Sega - Master System - Mark III"],
        "lr_code": lambda c: sms_par(c),
        "core_dir": "drizzt.SMSCheats",
        "platform": "sms",
        "rom_exts": ['.sms'],
        "db_folder": "SMS",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "copier_header": 512,
        "custom_example": "C123:05 0456?3D:00",
        "fill_options": ['Region', 'TV System', 'FM Sound', 'Sprites Per Line', 'Blank Border', 'BIOS', 'Legacy Palette'],
    },
    "gg": {
        "libretro": ["Sega - Game Gear"],
        "lr_code": lambda c: sms_par(c),
        "core_dir": "drizzt.GGCheats",
        "platform": "gg",
        "rom_exts": ['.gg'],
        "db_folder": "SMS",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "copier_header": 512,
        "custom_example": "C123:05 0456?3D:00",
        "fill_options": ['Region', 'Sprites Per Line', 'Game Gear Resolution', 'Game Gear Link'],
    },
    "sg1000": {
        "libretro": ["Sega - SG-1000"],
        "lr_code": lambda c: sms_par(c),
        "core_dir": "drizzt.SG-1000Cheats",
        "platform": "sg1000",
        "rom_exts": ['.sg'],
        "db_folder": "SMS",
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "custom_example": "C123:05",
        "fill_options": ['Region', 'TV System', 'Sprites Per Line', 'Blank Border'],
    },
    "lynx": {
        "core_dir": "budude2.LynxCheats",
        "platform": "lynx",
        "rom_exts": [".lnx", ".lyx"],
        "db_folder": "AtariLynx",
        "max_codes": 32,  # MiSTer Lynx 金手指引擎最多 32 个码
        "index_bits": 16,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "magic_header": (b"LYNX", 64),
        "custom_example": "0123:63",
        "fill_options": ["Orientation", "Turbo", "Enable FF", "Enable FF Sound", "Flickerblend",
                         "Sync 60 Hz", "240p"],
    },
    "jaguar": {
        "core_dir": "mmnbass.JaguarCheats",
        "platform": "jaguar",
        "rom_exts": [".j64", ".jag", ".rom", ".bin"],
        "db_folder": "Jaguar",
        "libretro": ["Atari - Jaguar"],
        "max_codes": 64,
        "index_bits": 8,
        "addr_shift": 1,  # 68000 16 位总线，按字地址存码
        "byte_small": True,
        "cheat_ext": ".gg",
        "mode_addr": 0x40000300,
        "switch_base": 0x40000400,
        # Virtual Jaguar 的内存映射从 68000 地址 0 开始（2 MB 主内存）
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v, 2),
        "custom_example": "004000:0063",
        "fill_options": [],
    },
    "vb": {
        "core_dir": "maxhoov.VirtualBoyCheats",
        "platform": "virtualboy",
        "rom_exts": [".vb", ".vboy", ".bin"],
        "db_folder": "VirtualBoy",
        "libretro": ["Nintendo - Virtual Boy"],
        "max_codes": 32,
        "index_bits": 9,
        "bytes_only": True,  # 核心只认单字节码，工具把 16/32 位码拆开
        "cheat_ext": ".gg",
        "mode_addr": 0x20000300,
        "switch_base": 0x20000400,
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v),
        "lr_code": lambda c: vb_code(c),
        "custom_example": "05003AFC:FF",
        "fill_options": ["Display", "Handheld controls"],
    },
    "a2600": {
        "core_dir": "Miasmark.2600Cheats",
        "platform": "2600",
        "rom_exts": ['.a26', '.bin'],
        "db_folder": None,
        "libretro": ['Atari - 2600'],
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x10000300,
        "switch_base": 0x10000400,
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v),
        "custom_example": "00A5:09 F123?D0:EA",
        "fill_options": [],
    },
    "a5200": {
        "core_dir": "danmorelle.Atari5200Cheats",
        "platform": "5200",
        "rom_exts": ['.a52', '.bin', '.car', '.rom'],
        "db_folder": None,
        "libretro": ['Atari - 5200'],
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x40000310,
        "switch_base": 0x40000440,
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v),
        "custom_example": "00A5:09 F123?D0:EA",
        "fill_options": [],
    },
    "a7800": {
        "core_dir": "Miasmark.7800Cheats",
        "platform": "7800",
        "rom_exts": ['.a78', '.a26', '.bin'],
        "db_folder": None,
        "libretro": ['Atari - 7800', 'Atari - 2600'],
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x10000300,
        "switch_base": 0x10000400,
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v),
        "custom_example": "00A5:09 F123?D0:EA",
        "fill_options": [],
    },
    "s32x": {
        "core_dir": "armyofgnomes.32XCheats",
        "platform": "32x",
        "rom_exts": [".32x", ".md", ".bin", ".gen"],
        "db_folder": "MegaDrive",
        "libretro": ["Sega - 32X"],
        "max_codes": 64,
        "index_bits": 10,
        "addr_shift": 1,
        "byte_odd": True,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a, v, 2),
        "lr_code": lambda c: encode_custom(c, "genesis"),
        "custom_example": "ATBT-AA32 FFFE12:0009",
        "fill_options": ["Region", "6-Button Pad", "Audio Filter", "FM Chip", "HiFi PCM",
                         "Composite Blend", "High Sprite Limit"],
    },
    "intv": {
        "core_dir": "Miasmark.IntellivisionCheats",
        "platform": "intv",
        "rom_exts": [".int", ".bin", ".rom", ".luigi"],
        "db_folder": None,
        "libretro": ["Mattel - Intellivision"],
        "max_codes": 64,
        "index_bits": 10,
        "cheat_ext": ".gg",
        "mode_addr": 0x10000300,
        "switch_base": 0x10000400,
        # FreeIntv 的内存是每个 16 位字占 4 字节的数组：偏移 / 4 = CP1610 字地址
        "lr_addr": lambda a: a,
        "lr_byte": lambda a, v: byte_record(a // 4, v) if a % 4 == 0 else b"",
        "custom_example": "015A:0063",
        "fill_options": [],
    },
    "pm": {
        "core_dir": "agg23.PokemonMiniCheats",
        "platform": "poke_mini",
        "rom_exts": [".min"],
        "db_folder": None,
        "libretro": [],
        "max_codes": 64,
        "index_bits": 11,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "custom_example": "1234:63",
        "fill_options": ["Frame Blend"],
    },
    "ws": {
        "core_dir": "agg23.WonderSwanCheats",
        "platform": "wonderswan",
        "rom_exts": [".ws", ".wsc"],
        "db_folder": None,
        "libretro": [],
        "max_codes": 64,
        "index_bits": 10,
        "cheat_ext": ".gg",
        "mode_addr": 0x500,
        "switch_base": 0x400,
        "custom_example": "01234:63",
        "fill_options": ["System Type", "CPU Turbo", "Triple Buffer", "Flickerblend", "Orientation",
                         "Fast Forward"],
    },
    "ngpc": {
        "core_dir": "janisc.NGPCCheats",
        "platform": "ngpc",
        "rom_exts": [".ngc", ".ngp", ".npc"],
        "db_folder": None,
        "libretro": [],
        "max_codes": 64,  # 按字节最多 64 项（地址低 6 位不能重复）
        "index_bits": 6,
        "bytes_only": True,
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "lr_code": lambda c: vb_code(c),
        "custom_example": "004C24:09",
        "fill_options": ["System", "Language", "Mono Palette"],
    },
    "pcecd": {
        "core_dir": "Mazamars312.PC Engine CDCheats",
        "instance": "Mazamars312.PC Engine CD",
        "platform": "pcecd",
        "rom_exts": [".json"],
        "db_folder": "TGFX16-CD",
        "libretro": ["NEC - PC Engine CD - TurboGrafx-CD"],
        "max_codes": 64,
        "index_bits": 8,
        "cheat_ext": ".gg",
        "mode_addr": 0x500,
        "switch_base": 0x400,
        "custom_example": "1F0681:04",
        "fill_options": ["Use Turbo Tap", "Use 6 Button Ctrl", "Button I Turbo", "Button II Turbo",
                         "Extra Sprites", "Raw RGB Color", "Master Audio Boost", "CD Audio Boost"],
    },
    "md": {
        "libretro": ["Sega - Mega Drive - Genesis"],
        "core_dir": "ericlewis.GenesisCheats",
        "platform": "genesis",
        "rom_exts": [".md", ".bin", ".gen"],
        "db_folder": "MegaDrive",
        "max_codes": 64,
        "index_bits": 10,
        "addr_shift": 1,  # 16 位总线，按字（2 字节）地址存码
        "byte_odd": True,  # 奇数地址、值不超过 FF 的码只改一个字节
        "custom_example": "ATBT-AA32 FFFE12:0009",
        "cheat_ext": ".gg",
        "mode_addr": 0x300,
        "switch_base": 0x400,
        "fill_options": ["Region", "CPU Turbo", "Multitap", "Composite Blend", "Corrected AR",
                         "High Sprite Limit", "Audio Filter", "FM Chip", "Lightgun"],
    },
}

MAX_MENU = 16  # Pocket 设置菜单最多 16 项
MAX_SWITCHES = 16  # 核心里有 16 个金手指开关
NAME_LEN = 23  # 菜单项名字最长 23 个字符
DEFAULT_SLOTS = 12

TOOL_DIR = Path(__file__).resolve().parent
DB_DIR = TOOL_DIR / "cheatdb"
SELECT_DIR = TOOL_DIR / "selections"

GOOD_WORDS = ["infinite", "unlimited", "invincib", "invulnerab", "never die", "lives", "life",
              "health", "energy", " hp", "ammo", "max", "start with", "time", "money", "gold",
              "coins", "power", "one hit", "1 hit", "one shot", "1 shot", "all weapons", "all items",
              "level select", "stage select"]
BAD_WORDS = ["black and white", "harder", "music", "color", "colour", "background", "title screen",
             "glitch", "weird", "strange", "debug", "slower", "faster", "no ", "cannot", "can't",
             "start with 1 ", "half", "remove", "indicator"]

ABBREVIATIONS = [("Infinite", "Inf."), ("Unlimited", "Unl."), ("Invincibility", "Invincible"),
                 ("Start With", "Start w/"), ("Start with", "Start w/"), ("Player ", "P"),
                 ("Weapons", "Wpns"), ("Weapon", "Wpn"), ("Energy", "Enrg"), ("Health", "HP"),
                 (" And ", " & "), (" and ", " & ")]

# 菜单名重名时，括号说明的缩写
DESC_ABBREVIATIONS = [(r"side[- ]?view( levels?)?", "Side"), (r"top[- ]?(view|down)( levels?)?", "Top"),
                      (r"sidescroller", "Side"), (r"levels?", "Lv"), (r"player ?1", "P1"), (r"player ?2", "P2"),
                      (r"except.*", ""), (r"version", "Ver")]

GG_LETTERS = "APZLGITYEOXUKSVN"


def log(msg=""):
    print(msg, flush=True)


# ---------------------------------------------------------------- 金手指库


def local_db_folder(db, db_folder):
    """--db 指向下载好的 Cheats_MiSTer 文件夹时，返回其中该平台的文件夹。"""
    for cand in (db / "Cheats" / db_folder, db / db_folder):
        if cand.is_dir():
            return cand
    for sub in db.glob("*/Cheats/" + db_folder):  # 解压出来的 Cheats_MiSTer-main/Cheats/NES
        return sub
    raise RuntimeError(f"在 {db} 里找不到 Cheats/{db_folder}")


def load_index(db, db_folder):
    """返回本地金手指库里该平台所有金手指包的文件名。"""
    return sorted(p.name for p in local_db_folder(db, db_folder).glob("*.zip"))


def fetch_pack(db, db_folder, name):
    return local_db_folder(db, db_folder) / name


def read_pack(path):
    """返回 [(金手指名, 码数据)]，顺序与压缩包内一致。"""
    cheats = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir() or not info.filename.lower().endswith(".gg"):
                continue
            data = z.read(info)
            if not data or len(data) % 16:
                continue
            cheats.append((Path(info.filename).stem, data))
    return cheats


def pack_key(name):
    m = re.match(r"^(.*?)\s*\[([0-9A-Fa-f]{8})\]\.zip$", name)
    if m:
        return m.group(1), int(m.group(2), 16)
    return name[:-4], None


def normalize(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def download(urls, dest, label, timeout=60, tries=3):
    """依次尝试几个地址，每个重试几次。成功返回 True。"""
    for url in urls:
        for attempt in range(1, tries + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "pocket-cheats"})
                with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
                    total = int(r.headers.get("Content-Length") or 0)
                    done = 0
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        pct = f" / {total / 1e6:.0f} MB" if total else ""
                        print(f"\r  {label}: 已下载 {done / 1e6:.0f} MB{pct}", end="", flush=True)
                print()
                if total and done < total:
                    raise IOError(f"下载不完整（{done} / {total} 字节）")
                zipfile.ZipFile(dest).close()  # 检查是不是完整的 zip
                return True
            except Exception as e:
                print()
                log(f"  {label} 下载失败（{url}，第 {attempt} 次）: {e}")
                time.sleep(3)
    return False


def update_db(args):
    """下载 MiSTer 和 RetroArch 金手指库，替换 cheatdb。
    哪个下载失败，就保留 cheatdb 里原来的那部分，不影响另一部分。"""
    import shutil
    import tempfile
    db_folders = sorted({c["db_folder"] for c in CORES.values() if c.get("db_folder")})
    lr_folders = sorted({f for c in CORES.values() for f in c.get("libretro", [])})
    tmp = Path(tempfile.mkdtemp(prefix="pocket_cheats_"))
    try:
        new_db = tmp / "cheatdb"
        new_db.mkdir()
        mister_ok = lr_ok = False

        log("正在下载 MiSTer 金手指库...")
        archive = tmp / "cheats.zip"
        if download([REPO_ARCHIVE], archive, "MiSTer 金手指库", timeout=120):
            count = 0
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    parts = info.filename.split("/")
                    # Cheats_MiSTer-main/Cheats/<平台>/<游戏>.zip
                    if (len(parts) == 4 and parts[1] == "Cheats" and parts[2] in db_folders
                            and parts[3].lower().endswith(".zip")):
                        dest = new_db / parts[2] / parts[3]
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(z.read(info))
                        count += 1
            mister_ok = count > 0

        log("正在下载 RetroArch 金手指库...")
        archive2 = tmp / "libretro.zip"
        if download(LIBRETRO_ARCHIVES, archive2, "RetroArch 金手指库", timeout=120):
            count = 0
            with zipfile.ZipFile(archive2) as z:
                for info in z.infolist():
                    parts = info.filename.split("/")
                    # buildbot 的包: <机种>/<游戏>.cht；GitHub 的包: libretro-database-master/cht/<机种>/<游戏>.cht
                    if len(parts) == 4 and parts[1] == "cht":
                        parts = parts[2:]
                    if (len(parts) == 2 and parts[0] in lr_folders
                            and parts[1].lower().endswith(".cht")):
                        dest = new_db / "libretro" / parts[0] / parts[1]
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(z.read(info))
                        count += 1
            lr_ok = count > 0

        if not mister_ok and not lr_ok:
            raise RuntimeError("两个金手指库都没有下载成功，原来的金手指库保持不变")
        # 没下载成功的那部分，沿用原来的
        if DB_DIR.exists():
            for old in DB_DIR.iterdir():
                if not old.is_dir():
                    continue
                keep = (old.name == "libretro" and not lr_ok) or (old.name != "libretro" and not mister_ok)
                if keep and not (new_db / old.name).exists():
                    shutil.copytree(old, new_db / old.name)
        if not mister_ok:
            log("MiSTer 金手指库没下载成功，继续使用原来的那份")
        if not lr_ok:
            log("RetroArch 金手指库没下载成功，继续使用原来的那份")
        (new_db / "VERSION.txt").write_text(time.strftime("%Y-%m-%d") + "\n", "utf-8")
        if DB_DIR.exists():
            shutil.rmtree(DB_DIR)
        shutil.move(str(new_db), str(DB_DIR))
        for folder in sorted(p.name for p in DB_DIR.iterdir() if p.is_dir() and p.name != "libretro"):
            log(f"  {folder}: {len(list((DB_DIR / folder).glob('*.zip')))} 个游戏")
        lr_dir = DB_DIR / "libretro"
        if lr_dir.is_dir():
            for folder in sorted(p.name for p in lr_dir.iterdir() if p.is_dir()):
                log(f"  RetroArch {folder}: {len(list((lr_dir / folder).glob('*.cht')))} 个游戏")
        log(f"金手指库已更新: {DB_DIR}")
        return 0
    except Exception as e:
        log(f"更新失败: {e}")
        log(f"也可以用浏览器下载 {REPO_ARCHIVE} 和 {LIBRETRO_ARCHIVES[0]}，"
            "解压后用 sync 的 --db 选项指定解压出来的文件夹")
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- RetroArch (libretro) 金手指库
# MiSTer 库没有的机种，用 libretro-database 的 .cht（按 No-Intro 游戏名匹配），
# 放在 cheatdb/libretro/<机种文件夹>/<游戏名>.cht。

# RetroArch 官方"更新金手指"用的包（约 40 MB）；不行再试 GitHub 的整个数据库（很大）。
LIBRETRO_ARCHIVES = [
    "https://buildbot.libretro.com/assets/frontend/cheats.zip",
    "https://github.com/libretro/libretro-database/archive/refs/heads/master.zip",
]


def libretro_folder(db, folder):
    for cand in (db / "libretro" / folder, db / folder):
        if cand.is_dir():
            return cand
    return None


def parse_cht(path):
    """读 .cht，返回 [{desc, code, address, value, ...}]（键已去掉 cheatN_ 前缀）。"""
    entries = {}
    for line in path.read_text("utf-8", errors="replace").splitlines():
        m = re.match(r"\s*cheat(\d+)_(\w+)\s*=\s*\"?(.*?)\"?\s*$", line)
        if m:
            entries.setdefault(int(m.group(1)), {})[m.group(2)] = m.group(3)
    return [entries[k] for k in sorted(entries)]


def cht_records(entry, core):
    """把一条 libretro 金手指转成 MiSTer 16 字节记录。转不了时抛 ValueError。"""
    code = entry.get("code", "").strip()
    if entry.get("handler") == "1" or (not code and entry.get("address")):
        # RetroArch 内存修改：地址/值是十进制，地址是该核心内存映射里的偏移
        if entry.get("cheat_type", "1") != "1":
            raise ValueError("只支持“设为某个值”这类内存金手指")
        size = int(entry.get("memory_search_size", "3"))
        if size != 3 and size not in (4, 5):
            raise ValueError("只支持 8/16/32 位金手指")
        nbytes = {3: 1, 4: 2, 5: 4}[size]
        addr = int(entry["address"])
        value = int(entry.get("value", "0"))
        count = max(1, int(entry.get("repeat_count", "1") or 1))
        step_a = int(entry.get("repeat_add_to_address", "1") or 1)
        step_v = int(entry.get("repeat_add_to_value", "0") or 0)
        big = entry.get("big_endian", "false") == "true"
        out = b""
        for i in range(count):
            a = core["lr_addr"](addr + i * step_a * nbytes)
            v = value + i * step_v
            vb = v.to_bytes(nbytes, "big" if big else "little")
            # 按字节拆开（所有引擎都支持单字节码），地址顺序与内存一致
            for k in range(nbytes):
                out += core["lr_byte"](a + k, vb[k])
        return out
    if not code:
        raise ValueError("空码")
    parts = [c for c in re.split(r"[+\s]+", code) if c]
    out = b""
    for c in parts:
        out += core.get("lr_code", lambda c: encode_custom(c, core["platform"]))(c)
    return out


def read_cht(path, core):
    cheats, seen = [], set()
    for e in parse_cht(path):
        desc = (e.get("desc") or "").strip() or "Cheat"
        if "??" in e.get("code", ""):
            continue  # 需要自己填值的码（"??"）
        try:
            data = cht_records(e, core)
        except (ValueError, KeyError):
            continue
        if not data:
            continue
        name = desc
        n = 2
        while name in seen:
            name = f"{desc} {n}"
            n += 1
        seen.add(name)
        cheats.append((name, data))
    return cheats


def vb_code(c):
    """Virtual Boy：地址:值，值 2/4/8 位十六进制 = 8/16/32 位（引擎的宽度在 flags 第 4-6 位）。"""
    m = re.fullmatch(r"([0-9A-Fa-f]{1,8}):([0-9A-Fa-f]{2}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})", c)
    if not m:
        raise ValueError(f"无法识别的码: {c}")
    width = {2: 0x00, 4: 0x20, 8: 0x40}[len(m.group(2))]
    return struct.pack("<IIII", width, int(m.group(1), 16), 0, int(m.group(2), 16))


def snes_par(c):
    """SNES Pro Action Replay：AAAAAAVV（24 位地址 + 1 字节）。Game Genie 码不转，跳过。"""
    if not re.fullmatch(r"[0-9A-Fa-f]{8}", c):
        raise ValueError(f"无法识别的码: {c}")
    return struct.pack("<IIII", 0, int(c[:6], 16), 0, int(c[6:], 16))


def sms_par(c):
    """SMS / Game Gear Pro Action Replay：00AA-AAVV。"""
    m = re.fullmatch(r"00([0-9A-Fa-f]{2})-?([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})", c)
    if m:
        return struct.pack("<IIII", 0, int(m.group(1) + m.group(2), 16), 0, int(m.group(3), 16))
    return encode_custom(c, "sms")


def byte_record(addr, value, flags=0):
    return struct.pack("<IIII", flags, addr, 0, value)


# ---------------------------------------------------------------- 自定义金手指码


def decode_game_genie(code):
    n = [GG_LETTERS.index(c) for c in code]
    addr = (0x8000 | ((n[3] & 7) << 12) | ((n[5] & 7) << 8) | ((n[4] & 8) << 8)
            | ((n[2] & 7) << 4) | ((n[1] & 8) << 4) | (n[4] & 7) | (n[3] & 8))
    if len(code) == 6:
        data = ((n[1] & 7) << 4) | ((n[0] & 8) << 4) | (n[0] & 7) | (n[5] & 8)
        return addr, None, data
    data = ((n[1] & 7) << 4) | ((n[0] & 8) << 4) | (n[0] & 7) | (n[7] & 8)
    comp = ((n[7] & 7) << 4) | ((n[6] & 8) << 4) | (n[6] & 7) | (n[5] & 8)
    return addr, comp, data


HEX = "0123456789ABCDEF"
MD_GG_LETTERS = "ABCDEFGHJKLMNPRSTVWXYZ0123456789"
# 8 个字符 = 40 位；大写字母是地址位 A(23)..X(0)，小写字母是数据位 a(15)..p(0)
MD_GG_LAYOUT = "ijklmnopIJKLMNOPABCDEFGHdefghabcQRSTUVWX"


def decode_md_game_genie(code):
    bits = "".join(f"{MD_GG_LETTERS.index(c):05b}" for c in code)
    addr = data = 0
    for b, tag in zip(bits, MD_GG_LAYOUT):
        if tag.isupper():
            addr |= int(b) << (23 - (ord(tag) - ord("A")))
        else:
            data |= int(b) << (15 - (ord(tag) - ord("a")))
    return addr, None, data


def decode_gb_game_genie(c):
    """GB Game Genie：ABC-DEF(-GHI)，AB=新值，FCDE=地址(F 取反)，GI=比较值(加扰)。"""
    n = [int(ch, 16) for ch in c]
    data = (n[0] << 4) | n[1]
    addr = ((n[5] ^ 0xF) << 12) | (n[2] << 8) | (n[3] << 4) | n[4]
    if len(c) == 6:
        return addr, None, data
    comp = (n[6] << 4) | n[8]
    comp = ((comp >> 2) | (comp << 6)) & 0xFF
    return addr, comp ^ 0xBA, data


def encode_custom(text, platform="nes"):
    """把码文本转成 .gg 数据。
    NES: 'SXIOPO 075A:09 91D9?CE:AD'；MD: 'ATBT-AA4R FF0A1B:0009 01234A?4E75:4E71'；
    GB/GBC: '00A-17B-C49 01FF12C1 C0A2:63'；GBA: '02000100:63 03001234:03E7'。"""
    blob = b""
    for code in text.replace(",", " ").split():
        c = code.strip().upper().replace("-", "")
        if platform == "gba" and ":" in c and "?" not in c:
            # GBA：地址:值，值的位数决定写 1/2/4 字节；转成 MiSTer GBA 格式（4 字节对齐 + 字节掩码）
            left, value = c.split(":")
            addr, size = int(left, 16), len(value) // 2
            if size not in (1, 2, 4) or (addr & 3) + size > 4:
                raise ValueError(f"无法识别的码: {code}")
            lane = addr & 3
            mask = ((1 << size) - 1) << lane
            blob += struct.pack("<IIII", mask << 4, addr & ~3, 0, int(value, 16) << (8 * lane))
            continue
        if ":" in c:
            left, value = c.split(":")
            comp = None
            if "?" in left:
                left, comp_s = left.split("?")
                comp = int(comp_s, 16)
            addr, data = int(left, 16), int(value, 16)
        elif platform in ("gb", "gbc") and len(c) in (6, 9) and all(ch in HEX for ch in c):
            addr, comp, data = decode_gb_game_genie(c)
        elif platform in ("gb", "gbc") and len(c) == 8 and c[0] == "0" and all(ch in HEX for ch in c):
            # GameShark 01VVLLHH：把地址 HHLL 读成 VV
            addr, comp, data = int(c[6:8] + c[4:6], 16), None, int(c[2:4], 16)
        elif platform == "genesis" and len(c) == 8 and all(ch in MD_GG_LETTERS for ch in c):
            addr, comp, data = decode_md_game_genie(c)
        elif platform != "genesis" and len(c) in (6, 8) and all(ch in GG_LETTERS for ch in c):
            addr, comp, data = decode_game_genie(c)
        else:
            raise ValueError(f"无法识别的码: {code}")
        blob += struct.pack("<IIII", 0 if comp is None else 1, addr, comp or 0, data)
    return blob


# ---------------------------------------------------------------- 选择清单


def score(name):
    low = " " + name.lower() + " "
    s = sum(2 for w in GOOD_WORDS if w in low)
    s -= sum(3 for w in BAD_WORDS if w in low)
    return s


def code_addresses(data):
    return [struct.unpack("<IIII", data[o:o + 16])[1] for o in range(0, len(data), 16)]


def slot_conflict(data, used, index_bits, shift=0):
    """返回与已选码冲突的地址（同一存储位置、不同地址），没有冲突返回 None。"""
    mask = (1 << index_bits) - 1
    mine = {}
    for addr in code_addresses(data):
        slot = (addr >> shift) & mask
        for table in (used, mine):
            other = table.get(slot)
            if other is not None and other != addr:
                return addr
        mine[slot] = addr
    return None


def claim_slots(data, used, index_bits, shift=0):
    mask = (1 << index_bits) - 1
    for addr in code_addresses(data):
        used[(addr >> shift) & mask] = addr


def is_genie(name):
    return bool(re.search(r"\[(genie|gg)\]", name, re.I))


def effect_key(name):
    """同一效果的不同版本归为一类：只去掉 [raw]/[genie] 类型标记和 (1) (2) 编号，保留其他说明。"""
    n = re.sub(r"\[(genie|gg|raw|par|ar|gs)\]|\(\d+\)", " ", name.lower())
    return re.sub(r"[^a-z0-9]+", "", n)


def default_selection(cheats, slots, max_codes, index_bits, shift=0):
    # 同一效果只取一条；Game Genie 码（改 ROM 指令）比内存锁定码可靠，优先
    order = sorted(range(len(cheats)),
                   key=lambda i: (-score(cheats[i][0]), not is_genie(cheats[i][0]), len(cheats[i][1]), i))
    chosen, codes, used, effects = [], 0, {}, set()
    for i in order:
        if effect_key(cheats[i][0]) in effects:
            continue
        n = len(cheats[i][1]) // 16
        if len(chosen) >= slots:
            break
        if score(cheats[i][0]) <= 0 or codes + n > max_codes:
            continue
        if slot_conflict(cheats[i][1], used, index_bits, shift) is not None:
            continue
        # 默认勾选时，改同一个地址的两条金手指只留一条（同时打开时只有后一条生效）
        if set(code_addresses(cheats[i][1])) & set(used.values()):
            continue
        claim_slots(cheats[i][1], used, index_bits, shift)
        chosen.append(cheats[i][0])
        effects.add(effect_key(cheats[i][0]))
        codes += n
    return set(chosen)


LINE_RE = re.compile(r"^\[([xX ])\]\s*(.+?)\s*$")


def load_selection(path):
    """返回 (已勾选的库金手指名集合, [(自定义名, 码文本, 是否勾选)])；文件不存在返回 None。"""
    if not path.exists():
        return None
    picked, custom = set(), []
    for line in path.read_text("utf-8").splitlines():
        m = LINE_RE.match(line)
        if not m:
            continue
        on, body = m.group(1).lower() == "x", m.group(2)
        if "=" in body:
            name, codes = body.split("=", 1)
            custom.append((name.strip(), codes.strip(), on))
        else:
            body = re.sub(r"^\(\d+\)\s*", "", body)
            if on:
                picked.add(body)
    return picked, custom


def write_selection(path, title, crc, cheats, picked, custom, slots, max_codes, example="SXIOPO 075A:09"):
    lines = [
        f"# {title}" + (f"  CRC {crc:08X}" if crc is not None else ""),
        f"# 把要放进 Pocket 菜单的金手指前面改成 [x]，最多 {slots} 条、合计 {max_codes} 个码，",
        "# 改完保存，再运行一次 sync。括号里是这条金手指包含的码数。",
        f"# 自定义金手指: 在文件末尾加一行，例如  [x] My Lives = {example}",
        "",
    ]
    for name, data in cheats:
        mark = "x" if name in picked else " "
        lines.append(f"[{mark}] ({len(data) // 16}) {name}")
    lines += ["", "# 自定义"]
    for name, codes, on in custom:
        lines.append(f"[{'x' if on else ' '}] {name} = {codes}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", "utf-8")


# ---------------------------------------------------------------- 菜单


def menu_name(name, suffix=""):
    """菜单显示名：去掉标记后加上类型后缀（GG = Game Genie，RAM = 内存锁定），总长不超过 23。"""
    name = re.sub(r"\s*\[(genie|raw|par|gs|ar|code[^\]]*)\]", "", name, flags=re.I).strip()
    name = re.sub(r"\s*\((\d+)\)\s*$", "", name)  # 去掉库里区分重名用的 (1) (2)
    limit = NAME_LEN - (len(suffix) + 1 if suffix else 0)
    name = name.encode("ascii", "replace").decode("ascii")
    if len(name) > limit:  # 先去掉括号里的补充说明
        name = re.sub(r"\s*[\[(][^\])]*[\])]", "", name).strip() or name
    if len(name) > limit:
        for long, short in ABBREVIATIONS:
            name = name.replace(long, short)
    if len(name) > limit:
        name = name[:limit - 1].rstrip() + "~"
    return f"{name} {suffix}" if suffix else name


def menu_names(names):
    """给一组金手指生成互不重复的菜单名。"""
    plain = [menu_name(n) for n in names]
    out = []
    for i, n in enumerate(names):
        if plain.count(plain[i]) == 1:
            out.append(plain[i])
            continue
        # 重名时保留括号里的说明（缩写后），例如 "Infinite lives Side"
        desc = " ".join(re.findall(r"[\[(]([^\])]*)[\])]", n))
        desc = re.sub(r"\b(genie|gg|raw|par|ar|gs|\d+)\b", "", desc, flags=re.I)
        for long, short in DESC_ABBREVIATIONS:
            desc = re.sub(long, short, desc, flags=re.I)
        desc = re.sub(r"\s+", " ", desc).strip()
        out.append(menu_name(n, desc) if desc else menu_name(n, "GG" if is_genie(n) else "RAM"))
    # 类型后缀加上后仍重名的，再编号
    for i in range(len(out)):
        dup = [j for j in range(len(out)) if out[j] == out[i]]
        if len(dup) > 1:
            for k, j in enumerate(dup, 1):
                out[j] = menu_name(names[j], ("GG" if is_genie(names[j]) else "RAM") + str(k))
    return out


def addr_of(v):
    try:
        return int(str(v.get("address", "-1")), 0)
    except ValueError:
        return -1


def build_menu(core, base_vars, selected):
    reset = next((v for v in base_vars if v.get("type") == "action" and v.get("enabled")
                  and "reset" in v.get("name", "").lower()), None)
    options = [v for v in base_vars
               if v is not reset
               and not (v.get("type") == "action" and not v.get("enabled"))
               and addr_of(v) != core["mode_addr"]]
    # 只读的诊断行（已加载 / 已启用的码数），放在金手指前面
    status = [v for v in options if v.get("type") == "list" and not v.get("writeonly")
              and str(v.get("address", "")).upper() in ("0X318", "0X31C")]
    options = [v for v in options if v not in status]
    prefer = core.get("fill_options", [])
    options.sort(key=lambda v: prefer.index(v["name"]) if v.get("name") in prefer else len(prefer))

    core_master = next((v for v in base_vars
                        if addr_of(v) == core["mode_addr"]), None)
    master = {
        "name": "Cheats", "id": core_master["id"] if core_master else 15, "type": "check", "enabled": True,
        "address": f"0x{core['mode_addr']:X}", "persist": True, "writeonly": True,
        "defaultval": 1, "value": 3,
    }
    switches = []
    shown = menu_names([n for n, _ in selected])
    for i, (name, _) in enumerate(selected):
        switches.append({
            "name": shown[i], "id": 0x100 + i, "type": "check", "enabled": True,
            "address": f"0x{core['switch_base'] + 4 * i:X}", "persist": True, "writeonly": True,
            "defaultval": 0, "value": 1,
        })
    menu = ([reset] if reset else []) + [master] + status + switches + options
    return {"interact": {"magic": "APF_VER_1", "variables": menu[:MAX_MENU], "messages": []}}


def split_bytes(data):
    """Virtual Boy：把 16/32 位码（flags 第 4-6 位是宽度）拆成单字节码（小端）。"""
    out = b""
    for off in range(0, len(data), 16):
        flags, addr, comp, rep = struct.unpack("<IIII", data[off:off + 16])
        n = {2: 2, 4: 4}.get((flags >> 4) & 7, 1)
        for k in range(n):
            out += struct.pack("<IIII", flags & 1, addr + k, (comp >> (8 * k)) & 0xFF,
                               (rep >> (8 * k)) & 0xFF)
    return out


def build_cheat_file(selected, byte_odd=False, byte_small=False, bytes_only=False):
    out = bytearray()
    for group, (_, data) in enumerate(selected):
        if bytes_only:
            data = split_bytes(data)
        for off in range(0, len(data), 16):
            flags, addr, comp, rep = struct.unpack("<IIII", data[off:off + 16])
            flags = (flags & 0x00FFFFFF) | (group << 24)
            # MD：奇数地址上的单字节码（值不超过 FF）标成 8 位码，只改这一个字节，不碰相邻字节
            if byte_odd and addr & 1 and rep <= 0xFF and (not flags & 1 or comp <= 0xFF):
                flags |= 2
            # Jaguar：库里的单字节码偶数地址也有（逐字节写），值不超过 FF 的都按单字节处理
            if byte_small and rep <= 0xFF and (not flags & 1 or comp <= 0xFF):
                flags |= 2
            out += struct.pack("<IIII", flags, addr, comp, rep)
    return bytes(out)


# ---------------------------------------------------------------- 同步


def find_roms(root, exts):
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if Path(f).suffix.lower() in exts and not f.startswith("._"):
                yield Path(dirpath) / f


def crc_of(path, skip=0):
    crc = 0
    with open(path, "rb") as f:
        f.seek(skip)
        while chunk := f.read(1 << 20):
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def rom_crcs(path, core):
    """整个文件的 CRC；带拷贝机文件头的 ROM 再加一个去掉文件头后的 CRC。"""
    crcs = [crc_of(path)]
    header = core.get("copier_header", 0)
    if header and path.stat().st_size % 1024 == header:
        crcs.append(crc_of(path, header))
    # Lynx .lnx 文件前面有 64 字节 "LYNX" 文件头，库里的 CRC 可能是去掉文件头的
    magic = core.get("magic_header")
    if magic:
        with open(path, "rb") as f:
            if f.read(len(magic[0])) == magic[0]:
                crcs.append(crc_of(path, magic[1]))
    return crcs


def instance_names(inst_json):
    """CD 游戏可用来匹配的名字：instance 文件名、cue 文件名、游戏文件夹名。"""
    names = [inst_json.stem]
    try:
        ins = json.loads(inst_json.read_text("utf-8"))["instance"]
        names.append(Path(str(ins["data_slots"][0]["filename"]).replace("\\", "/")).stem)
        dp = str(ins.get("data_path", "")).replace("\\", "/").strip("/")
        if dp:
            names.append(dp.split("/")[-1])
    except Exception:
        pass
    return names


def instance_cheat_path(sd, core, inst_json):
    """CD 游戏：金手指文件名跟第一个数据槽（cue 文件）同名；放在已有存档的旁边，没有存档就放 common。"""
    try:
        slots = json.loads(inst_json.read_text("utf-8"))["instance"]["data_slots"]
        first = Path(str(slots[0]["filename"]).replace("\\", "/")).stem
    except Exception:
        first = inst_json.stem
    saves = sd / "Saves" / core["platform"]
    for sav in saves.rglob(first + ".sav") if saves.exists() else []:
        return sav.with_suffix(core["cheat_ext"])
    return saves / "common" / (first + core["cheat_ext"])


def sync_core(sd, key, core, args):
    core_dir = sd / "Cores" / core["core_dir"]
    if not (core_dir / "interact.json").exists():
        log(f"[{key}] SD 卡上没有装 {core['core_dir']} 核心，跳过")
        return
    base_vars = json.loads((core_dir / "interact.json").read_text("utf-8"))["interact"]["variables"]

    rom_root = sd / "Assets" / core["platform"] / "common"
    inst = core.get("instance")
    if inst:
        # CD 类核心：游戏是 instance JSON（Assets/<平台>/<核心文件夹>/...json）。
        # 原版核心文件夹里的 instance 复制一份到金手指版核心的文件夹，Pocket 才会列出来。
        src = sd / "Assets" / core["platform"] / inst
        rom_root = sd / "Assets" / core["platform"] / core["core_dir"]
        if src.is_dir():
            for j in src.rglob("*.json"):
                dst = rom_root / j.relative_to(src)
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(j.read_bytes())
    roms = list(find_roms(rom_root, core["rom_exts"])) if rom_root.exists() else []
    log(f"[{key}] 找到 {len(roms)} 个 ROM")
    if not roms:
        return

    db = args.db or DB_DIR
    names = []
    if core.get("db_folder"):
        try:
            names = load_index(db, core["db_folder"])
        except Exception:
            if not core.get("libretro"):
                log(f"[{key}] 本地金手指库里没有 {core['db_folder']}（{db}），请先运行 update_cheatdb.bat")
                return
    lr_index = {}
    for folder in core.get("libretro", []):
        lr_dir = libretro_folder(db, folder)
        if lr_dir:
            for f in lr_dir.glob("*.cht"):
                lr_index.setdefault(normalize(f.stem), f)
                lr_index.setdefault(normalize(re.sub(r"\s*\(.*$", "", f.stem)), f)
    custom_only = not core.get("db_folder") and not core.get("libretro")
    if not names and not lr_index and not custom_only:
        log(f"[{key}] 本地金手指库里没有这个机种的金手指，请先运行 update_cheatdb.bat")
        return
    by_crc, by_name = {}, {}
    for n in names:
        title, crc = pack_key(n)
        if crc is not None:
            by_crc.setdefault(crc, n)
        by_name.setdefault(normalize(title), n)
        by_name.setdefault("~" + normalize(re.sub(r"\s*\(.*$", "", title)), n)

    preset_root = sd / "Presets" / core["core_dir"] / "Interact" / core["platform"] / "common"
    n_status = sum(1 for v in base_vars if str(v.get("address", "")).upper() in ("0X318", "0X31C"))
    max_slots = min(MAX_SWITCHES, MAX_MENU - 2 - n_status)  # 菜单还要放"重置"、总开关和诊断行
    default_slots = min(args.slots, max_slots)
    stats = {"matched": 0, "written": 0, "skipped": 0, "nomatch": []}

    for rom in roms:
        rel = rom.relative_to(rom_root)
        sel_path = SELECT_DIR / core["platform"] / rel.with_suffix(".txt")
        # 已经有金手指文件、而且之后没改过勾选清单的游戏，直接跳过（--force 全部重写）
        if not (getattr(args, "force", False) or args.reset or args.dry_run):
            done_path = (instance_cheat_path(sd, core, rom) if inst else
                         sd / "Saves" / core["platform"] / "common" / rel.with_suffix(core["cheat_ext"]))
            if done_path.exists() and (not sel_path.exists()
                                       or sel_path.stat().st_mtime <= done_path.stat().st_mtime + 2):
                stats["skipped"] += 1
                continue
        crcs = rom_crcs(rom, core)
        crc = crcs[0]
        stems = instance_names(rom) if inst else [rom.stem]
        pack = next((by_crc[c] for c in crcs if c in by_crc), None) or \
            next((by_name[normalize(t)] for t in stems if normalize(t) in by_name), None)
        if not pack and (inst or not crcs):
            pack = next((by_name[k] for t in stems
                         if (k := "~" + normalize(re.sub(r"\s*\(.*$", "", t))) in by_name), None)
        loaded = load_selection(sel_path)
        if args.reset and loaded is not None:
            keep_custom = loaded[1]  # --reset 只重建库里金手指的勾选，自定义码保留
            loaded = None
        else:
            keep_custom = []

        cheats = []
        lr_file = None
        if not pack and lr_index:
            lr_file = next((lr_index[normalize(t)] for t in stems if normalize(t) in lr_index), None) or \
                next((lr_index[k] for t in stems
                      if (k := normalize(re.sub(r"\s*\(.*$", "", t))) in lr_index), None)
        if lr_file is not None:
            stats["matched"] += 1
            if args.dry_run:
                log(f"  ✓ {rel}  ->  {lr_file.name} (RetroArch)")
                continue
            cheats = read_cht(lr_file, core)
        elif pack:
            stats["matched"] += 1
            if args.dry_run:
                log(f"  ✓ {rel}  ->  {pack}")
                continue
            try:
                cheats = read_pack(fetch_pack(db, core["db_folder"], pack))
            except Exception as e:
                log(f"  ! {rel}: {e}")
                continue
        elif not (loaded[1] if loaded else keep_custom):
            if custom_only and loaded is None and not args.dry_run:
                # 这个机种没有金手指库：生成一个空清单，方便自己加码
                write_selection(sel_path, rom.stem, crc, [], set(), [], max_slots, core["max_codes"],
                                core.get("custom_example", "1234:56"))
            stats["nomatch"].append(str(rel))
            continue

        if loaded is None:
            picked = default_selection(cheats, default_slots, core["max_codes"], core["index_bits"],
                                       core.get("addr_shift", 0))
            custom = keep_custom
        else:
            picked, custom = loaded

        selected = [(n, d) for n, d in cheats if n in picked]
        for name, codes, on in custom:
            if on:
                try:
                    if "lr_code" in core:
                        selected.append((name, b"".join(core["lr_code"](c.strip().upper())
                                                        for c in re.split(r"[+\s,]+", codes) if c.strip())))
                    else:
                        selected.append((name, encode_custom(codes, core["platform"])))
                except ValueError as e:
                    log(f"  ! {rel}: 自定义金手指 {name}: {e}")

        # 超出上限的部分按清单顺序丢弃
        kept, total, used = [], 0, {}
        for name, data in selected:
            n = len(data) // 16
            if len(kept) >= max_slots or total + n > core["max_codes"]:
                log(f"  ! {rel}: 放不下 {name}（最多 {max_slots} 条、{core['max_codes']} 个码）")
                continue
            clash = slot_conflict(data, used, core["index_bits"], core.get("addr_shift", 0))
            if clash is not None:
                log(f"  ! {rel}: 跳过 {name}：地址 {clash:04X} 和前面已选的金手指冲突，不能同时使用")
                continue
            claim_slots(data, used, core["index_bits"], core.get("addr_shift", 0))
            kept.append((name, data))
            total += n

        title = pack_key(pack)[0] if pack else (lr_file.stem if lr_file else rom.stem)
        write_selection(sel_path, title, crc, cheats, {n for n, _ in kept}, custom, max_slots,
                        core["max_codes"], core.get("custom_example", "SXIOPO 075A:09"))

        # 金手指文件和存档放在一起：Saves/<平台>/common/<子文件夹>/<游戏名>.gg
        # Pocket 开游戏时会像读存档一样自动加载它
        cheat_path = sd / "Saves" / core["platform"] / "common" / rel.with_suffix(core["cheat_ext"])
        if inst:
            cheat_path = instance_cheat_path(sd, core, rom)
        # 清理旧版本放在 ROM 旁边的文件
        # （只有 NES 早期版本这样放过；绝不能删 ROM 本身，比如 Game Gear 的 ROM 也是 .gg）
        if core.get("legacy_cleanup"):
            for old in (rom.with_suffix(core["cheat_ext"]), rom.with_name(rom.name + core["cheat_ext"])):
                if old != rom and old.suffix.lower() not in core["rom_exts"] and old.exists():
                    old.unlink()
        preset_path = preset_root / rel.with_suffix(".json")
        if kept:
            cheat_path.parent.mkdir(parents=True, exist_ok=True)
            cheat_path.write_bytes(build_cheat_file(kept, core.get("byte_odd", False),
                                                     core.get("byte_small", False),
                                                     core.get("bytes_only", False)))
            preset_path.parent.mkdir(parents=True, exist_ok=True)
            preset_path.write_text(json.dumps(build_menu(core, base_vars, kept), indent=2), "utf-8")
            if inst:
                # instance 游戏的专属菜单位置没法确定，两个可能的位置都写一份
                alt = sd / "Presets" / core["core_dir"] / "Interact" / core["platform"] / core["core_dir"] / rel.with_suffix(".json")
                alt.parent.mkdir(parents=True, exist_ok=True)
                alt.write_text(preset_path.read_text("utf-8"), "utf-8")
            stats["written"] += 1
            log(f"  ✓ {rel}: {len(kept)} 条金手指（库里共 {len(cheats)} 条）")
        else:
            for p in (cheat_path, preset_path):
                if p.exists():
                    p.unlink()
            log(f"  - {rel}: 没有勾选金手指")

    if stats["skipped"]:
        log(f"[{key}] 跳过 {stats['skipped']} 个已有金手指的游戏（要全部重写请加 --force）")
    log(f"[{key}] 匹配到 {stats['matched']} 个游戏，写入 {stats['written']} 个")
    if stats["nomatch"]:
        log(f"[{key}] 库里没找到 {len(stats['nomatch'])} 个:")
        for r in stats["nomatch"]:
            log(f"    {r}")
    if not args.dry_run:
        log(f"[{key}] 金手指清单在: {SELECT_DIR / core['platform']}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description="Analogue Pocket 金手指同步工具")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="扫描 SD 卡并写入金手指")
    s.add_argument("sd", nargs="?", help="SD 卡根目录，例如 F:\\（不填会提示输入盘符）")
    s.add_argument("--dry-run", action="store_true", help="只显示匹配结果，不写入")
    s.add_argument("--slots", type=int, default=DEFAULT_SLOTS,
                   help=f"默认勾选的金手指条数（最多 14，默认 {DEFAULT_SLOTS}）")
    s.add_argument("--core", choices=sorted(CORES), help="只处理某个核心")
    s.add_argument("--reset", action="store_true", help="按默认规则重新勾选（保留自定义码）")
    s.add_argument("--force", action="store_true",
                   help="已经有金手指的游戏也重新写入（默认跳过，除非改过它的勾选清单）")
    s.add_argument("--db", type=Path, help="使用指定的金手指库文件夹（默认是工具旁边的 cheatdb）")
    sub.add_parser("update", help="联网下载最新金手指库到 cheatdb 文件夹")
    args = p.parse_args()

    if args.cmd == "update":
        return update_db(args)

    if not args.sd:
        if args.reset:
            log("按新的默认规则重新勾选所有游戏的金手指（你手动加的自定义码会保留）。")
        letter = input("请输入 Pocket SD 卡的盘符（例如 H）: ").strip().rstrip(":\\/")
        args.sd = letter + ":\\" if len(letter) == 1 else letter
    sd = Path(args.sd)
    if not (sd / "Cores").is_dir():
        log(f"{sd} 看起来不是 Pocket 的 SD 卡（没有 Cores 文件夹）")
        return 1
    for key, core in CORES.items():
        if args.core and key != args.core:
            continue
        sync_core(sd, key, core, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
