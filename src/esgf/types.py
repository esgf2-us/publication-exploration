from decimal import Decimal
from pathlib import Path
from typing import Annotated, Never, TypedDict

from pydantic import BeforeValidator, Field, WithJsonSchema
from pydantic.json_schema import SkipJsonSchema
from pydantic_core import MISSING
from pydantic_extra_types.coordinate import Latitude, Longitude

from esgf.utils import raise_exception, validate_multihash

type ProjectId = str
type DatasetId = str


class DSInfo(TypedDict):
    id: DatasetId
    drs_root: Path
    drs_tree: Path
    ds_path: Path


Multihash = Annotated[
    str,
    BeforeValidator(validate_multihash),
    WithJsonSchema(
        {
            "type": "string",
            "format": "multihash-hex",
            "example": "1e206a1786564a0b572ede5a50ca0b9aedf3b94444ea26ec4865a938f87e6d12174c",
        },
    ),
]

ExtensionPrefix = str
ExtensionSchemaURI = str
AssetObject = dict[str, "Asset"]
AlternateAssetObject = dict[str, "AlternateAsset"]

Numeric = int | float | Decimal


SignedLongitude = Annotated[
    Longitude,
    BeforeValidator(lambda x: ((x + 180) % 360) - 180),
]
BBox2D = tuple[SignedLongitude, Latitude, SignedLongitude, Latitude]
BBox3D = tuple[SignedLongitude, Latitude, SignedLongitude, Latitude, Numeric, Numeric]
BBox = BBox2D | BBox3D

Forbidden = Annotated[
    SkipJsonSchema[MISSING],
    BeforeValidator(lambda _: raise_exception(ValueError("This field is forbidden on this model."))),
    Field(default=MISSING, exclude=True, repr=False),
]

type LowerCase[T] = Annotated[T, BeforeValidator(lambda x: x.lower())]
