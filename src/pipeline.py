"""One command runs everything:  python src/pipeline.py  (add --offline to forbid downloads)."""
import argparse

import cleaning
import discovery
import ingestion
import integration
import publishing
import transformation
import validation
from http_cache import Fetcher
from utils import ROOT, load_config, log, setup_logging

STAGES = ["scrape", "clean", "lookup", "integrate", "transform", "validate", "publish"]


def run_stage(name, cfg, fetcher, limit=None):
    log.info("stage: %s", name)
    if name == "scrape":
        discovery.run(cfg, fetcher, limit)
    elif name == "lookup":
        ingestion.run(cfg, fetcher, limit)
    else:
        {"clean": cleaning, "integrate": integration, "transform": transformation,
         "validate": validation, "publish": publishing}[name].run(cfg)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use only saved raw data")
    parser.add_argument("--stage", choices=STAGES, help="run one stage from saved data")
    parser.add_argument("--download-sample", type=int, metavar="N",
                        help="show the download step on N items, saved under data/sample")
    args = parser.parse_args(argv)
    if args.download_sample is not None and (
            args.download_sample < 1 or args.offline or args.stage):
        parser.error("--download-sample needs N >= 1 and no other options")
    cfg = load_config()
    setup_logging(cfg["paths"]["log"])
    if args.download_sample:
        for key in ("raw", "interim", "rejected"):
            cfg["paths"][key] = ROOT / "data" / "sample" / key
        fetcher = Fetcher(cfg)
        for name in ("scrape", "clean", "lookup"):
            run_stage(name, cfg, fetcher, args.download_sample)
        return
    fetcher = Fetcher(cfg, offline=args.offline)
    fetcher.verify()
    for name in [args.stage] if args.stage else STAGES:
        run_stage(name, cfg, fetcher)
    log.info("done")


if __name__ == "__main__":
    main()
