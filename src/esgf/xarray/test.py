from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from esgf import xarray as xr

if TYPE_CHECKING:
    import numpy as np


class TASminVars(TypedDict):
    tasmin: xr.DataArray[np.float32, Any, Literal["time"], Literal["lat"], Literal["lon"]]


class TASminCoords(TypedDict):
    time: xr.DataArray[np.datetime64, None, Literal["time"]]
    lat: xr.DataArray[np.float64, None, Literal["lat"]]
    lon: xr.DataArray[np.float64, None, Literal["lon"]]
    lat_bnds: xr.DataArray[np.float64, None, Literal["lat"], Literal["bnds"]]
    lon_bnds: xr.DataArray[np.float64, None, Literal["lon"], Literal["bnds"]]
    height: xr.DataArray[np.float64, None, Literal["height"]]


class TASminDimensions(TypedDict):
    time: xr.DataArray[np.datetime64, None, Literal["time"]]


type TASminDataset = xr.Dataset[TASminVars, TASminCoords, TASminDimensions]

ds = xr.open_mfdataset[TASminDataset](
    Path("../tests/fixtures/drs_dirs/CMIP6/ScenarioMIP/MRI/MRI-ESM2-0/ssp126/r1i1p1f1/Amon/tasmin/gn/v20191108").glob(
        "*"
    ),
    parallel=True,
    decode_cf=True,
    decode_times=True,
    decode_coords="all",
    decode_timedelta=True,
)
