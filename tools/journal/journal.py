from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from pathlib import Path
from xml.sax.saxutils import escape
import re,csv,json,math,os,textwrap
from math import sin,cos,pi
for f,n in zip('R B I S D M C'.split(),'georgia georgiab georgiai segoeui seguisb consola consolab'.split()):
 pm.registerFont(TTFont(f,'C:/Windows/Fonts/'+n+'.ttf'))
pm.registerFontFamily('R',normal='R',bold='B',italic='I',boldItalic='B')
pm.registerFontFamily('S',normal='S',bold='D',italic='S',boldItalic='D')
pm.registerFontFamily('M',normal='M',bold='C',italic='M',boldItalic='C')
W,H=A4; L=44; A=W-2*L
ink='#172626';teal='#006B68';gray='#49615F';rule='#C6D3CD';light='#ECF3EF';cream='#FAF8F0';orange='#C04621';hot='#FF6937';white='#FFFFFF'
def rgb(t):return HexColor(t)
def rect(x,y,w,h,c):cv.setFillColor(rgb(c));cv.rect(x,H-y-h,w,h,stroke=0,fill=1)
def ln(x,y,u,v,c=rule,w=.65):
 cv.setStrokeColor(rgb(c));cv.setLineWidth(w);cv.line(x,H-y,u,H-v)
def dot(x,y,r,c):
 cv.setFillColor(rgb(c));cv.circle(x,H-y,r,stroke=0,fill=1)
def txt(x,y,s,f='S',z=10,c=ink,align='l'):
 cv.setFillColor(rgb(c));cv.setFont(f,z)
 {'c':cv.drawCentredString,'r':cv.drawRightString,'l':cv.drawString}[align](x,H-y,str(s))
def path(points,c=teal,w=.8,base=None):
 p=cv.beginPath()
 for j,(x,y) in enumerate(points):(p.lineTo if j else p.moveTo)(x,H-y)
 if base is not None:
  p.lineTo(points[-1][0],H-base);p.lineTo(points[0][0],H-base);p.close();cv.setFillColor(rgb(c));cv.drawPath(p,fill=1,stroke=0)
 else:cv.setStrokeColor(rgb(c));cv.setLineWidth(w);cv.drawPath(p)
def arr(x,y,u,v,c=teal):
 ln(x,y,u,v,c,1.15);a=math.atan2(v-y,u-x)
 for b in (a+.48,a-.48):ln(u,v,u-6*cos(b),v-6*sin(b),c,1.15)
def label(x,y,t):txt(x,y,t,'C',8.7,orange)
def box(x,y,w,a,b='',dark=False):
 rect(x,y,w,39,ink if dark else light)
 txt(x+w/2,y+(16 if b else 23),a,'D',10,white if dark else ink,'c')
 if b:txt(x+w/2,y+30,b,'M',8.6,white if dark else teal,'c')
def chain(y,names):
 w=(A-19*(len(names)-1))/len(names)
 for j,(a,b) in enumerate(names):
  x=L+j*(w+19);box(x,y,w,a,b,j==0)
  if j:arr(x-17,y+19,x-2,y+19)
md=['']+Path('hand.md').read_text(encoding='utf8').splitlines()
assert md[665].startswith('**Handover')
out=Path('output/pdf');out.mkdir(exist_ok=True,parents=True)
cv=Canvas(str(out/'hand.pdf'),pagesize=A4,pageCompression=1)
cv.setTitle('Smart Lab Spectrometer | Instrument journal and engineering handover')
cv.setAuthor('Mohd Vasim and Raj Jha');cv.setSubject('MOTRAS optical spectroscopy | 27 December 2026')
d=Path('d2_checks')
def data(folder):
 with (d/folder/'spectrum.csv').open() as f:return {int(r['motor_position']):int(r['raw_energy']) for r in csv.DictReader(f)}
wide=data('20261227_133933');high=data('20261227_140052_eht600')
ref=[(float(r['reference_nm']),float(r['signal'])) for r in csv.DictReader((d/'reference_comparison/reference_240_800.csv').open())]
fit=json.loads((d/'reference_comparison/summary.json').read_text());a,b=fit['fit']
def run(time):
 return json.loads(next(Path('archive/2026-12-27/experiments_data').glob('exp_*_'+time+'_*.json')).read_text(encoding='utf8'))['runs'][0]['points']
kin=run('190717');early=run('130633')
pages=[
(1,'Cover'),(6,'Contents and evidence'),
(22,'Start here'),(40,'Windows installation and transfer'),
(64,'Lab journal'),(89,'D₂ illumination and detector gain'),(103,'Choosing the reference scale'),
(117,'The lock investigation'),(134,'A recorded lock at 500 nm'),(154,'The zero-first sequence'),
(177,'Wavelength calibration'),(195,'From nanometers to steps'),(221,'Fitting two known lamp lines'),
(234,'Resolving power and line width'),(261,'Measuring spectral resolution'),
(267,'Measurement recipes'),(282,'Recording spectra and kinetics'),(301,'Background and reference corrections'),(321,'Inside a detector reading'),
(331,'External controller'),(351,'Controller interfaces'),
(370,'Synchronization'),
(384,'Software map'),(401,'Source files and responsibilities'),(421,'Local service and serial protocol'),(451,'Keeping a traceable record'),
(459,'Verification'),(475,'Reproduction and release'),
(509,'Fault finding'),(525,'Diagnosing a run'),
(542,'Next lab session'),(559,'Laboratory record sheet'),
(578,'Record index'),(613,'Archive and data sources'),(626,'Reproducing the line widths')]
chap=[(j,i,t) for j,(i,t) in enumerate(pages,1) if re.match(r'^## \d+\.',md[i])]
assert len(chap)==13
def header(num):
 ix,title=pages[num-1];k=sum(j<=num for j,i,t in chap)
 cv.bookmarkPage('p'+str(num))
 if num<=2 or md[ix].startswith('## '):cv.addOutlineEntry(title,'p'+str(num),0)
 else:cv.addOutlineEntry(title,'p'+str(num),1)
 if num==1:return
 rect(L,28,8,8,hot);txt(L+15,35,'SMART LAB   /   OPTICAL SPECTROSCOPY','C',8.8)
 txt(W-L,35,'INSTRUMENT JOURNAL     •     27 DEC 2026','M',8.5,gray,'r')
 ln(L,45,W-L,45,ink)
 ln(L,H-43,W-L,H-43)
 txt(L,H-27,'MOHD VASIM    /    RAJ JHA','C',8.2,gray)
 txt(W/2,H-27,'CONTENTS','C',8,teal,'c')
 cv.linkRect('Contents','p2',(W/2-36,19,W/2+36,38),thickness=0)
 txt(W-L,H-27,f'{num:02}   /   {len(pages)}','C',9,ink,'r')
 label(L,68,('READER GUIDE' if not k else f'CHAPTER {k:02}    /    '+chap[k-1][2].upper()))
 z=min(25,A/pm.stringWidth(title,'B',1))
 txt(L,101,title,'B',z)
def link(x):
 t,u=x.groups()
 dest=u if u.startswith('http') else (Path.cwd()/u.split('#')[0]).resolve().as_uri()+('#'+u.split('#')[1] if '#' in u else '')
 return f'<link href="{dest}" color="{teal}"><b>{t}</b></link>'
def rich(t):
 t=escape(t).replace('–','-')
 t=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,t)
 t=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',t)
 t=re.sub(r'\x60([^\x60]+)\x60',r'<font name="M">\1</font>',t)
 t=re.sub(r'([→←↑↓↕↔ₐᵦ])',r'<font name="M">\1</font>',t)
 return t
def par(t,w,f,z,col=ink,lead=1.39):
 p=Paragraph(rich(t),ParagraphStyle('text',fontName=f,fontSize=z,leading=z*lead,textColor=rgb(col),splitLongWords=1,spaceAfter=0,allowWidows=1))
 p.wrap(w,2000);return p
cols={12:[20,80],53:[32,68],78:[15,43,42],93:[23,19,12,46],123:[34,66],185:[22,19,17,19,23],238:[22,38,40],254:[24,9,8,9,15,16,19],271:[22,32,46],305:[24,29,47],325:[14,15,15,15,13,14,14],339:[21,37,42],353:[26,74],401:[38,62],425:[32,68],443:[25,75],463:[32,68],500:[22,78],515:[25,21,14,16,24],527:[25,32,43],586:[15,35,7,11,10,9,13],615:[34,66]}
def table(i,y,z,draw):
 w=[A*v/100 for v in cols[i]];j=i
 while md[j].startswith('|'):
  if j==i+1:j+=1;continue
  cells=md[j].strip('|').split('|');assert len(w)==len(cells)
  size=z*(.78 if i==586 else .85 if len(w)>4 else .89)
  ps=[par(c.strip(),u-11,'D' if j==i else 'S',size,white if j==i else ink,1.26) for c,u in zip(cells,w)]
  h=max(p.height for p in ps)+z*(.68 if i==586 else 1.02)
  if draw:
   rect(L,y,A,h,ink if j==i else light if (j-i)%2==0 else white)
   x=L
   for p,u in zip(ps,w):p.drawOn(cv,x+5.5,H-y-(p.height+h)/2);x+=u
   ln(L,y+h,W-L,y+h,rule,.42)
  y+=h;j+=1
 return j,y+z*1.12
def chart(x,y,w,h,series,xt,yt,units,title,notes='',band=None,marks=[],guides=[]):
 txt(x,y+10,title,'D',10.8)
 txt(x+w,y+10,notes,'M',8,gray,'r')
 l=x+31;r=x+w-9;t=y+21;bt=y+h-28
 X=lambda v:l+(r-l)*(v-xt[0])/(xt[-1]-xt[0])
 Y=lambda v:bt-(bt-t)*(v-yt[0])/(yt[-1]-yt[0])
 if band:rect(X(band[0]),t,X(band[1])-X(band[0]),bt-t,light)
 for n in yt:
  ln(l,Y(n),r,Y(n),rule,.5);txt(l-5,Y(n)+3,n,'M',7.8,gray,'r')
 for n in xt:
  ln(X(n),bt,X(n),bt+3,gray);txt(X(n),bt+12,n,'M',7.8,gray,'c')
 ln(l,bt,r,bt,gray)
 txt((l+r)/2,bt+25,units,'D',8.5,gray,'c')
 for s,col,sw in series:
  path([(X(i),Y(v)) for i,v in s if xt[0]<=i<=xt[-1]],col,sw)
 for m,n in guides:ln(X(m),Y(n),X(m),bt,orange,.55)
 for m,n,z in marks:
  dot(X(m),Y(n),3,orange)
  if z:txt(X(m),Y(n)-7,z,'C',8,orange,'c')
def eq(x,y,prefix,top,bottom,num):
 txt(x,y,prefix,'I',15)
 xx=x+pm.stringWidth(prefix,'I',15)+5
 w=max(pm.stringWidth(k,'R',13) for k in [top,bottom])+14
 txt(xx+w/2,y-10,top,'R',13,ink,'c');ln(xx,y-4,xx+w,y-4,ink,.9)
 txt(xx+w/2,y+12,bottom,'R',13,ink,'c')
 if num:txt(W-L-12,y,num,'M',9,gray,'r')
def cover():
 rect(0,0,W,H,cream)
 rect(L,46,11,11,hot);txt(L+19,56,'SMART LAB     /     INSTRUMENT JOURNAL','C',10)
 txt(W-L,56,'27 DEC 2026','M',10,ink,'r');ln(L,72,W-L,72,ink,1)
 txt(L,132,'OPTICAL SPECTROSCOPY     /     MOTRAS','C',10,orange)
 txt(L-2,205,'Smart Lab','B',60)
 txt(L-2,273,'Spectrometer','B',57)
 txt(L,311,md[2][3:],'I',17,gray)
 rect(0,354,W,289,ink)
 txt(L,383,'D₂     /     WIDE SWEEP                                          8,000 POINTS','C',9,white)
 txt(W-L,383,'COM12','M',9,white,'r')
 for n in range(5):ln(L,414+n*42,W-L,414+n*42,'#385351',.5)
 for n in range(9):
  x=L+n*A/8;ln(x,410,x,587,'#385351',.5);txt(x,602,2000+n*1000,'M',8,'#C2D6CE','c')
 ps=[(L+(i-2000)*A/8000,582-(wide[i]-27)*.66) for i in sorted(wide)]
 path(ps,'#21514F',base=582);path(ps,'#9DDECD',.68)
 for i in [3056,5192,6858]:
  x,y=ps[i-2000];dot(x,y,3.3,hot);ln(x,y-6,x,y-22,hot)
  txt(x+5,y-16,str(i),'C',9,white)
 txt(L,628,'RAW DETECTOR COUNTS     /     MOTOR STEP','M',8,'#C2D6CE')
 txt(L,709,'Mohd Vasim   ·   Raj Jha','B',21)
 txt(L,738,'Measurement methods, calibration evidence and software handover','S',12,gray)
 ln(L,774,W-L,774,ink)
 txt(L,795,'WINDOWS x64     /     STUDIO','C',9,ink)
 txt(W-L,795,'13 CHAPTERS     •     57 RUNS','C',9,orange,'r')
def toc(y):
 for j,(page,i,title) in enumerate(chap):
  h=22
  txt(L+1,y+14,'%02d'%(j+1),'C',9,orange)
  txt(L+28,y+14,title,'D',10.7)
  txt(W-L-2,y+14,'%02d'%page,'C',10,teal,'r')
  ln(L,y+h-2,W-L,y+h-2)
  cv.linkRect(title,'p'+str(page),(L,H-y-h,W-L,H-y),thickness=0)
  y+=h
 return y+9
def fig(k,y,h):
 global fno
 fno+=1
 def caption(t):
  ln(L,y-12,W-L,y-12,teal,.9);label(L,y,'FIG. %02d'%fno)
  txt(L+50,y,t,'D',9.7)
 caption(caps[k]);y+=14;h-=16
 if k=='optics':
  rect(L,y,A,h,cream)
  x=L+37;v=y+41
  for j in range(12):ln(x+13*cos(j*pi/6),v+13*sin(j*pi/6),x+19*cos(j*pi/6),v+19*sin(j*pi/6),orange,1.1)
  dot(x,v,10,hot)
  rect(L+119,v-20,25,40,teal);rect(L+122,v-17,19,15,cream)
  rect(L+201,v-26,165,52,ink)
  for n in range(8):ln(L+265+n*4,v-16,L+255+n*4,v+16,white,.8)
  for i,col in enumerate([hot,'#FFB247','#91DEC6']):
   ln(L+282,v,L+349,v+(i-1)*14,col,1.4)
  arr(L+61,v,L+251,v,hot);arr(L+365,v,L+425,v,orange)
  rect(L+430,v-18,40,36,teal);dot(L+450,v,10,cream);dot(L+450,v,6,orange)
  for p,t in [(37,'Light source'),(131,'Sample / standard'),(282,'Detection monochromator'),(450,'Detector')]:txt(L+p,v+41,t,'D',9,ink,'c')
  bot=y+h-53
  box(L+206,bot,149,'MOTRAS controller','motor + detector',True)
  box(L+8,bot,145,'Local Python service','Studio')
  arr(L+281,bot,L+281,v+46);arr(L+450,v+46,L+450,bot+18);arr(L+450,bot+18,L+356,bot+18)
  arr(L+154,bot+22,L+205,bot+22);arr(L+205,bot+22,L+154,bot+22);txt(L+179,bot+13,'USB','C',8,teal,'c')
  if h>213:
   box(L+8,bot-57,145,'Optional Uno / Nano','external equipment')
   arr(L+79,bot,L+79,bot-17);arr(L+79,bot-17,L+79,bot)
 elif k=='gain':
  for j,(ds,yt,title,col) in enumerate([(wide,[0,100,200,300],'A    Wide scan  /  counts',teal),(high,[0,2047,4094],'B    EHT 600  /  counts',orange)]):
   chart(L,y+j*h/2,A,h/2-4,[(sorted(ds.items()),col,.54)],list(range(2000,10001,1000)),yt,'Motor step',title,'PEAK 272' if j==0 else '2,788 CLIPPED')
 elif k=='ref':
  chart(L,y,A,h,[(ref,teal,.85)],[240,320,400,480,560,640,720,800],[0,500,1000,1500],'Reference wavelength (nm)','D₂ on BaSO₄   /   file signal','2,032 POINTS',band=(482.180,652.952),marks=[(m,n,str(round(m,1))) for m,n in ref if m in (482.18,576.684,652.952)])
 elif k in ('kin','early'):
  ds=kin if k=='kin' else early
  series=[([(p['x'],p[key]) for p in ds],color,w) for key,color,w in [('sample_dark',orange,1.8),('sample_d2',teal,1.1)]]
  chart(L,y,A,h-15,series,[0,5,10,15,20,25,30] if k=='kin' else [0,5,10,15,20,25,30,35],[30,40,50,60,70] if k=='kin' else [33,34,35,36,37],'Elapsed time (s)','Sample channels  /  counts','19:07   •   29 POINTS' if k=='kin' else '13:06   •   30 POINTS')
  for j,(q,col) in enumerate([('Sample D₂',teal),('Sample dark',orange)]):
   x=L+34+j*119;ln(x,y+h-3,x+18,y+h-3,col,2);txt(x+23,y+h,q,'D',8.5,col)
 elif k=='lock':
  chain(y,[('Target in nm','selected fit'),('Check travel','round to step'),('Recent lock?','same port + step')])
  x=L+78;z=L+A-78;r=y+h-42;m=(r+y+40)/2-18
  ln(z,y+39,z,m-12);arr(z,m-12,z,m)
  txt(z+8,m-5,'YES','C',8,teal)
  ln(z,y+49,x,y+49);arr(x,y+49,x,m,orange);txt(x+7,m-4,'NO','C',8,orange)
  box(L,m,156,'SEEK0','BUSY / SPECZERO / READY',True)
  box(L+176,m,155,'GOTOST','integer step')
  box(W-L-156,m,156,'Reuse for acquisition','age < 120 s')
  arr(L+157,m+19,L+175,m+19)
  arr(L+254,m+39,L+254,r)
  ln(z,m+39,z,r+18);arr(z,r+18,L+360,r+18)
  box(L+148,r,211,'Preview or timed series','position acknowledged',True)
  arr(x,m+39,x,r+1,orange);txt(x,r+14,'HOME FAILURE','C',8.8,orange,'c');txt(x,r+27,'No target move','S',9,ink,'c')
 elif k=='cal':
  chart(L,y,A,h,[( [[4900,a*4900+b],[7200,a*7200+b]],teal,1.6)],[4900,5300,5700,6100,6500,6900,7200],[440,500,560,620,680,720],'Motor step','Estimated wavelength (nm)','TWO ANCHORS   /   ONE CHECK',band=(5192.519,6858.305),marks=[(u,v,['482.180','576.684 check','652.952'][j]) for j,(u,v) in enumerate(fit['pairs'])])
 elif k=='sensitivity':
  chart(L,y,A,h,[(fit['width_sensitivity'],teal,1.4)],[10,12,16,20,24],[1.35,1.37,1.39,1.41,1.43],'Centroid half-width (steps)','Check residual (nm)','576.684 nm FEATURE',marks=[(m,n,'') for m,n in fit['width_sensitivity']])
 elif k=='widths':
  for j,(cen,offset,half,u,v,t) in enumerate([(5192,53.5,67.75,5183.688,5200.875,'1.762'),(6858,41,75,6851.273,6865.857,'1.495')]):
   w=(A-20)/2;x=L+j*(w+20)
   pts=[(s,wide[s]) for s in range(cen-40,cen+41)]
   chart(x,y,w,h,[(pts,teal,1.25),([(cen-40,offset),(cen+40,offset)],gray,.65),([(u,half),(v,half)],orange,2.4)],list(range(cen-40,cen+41,20)),[30,50,70,90,110,130],'Motor step','A   /   counts' if not j else 'B   /   counts','FWHM   '+t+' nm',guides=[(u,half),(v,half)],marks=[(u,half,''),(v,half,'')])
 elif k=='scan':
  chain(y,[('Blank / dark','light blocked'),('Reference','matched optics'),('Sample','same settings'),('Analysis','check ratios')])
 elif k=='board':
  box(L,y,140,'Windows host','local service',True);box(L+183,y,141,'Uno / Nano','115200 baud',True);arr(L+140,y+20,L+182,y+20)
  box(W-L-140,y,140,'Permit circuit','independent inhibit');arr(W-L-140,y+20,L+325,y+20,orange)
  m=y+h-42
  ln(L+253,y+39,L+253,(y+38+m)/2)
  ln(L+70,(y+38+m)/2,W-L-70,(y+38+m)/2)
  for i,(n,t) in enumerate([('Sensor inputs','RTD / TC / Hall'),('Isolated interfaces','SMU / SSR / PWM'),('Excitation stage','STEP / DIR / home')]):
   x=L+i*(A-140)/2;arr(x+70,(y+38+m)/2,x+70,m)
   box(x,m,140,n,t)
 elif k=='sync':
  x=L+85;v=y+38;u=v+49
  for t,q in [('Sensor',v),('Detector',u)]:txt(L,q+3,t,'D',10);arr(x,q,W-L-5,q,gray)
  for j in [23,146,234,368]:
   dot(x+j,v,4,teal);txt(x+j,v-10,'S'+str([23,146,234,368].index(j)+1),'C',9,teal,'c')
  dot(x+206,u,5,orange);txt(x+206,u+16,'Detector point','D',9,orange,'c')
  arr(x+205,u-5,x+146,v+5);arr(x+208,u-5,x+234,v+5,orange)
  txt(x+115,v+23,'Previous','D',9,teal,'c');txt(x+265,v+23,'Nearest','D',9,orange,'c')
  txt(W-L,y+h-2,'Illustrative timing   /   time increases to the right','I',8.6,gray,'r')
 elif k=='map':
  chain(y,[('Studio form','method + role'),('Validated request','bounds + settings'),('Exclusive run worker','serial access')])
  m=y+(h-39)/2
  base=y+h-39
  ln(W-L-78,y+39,W-L-78,y+57)
  ln(L+78,y+57,W-L-78,y+57)
  for j,(name,s) in enumerate([('Spectrum','SCNSTR / STEHT / PTHCLG'),('Kinetics','Lock / STEHT / RDABS'),('Sensor frames','optional time match')]):
   x=L+j*(A-156)/2
   arr(x+78,y+57,x+78,m);box(x,m,156,name,s)
   ln(x+78,m+39,x+78,base-19)
  ln(L+78,base-19,W-L-78,base-19);arr(L+78,base-19,L+78,base)
  chain(base,[('Server-sent events','live graph + status'),('Experiment JSON','reload + analysis'),('Export','CSV / JSON')])
 elif k=='interrupt':
  for j,(t,n) in enumerate([('18:30',3514),('18:40',2138),('19:07',5599)]):
   yy=y+12+j*(h-24)/3
   txt(L,yy+10,t,'C',9,gray);rect(L+46,yy,A-108,13,light)
   rect(L+46,yy,(A-108)*n/5853,13,teal);txt(W-L,yy+10,f'{100*n/5853:.1f}%','C',10,orange,'r')
  txt(L+46,y+h-1,'Recorded points as a share of 5,853 requested positions','S',9,gray)
 elif k=='compare':
  chain(y,[('Raw detector data','step / elapsed time'),('Run JSON','original metadata'),('Plot CSV','processed values')])
 elif k=='eq':
  rect(L,y,A,h,cream)
  eq(L+15,y+35,'A₁ =','λ₂ − λ₁','S₂ − S₁','(1)')
  txt(L+216,y+34,'A₀ = λ₁ − A₁ S₁','I',14)
  ln(L+12,y+62,W-L-12,y+62)
  txt(L+15,y+91,'λ(S) = A₀ + A₁ S + δ','I',15)
  txt(W-L-12,y+91,'(2)','M',9,gray,'r')
  eq(L+15,y+135,'S* =','λ target − A₀ − δ','A₁','(3)')
  txt(L+245,y+132,'Round S* to the nearest whole step.','S',10,teal)
 elif k=='ratio':
  rect(L,y,A,h,cream);eq(L+14,y+33,'f =','S − B','R − B','(6)');txt(L+172,y+33,'T = 100 f','I',14);txt(L+297,y+33,'A = −log₁₀ ( f )','I',14)
 elif k=='resolve':
  rect(L,y,A,h,cream);txt(L+14,y+34,'Δλ = |A₁| × |S₂ − S₁|','I',14)
  eq(L+266,y+34,'R =','λ center','Δλ','(4, 5)')
 elif k=='archive':
  for j,(t,v,col) in enumerate([('Completed',13,teal),('Stopped',9,gray),('Failed',35,orange)]):
   x=L+sum([13,9,35][:j])/57*A
   rect(x,y,([13,9,35][j])/57*A-1,14,col)
   txt(x,y+31,t+'  '+str(v),'D',9.2,col)
caps=dict(optics='Optical path and computer control   /   schematic',gain='Two raw sweeps at the same motor coordinates   /   separate vertical scales',ref='The retained reference spectrum   /   shading spans the two anchor wavelengths',kin='The stopped kinetic series   /   the two raw channels track closely',early='The early detector diagnostic   /   D₂ and dark counts overlap',lock='Decision path for a kinetic measurement',cal='Linear calibration   /   the shaded interval lies between the anchors',sensitivity='Sensitivity of the independent check to the centroid window',widths='Observed line shapes   /   orange segments mark the half-height widths',scan='Matched measurements for a ratio plot',board='Separate interfaces for monitoring and control   /   logic only',sync='Matching one detector point to a sensor timeline',map='Data flow from acquisition to export',interrupt='Incomplete sweeps   /   retained fraction of a single pass',compare='From detector response to a plotted value',eq='Two-point fit and inverse transformation',ratio='Transmission fraction, percent transmission and absorbance',resolve='Width between the two half-height crossings and resolving power',archive='Recorded status of all 57 runs')
# Anchor line -> illustration, desired height
figs={28:('optics',255),99:('gain',295),107:('ref',270),152:('kin',189),156:('lock',214),191:('cal',206),199:('eq',176),232:('sensitivity',196),248:('resolve',82),263:('widths',291),284:('scan',61),305:('ratio',83),323:('early',240),366:('board',156),374:('sync',153),388:('map',276),453:('compare',65),521:('interrupt',123),615:('archive',65)}
skip={28:36,156:168,388:397}
fno=0
covered=set()
def render(num,z,draw=False):
 start=pages[num-1][0];end=pages[num][0] if num<len(pages) else len(md)
 y=122;i=start
 def paint(p,x,y,ht=0):
  if draw:p.drawOn(cv,x,H-y-p.height)
  return y+p.height+ht
 while i<end:
  t=md[i]
  if not t or t.startswith('## ') or t=='---':i+=1;continue
  if i==8:
   y=toc(y) if draw else y+295;i+=1;continue
  if i in figs:
   k,h=figs[i];y+=13
   if draw:fig(k,y,h)
   y+=h+12
   if i in skip:i=skip[i]+1;continue
  if t.startswith('|'):
   i,y=table(i,y,z,draw);continue
  if t.startswith('### '):
   if y>130:y+=z*.35
   title=t[4:].replace('–','-')
   p=par(title,A,'D',z*1.25,teal,1.19)
   y=paint(p,L,y,z*.68)
  elif t.startswith(chr(96)*3):
   j=md.index(chr(96)*3,i+1)
   block=md[i+1:j]
   if i==561:
    for row in block:
     if draw:
      txt(L,y+10,row,'D',10.5,gray);ln(L,y+38,W-L,y+38)
     y+=45
   else:
    size=min(z*.865,(A-24)/max(pm.stringWidth(v,'M',1) for v in block))
    ht=size*1.36*len(block)+18
    if draw:
     rect(L,y,A,ht,light);rect(L,y,2,ht,teal)
     for r,v in enumerate(block):txt(L+12,y+9+size+r*size*1.36,v,'M',size,ink)
    y+=ht+z
   i=j
  else:
   m=re.match(r'^(\d+\. |- \[ \] |- )',t)
   if m:
    marker=m[1].strip()
    p=par(t[m.end():],A-23,'R',z,ink,1.35)
    if draw:
     if marker=='- [ ]':
      cv.setStrokeColor(rgb(teal));cv.setLineWidth(1);cv.rect(L+2,H-y-12,9,9,stroke=1,fill=0)
     elif marker=='-':dot(L+7,y+z*.63,2.25,orange)
     else:txt(L+1,y+z,marker,'C',z,orange)
    y=paint(p,L+23,y,z*.68)
   elif t.startswith(('> ','**Decision.','**Handover decision.','**Recovery procedure.','**One server','**Calculated**','**Worked software test.')):
    p=par(t.removeprefix('> '),A-26,'S',z*1.01,ink,1.32)
    if draw:rect(L,y,A,p.height+19,cream);rect(L,y,2.6,p.height+19,hot)
    y=paint(p,L+13,y+9,10+z*.92)
   else:
    p=par(t,A,'R',z,ink,1.395)
    y=paint(p,L,y,z*.91)
  i+=1
 if draw:covered.update(range(start,end))
 extra(num,y,draw)
 return y
exec(Path("tools/journal/extras.py").read_text(encoding="utf8"))
for num,(index,t) in enumerate(pages,1):
 header(num)
 if num==1:cover();covered.update(range(1,6))
 else:
  z=11.65
  while render(num,z)>790 and z>7.2:z-=.11
  bottom=render(num,z,True)
  print(num,round(z,2),round(bottom))
 cv.showPage()
assert not set(range(1,len(md)))-covered
cv.save()
import pymupdf as pdf
doc=pdf.open(out/'hand.pdf')
doc.embfile_add("hand.md",Path("hand.md").read_bytes(),filename="hand.md",desc="Original instrument journal in Markdown")
raw=doc.tobytes(garbage=3,deflate=True)
doc.close()
(out/'hand.pdf').write_bytes(raw)
