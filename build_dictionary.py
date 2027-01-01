"""Produce a data-only supplement to HanziRU. Run from the repository root."""
import csv, hashlib, io, json, re, sys, tarfile, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from opencc import OpenCC
from pypinyin import lazy_pinyin, Style

target=Path("dict/latest.json")
def get(url,limit):
    with urllib.request.urlopen(url,timeout=100) as r:
        if not r.url.startswith("https://"):raise ValueError("HTTPS required")
        data=r.read(limit+1)
        if len(data)>limit:raise ValueError("Too large")
        return data

def source():
    if len(sys.argv)==2:return Path(sys.argv[1]).read_bytes()
    index=json.loads(get('https://freedict.org/freedict-database.json',8_000_000))
    item=next(i for i in index if i.get('name')=='zho-rus')
    release=next(r for r in item['releases'] if r['platform']=='src')
    url=release['URL']
    if not url.startswith('https://download.freedict.org/dictionaries/zho-rus/'):raise ValueError('URL')
    data=get(url,15_000_000)
    if hashlib.sha512(data).hexdigest()!=release['checksum']:raise ValueError('Checksum')
    return data

def generate():
    with zipfile.ZipFile('HanziRU.zip') as archive:
        known=set(json.loads(archive.read('dict.json')))|set(json.loads(archive.read('aliases.json')))
        for i in range(64):
            known.update(row[0] for row in json.loads(archive.read(f'words/{i}.json')))
    data=source()
    table={}
    simplify=OpenCC('t2s')
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:xz') as tar:
        f=tar.getmember('zho-rus/zho-rus.tei')
        if not f.isfile() or f.size>230_000_000:raise ValueError('Unexpected archive')
        if b'by-sa/4.0' not in tar.extractfile(f).read(6000):raise ValueError('Check license')
        for _,e in ET.iterparse(tar.extractfile(f)):
            if not e.tag.endswith('}entry'):continue
            w=simplify.convert(e.findtext('./{*}form/{*}orth',''))
            if w not in known and re.fullmatch('[一-鿿]{1,12}',w):
                for q in e.findall('.//{*}cit[@type="trans"]/{*}quote'):
                    g=(q.text or '').replace('\u0301','').strip()
                    if re.fullmatch('[а-яёА-ЯЁ][а-яёА-ЯЁ -]{3,51}',g):
                        table.setdefault(w,set()).add(g)
            e.clear()
    rows={}
    if target.exists():
        rows={r[0]:r for r in json.loads(target.read_bytes())['entries'] if r[0] not in known}
    for w,values in sorted(table.items()):
        if len(values)!=1:continue
        tones=lazy_pinyin(w,style=Style.TONE3,neutral_tone_with_five=True)
        py=lazy_pinyin(w,style=Style.TONE)
        if len(py)!=len(w) or len(tones)!=len(w):continue
        if not all(re.fullmatch('[a-zA-ZüÜā-ǜàáèéêìíòóùúńňǹḿ]{1,16}',x) for x in py):continue
        ns=''.join(x[-1:] for x in tones)
        if not re.fullmatch('[1-5]+',ns):continue
        rows[w]=[w,py,ns,next(iter(values))]
    assert 500<len(rows)<=50000
    payload=json.dumps(dict(format='HanziRU-FreeDict-1',checked=datetime.now(timezone.utc).date().isoformat(),
        source=hashlib.sha256(data).hexdigest(),entries=[rows[w] for w in sorted(rows)]),
        ensure_ascii=False,separators=(',',':')).encode()
    assert len(payload)<6_000_000
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(payload)
    print('FreeDict additions',len(rows),len(payload),'bytes')
if __name__=='__main__':generate()
