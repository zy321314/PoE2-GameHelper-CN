"""Create the StashUtility display lookup after the pinned mod data has been staged."""
from pathlib import Path
import json
import re

from display_text import dictionary, LOC, read


def translate(text, lookup):
    if text in lookup:
        return lookup[text]
    for prefix, label in (('Notable Passive Skills in Radius also grant ', '范围内核心天赋还提供：'),
                          ('Small Passive Skills in Radius also grant ', '范围内小型天赋还提供：')):
        if text.startswith(prefix) and text[len(prefix):] in lookup:
            return label + lookup[text[len(prefix):]]
    raise ValueError('New StashUtility modifier: ' + text)


def prepare(plugin):
    labels = read(LOC / 'stash-mods.json')
    source = (plugin / 'StashUtility.Data/ModDatabase.cs').read_text(encoding='utf8')
    mods = re.findall(r'new (?:Waystone|Tablet)Mod\("[^"\n]+", "([^"\n]+)"', source)
    result = {s: translate(s, labels) for s in mods}
    jewels = read(plugin / 'Data/jewel_mod_ranges.json')
    for row in jewels:
        text = row['Name']
        title, stat = text.split(': ', 1)
        prefix = {'Prefix':'前缀', 'Suffix':'后缀'}[row['Type']]
        values = re.findall(r'\([^()]+\)', stat)
        key = re.sub(r'\([^()]+\)', '{n}', stat)
        localized = translate(key, labels)
        if localized.count('{n}') != len(values):
            raise ValueError('Numeric ranges lost: ' + text)
        for value in values:
            localized = localized.replace('{n}', value, 1)
        result[text] = prefix + ' · ' + localized
    for source, target in result.items():
        if (source.count('%') != target.count('%') or source.count('#') != target.count('#')
                or not re.search('[一-鿿]',target)):
            raise ValueError('Unexpected CN modifier: ' + source)
    if len(mods) < 127 or len(jewels) < 696:
        raise ValueError('The upstream mod database is incomplete')
    code = {}
    dictionary(code, result)
    (plugin / 'CnDisplay.g.cs').write_text(code['CnDisplay.g.cs'], encoding='utf8')
    print(f'StashUtility: {len(mods)} tablet/waystone mods and {len(jewels)} jewel rows localized')
    return len(result)
