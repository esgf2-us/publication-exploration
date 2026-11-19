import uuid

import cf_xarray  # noqa: F401 required to activate the .cf accessor for xarray
import rich
from prefect import task

import esgf.xarray as xr
from esgf.models import Item
from esgf.types import DatasetId, DSInfo, ProjectId
from esgf.utils import preserve_file_info

PROJECT_PID_PREFIX = {
    "cmip6": "21.14100",
    "cmip6plus": "21.14100",
    "input4mips": "21:14100",
    "cordex-cmip6": "21.14103",
    "mip-drs7": "21.14107",
}


@task
def get_citation(project_id: ProjectId, dataset_id: DatasetId):
    ds_uuid = uuid.uuid3(uuid.NAMESPACE_URL, dataset_id)
    return f"hdl:{PROJECT_PID_PREFIX[project_id]}/{ds_uuid}"


@task
def publish_to_stac(record: Item):
    rich.print("published record to stac")


@task
def generate_dataset_stac_record(ds_info: DSInfo):

    ds = xr.open_mfdataset(
        ds_info["ds_path"].glob("*.nc"),
        preprocess=lambda ds: preserve_file_info(ds, ds_info),
        parallel=True,
        decode_cf=True,
        decode_times=True,
        decode_coords="all",
        decode_timedelta=True,
        engine="h5netcdf",
    )

    rich.print_json(
        Item.from_xarray(
            ds,
            id=ds_info["id"],
            stac_extensions=[
                "https://stac-extensions.github.io/alternate-assets/v1.2.0/schema.json",
                "https://stac-extensions.github.io/file/v2.1.0/schema.json",
                "https://stac-extensions.github.io/datacube/v2.2.0/schema.json",
                "https://stac-extensions.github.io/cf/v1.0.0/schema.json",
            ],
        ).model_dump_json(serialize_as_any=True, exclude_unset=False),
    )
