from ._DataArray import DataArray
from ._Dataset import Dataset

__all__ = ["DataArray", "Dataset"]

from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
)

import xarray as xr

# ==========================================
# 1. Type Variables & Function Interface
# ==========================================


if TYPE_CHECKING:

    class open_mfdataset[DatasetSpec]:
        __doc__ = xr.open_mfdataset.__doc__

        def __new__(
            cls,
            paths: str | list[str] | Any,
            chunks: Any = None,
            concat_dim: Any = None,
            compat: Literal["identical", "equals", "broadcast_equals", "no_conflicts", "override"] = "no_conflicts",
            preprocess: Any = None,
            engine: str | None = None,
            data_vars: Literal["all", "minimal", "different"] | list[str] = "all",
            coords: Literal["all", "minimal", "different"] | list[str] = "different",
            combine: Literal["by_coords", "nested"] = "by_coords",
            parallel: bool = False,  # ruff:ignore [FBT001,FBT002] -- matching upstream
            join: Literal["outer", "inner", "left", "right", "exact", "override"] = "outer",
            attrs_file: Any = None,
            combine_attrs: Literal["drop", "identical", "no_conflicts", "drop_conflicts", "override"] = "override",
            **kwargs: Any,
        ) -> DatasetSpec: ...

        """Typed shim for specifying the data types of the returned Dataset.

        Example:
            from typing import TypedDict, Any, Literal
            import numpy as np
            import esgf.xarray as xr

            # 1. Define Data Variables
            class TASminVars(TypedDict):
                # tasmin (time, lat, lon) float32
                tasmin: xr.DataArray[np.float32, Any, Literal["time"], Literal["lat"], Literal["lon"]]

            # 2. Define Coordinates
            class TASminCoords(TypedDict):
                # * time (time) datetime64[ns]
                time: xr.DataArray[np.datetime64, None, Literal["time"]]

                # * lat (lat) float64
                lat: xr.DataArray[np.float64, None, Literal["lat"]]

                # * lon (lon) float64
                lon: xr.DataArray[np.float64, None, Literal["lon"]]

                # time_bnds (time, bnds) datetime64[ns]
                time_bnds: xr.DataArray[np.datetime64, None, Literal["time"], Literal["bnds"]]

                # lat_bnds (lat, bnds) float64
                lat_bnds: xr.DataArray[np.float64, None, Literal["lat"], Literal["bnds"]]

                # lon_bnds (lon, bnds) float64
                lon_bnds: xr.DataArray[np.float64, None, Literal["lon"], Literal["bnds"]]

                # height float64 (Scalar coordinate, so no dimension Literals are passed)
                height: xr.DataArray[np.float64, None]

            # 3. Define the full Dataset schema
            # We pass the unpacked dimensions (time, lat, lon, bnds) directly as the variadic generics
            type TASminDataset = xr.Dataset[
                TASminVars,
                TASminCoords,
                Literal["time"], Literal["lat"], Literal["lon"], Literal["bnds"]
            ]

            # 4. Open the dataset with explicit type binding
            ds = xr.open_mfdataset[TASminDataset](
                paths="path/to/scenarioMIP_tasmin_*.nc", # specific paths here
                parallel=True,
                decode_cf=True,
                decode_times=True,
                decode_coords="all"
            )
        """

else:
    # ==========================================
    # 2. Runtime Generic Execution Engine
    # ==========================================

    class _GenericFuncWrapper:
        """Runtime wrapper allowing generic subscripting syntax on xarray IO functions."""

        def __init__(self, func):
            self._func = func

        def __getitem__(self, item):
            # Erases generic parameters at runtime without raising a TypeError
            return self

        def __call__(self, *args, **kwargs):
            # Forwards execution directly to the underlying xarray function
            return self._func(*args, **kwargs)

    open_mfdataset = _GenericFuncWrapper(xr.open_mfdataset)
