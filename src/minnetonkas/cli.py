import argparse
import sys
import pathlib

PROGNAME="minnetonkas"

def main() -> int:
    parser = argparse.ArgumentParser(prog=PROGNAME,
            description="SystemVerilog Assertion generation benchmark for\
                    agents")
    _ = parser.add_argument("-p", "--path",
            help="Benchmark path. Defaults to ./bench", 
            required=False,
            default="./bench")
    args = parser.parse_args()

    benchmark_path = pathlib.Path(args.path)

    if not benchmark_path.is_dir():
        print(f"{PROGNAME}: {benchmark_path} doesn't exist")
    

    for bench in benchmark_path.iterdir():
        print(bench)

    return 0
