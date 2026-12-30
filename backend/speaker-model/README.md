# Speaker model

[`pyannote/speaker-diarization-community-1`](https://huggingface.co/pyannote/speaker-diarization-community-1)
(revision `3533c8cf8e369892e6b79ff1bf80f7b0286a54ee`) by pyannoteAI, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files are unchanged.
Its `embedding` model also labels speakers while you record
([ADR 0013](../../docs/adr/0013-live-speaker-labels.md)).
Scribe carries them because Hugging Face only gives them to signed-in users
([ADR 0015](../../docs/adr/0015-bundled-speaker-model.md)).

SHA-256 of pyannote's own files, which `tests/test_speaker_model.py` checks:

| File | SHA-256 |
|---|---|
| `segmentation/pytorch_model.bin` | `7ad24338d844fb95985486eb1a464e32d229f6d7a03c9abe60f978bacf3f816e` |
| `embedding/pytorch_model.bin` | `6f10ff60898a1d185fa22e1d11e0bfa8a92efec811f11bca48cb8cafebefd929` |
| `plda/plda.npz` | `9b77bcd840692710dd3496f62ecfeed8d8e5f002fd991b785079b244eab7d255` |
| `plda/xvec_transform.npz` | `325f1ce8e48f7e55e9c8aa47e05d2766b7c48c4b25b8de8dd751e7a4cc5fbe8f` |
