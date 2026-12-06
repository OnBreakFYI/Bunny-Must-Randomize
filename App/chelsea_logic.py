"""Chelsea room-local movement. Source 0 denotes the spawn inside room 0."""
from dataclasses import dataclass

VERTICAL_X_OFFSETS = {(70, 2): -16}

@dataclass(frozen=True)
class Gear:
    items: frozenset
    easy: bool
    def __post_init__(self):
        items=self.items
        mana=len(items.intersection(range(22,32)))
        object.__setattr__(self, 'mana', mana)
        for name,i in [('ladder',0),('grenade',1),('boots',2),('pin',4),('wrath',6),('lord',7)]:
            object.__setattr__(self,name,i in items and (i in (2,4) or mana>= {6:2,7:1}.get(i,1)))
        object.__setattr__(self,'climb',self.ladder or self.pin)
        object.__setattr__(self,'health',len(items.intersection(range(12,20))))
        object.__setattr__(self,'elixirs',len(items.intersection(range(40,60))))

    @property
    def ready_for_dechronus(self):
        return self.grenade and (not self.easy or self.total_health + self.mana + self.elixirs >= 6)

    @property
    def total_health(self):
        return 2 + self.health


ORB_DOORS = {(3,1):65,(3,3):64,(11,5):66,(12,3):64,(12,5):65,(20,1):67,
           (35,3):66,(41,2):66,(48,2):67,(53,3):65,(61,1):64}


def gate(r,n,g,events):
    color = ORB_DOORS.get((r,n))
    if color is not None:return color in g.items
    if (r,n)==(0,2):return g.grenade or 13 in events
    if (r,n) in ((3,2),(12,2),(24,1),(26,2),(39,2),(53,1)):return g.grenade
    if (r,n)==(78,2):return g.wrath and 64 in g.items
    return True

def room26_save_escape(gear):
    return gear.ladder or (gear.pin and gear.wrath)


def room3_can_reach_upper(arrival, destination, gear):
    if arrival in (2, 3, 6) and destination in (1, 4, 5):
        # The destructible wall separates the three bottom entrances from E5 and above.
        return gear.ladder or gear.wrath
    return destination not in (1, 4) or arrival in (1, 4) or gear.climb


def traverse(r,a,b,g,e,*,physical=False):
    if r==80 and a!=b and 2 in (a,b):return False
    if not gate(r,b,g,e) and not (physical and a==b):return False
    # Gate requirements describe passing the obstruction into the room.
    # On the threshold side, a return uses the same doorway without crossing
    # the obstruction. Explicit drops and sealed pockets below override it.
    if r in (15,17) and not g.climb:return False
    if r==6 and not (g.climb or g.grenade):return False
    if (r,b)==(36,1) and not g.climb:return False
    if (r,b)==(36,2) and not g.grenade:return False
    if (r,b)==(75,1) and not g.grenade:return False
    if r==57 and not (g.grenade or g.wrath):return False
    if (r,a)==(72,2) and not (g.grenade or 72 in e):return False
    if (r,a)==(78,2) and not g.pin:return False
    if (r,a,b)==(60,2,2) and not g.pin:return False
    if a==b:
        if (r,b) in ((18,4),(43,3)):return g.climb
        if (r,b)==(0,3):return g.climb or not g.easy
        if r==27:return g.pin
        if (r,b)==(8,2):return g.climb
        return True
    if a and (r,a)!=(3,2) and not gate(r,a,g,e):return False
    climb=g.climb
    if r==0:return b!=3 or climb or not g.easy
    if r==1:return g.grenade or 13 in e
    if r==3:return room3_can_reach_upper(a,b,g)
    if r==6:return climb or g.grenade
    if r==7:return g.ladder or g.lord
    if r==8:return b!=2 and (b!=3 or a==2 or not g.easy) or climb
    if r==11:return b!=2 and (a!=2 or g.grenade) and (b not in (3,4) or a in (3,4) or g.ladder or g.wrath)
    if r==16:return b!=2 or climb
    if r==18:
        if b==4 and not climb:return False
        if a!=2 and (b!=2 or not g.easy):return True
        return g.total_health>=4 or g.elixirs or (g.boots and (b!=4 or g.ladder))
    if r==19:return a!=2 or g.wrath and g.pin
    if r==26:
        if a==3 and not climb:return False
        if b==1:return room26_save_escape(g)
        return b==3 or climb
    if r==27:return g.pin
    if r==28:return 3 not in (a,b)
    if r==31:return b!=2 or climb
    # The lower approach to the upper-right passage failed in the reported
    # Ladder + first mana opening. Use the documented stronger alternative
    # for required routes until the Ladder approach can be reproduced.
    if r==32:return b!=1 or g.pin and g.wrath or physical and g.ladder
    if r==34:return 2 not in (a,b) and (b!=1 or g.ladder or g.wrath)
    if r==35:return (a!=4 or climb) and (b not in (2,3) or not g.easy or a in (2,3) or climb)
    if r==36:return True
    if r==38:return b!=1 or climb or not g.easy
    if r==39:return a!=3 or g.ladder or g.pin and g.wrath
    if r==41:return a!=3 or g.ladder or g.wrath and g.pin
    if r==43:return b!=3 or climb
    if r==45:return b!=2 or g.ladder or g.pin and g.wrath
    if r==48 and 4 in (a,b):return (g.grenade or {47,48,50,52}<=e) and (a!=4 or g.pin and g.wrath)
    if r in (50,83):return g.grenade
    if r==52:
        if {a,b}=={1,3}:return g.grenade
        return {a,b}=={2,4} and (g.pin or g.lord or g.total_health+g.elixirs>=10 or a==4 and g.ladder)
    if r==60:return b!=2 or g.pin
    if r in (62,68):return b!=(2 if r==62 else 1) or climb
    if r in (63,65,67):return climb or g.lord or g.wrath
    if r==64:return b!=1 or climb
    if r==72:return g.grenade or 72 in e or a==1 and 65 in g.items
    if r==74:return 67 in g.items
    if r==77:return 65 in g.items
    if r==78:return (a!=2 or g.pin) and (2 in (a,b) or climb)
    if r==84:return b!=2 or not g.easy or climb
    return True

def triggers(r,a,g):
    if r==13:return {13}
    if r==41 and (a==2 or 66 in g.items) and (g.ladder or g.wrath):return {41}
    if r==72 and a==1 and 65 in g.items:return {72}
    if r in (47,48,50) and gate(r,a,g,set()) and (r!=48 or a!=4 or g.grenade and g.pin and g.wrath):return {r}
    if r==52 and (a==3 or a==1 and g.grenade):return {52}
    return set()

def pickup(r,a,i,g,e):
    if a and (r,a) not in ((3,2),(26,2)) and not gate(r,a,g,e):return False
    if r==0:return a!=3 or g.climb or not g.easy
    if r==1:return g.ladder and (a!=2 or g.grenade or 13 in e)
    if r==2:return i!=40 or not g.easy or g.climb
    if r==3:return room3_can_reach_upper(a,4,g)
    if r==11:return a!=2 or g.grenade
    if r==6:return True
    if r==12:return 45 in e
    if r==14:return g.climb
    if r==15:return g.grenade
    if r==17:return g.ladder or g.wrath and g.pin
    if r==18:return g.boots or g.health+g.elixirs>=5
    if r==21:return g.grenade and g.boots
    if r in (23,86):return g.grenade
    if r in (25,66):return g.ladder
    if r==26:return g.ladder or g.grenade
    if r==27:return g.pin
    if r==33:return g.ladder or g.wrath and g.pin
    if r==34:return a==2
    if r==36:return a!=2 or g.grenade
    if r==37:return g.grenade and g.boots and g.ladder
    if r==39:return g.climb
    if r==46:return not g.easy or g.climb or g.boots
    if r in (55,75):return g.ladder or g.wrath
    if r==45:return 45 in e and g.pin and g.wrath
    if r==52:return a==1 or a==3 and g.grenade
    if r==60:return g.pin or (not g.easy and a==2)
    if r==62:return a!=1 or g.climb
    if r==64:return not g.easy or g.climb
    if r==71:return g.pin
    if r==74:return (a==1 or 67 in g.items) and (g.ladder or g.wrath)
    if r==76:return g.pin or (g.ladder and g.total_health+g.elixirs>=4)
    return True
