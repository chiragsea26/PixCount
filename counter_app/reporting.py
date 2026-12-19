"""Offline .xlsx export. All user-provided text is stored as literal inline strings."""
import io
from datetime import date, datetime, timedelta
import json
import logging
import threading
import re
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

def workbook(rows):
    if not isinstance(rows,list) or not rows or len(rows)>100000:
        raise ValueError('Select 1 to 99999 reports')
    ns='http://schemas.openxmlformats.org/'
    main=ns+'spreadsheetml/2006/main'
    rel=ns+'officeDocument/2006/relationships'
    pkg=ns+'package/2006/relationships'
    def relationship(name,target):
        return f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/{name}" Target="{target}"/></Relationships>'
    sheet=[f'<worksheet xmlns="{main}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="26" width="23" customWidth="1"/></cols><sheetData>']
    for i,row in enumerate(rows,1):
        if not isinstance(row,list) or not 1<=len(row)<=26:raise ValueError('Invalid report row')
        sheet.append(f'<row r="{i}">')
        for j,value in enumerate(row):
            ref=chr(65+j)+str(i)
            if type(value)==int:
                sheet.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                text=escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',str(value)))
                if len(str(value))>32767:raise ValueError('Long report field. Use CSV for this report.')
                sheet.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        sheet.append('</row>')
    sheet.append(f'</sheetData><autoFilter ref="A1:{chr(64+len(rows[0]))}{len(rows)}"/></worksheet>')
    out=io.BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as book:
        book.writestr('[Content_Types].xml',f'<Types xmlns="{ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        book.writestr('_rels/.rels',relationship('officeDocument','xl/workbook.xml'))
        book.writestr('xl/workbook.xml',f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="Production" sheetId="1" r:id="rId1"/></sheets></workbook>')
        book.writestr('xl/_rels/workbook.xml.rels',relationship('worksheet','worksheets/sheet1.xml'))
        book.writestr('xl/worksheets/sheet1.xml',''.join(sheet))
    return out.getvalue()


daily_lock=threading.Lock()


def daily_summary(db,now=None):
    """Generate reports for closed local calendar days at or after the selected time."""
    now=now or datetime.now()
    with daily_lock:
        plan=db.setting('schedule')
        if not plan.get('enabled'):return
        end=now.date()-timedelta(days=1 if now.strftime('%H:%M')>=plan['time'] else 2)
        since=date.fromisoformat(plan['since'])
        existing={d['day'] for d in db.read('daily')}
        first=max(since,end-timedelta(days=365))
        missing={}
        while first<=end:
            if first.isoformat() not in existing:missing[first.isoformat()]={}
            first+=timedelta(days=1)
        if not missing:return
        shifts={r['id']:r['options'].get('shift') or 'Unassigned' for r in db.run_summaries()}
        for row in db.read('sessions'):
            day=datetime.fromisoformat(row[1]).astimezone().date().isoformat()
            if day not in missing:continue
            key=(shifts.get(row[14],'Unassigned'),row[2],row[3],row[4])
            values=missing[day].setdefault(key,[0,0,0,0])
            values[0]+=1
            values[1]+=row[8]
            if str(row[7]).isdecimal() and int(row[7])>0:
                values[2]+=1
                values[3]+=int(row[8]>=int(row[7]))
        with db.lock,db.db:
            for day,groups in missing.items():
                report=dict(day=day,generated=now.isoformat(),rows=[list(k)+v for k,v in sorted(groups.items())])
                db.db.execute('INSERT OR IGNORE INTO items VALUES(?,?,?)',('daily',day,json.dumps(report)))


def report_worker(db,stop):
    while not stop.is_set():
        try:daily_summary(db)
        except Exception:logging.exception('Daily summary failed')
        stop.wait(30)
