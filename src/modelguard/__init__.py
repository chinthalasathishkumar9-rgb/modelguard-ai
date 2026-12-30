"""ModelGuard AI — open-weight model security & risk assessment.

Secure Before You Deploy.

The core package is dependency-light (standard library only) so the scanner
can run anywhere, including isolated CI workers. PyTorch / Transformers
integration is an optional extra; see ``modelguard.adapters`` notes in
docs/ARCHITECTURE.md.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
