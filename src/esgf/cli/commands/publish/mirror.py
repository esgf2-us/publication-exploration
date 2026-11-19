from importlib.metadata import entry_points

from prefect import task
from prefect.futures import PrefectFuture, as_completed
from xarray import Dataset

from esgf.cli.commands.publish.file_publish import send_via_globus
from esgf.models import AlternateAsset, Asset
from esgf.types import AlternateAssetObject


@task
def generate_globus_asset(ds: Dataset, asset: Asset) -> AlternateAssetObject:
    return {
        "globus-ORNL": AlternateAsset(
            href=send_via_globus(asset.href).as_uri(),
            roles=["data"],
        ),
    }


@task
def get_mirrors(ds: Dataset, asset: Asset) -> AlternateAssetObject:
    mirror_futures: list[PrefectFuture[AlternateAssetObject]] = [
        task(ep.load()).submit(ds, asset) for ep in entry_points(group="esgf.mirror")
    ]
    return {name: alternate for result in as_completed(mirror_futures) for name, alternate in result.result().items()}
