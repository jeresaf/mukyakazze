const workbookType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

export async function downloadWorkbook(response: Response, filename: string) {
  const failure = 'No Excel file was downloaded. Refresh the page and try again.';
  const type = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase();
  if (response.status !== 200 || response.redirected || type !== workbookType) throw new Error(failure);

  // Check the ZIP header before offering the response as an XLSX download.
  // This catches empty and mislabeled responses without parsing the archive.
  const file = await response.blob();
  const header = new Uint8Array(await file.slice(0, 4).arrayBuffer());
  if (header[0] !== 0x50 || header[1] !== 0x4b || header[2] !== 3 || header[3] !== 4) {
    throw new Error(failure);
  }

  const url = URL.createObjectURL(file);
  try {
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
