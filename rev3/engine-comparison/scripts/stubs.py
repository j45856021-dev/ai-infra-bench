"""Import the engine on CPU the way its own unit tests do."""
import torch
_orig = torch.compile
torch.compile = lambda fn=None, **kw: fn if fn is not None else (lambda f: f)
from sglang.test.test_utils import maybe_stub_sgl_kernel
maybe_stub_sgl_kernel()
