"""Generate a bounded text-only PDF from the public reading contract.

No PDF is accepted as input. The only variable PDF tokens are hexadecimal
text strings, object offsets and page counts.
"""
from textwrap import wrap

from .source import Conflict

PDF_LIMIT = 256 * 1024


def render_public_pdf(snapshot):
    detail = snapshot['detail']
    paragraphs = [detail['title'], detail['date'], detail['summary']]
    for section in snapshot['reading']['sections']:
        paragraphs.append(section['heading'])
        for block in section['blocks']:
            if block['kind'] != 'paragraph':
                raise Conflict('The public PDF supports paragraph reading sections only.')
            paragraphs.append(block['text'])
    lines = []
    for paragraph in paragraphs:
        lines.extend(wrap(' '.join(paragraph.split()), width=78))
        lines.append('')
    if not 1 <= len(lines) <= 440:
        raise Conflict('The public reading exceeds the PDF page budget.')

    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>']
    pages = []
    for start in range(0, len(lines), 44):
        number = len(objects) + 1
        pages.append(f'{number} 0 R')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                       f'/Resources << /Font << /F1 3 0 R >> >> /Contents {number + 1} 0 R >>'.encode())
        commands = [b'BT /F1 10 Tf 15 TL 60 735 Td']
        for line in lines[start:start + 44]:
            try:
                encoded = line.encode('cp1252').hex().encode()
            except UnicodeEncodeError as error:
                raise Conflict('Use semantic HTML for text outside the supported PDF character set.') from error
            commands.append(b'<' + encoded + b'> Tj T*')
        stream = b'\n'.join([*commands, b'ET'])
        objects.append(f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'\nendstream')
    objects[1] = f'<< /Type /Pages /Count {len(pages)} /Kids [{" ".join(pages)}] >>'.encode()
    pdf = bytearray(b'%PDF-1.4\n')
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(pdf)
    pdf.extend(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode())
    for offset in offsets:
        pdf.extend(f'{offset:010d} 00000 n \n'.encode())
    pdf.extend(f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    if len(pdf) > PDF_LIMIT:
        raise Conflict('The public PDF exceeds its byte budget.')
    return bytes(pdf)
