"""Rebuild the bundled static font with: python -m pip install fonttools==4.69.1
   python scripts/font_asset.py [--cache work/cache]
The release builder only copies the verified output, so no font download at runtime.
"""
import argparse
import hashlib
from pathlib import Path
import shutil
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
REV = 'd50d12f162efc7bde4ce60f64b03949c56c9f317'
URL = f'https://raw.githubusercontent.com/google/fonts/{REV}/ofl/notosanssc/'
FILES = {
    'NotoSansSC-var.ttf': ('NotoSansSC%5Bwght%5D.ttf', 'a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da'),
    'OFL.txt': ('OFL.txt', '1c05c68c34f9708415aada51f17e1b0092d2cea709bf4a94cd38114f9e73d7d9'),
}


def build(cache):
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    cache.mkdir(parents=True, exist_ok=True)
    for name, (remote_name, digest) in FILES.items():
        path = cache / name
        if not path.is_file():
            with urlopen(URL + remote_name, timeout=120) as response:
                path.write_bytes(response.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Font source checksum mismatch: {path}')
    folder = ROOT / 'localization' / 'fonts'
    folder.mkdir(exist_ok=True)
    shutil.copyfile(cache / 'OFL.txt', folder / 'OFL.txt')
    font = TTFont(cache / 'NotoSansSC-var.ttf', recalcTimestamp=False)
    instantiateVariableFont(font, {'wght': 500}, inplace=True)
    # stb_truetype scales by hhea ascent minus descent. Match an 18 px ImGui line
    # without the original 45% extra leading that made Chinese much too small.
    if font['head'].unitsPerEm != 1000:
        raise ValueError('Unexpected unitsPerEm')
    font['hhea'].ascent, font['hhea'].descent = 930, -190
    names = font['name']
    for id_, new_name in {1:'GameHelper CN', 2:'Regular', 3:'GameHelper CN Medium 1.0',
                          4:'GameHelper CN Medium', 6:'GameHelperCN-Medium',
                          16:'GameHelper CN',17:'Medium'}.items():
        names.removeNames(nameID=id_)
        names.setName(new_name, id_, 3, 1, 0x409)
    font.recalcTimestamp = False
    out = folder / 'GameHelperCN-Medium.ttf'
    font.save(out)
    print(out, hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', type=Path, default=ROOT / 'work' / 'cache')
    build(ap.parse_args().cache)
