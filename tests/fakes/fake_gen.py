"""A stand-in for `ps2-gen` / `arm11-gen` in the toa-prepare tests. Writes what the real ones leave in their output folder.

PS2: `fake_gen.py - OUT --iso ISO --config CFG --stats`; 3DS: `fake_gen.py IMAGE OUT`. FAKE_CODE_SHA is the hash a 3DS
program file names (the SHA-256 of the decompressed .code)."""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
Path(os.environ["FAKE_LOG"]).open("a").write(json.dumps(["GEN"] + args) + "\n")
if args[0] == "-":
    out = Path(args[1])
    out.mkdir(parents=True)
    (out / "game_table.cpp").write_text("// table\n")
    (out / "CMakeLists.txt").write_text("# game_recomp\n")
    (out / "config.seen").write_text(Path(args[args.index("--config") + 1]).read_text())
    (out / "iso.seen").write_text(args[args.index("--iso") + 1])
else:
    out = Path(args[1])
    out.mkdir(parents=True)
    (out / "arm11_gen_0000.cpp").write_text("// code\n")
    (out / "arm11_program.cpp").write_text("const Program program = {\n    kFunctions, 1, 0x00100000u,\n    true, {%s},\n    \"TOA\",\n};\n" % ", ".join("0x" + os.environ.get("FAKE_CODE_SHA", "00" * 32)[i:i + 2] for i in range(0, 64, 2)))
    (out / "CMakeLists.txt").write_text("# 3ds-run\n")
    (out / "image.seen").write_text(Path(args[0]).read_bytes()[0x100:0x104].hex())
print("generated")
