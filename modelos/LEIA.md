# Modelos de rosto e de voz

Os arquivos `.onnx` não vão para o git (ver `.gitignore`). `clipline preparar` baixa os dois, confere o SHA-256 e só então
põe aqui. Antes, mostra a lista e pergunta.

| Arquivo | Para quê | Tamanho | Licença | Origem |
|---|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | detecta rostos (YuNet) | 0,2 MB | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet |
| `face_recognition_sface_2021dec.onnx` | reconhece a mesma pessoa (SFace) | 38,7 MB | Apache 2.0 | https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface |

Os de voz (extra `vozes-locais`) a esteira baixa sozinha no primeiro `vozes`, das versões oficiais do sherpa-onnx no
GitHub, e só usa se o SHA-256 bater (`esteira/vozes_locais.py`):

| Arquivo | Para quê | Licença | Origem |
|---|---|---|---|
| `pyannote_segmentation_3_0.onnx` | acha a fala e as trocas de pessoa, cerca de 6 MB | MIT, Copyright 2022 CNRS | https://huggingface.co/pyannote/segmentation-3.0, convertido pelo sherpa-onnx |
| `3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx` | reconhece a mesma voz (CAM++), cerca de 28 MB | Apache 2.0 | https://www.modelscope.cn/models/iic/speech_campplus_sv_zh_en_16k-common_advanced |

O que baixa o barulho de fundo (`[voz] limpar_ruido`) usa o mesmo pacote e vem no `clipline preparar` ou no primeiro uso:

| Arquivo | Para quê | Licença | Origem |
|---|---|---|---|
| `dpdfnet2_48khz_hr.onnx` | separa a voz do barulho (DPDFNet), cerca de 11 MB | Apache 2.0 | https://github.com/ceva-ip/DPDFNet, convertido pelo sherpa-onnx |

Os de rosto foram baixados de
`https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/<pasta>/<arquivo>`.
## Baixar à mão

Só se o comando não funcionar na sua rede. O endereço de cada arquivo é
`https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/<pasta>/<arquivo>`,
e o SHA-256 precisa ser este:

```
8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  face_detection_yunet_2023mar.onnx
0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79  face_recognition_sface_2021dec.onnx
```

Baixar pela página do GitHub costuma salvar a página em vez do modelo. O `clipline doctor` percebe e avisa.

O código carrega os modelos por buffer, porque o OpenCV no Windows não abre caminho com acento.
