import fsspec
from cyclopts import App

app = App()


@app.default
def transfer(source: str, destination: str) -> None:
    """Copy the `source` to the `destination`.

    Parameters
    ----------
    source: Path
        fsspec URL to be copied to DESTINATION.
    destination: Path
        fsspec URL to which SOURCE will be copied.
    """
    # log = get_run_logger()
    # log.setLevel(logging.DEBUG)

    fs = fsspec.filesystem("generic")
    fs.cp(source, destination)


if __name__ == "__main__":
    app()
