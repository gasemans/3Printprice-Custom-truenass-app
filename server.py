import json, os, sqlite3, csv, io, hashlib, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB=os.path.join(os.environ.get('DATA_DIR','/data'),'printkosten.db')
os.makedirs(os.path.dirname(DB),exist_ok=True)

REPO_RAW='https://raw.githubusercontent.com/gasemans/3Printprice-Custom-truenass-app/main'
_update_cache={'checked_at':0,'available':False,'error':False}
def check_for_updates():
    now=time.monotonic()
    if now-_update_cache['checked_at']<21600: return dict(_update_cache)
    try:
        local_paths={'server.py':os.path.abspath(__file__),'index.html':'/app/index.html','index.en.html':'/app/index.en.html'}
        changed=False
        for name,path in local_paths.items():
            req=urllib.request.Request(REPO_RAW+'/'+name,headers={'User-Agent':'3Printprice-update-check'})
            with urllib.request.urlopen(req,timeout=5) as response: remote=response.read()
            with open(path,'rb') as current: local=current.read()
            if hashlib.sha256(remote).digest()!=hashlib.sha256(local).digest(): changed=True
        _update_cache.update(checked_at=now,available=changed,error=False)
    except Exception:
        _update_cache.update(checked_at=now,available=False,error=True)
    return dict(_update_cache)
def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with connect() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS filament(id INTEGER PRIMARY KEY, material TEXT NOT NULL, brand TEXT NOT NULL, color TEXT NOT NULL, price REAL NOT NULL, weight REAL NOT NULL, remaining REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS printers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, purchase REAL NOT NULL, lifetime REAL NOT NULL, watts REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, date TEXT NOT NULL, grams REAL NOT NULL, minutes INTEGER NOT NULL, filament_cost REAL NOT NULL, energy_cost REAL NOT NULL, depreciation REAL NOT NULL, labor REAL NOT NULL, total REAL NOT NULL, price REAL NOT NULL, profit REAL NOT NULL, filament_id INTEGER, printer_id INTEGER);''')
    cols={r[1] for r in c.execute('PRAGMA table_info(filament)')}
    if 'rolls' not in cols: c.execute('ALTER TABLE filament ADD COLUMN rolls INTEGER NOT NULL DEFAULT 1')
    cols={r[1] for r in c.execute('PRAGMA table_info(jobs)')}
    if 'customer' not in cols: c.execute("ALTER TABLE jobs ADD COLUMN customer TEXT NOT NULL DEFAULT ''")
    c.execute('CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE)')
    customer_cols={r[1] for r in c.execute('PRAGMA table_info(customers)')}
    for col in ('postcode','address','city'):
        if col not in customer_cols: c.execute("ALTER TABLE customers ADD COLUMN "+col+" TEXT NOT NULL DEFAULT ''")
    c.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    if c.execute('SELECT COUNT(*) FROM filament').fetchone()[0]==0:
        c.execute('INSERT INTO filament(material,brand,color,price,weight,remaining) VALUES(?,?,?,?,?,?)',('PLA','Voorbeeld','Wit',22.5,1000,1000))
    if c.execute('SELECT COUNT(*) FROM printers').fetchone()[0]==0:
        c.execute('INSERT INTO printers(name,purchase,lifetime,watts) VALUES(?,?,?,?)',('Mijn printer',450,4000,120))

def rowdict(r): return dict(r)
class H(BaseHTTPRequestHandler):
 def send_json(self,obj,status=200):
    b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def body(self): return json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))) or b'{}')
 def do_GET(self):
    p=urlparse(self.path).path
    if p=='/':
     b=open('/app/index.html','rb').read()
     if check_for_updates()['available']: b=b.replace(b'<div class="topright">',b'<div class="topright"><a class="update-link" href="https://github.com/gasemans/3Printprice-Custom-truenass-app" target="_blank" rel="noopener">Update beschikbaar!</a>',1)
     self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
    if p in ('/en','/en/'):
     b=open('/app/index.en.html','rb').read()
     if check_for_updates()['available']: b=b.replace(b'<div class="topright">',b'<div class="topright"><a class="update-link" href="https://github.com/gasemans/3Printprice-Custom-truenass-app" target="_blank" rel="noopener">Update available</a>',1)
     self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
    if p=='/api/update-check': self.send_json(check_for_updates()); return
    with connect() as c:
     if p=='/api/data': self.send_json({'filaments':[rowdict(x) for x in c.execute('SELECT * FROM filament ORDER BY id DESC')], 'printers':[rowdict(x) for x in c.execute('SELECT * FROM printers ORDER BY id DESC')], 'jobs':[rowdict(x) for x in c.execute('SELECT * FROM jobs ORDER BY id DESC')], 'customers':[rowdict(x) for x in c.execute('SELECT * FROM customers ORDER BY name COLLATE NOCASE')], 'settings':{x['key']:x['value'] for x in c.execute('SELECT * FROM settings')}}); return
     if p=='/api/export':
      out=io.StringIO(); w=csv.writer(out,delimiter=';'); w.writerow(['date','print','customer','grams','minutes','filament_eur','electricity_eur','depreciation_eur','labor_eur','cost_eur','selling_price_eur','profit_eur'] if urlparse(self.path).query=='lang=en' else ['datum','print','klant','gram','minuten','filament_eur','stroom_eur','afschrijving_eur','arbeid_eur','kostprijs_eur','verkoopprijs_eur','winst_eur']);
      for x in c.execute('SELECT date,name,customer,grams,minutes,filament_cost,energy_cost,depreciation,labor,total,price,profit FROM jobs ORDER BY id DESC'): w.writerow(list(x))
      b=('\ufeff'+out.getvalue()).encode(); self.send_response(200); self.send_header('Content-Type','text/csv; charset=utf-8'); self.send_header('Content-Disposition','attachment; filename="printhistorie.csv"'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
    self.send_error(404)
 def do_POST(self):
    p=urlparse(self.path).path; d=self.body()
    with connect() as c:
     if p=='/api/filaments':
      c.execute('INSERT INTO filament(material,brand,color,price,weight,remaining,rolls) VALUES(?,?,?,?,?,?,?)',(d['material'],d['brand'],d['color'],float(d['price']),float(d['weight']),float(d.get('remaining',d['weight']*int(d.get('rolls',1)))),int(d.get('rolls',1)))); self.send_json({'ok':True}); return
     if p=='/api/printers':
      c.execute('INSERT INTO printers(name,purchase,lifetime,watts) VALUES(?,?,?,?)',(d['name'],float(d['purchase']),float(d['lifetime']),float(d['watts']))); self.send_json({'ok':True}); return
     if p=='/api/customers':
      name=str(d.get('name','')).strip()
      if not name: self.send_json({'error':'Customer name is required'},400); return
      try:
       c.execute('INSERT INTO customers(name,postcode,address,city) VALUES(?,?,?,?)',(name,str(d.get('postcode','')).strip(),str(d.get('address','')).strip(),str(d.get('city','')).strip())); c.commit()
      except sqlite3.IntegrityError: self.send_json({'error':'Customer already exists'},409); return
      self.send_json({'ok':True}); return
     if p.startswith('/api/customers/'):
      try: ident=int(p.rsplit('/',1)[1])
      except ValueError: self.send_json({'error':'Invalid customer'},400); return
      name=str(d.get('name','')).strip()
      if not name: self.send_json({'error':'Customer name is required'},400); return
      old=c.execute('SELECT name FROM customers WHERE id=?',(ident,)).fetchone()
      if not old: self.send_json({'error':'Customer not found'},404); return
      try:
       c.execute('UPDATE customers SET name=?,postcode=?,address=?,city=? WHERE id=?',(name,str(d.get('postcode','')).strip(),str(d.get('address','')).strip(),str(d.get('city','')).strip(),ident))
       c.execute('UPDATE jobs SET customer=? WHERE customer=? COLLATE NOCASE',(name,old['name']))
       c.commit()
      except sqlite3.IntegrityError: self.send_json({'error':'Customer already exists'},409); return
      self.send_json({'ok':True}); return
     if p=='/api/jobs':
      cur=c.execute('INSERT INTO jobs(name,date,grams,minutes,filament_cost,energy_cost,depreciation,labor,total,price,profit,filament_id,printer_id,customer) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(d['name'],d['date'],d['grams'],d['minutes'],d['filament_cost'],d['energy_cost'],d['depreciation'],d['labor'],d['total'],d['price'],d['profit'],d.get('filament_id'),d.get('printer_id'),str(d.get('customer','')).strip()))
      if d.get('filament_id'): c.execute('UPDATE filament SET remaining=MAX(0,remaining-?),rolls=MAX(1,CAST((MAX(0,remaining-?)+weight-1)/weight AS INTEGER)) WHERE id=?',(d['grams'],d['grams'],d['filament_id']))
      self.send_json({'ok':True,'id':cur.lastrowid}); return
     if p.startswith('/api/filaments/'):
      ident=int(p.rsplit('/',1)[1]); c.execute('UPDATE filament SET material=?,brand=?,color=?,price=?,weight=?,remaining=?,rolls=? WHERE id=?',(d['material'],d['brand'],d['color'],float(d['price']),float(d['weight']),float(d['remaining']),int(d.get('rolls',1)),ident)); self.send_json({'ok':True}); return
     if p.startswith('/api/printers/'):
      ident=int(p.rsplit('/',1)[1]); c.execute('UPDATE printers SET name=?,purchase=?,lifetime=?,watts=? WHERE id=?',(d['name'],float(d['purchase']),float(d['lifetime']),float(d['watts']),ident)); self.send_json({'ok':True}); return
     if p=='/api/settings':
      for k,v in d.items(): c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,str(v)))
      self.send_json({'ok':True}); return
    self.send_error(404)
 def do_DELETE(self):
    p=urlparse(self.path).path
    bits=p.strip('/').split('/')
    if len(bits)==3 and bits[0]=='api' and bits[1] in ('filaments','printers','jobs'):
     table={'filaments':'filament','printers':'printers','jobs':'jobs'}[bits[1]]
     with connect() as c: c.execute('DELETE FROM '+table+' WHERE id=?',(int(bits[2]),))
     self.send_json({'ok':True}); return
    self.send_error(404)
 def log_message(self,*a): pass
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8080'))),H).serve_forever()

