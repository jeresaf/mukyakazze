"""Structural screening before openpyxl parses an untrusted XLSX container."""
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED

from defusedxml.ElementTree import fromstring


def validate_archive(archive, *, reject_external_relationships=False):
    members = archive.infolist()
    if len(members) > 500 or sum(member.file_size for member in members) > 30 * 1024 * 1024:
        raise ValueError('Workbook archive exceeds limits')
    seen = set()
    for member in members:
        name = member.filename
        normalized = name.casefold()
        parts = name.rstrip('/').split('/')
        if (not name or '\\' in name or ':' in name or '\x00' in member.orig_filename
                or any(part in ('', '.', '..') for part in parts)
                or PurePosixPath(name).is_absolute() or normalized in seen
                or member.flag_bits & 1 or member.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                or 'vbaproject' in normalized
                or normalized.startswith(('xl/externallinks/', 'xl/activex/', 'xl/embeddings/'))):
            raise ValueError('Unsupported workbook archive member')
        seen.add(normalized)
    # Inspect declared types too: an active part can be renamed inside the ZIP.
    manifest = archive.getinfo('[Content_Types].xml')
    if manifest.file_size > 256 * 1024:
        raise ValueError('Workbook manifest exceeds limits')
    root = fromstring(archive.read(manifest))
    for element in root:
        kind = element.get('ContentType', '').casefold()
        if any(marker in kind for marker in ('macroenabled', 'vbaproject', 'externallink', 'activex', 'oleobject')):
            raise ValueError('Active workbook content is prohibited')

    if reject_external_relationships:
        for member in members:
            if member.filename.casefold().endswith('.rels'):
                if member.file_size > 256 * 1024:
                    raise ValueError('Workbook relationships exceed limits')
                relationships = fromstring(archive.read(member))
                if any(item.get('TargetMode', '').casefold() == 'external' for item in relationships):
                    raise ValueError('External workbook relationships are prohibited')
