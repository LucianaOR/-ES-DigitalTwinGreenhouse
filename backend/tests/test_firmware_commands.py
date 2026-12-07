"""Verifica o mapeamento série preservado no sketch (sem hardware)."""
from pathlib import Path
import re


def test_serial_command_mapping():
    sketch = (Path(__file__).resolve().parents[2] / 'firmware/GreenTwinESP32/GreenTwinESP32.ino').read_text()
    commands = dict(re.findall(r"case '([10ald])':\s*(.*?)\s*break;", sketch))
    assert 'automaticFan = false; setFan(true);' in commands['1']
    assert 'automaticFan = false; setFan(false);' in commands['0']
    assert 'automaticFan = true;' in commands['a']
    assert 'setLight(true);' in commands['l']
    assert 'setLight(false);' in commands['d']
    assert 'if (automaticFan && dhtOk)' in sketch
