from tutor import Tutor, rewrite, qualifiers, TTL
from unittest.mock import patch
import numpy as np
from pathlib import Path
from tempfile import TemporaryDirectory
import tutor
assert rewrite("А для 7B?",[])=="А для 7B?"
assert qualifiers("8B в Q4") != qualifiers("7B в Q4")
assert qualifiers("FP16") != qualifiers("FP32")
with TemporaryDirectory() as tmp:
    path=Path(tmp)/'course.txt'
    path.write_bytes(tutor.LECTURES.read_bytes())
    t=Tutor()
    t.embed=lambda seq: np.ones((len(seq),1))
    t.generate=lambda q,v: dict(answer="Проверка",sources=[])
    with patch.object(tutor,'LECTURES',path):
        assert not t.ask('Q4',[],'cache')['hit']
        assert t.ask('Q4',[],'cache')['hit']
        with patch.object(tutor.time,'monotonic',return_value=tutor.time.monotonic()+TTL+1):
            assert not t.ask('Q4',[],'cache')['hit']
        path.write_bytes(path.read_bytes()+b'\n')
        assert not t.ask('Q4',[],'cache')['hit']
print('TTL, version, numeric guard and isolated turns passed')
