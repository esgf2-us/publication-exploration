from importlib.metadata import entry_points

import rich
import virtualizarr as vz
from obstore.store import LocalStore
from prefect import task
from prefect.futures import PrefectFuture, as_completed
from stac_pydantic.links import Link, Links
from upath import UPath
from virtualizarr.parsers import HDFParser
from virtualizarr.registry import ObjectStoreRegistry
from xarray import Dataset

from esgf.cli.commands.publish.file_publish import publish_to_https


@task
def get_links(ds: Dataset) -> "Links":
    link_futures: list[PrefectFuture["Links"]] = [
        task(ep.load()).submit(ds) for ep in entry_points(group="esgf.link_provider")
    ]
    return Links(link for future in as_completed(link_futures) for link in future.result().root)


@task
def build_kerchunk_link(ds: Dataset) -> "Links":

    kerchunk_path = generate_kerchunk_manifest(ds)

    return Links(
        [
            Link(
                rel="store",
                href=publish_to_https(kerchunk_path).as_uri(),
                type="application/vnd.zarr+kerchunk",
                title="Kerchunk Manifest",
            ),
        ],
    )


def localize_path(ds_path: UPath, ds: Dataset) -> str:
    drs_root_index = ds_path.parts.index(ds.mip_era)
    drs_path = UPath(*ds_path.parts[drs_root_index:])
    return f"https://{{{{ provider_base_url }}}}/{drs_path}"


@task
def generate_kerchunk_manifest(ds: Dataset) -> UPath:
    with vz.open_virtual_mfdataset(
        ds.tasmin.encoding["source"],
        registry=ObjectStoreRegistry[LocalStore]({"file://": LocalStore()}),
        parser=HDFParser(),
        decode_times=True,
    ) as vds:
        vds.vz.rename_paths(lambda file_path: localize_path(UPath(file_path), ds))
        kerchunk_path = UPath(ds.tasmin.encoding["source"]).with_suffix(".json")
        rich.print(f"Generating kerchunk manifest at {kerchunk_path}")
        vds.vz.to_kerchunk(kerchunk_path, format="json")
        return kerchunk_path
