# Modelos de rosto e de voz

Os arquivos `.onnx` não vão para o git (ver `.gitignore`). Baixe e coloque nesta pasta,
só depois de confirmação do dono do canal.

| Arquivo | Para quê | Licença | Origem |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | detecta rostos (YuNet), cerca de 0,3 MB | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet |
| `face_recognition_sface_2021dec.onnx` | reconhece a mesma pessoa (SFace), cerca de 37 MB | Apache 2.0 | https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface |

Os de voz (extra `vozes-locais`) a esteira baixa sozinha no primeiro `vozes`, das versões oficiais do sherpa-onnx no
GitHub, e só usa se o SHA-256 bater (`esteira/vozes_locais.py`):

| Arquivo | Para quê | Licença | Origem |
|---|---|---|---|
| `pyannote_segmentation_3_0.onnx` | acha a fala e as trocas de pessoa, cerca de 6 MB | MIT, Copyright 2022 CNRS | https://huggingface.co/pyannote/segmentation-3.0, convertido pelo sherpa-onnx |
| `3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx` | reconhece a mesma voz (CAM++), cerca de 28 MB | Apache 2.0 | https://www.modelscope.cn/models/iic/speech_campplus_sv_zh_en_16k-common_advanced |

Os de rosto foram baixados de
`https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/<pasta>/<arquivo>`.

O código carrega os modelos por buffer, porque o OpenCV no Windows não abre caminho
com acento.
