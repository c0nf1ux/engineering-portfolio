"""Download the public domain Austin Animal Center files into the data folder."""

import shutil
import urllib.request

from _common import DATA, run

SOURCE = "https://data.austintexas.gov/api/views/{}/rows.csv?accessType=DOWNLOAD"
FILES = {"outcomes.csv": "9t4d-g238", "intakes.csv": "wter-evkm"}


def main() -> None:
    DATA.mkdir(exist_ok=True)
    for name, dataset in FILES.items():
        request = urllib.request.Request(SOURCE.format(dataset), headers={"User-Agent": "grazioso-coursework"})
        partial = DATA / f"{name}.part"
        with urllib.request.urlopen(request, timeout=300) as response, open(partial, "wb") as target:
            shutil.copyfileobj(response, target)
        partial.replace(DATA / name)
        with open(DATA / name, "rb") as saved:
            print(f"{name}: {sum(1 for _ in saved) - 1} rows")


if __name__ == "__main__":
    run(main)
