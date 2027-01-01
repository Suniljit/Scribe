# Voice model

`voiceprint.onnx` tells voices apart while you record and remembers the ones you
name ([ADR 0013](../../docs/adr/0013-live-speaker-labels.md),
[ADR 0017](../../docs/adr/0017-voice-memory.md)). It is
[`pyannote/wespeaker-voxceleb-resnet34-LM`](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM),
pyannoteAI's packaging of a [WeSpeaker](https://github.com/wenet-e2e/wespeaker)
model, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Changed from the original:** the weights were converted from PyTorch to ONNX.
The features it takes are computed by `app/fbank.py`
([ADR 0028](../../docs/adr/0028-voice-model-on-onnx-runtime.md)).

SHA-256, which `tests/test_speaker_model.py` checks:

| File | SHA-256 |
|---|---|
| `voiceprint.onnx` | `e41f884a9d50470380aca2b941879cc492394d18dd5a0f1ae5e1313e32a16861` |

## Converting it again

The original weights have SHA-256
`6f10ff60898a1d185fa22e1d11e0bfa8a92efec811f11bca48cb8cafebefd929`. In an
environment with `pyannote.audio` 4.0 and `onnx`:

```python
import torch
from pyannote.audio import Model

resnet = Model.from_pretrained("pyannote/wespeaker-voxceleb-resnet34-LM").eval().resnet


class Embedding(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.resnet = resnet

    def forward(self, fbank):
        return self.resnet(fbank)[1]


torch.onnx.export(
    Embedding().eval(),
    torch.randn(1, 200, 80),
    "voiceprint.onnx",
    input_names=["fbank"],
    output_names=["embedding"],
    dynamic_axes={"fbank": {1: "frames"}},
    opset_version=17,
    dynamo=False,
)
```
