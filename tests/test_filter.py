"""Run with: python3 -m unittest discover tests"""
import importlib.machinery
import importlib.util
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
_loader = importlib.machinery.SourceFileLoader(
    "model_space", str(Path(__file__).resolve().parent.parent / "model-space"))
ms = importlib.util.module_from_spec(importlib.util.spec_from_loader("model_space", _loader))
sys.modules["model_space"] = ms
_loader.exec_module(ms)

G = 1 << 30
ROOT = ms.Disk("/", "/dev/nvme0n1p2", "ext4", 1, 0, 0, 0, "Samsung · NVMe SSD")
DATA = ms.Disk("/data", "/dev/sda1", "ext4", 2, 0, 0, 0, "WD · HDD (SATA)")


def model(name, kind="gguf", size=G, days=0.0, dev=1, path=None, **kw):
    last = time.time() - days * 86400 if days is not None else 0
    return ms.Model(name, name, kind, path or f"/m/{name}", False, [], 1, size, size,
                    last, last, dev, [], **kw)


MODELS = [
    model("qwen2:7b", size=4 * G, days=1, source="ollama"),
    model("Qwen3-32B-it", size=20 * G, days=100, services=[("x.service", "active")]),
    model("whisper-large", "safetensors", 3 * G, 200, dev=2, path="/data/my models/w", source="hf"),
    model("llama", size=10 * G, days=None, dev=2, dups=["/x"], writable=False),
]


class FilterTest(unittest.TestCase):
    def check(self, text, *names):
        test = ms.parse_filter(text)
        got = [m.name for m in MODELS if test(m, ROOT if m.dev == 1 else DATA)]
        self.assertEqual(got, list(names), text)

    def test_plain_words(self):
        every = [m.name for m in MODELS]
        for text in ("", "   ", "-", '"'):
            self.check(text, *every)
        self.check("QWEN", "qwen2:7b", "Qwen3-32B-it")
        self.check("qwen 32b", "Qwen3-32B-it")
        self.check("qwen2:7b", "qwen2:7b")      # unknown key: an Ollama tag
        self.check("ollama", "qwen2:7b")

    def test_size(self):
        self.check("size:>10G", "Qwen3-32B-it")
        self.check("size:>=10G", "Qwen3-32B-it", "llama")
        self.check("size:10g", "Qwen3-32B-it", "llama")
        self.check("size:<4G", "whisper-large")
        self.check("size:<=4G size:>3G", "qwen2:7b")

    def test_age(self):
        self.check("older:90d", "Qwen3-32B-it", "whisper-large", "llama")   # never used is old
        self.check("older:6mo", "whisper-large", "llama")
        self.check("older:1y", "llama")
        self.check("newer:1w", "qwen2:7b")
        self.check("older:90", "Qwen3-32B-it", "whisper-large", "llama")

    def test_disk(self):
        self.check("disk:nvme", "qwen2:7b", "Qwen3-32B-it")
        self.check("disk:/", "qwen2:7b", "Qwen3-32B-it")
        self.check("disk:/data/", "whisper-large", "llama")
        self.assertFalse(ms.parse_filter("disk:nvme")(MODELS[0], None))

    def test_text_keys_and_flags(self):
        self.check("kind:hf", "whisper-large")
        self.check("kind:ollama,safetensors", "qwen2:7b", "whisper-large")
        self.check('path:"my models"', "whisper-large")
        self.check("name:data")
        self.check("flag:svc", "Qwen3-32B-it")
        self.check("flag:dup flag:ro", "llama")
        self.check("flag:svc,dup", "Qwen3-32B-it", "llama")

    def test_exclude_and_literal(self):
        self.check("-qwen", "whisper-large", "llama")
        self.check("-name:whisper -flag:svc", "qwen2:7b", "llama")
        self.check('"-it"', "Qwen3-32B-it")
        self.check("kind:gguf size:>=4G -flag:svc", "qwen2:7b", "llama")

    def test_bad_tokens(self):
        for text in ("size:", "size:>", "size:big", "size:1.2.3G", "older:", "older:soon",
                     "older:1.2.3d", "flag:nope", "kind:", "kind:,", "-flag:"):
            with self.assertRaises(ms.FilterError, msg=text):
                ms.parse_filter(text)


if __name__ == "__main__":
    unittest.main()
