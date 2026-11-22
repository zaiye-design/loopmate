"""Generate small, valid evidence fixtures, without user data or dependencies."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).parent
stream = b'BT /F1 18 Tf 50 740 Td (LoopMate evidence - acceptance fixture) Tj ET'
objects = [
    b'<< /Type /Catalog /Pages 2 0 R >>',
    b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
]
pdf = bytearray(b'%PDF-1.4\n')
offsets = [0]
for i, obj in enumerate(objects, 1):
    offsets.append(len(pdf))
    pdf.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
xref = len(pdf)
pdf.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
for offset in offsets[1:]:
    pdf.extend(f'{offset:010d} 00000 n \n'.encode())
pdf.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
(root / 'evidence.pdf').write_bytes(pdf)

rels = 'http://schemas.openxmlformats.org/package/2006/relationships'
office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
content = 'http://schemas.openxmlformats.org/package/2006/content-types'
word = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
sheet = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
for extension, main, mime, entries in [
    ('docx', 'word/document.xml', 'wordprocessingml.document.main+xml', {
        'word/document.xml': f'<w:document xmlns:w="{word}"><w:body><w:p><w:r><w:t>LoopMate acceptance evidence</w:t></w:r></w:p><w:sectPr/></w:body></w:document>',
    }),
    ('xlsx', 'xl/workbook.xml', 'spreadsheetml.sheet.main+xml', {
        'xl/workbook.xml': f'<workbook xmlns="{sheet}" xmlns:r="{office}"><sheets><sheet name="Evidence" sheetId="1" r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels': f'<Relationships xmlns="{rels}"><Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml': f'<worksheet xmlns="{sheet}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>LoopMate acceptance evidence</t></is></c></row></sheetData></worksheet>',
    }),
]:
    extra = '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' if extension == 'xlsx' else ''
    entries['[Content_Types].xml'] = f'<Types xmlns="{content}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/{main}" ContentType="application/vnd.openxmlformats-officedocument.{mime}"/>{extra}</Types>'
    entries['_rels/.rels'] = f'<Relationships xmlns="{rels}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="{main}"/></Relationships>'
    with ZipFile(root / ('evidence.' + extension), 'w', ZIP_DEFLATED) as archive:
        for name, text in entries.items():
            archive.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + text)
print('Generated PDF, DOCX and XLSX test evidence.')
