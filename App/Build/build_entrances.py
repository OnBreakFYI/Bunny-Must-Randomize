"""Development only: compile the entrance-test and seeded map hooks."""
import subprocess
import tempfile
from pathlib import Path
root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as temp:
    obj,exe,binary=[str(Path(temp)/name) for name in ('entrances.o','entrances.elf','entrances.bin')]
    subprocess.run(['as','--32',str(root/'entrances.S'),'-o',obj],check=True)
    subprocess.run(['ld','-m','elf_i386','-Ttext','0x317b000',obj,'-o',exe],check=True)
    subprocess.run(['objcopy','-O','binary','-j','.text',exe,binary],check=True)
    blob=Path(binary).read_bytes()
    (root.parent/'entrance_code.py').write_text('"""Generated from native_source/entrances.S."""\nCODE = bytes.fromhex(\n'+
        ''.join('    '+repr(blob[i:i+64].hex())+'\n' for i in range(0,len(blob),64))+')\n',encoding='utf-8')
    print('Generated',len(blob),'entrance-test code bytes')
