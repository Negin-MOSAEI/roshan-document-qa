import hashlib
from pathlib import Path
from urllib.request import urlopen
from shutil import copyfileobj

from django.core.management.base import BaseCommand, CommandError
from documents.semantic import FILES, ROOT, embed


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Command(BaseCommand):
    help = "Download and verify the multilingual E5 tokenizer and quantized ONNX weights."

    def handle(self, *args, **options):
        ROOT.mkdir(exist_ok=True, parents=True)
        for remote, expected in FILES.items():
            dest = ROOT / Path(remote).name
            if dest.exists() and digest(dest) == expected:
                continue
            tmp = dest.with_suffix(".part")
            url = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/" + remote
            with urlopen(url, timeout=120) as source, tmp.open("wb") as target:
                copyfileobj(source, target)
            if digest(tmp) != expected:
                raise CommandError(f"Checksum mismatch: {remote}")
            tmp.replace(dest)
        self.stdout.write(f"Ready: {embed(['query: آزمایش']).shape}")
