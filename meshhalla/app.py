"""MeshHalla Windows desktop UI. Tk only runs on its main thread."""
import json
import queue
import secrets
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from PIL import ImageTk
from . import __version__
from .branding import logo_image, install_checkbutton_style
from .transport import Worker
from .storage import data_dir, load_settings, save_settings
from .mapview import MapCanvas
from .model import (nodes, located, valid_key, conversation_identity, summary, safe_diagnostics,
                    ROLES, COLORS, STATUS, ADVERT, PACKET_TYPES, clock, distance, observed_advert_segments)

BG="#0e1722"; PANEL="#172532"; PANEL2="#1e3041"; LINE="#2b4254"
TEXT="#e6f0f4"; MUTED="#92a9ba"; TEAL="#5fe0cc"; WARN="#f1bd77"
FONT="Segoe UI"

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MeshHalla · Windows")
        self._window_icons=[ImageTk.PhotoImage(logo_image(size),master=self)
                            for size in (16,24,32,48,64)]
        self.iconphoto(True,*self._window_icons)
        self.geometry("1330x820")
        self.minsize(960,660)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self.directory=data_dir()
        self.directory.mkdir(parents=True,exist_ok=True)
        self.settings_path=self.directory/"settings.json"
        self.settings=load_settings(self.settings_path)
        if not valid_key(self.settings.get("historySalt")):
            self.settings["historySalt"]=secrets.token_hex(32)
            save_settings(self.settings_path,self.settings)
        self.favorites={x for x in self.settings.get("favorites",[]) if valid_key(x)}
        self.watches={x for x in self.settings.get("watches",[]) if valid_key(x)}
        self.worker=Worker(self.directory,self.settings["historySalt"])
        self.s={}
        self.current="Map"
        self.selected=""
        self.selected_conv=""
        self.selected_device=""
        self.conversation_ids={}
        self.devices=[]
        self.auto_fit_link=None
        self.last_detail=None
        self.last_transcript=None
        self.closing=False
        self._styles()
        self._shell()
        self._map_page()
        self._mesh_page()
        self._nodes_page()
        self._feed_page()
        self._status_page()
        self._settings_page()
        self.show("Map")
        self.refresh()
        self.after(100,self.poll)

    def _styles(self):
        self.option_add("*Font",(FONT,10))
        s=ttk.Style(self)
        s.theme_use("clam")
        s.configure(".",font=(FONT,10),foreground=TEXT,background=PANEL)
        s.configure("TFrame",background=PANEL)
        s.configure("TLabel",background=PANEL,foreground=TEXT)
        s.configure("TButton",padding=(13,8),background=PANEL2,foreground=TEXT,borderwidth=0)
        s.map("TButton",background=[("active",LINE),("disabled",PANEL)],foreground=[("disabled","#607585")])
        s.configure("Accent.TButton",background=TEAL,foreground=BG,font=(FONT,10,"bold"))
        s.map("Accent.TButton",background=[("active","#91efe1"),("disabled",LINE)],
              foreground=[("disabled",MUTED)])
        s.configure("TCheckbutton",background=PANEL,foreground=TEXT)
        s.map("TCheckbutton",background=[("active",PANEL2)],
              foreground=[("disabled",MUTED)])
        self._checkbutton_images=install_checkbutton_style(self,s)
        s.configure("TEntry",fieldbackground=BG,bordercolor=LINE,insertcolor=TEXT,foreground=TEXT,padding=5)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,
                    borderwidth=0,rowheight=34,font=(FONT,10))
        s.configure("Treeview.Heading",background=PANEL2,foreground=MUTED,relief="flat",font=(FONT,10,"bold"))
        s.map("Treeview",background=[("selected","#28505b")],foreground=[("selected","#f2fffc")])
        s.map("Treeview.Heading",background=[("active",LINE)])
        s.configure("Vertical.TScrollbar",background=LINE,troughcolor=BG,borderwidth=0)
        s.configure("Horizontal.TScrollbar",background=LINE,troughcolor=BG,borderwidth=0)

    def label(self,parent,text="",size=10,color=TEXT,bold=False,bg=PANEL,**kw):
        return tk.Label(parent,text=text,bg=bg,fg=color,font=(FONT,size,"bold" if bold else "normal"),**kw)

    def button(self,parent,text,cmd,accent=False,**kw):
        return ttk.Button(parent,text=text,command=cmd,style="Accent.TButton" if accent else "TButton",**kw)

    def frame(self,parent,bg=PANEL,**kw):
        return tk.Frame(parent,bg=bg,**kw)

    def _shell(self):
        self.sidebar=self.frame(self,bg="#111e2b",width=205)
        self.sidebar.pack(side="left",fill="y")
        self.sidebar.pack_propagate(False)
        brand=self.frame(self.sidebar,bg="#111e2b")
        brand.pack(fill="x",padx=19,pady=(25,26))
        self._sidebar_mark=ImageTk.PhotoImage(logo_image(46),master=self)
        mark=tk.Label(brand,image=self._sidebar_mark,bg="#111e2b",borderwidth=0)
        mark.pack(side="left",padx=(0,8))
        names=self.frame(brand,bg="#111e2b");names.pack(side="left")
        self.label(names,"MeshHalla",14,TEAL,True,bg="#111e2b").pack(anchor="w")
        self.label(names,"WINDOWS",8,MUTED,True,bg="#111e2b").pack(anchor="w")
        self.nav={}
        for title,icon in [("Map","⌖"),("Mesh","▤"),("My nodes","◇"),("Feed","≋"),("Status","◉"),("Settings","⚙")]:
            btn=tk.Button(self.sidebar,text=f"{icon}   {title}",anchor="w",font=(FONT,11),fg=MUTED,
                          background="#111e2b",activebackground=PANEL2,activeforeground=TEAL,
                          relief="flat",bd=0,padx=20,pady=12,command=lambda t=title:self.show(t))
            btn.pack(fill="x",padx=8,pady=2);self.nav[title]=btn
        self.label(self.sidebar,__version__,9,MUTED,bg="#111e2b").pack(side="bottom",anchor="w",padx=20,pady=16)
        main=self.frame(self,BG);main.pack(side="left",fill="both",expand=True)
        header=self.frame(main,BG);header.pack(fill="x",padx=22,pady=(17,10))
        self.heading=self.label(header,"Live map",21,TEXT,True,bg=BG);self.heading.pack(side="left")
        self.radio_badge=self.label(header,"●  DISCONNECTED",10,WARN,True,bg=BG)
        self.radio_badge.pack(side="right",padx=(14,0))
        self.button(header,"Radio connection",lambda:self.show("Mesh")).pack(side="right")
        cards=self.frame(main,BG);cards.pack(fill="x",padx=22,pady=(0,14))
        self.metrics=[]
        for i,(label,initial) in enumerate([("RADIO","Not connected"),("BATTERY","—"),("KNOWN NODES","0"),("HEARD PACKETS","0")]):
            cards.grid_columnconfigure(i,weight=1,uniform="metric")
            card=self.frame(cards);card.grid(row=0,column=i,sticky="nsew",padx=(0 if i==0 else 5,0 if i==3 else 5))
            self.label(card,label,9,MUTED,True).pack(anchor="w",padx=14,pady=(11,1))
            value=self.label(card,initial,15,TEXT,True,anchor="w",width=13)
            value.pack(fill="x",padx=14,pady=(0,11))
            self.metrics.append(value)
        self.body=self.frame(main,BG);self.body.pack(fill="both",expand=True,padx=22)
        self.pages={}
        for title in self.nav:
            self.pages[title]=self.frame(self.body)
        footer=self.frame(main,BG);footer.pack(fill="x",padx=22,pady=(7,10))
        self.status_text=self.label(footer,"Ready. Open Mesh to scan or start simulation.",9,MUTED,bg=BG,anchor="w")
        self.status_text.pack(side="left",fill="x",expand=True)
        self.label(footer,"LOCAL RADIO CLIENT",8,MUTED,True,bg=BG).pack(side="right")

    def section(self,parent,title,sub=None):
        row=self.frame(parent)
        row.pack(fill="x",padx=16,pady=(12,6))
        self.label(row,title,13,TEXT,True).pack(anchor="w")
        if sub:self.label(row,sub,9,MUTED).pack(anchor="w",pady=(2,0))
        return row

    def tree(self,parent,columns,show="headings",height=8):
        wrap=self.frame(parent);wrap.pack(fill="both",expand=True)
        names=[c[0] for c in columns]
        tv=ttk.Treeview(wrap,columns=names,show=show,selectmode="browse",height=height)
        for name,width in columns:
            tv.heading(name,text=name)
            tv.column(name,width=width,minwidth=40,stretch=True)
        scr=ttk.Scrollbar(wrap,orient="vertical",command=tv.yview)
        tv.configure(yscrollcommand=scr.set)
        scr.pack(side="right",fill="y");tv.pack(side="left",fill="both",expand=True)
        return tv

    def rows(self,tv,items):
        # Keep selection and scroll if values haven't changed.
        if getattr(tv,"_rows",None)==items:return
        sel=tv.selection()
        pos=tv.yview()[0]
        tv.delete(*tv.get_children())
        for iid,values in items:tv.insert("","end",iid=iid,values=values)
        if sel and tv.exists(sel[0]):tv.selection_set(sel[0]);tv.focus(sel[0])
        tv.yview_moveto(pos)
        tv._rows=items

    def scroll_panel(self,parent,bg=PANEL):
        outer=self.frame(parent,bg)
        canvas=tk.Canvas(outer,bg=bg,highlightthickness=0)
        thumb=ttk.Scrollbar(outer,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=thumb.set)
        thumb.pack(side="right",fill="y");canvas.pack(side="left",fill="both",expand=True)
        inner=self.frame(canvas,bg)
        window=canvas.create_window(0,0,window=inner,anchor="nw")
        inner.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        return outer,inner

    def _map_page(self):
        p=self.pages["Map"]
        bar=self.frame(p);bar.pack(fill="x",padx=12,pady=12)
        self.label(bar,"Layers",11,TEXT,True).pack(side="left",padx=(0,12))
        self.filters={}
        for typ,title in [(1,"Nodes"),(2,"Repeaters"),(3,"Rooms"),(4,"Other")]:
            v=tk.BooleanVar(value=True);self.filters[typ]=v
            ttk.Checkbutton(bar,text=title,variable=v,command=self.refresh_map).pack(side="left",padx=(0,8))
        self.only_fav=tk.BooleanVar()
        ttk.Checkbutton(bar,text="Favorites",variable=self.only_fav,command=self.refresh_map).pack(side="left")
        self.button(bar,"Fit nodes",lambda:self.map.fit()).pack(side="right")
        self.button(bar,"−",lambda:self.map.change_zoom(-1)).pack(side="right",padx=4)
        self.button(bar,"+",lambda:self.map.change_zoom(1)).pack(side="right")
        area=self.frame(p);area.pack(fill="both",expand=True,padx=12,pady=(0,12))
        self.map=MapCanvas(area,self.select_node,self.notice)
        self.map.pack(side="left",fill="both",expand=True)
        holder=self.frame(area,width=265)
        holder.pack(side="right",fill="y",padx=(12,0));holder.pack_propagate(False)
        shell,detail=self.scroll_panel(holder);shell.pack(fill="both",expand=True)
        self.label(detail,"Map details",13,TEXT,True).pack(anchor="w",pady=(4,10))
        self.map_count=self.label(detail,"0 located nodes",11,TEAL,True);self.map_count.pack(anchor="w",pady=(0,8))
        self.label(detail,"BASEMAP",9,MUTED,True).pack(anchor="w",pady=(10,4))
        self.pack_name=self.label(detail,"Radio-only",10,TEXT,wraplength=235,justify="left")
        self.pack_name.pack(anchor="w",pady=(0,6))
        self.button(detail,"Open PMTiles",self.open_pack).pack(fill="x",pady=3)
        self.button(detail,"Radio-only grid",self.clear_pack).pack(fill="x",pady=3)
        self.label(detail,"MARKERS",9,MUTED,True).pack(anchor="w",pady=(16,5))
        for typ in (1,2,3,4):
            self.label(detail,"●  "+ROLES[typ],10,COLORS[typ]).pack(anchor="w")
        self.label(detail,"◆  Own radio",10,TEXT).pack(anchor="w")
        self.route_visible=tk.BooleanVar(value=False)
        ttk.Checkbutton(detail,text="Last flooded advert path",variable=self.route_visible,command=self.refresh_map).pack(anchor="w",pady=(5,0))
        tk.Frame(detail,bg=LINE,height=1).pack(fill="x",pady=12)
        self.node_title=self.label(detail,"Select a marker",12,TEXT,True,wraplength=235,justify="left")
        self.node_title.pack(anchor="w")
        self.node_detail=self.label(detail,"Click a marker to inspect its reported position.",10,MUTED,wraplength=235,justify="left")
        self.node_detail.pack(anchor="w",pady=6)
        self.fav_btn=self.button(detail,"Toggle favorite",self.toggle_fav);self.fav_btn.pack(fill="x",pady=3)
        self.watch_btn=self.button(detail,"Toggle watch",self.toggle_watch);self.watch_btn.pack(fill="x",pady=3)
        self.map_dm=self.button(detail,"Open direct chat",self.open_dm);self.map_dm.pack(fill="x",pady=3)

    def _mesh_page(self):
        p=self.pages["Mesh"]
        connection=self.frame(p);connection.pack(fill="x",padx=12,pady=12)
        self.label(connection,"Radio connection",13,TEXT,True).pack(side="left")
        self.scan_btn=self.button(connection,"Scan BLE",lambda:self.worker.command("scan"),True);self.scan_btn.pack(side="right")
        self.demo_btn=self.button(connection,"Simulation",lambda:self.worker.command("demo"));self.demo_btn.pack(side="right",padx=6)
        self.disconnect_btn=self.button(connection,"Disconnect",lambda:self.worker.command("disconnect"));self.disconnect_btn.pack(side="right")
        self.connection_status=self.label(p,"Disconnected",10,MUTED,wraplength=800,justify="left")
        self.connection_status.pack(anchor="w",padx=16)
        candidates=self.frame(p);candidates.pack(fill="x",padx=12,pady=(6,10))
        candidates.grid_columnconfigure(0,weight=1)
        self.device_combo=ttk.Combobox(candidates,state="readonly",width=40)
        self.device_combo.grid(row=0,column=0,sticky="ew",padx=(0,8))
        self.device_combo.bind("<<ComboboxSelected>>",self.choose_device)
        self.pair=tk.BooleanVar(value=True)
        ttk.Checkbutton(candidates,text="Pair if needed",variable=self.pair).grid(row=0,column=1,padx=6)
        self.connect_btn=self.button(candidates,"Connect",self.connect_selected,True)
        self.connect_btn.grid(row=0,column=2)
        area=self.frame(p);area.pack(fill="both",expand=True,padx=12,pady=(0,12))
        left=self.frame(area,width=275);left.pack(side="left",fill="y");left.pack_propagate(False)
        self.label(left,"Conversations",12,TEXT,True).pack(anchor="w",pady=(0,8))
        self.convs=self.tree(left,[("Conversation",165),("Unread",58)],height=10)
        self.convs.bind("<<TreeviewSelect>>",self.choose_conversation)
        self.button(left,"Browse contacts",lambda:self.show("My nodes")).pack(fill="x",pady=(8,0))
        center=self.frame(area,BG);center.pack(side="left",fill="both",expand=True,padx=(12,0))
        self.chat_title=self.label(center,"Select a conversation",13,TEXT,True,bg=BG)
        self.chat_title.pack(anchor="w",padx=12,pady=10)
        wrap=self.frame(center,BG);wrap.pack(fill="both",expand=True,padx=8)
        self.transcript=tk.Text(wrap,bg=BG,fg=TEXT,wrap="word",font=(FONT,11),borderwidth=0,
                                padx=10,pady=10,state="disabled",selectbackground=LINE)
        scroll=ttk.Scrollbar(wrap,orient="vertical",command=self.transcript.yview)
        self.transcript.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y")
        self.transcript.pack(fill="both",expand=True)
        for tag,color in [("mine",TEAL),("other",TEXT),("meta",MUTED),("archive","#8296a3")]:
            self.transcript.tag_configure(tag,foreground=color)
        composer=self.frame(center,BG);composer.pack(fill="x",padx=12,pady=10)
        self.draft=tk.Text(composer,height=3,bg=PANEL2,fg=TEXT,insertbackground=TEXT,wrap="word",borderwidth=0,padx=8,pady=7)
        self.draft.pack(fill="x")
        self.draft.bind("<KeyRelease>",lambda e:self.refresh_send())
        self.draft.bind("<Control-Return>",lambda e:self.send_message() or "break")
        composebar=self.frame(composer,BG);composebar.pack(fill="x",pady=(6,0))
        self.byte_count=self.label(composebar,"0 / 150 bytes",9,MUTED,bg=BG);self.byte_count.pack(side="left")
        self.send_btn=self.button(composebar,"Send",self.send_message,True);self.send_btn.pack(side="right")
        self.pending_draft=None
        self.draft_target=None

    def _nodes_page(self):
        p=self.pages["My nodes"]
        bar=self.frame(p);bar.pack(fill="x",padx=14,pady=12)
        self.label(bar,"Known and heard nodes",13,TEXT,True).pack(side="left")
        self.node_query=tk.StringVar()
        query=ttk.Entry(bar,textvariable=self.node_query,width=20)
        query.pack(side="right",padx=(6,0))
        self.label(bar,"Search",9,MUTED).pack(side="right")
        self.node_query.trace_add("write",lambda *_:self.refresh_nodes())
        self.node_mode=tk.StringVar(value="All")
        filterbox=ttk.Combobox(bar,textvariable=self.node_mode,values=["All","Favorites","Watched","Located"],state="readonly",width=11)
        filterbox.pack(side="right",padx=(6,12));filterbox.bind("<<ComboboxSelected>>",lambda e:self.refresh_nodes())
        table=self.frame(p);table.pack(fill="both",expand=True,padx=14)
        self.node_tree=self.tree(table,[("Name",190),("Role",100),("Key",100),("Position",170),("Last heard",120),("Flags",100)])
        self.node_tree.bind("<<TreeviewSelect>>",self.choose_node)
        action=self.frame(p);action.pack(fill="x",padx=14,pady=12)
        self.button(action,"View on map",self.view_node).pack(side="left")
        self.button(action,"Open direct chat",self.open_dm).pack(side="left",padx=6)
        self.button(action,"Toggle favorite",self.toggle_fav).pack(side="left",padx=6)
        self.button(action,"Toggle watch",self.toggle_watch).pack(side="left",padx=6)
        self.label(action,"Watches are local bookmarks, not availability alarms.",9,MUTED).pack(side="right")

    def _feed_page(self):
        p=self.pages["Feed"]
        bar=self.frame(p);bar.pack(fill="x",padx=14,pady=12)
        self.label(bar,"Local packet feed",13,TEXT,True).pack(side="left")
        self.button(bar,"Export CSV",self.export_csv).pack(side="right")
        self.feed_summary=self.label(p,"No receptions yet",10,TEAL,True)
        self.feed_summary.pack(anchor="w",padx=14,pady=(0,12))
        table=self.frame(p);table.pack(fill="both",expand=True,padx=14,pady=(0,12))
        self.feed=self.tree(table,[("Time",92),("Type",110),("Name",150),("Routing",95),("Hops",60),("RSSI dBm",85),("SNR dB",76)])
        self.label(p,"Latest 80 observed receptions. Signal values describe the last RF hop, not necessarily the origin.",9,MUTED).pack(anchor="w",padx=14,pady=(0,12))

    def _status_page(self):
        scroll,p=self.scroll_panel(self.pages["Status"]);scroll.pack(fill="both",expand=True)
        self.section(p,"Radio status","Reported settings are read-only in this preview.")
        self.status_rows=self.frame(p);self.status_rows.pack(fill="x",padx=16,pady=10)
        self.status_fields={}
        items=["State","Identity","Firmware","Model","Battery","Frequency","Bandwidth","Spreading / coding","TX power","Channels","Advert result"]
        for i,k in enumerate(items):
            r,c=divmod(i,2)
            box=self.frame(self.status_rows,PANEL2);box.grid(row=r,column=c,sticky="nsew",padx=4,pady=4)
            self.status_rows.grid_columnconfigure(c,weight=1,uniform="field")
            self.label(box,k,9,MUTED,True,bg=PANEL2).pack(anchor="w",padx=11,pady=(8,0))
            v=self.label(box,"—",12,TEXT,True,bg=PANEL2,anchor="w",wraplength=340)
            v.pack(fill="x",padx=11,pady=(2,8))
            self.status_fields[k]=v
        actions=self.frame(p);actions.pack(fill="x",padx=16,pady=10)
        self.direct_advert=self.button(actions,"Direct advert",lambda:self.advert(False));self.direct_advert.pack(side="left")
        self.flood_advert=self.button(actions,"Flood advert",lambda:self.advert(True));self.flood_advert.pack(side="left",padx=8)
        self.button(actions,"Export diagnostics",self.export_debug).pack(side="right")
        self.label(p,"Radio acceptance does not establish delivery or prove that a remote node heard an advert.",9,MUTED,wraplength=800,justify="left").pack(anchor="w",padx=16,pady=(0,6))

    def _settings_page(self):
        scroll,p=self.scroll_panel(self.pages["Settings"]);scroll.pack(fill="both",expand=True)
        self.section(p,"MeshHalla Windows",__version__)
        for title,body in [
            ("Local storage",str(self.directory)),
            ("History","Latest 20,000 message rows across verified radio identities. Only current radio conversations expose saved history. Messages are stored locally in plaintext SQLite; delete the data folder when the app is closed to remove it."),
            ("Map data","Open raster PMTiles v3 packs from MeshHalla Map Creator. No online tile requests or cloud services. The original archive is never altered."),
            ("Radio","The Windows app collects messages from the radio inbox. Only one companion app should connect at once. No automatic reconnect or message resend."),
            ("Project","Separate desktop project, reusing the MIT-licensed MESHTop / MeshHalla companion core. Android 0.5.0 remains unchanged. See LICENSE and UPSTREAM_NOTICES.md."),
        ]:
            row=self.frame(p,PANEL2);row.pack(fill="x",padx=16,pady=5)
            self.label(row,title,11,TEXT,True,bg=PANEL2).pack(anchor="w",padx=12,pady=(9,2))
            self.label(row,body,10,MUTED,bg=PANEL2,wraplength=700,justify="left").pack(anchor="w",padx=12,pady=(0,9))
        self.button(p,"Open local data folder",self.open_data).pack(anchor="w",padx=16,pady=12)

    def show(self,title):
        for page in self.pages.values():page.pack_forget()
        self.pages[title].pack(fill="both",expand=True)
        self.current=title
        for name,button in self.nav.items():
            button.configure(bg=PANEL2 if name==title else "#111e2b",fg=TEAL if name==title else MUTED)
        self.heading.configure(text={"Map":"Live map","Mesh":"Mesh communications","My nodes":"My nodes","Feed":"Radio traffic","Status":"Radio status","Settings":"Application settings"}[title])
        self.refresh()

    def notice(self,text):
        self.status_text.configure(text=str(text)[:170])

    def poll(self):
        while True:
            try: kind,data=self.worker.events.get_nowait()
            except queue.Empty:break
            if kind=="snapshot":
                oldlink=self.s.get("link")
                self.s=data
                if oldlink!=data.get("link"):
                    self.selected_conv=""
                    self.selected=""
                    self.pending_draft=None
                    self.draft_target=None
                    self.draft.delete("1.0","end")
                self.refresh()
            elif kind=="state":
                self.connection_status.configure(text=data)
                self.notice(data)
                self.busy=data.startswith(("Scanning","Connecting","Switching","Starting"))
                self.refresh_connection()
            elif kind=="candidates":
                self.devices=data
                self.device_combo.configure(values=[f"{d['name']}  •  {d['address']}  •  {d['rssi']} dBm"+("  •  NUS" if d['nus'] else "") for d in data])
                if data:self.device_combo.current(0);self.choose_device()
                else:self.device_combo.set("");self.selected_device=""
                self.refresh_connection()
            elif kind=="opened":
                self.selected_conv=data
                self.draft.delete("1.0","end")
                self.show("Mesh")
                if self.convs.exists(data):self.convs.selection_set(data)
                self.refresh_chat()
            elif kind=="send_result":
                ok,text,message=data
                if ok and self.draft.get("1.0","end-1c")==text:
                    self.draft.delete("1.0","end")
                self.pending_draft=None;self.notice(message);self.refresh_send()
            elif kind=="notice":self.notice(data)
            elif kind=="stopped" and self.closing:
                self.destroy();return
        if not self.closing:self.after(100,self.poll)
        else:self.after(100,self.poll)

    def is_ready(self):
        cfg=self.s.get("radioConfig",{})
        return self.s.get("state")==5 and cfg.get("valid") and cfg.get("channelsReady") and not cfg.get("locked")

    def refresh_connection(self):
        busy=getattr(self,"busy",False)
        connected=self.s.get("state",0) in (4,5)
        self.scan_btn.configure(state="disabled" if busy or connected else "normal")
        self.demo_btn.configure(state="disabled" if busy or connected else "normal")
        self.connect_btn.configure(state="normal" if self.selected_device and not busy and not connected else "disabled")

    def choose_device(self,*_):
        i=self.device_combo.current()
        self.selected_device=self.devices[i]["address"] if 0<=i<len(self.devices) else ""
        self.refresh_connection()

    def connect_selected(self):
        if self.selected_device:
            self.busy=True;self.refresh_connection()
            self.worker.command("connect",self.selected_device,self.pair.get())

    def all_nodes(self):
        result=nodes(self.s)
        for n in result:
            n["favorite"]=bool(n.get("favorite") or n["key"] in self.favorites)
            n["watched"]=n["key"] in self.watches
        return result

    def visible_nodes(self):
        return [n for n in self.all_nodes() if self.filters.get(n.get("type"),self.filters[4]).get()
                and (not self.only_fav.get() or n.get("favorite"))]

    def selected_node(self):
        return next((n for n in self.all_nodes() if n["key"]==self.selected),None)

    def refresh(self):
        s=self.s;n=self.all_nodes()
        self.radio_badge.configure(text="●  SIMULATION — NO RF" if s.get("demo") else
             ("●  CONNECTED" if self.is_ready() else ("●  SYNCING" if s.get("state")==4 else "●  DISCONNECTED")),
             fg=WARN if not self.is_ready() or s.get("demo") else TEAL)
        self.metrics[0].configure(text=(s.get("selfName") or s.get("deviceName") or "Not connected")[:24])
        batt=s.get("batteryMv",-1)
        self.metrics[1].configure(text=f"{batt/1000:.2f} V" if batt>0 else "—")
        self.metrics[2].configure(text=str(len(n)))
        self.metrics[3].configure(text=str(len(s.get("heardPackets",[]))))
        self.refresh_connection()
        self.refresh_map();self.refresh_nodes();self.refresh_chat();self.refresh_feed();self.refresh_status()

    def refresh_map(self):
        rows=self.visible_nodes()
        segments=observed_advert_segments(self.s,rows) if self.route_visible.get() else []
        self.map.update_nodes(rows,self.selected,segments)
        count=len([r for r in rows if located(r)])
        self.map_count.configure(text=f"{count} located / {len(rows)} visible")
        if self.s.get("link")!=self.auto_fit_link and count and self.is_ready():
            self.auto_fit_link=self.s.get("link");self.map.fit(rows)
        node=self.selected_node()
        if node:
            own=next((r for r in self.all_nodes() if r.get("source")=="Own radio"),{})
            km=distance(node,own)
            info=[ROLES.get(node.get("type"),"Other"),node.get("source",""),
                  f"Key {node['key'][:16]}…"]
            if located(node):info.append(f"{node['lat']:.6f}, {node['lon']:.6f}")
            else:info.append("No reported position")
            if km is not None:info.append(f"{km:.2f} km geographic distance")
            if node.get("heard"):info.append(f"Last observed {clock(node['heard'])}")
            if node.get("rssi") is not None:info.append(f"Last-hop {node['rssi']} dBm / {node.get('snr')} dB")
            self.node_title.configure(text=node.get("name") or node["key"][:12])
            self.node_detail.configure(text="\n".join(info))
        else:
            self.node_title.configure(text="Select a marker")
            self.node_detail.configure(text="Click a marker to inspect its reported position.")
        self.fav_btn.configure(state="normal" if node else "disabled")
        self.watch_btn.configure(state="normal" if node else "disabled")
        self.map_dm.configure(state="normal" if node and node.get("type")==1 and self.is_ready() and node.get("source")!="Own radio" else "disabled")

    def select_node(self,key):
        self.selected=key;self.refresh_map()
        if self.node_tree.exists(key):
            self.node_tree.selection_set(key)

    def choose_node(self,*_):
        if self.node_tree.selection():
            self.selected=self.node_tree.selection()[0];self.refresh_map()

    def view_node(self):
        n=self.selected_node()
        if not n or not located(n): self.notice("Select a located node.");return
        self.show("Map")
        self.map.fit([n])

    def open_dm(self):
        n=self.selected_node()
        if not n or n.get("type")!=1 or n.get("source")=="Own radio":
            self.notice("Select a known companion chat node.");return
        if self.pending_draft:
            self.notice("Wait for the current send request to finish.");return
        if self.draft.get("1.0","end-1c").strip():
            if not messagebox.askyesno("Discard draft?","Open another direct chat and discard the unsent draft?"):return
            self.draft.delete("1.0","end")
        self.worker.command("dm",self.s.get("link"),n["key"])

    def save_prefs(self):
        from .demo import PEERS, SELF
        demo_keys={k.hex() for k,*_ in PEERS}|{SELF.hex()}
        self.settings["favorites"]=sorted(self.favorites-demo_keys)
        self.settings["watches"]=sorted(self.watches-demo_keys)
        try:save_settings(self.settings_path,self.settings)
        except OSError as exc:self.notice(f"Settings not saved: {exc}")

    def toggle_fav(self):
        if not self.selected_node():return
        if self.selected in self.favorites:self.favorites.remove(self.selected)
        else:self.favorites.add(self.selected)
        if not self.s.get("demo"):self.save_prefs()
        self.refresh()

    def toggle_watch(self):
        if not self.selected_node():return
        if self.selected in self.watches:self.watches.remove(self.selected)
        else:self.watches.add(self.selected)
        if not self.s.get("demo"):self.save_prefs()
        self.refresh()

    def refresh_nodes(self):
        mode=self.node_mode.get();query=self.node_query.get().lower()
        items=[]
        for n in self.all_nodes():
            if mode=="Favorites" and not n["favorite"]:continue
            if mode=="Watched" and not n["watched"]:continue
            if mode=="Located" and not located(n):continue
            if query not in (n.get("name","")+" "+n["key"]).lower():continue
            position=f"{n['lat']:.5f}, {n['lon']:.5f}" if located(n) else "Not reported"
            flags=" ".join([label for flag,label in [(n["favorite"],"★"),(n["watched"],"Watch")] if flag])
            items.append((n["key"],(n.get("name") or n["key"][:8],ROLES.get(n.get("type"),"Other"),n["key"][:12],
                         position,clock(n.get("heard")) if n.get("heard") else "—",flags)))
        self.rows(self.node_tree,items)

    def choose_conversation(self,*_):
        sel=self.convs.selection()
        if sel and sel[0]!=self.selected_conv:
            if self.pending_draft:
                if self.convs.exists(self.selected_conv):self.convs.selection_set(self.selected_conv)
                return  # keep composer bound until enqueue outcome
            if self.draft.get("1.0","end-1c").strip():
                if not messagebox.askyesno("Discard draft?","Switch conversations and discard the unsent draft?"):
                    if self.convs.exists(self.selected_conv):self.convs.selection_set(self.selected_conv)
                    return
                self.draft.delete("1.0","end")
            self.selected_conv=sel[0]
            self.worker.command("read",self.s.get("link"),sel[0])
            self.refresh_chat()

    def conv(self):
        return next((c for c in self.s.get("conversations",[]) if c["id"]==self.selected_conv),None)

    def refresh_chat(self):
        items=[(c["id"],((" # " if c.get("channel") else " ◇ ")+c.get("title",""),c.get("unread",0)))
               for c in self.s.get("conversations",[])]
        self.rows(self.convs,items)
        c=self.conv()
        if c:
            self.chat_title.configure(text=c.get("title") or c["id"])
            messages=c.get("history",[])+c.get("messages",[])
        else:
            self.chat_title.configure(text="Select a conversation")
            messages=[]
        cache=(self.selected_conv,messages)
        if cache!=self.last_transcript:
            self.last_transcript=cache
            at_end=self.transcript.yview()[1]>=.95
            self.transcript.configure(state="normal");self.transcript.delete("1.0","end")
            for m in messages:
                mine=m.get("mine")
                meta=f"{clock(m.get('timestamp'))}    "+STATUS.get(m.get("status"),"Unknown")
                if m.get("archived"):meta+=" · Saved"
                self.transcript.insert("end",(m.get("who") or ("You" if mine else "Unknown"))+"\n","mine" if mine else "other")
                self.transcript.insert("end",str(m.get("text",""))+"\n","mine" if mine else "other")
                self.transcript.insert("end",meta+"\n\n","meta")
            self.transcript.configure(state="disabled")
            if at_end:self.transcript.see("end")
        self.refresh_send()

    def refresh_send(self):
        text=self.draft.get("1.0","end-1c")
        n=len(text.encode("utf-8"));self.byte_count.configure(text=f"{n} / 150 bytes",fg=WARN if n>150 else MUTED)
        c=self.conv()
        token=conversation_identity(self.s,c) if c else None
        target=(self.s.get("link"),c["id"],token) if c and token else None
        if not text:self.draft_target=None
        elif self.draft_target is None:self.draft_target=target
        ok=bool(c and self.is_ready() and token and self.draft_target==target and text.strip() and 0<n<=150 and not self.pending_draft)
        self.send_btn.configure(state="normal" if ok else "disabled")

    def send_message(self):
        c=self.conv()
        text=self.draft.get("1.0","end-1c")
        token=conversation_identity(self.s,c) if c else None
        if not (token and self.draft_target==(self.s.get("link"),c["id"],token) and self.is_ready() and 0<len(text.encode("utf-8"))<=150 and text.strip() and not self.pending_draft):return
        if self.worker.command("send",self.s.get("link"),c["id"],token,text):
            self.pending_draft=text;self.refresh_send()

    def refresh_feed(self):
        packets=self.s.get("heardPackets",[])
        self.feed_summary.configure(text=summary(packets))
        self.rows(self.feed,[(str(p["receptionSequence"]),(clock(p.get("receivedAt")),PACKET_TYPES.get(p["type"],f"Type {p['type']}"),
                          p.get("name") or p.get("sender") or "—","Flood" if p["flood"] else "Direct route",
                          len(p.get("hops",[])) if p["flood"] else "—",p.get("rssi","—"),p.get("snr","—"))) for p in reversed(packets)])

    def refresh_status(self):
        s=self.s;c=s.get("radioConfig",{})
        values={"State":s.get("status","Disconnected"),"Identity":s.get("selfName") or "—",
                "Firmware":s.get("firmware") or "—","Model":c.get("model") or "—",
                "Battery":f"{s['batteryMv']} mV" if s.get("batteryMv",-1)>0 else "—",
                "Frequency":f"{c.get('frequencyMHz')} MHz" if c.get("valid") else "—",
                "Bandwidth":f"{c.get('bandwidthKHz')} kHz" if c.get("valid") else "—",
                "Spreading / coding":f"SF{c.get('spreadingFactor')} / CR{c.get('codingRate')}" if c.get("valid") else "—",
                "TX power":f"{c.get('txPower')} dBm" if c.get("valid") else "—",
                "Channels":str(len(s.get("channels",[]))),"Advert result":ADVERT.get(s.get("advertState",0),"Unknown")}
        for k,v in values.items():self.status_fields[k].configure(text=v)
        enabled=self.is_ready() and s.get("advertState")!=1
        for b in (self.direct_advert,self.flood_advert):b.configure(state="normal" if enabled else "disabled")

    def advert(self,flood):
        if not self.is_ready():return
        mode="flood" if flood else "direct"
        if self.s.get("demo") or messagebox.askyesno("Send "+mode+" advert?",
             f"Send one {mode} advert using the radio's configured identity and location-sharing settings?"):
            self.worker.command("advert",self.s.get("link"),flood)

    def open_pack(self):
        path=filedialog.askopenfilename(filetypes=[("Raster PMTiles v3","*.pmtiles")])
        if not path:return
        try:
            self.map.import_pack(path);self.pack_name.configure(text=Path(path).name)
        except Exception as exc:messagebox.showerror("Cannot open basemap",str(exc))

    def clear_pack(self):
        self.map.radio_only();self.pack_name.configure(text="Radio-only")

    def export_csv(self):
        import csv
        name=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile="meshhalla-traffic.csv")
        if not name:return
        cols=["receivedAt","receptionSequence","type","flood","rssi","snr"]
        try:
            with open(name,"w",encoding="utf-8",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=cols+["hopCount","demo"]);writer.writeheader()
                for p in self.s.get("heardPackets",[]):
                    writer.writerow({**{k:p.get(k) for k in cols},"hopCount":len(p.get("hops",[])) if p.get("flood") else "",
                                     "demo":bool(self.s.get("demo"))})
            self.notice("Traffic CSV saved.")
        except OSError as exc:messagebox.showerror("Export failed",str(exc))

    def export_debug(self):
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")],initialfile="meshhalla-diagnostics.json")
        if path:
            try:
                Path(path).write_text(json.dumps(safe_diagnostics(self.s),indent=2,allow_nan=False),encoding="utf-8")
                self.notice("Redacted diagnostics saved.")
            except (OSError,ValueError) as exc:messagebox.showerror("Export failed",str(exc))

    def open_data(self):
        import os
        if hasattr(os,"startfile"):os.startfile(str(self.directory))
        else:self.notice(str(self.directory))

    def close_app(self):
        if self.closing:return
        self.closing=True
        self.notice("Closing radio link and local archive…")
        self.worker.close()
        self.map.radio_only()
        # Wait for worker cleanup; UI remains responsive.
        self.after(15000,self.force_close_offer)

    def force_close_offer(self):
        if self.closing and self.worker.thread.is_alive():
            if messagebox.askyesno("Radio still closing","Exit now? The radio cleanup may be incomplete."):
                self.destroy()
            else:self.after(15000,self.force_close_offer)

def main():
    App().mainloop()

if __name__=="__main__": main()
