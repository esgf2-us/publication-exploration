> [!WARNING]
> this project is meant for rapid exploration and prototyping of new processes. It is **__NOT__** suitable for production use.

# Experiments

## Typed Xarray structures
**Root**: [./src/esgf/xarray]()

**Description**: We often know the datatypes of Xarray objects a priori, but there is no way to express that knowledge in a way that it accessible to type hinting tools. While the standard editor autocompletion and type safety checks are useful, the big advantage of this capability comes when interfacing with type-aware tools such as Pydantic or Cyclopts. The idea here is to use a variadic Generic wrapper class to be able to express this information in an ergonomic manner.

**Example**:
Imagine a dataset containing a single `tasmin` variable of type `np.float32` with Coordinates `time`; `lat`; `lon`; `lat_bnds`; `lon_bnds`; and `height`, and a single `time` Dimension.

To describe this dataset, import the DataArray shim (which is a drop-in replacement for the standard xarray.DataArray), numpy to represent the dtypes of the actual arrays, and the stdlib `TypedDict` to structure the data schema.

```python
from typing import TypedDict
import numpy as np
from esgf import xarray as xr
```

Next, we define a `TypedDict` to represent the actual variables. Each `field` of the `TypedDict` represents a variable array. It's type is the `DataArray` wrapper which has been extended to be generic. The types passed to the wrapper represent:
1. The `dtype` of the array
1. The Coordinates of the variable
1. The Dimensions of the variable
```python
class TASminVars(TypedDict):
    tasmin: xr.DataArray[np.float32, Any, Literal["time"], Literal["lat"], Literal["lon"]]
```

Next, we define a similar `TypedDict` to represent the dataset's Coordinates
```python
class TASminCoords(TypedDict):
    time: xr.DataArray[np.datetime64, None, Literal["time"]]
    lat: xr.DataArray[np.float64, None, Literal["lat"]]
    lon: xr.DataArray[np.float64, None, Literal["lon"]]
    lat_bnds: xr.DataArray[np.float64, None, Literal["lat"], Literal["bnds"]]
    lon_bnds: xr.DataArray[np.float64, None, Literal["lon"], Literal["bnds"]]
    height: xr.DataArray[np.float64, None, Literal["height"]]
```

# 2. User defines their specific Dataset schema
type WeatherDataset = Dataset[
    WeatherVars,
    WeatherCoords,
    Literal["time"], Literal["lat"], Literal["lon"]]
```
```python
>>> # 3. Operations remain perfectly typed
>>> ds = WeatherDataset(...)
>>> reveal_type(ds.data_vars)
WeatherVars
>>> reveal_type(ds * 2)
WeatherDataset
```


## CLI tools for ESGF related tasks
Root: [./src/esgf/cli]()

### Transfer
Root: [./src/esgf/cli/commands/transfer]()

### Publish
Root: [./src/esgf/cli/commands/publish]()