/* Executed by verify_rush.py against the installed x86 payload. The native
   pickup handler, slot serialization loop and save loader are real game code.
   Only sound, geometric contact, and removal of a test entity are stubbed. */
typedef unsigned U;
#define M(a) (*(volatile U*)(a))
#define F(a,i) M((a)+4*(i))
#define S 1
#define P 2
#define A 10
#define ROOM F(0xf70328,S)
#define FLAGS F(0xf76a48,S)
#define OWN F(0xf76728,S)
#define LEDGER F(0xf760e8,S)
#define CMD F(0xf6c4a8,S)
#define ARG F(0xf6aba8,S)
#define HP F(0xf6e708,P)
#define MAXHP F(0xf6ea28,P)
#define MANA F(0xf70fa8,P)
#define R ((LEDGER>>4)&15)
#define TEST(x) do{if(!(x))return __LINE__;}while(0)
extern void rush_tick(void),rush_after(void),rush_route(void),pickup(int),save(void),load(void);
extern void rush_before_menu(void),rush_selected(void);
extern int rush_open_shutters(void);
extern int rush_offer(U raw),draw_item(U raw);
typedef struct {U room,code,x,y,mask,actor; unsigned char rest[12];} Row;
#define ROW(g,r) (((Row*)0x317d030)[16*(g)+(r)])
static void touch(U raw){
    U e=20+raw-100;
    F(0xf70c88,e)=raw;
    F(0xf71908,e)=0;
    pickup(e);
}
static void route(int dir){CMD=3;ARG=(dir<<18)|12;rush_route();}
static int campaign(U gm){
    M(0x1e298a0)=S; M(0x1e29f00)=P;
    F(0xf75dc8,S)=0; F(0xf6cae8,S)=gm<<9;
    ROOM=CMD=0; OWN=FLAGS=0;
    HP=MAXHP=20; MANA=gm?0:60;
    F(0xf6b508,S)=0;
    rush_before_menu();
    /* Foreign save with its own room, attack flags, HP and mana must restart
       at native defaults; the file chosen in the chooser stays selected. */
    ROOM=45; OWN=0xffffffff; FLAGS=0x7fff00; MAXHP=90;MANA=777;
    F(0xf6b508,S)=3; rush_selected();
    TEST(ROOM==0 && OWN==0 && FLAGS==0 && MAXHP==20 && MANA==(gm?0:60) && F(0xf6b508,S)==3);
    rush_tick();
    U limit=M(0x317d004),rounds=M(0x317d008+4*gm);
    TEST(R==0 && OWN==(limit==2?(gm?1u:256u):0));
    TEST(rush_offer(101)==12 && rush_offer(102)==22);
    if(!gm){
        U primary=ROW(0,0).rest[9],backup=ROW(0,0).rest[10];
        TEST(primary!=backup && primary<4 && backup<4);
        U first=rush_offer(103);TEST(first>=33 && first<=35);
        F(0xf72268,P)=primary;TEST(rush_offer(103)==(int)first);
        F(0xf72268,P)=0;
    }
    U weapon=rush_offer(103);
    TEST(draw_item(100)==draw_item(rush_offer(100)));
    TEST(draw_item(101)==384+10 && draw_item(102)==384+(gm?30:11));
    TEST(draw_item(103)==384+(int)weapon-19);
    for(int frame=0;frame<181;frame++)rush_after();
    TEST(rush_offer(103)==(int)weapon && draw_item(103)==384+(int)weapon-19);
    touch(101);TEST(draw_item(101)==-1);
    TEST((OWN&(1<<12)) && MAXHP==30 && HP==30 && rush_offer(101)==-1);
    save();
    if(limit==2){
        touch(102); TEST((OWN&(1<<22)) && rush_offer(103)==-1);
        load();rush_tick();TEST(HP==30 && MAXHP==30 && MANA==(gm?0:60) && !(OWN&(1<<22)) && rush_offer(102)==22 && rush_offer(101)==-1);
        touch(103);
        if(gm)TEST(((LEDGER>>8)&7)==3 && (FLAGS&0x7f00)==0);
    }
    TEST(rush_offer(100)==-1 && rush_offer(102)==-1);
    for(U r=0;r<rounds;r++){
        Row row=ROW(gm,r);
        ROOM=0;
        if(r>0){
            int item=rush_offer(100);
            TEST(item>=0);
            touch(100);
            if(item>=40) TEST(F(0xf6be68,S)&(1u<<(item-40)));
            else TEST(OWN&(1u<<item));
            TEST(rush_offer(100)==-1);
            if(limit==2 && gm){
                if(r<=2){
                    touch(103);TEST(((LEDGER>>8)&7)==(r==1?5u:7u));
                }else TEST(rush_offer(103)==-1);
            }
            if(limit==2 && !gm){
                int weapon=rush_offer(103);
                if(weapon>=0){touch(103);TEST(F(0xf72268,P)==(U)(weapon-32));}
            }
        }
        route(9);TEST((ARG&255)==row.room && (ARG>>18)==row.code);
        ROOM=row.room;CMD=0;rush_tick();TEST(R==r);
        for(int dir=9;dir<=11;dir+=2){
            TEST(!rush_open_shutters());
            route(dir);TEST((ARG&255)==row.room && (ARG>>18)==row.code && R==r);
            TEST(F(0xf75148,P)==row.x && F(0xf75468,P)==row.y);
        }
        CMD=0;
        if(gm && row.room==79){
            F(0xf6a888,A)=0x2000|98;F(0xf6e708,A)=999;rush_tick();
            F(0xf6a888,A)=0;rush_tick();TEST(R==r);
        }
        F(0xf6a888,A)=0x2000|row.actor;F(0xf6e708,A)=F(0xf6ea28,A)=400;
        F(0xf6f388,A)=0;rush_tick();
        route(11);TEST((ARG&255)==row.room && R==r && !rush_open_shutters());
        CMD=0;F(0xf6e708,A)=0;rush_tick();TEST(R==r && !rush_open_shutters());
        if(r==1){HP-=2;rush_after();HP+=2;rush_after();}
        if(row.mask) FLAGS|=row.mask;
        else{
            CMD=2;HP=0;F(0xf6f388,A)=12;rush_after();TEST(R==r && !M(0x317c200));
            CMD=0;HP=20;F(0xf6f388,A)=20;
        }
        rush_tick();TEST(R==r+1 && !(LEDGER&15));
        F(0xf6a888,A)=0;
        if(r+1<rounds){
            TEST(M(0x317c244)==13);
            TEST(!!(LEDGER&0x2000)==(r!=1));
        }
        TEST(rush_open_shutters());
        for(int dir=9;dir<=11;dir+=2){
            route(dir);TEST((ARG&255)==(!gm && r+1==rounds?82:0));
        }
    }
    TEST(M(0x317c204)&(1u<<gm));
    if(!gm){
        route(9); TEST((ARG&255)==82);
        ROOM=82;CMD=0;rush_tick();TEST(CMD==0x1000 && !(LEDGER&0x1000));
    }
    ROOM=0;CMD=0;rush_tick();TEST(rush_offer(100)==-1);
    F(0xf75dc8,S)=0;CMD=0;rush_tick();
    OWN|=(255u<<12)|(1023u<<22);M(0x317c220)=0;rush_tick();
    TEST(rush_offer(101)==-1 && rush_offer(102)==-1);
    HP=0;CMD=4;rush_after();TEST(!(M(0x317c200)&(1u<<gm)));
    CMD=2;rush_after();TEST(!!(M(0x317c200)&(1u<<gm))==(limit==1));
    M(0x317c200)=0;
    {
        U previous_plan[304];
        for(U i=0;i<304;i++)previous_plan[i]=F(0x317d000,i);
        ROOM=29;LEDGER=0x253;OWN=~0u;FLAGS=0x123400;HP=2;MAXHP=90;MANA=8;
        F(0xf72268,P)=4;F(0xf6be68,S)=63;F(0xf70008,S)=4;
        U previous=M(0x317d000);M(0x317c218)=1;
        CMD=0;rush_route();TEST(M(0x317d000)==previous && R==5);
        route(11);
        TEST(M(0x317c218)==2 && M(0x317d000)==M(0x317f000));
        TEST((ARG&255)==0 && R==0 && OWN==(limit==1?(gm?1u:256u):0u) && FLAGS==0 && F(0xf6be68,S)==0);
        TEST(HP==20 && MAXHP==20 && MANA==(gm?0:60) && !F(0xf72268,P) && !F(0xf70008,S));
        TEST(F(0xf6b508,S)==3 && (F(0xf6cae8,S)&512)==(gm<<9));
        ROOM=0;CMD=0;rush_tick();TEST(rush_offer(101)==12 && rush_offer(102)==22);
        route(9);TEST((ARG&255)==ROW(gm,0).room);
        for(U i=0;i<304;i++)F(0x317d000,i)=previous_plan[i];
        M(0x317c218)=1;
        ROOM=CMD=OWN=FLAGS=0;HP=MAXHP=20;MANA=gm?0:60;
        rush_before_menu();
        rush_after();
        TEST(M(0x317c218)==1 && M(0x317d000)==previous);
        F(0xf6b508,S)=2; ROOM=45; OWN=~0u; LEDGER=0x253;
        rush_selected();
        TEST(M(0x317c218)==2 && ROOM==0 && R==0 && F(0xf6b508,S)==2);
        TEST(M(0x317d000)==M(0x317f000) && OWN==(limit==1?(gm?1u:256u):0u));
        M(0x317c218)=0;
    }
    return 0;
}
int verify(void){int error=campaign(0);return error?error:campaign(1);}
