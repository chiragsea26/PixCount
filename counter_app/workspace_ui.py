"""Windows dashboard and searchable libraries."""
import base64
from datetime import datetime
from io import BytesIO
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from .visuals import NAVY, MINT, INK, MUTED, TEAL, EDGE, PAPER, icon


def stamp(value):
    try:
        return datetime.fromisoformat(value).astimezone().strftime('%d %b %Y  ·  %H:%M')
    except (ValueError,TypeError):
        return str(value)[:19]


def banner(canvas):
    c=canvas
    w,h=c.winfo_width(),c.winfo_height()
    c.delete('all')
    for i in range(90):
        f=i/90
        shade='#%02x%02x%02x'%(16,32+int(52*f),57+int(47*f))
        c.create_rectangle(w*f,0,w*(i+1)/90+1,h,outline='',fill=shade)
    for x in range(w//2,w,28):
        for y in range(8,h,18):
            c.create_line(x,y,x+2,y,fill='#37657a')
    scale=min(h/200,w/850)
    def xy(x,y):
        return w-196*scale+x*scale,h/2+y*scale
    def points(p):
        return [xy(x,y) for x,y in p]
    def poly(p,fill):
        c.create_polygon(points(p),fill=fill)
    poly([(-224,96),(194,-115),(246,-90),(-170,124)],'#315d74')
    poly([(-224,89),(194,-122),(246,-97),(-170,117)],'#193950')
    for j in range(-200,220,22):
        c.create_line(*xy(j,-j/2-10),*xy(j+42,-j/2+10),fill='#335e75',width=2)
    for shift in (-106,106,0):
        def face(vertices,fill):
            poly([(x+shift,y-shift/2) for x,y in vertices],fill)
        face([(-36,-19),(0,0),(0,41),(-36,22)],'#32b7a8')
        face([(36,-19),(0,0),(0,41),(36,22)],'#087675')
        face([(-36,-19),(0,-38),(36,-19),(0,0)],'#90f6df')
        face([(-23,-26),(-15,-30),(21,-11),(13,-7)],'#438996')
        face([(13,-7),(21,-11),(21,2),(13,6)],'#246074')
        face([(-28,0),(-11,9),(-11,20),(-28,11)],'#d4fff5')
    for i in (-1,1):
        for j in (-1,1):
            c.create_line(points([(i*33,j*52),(i*55,j*52),(i*55,j*30)]),fill='#9cfff2',width=3)
    c.create_line(*xy(-70,2),*xy(70,2),fill='#67fbd8',width=2)
    c.create_text(24,h*.19,text='P R O D U C T I O N    /    C O U N T I N G',anchor='w',fill=MINT,font=('Segoe UI',9,'bold'))
    c.create_text(23,h*.43,text='Ready to count?',anchor='w',fill='white',font=('Segoe UI',23,'bold'))
    c.create_text(25,h*.63,text='Choose a source, then draw a counting line or area.',anchor='w',fill='#d2e6ef',font=('Segoe UI',10))
    c.create_window(24,h*.835,anchor='w',window=c.actions)


class Dashboard:
    def __init__(self,app,home,glyph):
        self.app=app
        self.icons=[]
        self.hero=tk.Canvas(home,height=182,width=1,bg=NAVY,highlightthickness=0)
        self.hero.pack(fill='x')
        self.hero.actions=tk.Frame(self.hero,bg='#10304a')
        def button(where,title,symbol,command,primary=False):
            b=ttk.Button(where,text='  '+title,image=glyph(symbol,primary),compound='left',command=command,
                         style='Go.TButton' if primary else 'TButton',cursor='hand2')
            b.pack(side='left',padx=(0,7))
            return b
        self.camera=button(self.hero.actions,'Open camera','camera',lambda:app.open_media(int(app.camera.get())),True)
        self.file=button(self.hero.actions,'Photo or video','photo',app.choose)
        self.hero.bind('<Configure>',lambda e:banner(self.hero))
        self.summary=ttk.Frame(home)
        self.summary.pack(fill='x',pady=10)
        self.stats=[]
        for i,(name,key,color,tint) in enumerate([
            ('Saved sessions','clock','#175bb2','#e8f1ff'),('Custom objects','box',TEAL,'#dff9f1'),
            ('Saved stations','station','#6851b6','#f1edff')]):
            self.summary.columnconfigure(i,weight=1,uniform='stats')
            box=tk.Frame(self.summary,bg='white',padx=14,pady=9)
            box.grid(row=0,column=i,sticky='nsew',padx=(0,10 if i<2 else 0))
            self.icons.append(icon(key,color,22))
            tk.Label(box,image=self.icons[-1],bg=tint,padx=8,pady=8,width=38,height=38).pack(side='left',padx=(0,12))
            value=tk.Label(box,text='0',bg='white',fg=INK,font=('Segoe UI',16,'bold'))
            value.pack(anchor='w')
            tk.Label(box,text=name,bg='white',fg=MUTED,font=('Segoe UI',9)).pack(anchor='w')
            self.stats.append(value)
        body=ttk.Frame(home);body.pack(fill='both',expand=True)
        practice=tk.Frame(body,bg='white',padx=16,pady=10)
        practice.pack(side='right',fill='y',padx=(10,0))
        tk.Label(practice,text='Practice with samples',font=('Segoe UI',12,'bold'),bg='white',fg=INK).pack(anchor='w')
        for label,symbol,act in [('Rectangle test','rectangle',app.demo),('Line crossing test','gate',lambda:app.demo(True))]:
            b=ttk.Button(practice,text='  '+label,image=glyph(symbol),compound='left',command=act,cursor='hand2')
            b.pack(fill='x',pady=(6,0))
        panel=tk.Frame(body,bg='white',padx=16,pady=10)
        panel.pack(side='left',fill='both',expand=True)
        header=tk.Frame(panel,bg='white');header.pack(fill='x')
        tk.Label(header,text='Recent sessions',font=('Segoe UI',12,'bold'),bg='white',fg=INK).pack(side='left')
        tk.Button(header,text='View history  →',bg='white',fg=TEAL,bd=0,cursor='hand2',command=lambda:app.tabs.select(app.history)).pack(side='right')
        self.recent=tk.Frame(panel,bg='white');self.recent.pack(fill='both',expand=True)
        home.bind('<Configure>',lambda e:self.hero.configure(height=min(225,max(150,int(e.height*.39)))))

    def refresh(self):
        app=self.app
        for label,n in zip(self.stats,(len(app.rows),len(app.profiles),len(app.saved))):
            label.configure(text=f'{n:,}')
        for child in self.recent.winfo_children():child.destroy()
        for i,r in enumerate(app.rows[:4]):
            row=tk.Frame(self.recent,bg='#f3f8fb',pady=6,padx=8,cursor='hand2')
            row.pack(fill='x',pady=(5,0))
            for text,side,color in [(str(r[8]),'right',TEAL),(str(r[2])[:26],'left',INK),(stamp(r[0]),'left',MUTED)]:
                tk.Label(row,text=text,fg=color,bg='#f3f8fb',font=('Segoe UI Semibold',10)).pack(side=side,padx=6)
            for w in [row,*row.winfo_children()]:w.bind('<Button-1>',lambda e,k=i:app.show_report(k))
        if not app.rows:
            tk.Label(self.recent,text='Your first saved count will appear here.',bg='white',fg=MUTED).pack(anchor='w',pady=15)


class Library:
    def __init__(self,app,parent,station,glyph):
        self.app=app
        self.station=station
        self.parent=parent
        top=ttk.Frame(parent);top.pack(fill='x',pady=(4,10))
        title='Counting stations' if station else 'Object library'
        ttk.Label(top,text=title,font=('Segoe UI',16,'bold')).pack(side='left')
        self.query=tk.StringVar()
        ttk.Entry(top,textvariable=self.query,width=26).pack(side='right')
        ttk.Label(top,text='Search  ').pack(side='right')
        card=tk.Frame(parent,bg='white',padx=16,pady=13)
        card.pack(side='right',fill='both',padx=(10,0))
        self.title=tk.Label(card,bg='white',fg=INK,font=('Segoe UI',14,'bold'),wraplength=278)
        self.title.pack(anchor='w')
        self.picture=tk.Canvas(card,bg=NAVY,width=280,height=146,highlightthickness=0)
        self.picture.pack(pady=12)
        self.description=tk.Label(card,bg='white',fg=MUTED,wraplength=275,justify='left',anchor='w')
        self.description.pack(fill='x')
        self.use=ttk.Button(card,text='Use in Count   →',style='Go.TButton',command=self.apply,cursor='hand2')
        self.use.pack(fill='x',pady=10)
        ttk.Button(card,text='  '+('Draw a new zone' if station else 'Draw a reference'),image=glyph('pencil'),compound='left',command=self.create).pack(fill='x')
        self.listing=ttk.Treeview(parent,columns=('name','type'),show='headings',selectmode='browse')
        self.listing.heading('name',text='Station' if station else 'Object')
        self.listing.heading('type',text='Method' if station else 'Recognition')
        for col in ('name','type'):self.listing.column(col,width=160,minwidth=60)
        scroll=ttk.Scrollbar(parent,orient='vertical',command=self.listing.yview)
        scroll.pack(side='right',fill='y')
        self.listing.configure(yscrollcommand=scroll.set)
        self.listing.pack(fill='both',expand=True)
        self.listing.tag_configure('stripe',background='#f5f9fc')
        self.listing.bind('<<TreeviewSelect>>',lambda _:self.preview())
        self.listing.bind('<Double-1>',lambda _:self.apply())
        self.query.trace_add('write',lambda *_:self.populate())

    def populate(self):
        term=self.query.get().casefold()
        self.listing.delete(*self.listing.get_children())
        self.items=[]
        values=self.app.stations['values'] if self.station else self.app.objects['values']
        for name in values:
            if term not in name.casefold() or not self.station and name=='Sample washers':continue
            if self.station:
                s=self.app.saved.get(name,{})
                method='Crossings' if s.get('mode',name=='Center line') else 'Arrivals' if s.get('entries') else 'Inside area'
            else:method='Reference' if name in self.app.profiles else 'YOLO'
            i=len(self.items)
            self.items.append(name)
            self.listing.insert('','end',iid=str(i),values=(name,method),tags=('stripe',) if i%2 else ())
        if self.items:self.listing.selection_set('0')
        self.preview()

    def selected(self):
        item=self.listing.selection()
        return self.items[int(item[0])] if item else None

    def preview(self):
        name=self.selected()
        self.title.configure(text=name or 'No results')
        self.use.configure(state='normal' if name else 'disabled')
        c=self.picture;c.delete('all')
        for x in range(10,280,20):
            for y in range(10,146,20):c.create_line(x,y,x+2,y,fill='#37657a')
        msg='Try a different search.'
        if name and self.station:
            s=self.app.saved.get(name,{})
            line=s.get('mode',name=='Center line')
            r=s.get('region') or self.app.station_region(s) if s else ((.5,0,.5,1) if line else (0,0,1,1))
            coords=[10+v*(126 if i%2 else 260) for i,v in enumerate(r)]
            if line:c.create_line(*coords,fill=MINT,width=3)
            else:c.create_rectangle(*coords,outline=MINT,width=3)
            msg='Counts crossings between the endpoints.' if line else 'Counts each arrival once per track.' if s.get('entries') else 'Counts object centers inside the rectangle.'
        elif name and name in self.app.profiles:
            refs=self.app.profiles[name]['refs']
            im=Image.open(BytesIO(base64.b64decode(refs[0].split(',')[1])))
            im.thumbnail((260,135))
            self.photo=ImageTk.PhotoImage(im);c.create_image(140,73,image=self.photo)
            msg=f'OpenCV matching with {len(refs)} saved reference(s). Use consistent lighting and scale.'
        elif name:
            self.photo=icon('box',MINT,58)
            c.create_image(140,62,image=self.photo)
            c.create_text(140,114,text='YOLOv4-tiny',fill='white',font=('Segoe UI',10,'bold'))
            msg='Built-in category. Choose a camera, photo or video to detect this object.'
        self.description.configure(text=msg)

    def apply(self):
        name=self.selected()
        if not name:return
        a=self.app
        a.tabs.select(a.main)
        if self.station:a.station.set(name);a.select_station()
        else:a.obj.set(name);a.select_object()

    def create(self):
        a=self.app;a.tabs.select(a.main)
        if self.station:a.status.set('Choose the method, drag a zone, then select Save station.')
        else:a.reference()

