.intel_syntax noprefix
.section .text
.equ STATE, 0x317c000

commit_exit:
    pushfd
    pushad
    mov edi, dword ptr [0x1e29f00]
    call route_exit
    popad
    popfd
    mov edx, dword ptr [ecx*4+0xf6aba8]
    jmp 0x42a252

.org 128
route_exit:
    cmp dword ptr [STATE], 0x32544e45
    jne route_return
    inc dword ptr [STATE+68]
    mov dword ptr [STATE+72], 0
    # Recall/death revival uses this same commit after restoring the room-entry
    # snapshot. Its packed direction still looks like a door, but pending state
    # 4 is a reload; only state 3 represents an actual new doorway crossing.
    mov ebp, dword ptr [0x1e298a0]
    cmp ebp, 200
    jae route_return
    cmp dword ptr [ebp*4+0xf6c4a8], 3
    je route_transition
    mov dword ptr [STATE+72], 1
    mov dword ptr [STATE+8192+72], 1
    ret
route_transition:
    test byte ptr [ebp*4+0xf6cae9], 2
    jz select_standard
    cmp dword ptr [STATE+8192+80], 0
    jne chelsea_route
select_standard:
    cmp dword ptr [STATE+128], 0
    jne test_pair
    cmp dword ptr [STATE+80], 0
    jne persistent_route
    mov ecx, dword ptr [STATE+4]
    test ecx, ecx
    jz route_return
    cmp edi, 200
    jae route_return
    mov ebp, dword ptr [0x1e298a0]
    cmp ebp, 200
    jae route_return
    # This shared commit also accepts scripted transfers. Route only normal
    # doorway transitions, identified by native direction codes9..12.
    mov eax, dword ptr [ebp*4+0xf6aba8]
    mov dword ptr [STATE+76], eax
    shr eax, 18
    sub eax, 9
    cmp eax, 3
    jbe route_door
    mov dword ptr [STATE+72], 1
    ret
route_door:
    # Snapshot the packet; publish/consume uses its unique nonzero token.
    sub esp, 20
    mov eax, dword ptr [STATE+8]
    mov dword ptr [esp], eax
    mov edx, dword ptr [ebp*4+0xf6cae8]
    shr edx, 9
    and edx, 1
    cmp eax, edx
    je route_campaign
    mov dword ptr [STATE+72], 2
    jmp route_cancel
route_campaign:
    cmp eax, 1
    ja route_cancel
    mov edx, dword ptr [STATE+12]
    mov dword ptr [esp+4], edx
    add eax, 85
    cmp edx, eax
    ja route_cancel
    mov eax, dword ptr [STATE+16]
    mov dword ptr [esp+8], eax
    sub eax, 9
    cmp eax, 3
    ja route_cancel
    mov eax, dword ptr [STATE+20]
    mov dword ptr [esp+12], eax
    mov eax, dword ptr [STATE+24]
    mov dword ptr [esp+16], eax
    mov eax, ecx
    xor edx, edx
    lock cmpxchg dword ptr [STATE+4], edx
    jne route_cancel
    mov dword ptr [STATE+36], 0
    # Record the physical source before replacing its transition fields.
    mov eax, dword ptr [ebp*4+0xf70328]
    mov dword ptr [STATE+40], eax
    mov eax, dword ptr [edi*4+0xf75148]
    imul edx, dword ptr [0xbef4c8], 640
    sub eax, edx
    mov dword ptr [STATE+44], eax
    mov eax, dword ptr [edi*4+0xf75468]
    imul edx, dword ptr [0xbef4cc], 448
    sub eax, edx
    mov dword ptr [STATE+48], eax
    mov eax, dword ptr [ebp*4+0xf6aba8]
    shr eax, 18
    mov dword ptr [STATE+52], eax
    mov eax, dword ptr [esp+8]
    shl eax, 18
    or eax, dword ptr [esp+4]
    mov dword ptr [ebp*4+0xf6aba8], eax
    mov eax, dword ptr [esp+12]
    mov dword ptr [edi*4+0xf75148], eax
    mov eax, dword ptr [esp+16]
    mov dword ptr [edi*4+0xf75468], eax
    # A test landing starts without incoming momentum.
    mov dword ptr [edi*4+0xf74b08], 0
    mov dword ptr [edi*4+0xf74e28], 0
    mov eax, dword ptr [esp+4]
    mov dword ptr [STATE+56], eax
    mov eax, dword ptr [esp]
    mov dword ptr [STATE+64], eax
    mov dword ptr [STATE+36], ecx
route_cancel:
    add esp, 20
route_return:
    ret

.macro persistent base,campaign
    cmp edi, 200
    jae route_return
    mov ebp, dword ptr [0x1e298a0]
    cmp ebp, 200
    jae route_return
    mov ebx, dword ptr [ebp*4+0xf6aba8]
    mov dword ptr [\base+76], ebx
    shr ebx, 18
    sub ebx, 9
    cmp ebx, 3
    ja route_return
    add ebx, 9
    mov eax, dword ptr [ebp*4+0xf70328]
    mov dword ptr [\base+40], eax
    mov eax, dword ptr [edi*4+0xf75148]
    imul edx, dword ptr [0xbef4c8], 640
    sub eax, edx
    mov dword ptr [\base+44], eax
    mov eax, dword ptr [edi*4+0xf75468]
    imul edx, dword ptr [0xbef4cc], 448
    sub eax, edx
    mov dword ptr [\base+48], eax
    mov dword ptr [\base+52], ebx
    cmp ebx, 9
    je route_y_\@
    cmp ebx, 11
    je route_y_\@
    mov edx, dword ptr [\base+44]
    jmp route_find_\@
route_y_\@:
    mov edx, dword ptr [\base+48]
route_find_\@:
    mov esi, \base+256
    mov ecx, dword ptr [\base+80]
    cmp ecx, 240
    ja route_return
route_scan_\@:
    mov eax, dword ptr [\base+40]
    cmp eax, dword ptr [esi]
    jne route_next_\@
    cmp ebx, dword ptr [esi+4]
    jne route_next_\@
    cmp edx, dword ptr [esi+8]
    jl route_next_\@
    cmp edx, dword ptr [esi+12]
    jge route_next_\@
    mov eax, dword ptr [esi+20]
    shl eax, 18
    or eax, dword ptr [esi+16]
    mov dword ptr [ebp*4+0xf6aba8], eax
    mov eax, dword ptr [esi+24]
    mov dword ptr [edi*4+0xf75148], eax
    mov eax, dword ptr [esi+28]
    mov dword ptr [edi*4+0xf75468], eax
    # Sticky bit per native route row; the launcher can miss a poll without
    # losing any discoveries, even for two crossings of the same room pair.
    mov eax, esi
    sub eax, \base+256
    shr eax, 5
    bts dword ptr [\base+96], eax
    mov eax, dword ptr [esi+16]
    .if !\campaign
    cmp eax, 20
    je stable_landing_\@
    cmp eax, 23
    je stable_landing_\@
    cmp eax, 71
    jne preserve_motion_\@
stable_landing_\@:
    cmp dword ptr [esi+20], 12
    jne preserve_motion_\@
    mov dword ptr [edi*4+0xf74b08], 0
    mov dword ptr [edi*4+0xf74e28], 0
    .endif
preserve_motion_\@:
    # Opposite-facing doors preserve the crossing direction. Keep the native
    # velocity snapshot and ALL player state, including facing, unchanged.
    mov eax, dword ptr [esi+16]
    mov dword ptr [\base+56], eax
    mov dword ptr [\base+64], \campaign
    inc dword ptr [\base+36]
    ret
route_next_\@:
    add esi, 32
    dec ecx
    jnz route_scan_\@
    mov dword ptr [\base+72], 3
    ret

.endm

.org 1024
persistent_route:
    test byte ptr [ebp*4+0xf6cae9], 2
    jnz route_return
    persistent STATE,0

.org 2048
arena_door:
    pushfd
    pushad
    mov eax, dword ptr [0x1e298a0]
    test byte ptr [eax*4+0xf6cae9], 2
    jnz arena_chelsea
    cmp dword ptr [STATE+80], 0
    je arena_native
    jmp arena_check
arena_chelsea:
    cmp dword ptr [STATE+8192+80],0
    je arena_native
arena_check:
    cmp dword ptr [eax*4+0xf70328], 79
    jne arena_native
    test dword ptr [eax*4+0xf76a48], 0x4000
    je arena_native
    # Chelsea's actual defeat bit opens BOTH arena shutters. Collision bounds
    # and their open animation are reset each tick, including after reload.
    mov dword ptr [esi*4+0xf70fa8], 0
    mov dword ptr [esi*4+0xf712c8], 0
    mov dword ptr [esi*4+0xf715e8], 0
    mov dword ptr [esi*4+0xf6e3e8], 0
    mov dword ptr [esi*4+0xf70968], 56
    popad
    popfd
    ret
arena_native:
    popad
    popfd
    mov eax, dword ptr [esi*4+0xf70c88]
    jmp 0x424517

# Two immutable packet banks, published by a single generation-word write.
# The second row lands at the lower room. The first crossing stages there.
.org 2400
test_pair:
    test byte ptr [ebp*4+0xf6cae9], 2
    jz route_return
    cmp edi, 200
    jae route_return
    mov ebx, dword ptr [ebp*4+0xf6aba8]
    shr ebx, 18
    lea eax, [ebx-9]
    cmp eax, 3
    ja route_return
    mov ecx, dword ptr [STATE+128]
    test ecx, ecx
    jz route_return
    mov esi, ecx
    and esi, 1
    shl esi, 6
    add esi, STATE+7936
    cmp ecx, dword ptr [STATE+132]
    jne pair_stage
    mov eax, dword ptr [ebp*4+0xf70328]
    cmp eax, dword ptr [esi]
    je pair_source
    add esi, 32
    cmp eax, dword ptr [esi]
    jne route_return
pair_source:
    cmp ebx, dword ptr [esi+4]
    jne route_return
    mov eax, dword ptr [edi*4+0xf75148]
    imul edx, dword ptr [0xbef4c8], 640
    sub eax, edx
    cmp eax, dword ptr [esi+8]
    jl route_return
    cmp eax, dword ptr [esi+12]
    jge route_return
    jmp pair_apply
pair_stage:
    add esi, 32
pair_apply:
    mov eax, dword ptr [esi+20]
    shl eax, 18
    or eax, dword ptr [esi+16]
    mov ebx, dword ptr [esi+24]
    mov edx, dword ptr [esi+28]
    cmp ecx, dword ptr [STATE+128]
    jne route_return
    cmp ecx, dword ptr [STATE+132]
    je pair_commit
    mov dword ptr [edi*4+0xf74b08], 0
    mov dword ptr [edi*4+0xf74e28], 0
    mov dword ptr [STATE+132], ecx
pair_commit:
    mov dword ptr [ebp*4+0xf6aba8], eax
    mov dword ptr [edi*4+0xf75148], ebx
    mov dword ptr [edi*4+0xf75468], edx
    ret

.org 3072
chelsea_route:
    mov dword ptr [STATE+8192+72],0
    persistent (STATE+8192),1

# The shared room loader has selected the live slot and has not yet tested
# the zone ID. Apply this on load so a fresh game and a restored save agree.
.org 3840
zone_intros_seen:
    mov eax, dword ptr [0x1e298a0]
    or byte ptr [eax*4+0xf76a48], 0xfc
    mov eax, dword ptr [0xbef4d8]
    jmp 0x43da4c
