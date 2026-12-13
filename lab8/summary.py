import json
from pathlib import Path
from statistics import mean, median
root = Path(__file__).parent
path = root/'repeat.jsonl' if (root/'repeat.jsonl').exists() else root/'results.jsonl'
rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
assert len(rows) == 60
for mode in ['base','cache','memory']:
    sample = [r for r in rows if r['mode']==mode]
    print(mode, 'mean',round(mean(r['ms'] for r in sample),1),'median',round(median(r['ms'] for r in sample),1))
    print('follow-ups',round(mean(r['ms'] for r in sample if 4<=r['id']<=10),1))
    for r in sample:
        print(r['id'],r['ms'],r['hit'],r['similarity'],r['answer'].replace('\n',' ')[:240])

