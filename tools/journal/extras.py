def extra(num,y,draw):
 if not draw:return
 if num not in [3,8,16,19,23,26,27,34]:return
 y+=15
 titles={3:'Two ways to collect a signal',8:'Time to READY in the two positioning tests',16:'Optical geometry at the sample',19:'A useful diagnostic',23:'Anatomy of a single RDABS transaction',26:'How to read a saved kinetic point',27:'What a passing test establishes',34:'Where the archived data came from'}
 ln(L,y,W-L,y,teal,1);txt(L,y+22,titles[num],'D',13,teal)
 y+=36
 if num==3:
  for j,(name,detail,series,xt,yt,unit) in enumerate([
   ('Spectrum','13:39   /   counts',sorted(wide.items()),[2000,6000,10000],[0,150,300],'Motor step'),
   ('Kinetics','19:07   /   counts',[(p['x'],p['sample_d2']) for p in kin],[0,10,20,30],[30,50,70],'Elapsed time (s)')]):
   chart(L+j*(A+18)/2,y,(A-18)/2,140,[(series,teal,.75)],xt,yt,unit,name,detail)
 elif num==8:
  for j,(t,v) in enumerate([('GOTOWV',.106),('GOTOST',32.698)]):
   m=y+j*21;txt(L,m+9,t,'C',9,ink)
   rect(L+65,m,A-135,10,light);rect(L+65,m,(A-135)*v/32.698,10,orange if j==0 else teal);txt(W-L,m+8,str(v)+' s','C',9,ink,'r')
  txt(L,y+57,'Elapsed time alone cannot verify wavelength.','I',9.8,gray)
 elif num==16:
  for j,(name,desc) in enumerate([('Transmission','Through the specimen'),('Reflection','Returned by the surface'),('Emission','Light from the specimen')]):
   x=L+173*j;rect(x,y,161,151,cream);txt(x+80,y+21,name,'D',11,ink,'c')
   v=y+76
   if j==0:
    rect(x+76,v-25,10,50,ink);dot(x+19,v,5,orange);arr(x+25,v,x+74,v,orange);arr(x+87,v,x+130,v);rect(x+132,v-14,7,28,teal)
   elif j==1:
    rect(x+34,v+20,94,7,ink);dot(x+27,v-25,5,orange);arr(x+31,v-21,x+80,v+19,orange);arr(x+81,v+19,x+128,v-21);rect(x+128,v-34,8,21,teal)
   else:
    dot(x+80,v,12,ink);dot(x+21,v,5,orange);arr(x+28,v,x+66,v,orange)
    for angle in [-1.24,-.65,0,.65,1.24]:
     arr(x+80+14*cos(angle),v+14*sin(angle),x+80+40*cos(angle),v+40*sin(angle))
    rect(x+126,v-14,7,28,teal)
   txt(x+80,y+138,desc,'S',9,gray,'c')
  txt(L,y+174,'Orange indicates incident light. Teal indicates the signal path. Schematics are not to scale.','I',9.5,gray)
 elif num==19:
  rect(L,y,A,68,cream);txt(L+15,y+26,'Sample D₂ − sample dark = 45 − 45 = 0 counts','R',14)
  txt(L+15,y+49,'Single archived reply. Compare the two channels before interpreting weak light.','S',10,gray)
 elif num==23:
  txt(L,y+5,'13:39 wide sweep log    /    elapsed seconds from the start of the capture script','I',10,gray)
  x=L+88;u=W-L-90;y+=37
  for m,t in [(x,'Host'),(u,'Controller')]:
   txt(m,y,t,'D',11,ink,'c');ln(m,y+8,m,y+157,gray,.7)
  for j,(time,t) in enumerate([('2.002','<RDABS>'),('2.061','BUSY'),('2.580','3,0,0,0,48,0,48'),('2.585','READY')]):
   v=y+34+j*34;c=orange if j==0 else teal
   txt(L,v+2,time+' s','M',9,gray)
   arr(x if j==0 else u,v,u if j==0 else x,v,c)
   txt((x+u)/2,v-6,t,'C',10,c,'c')
  txt(L,y+183,'The numeric detector payload and the final status occupy separate lines.','R',10.5)
 elif num==26:
  txt(L,y+3,'Experiment 19:07    /    run_01e1ca61    /    first point','M',10,gray)
  for j,(n,val,note) in enumerate([('x','0.5913','Seconds after acquisition start'),('y','53.0','Plotted value in detector counts'),('sample_d2','53','Selected detector channel'),('sample_dark','54','Dark field from the same reply'),('integrations','17','Reported by the controller')]):
   v=y+18+j*28;rect(L,v,A,28,light if j%2==0 else white)
   txt(L+9,v+18,n,'C',10,teal);txt(L+143,v+18,val,'M',10);txt(L+228,v+18,note,'S',10)
  txt(L,y+185,'Keep the channel names with the trace. The plotted value alone loses the dark measurement.','I',9.6,gray)
 elif num==27:
  chain(y,[('Software','simulated replies'),('Controller','recorded replies'),('Optics','independent check')])
  txt(L,y+65,'Each stage needs its own evidence. A software test cannot establish optical accuracy.','I',10,gray)
 elif num==34:
  for j,(title,desc) in enumerate([('Capture files','Raw serial frames, native motor steps and counts'),('Reference file','2,032 retained values from the D₂ on BaSO₄ measurement'),('Derived results','Peak centroids, fitted wavelengths and check residual'),('Journal figures','Vector plots from archived measurements and calculations')]):
   v=y+j*53
   if j:arr(L+12,v-22,L+12,v+1)
   dot(L+12,v+14,11,teal if j<2 else ink);txt(L+12,v+17,j+1,'C',9,white,'c')
   txt(L+38,v+10,title,'D',11);txt(L+38,v+25,desc,'S',10,gray)
  txt(L,y+225,'The original hand.md is attached to this PDF. Local data links require the project files.','I',10,gray)
