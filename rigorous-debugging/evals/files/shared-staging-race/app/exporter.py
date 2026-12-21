import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor

SCRATCH = os.path.join(tempfile.gettempdir(), "exporter-scratch.txt")


def write_report(dest, rows):
    with open(SCRATCH, "w") as f:
        for row in rows:
            f.write(row + "\n")
    shutil.copyfile(SCRATCH, dest)


def export_all(out_dir, reports, workers=4):
    os.makedirs(out_dir, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(write_report, os.path.join(out_dir, name), rows) for name, rows in reports.items()]
        for fut in futures:
            fut.result()
