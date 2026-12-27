"""A esteira do Clipline. Os avisos internos do OpenCV e do Hugging Face não dizem nada a quem usa e ficam de fora."""

import os

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
