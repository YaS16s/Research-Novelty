import os

SEED = 1
# >>> NOVELTY-PROTECTED architecture
ARCH = """
nc: 10
backbone:
  - [-1, 1, Conv, [64, 3, 2]]
head:
  - [[0], 1, Detect, [nc]]
"""
# <<< NOVELTY-PROTECTED

print(os.getcwd(), SEED)
