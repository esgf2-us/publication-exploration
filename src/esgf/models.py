import inspect
from abc import abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Literal, cast, get_args

import numpy as np
import pandas as pd
import rioxarray  # noqa: F401 - required to activate the .rio accessor for xarray
import stac_pydantic
import xarray as xr
from geojson_pydantic import Polygon
from geojson_pydantic.geometries import Geometry
from pydantic import BaseModel, Field, RootModel, create_model
from pydantic_core import MISSING
from pydantic_extra_types.coordinate import Latitude
from stac_pydantic.shared import Asset as SPAsset
from stac_pydantic.shared import Provider, UtcDatetime
from xarray import DataArray

from esgf.cli.commands.publish.links import get_links
from esgf.types import (
    AlternateAssetObject,
    AssetObject,
    BBox,
    ExtensionPrefix,
    ExtensionSchemaURI,
    Forbidden,
    LowerCase,
    Multihash,
    Numeric,
    SignedLongitude,
)
from esgf.utils import get_stac_datatype

if TYPE_CHECKING:
    from pystac import Collection
    from stac_pydantic.links import Links
    from xarray import Dataset

type Extent = SpatialExtent | UnboundedSpatialExtent | TemporalExtent

type SpatialExtent = tuple[SignedLongitude | Latitude, SignedLongitude | Latitude]

type UnboundedSpatialExtent = tuple[Numeric | None, Numeric | None]

type TemporalExtent = tuple[UtcDatetime | None, UtcDatetime | None]


class Dimension(BaseModel):
    type: str
    extent: tuple
    description: str | MISSING = MISSING
    values: Sequence[Numeric] | MISSING = MISSING
    step: Numeric | MISSING | None = MISSING
    unit: str | MISSING = MISSING
    axis: LowerCase[str] | MISSING = MISSING


class TemporalDimension(Dimension):
    type: Literal["temporal"] = "temporal"
    extent: TemporalExtent
    values: Sequence[UtcDatetime] | MISSING = MISSING
    step: str | MISSING | None = MISSING
    unit: Forbidden = MISSING
    axis: Forbidden = MISSING


class SpatialDimension(Dimension):
    type: Literal["spatial"] = "spatial"
    axis: str
    reference_system: str | Numeric | dict = 4326


class HorizontalSpatialDimension(SpatialDimension):
    axis: LowerCase[Literal["x", "y"]]
    extent: SpatialExtent


class VerticalSpatialDimension(SpatialDimension):
    axis: LowerCase[Literal["z"]] = "z"
    extent: UnboundedSpatialExtent


class Variable(BaseModel):
    dimensions: Sequence[str] = []
    type: Literal["data", "auxiliary"]
    description: str | MISSING = MISSING
    extent: Extent | MISSING = MISSING
    values: Sequence[Numeric | str] | MISSING = MISSING
    unit: str | MISSING = MISSING
    nodata: Numeric | str | MISSING = MISSING
    data_type: str | MISSING = MISSING


EXTENSION_REGISTRY: dict[ExtensionSchemaURI, type[Extension]] = {}


class Extension(BaseModel):
    prefix: ClassVar[ExtensionPrefix]
    schema_uri: ClassVar[ExtensionSchemaURI]

    @classmethod
    def extension_alias_generator(cls, field_name: str) -> str:
        return f"{cls.prefix}:{field_name}"

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)

        if not inspect.isabstract(cls):

            def extension_alias_generator(field_name: str) -> str:
                return f"{cls.prefix}:{field_name}"

            cls.model_config["alias_generator"] = extension_alias_generator
            cls.model_config["validate_by_name"] = True
            cls.model_config["serialize_by_alias"] = True

            EXTENSION_REGISTRY[cls.schema_uri] = cls


class ItemExtension(Extension):
    @classmethod
    @abstractmethod
    def extend_item_from_xarray(cls, ds: Dataset, item: Item) -> Item: ...


class CollectionExtension(Extension):
    @classmethod
    @abstractmethod
    def extend_collection_from_xarray(cls, ds: Dataset, collection: Collection) -> Collection: ...


class AssetsExtension(Extension):
    @classmethod
    @abstractmethod
    def extend_assets_from_xarray(cls, ds: Dataset, assets: AssetObject) -> AssetObject: ...


class LinksExtension(Extension):
    @classmethod
    @abstractmethod
    def extend_links_from_xarray(cls, ds: Dataset, links: Links) -> Links: ...


class DatacubeExtension(ItemExtension):
    prefix: ClassVar[str] = "cube"
    schema_uri = "https://stac-extensions.github.io/datacube/v2.2.0/schema.json"
    dimensions: dict[str, Dimension]
    variables: RootModel[dict[str, Variable]]

    @staticmethod
    def as_dimension(dimension: DataArray) -> Dimension:
        match dimension.axis:
            case "X" | "Y" | "Z" as axis:
                diffs = dimension.diff(dimension.name)
                dimension_class = VerticalSpatialDimension if axis == "Z" else HorizontalSpatialDimension
                return dimension_class(
                    axis=axis,
                    unit=dimension.attrs.get("units", MISSING),
                    extent=(dimension.min().item(), dimension.max().item()),
                    step=diffs[0].item() if diffs.size > 1 and np.allclose(diffs, diffs[0]) else None,
                )
            case "T":
                return TemporalDimension(
                    extent=(
                        pd.Timestamp(dimension.min().item()).tz_localize("UTC").to_pydatetime(),
                        pd.Timestamp(dimension.max().item()).tz_localize("UTC").to_pydatetime(),
                    ),
                    step=xr.infer_freq(dimension),
                )
            case _:
                msg = f"Unable to classify dimension from {dimension}"
                raise ValueError(msg)

    @classmethod
    def extend_item_from_xarray(cls, ds: Dataset, item: Item) -> Item:
        self = cls(
            dimensions={ds.cf[axis].name: cls.as_dimension(ds.cf[axis]) for axis in ds.cf.axes},
            variables=RootModel(
                {
                    cast("str", v.name): Variable(
                        type="auxiliary" if v.name in ds.coords else "data",
                        description=ds[v.name].attrs.get("long_name", MISSING),
                        dimensions=cast("tuple[str]", v.dims),
                        unit=v.attrs.get("units", MISSING),
                        nodata=v.encoding.get("missing_value", MISSING),
                        data_type=get_stac_datatype(v),
                    )
                    for v in ds.data_vars.values()
                },
            ),
        )

        properties_model = cast("type[ItemProperties]", type(item).model_fields["properties"].annotation)
        property_fields = {name: (info.annotation, info) for name, info in properties_model.model_fields.items()}
        property_fields.update({name: (info.annotation, info) for name, info in cls.model_fields.items()})

        ExtendedPropertiesModel = create_model(  # noqa: N806  -- Represents a Class
            "ExtendedPropertiesModel",
            __base__=properties_model,
            __config__=None,
            __doc__=None,
            __module__=__name__,
            __validators__=None,
            __cls_kwargs__=None,
            __qualname__=None,
            **property_fields,
        )

        ExtendedItemModel = create_model(  # noqa: N806  -- Represents a Class
            "ExtendedItem",
            __base__=Item,
            properties=ExtendedPropertiesModel,
        )

        base_item = item.model_dump(by_alias=True, serialize_as_any=True)
        base_item["properties"] |= self.model_dump(by_alias=True, serialize_as_any=True)

        return ExtendedItemModel(**base_item)


class CFExtension(ItemExtension):
    prefix: ClassVar[str] = "cf"
    schema_uri = "https://stac-extensions.github.io/cf/v1.0.0/schema.json"

    standard_name: str | MISSING = MISSING
    cell_methods: Sequence[str | None] | str | MISSING = MISSING
    # Conflicts with fielda from Datacube
    # description: str | MISSING = MISSING
    # unit: str | MISSING = MISSING

    @classmethod
    def extend_item_from_xarray(cls, ds: Dataset, item: Item) -> Item:

        _, variable_model = get_args(
            type(item.properties).model_fields["variables"].annotation.model_fields["root"].annotation
        )

        ExtendedVariableModel = create_model(
            "ExtendedVariableModel",
            __base__=variable_model,
            __config__=None,
            __doc__=None,
            __module__=__name__,
            __validators__=None,
            __cls_kwargs__=None,
            __qualname__=None,
            **{name: (info.annotation, info) for name, info in cls.model_fields.items()},
        )

        ExtendedPropertiesModel = create_model(
            "ExtendedPropertiesModel",
            __base__=type(item.properties),
            **{"cube:variables": RootModel[dict[str, ExtendedVariableModel]]},
        )

        ExtendedItemModel = create_model(
            "ExtendedItem",
            __base__=Item,
            properties=ExtendedPropertiesModel,
        )

        extended_variables = {
            name: ExtendedVariableModel(
                **var.model_dump(by_alias=True, serialize_as_any=True),
                **cls(
                    standard_name=ds.data_vars[name].attrs.get("standard_name", MISSING),
                    cell_methods=ds.data_vars[name].attrs.get("cell_methods", MISSING),
                ).model_dump(by_alias=True, serialize_as_any=True),
            )
            for name, var in item.properties.variables.root.items()
        }
        item_dump = item.model_dump(by_alias=True, serialize_as_any=True)
        item_dump["properties"]["cube:variables"] = extended_variables

        return ExtendedItemModel(**item_dump)


class FileInfoExtension(AssetsExtension):
    prefix: ClassVar[str] = "file"
    schema_uri = "https://stac-extensions.github.io/file/v2.1.0/schema.json"

    size: int
    local_path: Path
    checksum: Multihash

    @classmethod
    def _extend_asset_model(cls, asset: Asset) -> type[Asset]:
        asset_fields = {name: (info.annotation, info) for name, info in type(asset).model_fields.items()}
        asset_fields.update({name: (info.annotation, info) for name, info in cls.model_fields.items()})
        return create_model(
            "ExtendedAssetModel",
            __base__=type(asset),
            __config__=None,
            __doc__=None,
            __module__=__name__,
            __validators__=None,
            __cls_kwargs__=None,
            __qualname__=None,
            **asset_fields,
        )

    @classmethod
    def extend_assets_from_xarray(cls, ds: Dataset, assets: AssetObject) -> AssetObject:

        for file_id, asset in assets.items():
            extended_asset_class = cls._extend_asset_model(asset)
            assets[file_id] = extended_asset_class(
                **asset.model_dump(by_alias=True, serialize_as_any=True),
                size=ds.coords["size"].sel(file=file_id).to_numpy().item(),  # pyright: ignore[reportCallIssue]  -- doesn't follow dynamically constructed class
                local_path=ds.coords["local_path"].sel(file=file_id).to_numpy().item(),  # pyright: ignore[reportCallIssue]  -- doesn't follow dynamically constructed class
                checksum=ds.coords["checksum"].sel(file=file_id).to_numpy().item(),  # pyright: ignore[reportCallIssue]  -- doesn't follow dynamically constructed class
            )

        return assets


class Asset(SPAsset):
    start_datetime: UtcDatetime | MISSING = MISSING
    end_datetime: UtcDatetime | MISSING = MISSING


class AlternateAsset(Asset):
    href: str


class AlternateAssetsExtension(AssetsExtension):
    prefix: ClassVar[str] = "alternate"
    schema_uri = "https://stac-extensions.github.io/alternate-assets/v1.2.0/schema.json"

    alternate: AlternateAssetObject | MISSING = Field(MISSING, alias="alternate")

    @classmethod
    def _extend_asset_model(cls, asset: Asset) -> type[Asset]:
        asset_fields = {name: (info.annotation, info) for name, info in type(asset).model_fields.items()}
        asset_fields.update({name: (info.annotation, info) for name, info in cls.model_fields.items()})
        return create_model(
            "ExtendedAssetModel",
            __base__=type(asset),
            __config__=None,
            __doc__=None,
            __module__=__name__,
            __validators__=None,
            __cls_kwargs__=None,
            __qualname__=None,
            **asset_fields,
        )

    @classmethod
    def extend_assets_from_xarray(cls, ds: Dataset, assets: AssetObject) -> AssetObject:
        from esgf.cli.commands.publish.mirror import get_mirrors

        for file_id, asset in assets.items():
            extended_asset_class = cls._extend_asset_model(asset)
            assets[file_id] = extended_asset_class(
                **asset.model_dump(by_alias=True, serialize_as_any=True),
                alternate=get_mirrors(ds, asset),
            )

        return assets


class ItemProperties(stac_pydantic.ItemProperties):
    # Basic
    title: str | MISSING = MISSING
    description: str | MISSING = MISSING
    # Date and Time
    datetime: UtcDatetime | MISSING | None = MISSING
    created: UtcDatetime | MISSING = MISSING
    updated: UtcDatetime | MISSING = MISSING
    # Date and Time Range
    start_datetime: UtcDatetime | MISSING = MISSING
    end_datetime: UtcDatetime | MISSING = MISSING
    # Licensing
    license: str | MISSING = MISSING
    # Provider
    providers: list[Provider] | MISSING = MISSING
    # Instrument
    platform: str | MISSING = MISSING
    instruments: list[str] | MISSING = MISSING
    constellation: str | MISSING = MISSING
    mission: str | MISSING = MISSING
    gsd: float | MISSING = Field(MISSING, gt=0)


class Item(stac_pydantic.Item):
    type: Literal["Feature"] = "Feature"
    bbox: BBox | None = None
    geometry: Geometry = Field(default_factory=lambda data: Polygon.from_bounds(*data["bbox"]))
    properties: ItemProperties
    assets: AssetObject

    @classmethod
    def _assets_from_xarray(cls, ds: Dataset) -> AssetObject:
        return {
            file_id: Asset(
                href=ds.coords["local_path"].sel(file=file_id).to_numpy().item().as_posix(),
                type=ds.coords["media_type"].sel(file=file_id).to_numpy().item(),
                title=file_id,
                roles=["metadata"],
                start_datetime=pd.Timestamp(ds.cf["T"].min().values).tz_localize("UTC").to_pydatetime(),
                end_datetime=pd.Timestamp(ds.cf["T"].max().values).tz_localize("UTC").to_pydatetime(),
            )
            for file_id in ds.file.to_numpy()
        }

    @classmethod
    def from_xarray(cls, ds: Dataset, **kwargs) -> Item:

        kwargs.setdefault("bbox", ds.rio.bounds())
        kwargs.setdefault("collection", ds.attrs.get("mip_era"))
        kwargs.setdefault("assets", cls._assets_from_xarray(ds))

        properties: dict = kwargs.get("properties", {})
        properties.setdefault(
            "start_datetime", pd.Timestamp(ds.cf["T"].min().values).tz_localize("UTC").to_pydatetime()
        )
        properties.setdefault("end_datetime", pd.Timestamp(ds.cf["T"].max().values).tz_localize("UTC").to_pydatetime())
        properties.setdefault("license", "CC-BY-4.0")
        properties.setdefault("title", ds.attrs.get("title"))
        properties.setdefault("created", ds.attrs.get("creation_date"))
        kwargs.setdefault("properties", properties)

        kwargs.setdefault("links", get_links(ds))

        self = cls(**kwargs)
        for ext_uri in kwargs.get("stac_extensions", []):
            if ext_class := EXTENSION_REGISTRY.get(ext_uri):
                if issubclass(ext_class, ItemExtension):
                    self = ext_class.extend_item_from_xarray(ds, self)
                if issubclass(ext_class, AssetsExtension):
                    self.assets = ext_class.extend_assets_from_xarray(ds, self.assets)
                if issubclass(ext_class, LinksExtension):
                    self.links = ext_class.extend_links_from_xarray(ds, self.links)
        return self.model_validate(self.model_dump(serialize_as_any=True))
