import io
import json

import pymupdf
import pytest
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from domain.settings import Options, PdfPageEdit
from infrastructure.engines.converters.pdf_editor import convert
from tests.fixtures.jobs import result_bytes, submit


def artwork(rotation=0, offset=False):
    with pymupdf.open() as document:
        page = document.new_page(width=400, height=300)
        for box, color in [((0, 0, 200, 150), (1, 0, 0)), ((200, 0, 400, 150), (0, 1, 0)),
                           ((0, 150, 200, 300), (0, 0, 1)), ((200, 150, 400, 300), (1, 1, 0))]:
            page.draw_rect(box, color=None, fill=color)
        page.insert_text((110, 110), 'Selectable text', fontsize=12)
        data = document.tobytes()
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(data)))
    if offset:
        writer.pages[0].cropbox = RectangleObject((40, 30, 360, 270))
    writer.pages[0].rotate(rotation)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize('native_rotation', [0, 90, 180, 270])
@pytest.mark.parametrize('edit_rotation', [0, 90, 180, 270])
@pytest.mark.parametrize('offset', [False, True])
def test_crop_matches_visible_page_without_rasterizing(tmp_path, native_rotation, edit_rotation, offset):
    original = artwork(native_rotation, offset)
    source, output = tmp_path / 'original.pdf', tmp_path / 'crop.pdf'
    source.write_bytes(original)
    crop = dict(x=.25, y=.2, width=.5, height=.6)
    options = Options(operation='pdfedit', pdf_pages=[dict(index=0, rotation=edit_rotation, crop=crop)])
    convert(source, output, 'pdf', options)
    assert source.read_bytes() == original
    assert PdfReader(output).pages[0].extract_text().strip() == 'Selectable text'
    with pymupdf.open(stream=original, filetype='pdf') as before, pymupdf.open(output) as after:
        r = before[0].rect
        expected = pymupdf.Rect(r.width*.25, r.height*.2, r.width*.75, r.height*.8)
        expected_size = (expected.height, expected.width) if edit_rotation % 180 else (expected.width, expected.height)
        assert (after[0].rect.width, after[0].rect.height) == pytest.approx(expected_size)
        assert not after[0].get_images(), 'Text/vector PDF was rasterized'
        # Compare artwork, including native /Rotate and an offset source CropBox.
        a = before[0].get_pixmap(matrix=pymupdf.Matrix(1, 1).prerotate(edit_rotation), clip=expected)
        b = after[0].get_pixmap()
        assert (a.width, a.height) == (b.width, b.height)
        assert a.samples == b.samples


@pytest.mark.parametrize('crop', [
    dict(x=-.1,y=0,width=.5,height=.5), dict(x=0,y=0,width=0,height=1),
    dict(x=.8,y=0,width=.4,height=1), dict(x=0,y=.8,width=1,height=.4),
    dict(x=0,y=0,width=float('nan'),height=1), dict(x=0,y=float('inf'),width=1,height=1),
])
def test_invalid_crop_rejected(crop):
    with pytest.raises(ValidationError):
        PdfPageEdit(index=0,crop=crop)


def test_crop_job_roundtrip_and_split(client):
    job = submit(client, [('original.pdf',artwork())], 'pdf', json.dumps({
        'operation':'pdfedit','pdf_split':True,
        'pdf_pages':[{'index':0,'crop':{'x':.25,'y':.25,'width':.5,'height':.5}}],
    }))
    assert job['status']=='done',job
    with pymupdf.open(stream=result_bytes(client,job),filetype='pdf') as document:
        assert (document[0].rect.width,document[0].rect.height)==(200,150)
        assert 'Selectable text' in document[0].get_text()


def test_old_page_settings_still_load():
    assert PdfPageEdit(index=0).crop is None
    values=Options(operation='pdfedit',pdf_pages=[{'index':0,'crop':dict(x=0,y=0,width=.5,height=1)}])
    assert values.grouped().to_legacy().model_dump()==values.model_dump()


def test_desktop_native_crop_preserves_source(client, tmp_path):
    from desktop.inputs import InputService
    from tests.fixtures.jobs import wait_job

    original=artwork(90, True)
    source=tmp_path/'Исходник.pdf'
    source.write_bytes(original)
    service=InputService(client.app.state.store)
    registered=service.register([str(source)])
    assert not registered['errors']
    identifier=registered['files'][0]['nativeId']
    job=service.convert([identifier],'pdf',{'operation':'pdfedit','pdf_pages':[
        {'index':0,'rotation':90,'crop':dict(x=.25,y=.2,width=.5,height=.6)}]})
    done=wait_job(client,job['id'])
    assert done['status']=='done',done
    with pymupdf.open(stream=result_bytes(client,done),filetype='pdf') as document:
        assert (document[0].rect.width,document[0].rect.height)==pytest.approx((192,120))
    assert source.read_bytes()==original


def test_crop_can_add_searchable_text_without_changing_artwork(client):
    from PIL import Image, ImageDraw, ImageFont

    image=Image.new('RGB',(1200,500),'white')
    ImageDraw.Draw(image).text((100,180),'Crop document 12345',
                             font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',50),fill='black')
    data=io.BytesIO();image.save(data,'PDF',resolution=150);original=data.getvalue()
    job=submit(client,[('scan.pdf',original)],'pdf',json.dumps({
        'operation':'pdfedit','pdf_searchable':True,'pdf_pages':[
            {'index':0,'crop':dict(x=.05,y=.2,width=.9,height=.6)}]}))
    assert job['status']=='done',job
    with pymupdf.open(stream=original,filetype='pdf') as before, \
         pymupdf.open(stream=result_bytes(client,job),filetype='pdf') as after:
        assert '12345' in after[0].get_text()
        page=before[0];r=page.rect
        page.set_cropbox(pymupdf.Rect(r.width*.05,r.height*.2,r.width*.95,r.height*.8))
        assert after[0].get_pixmap().samples==page.get_pixmap().samples
