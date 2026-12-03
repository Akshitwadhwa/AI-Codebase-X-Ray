from pathlib import Path
import json, re, zipfile, io
import xml.etree.ElementTree as E
from PIL import Image, ImageChops, ImageStat, ImageDraw
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

out=Path(__file__).resolve().parent
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main','c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
notes=json.loads((out/'slide_notes.json').read_text(encoding='utf8'))
pptx=out/'AI_Codebase_XRay_Final_Presentation.pptx'
checks={'slides':15,'notes':[],'charts':[],'render_differences':[]}
with zipfile.ZipFile(pptx) as z:
    slides=[n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+.xml',n)]
    assert len(slides)==15
    for i in range(1,16):
        n=E.fromstring(z.read(f'ppt/notesSlides/notesSlide{i}.xml'))
        body=n.find('.//p:sp[p:nvSpPr/p:nvPr/p:ph[@type="body"]]',ns) if False else None
        for sp in n.findall('.//p:sp',ns):
            ph=sp.find('p:nvSpPr/p:nvPr/p:ph',ns)
            if ph is not None and ph.get('type')=='body': body=sp.find('p:txBody',ns); break
        assert body is not None
        pars=body.findall('a:p',ns)
        txt='\n'.join(''.join(p.itertext()) for p in pars)
        actual='\n'.join(''.join(p.findall('.//a:t',ns)[k].text or '' for k in range(len(p.findall('.//a:t',ns)) )) for p in pars)
        for key in ['Notes','Sources','Explanation:','Technical concepts:','Actual implementation:','Limitations:']:
            assert key in actual,(i,key)
        for j,(q,a) in enumerate(notes[i-1]['viva'],1):
            assert q in actual and a in actual,(i,j)
        assert 2<=len(notes[i-1]['viva'])<=3
        for h in ['Notes','Sources']:
            hp=next(p for p in pars if ''.join(t.text or '' for t in p.findall('.//a:t',ns))==h)
            assert hp.find('.//a:rPr[@b="1"]',ns) is not None,(i,h)
        assert sum(not p.findall('.//a:t',ns) for p in pars)>=2
        assert any(p.find('a:pPr/a:buChar',ns) is not None for p in pars)
        checks['notes'].append({'slide':i,'viva_questions':len(notes[i-1]['viva']),'content_and_format':'passed'})
    charts=[n for n in z.namelist() if re.fullmatch(r'ppt/slides/charts/chart\d+.xml',n)]
    assert len(charts)==1
    ch=E.fromstring(z.read(charts[0]))
    vals=[[float(v.text) for v in ser.findall('c:val/c:numRef/c:numCache/c:pt/c:v',ns)] for ser in ch.findall('.//c:ser',ns)]
    assert vals==[[.1,.2],[.8,.9],[.7,.9]],vals
    checks['charts']=vals
    assert len([n for n in z.namelist() if n.startswith('ppt/embeddings/') and n.endswith('.xlsx')])==1
    assert sum(len(E.fromstring(z.read(s)).findall('.//a:tbl',ns)) for s in slides)==3

pdf=out/'AI_Codebase_XRay_Final_Presentation.pdf'
c=canvas.Canvas(str(pdf),pagesize=(960,540))
c.setTitle('AI-Codebase X-Ray — Final Project Presentation')
c.setAuthor('BML Munjal University — Department of Computer Science and Engineering')
thumbs=[]
for i in range(1,16):
    p=out/f'build/final-renders/slide-{i}.png'
    im=Image.open(p).convert('RGB')
    assert im.size==(1920,1080),im.size
    draft=Image.open(out/f'build/renders/slide-{i}.png').convert('RGB')
    diff=ImageStat.Stat(ImageChops.difference(im,draft)).mean
    checks['render_differences'].append({'slide':i,'mean_rgb_difference':diff})
    c.drawImage(ImageReader(im),0,0,width=960,height=540)
    c.showPage()
    t=im.resize((480,270));thumbs.append(t)
c.save()
assert len(PdfReader(pdf).pages)==15
checks['pdf_pages']=15
montage=Image.new('RGB',(480*3,300*5),'#071510')
d=ImageDraw.Draw(montage)
for i,t in enumerate(thumbs):
    x=(i%3)*480;y=(i//3)*300;montage.paste(t,(x,y));d.text((x+8,y+276),f'Slide {i+1}',fill='white')
montage.save(out/'build/final-montage.png')
(out/'build/content-validation.json').write_text(json.dumps(checks,indent=2),encoding='utf8')
print(json.dumps({'pptx_slides':15,'speaker_notes_checked':15,'native_tables':3,'native_chart':1,'chart_values_verified':vals,'pdf_pages':15,'maximum_mean_render_difference':max(max(d['mean_rgb_difference']) for d in checks['render_differences'])},indent=2))
