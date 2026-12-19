"""Vector controls shared by the Windows and browser interfaces."""
from PIL import Image, ImageDraw, ImageTk

NAVY='#102039'
TEAL='#00786c'
INK='#152943'
MINT='#60efd2'
PAPER='#eef3f9'
MUTED='#506783'
EDGE='#d3dfea'

# Each stroke is a polyline on a 24-unit grid.
paths={
 'scan':[[3,9,3,4,9,4],[15,4,21,4,21,9],[21,15,21,20,15,20],[9,20,3,20,3,15],[7,12,17,12]],
 'box':[[12,2,21,7,21,17,12,22,3,17,3,7,12,2],[3,7,12,12,21,7],[12,12,12,22]],
 'station':[[2,4,22,4,22,17,2,17,2,4],[8,21,16,21],[12,17,12,21],[7,11,10,8,14,13,17,10]],
 'clock':[[3,11,4,7,8,4,13,3,18,5,21,9,21,15,18,19,13,21,8,20,5,17],[2,6,3,11,8,10],[12,7,12,12,16,14]],
 'camera':[[2,7,7,7,9,4,15,4,17,7,22,7,22,20,2,20,2,7],[8,13,9,10,12,9,15,10,16,13,15,16,12,17,9,16,8,13]],
 'phone':[[6,2,18,2,18,22,6,22,6,2],[11,18,13,18]],
 'photo':[[3,4,21,4,21,20,3,20,3,4],[3,17,8,12,12,16,16,11,21,16],[8,8,9,8,9,9,8,9,8,8]],
 'rectangle':[[3,5,21,5,21,19,3,19,3,5],[8,10,16,10,16,14,8,14,8,10]],
 'gate':[[12,3,12,21],[2,12,9,12],[15,12,22,12],[18,8,22,12,18,16]],
 'pencil':[[4,16,17,3,21,7,8,20,3,21,4,16],[14,6,18,10],[4,16,8,20]],
 'reset':[[3,10,6,5,12,3,18,5,21,10,20,16,16,20,10,21,5,18],[3,4,3,10,9,10]],
 'save':[[4,3,17,3,21,7,21,21,4,21,4,3],[8,3,8,9,16,9,16,3],[8,21,8,14,17,14,17,21]],
 'check':[[3,12,9,18,21,5]],
 'play':[[6,3,20,12,6,21,6,3]],
 'pause':[[7,5,7,19],[17,5,17,19]],
 'file':[[12,3,12,15],[7,10,12,15,17,10],[3,16,3,21,21,21,21,16]],
 'plus':[[5,12,19,12],[12,5,12,19]],
 'arrow':[[3,12,21,12],[14,5,21,12,14,19]],
 'sliders':[[3,7,8,7],[12,7,21,7],[8,5,12,5,12,9,8,9,8,5],[3,17,13,17],[17,17,21,17],[13,15,17,15,17,19,13,19,13,15]]
}

def icon(name,color=TEAL,size=18,logo=False):
    im=Image.new('RGBA',(120,120))
    draw=ImageDraw.Draw(im)
    if logo:draw.rounded_rectangle((0,0,119,119),30,fill=MINT)
    for points in paths[name]:
        coords=[int(v*(4 if logo else 5)+(12 if logo else 0)) for v in points]
        draw.line(coords,fill=color,width=10,joint='curve')
        for x,y in (coords[:2],coords[-2:]):
            draw.ellipse((x-5,y-5,x+5,y+5),fill=color)
    return ImageTk.PhotoImage(im.resize((size,size),Image.Resampling.LANCZOS))


def set_theme(style,compact):
    pad=3 if compact else 6
    style.theme_use('clam')
    style.configure('.',font=('Segoe UI',10),background=PAPER,foreground=INK)
    style.configure('TButton',font=('Segoe UI Semibold',10),padding=(8,pad),background='white',
                    foreground='#20445b',bordercolor=EDGE,lightcolor='white',darkcolor='white',focusthickness=0)
    style.map('TButton',**{k:[('pressed','#c2f4e8'),('active','#e2f9f4')] for k in ('background','darkcolor','lightcolor')})
    style.configure('Go.TButton',foreground='white',background=TEAL,bordercolor=TEAL,darkcolor=TEAL,lightcolor=TEAL)
    style.map('Go.TButton',**{k:[('pressed','#034a47'),('active','#006457')] for k in ('background','darkcolor','lightcolor','bordercolor')})
    style.configure('TNotebook',background=PAPER,borderwidth=0,tabmargins=(0,0,0,6))
    style.configure('TNotebook.Tab',padding=(15,pad+1),background=PAPER,foreground=MUTED,font=('Segoe UI Semibold',10))
    style.map('TNotebook.Tab',background=[('selected','white')],foreground=[('selected',TEAL)])
    style.configure('Card.TFrame',background='white')
    style.configure('Card.TLabel',font=('Segoe UI Semibold',9),foreground=MUTED,background='white')
    for widget in ('TCombobox','TEntry','TSpinbox'):
        style.configure(widget,padding=pad,arrowsize=13,arrowcolor=TEAL,bordercolor=EDGE,fieldbackground='#f6f9fc',background='#f6f9fc',lightcolor='#f6f9fc',darkcolor='#f6f9fc')
        style.map(widget,fieldbackground=[('readonly','#f6f9fc')],bordercolor=[('focus',TEAL)])
    style.configure('Treeview',rowheight=38,background='white',fieldbackground='white',bordercolor=EDGE)
    style.configure('Treeview.Heading',font=('Segoe UI Semibold',10),padding=7,background=NAVY,foreground='white')
    style.map('Treeview.Heading',background=[('active','#203d56')])
    style.map('Treeview',background=[('selected','#c9f7ea')],foreground=[('selected',INK)])


def draw_header(c,width,height):
    c.delete('all')
    for i in range(100):
        k=i/100
        fill='#%02x%02x%02x'%(16-int(8*k),32+int(42*k),57+int(26*k))
        c.create_rectangle(i*width/100,0,(i+1)*width/100+1,height,outline='',fill=fill)
    for x in range(width-450,width,18):
        for y in range(6,height,14):
            c.create_oval(x,y,x+1,y+1,outline='#28606d')
    for i in range(4):
        a=width-320+i*12
        c.create_line(a,height,a+42,0,fill='#2a6172',width=2)
    c.create_image(34,height/2,image=c.brand)
    c.create_text(66,height/2-11,anchor='w',text='P I X A L O G I C S',fill=MINT,font=('Segoe UI',8,'bold'))
    c.create_text(65,height/2+9,anchor='w',text='Pix Count',fill='white',font=('Segoe UI',15,'bold'))
    c.create_rectangle(width-231,height/2-15,width-18,height/2+15,fill='#10384b',outline='#326374')
    c.create_oval(width-217,height/2-4,width-209,height/2+4,fill=MINT,outline='')
    c.create_text(width-197,height/2,anchor='w',text='OpenCV   /   YOLOv4-tiny',fill='#e4fbff',font=('Segoe UI Semibold',10))

