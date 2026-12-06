"""Development only: regenerate native_code.py with GNU binutils, never at runtime."""
import subprocess
import tempfile
from pathlib import Path
root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    obj, exe, binary = [str(Path(tmp)/name) for name in ('hooks.o','hooks.elf','hooks.bin')]
    subprocess.run(['as','--32',str(root/'hooks.S'),'-o',obj],check=True)
    subprocess.run(['ld','-m','elf_i386','-Ttext','0x3179000',obj,'-o',exe],check=True)
    subprocess.run(['objcopy','-O','binary','-j','.text',exe,binary],check=True)
    blob = Path(binary).read_bytes()
    (root.parent/'native_code.py').write_text('"""Generated from native_source/hooks.S; no runtime assembler dependency."""\nCODE = bytes.fromhex(\n'+''.join('    '+repr(blob[i:i+64].hex())+'\n' for i in range(0,len(blob),64))+')\n',encoding='utf-8')
    print('Generated',len(blob),'native code bytes')
