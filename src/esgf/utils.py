import hashlib
from collections.abc import Buffer
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import blake3
import magic
import xarray as xr
from multiformats import multihash

if TYPE_CHECKING:
    from xarray import DataArray


def multihash_from_path(file_path: Path, algo=blake3.blake3):
    with file_path.open("rb") as f:
        raw_digest = hashlib.file_digest(f, algo).digest()
    return multihash.wrap(raw_digest, algo.name).hex()


def get_stac_datatype(da: DataArray) -> str:
    """Translate an Xarray DataArray dtype into a valid STAC datatype string.

    Reference:
        https://github.com/radiantearth/stac-spec/blob/v1.1.0/commons/common-metadata.md#data-types
    """
    dtype = da.dtype
    bits = dtype.itemsize * 8

    match dtype.kind:
        case "f":  # Floating-point
            return f"float{bits}"
        case "u":  # Unsigned integer
            return f"uint{bits}"
        case "i":  # Signed integer
            return f"int{bits}"
        case "c":  # Complex floating-point
            # STAC uses per-component bit size (e.g., complex64 -> cfloat32)
            return f"cfloat{bits // 2}"
        case _:  # Strings, bools, objects, void, etc.
            return "other"


def validate_multihash(v: str | Buffer) -> str:
    """Validate string or bytes-like input as a Multihash and return canonical hex string."""
    match v:
        case str():
            b_val = bytes.fromhex(v.lower())
            hex_str = v.lower()
        case Buffer():
            b_val = bytes(v)
            hex_str = b_val.hex()
        case _:
            msg = f"Expected str or bytes-like object, got {type(v)}"
            raise TypeError(msg)

    # Validates multihash header & payload length (raises ValueError if invalid)
    multihash.unwrap(b_val)

    # Return the hex string so the Pydantic attribute is stored as a str
    return hex_str


def raise_exception(exception: Exception) -> NoReturn:
    raise exception


def preserve_file_info(ds: xr.Dataset, ds_info: "DSInfo"):
    local_path = Path(ds.encoding["source"])
    absolute_path = ds_info["drs_root"] / local_path
    return ds.assign_coords(
        local_path=(["file"], [local_path]),
        checksum=(["file"], [multihash_from_path(absolute_path)]),
        size=(["file"], [absolute_path.stat().st_size]),
        media_type=(["file"], [magic.from_file(absolute_path, mime=True)]),
        file=[local_path.name],
    )
