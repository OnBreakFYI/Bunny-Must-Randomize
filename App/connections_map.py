"""Discovery-only view of a shuffled Bunny map in its vanilla coordinates."""
import tkinter as tk
from tkinter import ttk

from ap_session import atomic_json
from entrance_world import catalog, destinations, route_rows
from native_entrances import STATE
from connections_geometry import room_box, door_anchors
from connection_routes import route_to


class ConnectionsMap(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.status = tk.StringVar(value='Launch a shuffled map to track your route.')
        ttk.Label(self, textvariable=self.status).pack(anchor='w', padx=12, pady=(8,4))
        self.legend = ttk.Frame(self)
        self.legend.pack(fill='x', padx=12)
        key = tk.Canvas(self.legend, width=255, height=24, bg='#181c24', highlightthickness=0)
        key.pack(side='left')
        key.create_oval(8,8,17,17,fill='#68dfbb',outline='#68dfbb')
        key.create_text(24,12,text='Visited',anchor='w',fill='white')
        key.create_rectangle(105,8,114,17,fill='#181c24',outline='#ffbf66',width=2)
        key.create_text(121,12,text='Unvisited',anchor='w',fill='white')
        self.hints=[]
        self.hint_text=tk.StringVar()
        ttk.Button(self.legend,text='What next?',command=self.what_next).pack(side='left')
        ttk.Label(self,textvariable=self.hint_text,wraplength=760).pack(anchor='w',padx=12,pady=4)
        frame = ttk.Frame(self)
        frame.pack(expand=True, fill='both')
        self.canvas = tk.Canvas(frame, background='#181c24', highlightthickness=0)
        self.canvas.grid(row=0,column=0,sticky='nsew')
        for orient, pos, setter, view in [
                ('horizontal',(1,0),'xscrollcommand',self.canvas.xview),
                ('vertical',(0,1),'yscrollcommand',self.canvas.yview)]:
            bar=ttk.Scrollbar(frame,orient=orient,command=view)
            bar.grid(row=pos[0],column=pos[1],sticky='ew' if orient=='horizontal' else 'ns')
            self.canvas.configure(**{setter:bar.set})
        frame.rowconfigure(0,weight=1)
        frame.columnconfigure(0,weight=1)
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>', self.release)
        self.boxes={}
        self.dragged=False
        self.zoom=1.0
        self.zoom_factor=1.0
        self.target_door=None
        self.purple_switch=False
        self.portal_open=False
        self.canvas.bind('<Configure>',lambda event:self.draw())
        self.canvas.bind('<MouseWheel>',self.change_zoom)
        self.selected=None
        self.current=None
        self.path=None
        self.campaign=0
        self.rows=[]
        self.known=set()

    def what_next(self):
        from progression_hints import next_hint
        message,target=next_hint(self)
        self.hint_text.set(message)
        if target:
            self.selected,self.target_door=target
            self.draw()

    def load(self, layout, folder, campaign=0):
        self.hint_layout=layout
        self.hint_cache={}
        self.hints=(layout or {}).get('hints',[])
        self.hint_text.set('')
        self.path=None
        self.arrival=None
        self.flags=0
        self.zoom_factor=1.0
        self.target_door=None
        self.purple_switch=False
        self.portal_open=False
        self.current=None
        self.selected=None
        self.known=set()
        self.campaign=(layout or {}).get('campaign',campaign)
        self.easy=(layout or {}).get('easy',True)
        self.switch_bits=0
        self.visited13=False
        if self.campaign:
            import chelsea_world as chelsea
            all_rooms,ports=chelsea.catalog()
            self.rooms={(0,r):room for (gm,r),room in all_rooms.items() if gm==1}
            self.ports={chelsea.name(key):p for key,p in ports.items()}
            self.rows=chelsea.route_rows(layout,with_keys=True) if layout else []
        else:
            self.rooms=catalog()[0]
            self.ports=destinations()
            self.rows=route_rows(layout,with_keys=True) if layout else []
        self.bank=STATE+8192*self.campaign
        if layout:
            self.path=folder/('chelsea_connections.json' if self.campaign else 'connections.json')
            if self.path.exists():
                from ap_session import read_json_state
                def validate(state):
                    doors=state.get('doors')
                    if not isinstance(doors,list) or not all(isinstance(k,str) for k in doors):
                        raise ValueError('Unreadable connections journal')
                state,_=read_json_state(self.path,validate)
                self.known=set(state['doors'])
                self.portal_open=state.get('portal_open') is True
                self.purple_switch=state.get('purple_switch') is True
        self.draw()

    def poll(self, mem, room, flags=None):
        # Read the words in UI time. A sticky set retains fast crossings.
        if not self.path:return
        keys=set()
        for base in range(0,len(self.rows),32):
            bits=mem.read_u32(getattr(self,"bank",STATE)+96+base//8)
            for n,(key,_,_) in enumerate(self.rows[base:base+32]):
                if bits & (1<<n):keys.add(key)
        changed=bool(keys-self.known)
        new_doors=changed
        discovered=self.known|keys
        old_switch=self.purple_switch
        portal_open=self.portal_open
        if flags is not None:
            crossing = self.latest_crossing(mem,room,discovered)
            arrival = crossing[1] if crossing else None
            if not self.campaign and crossing and self.arrival and room!=self.current:
                ports=self.ports
                source=ports[crossing[0]]
                previous=ports[self.arrival]
                if source['room']==previous['room']==self.current:
                    passage=(self.current,previous['number'],source['number'])
                    if passage in ((53,2,3),(78,1,2),(78,3,2)):
                        portal_open=True
            changed |= arrival != self.arrival or flags != self.flags
            self.arrival, self.flags = arrival, flags
            if not self.campaign and room==72 and arrival and destinations()[arrival]['number']==1 and flags & (1<<5):
                self.purple_switch=True
        if new_doors or self.purple_switch!=old_switch or portal_open!=self.portal_open:
            journal={'doors':sorted(discovered),'purple_switch':self.purple_switch,'portal_open':portal_open}
            try:
                atomic_json(self.path,journal,backup=True)
            except OSError:
                self.purple_switch=old_switch
                raise
            self.known=discovered
            self.portal_open=portal_open
        if changed or self.current!=room or (getattr(self,'campaign',0) and getattr(self,'last_switches',None)!=(self.switch_bits,self.visited13)):
            if getattr(self,"campaign",0):self.last_switches=(self.switch_bits,self.visited13)
            self.current=room
            self.draw()

    def latest_crossing(self,mem,room,discovered):
        if not mem.read_u32(self.bank+36) or mem.read_u32(self.bank+72) or mem.read_u32(self.bank+56)!=room:
            return None
        source, direction = mem.read_u32(self.bank+40), mem.read_u32(self.bank+52)
        axis = 48 if direction in (9,11) else 44
        coord = mem.read_u32(self.bank+axis)
        if coord >= 2**31:
            coord -= 2**32
        for key,dest,row in self.rows:
            if (key in discovered and row[0]==source and row[1]==direction and
                    row[2]<=coord<row[3] and row[4]==room and dest!='goal'):
                return key,dest
        return None

    def press(self,event):
        self.press_xy=(event.x,event.y)
        self.dragged=False
        self.canvas.scan_mark(event.x,event.y)

    def drag(self,event):
        x,y=self.press_xy
        if max(abs(event.x-x),abs(event.y-y))>4:
            self.dragged=True
        if self.dragged:
            self.canvas.scan_dragto(event.x,event.y,gain=1)

    def release(self,event):
        if self.dragged:return
        x,y=self.canvas.canvasx(event.x),self.canvas.canvasy(event.y)
        for room,(left,top,right,bottom) in reversed(list(self.boxes.items())):
            if left-4<=x<=right+4 and top-4<=y<=bottom+4:
                self.select(room)
                return
        if self.selected is not None:
            self.selected=None
            self.draw()

    def change_zoom(self,event):
        self.zoom_factor=max(.5,min(6,self.zoom_factor*(1.18 if event.delta>0 else 1/1.18)))
        self.draw()

    def fit(self):
        self.zoom_factor=1.0
        self.draw()

    def path_to(self,room,key):
        if self.campaign:
            from chelsea_world import discovered_route
            events={r for bit,r in ((1,47),(2,48),(3,50),(4,52),(10,72),(11,45),(12,41)) if self.switch_bits & (1<<bit)}
            if self.visited13:events.add(13)
            return discovered_route(self.rows,self.known,self.current,room,self.arrival,self.flags,events,self.easy,key)
        return route_to(self.rows,self.known,self.ports,self.current,room,self.arrival,
                        self.flags,target_door=key,purple_switch=self.purple_switch,portal_open=self.portal_open,button45=bool(self.switch_bits & (1<<11)))

    def select(self,room):
        ports=self.ports
        doors=list(dict.fromkeys(key for key,_,_ in self.rows if ports[key]['room']==room))
        doors.sort(key=lambda key:(int(str(ports[key]['number']).rstrip('B')),
                                   str(ports[key]['number'])))
        if self.selected==room and self.target_door in doors:
            start=doors.index(self.target_door)+1
            doors=doors[start:]+doors[:start]
        self.selected=room
        self.target_door=next((key for key in doors if self.path_to(room,key) is not None),None)
        self.draw()

    def draw(self):
        c=self.canvas
        c.delete('all')
        self.boxes={}
        if not self.path:
            self.status.set('Launch a shuffled map to track your route.')
            return
        rooms=self.rooms
        ports=self.ports
        # Journal entries are actual departures. Derive both visited endpoints
        # for display without granting the route finder a reverse crossing.
        visited = {endpoint for src,dst,_ in self.rows if src in self.known
                   for endpoint in (src,dst)}
        visible = {0} | {82 if k=='goal' else ports[k]['room'] for k in visited}
        if self.current is not None:visible.add(self.current)
        markers = {k:ports[k] for k,_,_ in self.rows if ports[k]['room'] in visible}
        for k in sorted(visited - markers.keys()):
            markers[k] = (dict(room=82, direction='Left', arrival=[80,384], number='Ending arrival')
                          if k=='goal' else ports[k])
        full=[room_box(rooms[0,r],1) for r in range(86+self.campaign)]
        left=min(rect[0] for rect in full)
        top=min(rect[1] for rect in full)
        right=max(rect[2] for rect in full)
        bottom=max(rect[3] for rect in full)
        width=max(25,c.winfo_width())
        height=max(25,c.winfo_height())
        self.zoom=min((width-24)/(right-left),(height-24)/(bottom-top))*self.zoom_factor
        cx=(left+right)*self.zoom/2
        cy=(top+bottom)*self.zoom/2
        dx=max(width,(right-left)*self.zoom+24)/2
        dy=max(height,(bottom-top)*self.zoom+24)/2
        c.configure(scrollregion=(cx-dx,cy-dy,cx+dx,cy+dy))
        for r in sorted(visible):
            room=rooms[0,r]
            box=room_box(room,self.zoom)
            self.boxes[r]=box
            c.create_rectangle(*box,fill='#165b52' if r==self.current else '#334557',
                               outline='#ffbf66' if r==self.selected else '#8899ad',
                               width=3 if r==self.selected else 1)
        # Use all physical positions so discovering another room never shifts
        # existing markers. Only discovered rooms and landings are rendered.
        geometry=dict(ports)
        if 'goal' in markers:
            geometry['goal']=markers['goal']
        positions=door_anchors(rooms,geometry,self.zoom)
        anchors={key:positions[key] for key in markers}

        route=None
        if self.target_door is not None and self.selected is not None:
            route=self.path_to(self.selected,self.target_door)
        elif self.selected is not None:
            route=self.path_to(self.selected,None)
        for key,dest in route or ():
            x,y=anchors[key]
            u,v=anchors[dest]
            color='#ffcc79'
            c.create_line(x,y,u,v,fill=color,width=3,arrow='last',arrowshape=(13,15,5),tags='crossing')
        for r,(x,y,x2,y2) in self.boxes.items():
            cx,cy=(x+x2)/2,(y+y2)/2
            t=c.create_text(cx,cy,text=str(r),fill='white')
            bg=c.create_rectangle(*c.bbox(t),fill='#165b52' if r==self.current else '#334557',outline='')
            c.tag_lower(bg,t)
        links={source:dest for source,dest,_ in self.rows}
        for key,(x,y) in anchors.items():
            if key in visited:
                c.create_oval(x-4,y-4,x+4,y+4,fill='#68dfbb',outline='#182832')
                dest=links.get(key)
                if self.campaign and key in self.known and dest and dest!='82.1' and links.get(dest)!=key:
                    c.create_text(x+5,y+6,text='↓ one-way',anchor='nw',fill='#ffcc79')
            else:
                c.create_rectangle(x-3,y-3,x+3,y+3,fill='#181c24',outline='#ffbf66',width=2)
        if self.selected is not None and self.target_door in anchors:
            x,y=anchors[self.target_door]
            c.create_oval(x-7,y-7,x+7,y+7,outline='#fff370',width=2)
        current='—' if self.current is None else str(self.current)
        if self.selected is None:
            self.status.set(f'Current room {current} · Select a room for directions.')
        elif route is None:
            self.status.set(f'Room {current} → Room {self.selected} · No known route to a door with current equipment.')
        else:
            target=(f"Exit {ports[self.target_door]['number']}" if self.target_door else 'Objective')
            instruction=(f"Take Exit {ports[route[0][0]]['number']}" if route else "You are in the target room")
            self.status.set(f'Room {current} → Room {self.selected} · {target} · {instruction}')
