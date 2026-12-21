import argparse
import datetime
import pathlib
import shutil
import sys
import tempfile

import minnetonkas.claude

PROGNAME = "minnetonkas"


def main() -> int:
    parser = argparse.ArgumentParser(
        prog=PROGNAME,
        description="SystemVerilog Assertion generation benchmark for\
                    agents",
    )

    _ = parser.add_argument(
        "--benchmark",
        help="DIR containing benchmarks. Each design should be placed\
                  under a separate folder under DIR. Defaults to ./bench",
        required=False,
        default="./bench",
    )
    _ = parser.add_argument(
        "--prompt",
        help="Prompt path. Defaults to ./prompts/DEFAULT.md",
        required=False,
        default="./prompts/DEFAULT.md",
    )
    _ = parser.add_argument("-v", "--verbose", action="store_true")

    args = parser.parse_args()

    benchmark_path = pathlib.Path(args.benchmark)
    prompt_path = pathlib.Path(args.prompt)

    if not benchmark_path.is_dir():
        print(f"{PROGNAME}: {benchmark_path} doesn't exist", file=sys.stderr)
        return 1

    if not prompt_path.is_file():
        print(f"{PROGNAME}: Couldn't read {prompt_path}", file=sys.stderr)
        return 1

    # A `benchmark` is a folder containing a `.f` file
    # This allows us to pass in both a single benchmark or a dir of benchmarks
    benchmarks = [b.parent for b in benchmark_path.rglob("*.f")]

    results_dir_root = pathlib.Path("./results") / str(
        datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    )
    if not results_dir_root.is_dir():
        results_dir_root.mkdir(parents=True)

    for benchmark in benchmarks:
        tmpdirname: str = tempfile.mkdtemp(prefix=f"{PROGNAME}-")

        # Pass in dirs_exist_ok because dst is created above and will always
        # exist
        _ = shutil.copytree(benchmark, tmpdirname, dirs_exist_ok=True)

        # Copy over the prompt
        # Using shutil.copy() because both are os.PathLike objs
        shutil.copy(prompt_path, (pathlib.Path(tmpdirname) / "PROMPT.md"))

        minnetonkas.claude.agent(
            user_prompt="Read PROMPT.md and proceed",
            cwd=tmpdirname,
            verbose=args.verbose,
        )

        # Copy over the files
        # dst should look like ./results/20261221T0753/sockit_owm
        shutil.copytree(tmpdirname, results_dir_root / benchmark.name )

        # Cleanup because we used mkdtemp instead of TemporaryDirectory
        shutil.rmtree(tmpdirname)
    return 0
