"""Windows desktop client. OpenCV runs on a worker thread, Tk owns the display."""
import base64
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from uuid import uuid4

from PIL import Image, ImageTk
import cv2 as cv
import numpy as np
from .detection import names, detect, sample
import logging
from .storage import open_store, match, decode_refs, match_profile, prepare_profile
from .tracking import Tracker, normal
from .measurement import agreement,metrics
from . import smart
from .workspace_ui import Dashboard, Library, stamp

db = open_store()

MODES=('Rectangle · inside now','Line · crossings','Rectangle · arrivals')
DIR=('Left to right','Right to left','Top to bottom','Bottom to top','Both directions')
SAMPLE='Sample washers'
SMART='Smart Mode - enter a description...'
from .visuals import TEAL, INK, PAPER, NAVY, MINT, MUTED, icon, set_theme, draw_header
def now():
    return datetime.now(timezone.utc).isoformat()


def scaled(frame):
    k=min(1,900/max(frame.shape[:2]))
    return cv.resize(frame,None,fx=k,fy=k,interpolation=cv.INTER_AREA) if k<1 else frame


def read_photo(path):
    img=cv.imdecode(np.fromfile(path,dtype=np.uint8),cv.IMREAD_COLOR)
    if img is None:
        raise ValueError('Cannot decode this photo. Try a JPG or PNG.')
    return scaled(img)


def write_csv(path,rows):
    def cell(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Start','End','Object','Station','Mode','Source','Batch','Target','Count','Correction','Region %','Direction','Confidence','Log','ID','Automatic count','Verified count','Absolute error','Count accuracy'])
        writer.writerows([[cell(v) for v in [*r[:15],*metrics(r)]] for r in rows])


class Counter:
    def __init__(self,root):
        self.root=root
        root.title('Pix Count | Desktop')
        root.geometry('%dx%d'%(min(1180,root.winfo_screenwidth()-30),min(790,root.winfo_screenheight()-85)))
        root.configure(bg=PAPER)
        root.minsize(820,580)
        root.protocol('WM_DELETE_WINDOW',self.request_close)
        root.report_callback_exception=self.problem
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.job=None
        self.saving=False
        self.cap=None
        self.raw=None
        self.drag=None
        self.preview=None
        self.drawing_ref=False
        self.playing=False
        self.source='Sample'
        self.path=None
        self.index=0
        self.mode=tk.StringVar(value=MODES[0])
        self.direction=tk.StringVar(value=DIR[4])
        self.obj=tk.StringVar(value=SAMPLE)
        self.threshold=tk.IntVar(value=78)
        self.status=tk.StringVar(value='Starting...')
        self.counter=tk.StringVar(value='0')
        self.verified=tk.StringVar()
        self.accuracy=tk.StringVar(value='Not verified')
        self.score=tk.StringVar(value='')
        self.station=tk.StringVar(value='Full frame')
        self.batch=tk.StringVar()
        self.target=tk.StringVar()
        self.camera=tk.StringVar(value='0')
        data=sample()
        self.fixture=cv.imdecode(np.frombuffer(base64.b64decode(data['photo'].split(',')[1]),np.uint8),1)
        self.refs=decode_refs(data['refs'])
        self.region=(0,0,1,1)
        self.build()
        self.refresh()
        self.demo()
        self.tabs.select(self.home)
        root.after(20,self.poll)

    def problem(self,kind,err,tb):
        self.playing=False
        self.status.set(str(err))
        logging.error('Desktop control failed',exc_info=(kind,err,tb))
        import traceback
        traceback.print_exception(kind,err,tb)
        messagebox.showerror('Pix Count',str(err),parent=self.root)

    def build(self):
        style=ttk.Style()
        compact=self.root.winfo_screenheight()<820 or self.root.winfo_fpixels('1i')>110
        set_theme(style,compact)
        self.icons={}
        def glyph(name,white=False):
            key=(name,white)
            if key not in self.icons:self.icons[key]=icon(name,'white' if white else TEAL,16)
            return self.icons[key]
        top=tk.Canvas(self.root,height=60 if compact else 70,bg=NAVY,highlightthickness=0)
        top.pack(fill='x')
        top.brand=icon('scan',NAVY,40,True)
        self.root.iconphoto(True,top.brand)
        top.bind('<Configure>',lambda e:draw_header(top,e.width,e.height))
        tabs=ttk.Notebook(self.root);tabs.pack(fill='both',expand=True,padx=14,pady=8)
        main=ttk.Frame(tabs,padding=0);history=ttk.Frame(tabs,padding=8)
        self.main=main
        self.home=ttk.Frame(tabs)
        self.object_page=ttk.Frame(tabs)
        self.station_page=ttk.Frame(tabs)
        tabs.add(self.home,text='  Overview',image=glyph('station'),compound='left')
        tabs.add(main,text='  Count',image=glyph('scan'),compound='left')
        tabs.add(self.object_page,text='  Objects',image=glyph('box'),compound='left')
        tabs.add(self.station_page,text='  Stations',image=glyph('sliders'),compound='left')
        tabs.add(history,text='  History',image=glyph('clock'),compound='left')
        self.tabs=tabs
        self.history=history
        bar=ttk.Frame(main);bar.pack(fill='x',pady=(0,6))
        buttons={'Test rectangle':'rectangle','Test crossing':'gate','Open photo / video':'photo','Open camera':'camera',
                 'Draw reference':'pencil','Reset zone':'reset','Save station':'save','Pause':'pause','Restart':'reset',
                 'Refresh':'reset','Export CSV':'file'}
        self.motion_icons={k:glyph(k,True) for k in ('play','pause','reset')}
        def button(parent,label,command,go=False):
            b=ttk.Button(parent,text=label,command=command,style='Go.TButton' if go else 'TButton',width=0)
            if label in buttons:b.configure(image=glyph(buttons[label],go),compound='left',text='  '+label)
            b.configure(cursor='hand2')
            b.pack(side='left',padx=3)
            return b
        self.still=button(bar,'Test rectangle',self.demo)
        self.motion=button(bar,'Test crossing',lambda:self.demo(True))
        button(bar,'Open photo / video',self.choose)
        ttk.Label(bar,text=' Camera').pack(side='left')
        ttk.Combobox(bar,textvariable=self.camera,values=('0','1','2','3'),width=2,state='readonly').pack(side='left')
        button(bar,'Open camera',lambda:self.open_media(int(self.camera.get())),True)
        self.source_label=ttk.Label(bar,text='',foreground=TEAL);self.source_label.pack(side='right')
        side=ttk.Frame(main,style='Card.TFrame',padding=(13,6 if compact else 12))
        side.pack(side='right',fill='y',padx=(12,0))
        self.side=side
        self.heading=ttk.Label(side,text='  Session setup',style='Card.TLabel',font=('Segoe UI',12,'bold'),foreground=INK,image=glyph('sliders'),compound='left')
        self.heading.pack(anchor='w',pady=(0,4))
        def combo(title,var,values,fn):
            ttk.Label(side,text=title,style='Card.TLabel').pack(anchor='w',pady=(5,1))
            c=ttk.Combobox(side,textvariable=var,values=values,state='readonly',width=29)
            c.pack(fill='x')
            c.bind('<<ComboboxSelected>>',lambda _:fn())
            return c
        self.objects=combo('Object / Smart Mode',self.obj,[],self.select_object)
        self.last_choice=self.obj.get()
        self.smart_name=None
        self.obj.trace_add('write',self.remember_choice)
        buttonRow=ttk.Frame(side,style='Card.TFrame');buttonRow.pack(fill='x',pady=4)
        button(buttonRow,'Draw reference',self.reference)
        ttk.Label(buttonRow,text=' Min % ',style='Card.TLabel').pack(side='left')
        threshold=ttk.Spinbox(buttonRow,from_=20,to=95,width=3,textvariable=self.threshold,command=self.recount)
        threshold.pack(side='left')
        threshold.bind('<Return>',lambda e:self.recount())
        self.stations=combo('Station',self.station,[],self.select_station)
        self.modes=combo('Counting method',self.mode,MODES,self.mode_change)
        self.directions=combo('Crossing direction',self.direction,DIR,self.recount)
        controls=ttk.Frame(side,style='Card.TFrame');controls.pack(fill='x',pady=5)
        button(controls,'Reset zone',self.mode_change)
        button(controls,'Save station',self.save_station)
        row=ttk.Frame(side,style='Card.TFrame');row.pack(fill='x',pady=4)
        for title,var,width in [('Batch',self.batch,13),('Target',self.target,7)]:
            f=ttk.Frame(row,style='Card.TFrame');f.pack(side='left',padx=2)
            ttk.Label(f,text=title,style='Card.TLabel').pack(anchor='w')
            ttk.Entry(f,textvariable=var,width=width).pack()
        self.target.trace_add('write',lambda *_:self.update_count())
        self.save_button=ttk.Button(side,text='  Finish and save',image=glyph('check',True),compound='left',style='Go.TButton',command=self.finish,cursor='hand2')
        self.save_button.pack(fill='x',pady=6)
        self.status_bar=ttk.Label(main,textvariable=self.status,foreground=MUTED,font=('Segoe UI',9))
        self.status_bar.pack(side='bottom',anchor='w',pady=(6,0))
        actions=ttk.Frame(main,style='Card.TFrame',padding=(6,8));actions.pack(side='bottom',fill='x')
        self.toggle=button(actions,'Pause',self.play,True)
        button(actions,'Restart',self.restart)
        self.hint=ttk.Label(actions,text='Drag on the image to draw a zone',style='Card.TLabel')
        self.hint.pack(side='right',padx=6)
        countbar=tk.Frame(main,bg=NAVY,padx=12,pady=7)
        countbar.pack(fill='x')
        tk.Label(countbar,text='COUNT',bg=NAVY,fg='#a9c5dc',font=('Segoe UI',9,'bold')).pack(side='left',padx=(0,10))
        self.number=tk.Label(countbar,textvariable=self.counter,font=('Segoe UI',22,'bold'),bg=NAVY,fg=MINT)
        self.number.pack(side='left')
        button(countbar,'+1',lambda:self.correct(1)).pack(side='right')
        button(countbar,'−1',lambda:self.correct(-1)).pack(side='right')
        audit=tk.Frame(main,bg='#183451',padx=10,pady=6)
        audit.pack(fill='x')
        tk.Label(audit,text='Verified count',bg='#183451',fg='white',font=('Segoe UI',9)).pack(side='left')
        self.verify_entry=ttk.Entry(audit,textvariable=self.verified,width=9,justify='center',
            validate='key',validatecommand=(self.root.register(lambda v:not v or v.isascii() and v.isdigit() and len(v)<=9),'%P'))
        self.verify_entry.pack(side='left',padx=7)
        tk.Label(audit,textvariable=self.accuracy,bg='#183451',fg=MINT,font=('Segoe UI Semibold',10)).pack(side='left')
        self.verified.trace_add('write',lambda *_:self.update_count())
        self.quality=ttk.Label(side,textvariable=self.score,style='Card.TLabel')
        self.quality.pack(anchor='w')
        self.view=tk.Canvas(main,bg='#081525',highlightthickness=0,cursor='crosshair',width=1,height=1)
        self.view.pack(fill='both',expand=True)
        def fit(e):
            small=e.height<630
            style.configure('TButton',padding=(6,2 if small else 5))
            for w in ('TCombobox','TEntry','TSpinbox'):style.configure(w,padding=2 if small else 5)
            if small:self.heading.pack_forget()
            elif not self.heading.winfo_manager():self.heading.pack(before=self.side.winfo_children()[1],anchor='w',pady=(0,4))
            self.status_bar.configure(wraplength=max(260,e.width-310))
            if e.width<785:self.hint.pack_forget()
            else:self.hint.pack(side='right',padx=6)
        main.bind('<Configure>',fit)
        self.view.bind('<Configure>',lambda _:self.render())
        self.view.bind('<ButtonPress-1>',self.begin_draw)
        self.view.bind('<B1-Motion>',self.move_draw)
        self.view.bind('<ButtonRelease-1>',self.end_draw)
        tools=ttk.Frame(history);tools.pack(fill='x',pady=(0,8))
        button(tools,'Refresh',self.refresh)
        button(tools,'Export CSV',self.export)
        self.query=tk.StringVar()
        ttk.Entry(tools,textvariable=self.query,width=24).pack(side='right')
        ttk.Label(tools,text='Search history   ').pack(side='right')
        self.query.trace_add('write',lambda *_:self.history_rows())
        button(tools,'View report',lambda:self.report(None))
        columns=['Time','Object','Station','Mode','Batch','Target','Final','Accuracy']
        self.table=ttk.Treeview(history,columns=columns,show='headings')
        for c,w in zip(columns,[138,102,98,112,75,55,55,100]):
            self.table.heading(c,text=c);self.table.column(c,width=w,minwidth=35)
        self.table.tag_configure('stripe',background='#f0f6fa')
        scroll=ttk.Scrollbar(history,orient='vertical',command=self.table.yview)
        scroll.pack(side='right',fill='y')
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill='both',expand=True,padx=4)
        self.table.bind('<Double-1>',self.report)
        self.table.bind('<Return>',self.report)
        self.dashboard=Dashboard(self,self.home,glyph)
        self.libraries=[Library(self,self.object_page,False,glyph),Library(self,self.station_page,True,glyph)]
        self.tabs.bind('<<NotebookTabChanged>>',self.page_changed)
        for i in range(5):
            self.root.bind(f'<Control-Key-{i+1}>',lambda event,n=i:self.tabs.select(n))

    def page_changed(self,event):
        if not hasattr(self,'rows'):return
        if self.tabs.select()!=str(self.main) and self.playing:
            self.playing=False
            self.status.set('Paused while browsing. Resume to continue counting.')
        if self.tabs.select()==str(self.history) or self.tabs.select()==str(self.home):
            self.rows=db.read('sessions')
            self.history_rows()
            self.dashboard.refresh()


    def refresh(self):
        self.package_models={}
        self.profiles={p['name']:p for p in db.read('profiles') if p['id']!='demo-rings'}
        self.objects['values']=[SMART]+([self.smart_name] if self.smart_name else [])+([SAMPLE] if self.source=='Sample' else [])+list(self.profiles)+names
        self.saved={s['name']:s for s in db.read('stations')}
        self.stations['values']=['Full frame','Center line']+list(self.saved)
        self.rows=db.read('sessions')
        self.history_rows()
        self.dashboard.refresh()
        for library in self.libraries:library.populate()

    def history_rows(self):
        self.table.delete(*self.table.get_children())
        term=self.query.get().strip().casefold()
        self.filtered=[]
        for i,r in enumerate(self.rows):
            if term not in ' '.join(map(str,r[:9])).casefold()+' '+stamp(r[0]).casefold():continue
            self.filtered.append(r)
            self.table.insert('','end',iid=str(i),tags=('stripe',) if len(self.filtered)%2==0 else (),values=[stamp(r[0]),*r[2:5],*r[6:9],metrics(r)[3]])
        if self.filtered:self.table.selection_set(self.table.get_children()[0])

    def report(self,_):
        if self.table.selection():self.show_report(int(self.table.selection()[0]))

    def show_report(self,index):
        r=self.rows[index]
        panel=tk.Toplevel(self.root)
        panel.title('Session report')
        panel.transient(self.root)
        panel.configure(bg='white')
        panel.bind('<Escape>',lambda _:panel.destroy())
        title=tk.Frame(panel,bg=NAVY,padx=24,pady=15);title.pack(fill='x')
        tk.Label(title,text='FINAL COUNT',bg=NAVY,fg=MINT,font=('Segoe UI',9,'bold')).pack(anchor='w')
        tk.Label(title,text=f'{r[8]}  ·  {r[2]}',bg=NAVY,fg='white',font=('Segoe UI',18,'bold'),wraplength=405).pack(anchor='w')
        body=tk.Text(panel,width=50,height=14,bg='white',fg=INK,borderwidth=0,padx=22,pady=14,wrap='word',tabs=('134p',),font=('Segoe UI',10),spacing3=5)
        body.pack(fill='both',expand=True)
        body.tag_configure('key',foreground=MUTED,font=('Segoe UI Semibold',10))
        raw,verified,error,percent=metrics(r)
        for k,v in [('Count accuracy',percent),('Automatic count',raw),('Verified count',verified),('Absolute error',error),('Station',r[3]),('Method',r[4]),('Source',r[5]),('Batch',r[6]),('Target',r[7]),('Started',stamp(r[0])),('Finished',stamp(r[1])),('Correction',r[9]),('Region (%)',r[10]),('Direction',r[11]),('Confidence',str(r[12])+'%'),('Notes',r[13]),('Session ID',r[14])]:
            body.insert('end',k+'\t','key')
            body.insert('end',str(v if v!='' else '—')+'\n')
        body.configure(state='disabled')
        controls=tk.Frame(panel,bg='white',padx=20,pady=12);controls.pack(fill='x')
        ttk.Button(controls,text='Close',command=panel.destroy).pack(side='right')
        ttk.Button(controls,text='Export this report',style='Go.TButton',command=lambda:self.export([r])).pack(side='left')

    def export(self,rows=None):
        if rows is None:
            self.refresh()
            rows=self.filtered
        if not rows:
            messagebox.showinfo('Export','No matching sessions to export.')
            return
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='counts.csv')
        if path:write_csv(path,rows)

    def reset(self):
        self.saving=False
        self.tracker=Tracker()
        self.offset=0
        self.corrections=[]
        self.started=now()
        self.saved_run=False
        self.processed=False
        self.verified.set('')
        self.score.set('')
        self.boxes=[]
        self.drawing_ref=False
        self.drag=self.preview=None
        if self.raw is not None:
            x,y,u,v=self.pixel_region(self.region)
            allowed=DIR[:2] if abs(v-y)>=abs(u-x) else DIR[2:4]
            values=(*allowed,DIR[4])
            self.directions.configure(values=values)
            if self.direction.get() not in values:self.direction.set(DIR[4])
        self.directions.configure(state='readonly' if self.mode.get()==MODES[1] else 'disabled')
        self.update_count()

    def update_count(self):
        if not hasattr(self,'tracker'):return
        n=max(0,self.tracker.total+self.offset)
        target=self.target.get().strip()
        truth=self.verified.get()
        raw=self.tracker.total
        if self.processed and truth.isascii() and truth.isdigit():
            self.accuracy.set(f'Auto {raw}   |   '+agreement(raw,int(truth)))
        else:self.accuracy.set('Accuracy · not verified')
        self.counter.set(str(n)+(' / '+target if target.isdigit() else ''))

    def correct(self,n):
        if self.saved_run:return
        prev=self.offset
        self.offset=max(-self.tracker.total,self.offset+n)
        if self.offset!=prev:self.corrections.append(f'{self.offset-prev:+d} at {now()}')
        self.update_count()

    def stop_input(self):
        self.playing=False
        if self.cap is not None:
            cap,self.cap=self.cap,None
            self.pool.submit(cap.release)
        self.generation=getattr(self,'generation',0)+1

    def demo(self,motion=False):
        if not self.switch_ok():return
        self.tabs.select(self.main)
        self.stop_input()
        self.path=None
        self.source='Sample';self.source_label.configure(text='Test input')
        self.refresh();self.obj.set(SAMPLE);self.threshold.set(78)
        self.mode.set(MODES[int(motion)]);self.direction.set(DIR[4])
        self.station.set('Center line' if motion else 'Full frame')
        self.region=(.5,0,.5,1) if motion else (0,0,1,1)
        self.index=0
        self.moving=motion
        self.playing=motion
        self.raw=self.demo_frame() if motion else self.fixture
        self.reset();self.request()
        self.status.set('Processing test image with OpenCV…')

    def demo_frame(self):
        image=np.full_like(self.fixture,229)
        for i in range(3):
            x=-140+12*self.index-i*190
            left=max(0,x);right=min(640,x+140)
            if left<right:image[120:260,left:right]=self.fixture[120:260,70+left-x:70+right-x]
        return image

    def choose(self):
        p=filedialog.askopenfilename(filetypes=[('Images and videos','*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.mov *.mkv *.avi *.webm'),('All files','*.*')])
        if p:self.open_media(p)

    def open_media(self,path):
        if not self.switch_ok():return
        self.tabs.select(self.main)
        self.stop_input()
        self.source='Camera' if isinstance(path,int) else 'Photo' if Path(path).suffix.lower() in ('.jpg','.jpeg','.png','.webp','.bmp') else 'Video'
        self.path=path;self.source_label.configure(text=self.source)
        self.refresh()
        if self.obj.get()==SAMPLE:self.obj.set('person');self.threshold.set(35)
        if self.source=='Photo' and self.mode.get()==MODES[1]:
            self.mode.set(MODES[0]);self.region=(0,0,1,1);self.station.set('Full frame')
        self.reset();self.raw=None;self.view.delete('frame')
        self.playing=self.source!='Photo'
        self.status.set('Opening '+self.source.lower()+'…')
        def load():
            if isinstance(path,str) and Path(path).suffix.lower() in ('.jpg','.jpeg','.png','.webp','.bmp'):
                return None,read_photo(path)
            cap=cv.VideoCapture(path)
            ok,img=cap.read()
            if not ok:
                cap.release()
                raise ValueError('Cannot open input. Check camera permission or try another camera number or file.')
            return cap,scaled(img)
        self.pending_open=(self.generation,load)
        self.request()

    def remember_choice(self,*args):
        if self.obj.get()!=SMART:self.last_choice=self.obj.get()

    def select_object(self):
        if self.obj.get()==SMART:
            self.obj.set(self.last_choice)
            if smart.missing():
                messagebox.showinfo('Smart Mode','Run SmartSetup.cmd on this PC first. Missing: '+', '.join(smart.missing()),parent=self.root)
                return
            prompt=simpledialog.askstring('Smart Mode · YOLO-World','What should be counted? Example: cardboard box',parent=self.root)
            if not prompt:return
            try:
                words=smart.prompts(prompt)
                if len(words)!=1:raise ValueError('Enter one product here. For multiple prompts use Phone.cmd.')
            except ValueError as exc:
                messagebox.showerror('Smart Mode',str(exc),parent=self.root)
                return
            if not self.switch_ok():return
            self.smart_name='Smart: '+words[0]
            self.refresh()
            self.obj.set(self.smart_name)
        self.threshold.set(78 if self.obj.get()==SAMPLE else self.profiles.get(self.obj.get(),{}).get('conf',35))
        self.recount()

    @staticmethod
    def station_region(s):
        f=s['line']/100
        return tuple(s.get('region') or ((0,0,1,f) if not s['mode'] else (f,0,f,1) if s['direction']<2 else (0,f,1,f)))

    def select_station(self):
        name=self.station.get()
        if name in self.saved:
            s=self.saved[name]
            self.mode.set(MODES[2 if s.get('entries') else s['mode']])
            self.direction.set(DIR[s['direction']])
            self.region=self.station_region(s)
            self.recount()
        else:
            self.mode.set(MODES[int(name=='Center line')])
            self.mode_change()

    def mode_change(self):
        line=self.mode.get()==MODES[1]
        self.region=(.5,0,.5,1) if line else (0,0,1,1)
        self.station.set('Center line' if line else 'Full frame' if self.mode.get()==MODES[0] else 'Custom zone')
        self.direction.set(DIR[4])
        self.recount()

    def save_station(self):
        name=simpledialog.askstring('Save station','Station name',parent=self.root)
        if not name or not name.strip():return
        name=name.strip()
        if name in ('Full frame','Center line','Custom zone'):raise ValueError('Use a different name.')
        if name in self.saved and not messagebox.askyesno('Update station','Replace this saved zone?'):return
        db.put('stations',dict(id=self.saved.get(name,{}).get('id',uuid4().hex),name=name,line=50,
            mode=int(self.mode.get()==MODES[1]),direction=DIR.index(self.direction.get()),entries=self.mode.get()==MODES[2],region=list(self.region)))
        self.refresh();self.station.set(name)

    def recount(self):
        self.reset()
        self.reprocess=True
        self.request()

    def reference(self):
        if self.raw is None:return
        self.playing=False;self.drawing_ref=True
        self.status.set('Drag a tight box around one object, including its edges. Press Escape to cancel.')
        self.root.bind('<Escape>',lambda _:self.cancel_reference())

    def cancel_reference(self):
        self.drawing_ref=False;self.drag=self.preview=None
        self.render();self.status.set('Reference cancelled.')

    def pos(self,e):
        x,y,w,h=self.bounds
        return tuple(max(0,min(1,a)) for a in ((e.x-x)/w,(e.y-y)/h))

    def begin_draw(self,e):
        if self.raw is None or not hasattr(self,'bounds'):return
        self.drag=self.pos(e)

    def move_draw(self,e):
        if self.drag:
            self.preview=(*self.drag,*self.pos(e));self.render()

    def end_draw(self,e):
        if not self.drag:return
        r=(*self.drag,*self.pos(e))
        self.drag=self.preview=None
        dx,dy=abs(r[2]-r[0]),abs(r[3]-r[1])
        if (max(dx,dy) if self.mode.get()==MODES[1] and not self.drawing_ref else min(dx,dy))<.02:
            self.status.set('Draw a larger selection.');self.render();return
        if self.drawing_ref:
            x,y,u,v=self.pixel_region(r)
            tile=self.raw[min(y,v):max(y,v),min(x,u):max(x,u)]
            data='data:image/jpeg;base64,'+base64.b64encode(cv.imencode('.jpg',tile)[1]).decode()
            decode_refs([data])
            name=simpledialog.askstring('New reference','Object name')
            if not name:return self.cancel_reference()
            name=name.strip()
            if name in names+[SAMPLE]:raise ValueError('Use a unique object name.')
            db.put('profiles',dict(id=uuid4().hex,name=name,conf=78,refs=[data]))
            self.refresh();self.obj.set(name);self.select_object()
        else:
            self.region=r;self.station.set('Custom zone')
            if self.mode.get()==MODES[1]:self.direction.set(DIR[4])
            self.recount()
        self.render()

    def pixel_region(self,zone):
        h,w=self.raw.shape[:2]
        return tuple(round(a*(h if i%2 else w)) for i,a in enumerate(zone))

    def render(self):
        if self.raw is None:return
        frame=self.raw.copy()
        x,y,u,v=self.pixel_region(self.preview or self.region)
        color=(64,210,255)
        if self.mode.get()==MODES[1] and not self.drawing_ref:
            cv.line(frame,(x,y),(u,v),color,4)
            nx,ny=normal((x,y,u,v),DIR.index(self.direction.get()))
            center=((x+u)//2,(y+v)//2)
            for sign in ([1,-1] if self.direction.get()==DIR[4] else [1]):
                cv.arrowedLine(frame,center,(int(center[0]+sign*30*nx),int(center[1]+sign*30*ny)),color,3,tipLength=.4)
        else:
            cv.rectangle(frame,(x,y),(u,v),color,4)
        for a,b,c,d,score in self.boxes:
            cv.rectangle(frame,(a,b),(a+c,b+d),(75,213,64),3)
            cv.putText(frame,f'{score:.0%}',(max(0,a),max(18,b-4)),0,.6,(0,130,0),2)
        w,h=self.view.winfo_width(),self.view.winfo_height()
        k=min(w/frame.shape[1],h/frame.shape[0])
        size=(max(1,int(k*frame.shape[1])),max(1,int(k*frame.shape[0])))
        self.bounds=((w-size[0])//2,(h-size[1])//2,*size)
        self.picture=ImageTk.PhotoImage(Image.fromarray(cv.cvtColor(frame,cv.COLOR_BGR2RGB)).resize(size))
        if getattr(self,'backdrop_size',None)!=(w,h):
            self.view.delete('grid')
            for y in range(10,h,22):
                for x in range(10,w,22):self.view.create_line(x,y,x+2,y,fill='#1c3950',tags='grid')
            self.backdrop_size=(w,h)
        self.view.delete('frame');self.view.create_image(*self.bounds[:2],image=self.picture,anchor='nw',tags='frame')


    def request(self,advance=False):
        if self.job is not None:return
        pending=getattr(self,'pending_open',None)
        if pending and pending[0]==self.generation:
            self.pending_open=None
            self.job=(self.generation,'open',self.pool.submit(pending[1]))
            return
        if self.raw is None:return
        self.reprocess=False
        frame=self.raw
        cap=self.cap
        if advance and self.source=='Sample':
            if self.index>=98:
                self.playing=False;self.status.set('Crossing test complete. Expected 3 with the center line.');return
            self.index+=1
            frame=self.demo_frame()
        name=self.obj.get()
        conf=max(20,min(95,self.threshold.get()))/100
        profile=self.profiles.get(name)
        package_models=self.package_models
        smart_selected=name==self.smart_name
        def process():
            img=frame
            if advance and cap is not None:
                ok,img=cap.read()
                if not ok:return None,[]
                img=scaled(img)
            if smart_selected:boxes=smart.detect(img,name[7:],conf)[0]
            elif name==SAMPLE:boxes=match(img,self.refs,conf)
            elif profile:
                if name not in package_models:package_models[name]=prepare_profile(profile)
                boxes=match_profile(img,package_models[name],conf)
            else:boxes=detect(img,names.index(name),conf)
            return img,boxes
        self.job=(self.generation,'process',self.pool.submit(process))

    def poll(self):
        try:
            if self.job and self.job[2].done() and not self.drag:
                gen,kind,future=self.job;self.job=None
                if gen!=self.generation:
                    if kind=='open' and not future.exception():
                        old=future.result()[0]
                        if old is not None:old.release()
                    self.request()
                elif kind=='open':
                    self.cap,self.raw=future.result();self.render();self.request()
                else:
                    frame,boxes=future.result()
                    if frame is None:
                        self.playing=False
                        self.status.set('Video finished. Save or restart.' if self.source=='Video' else 'Camera stopped. Reopen the camera.')
                    elif getattr(self,'reprocess',False):
                        self.request()
                    else:
                        self.raw=frame
                        self.processed=True
                        ids=self.tracker.count(boxes,self.pixel_region(self.region),MODES.index(self.mode.get()),DIR.index(self.direction.get()))
                        self.boxes=[boxes[i] for i in ids]
                        if self.boxes:
                            label='Match score' if self.obj.get() not in names else 'Confidence'
                            avg=sum(b[4] for b in self.boxes)/len(self.boxes)
                            self.score.set(f'Mean {label.lower()} this frame: {avg:.0%}')
                        else:self.score.set('No matches in zone')
                        self.update_count();self.render()
                        if not self.drawing_ref:
                            if self.source=='Sample' and not self.moving:
                                msg='Test image. Full frame should show 3. Draw around one or two washers.'
                            elif not boxes:
                                msg='No matches for '+self.obj.get()+'. Check the object and confidence threshold.'
                            else:
                                msg=f'{len(boxes)} detected in frame. Yellow marks the counting zone.'
                            self.status.set(msg)
            if self.saving and not self.job:
                self.saving=False
                self.finish()
            if self.playing and not self.job and not self.drag:self.request(True)
            still=self.source=='Photo' or self.source=='Sample' and not self.moving
            label='New session' if self.saved_run else 'Recount' if still else 'Pause' if self.playing else 'Resume'
            self.toggle.configure(text='  '+label,image=self.motion_icons['reset' if still else 'pause' if self.playing else 'play'])
        except Exception as e:
            self.playing=False
            self.saving=False
            logging.exception('Processing failed')
            self.status.set('Input error: '+str(e))
        finally:
            self.root.after(32,self.poll)

    def play(self):
        if self.saved_run or (self.source in ('Video','Camera') and self.cap is None):return self.restart()
        if self.source=='Photo' or self.source=='Sample' and not self.moving:return self.recount()
        if self.source=='Sample' and self.index>=98:return self.restart()
        self.playing=not self.playing
        self.drawing_ref=False
        if not self.playing:self.status.set('Paused')

    def restart(self):
        if self.source=='Sample':
            self.index=0
            self.raw=self.demo_frame() if self.moving else self.fixture
            self.playing=self.moving
            self.recount()
        else:self.open_media(self.path)

    def finish(self):
        if self.raw is None:return
        if self.saved_run:
            self.status.set('Already saved. Select Restart for a new session.');return
        self.playing=False
        if self.job:
            self.saving=True;self.status.set('Saving after this frame...');return
        if not self.processed:
            self.status.set('No processed frame to save. Check the input and try again.');return
        target=self.target.get().strip()
        if len(self.batch.get())>80:raise ValueError('Use a batch name of up to 80 characters.')
        if target and (not target.isdecimal() or len(target)>6 or int(target)<1):raise ValueError('Target must be a positive whole number.')
        row=[self.started,now(),self.obj.get(),self.station.get(),self.mode.get(),self.source,self.batch.get(),target,
             max(0,self.tracker.total+self.offset),self.offset,' / '.join(f'{v*100:.2f}' for v in self.region),
             self.direction.get() if self.mode.get()==MODES[1] else '',str(self.threshold.get()),' | '.join(self.corrections),uuid4().hex,self.tracker.total,int(self.verified.get()) if self.verified.get() else '']
        db.put('sessions',row)
        self.saved_run=True
        self.stop_input()
        self.query.set('')
        self.refresh();self.tabs.select(self.history)
        self.status.set('Saved. Select Restart for a new session.')

    def request_close(self):
        if self.unsaved() and not messagebox.askyesno('Unsaved session','Close without saving this count?',parent=self.root):
            return
        self.close()

    def unsaved(self):
        return self.source!='Sample' and self.processed and not self.saved_run

    def switch_ok(self):
        if not self.unsaved():return True
        self.playing=False
        return messagebox.askyesno('Unsaved count','Replace the current count without saving? Choose No to keep it and use Finish and save.',parent=self.root)

    def close(self):
        self.stop_input()
        self.pool.shutdown(wait=False)
        self.root.destroy()


if __name__=='__main__':
    window=tk.Tk()
    app=Counter(window)
    owner=globals().get('instance')
    def check_restart():
        if owner.restarting():
            app.playing=False
            if not app.job:
                try:
                    if app.unsaved():app.finish()
                    if app.unsaved():raise ValueError('Check the count before restarting.')
                except Exception as exc:
                    owner.blocked()
                    app.status.set('Restart paused. Save the session first. '+str(exc))
                else:
                    app.close()
                    return
        window.after(200,check_restart)
    if owner:window.after(200,check_restart)
    window.mainloop()
