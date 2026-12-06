.intel_syntax noprefix
.code32
.section .text.entry,"ax"
.global frame,commit,offer,take,stationary,attack,shutter,load_start
.macro preserved target
 pushfd
 pushad
 call \target
 popad
 popfd
.endm
.global simulation_tick
simulation_tick:
 preserved rush_after
 jmp 0x43cde0
frame:
 preserved rush_tick
 call 0x440b40
 preserved rush_after
 ret
commit:
 preserved rush_route
 mov edx,[ecx*4+0xf6aba8]
 jmp 0x42a252
offer:
 pushad
 push dword ptr [edi*4+0xf70c88]
 call rush_offer
 add esp,4
 mov [esp+28],eax
 popad
 test eax,eax
 js hide
 jmp 0x4249d7
hide:
 mov eax,edi
 add esp,0x20
 jmp 0x43cbe0
take:
 pushad
 push edi
 push dword ptr [edi*4+0xf70c88]
 call rush_take
 add esp,8
 cmp eax,1
 je special
 cmp eax,2
 je exhausted
 popad
 cmp ebp,22
 jne ordinary_take
 jmp 0x424c8c
ordinary_take:
 jmp 0x424ced
special:
 popad
 jmp 0x424eaa
exhausted:
 popad
 jmp 0x424ecb
# The native idle renderer reads the map ID separately from simulation.
# Resolve markers here, then let the game select the campaign-specific icon.
.global draw_offer
draw_offer:
 cmp eax,100
 jb native_icon
 cmp eax,103
 ja native_icon
 push eax
 call rush_offer
 add esp,4
 test eax,eax
 js hidden_icon
native_icon:
 cmp eax,63
 jle normal_icon
 jmp 0x426ab4
normal_icon:
 jmp 0x426abc
hidden_icon:
 jmp 0x426b5c
stationary:
 cmp dword ptr [edi*4+0xf70c88],100
 jb ordinary
 cmp dword ptr [edi*4+0xf70c88],103
 jbe static_pickup
ordinary:
 cmp ebp,12
 jle ordinary_low
 cmp ebp,18
 jmp 0x424ad1
ordinary_low:
 jmp 0x424ad3
static_pickup:
 jmp 0x424c55
attack:
 # Supply exactly N set bits to the original attack calculation.
 push ecx
 mov ecx,[esi*4+0xf760e8]
 shr ecx,8
 and ecx,7
 mov esi,1
 shl esi,cl
 dec esi
 shl esi,8
 pop ecx
 jmp 0x44bd05
shutter:
 pushad
 call rush_open_shutters
 test eax,eax
 popad
 jnz cleared_shutter
 mov eax,[esi*4+0xf70c88]
 jmp 0x424517
cleared_shutter:
 mov dword ptr [esi*4+0xf70fa8],0
 mov dword ptr [esi*4+0xf712c8],0
 mov dword ptr [esi*4+0xf715e8],0
 mov dword ptr [esi*4+0xf6e3e8],0
 mov dword ptr [esi*4+0xf70968],56
 ret
# The save-point dispatcher supplies the entity index in eax.
.global save_actor
save_actor:
 mov ecx,[0x1e298a0]
 cmp ecx,200
 jae normal_save
 cmp dword ptr [ecx*4+0xf70328],43
 je remove_save
normal_save:
 jmp 0x423a60
remove_save:
 jmp 0x43cbe0
.global before_menu
before_menu:
 preserved rush_before_menu
 jmp 0x433c80
load_start:
 pushfd
 mov dword ptr [0x317c220],0
 mov dword ptr [0x317c208],0
 popfd
 mov [ecx*4+0xf6cae8],edx
 preserved rush_selected
 jmp 0x42a147
