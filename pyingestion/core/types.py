from typing import TypeVar

# Invariant TypeVars (for functions/methods and public API)
T_source = TypeVar("T_source")
T_in = TypeVar("T_in")
T_out = TypeVar("T_out")
T_val = TypeVar("T_val")
T_a = TypeVar("T_a")
T_b = TypeVar("T_b")
T_c = TypeVar("T_c")
T_d = TypeVar("T_d")

# Variance-annotated TypeVars (for Generic stream ports)
T_src_contra = TypeVar("T_src_contra", contravariant=True)
T_in_co = TypeVar("T_in_co", covariant=True)
T_in_contra = TypeVar("T_in_contra", contravariant=True)
T_out_co = TypeVar("T_out_co", covariant=True)
T_out_contra = TypeVar("T_out_contra", contravariant=True)
