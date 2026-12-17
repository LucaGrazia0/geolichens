"""Read bounded WFS XML without loading external schemas or entities."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def read_feature_collection(path, max_bytes, label):
    """Distinguish a FeatureCollection from a provider error document."""
    path = Path(path)
    if path.stat().st_size > max_bytes:
        raise ValueError('Risposta WFS troppo grande.')
    data = path.read_bytes()
    encoding = re.search(br'encoding\s*=\s*[\"\']([^\"\']+)', data[:256], re.IGNORECASE)
    if (len(data) > max_bytes or b'\x00' in data
            or not data.lstrip(b'\xef\xbb\xbf \t\r\n').startswith(b'<')
            or (encoding and encoding.group(1).lower() not in (b'utf-8', b'iso-8859-1', b'us-ascii'))
            or b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper()):
        raise ValueError('Risposta WFS non valida o troppo grande.')
    try:
        # Only bounded ASCII-compatible XML without any DTD/entity declarations reaches this call.
        root = ET.fromstring(data)  # nosec B314 -- DTD/entities and alternate encodings rejected above.
    except ET.ParseError as exc:
        raise ValueError('Risposta WFS illeggibile; nessun archivio aggiornato.') from exc
    if root.tag != '{http://www.opengis.net/wfs}FeatureCollection':
        # Provider errors can contain database connection details. Never expose them.
        diagnostic = ' '.join(root.itertext()).lower()
        if any(message in diagnostic for message in (
                'connection refused', 'could not connect to server', 'database connection failed',
                'server closed the connection unexpectedly')):
            raise ValueError('Il servizio MASE non riesce a collegarsi al proprio database cartografico.')
        raise ValueError(f'Il WFS {label} ha restituito un errore del fornitore, non dati vettoriali.')
    return root
