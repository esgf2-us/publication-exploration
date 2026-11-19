import logging
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import Annotated

import esgvoc.api as ev
from cyclopts import App, Parameter
from cyclopts.types import ResolvedExistingPath
from esgvoc.apps.drs.generator import DrsGenerator
from esgvoc.apps.drs.validator import DrsType, DrsValidator
from prefect import flow, get_run_logger, task, unmapped

from esgf.cli.commands.publish.flows import generate_dataset_stac_record
from esgf.types import DatasetId, DSInfo, ProjectId

KNOWN_PROJECT_IDS = ev.get_all_projects()
KNOWN_PROJECTS: list[ev.ProjectSpecs] = [ev.get_project(project_id) for project_id in ev.get_all_projects()]

app = App()


@Parameter(name="*")
@dataclass
class PublisherArgs:
    """Arguments that affect the publication process."""

    # data_roots: Sequence[Path]

    # globus: UUID4

    # json_file: Path
    # "Load attributes from a JSON file in .json form. The attributes will override any found in the DRS structure or global attributes."

    # stac_api: Url
    # "URL of the STAC Discovery service to use."

    dry_run: bool = False
    "Dry run publishing. Scans data but does not interface with index APIs."

    save_stac: Path | None = None
    "If specified, save generated STAC Item json to the given path."

    pid_test_only: bool = False
    "PID registration will run in 'test' mode. Use this mode unless you are performing 'production' publications."

    unsafely_disable_certificate_verication: bool = False
    "Do not verify certificates when publishing. This is dangerous."

    auth: bool = False

    non_nc: bool = False

    disable_citation: bool = False

    disable_further_info: bool = False

    diable_qaqc: bool = False

    user_project_config: dict | None = None


@task
def find_possible_drs_roots_from_path(directory: Path, project_ids: list[ProjectId]) -> list[Path]:
    """Walk up the given directroy tree and return the first parent directory recognized as a project directory.

    Parameters
    ----------
    dir: Path
        The path in which to begin searching for a project root

    Examples:
    --------
        >>> directory = Path("/home/my_user/esgf/CMIP6Plus/CMIP/NCC/MIROC6/amip/r2i2p1f2/ACmon/od550aer/gn/v20190923")
        PosixPath("/home/my_user/esgf/CMIP6Plus")
    """
    log = get_run_logger()
    log.setLevel(logging.DEBUG)
    known_project_drs_roots = [
        spec.drs_name
        for project_id in project_ids
        for spec in ev.get_all_terms_in_collection(
            project_id,
            ev.get_project(project_id).drs_specs[DrsType.DIRECTORY].parts[0].source_collection,
        )
    ]

    log.debug(f"Searching {directory} for known DRS roots {known_project_drs_roots}")
    possible_roots = []
    for index, part in enumerate(directory.parts):
        if part in known_project_drs_roots:
            possible_root = Path(*directory.parts[:index])
            log.debug("Identified %s as potential DRS root", possible_root)
            possible_roots.append(possible_root)

    if not possible_roots:
        msg = f"Unable to identify DRS root for {directory} from known roots {known_project_drs_roots}"
        raise ValueError(msg)

    return possible_roots


@task
def ds_info_from_path(data_path: ResolvedExistingPath, project_ids: list[ProjectId]) -> DSInfo:
    possible_roots = find_possible_drs_roots_from_path(data_path, project_ids)
    project_validators = [DrsValidator(project_id) for project_id in project_ids]
    failed_validation_reports = []
    for root in possible_roots:
        tree = data_path.relative_to(root)
        for validator in project_validators:
            report = validator.validate_directory(tree.as_posix())
            if report.validated:
                ds_id_report = DrsGenerator(report.project_id).generate_dataset_id_from_mapping(report.mapping_used)
                return {
                    "id": ds_id_report.generated_drs_expression,
                    "drs_root": data_path.parents[len(tree.parts) - 1],
                    "drs_tree": tree,
                    "ds_path": data_path,
                }
            failed_validation_reports.append(report)
    msg = f"Unable to validate DRS root for {data_path} -- failed validation reports: {failed_validation_reports}"
    raise ValueError(msg)


@task
def validate_filename(data_file_path: Path, project_validator: DrsValidator):
    report = project_validator.validate_file_name(data_file_path.name)
    if report.validated:
        return report

    msg = f"Unable to validate filename {data_file_path.name} -- failed validation reports: {report}"
    raise ValueError(msg)


@task
def lookup_publication_flow(project_id: ProjectId) -> Callable[[ProjectId, DatasetId, ResolvedExistingPath], None]:
    publication_flows = entry_points(group="esgf.publish.flows")
    return publication_flows[project_id].load()


@task
def dispatch_publication_flow(
    project_id: ProjectId, dataset_id: DatasetId, dataset_directory: ResolvedExistingPath
) -> None:
    known_publication_flows = entry_points(group="esgf.publish.flows")
    project_publication_flow = known_publication_flows[project_id].load()
    project_publication_flow(project_id, dataset_id, dataset_directory)


@app.default
@flow(log_prints=True)
def publish(
    data_dirs: list[ResolvedExistingPath],
    project_ids: Annotated[list[ProjectId], Parameter(choices=KNOWN_PROJECT_IDS)] = KNOWN_PROJECT_IDS,
) -> None:
    """Given one or more paths, validate and publish data to ESGF.

    Parameters
    ----------
    data_dirs: list[Path]
        One or more directories to publish. Directory structure must follow a known DRS.
    project_ids: list[str]
        Restrict validation to the given project ids. Given project_id's must be available in esgvoc.
        Defaults to all installed projects.
    """
    log = get_run_logger()
    log.setLevel(logging.DEBUG)

    dataset_dirs = [
        directory for candidate_path in data_dirs for directory, subdirs, _ in candidate_path.walk() if not subdirs
    ]

    ds_info_futures = ds_info_from_path.map(dataset_dirs, unmapped(project_ids))
    dataset_publication_futures = generate_dataset_stac_record.map(ds_info_futures)


if __name__ == "__main__":
    app()
