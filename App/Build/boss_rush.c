/* Boss Rush only. The pickup collision and round transition both run on the
   native simulation thread. Save/load copies all 64 strided slot words. */
typedef unsigned int U;
typedef unsigned char B;
#define M(a) (*(volatile U *)(a))
#define F(a,i) M((a)+4u*(i))
#define SLOT M(0x1e298a0)
#define PLAYER M(0x1e29f00)
#define ROOM F(0xf70328,SLOT)
#define OWN(s) F(0xf76728,s)
#define DOLLS(s) F(0xf6be68,s)
#define FLAGS(s) F(0xf76a48,s)
/* Last two unoccupied exploration rows on the save slot, never the player actor. */
#define STAMP(s) F(0xf75dc8,s)
#define LEDGER(s) F(0xf760e8,s)
#define ROUND(s) ((LEDGER(s)>>4)&15)
#define POWER(s) ((LEDGER(s)>>8)&7)
#define GM(s) ((F(0xf6cae8,s)>>9)&1)
#define CMD(s) F(0xf6c4a8,s)
#define ARG(s) F(0xf6aba8,s)
typedef struct {U room,code,x,y;} Landing;
typedef struct {Landing arena; U mask,actor; B ordinary[8],consumable,weapon,backup,pad;} Round;
typedef struct {U signature,limit,count[2]; Landing home[2]; Round rounds[2][16]; Landing bunny_goal;} Schedule;
#define PLAN ((Schedule *)0x317d000)
#define LOST M(0x317c200)
#define WON M(0x317c204)
#define ARMED M(0x317c208)
#define LAST_KEY M(0x317c20c)
#define CAMPAIGN M(0x317c21c)
#define CACHE M(0x317c220)
#define DISPLAY M(0x317c224)
#define OFFER(n) F(0x317c240,n)
#define INTRO 0x800u
#define CLEARED 0x1000u
#define BONUS 0x2000u
#define ANNOUNCE 0x4000u
#define DAMAGED 0x8000u
#define PREV_HP M(0x317c260)
#define IN_MENU M(0x317c264)
#define WEAPON_VIEW M(0x317c268)
#define EQUIP_CMD M(0x317c26c)
#define GENERATION M(0x317c270)
#define REVISION M(0x317c274)
#define LAST_ELIXIRS_USED M(0x317c278)
#define FILE_ACTIVE M(0x317c27c)
#define BASELINE_VALID M(0x317c280)
#define LAST_DOLL_STOCK M(0x317c284)
/* One attempt can be played in different native files and campaigns. */
typedef struct {U signature,ledger,owned,enabled,bosses,dolls,stock,spent,weapon,maxhp,maxmp;} Progress;
#define PROFILES ((volatile Progress*)0x317c800)
#define BOSS_WEAPON_BITS 0x1f1fff00u

static U unlocked(U s){return 1u|((FLAGS(s)>>24)&15u);}
static void weapons(U s,U p,U gm){
    U file=F(0xf6b508,s);
    U view=gm||file>=8?0:((GENERATION&0xffffu)<<16)|(file<<8)|unlocked(s);
    U command=EQUIP_CMD;
    if(command){
        U id=(command>>4)&7;
        if(view && (command&~0x70u)==view && (unlocked(s)&(1u<<id)))
            F(0xf72268,p)=id;
        EQUIP_CMD=0;
    }
    WEAPON_VIEW=view;
}
static void publish(U s,U p,U gm){
    U file=F(0xf6b508,s);
    if(PLAN->limit!=2 || file>=8 || STAMP(s)!=PLAN->signature)return;
    volatile Progress *dst=&PROFILES[8*gm+file];
    Progress next={STAMP(s),LEDGER(s),OWN(s),F(0xf6c188,s),FLAGS(s)&BOSS_WEAPON_BITS,
        DOLLS(s),F(0xf70008,s),F(0xf75dc8,p),F(0xf72268,p),F(0xf6ea28,p),F(0xf70fa8,p)};
    if(!next.maxhp)return;
    const volatile B *old=(const volatile B*)dst;
    const B *fresh=(const B*)&next;
    U i=0;while(i<sizeof(next) && old[i]==fresh[i])i++;
    if(i==sizeof(next))return;
    REVISION++;
    *dst=next;
    REVISION++;
}

static U count(U v) { U n=0; while(v){v &= v-1; ++n;} return n; }
static int unused(U flags,U first,U size,U shift) {
    for(U i=0;i<size;i++) if(!(flags&(1u<<(shift+i))))return first+i;
    return -1;
}
static void prepare(U s,U gm,U r) {
    const Round *row=&PLAN->rounds[gm][r];
    int item=unused(DOLLS(s),40,gm?20:23,0);
    if(!row->consumable) for(U i=0;i<8;i++){
        U id=row->ordinary[i];
        if(id<32 && !(OWN(s)&(1u<<id))) {item=id;break;}
    }
    OFFER(0)=item; OFFER(1)=unused(OWN(s),12,8,12); OFFER(2)=unused(OWN(s),22,10,22);
    CACHE=1+s+(gm<<8)+(r<<16);
}
static void initialize(U s,U p,U gm) {
    U hp=count((OWN(s)>>12)&255)*10, mp=count((OWN(s)>>22)&1023)*(gm?1:60);
    if(hp && F(0xf6ea28,p)>hp) F(0xf6e708,p)=F(0xf6ea28,p)-=hp;
    if(mp && F(0xf70fa8,p)>=mp) F(0xf70c88,p)=F(0xf70fa8,p)-=mp;
    OWN(s)=PLAN->limit==2?(gm?1u:256u):0;
    F(0xf6c188,s)=OWN(s); DOLLS(s)=0; FLAGS(s)&=~(0x1fff00u|0x1f000000u);
    F(0xf70008,s)=F(0xf75dc8,p)=F(0xf72268,p)=0;
    LEDGER(s)=INTRO; STAMP(s)=PLAN->signature; CACHE=ARMED=0;
}
/* Snapshot the actual native new-game state before the file chooser previews
   any save. Restore it only if the selected slot belongs to another run. */
#define BASELINE(i) F(0x317e800,i)
#define HAVE_BASELINE M(0x317e920)
void rush_before_menu(void) {
    U s=SLOT,p=PLAYER;
    HAVE_BASELINE=0; IN_MENU=1; WEAPON_VIEW=CAMPAIGN=0; EQUIP_CMD=0; ++GENERATION;
    if(s>=200 || p>=200 || s==p)return;
    for(U i=0;i<64;i++) BASELINE(i)=F(0xf6a888+i*800,s);
    BASELINE(64)=F(0xf75148,p); BASELINE(65)=F(0xf75468,p);
    BASELINE(66)=F(0xf6ea28,p); BASELINE(67)=F(0xf70fa8,p);
    BASELINE(68)=F(0xf72268,p);
    HAVE_BASELINE=BASELINE_VALID=1;
}
static void restore_baseline(U s,U p){
    U file=F(0xf6b508,s),mode=F(0xf6cae8,s);
    for(U i=0;i<64;i++) F(0xf6a888+i*800,s)=BASELINE(i);
    F(0xf6b508,s)=file; F(0xf6cae8,s)=mode;
    F(0xf75148,p)=BASELINE(64); F(0xf75468,p)=BASELINE(65);
    F(0xf6ea28,p)=F(0xf6e708,p)=BASELINE(66);
    F(0xf70fa8,p)=F(0xf70c88,p)=BASELINE(67);
    F(0xf72268,p)=BASELINE(68);
}
static void start_queued(U s,U p,U gm){
    for(U i=0;i<sizeof(Schedule)/4;i++) F(0x317d000,i)=F(0x317f000,i);
    restore_baseline(s,p);
    LOST=WON=LAST_KEY=DISPLAY=0;
    REVISION++;
    for(U i=0;i<16;i++)PROFILES[i].signature=0;
    REVISION++;
    PREV_HP=WEAPON_VIEW=EQUIP_CMD=0; ++GENERATION;
    initialize(s,p,gm);
    prepare(s,gm,0);
    M(0x317c218)=2;
}
void rush_selected(void) {
    U s=SLOT,p=PLAYER;
    if(s>=200 || p>=200 || s==p)return;
    U selected_from_menu=HAVE_BASELINE;
    FILE_ACTIVE=1; HAVE_BASELINE=0;
    IN_MENU=0; PREV_HP=0; LAST_KEY=ARMED=CACHE=0;
    U gm=GM(s),file=F(0xf6b508,s);
    if(selected_from_menu && M(0x317c218)==1){
        start_queued(s,p,gm);
        ROOM=0;
        return;
    }
    if(PLAN->limit==2 && file<8){
        volatile Progress *q=&PROFILES[8*gm+file];
        if(q->signature==PLAN->signature){
            if(BASELINE_VALID)restore_baseline(s,p);
            ROOM=0;
            F(0xf75148,p)=PLAN->home[gm].x; F(0xf75468,p)=PLAN->home[gm].y;
            STAMP(s)=q->signature; LEDGER(s)=q->ledger; OWN(s)=q->owned;
            F(0xf6c188,s)=q->enabled; FLAGS(s)=(FLAGS(s)&~BOSS_WEAPON_BITS)|q->bosses;
            DOLLS(s)=q->dolls; F(0xf70008,s)=q->stock;
            F(0xf75dc8,p)=q->spent; F(0xf72268,p)=q->weapon;
            F(0xf6e708,p)=F(0xf6ea28,p)=q->maxhp;
            F(0xf70c88,p)=F(0xf70fa8,p)=q->maxmp;
            return;
        }
    }
    if(STAMP(s)==PLAN->signature)return;
    if(!ROOM && !OWN(s) && !DOLLS(s) && !(FLAGS(s)&~1u) && !STAMP(s))return;
    if(selected_from_menu)restore_baseline(s,p);
}
static int actor(U type,int state) {
    for(U i=0;i<200;i++){
        if((F(0xf6a888,i)&0x2fff)!=(0x2000|type))continue;
        if(state>=0){if((F(0xf6f388,i)&0x3fffff)==(U)state)return 1;}
        else if((int)F(0xf6e708,i)>0 && (int)F(0xf6ea28,i)>0)return 1;
    }
    return 0;
}
static void notice(U s,U source){
    for(U i=0;i<192;i++) F(0x317ac80,i)=F(source,i);
    ARG(s)=0x424d4401; CMD(s)=0x1000;
}
void rush_tick(void){
    U s=SLOT,p=PLAYER;
    if(s>=200||p>=200||s==p||IN_MENU||!FILE_ACTIVE)return;
    U gm=GM(s), bit=1u<<gm;
    CAMPAIGN=gm+1;
    if(LOST&bit)return;
    if(STAMP(s)!=PLAN->signature)initialize(s,p,gm);
    weapons(s,p,gm);
    U r=ROUND(s); DISPLAY=r;
    if((LEDGER(s)&ANNOUNCE) && (CMD(s)==0 || CMD(s)==~0u)){
        notice(s,0x317d800); LEDGER(s)&=~ANNOUNCE;
    }
    if((CMD(s)==0 || CMD(s)==~0u) &&
       ((!ROOM && (LEDGER(s)&INTRO)) || ((LEDGER(s)&CLEARED) && ROOM==(gm?0:PLAN->bunny_goal.room)))){
        notice(s, (LEDGER(s)&CLEARED)?0x317e300:0x317e000);
        LEDGER(s)&=~(INTRO|CLEARED);
    }
    if(r>=PLAN->count[gm])return;
    if(CACHE!=1+s+(gm<<8)+(r<<16))prepare(s,gm,r);
    U key=1+ROOM+(r<<8)+(gm<<16);
    if(key!=LAST_KEY){ARMED=0;LAST_KEY=key;}
    const Round *row=&PLAN->rounds[gm][r];
    if(ROOM!=row->arena.room){PREV_HP=0;return;}
    U hp=F(0xf6e708,p);
    if(PREV_HP && (int)hp<(int)PREV_HP)LEDGER(s)|=DAMAGED;
    if(PREV_HP && ((gm && F(0xf75dc8,p)>LAST_ELIXIRS_USED) ||
                   (!gm && F(0xf70008,s)<LAST_DOLL_STOCK)))LEDGER(s)|=DAMAGED;
    LAST_DOLL_STOCK=F(0xf70008,s);
    LAST_ELIXIRS_USED=F(0xf75dc8,p);
    PREV_HP=hp;
    if(!ARMED && !(FLAGS(s)&row->mask) && actor(row->actor,-1))ARMED=1;
    if(!ARMED || (row->mask?!(FLAGS(s)&row->mask):!actor(96,20)))return;
    U bonus=(LEDGER(s)&DAMAGED)||r+1>=PLAN->count[gm]?0:BONUS|ANNOUNCE;
    LEDGER(s)=(LEDGER(s)&~(255u|BONUS|ANNOUNCE|DAMAGED))|((r+1)<<4)|bonus; DISPLAY=r+1; ARMED=0;
    if(r+1<PLAN->count[gm])prepare(s,gm,r+1);
    else {WON|=bit; LEDGER(s)|=CLEARED;}
}
void rush_after(void){
    rush_tick();
    U s=SLOT,p=PLAYER;
    if(s>=200||p>=200||s==p)return;
    if(IN_MENU||!FILE_ACTIVE)return;
    publish(s,p,GM(s));
    if(PLAN->limit==1 && CMD(s)==2 && (int)F(0xf6e708,p)<=0 && ROUND(s)<PLAN->count[GM(s)]){
        if(GM(s) && ROOM==82 && (actor(96,12)||actor(96,13)))return;
        LOST|=1u<<GM(s);
    }
}
/* The preceding ledger entry is committed only after confirmed defeat. */
int rush_open_shutters(void){
    U s=SLOT;
    if(s>=200 || STAMP(s)!=PLAN->signature)return 0;
    U gm=GM(s),r=ROUND(s);
    return r && r<=PLAN->count[gm] && ROOM==PLAN->rounds[gm][r-1].arena.room;
}
void rush_route(void){
    U s=SLOT,p=PLAYER;
    if(s>=200||p>=200||CMD(s)!=3)return;
    U dir=ARG(s)>>18;
    if(dir<9||dir>12)return;
    U gm=GM(s);
    const Landing *to=&PLAN->home[gm];
    if(M(0x317c218)==1){
        /* Apply the queued plan at this doorway.
           Keep the selected file, campaign and outgoing transition alive. */
        U source=ROOM;
        start_queued(s,p,gm);
        ROOM=source; CMD(s)=3;
    }else{
        rush_tick();
        U r=ROUND(s);
        if(r<PLAN->count[gm] && !(LOST&(1u<<gm))){
            const Landing *arena=&PLAN->rounds[gm][r].arena;
            if((ROOM==0 && dir==9) || ROOM==arena->room)to=arena;
        }
        if(!gm && r>=PLAN->count[gm])to=&PLAN->bunny_goal;
    }
    LAST_ELIXIRS_USED=F(0xf75dc8,p);
    LAST_DOLL_STOCK=F(0xf70008,s);
    PREV_HP=F(0xf6e708,p);
    ARG(s)=(to->code<<18)|to->room;
    F(0xf75148,p)=to->x;F(0xf75468,p)=to->y;
    F(0xf74b08,p)=F(0xf74e28,p)=0;
}
int rush_offer(U raw){
    if(raw<100||raw>103)return raw;
    U s=SLOT;
    if(s>=200||PLAYER>=200||ROOM||STAMP(s)!=PLAN->signature)return -1;
    U n=raw-100,gm=GM(s),r=ROUND(s),picks=LEDGER(s)&15;
    if(r>=PLAN->count[gm] || (LOST&(1u<<gm)) || (picks&(1u<<n)) || count(picks)>=PLAN->limit+!!(LEDGER(s)&BONUS))return -1;
    if(n<3)return (int)OFFER(n);
    if(gm)return POWER(s)<7?32:-1;
    const Round *row=&PLAN->rounds[gm][r];
    U mask=unlocked(s);
    if(!(mask&(1u<<row->weapon)))return 32+row->weapon;
    if(!(mask&(1u<<row->backup)))return 32+row->backup;
    for(U j=1;j<=4;j++){
        U id=(row->weapon+j)&3;
        if(!(mask&(1u<<id)))return 32+id;
    }
    return -1;
}
int rush_take(U raw,U entity){
    if(raw<100||raw>103)return 0;
    int reward=rush_offer(raw);
    if(reward<0)return 2;
    /* The claimed actor finishes its native sound, textbox and animation. */
    F(0xf70c88,entity)=(U)reward;
    U s=SLOT; LEDGER(s)|=1u<<(raw-100);
    if(GM(s) && reward>=40 && reward<60)F(0xf75dc8,PLAYER)=0;
    if(raw==103 && GM(s)){
        U power=POWER(s);
        U next=power<3?3:(power<5?5:7);
        LEDGER(s)+=(next-power)<<8;
        return 1;
    }
    return 0;
}
