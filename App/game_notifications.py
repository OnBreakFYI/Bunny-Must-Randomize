"""Bounded, escaped text for the game's native UTF-16 textbox parser."""
import textwrap
import native_ap


def encode_notice(text):
    # AP names are external text, never native @ commands or line terminators.
    clean = ' '.join(str(text).replace('@', '(at)').replace('\x00', '').split())
    clean = clean[:290]
    lines = textwrap.wrap(clean, width=48, break_long_words=True, break_on_hyphens=False) or ['Archipelago']
    text = '@n@r'.join(lines[:7]) + '@w@e'
    raw = text.encode('utf-16-le', errors='replace')
    if len(raw) + 2 > native_ap.TEXT_BYTES:
        # Never leave a dangling UTF-16 surrogate when a long name contains emoji.
        raw = raw[:native_ap.TEXT_BYTES-12].decode('utf-16-le', errors='ignore').encode('utf-16-le') + '@w@e'.encode('utf-16-le')
    return (raw + b'\0\0').ljust(native_ap.TEXT_BYTES, b'\0')


def show(memory, core, slot, text, received=False):
    data = encode_notice(text)
    if hasattr(memory, 'write_bytes'):
        memory.write_bytes(native_ap.TEXT_ADDR, data)
    else:  # Same write order for the test memory adapter.
        for i in range(0,len(data),4):
            memory.write_u32(native_ap.TEXT_ADDR+i, int.from_bytes(data[i:i+4], 'little'))
    memory.write_u32(core.IMAGE_BASE+core.OFF_MESSAGE_ID+slot*4,
                     native_ap.RECEIVE_MESSAGE if received else native_ap.CHECK_MESSAGE)
    memory.write_u32(core.IMAGE_BASE+core.OFF_MESSAGE_ACTIVE+slot*4, 0x1000)
