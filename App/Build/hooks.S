.intel_syntax noprefix
.code32
.section .text
.equ STATE, 0x317a000
.equ CLEANUP, 0x424eaa
.equ RECORD, 0x3179280
# Same slot flag the native player dispatcher uses to select the campaign.
.macro load_campaign reg
    mov \reg, dword ptr [0x1e298a0]
    mov \reg, dword ptr [\reg*4+0xf6cae8]
    shr \reg, 9
    and \reg, 1
.endm

.macro test_chelsea
    push eax
    mov eax, dword ptr [0x1e298a0]
    test byte ptr [eax*4+0xf6cae9], 2
    pop eax
.endm

.global _start
_start:
# Weapon collision: AP receipts unlock pickups; collision itself never emits a native popup.
    cmp dword ptr [STATE], 0
    je weapon_vanilla
    pushad
    mov eax, 1
    lea ebx, [ebp-13]
    xor edx, edx
    call RECORD
    lea ecx, [ebp-13]
    mov eax, 1
    shl eax, cl
    or dword ptr [STATE+8], eax
    mov dword ptr [0x7121f4], ecx
    inc dword ptr [0x7121f8]
    cmp dword ptr [STATE], 1
    jne weapon_done
    test dword ptr [STATE+4], eax
    jz weapon_done
    # Native equip sound/animation, then equip + ownership bit without its popup.
    lea esi, [ebp+9]
    mov eax, 0x406ad0
    call eax
    mov ecx, dword ptr [0x1e29f00]
    lea eax, [ebp-13]
    mov dword ptr [ecx*4+0xf72268], eax
    lea ecx, [ebp+11]
    mov eax, 1
    shl eax, cl
    mov edx, dword ptr [0x1e298a0]
    or dword ptr [edx*4+0xf76a48], eax
weapon_done:
    popad
    jmp CLEANUP
weapon_vanilla:
    lea esi, [ebp+9]
    mov eax, 0x406ad0
    call eax
    jmp 0x424d30
.org 256
# Preserve native boss/Chelsea flags; bypass only Bunny weapon flag tests.
spawn:
    cmp ecx, 24
    jb spawn_native
    cmp ecx, 28
    ja spawn_native
    test_chelsea
    jne spawn_native
    jmp 0x406e4c
spawn_native:
    test dword ptr [ebx*4+0xf76a48], eax
    jmp 0x406e33
.org 384
drop:
    cmp ecx, 24
    jb drop_native
    cmp ecx, 28
    ja drop_native
    test_chelsea
    jne drop_native
    jmp 0x440f78
drop_native:
    test dword ptr [edx*4+0xf76a48], esi
    jmp 0x440f72
.org 512
marker:
    # Campaign choice is external; unselected characters retain vanilla pickups.
    cmp dword ptr [STATE+16], 2
    je marker_check
    push eax
    load_campaign eax
    cmp eax, dword ptr [STATE+16]
    pop eax
    jne marker_native
marker_check:
    cmp ebp, 9
    jne marker_native
    pushad
    mov eax, 2
    mov ebx, dword ptr [edi*4+0xf6aba8]
    mov edx, dword ptr [edi*4+0xf6aec8]
    call RECORD
    popad
    jmp CLEANUP
marker_native:
    cmp ebp, 22
    jne marker_other
    jmp 0x424c8c
marker_other:
    jmp 0x424ced
.org 640
recorder:
    mov esi, dword ptr [STATE+12]
    inc esi
    mov edi, esi
    and edi, 127
    imul edi, edi, 24
    add edi, STATE+128
    mov dword ptr [edi+20], 0
    mov dword ptr [edi], eax
    mov dword ptr [edi+12], ebx
    mov dword ptr [edi+16], edx
    load_campaign eax
    mov dword ptr [edi+4], eax
    mov eax, dword ptr [0x162081c]
    mov dword ptr [edi+8], eax
    mov dword ptr [edi+20], esi
    mov dword ptr [STATE+12], esi
    ret
.org 768
# Torch weapon drop was suppressed when its weapon matched the equipped weapon.
# EAX is drop weapon+1. This guard is installed only for AP weapon-check modes.
torch:
    test_chelsea
    jne torch_native
    cmp eax, 1
    jb torch_native
    cmp eax, 5
    ja torch_native
    test bl, bl
    jmp 0x408068
 torch_native:
    cmp eax, edx
    je torch_skip
    test bl, bl
    jmp 0x408068
 torch_skip:
    jmp 0x40808b
.org 896
# Native text reader: copy our reserved UTF-16 notification into its normal buffer.
# Every other message keeps the game's original file reader.
text_read:
    cmp dword ptr [esp+4], 0x424D4401
    je text_custom
    cmp dword ptr [esp+4], 0x424D4402
    je text_custom
    sub esp, 0x200
    jmp 0x42e496
text_custom:
    pushfd
    pushad
    cld
    mov esi, STATE+3200
    mov edi, ebx
    mov ecx, 192
    rep movsd
    popad
    popfd
    ret
.org 1024
# Same native textbox/parser for both directions; fix only our reserved IDs' Y.
position:
    cmp esi, 0x424D4402
    je position_top
    cmp esi, 0x424D4401
    jne position_native
    mov dword ptr [esp+0x18], 0x168
    test byte ptr [0x3174400], 2
    jz position_native
    mov dword ptr [esp+0x18], 0x118
    jmp position_native
position_top:
    mov dword ptr [esp+0x18], 0x28
position_native:
    push esi
    lea ebx, [esp+0x844]
    jmp 0x42ea03
.org 1152
# Native IDs >=200 use another renderer. Route ONLY private AP sentinels to text.
dispatch:
    cmp eax, 0x424D4401
    je dispatch_text
    cmp eax, 0x424D4402
    je dispatch_text
    cmp eax, 200
    jge dispatch_other
dispatch_text:
    jmp 0x440e9c
dispatch_other:
    jmp 0x440ea4

# Native map and percentage displays. The real ownership/save words are never
# swapped or written by these hooks. State +3968 is 0=vanilla, 1=local, 2=AP;
# +3972 holds physical percentage counts; +4004 holds map check words.
.org 1216
map_low:
    push ecx
    push edx
    xor edx, edx
    call map_predicate
    pop edx
    pop ecx
    test al, al
    jmp 0x42ddc4
.org 1280
map_high:
    push ecx
    push edx
    mov edx, 1
    call map_predicate
    pop edx
    pop ecx
    test al, al
    jmp 0x42dfdb
.org 1344
map_predicate:
    cmp dword ptr [STATE+3968], 2
    je map_ap
    cmp dword ptr [STATE+3968], 1
    je map_local
map_native:
    mov ecx, dword ptr [esp+8]
    test edx, edx
    jnz map_native_high
    test dword ptr [ecx*4+0xf76728], eax
    setne al
    ret
map_native_high:
    test dword ptr [ecx*4+0xf6be68], eax
    setne al
    ret
map_local:
    test edx, edx
    jnz map_local_high
    test dword ptr [ecx*4+0xf76728], eax
    sete al
    ret
map_local_high:
    test dword ptr [ecx*4+0xf6be68], eax
    sete al
    ret
map_ap:
    # Derive campaign from the current coordinate-table pointer. The map's
    # earlier campaign-offset stack slot has already been reused for tint.
    lea ecx, [esi*8+0x6e9548]
    cmp edi, ecx
    setne cl
    movzx ecx, cl
    cmp dword ptr [STATE+16], 2
    je map_selected
    cmp dword ptr [STATE+16], ecx
    jne map_native
map_selected:
    lea ecx, [ecx*8+STATE+4004]
map_test_collection:
    test dword ptr [ecx+edx*4], eax
    sete al
    ret

.org 1536
menu_count:
    cmp dword ptr [STATE+3968], 2
    jne menu_count_native
    cmp dword ptr [STATE+16], 2
    je menu_count_ap
    cmp dword ptr [STATE+16], edi
    jne menu_count_native
menu_count_ap:
    call collection_count
    ret
menu_count_native:
    add ecx, 0x10000
    jmp 0x430ed6

.org 1600
collection_count:
    push ecx
    push edx
    push ebx
    xor eax, eax
    cmp edi, 1
    ja collection_count_done
    lea edx, [edi*8+STATE+3972]
    mov ecx, dword ptr [edx]
    call count_bits
    mov ecx, dword ptr [edx+4]
    call count_bits
collection_count_done:
    pop ebx
    pop edx
    pop ecx
    ret
count_bits:
    test ecx, ecx
    jz count_bits_done
count_bits_loop:
    lea ebx, [ecx-1]
    and ecx, ebx
    inc eax
    test ecx, ecx
    jnz count_bits_loop
count_bits_done:
    ret

.org 1728
result_count:
    cmp dword ptr [STATE+3968], 2
    jne result_count_done
    load_campaign edi
    cmp dword ptr [STATE+16], 2
    je collection_count
    cmp dword ptr [STATE+16], edi
    je collection_count
result_count_done:
    ret

.org 1792
result_display_b:
    mov ebx, dword ptr [esp+0x24]
    pushad
    mov eax, ebx
    call result_count
    mov dword ptr [esp+16], eax
    popad
    add ebx, ebx
    jmp 0x4318c6
.org 1856
result_display_a:
    mov eax, dword ptr [esp+0x24]
    pushad
    call result_count
    mov dword ptr [esp+28], eax
    popad
    push 0
    jmp 0x432f2c

# Background visibility is display-only. Read the native exploration bit first;
# add only real room cells from the read-only bitmap, never write visited flags.
.org 1920
map_rooms:
    test dword ptr [ecx], edx
    jnz map_room_visible
    pushad
    call map_background_enabled
    test eax, eax
    jz map_room_native
    mov eax, ebx
    and eax, 0x3ff
    shr eax, 5
    test ebx, 0x400
    jz map_room_bank
    add eax, 28
map_room_bank:
    test dword ptr [eax*4+0x3179f00], edx
    jz map_room_native
    popad
map_room_visible:
    jmp 0x42db7d
map_room_native:
    popad
    cmp byte ptr [esp+0x13], 0
    jmp 0x42db77

.org 2048
map_background_enabled:
    mov eax, dword ptr [STATE+3968]
    cmp eax, 1
    je map_background_yes
    cmp eax, 2
    jne map_background_no
    cmp dword ptr [STATE+16], 2
    je map_background_yes
    mov eax, ebx
    shr eax, 10
    and eax, 1
    cmp eax, dword ptr [STATE+16]
    jne map_background_no
map_background_yes:
    mov eax, 1
    ret
map_background_no:
    xor eax, eax
    ret

.org 2112
map_room_tint:
    pushfd
    pushad
    call map_background_enabled
    test eax, eax
    jz map_room_tint_done
    mov eax, ebx
    and eax, 0x3ff
    mov ecx, eax
    and ecx, 31
    mov edx, 0x80000000
    shr edx, cl
    shr eax, 5
    imul eax, eax, 0x320
    mov ecx, dword ptr [0x1e298a0]
    lea eax, [eax+ecx*4+0xf70c88]
    test dword ptr [eax], edx
    jnz map_room_tint_done
    # RGBA packed with alpha in the low byte. Keep the map's native fade.
    and dword ptr [esp+28], 0xff
    or dword ptr [esp+28], 0x66666600
map_room_tint_done:
    popad
    popfd
    mov dword ptr [esi+0xb899c0], eax
    jmp 0x42dc26

.org 2240
map_item_tint:
    pushfd
    pushad
    mov eax, dword ptr [STATE+3968]
    cmp eax, 1
    je map_item_white
    cmp eax, 2
    jne map_item_tint_done
    # Original stack +40 is map item index, +30 the coordinate pointer.
    mov edx, dword ptr [esp+0x64]
    lea eax, [edx*8+0x6e9548]
    cmp eax, dword ptr [esp+0x54]
    setne al
    movzx eax, al
    cmp dword ptr [STATE+16], 2
    je map_item_hint
    cmp eax, dword ptr [STATE+16]
    jne map_item_tint_done
map_item_hint:
    lea eax, [eax*8+STATE+3988]
    mov ecx, edx
    shr edx, 5
    and ecx, 31
    mov ebx, 1
    shl ebx, cl
    test dword ptr [eax+edx*4], ebx
    jz map_item_white
    mov ebx, 0xff000000
    jmp map_item_apply
map_item_white:
    mov ebx, 0xffffff00
map_item_apply:
    and dword ptr [esp+28], 0xff
    or dword ptr [esp+28], ebx
map_item_tint_done:
    popad
    popfd
    mov dword ptr [esi+0xb899c0], eax
    jmp 0x42de74
