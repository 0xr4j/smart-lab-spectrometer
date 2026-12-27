"""Rebuild the offline D2 comparison and the embedded localhost view. No hardware access."""
import json,csv,statistics as stats, math
from pathlib import Path
root=Path(__file__).resolve().parent
gui=root/'motras_experiment_gui'
out=root/'d2_checks'/'reference_comparison'
out.mkdir(exist_ok=True)
reference=json.loads((gui/'d2_reference.json').read_text())
assert all(240<=w<=800 and math.isfinite(y) for w,y in reference)
assert all(p[0]<q[0] for p,q in zip(reference,reference[1:]))
def scan(name):
    with (root/'d2_checks'/name/'spectrum.csv').open() as f:
        rows=[(int(q['motor_position']),int(q['raw_energy']),float(q['elapsed_s'])) for q in csv.DictReader(f)]
    assert len(rows)==8000 and all(s==9999-i for i,(s,_,_) in enumerate(rows))
    assert all(a[2]<b[2] for a,b in zip(rows,rows[1:]))
    return rows
primary=scan('20261227_133933')
comparison=scan('20261227_140052_eht600')
raw={s:y for s,y,t in primary}
# Centres are exploratory matches selected from the saved spectra.
def centroid(c,width=16):
    base=stats.median(raw[s] for s in range(c-45,c+46) if abs(s-c)>=25)
    weights={s:max(0,raw[s]-base) for s in range(c-width,c+width+1)}
    return sum(s*v for s,v in weights.items())/sum(weights.values())
windows=[(5192,475,490),(6127,570,583),(6858,646,660)]
pairs=[(centroid(c),max((p for p in reference if l<=p[0]<=h),key=lambda p:p[1])[0]) for c,l,h in windows]
def line(x1,y1,x2,y2):
    slope=(y2-y1)/(x2-x1)
    return [slope,y1-slope*x1]
s1,w1=pairs[0]
s2,w2=pairs[-1]
fit=line(s1,w1,s2,w2)
d2=line(s1,486.0,s2,656.1)
def nm(model,s):
    return model[0]*s+model[1]
report=dict(source='D2 lamp on BaSO4.txt',reference_points=len(reference),reference_bounds=[reference[0][0],reference[-1][0]],fit=fit,d2=d2,pairs=pairs,check_error=nm(fit,pairs[1][0])-pairs[1][1],reference_max=max(reference,key=lambda p:p[1]),raw_max=max(primary,key=lambda p:p[1]),clipped=sum(v==4094 for s,v,t in comparison),method='Candidate peak centroids above a median side background at 25–45 steps. Centroid half-width 16 steps. First and last candidate pairs define the file fit. The middle pair is excluded from fitting. All assignments provisional.')
report['width_sensitivity']=[]
for half in [10,12,16,20,24]:
    u,v,z=[centroid(c,half) for c,_,_ in windows]
    report['width_sensitivity'].append([half,nm(line(u,w1,z,w2),v)-pairs[1][1]])
print(report)
(out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
with (out/'reference_240_800.csv').open('w',newline='') as f:
    wr=csv.writer(f);wr.writerow(['reference_nm','signal']);wr.writerows(reference)
with (out/'comparison.csv').open('w',newline='') as f:
    wr=csv.writer(f);wr.writerow(['step','nominal_nm','earlier_counts','600V_counts','600V_at_ceiling','file_fit_nm_provisional','D2_fit_nm_provisional','fit_region'])
    for (s,y,_),(_,b,_) in zip(primary,comparison):
        wr.writerow([s,s/10,y,b,int(b==4094),round(nm(fit,s),5),round(nm(d2,s),5),'between anchors' if s1<=s<=s2 else 'extrapolated'])

payload=json.dumps(dict(ref=reference,scans=[primary,comparison],report=report),separators=(',',':'))
page=(gui/'d2_view.html').read_text(encoding='utf8').replace('PAYLOAD',payload)
(out/'D2_comparison.html').write_text(page,encoding='utf8')
import subprocess
subprocess.run(['node','--check'],input=page.split('<script>')[1].split('</script>')[0].encode(),check=True)
path=gui/'ui_experiment.html'
s=path.read_text(encoding='utf8')
link='<a href="?view=d2" target="_blank" rel="noopener" style="color:#72e6de;float:right;font-size:15px">D₂ reference &amp; replay ↗</a>'
if '?view=d2' not in s:
    s=s.replace('<h1>Smart Lab','<h1>'+link+'Smart Lab')
first='    // BEGIN D2 SAVED VIEW'
last='    // END D2 SAVED VIEW'
if first in s:
    s=s[:s.index(first)]+s[s.index(last)+len(last)+1:]
block=first+"""
    if (new URLSearchParams(location.search).get('view') === 'd2') {
      const savedView = """+json.dumps(page).replace('<',chr(92)+'u003c')+""";
      window.addEventListener("load", () => {\n        document.open();\n        document.write(savedView);\n        document.close();\n      }, {once:true});
      return;
    }
"""+last+'\n'
if 'function initializeStudio()' not in s:
    s=s.replace('    loadBuffersFromStorage();\n    syncKindFields();\n    refreshSerialStatus();\n    drawTrace();','''    function initializeStudio() {
      loadBuffersFromStorage();
      syncKindFields();
      refreshSerialStatus();
      drawTrace();
    }
    initializeStudio();''')
assert 'function initializeStudio()' in s
s=s.replace('    function initializeStudio() {\n','    function initializeStudio() {\n'+block)
subprocess.run(['node','--check'],input=s.split('<script>',1)[1].split('</script>')[0].encode(),check=True)
path.write_text(s,encoding='utf8')
