"""Shared cell handling for event and operational report downloads."""
import re

from openpyxl.cell import Cell

# XML 1.0 permits tabs, LF, CR and supplementary characters.
_INVALID_XML = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def safe_row(sheet, values):
    # Type text before append. Repeated max_row scans make exports quadratic.
    cells = []
    for value in values:
        if isinstance(value, str):
            cell = Cell(sheet, value=_INVALID_XML.sub('', value))
            # Removing an invalid prefix can expose a formula or Excel error.
            cell.data_type = 's'
            cells.append(cell)
        else:
            cells.append(value)
    sheet.append(cells)
