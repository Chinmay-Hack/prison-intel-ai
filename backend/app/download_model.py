"""Download the speech model named by WHISPER_MODEL into backend/storage/models.

Usage: python -m app.download_model               (large-v3, about 3 GB)
       python -m app.download_model --speakers    (two small models that tell voices apart, 33 MB)
An interrupted download of the speech model continues where it stopped.
"""

import hashlib
import sys
import urllib.request

from app.core.config import get_settings
from app.services import speakers
from app.services.speech import is_downloaded, model_folder

HUB = "https://huggingface.co/csukuangfj"
SPEAKERS = {
    "segmentation": (
        f"{HUB}/sherpa-onnx-pyannote-segmentation-3-0/resolve/main/model.onnx",
        "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079"),
    "embedding": (
        f"{HUB}/speaker-embedding-models/resolve/main/wespeaker_en_voxceleb_resnet34_LM.onnx",
        "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"),
}


def speaker_models() -> None:
    speakers.folder().mkdir(parents=True, exist_ok=True)
    for name, (address, checksum) in SPEAKERS.items():
        target = speakers.folder() / f"{name}.onnx"
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == checksum:
            print(f"{name} is already downloaded in {target}")
            continue
        print(f"Downloading {name} to {target}")
        with urllib.request.urlopen(address, timeout=60) as reply:
            data = reply.read()
        if hashlib.sha256(data).hexdigest() != checksum:
            sys.exit(f"{name} is not the expected file, so it was not saved.")
        target.write_bytes(data)


def main() -> None:
    if "--speakers" in sys.argv:
        return speaker_models()
    from faster_whisper import download_model

    name = get_settings().whisper_model
    if is_downloaded():
        print(f"{name} is already downloaded in {model_folder()}")
        return
    print(f"Downloading {name} to {model_folder()}")
    download_model(name, output_dir=str(model_folder()))
    print("Done.")


if __name__ == "__main__":
    main()
