"""Local raster PMTiles map and radio-only Web Mercator canvas."""
import html
import io
import math
import mmap
import re
import struct
import tkinter as tk
from collections import OrderedDict
from pathlib import Path
from .model import world, geographic, located, ROLES, COLORS, MAX_LAT

BG = "#101c28"
GRID = "#233447"
MUTED = "#8197a8"
TEXT = "#e7f2f6"

class Pack:
    def __init__(self,path):
        from pmtiles.reader import Reader
        self.path = Path(path)
        length = self.path.stat().st_size
        if not 127 <= length <= 2*1024**3: raise ValueError("PMTiles pack must be 127 bytes to 2 GiB.")
        self.file = self.path.open("rb")
        self.map = None
        try:
            h=self.file.read(127)
            if h[:8] != b"PMTiles\x03" or h[99] not in (2,3,4) or h[97] not in (1,2) or h[98]!=1:
                raise ValueError("Only PMTiles v3 PNG, JPEG or WebP raster packs (none/gzip directories) are supported.")
            for i in (8,24,40,56):
                off,n=struct.unpack_from("<QQ",h,i)
                if off+n>length or (n and off<127):
                    raise ValueError("Invalid PMTiles section offsets.")
            root_size=struct.unpack_from("<Q",h,16)[0]
            meta_size=struct.unpack_from("<Q",h,32)[0]
            if not 0 < root_size < 16384 or not 0 < meta_size <= 262144:
                raise ValueError("Invalid PMTiles directory or metadata size.")
            self.min_zoom,self.max_zoom=h[100],h[101]
            if not 0<=self.min_zoom<=self.max_zoom<=22:
                raise ValueError("Invalid PMTiles zoom range.")
            self.bounds=tuple(v/1e7 for v in struct.unpack_from("<iiii",h,102))
            west,south,east,north=self.bounds
            if not (-180<=west<east<=180 and -85.052<=south<north<=85.052):
                raise ValueError("Invalid PMTiles bounds or crosses antimeridian.")
            self.map=mmap.mmap(self.file.fileno(),0,access=mmap.ACCESS_READ)
            def read(offset,size):
                if offset<0 or size<0 or size>8*1024**2 or offset+size>length:
                    raise ValueError("PMTiles read outside allowed range.")
                return self.map[offset:offset+size]
            self.reader=Reader(read)
            metadata=self.reader.metadata()
            attribution=metadata.get("attribution") if isinstance(metadata,dict) else ""
            self.attribution=html.unescape(re.sub(r"<[^>]*>","",str(attribution or "Attribution not supplied")))[:240]
        except Exception:
            self.close()
            raise

    def tile(self,z,x,y):
        from PIL import Image, ImageTk
        if not self.min_zoom<=z<=self.max_zoom: return None
        raw=self.reader.get(z,x,y)
        if not raw: return None
        with Image.open(io.BytesIO(raw)) as im:
            if im.size not in ((256,256),(512,512)): raise ValueError("Unexpected raster tile dimensions.")
            img=im.convert("RGB").resize((256,256),Image.Resampling.BILINEAR)
        return ImageTk.PhotoImage(img)

    def close(self):
        if self.map is not None: self.map.close(); self.map=None
        self.file.close()

class MapCanvas(tk.Canvas):
    def __init__(self,parent,on_select,on_error):
        super().__init__(parent,bg=BG,highlightthickness=0)
        self.on_select,self.on_error=on_select,on_error
        self.cx,self.cy=0.5,0.5
        self.zoom=2
        self.rows=[]
        self.selected=""
        self.packfile=None
        self.tiles=OrderedDict()
        self.markers={}
        self.segments=[]
        self.drag=None
        self.moved=False
        self.pending=False
        self.bind("<Configure>",lambda e:self.schedule())
        self.bind("<ButtonPress-1>",self.press)
        self.bind("<B1-Motion>",self.pan)
        self.bind("<ButtonRelease-1>",self.release)
        self.bind("<MouseWheel>",lambda e:self.change_zoom(1 if e.delta>0 else -1,e.x,e.y))
        self.bind("<Button-4>",lambda e:self.change_zoom(1,e.x,e.y))
        self.bind("<Button-5>",lambda e:self.change_zoom(-1,e.x,e.y))

    def update_nodes(self,rows,selected,segments=()):
        if self.rows!=rows or self.selected!=selected or self.segments!=segments:
            self.rows,self.selected,self.segments=rows,selected,segments
            self.schedule()

    def schedule(self):
        if not self.pending:
            self.pending=True
            self.after_idle(self.draw)

    def change_zoom(self,delta,x=None,y=None):
        w,h=max(self.winfo_width(),1),max(self.winfo_height(),1)
        x=w/2 if x is None else x
        y=h/2 if y is None else y
        factor=256*2**self.zoom
        px=self.cx+(x-w/2)/factor
        py=self.cy+(y-h/2)/factor
        self.zoom=max(1,min(22,self.zoom+delta))
        factor=256*2**self.zoom
        self.cx=(px-(x-w/2)/factor)%1
        self.cy=max(0,min(1,py-(y-h/2)/factor))
        self.schedule()

    def fit(self,rows=None):
        points=[world(n["lat"],n["lon"]) for n in (self.rows if rows is None else rows) if located(n)]
        if not points:
            self.cx,self.cy,self.zoom=.5,.5,2
        else:
            xs=[x for x,y in points]; ys=[y for x,y in points]
            # Unwrap around first point to support contacts on either side of ±180.
            xs=[xs[0]+((x-xs[0]+.5)%1-.5) for x in xs]
            self.cx=((min(xs)+max(xs))/2)%1; self.cy=(min(ys)+max(ys))/2
            w,h=max(280,self.winfo_width()-100),max(250,self.winfo_height()-100)
            spanx,spany=max(max(xs)-min(xs),1e-7),max(max(ys)-min(ys),1e-7)
            self.zoom=max(1,min(15,int(math.floor(math.log2(min(w/spanx,h/spany)/256)))))
        self.schedule()

    def import_pack(self,path):
        candidate=Pack(path)
        self.radio_only()
        self.packfile=candidate
        west,south,east,north=candidate.bounds
        self.fit([{"hasLocation":True,"lat":south,"lon":west},
                  {"hasLocation":True,"lat":north,"lon":east}])
        self.zoom=max(candidate.min_zoom,min(candidate.max_zoom,self.zoom))
        self.schedule()

    def radio_only(self):
        if self.packfile: self.packfile.close()
        self.packfile=None
        self.tiles.clear()
        self.schedule()

    def press(self,e):
        self.drag=(e.x,e.y,self.cx,self.cy)
        self.moved=False

    def pan(self,e):
        if not self.drag:return
        x,y,cx,cy=self.drag
        factor=256*2**self.zoom
        if abs(e.x-x)+abs(e.y-y)>4: self.moved=True
        if self.moved:
            self.cx=(cx-(e.x-x)/factor)%1
            self.cy=max(0,min(1,cy-(e.y-y)/factor))
            self.schedule()

    def release(self,e):
        if self.drag and not self.moved:
            hits=[(math.hypot(e.x-x,e.y-y),key) for key,(x,y) in self.markers.items()]
            if hits:
                dist,key=min(hits)
                if dist<=17: self.on_select(key)
        self.drag=None

    def draw(self):
        self.pending=False
        if not self.winfo_exists(): return
        self.delete("all")
        w,h=self.winfo_width(),self.winfo_height()
        scale=256*2**self.zoom
        left,top=self.cx*scale-w/2,self.cy*scale-h/2
        count=2**self.zoom
        active=set()
        has_tiles=False
        if self.packfile:
            try:
                for x in range(math.floor(left/256),math.ceil((left+w)/256)):
                    for y in range(max(0,math.floor(top/256)),min(count,math.ceil((top+h)/256))):
                        key=(self.zoom,x%count,y)
                        active.add(key)
                        if key not in self.tiles:
                            self.tiles[key]=self.packfile.tile(*key)
                        self.tiles.move_to_end(key)
                        img=self.tiles[key]
                        if img:
                            has_tiles=True
                            self.create_image(x*256-left,y*256-top,image=img,anchor="nw")
                while len(self.tiles)>max(128,len(active)):
                    key=next(iter(self.tiles))
                    if key in active:
                        self.tiles.move_to_end(key); continue
                    self.tiles.popitem(last=False)
            except Exception as exc:
                self.on_error("Basemap unavailable: "+str(exc))
                self.radio_only()
        if not has_tiles:
            # Local geographic grid, not fabricated roads or boundaries.
            for x in range(0,w,80):self.create_line(x,0,x,h,fill=GRID)
            for y in range(0,h,80):self.create_line(0,y,w,y,fill=GRID)
            self.create_text(w/2,20,fill=MUTED,text="RADIO-ONLY GRID" if not self.packfile else "NO TILE AT THIS VIEW • RADIO OVERLAY",font=("Segoe UI",10,"bold"))
        for a,b in self.segments:
            x1,y1=world(a["lat"],a["lon"]);x2,y2=world(b["lat"],b["lon"])
            ax=((x1-self.cx+.5)%1-.5)*scale+w/2
            bx=ax+((x2-x1+.5)%1-.5)*scale
            ay=(y1-self.cy)*scale+h/2;by=(y2-self.cy)*scale+h/2
            self.create_line(ax,ay,bx,by,fill="#62b5e8",width=2,dash=(7,5))
        self.markers={}
        for n in self.rows:
            if not located(n):continue
            x,y=world(n["lat"],n["lon"])
            x=((x-self.cx+.5)%1-.5)*scale+w/2
            y=(y-self.cy)*scale+h/2
            if not (-25<x<w+25 and -25<y<h+25):continue
            key=n["key"]; self.markers[key]=(x,y)
            color=COLORS.get(n.get("type"),"#9dacb9")
            own=n.get("source")=="Own radio"
            if key==self.selected:
                self.create_oval(x-14,y-14,x+14,y+14,outline="#ffffff",width=2)
            if own:
                self.create_polygon(x,y-10,x+10,y,x,y+10,x-10,y,fill="#f2f6ff",outline=BG,width=2)
            elif n.get("type")==2:
                self.create_polygon(x,y-10,x+10,y+8,x-10,y+8,fill=color,outline=BG,width=2)
            elif n.get("type")==3:
                self.create_rectangle(x-8,y-8,x+8,y+8,fill=color,outline=BG,width=2)
            else:
                self.create_oval(x-8,y-8,x+8,y+8,fill=color,outline=BG,width=2)
            if n.get("favorite"):
                self.create_text(x+10,y-10,text="★",fill="#ffd379",font=("Segoe UI",11,"bold"))
            label=n.get("name") or key[:8]
            self.create_text(x+13,y,text=label,anchor="w",fill=TEXT, font=("Segoe UI",10,"bold"))
        lat,lon=geographic(self.cx,self.cy)
        self.create_text(10,h-13,anchor="w",text=f"z{self.zoom}  {lat:.4f}°, {lon:.4f}°",fill=MUTED,font=("Segoe UI",10))
        if self.packfile:
            self.create_text(w-10,h-13,anchor="e",text=self.packfile.attribution,fill=TEXT,font=("Segoe UI",9),width=max(100,w-210),justify="right")
