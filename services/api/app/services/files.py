"""Private local evidence storage. No uploaded path is ever used as a filesystem path."""
import hashlib
import io
import re
import zipfile
import warnings
from pathlib import Path
from PIL import Image
from fastapi import HTTPException
from app.core.config import get_settings

MAX_BYTES=10*1024*1024
Image.MAX_IMAGE_PIXELS=20_000_000
TYPES={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}

def storage_path(key):
    root=get_settings().upload_root.resolve()
    path=(root/key).resolve()
    if not path.is_relative_to(root) or path==root:
        raise HTTPException(400,'无效存储位置')
    return path

def validate_file(name,data):
    if not name or len(name)>180 or re.search(r'[\\/:<>|"*?\x00-\x1f\x7f]',name) or name.endswith((' ','.')) or name in {'.','..'}:
        raise HTTPException(400,'文件名无效')
    suffix=Path(name).suffix.lower()
    if suffix not in TYPES:
        raise HTTPException(415,'仅支持 PNG、JPEG、WebP、PDF、DOCX、XLSX')
    if not data or len(data)>MAX_BYTES:
        raise HTTPException(413,'文件大小需为 1 字节至 10 MB')
    try:
        if suffix in {'.png','.jpg','.jpeg','.webp'}:
            with warnings.catch_warnings():
                warnings.simplefilter('error',Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as image:
                    if image.format != {'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.webp':'WEBP'}[suffix]:
                        raise ValueError()
                    image.verify()
        elif suffix=='.pdf':
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-1024:]:
                raise ValueError()
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos=archive.infolist()
                if len(infos)>1000 or sum(i.file_size for i in infos)>50*1024*1024:
                    raise ValueError()
                for item in infos:
                    if item.flag_bits&1 or '..' in Path(item.filename).parts or item.filename.startswith(('/','\\')) or item.file_size>20*1024*1024 or item.file_size/max(item.compress_size,1)>200:
                        raise ValueError()
                    if 'vbaproject' in item.filename.lower() or '/embeddings/' in item.filename.lower():
                        raise ValueError()
                required='word/document.xml' if suffix=='.docx' else 'xl/workbook.xml'
                if '[Content_Types].xml' not in archive.namelist() or required not in archive.namelist():
                    raise ValueError()
                # Validate CRC and bounded XML, never extract the archive.
                if archive.testzip() is not None: raise ValueError()
                import xml.etree.ElementTree as ET
                for key in ('[Content_Types].xml',required):
                    xml=archive.read(key)
                    if b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper(): raise ValueError()
                    ET.fromstring(xml)
    except Exception:
        raise HTTPException(415,'文件内容与格式不匹配，或文件已损坏/包含不支持的嵌入内容')
    return TYPES[suffix]
