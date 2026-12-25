"""TotalSegmentator's own command line, with one speed fix. Runs inside envs/totalseg.

On 64-bit ARM Linux (Docker on an Apple computer), PyTorch 2.16 hands 3D convolutions to oneDNN,
which was about 16 times slower there than PyTorch's own code. PyTorch's own code needs about 7 GB
for one full-size block, so it gets the block in thin slabs. The result is exactly the same.
"""

import platform
import sys

import torch
import torch.nn.functional as F
from totalsegmentator.bin.TotalSegmentator import main

SLAB = 8  # output slices at a time


def conv3d_in_slabs(self, x, weight, bias):
    """Stands in for torch.nn.Conv3d._conv_forward."""
    if self.groups != 1 or self.padding_mode != "zeros" or self.dilation != (1, 1, 1):
        raise NotImplementedError("only plain convolutions")
    (depth, *_), (stride, *_), (pad, *rest) = self.kernel_size, self.stride, self.padding
    x = F.pad(x, (0, 0, 0, 0, pad, pad))
    total = (x.shape[2] - depth) // stride + 1
    parts = []
    for first in range(0, total, SLAB):
        last = min(first + SLAB, total) - 1
        part = x[:, :, first * stride : last * stride + depth]
        parts.append(F.conv3d(part, weight, bias, self.stride, (0, *rest)))
    return torch.cat(parts, 2)


if __name__ == "__main__":
    if platform.system() == "Linux" and platform.machine() == "aarch64":
        torch.backends.mkldnn.set_flags(False)
        torch.nn.Conv3d._conv_forward = conv3d_in_slabs
    sys.exit(main())
