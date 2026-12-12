#!/usr/bin/env python3
"""
خادم Unlimited-OCR لتطبيق READPDF (قارئ الكتب الرسمية إلى Excel)

يشغّل نموذج baidu/Unlimited-OCR-2 على كرت شاشة NVIDIA، ويستقبل صور الصفحات
(أو ملف PDF) من التطبيق، ويعيد النص المقروء.

  GET  /health   → حالة الخادم والنموذج
  POST /ocr      → حقل files (صورة أو أكثر بترتيب الصفحات، أو ملف PDF واحد)
                   يعيد {"text", "markdown", "raw", "pages", "seconds"}

التشغيل:
  python app.py --port 8000 --key كلمة_سرية
  UOCR_MOCK=1 python app.py      ← وضع تجريبي بدون نموذج (لاختبار الربط فقط)
"""
import argparse
import contextlib
import glob
import html
import io
import os
import re
import sys
import tempfile
import time

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from uocr_postprocess import convert

MODEL_NAME = os.environ.get('UOCR_MODEL', 'baidu/Unlimited-OCR-2')
MOCK = os.environ.get('UOCR_MOCK') == '1'
API_KEY = os.environ.get('UOCR_KEY', '')
MAX_PAGES = int(os.environ.get('UOCR_MAX_PAGES', '6'))

app = FastAPI(title='READPDF · Unlimited-OCR')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

_model = _tok = None
_device = 'none'


def load_model():
    """Load the model once (Transformers, as in the official README)."""
    global _model, _tok, _device
    if MOCK or _model is not None:
        return
    import torch
    from transformers import AutoModel, AutoTokenizer
    if not torch.cuda.is_available():
        raise SystemExit('لا يوجد كرت NVIDIA (CUDA). النموذج يحتاج كرت شاشة.')
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    _tok = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)
    _model = AutoModel.from_pretrained(MODEL_NAME, trust_remote_code=True, use_safetensors=True,
                                       torch_dtype=dtype).eval().cuda()
    _device = f'{torch.cuda.get_device_name(0)} ({str(dtype).split(".")[-1]})'
    print(f'[UOCR] loaded {MODEL_NAME} on {_device}', flush=True)


def _run(fn, out_dir):
    """Call model.infer / infer_multi and recover the text whichever way it is returned."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = fn()
    if isinstance(res, tuple):
        res = res[0]
    if isinstance(res, str) and res.strip():
        return res
    for pat in ('*.mmd', '*.md', '*.txt'):
        files = sorted(glob.glob(os.path.join(out_dir, '**', pat), recursive=True))
        if files:
            return open(files[0], encoding='utf-8', errors='ignore').read()
    return buf.getvalue()


def ocr_images(paths):
    if MOCK:
        return ''.join('<PAGE><BLOCK>text[0,0,1000,100]<FORK>'
                       'العدد: 1234/ت\nالتاريخ: 2026/12/01\nالموضوع: نص تجريبي من خادم Unlimited-OCR\n'
                       'أ.د. اسم تجريبي\nالعميد' for _ in paths)
    out_dir = tempfile.mkdtemp(prefix='uocr_out_')
    if len(paths) == 1:
        return _run(lambda: _model.infer(_tok, image_file=paths[0], output_path=out_dir,
                                         save_results=True), out_dir)
    return _run(lambda: _model.infer_multi(_tok, image_files=paths, output_path=out_dir,
                                           save_results=True), out_dir)


def to_plain(markdown):
    """Markdown/HTML tables → plain lines the app's field extractor understands."""
    t = re.sub(r'(?i)</t[dh]>\s*', ' ', markdown)
    t = re.sub(r'(?i)</tr>|<br\s*/?>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'(?m)^#+\s*', '', t)
    t = re.sub(r'!\[\]\([^)]*\)', '', t)
    t = html.unescape(t)
    lines = [re.sub(r'[ \t]+', ' ', l).strip() for l in t.split('\n')]
    return '\n'.join(l for l in lines if l)


def check_key(key):
    if API_KEY and key != API_KEY:
        raise HTTPException(401, 'مفتاح الخادم غير صحيح')


@app.get('/health')
def health(x_api_key: str = Header(default='')):
    check_key(x_api_key)
    return {'ok': True, 'model': 'mock' if MOCK else MODEL_NAME, 'device': 'mock' if MOCK else _device,
            'max_pages': MAX_PAGES}


@app.post('/ocr')
async def ocr(files: list[UploadFile] = File(...), x_api_key: str = Header(default=''),
              dpi: int = Form(200)):
    check_key(x_api_key)
    t0 = time.time()
    work = tempfile.mkdtemp(prefix='uocr_in_')
    paths = []
    for i, f in enumerate(files):
        data = await f.read()
        name = (f.filename or '').lower()
        if name.endswith('.pdf') or data[:4] == b'%PDF':
            import fitz
            doc = fitz.open(stream=data, filetype='pdf')
            for p in range(min(len(doc), MAX_PAGES)):
                path = os.path.join(work, f'page_{len(paths) + 1}.jpg')
                doc[p].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72)).save(path)
                paths.append(path)
            doc.close()
        else:
            ext = os.path.splitext(name)[1] if name.endswith(('.png', '.jpg', '.jpeg', '.webp')) else '.jpg'
            path = os.path.join(work, f'page_{len(paths) + 1}{ext}')
            open(path, 'wb').write(data)
            paths.append(path)
    if not paths:
        raise HTTPException(400, 'لم تصل أي صفحة')
    paths = paths[:MAX_PAGES]
    try:
        raw = ocr_images(paths)
    except Exception as e:  # report the real reason to the app
        raise HTTPException(500, f'{type(e).__name__}: {e}')
    md = convert(raw)
    return {'text': to_plain(md), 'markdown': md, 'raw': raw[:20000], 'pages': len(paths),
            'seconds': round(time.time() - t0, 1)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='0.0.0.0')
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--key', default=API_KEY, help='مفتاح اختياري يجب أن يرسله التطبيق')
    a = ap.parse_args()
    API_KEY = a.key
    load_model()
    import uvicorn
    uvicorn.run(app, host=a.host, port=a.port)
