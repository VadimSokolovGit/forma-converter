"""Check cropping using the actual frozen executable, including MSI-extracted core."""
import argparse
import json
import os
import subprocess
from pathlib import Path

import pymupdf
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[3]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,default=ROOT/'release/desktop/Forma')
    parser.add_argument('--work',type=Path,default=ROOT/'storage/pdf-crop-1.2.26/frozen')
    args=parser.parse_args()
    work=args.work.resolve();work.mkdir(parents=True,exist_ok=True)
    executable=args.folder.resolve()/'Forma.exe'
    version=(ROOT/'src/backend/infrastructure/VERSION').read_text().strip()
    assert subprocess.check_output([executable,'--version'],text=True).strip().endswith(version)
    source=work/'source.pdf'
    with pymupdf.open() as document:
        page=document.new_page(width=400,height=300)
        page.draw_rect((0,0,400,300),color=None,fill=(.9,.95,1))
        page.insert_text((110,110),'Selectable text',fontsize=14)
        page.set_cropbox(pymupdf.Rect(40,30,360,270));page.set_rotation(90)
        original=document.tobytes()
    source.write_bytes(original)
    request={'items':[{'source':str(source),'output':str(work/'cropped.pdf')}],
             'target':'pdf','options':{'operation':'pdfedit','pdf_pages':[
                 {'index':0,'rotation':90,'crop':dict(x=.25,y=.2,width=.5,height=.6)}]},
             'progress':str(work/'progress.json'),'result':str(work/'result.json')}
    request_file=work/'request.json';request_file.write_text(json.dumps(request),encoding='utf-8')
    subprocess.run([executable,'--conversion-worker',request_file],check=True,timeout=120,
                   env={**os.environ,'FORMA_STORAGE_DIR':str(work/'profile')})
    result=json.loads((work/'result.json').read_text('utf-8'))
    assert not result.get('error') and not result.get('failures'),result
    output=Path(result['outputs'][0])
    assert source.read_bytes()==original
    assert 'Selectable text' in PdfReader(output).pages[0].extract_text()
    with pymupdf.open(output) as document:
        assert abs(document[0].rect.width-192)<.001 and abs(document[0].rect.height-120)<.001
        assert not document[0].get_images()
        document[0].get_pixmap(matrix=pymupdf.Matrix(2,2)).save(work/'cropped.png')
    frontend=executable.parent/'_internal/frontend'
    for name in ('index.html','features/pdf/crop.js','features/pdf/crop-geometry.js','features/pdf/editor.js','shared/styles/components/pdf.css'):
        assert (frontend/name).read_bytes()==(ROOT/'src/frontend'/name).read_bytes(),name
    report={'passed':True,'version':version,'actual_frozen_crop':True,'text_and_vectors_preserved':True,
            'source_unchanged':True,'native_and_editor_rotation':True,'offset_cropbox':True,
            'frontend_matches_source':True,'folder':str(executable.parent)}
    (work/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':
    main()
