"""Linux x86 verification against the user's supported original game executable."""
import sys,struct,shutil,subprocess,tempfile,os,shlex
from pathlib import Path
app=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(app))
import BMD_Randomizer as core
import boss_rush as rush

def verify(original):
    assert core.sha256(original)==core.SUPPORTED_EXE_SHA256
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        def run(*args):subprocess.run(args,check=True,cwd=folder)
        for easy,shuffled in [(True,False),(False,False),(True,True),(False,True)]:
            exe=folder/'game.exe'
            shutil.copyfile(original,exe)
            core.patch_runtime_exe(exe)
            core.set_native_session_hooks(True,exe)
            plan=rush.make_schedule(core,'verification',easy,shuffled)
            rush.configure(exe,plan,'verification',0)
            data=exe.read_bytes()
            pe=struct.unpack_from('<I',data,60)[0]
            table=pe+24+struct.unpack_from('<H',data,pe+20)[0]
            def region(va,n):
                for i in range(struct.unpack_from('<H',data,pe+6)[0]):
                    _,rva,size,offset=struct.unpack_from('<4I',data,table+i*40+8)
                    rel=va-0x400000-rva
                    if 0<=rel and rel+n<=size:return data[offset+rel:offset+rel+n]
                raise ValueError(hex(va))
            # Native save-point loop and the complete corresponding slot loader.
            text=bytearray([0xcc])*0x40000
            for va,n in [(0x426aa9,0xba),(0x4249c0,0x590),(0x423d9b,0x98),(0x433be0,147)]:
                text[va-0x400000:va-0x400000+n]=region(va,n)
            # Capture the sprite passed to the native draw call, before contact.
            text[0x3450:0x3453]=bytes.fromhex('89f8c3')
            text[0x23e33:0x23e37]=bytes.fromhex('83c404c3')
            for at in (0x406800,0x406ad0,0x43cbe0):text[at-0x400000]=0xc3
            text[0x7070:0x7076]=bytes.fromhex('b801000000c3')
            (folder/'game.bin').write_bytes(text)
            (folder/'payload.bin').write_bytes(region(0x3180000,8192))
            state=bytearray(region(rush.STATE,16384))
            queued=rush.pack_schedule(rush.make_schedule(core,'next seed',not easy,not shuffled),'next attempt')
            state[12288:12288+len(queued)]=queued
            (folder/'state.bin').write_bytes(state)
            symbols='\n'.join(f'.global {k}\n.set {k},{v}' for k,v in rush.SYMBOLS.items() if k.startswith('rush_'))
            (folder/'probe.S').write_text('''
.section .game,"ax"
.incbin "game.bin"
 .section .drawstate,"aw",@nobits
.space 0x44000
.section .geometry,"aw",@nobits
.space 4096
.section .entities,"aw",@nobits
.space 0x20000
.section .globals,"aw",@nobits
.space 0x1000
.section .savebuf,"aw",@nobits
.space 0x2000
.section .mailbox,"aw",@nobits
.space 4096
.section .payload,"ax"
.incbin "payload.bin"
.section .state,"aw"
.incbin "state.bin"
.text
.intel_syntax noprefix
.global _start,pickup,save,load
_start: call verify
 mov ebx,eax
 mov eax,1
 int 0x80
.global draw_item
draw_item:
 push ebp
 mov ebp,esp
 sub esp,0x48
 push ebx
 push esi
 push edi
 lea eax,[ebp+8]
 mov [esp+0x44],eax
 jmp 0x426aa9
pickup: push edi
 mov edi,[esp+8]
 call 0x4249c0
 pop edi
 ret
save: pushad
 xor eax,eax
 mov ecx,1
 mov edx,2
 call 0x423d9b
 popad
 ret
load: pushad
 xor eax,eax
 call 0x433be0
 mov dword ptr [0x317c220],0
 mov dword ptr [0x317c208],0
 popad
 ret
'''+symbols+'\n')
            (folder/'test.ld').write_text('''ENTRY(_start)
SECTIONS {
.game 0x400000 : { *(.game) }
.drawstate 0xb89000 : { *(.drawstate) }
.geometry 0xbef000 : { *(.geometry) }
.entities 0xf60000 : { *(.entities) }
.globals 0x1e29000 : { *(.globals) }
.savebuf 0x3174000 : { *(.savebuf) }
.mailbox 0x317a000 : { *(.mailbox) }
.state 0x317c000 : { *(.state) }
.payload 0x3180000 : { *(.payload) }
.text 0x8048000 : { *(.text*) *(.rodata*) }
}''')
            run('as','--32','probe.S','-o','probe.o')
            run('gcc','-m32','-Os','-ffreestanding','-fno-pie','-fno-pic','-fno-stack-protector','-c',
                str(app/'Build/rush_probe.c'),'-o','test.o')
            run('ld','-m','elf_i386','-T','test.ld','test.o','probe.o','-o','verify')
            run(*shlex.split(os.environ.get('I386_RUNNER','')),str(folder/'verify'))
            print('Both campaigns passed:', 'Easy' if easy else 'Hard','shuffled' if shuffled else 'standard')

if __name__=='__main__':verify(Path(sys.argv[1]).resolve())
