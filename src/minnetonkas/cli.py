from dataclasses import dataclass
import argparse
import datetime
import os
import pathlib
import shutil
import sys
import tempfile
import uuid
import subprocess

from minnetonkas.claude import claude_path_get, project_dir
import minnetonkas.result

PROGNAME = "minnetonkas"


@dataclass
class Benchmark:
    name: str
    path: pathlib.Path
    tmpdirname: pathlib.Path
    session_id: str


def bench_handler(args):
    benchmark_path = pathlib.Path(args.benchmark)
    prompt_path = pathlib.Path(args.prompt)

    if not benchmark_path.is_dir():
        print(f"{PROGNAME}: {benchmark_path} doesn't exist", file=sys.stderr)
        return 1

    if not prompt_path.is_file():
        print(f"{PROGNAME}: Couldn't read {prompt_path}", file=sys.stderr)
        return 1

    # This is common to all the benchmark
    results_dir_root = pathlib.Path("./results") / str(
        datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    )
    if not results_dir_root.is_dir():
        results_dir_root.mkdir(parents=True)

    # A `benchmark` is a folder containing a `.f` file
    # This allows us to pass in both a single benchmark or a dir of benchmarks
    # b represents the <design>.f files
    # To get <design> we need to use b.stem
    benchmarks = [Benchmark(name=b.stem, path=b.parent,
                            tmpdirname=pathlib.Path(
                                tempfile.mkdtemp(prefix=f"{PROGNAME}-")),
                            session_id=str(uuid.uuid4())
                            )
                  for b in benchmark_path.rglob("*.f")]

    # Init
    for b in benchmarks:
        # Pass in dirs_exist_ok because dst was created during init and
        # will always exist
        _ = shutil.copytree(b.path, b.tmpdirname, dirs_exist_ok=True)

        # Copy over the prompt
        # Using shutil.copy() because both are os.PathLike objs
        shutil.copy(prompt_path, (b.tmpdirname / "PROMPT.md"))

    procs = [subprocess.Popen(args=[claude_path_get(),
                                    # Don't read ~/.claude
                                    "--setting-sources",
                                    "project,local",
                                    # Don't use any MCP servers
                                    "--strict-mcp-config",
                                    "--mcp-config",
                                    "",
                                    # To view the realtime output
                                    "--output-format",
                                    "stream-json",
                                    "--verbose",
                                    "--include-partial-messages",
                                    "--print",
                                    "Read @PROMPT.md and proceed",
                                    "--session-id",
                                    b.session_id,
                                    "--dangerously-skip-permissions",
                                    "--model",
                                    args.model,
                                    ],
                              text=True,
                              bufsize=1,
                              stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,
                              cwd=b.tmpdirname,
                              ) for b in benchmarks]

    proc_status(procs=procs, labels=[b.name for b in benchmarks])

    # Cleanup
    # Do cleanup regardless of the error code
    for b in benchmarks:
        # Move the jsonl file into cwd
        (project_dir(b.tmpdirname) / f"{b.session_id}.jsonl").move_into(
            b.tmpdirname)

        # Copy over the files
        # dst should look like ./results/20261221T0753/sockit_owm
        shutil.copytree(b.tmpdirname, results_dir_root / b.name)

        # Cleanup because we used mkdtemp instead of TemporaryDirectory
        shutil.rmtree(b.tmpdirname)

        # cleanup ~/.claude/projects dir too
        shutil.rmtree(project_dir(b.tmpdirname), ignore_errors=True)

    ret = 0
    for idx, p in enumerate(procs):
        if p.returncode != 0:
            ret = 1
            print(f"{PROGNAME}: {benchmarks[idx].name} exited with non-zero error code",
                  file=sys.stderr)
    return ret


def proc_status(procs: list[subprocess.Popen], labels: list[str]):
    longest_name = max([len(l) for l in labels])
    status = [False] * len(procs)
    done_nr = 0
    curr = 0
    while done_nr != len(procs):
        if status[curr]:
            curr = (curr + 1) % len(procs)
        else:
            try:
                procs[curr].wait(timeout=10)
            except subprocess.TimeoutExpired:
                # Check the next process
                curr = (curr + 1) % len(procs)
            else:
                done_nr += 1
                status[curr] = True
        for l, s in zip(labels, status):
            print(f"\x1b[2K{l:{longest_name}}\t{'Done' if s else 'Running'}")
        # Move back up to the start
        print(f"\033[{len(procs)}A", end="")
    # Move down all the lines
    print("\n"*len(procs), end="")
    return


def jg_handler(args):
    # Result dir wasn't provided and default path doesn't have any results
    if args.result_dir is None:
        print(f"{PROGNAME}: ./results is empty", file=sys.stderr)
        sys.exit(1)

    result_dir = pathlib.Path(args.result_dir)

    if not result_dir.is_dir():
        print(f"{PROGNAME}: {str(result_dir)} couldn't be accessed.",
              file=sys.stderr)
        sys.exit(1)

    designs = list(result_dir.iterdir())

    procs = [subprocess.Popen(args=[shutil.which("jg"), "-batch", "./fpv.tcl"],
                              cwd=design,
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.STDOUT,)
             for design in designs]
    proc_status(procs=procs, labels=[d.name for d in designs])

    ret = 0
    for idx, p in enumerate(procs):
        if p.returncode != 0:
            ret = 1
            print(f"{PROGNAME}: Jasper exited with non-zero return code for {designs[idx]}",
                  file=sys.stderr)
    return ret


def results_handler(args):
    print(args)
    return


def main() -> int:
    # Do this first so that we don't have to worry about it anymore.
    os.environ.pop("ANTHROPIC_API_KEY", None)

    parser = argparse.ArgumentParser(
        prog=PROGNAME,
        description="SystemVerilog Assertion generation benchmark for\
                    agents",
    )
    subparsers = parser.add_subparsers(title="minnetonkas commands",
                                       dest="command")

    # Parsers for different subcommands
    parser_bench = subparsers.add_parser("bench", help="Run benchmarks")
    parser_jg = subparsers.add_parser("jg",
                                      help="Run JasperGold on a result dir")
    parser_results = subparsers.add_parser("results", help="Summarize results")

    # Benchmark subcommand
    _ = parser_bench.add_argument(
        "--benchmark",
        help="DIR containing benchmarks. Each design should be placed\
                  under a separate folder under DIR. Defaults to ./bench",
        required=False,
        default="./bench",
    )
    _ = parser_bench.add_argument(
        "--prompt",
        help="Prompt path. Defaults to ./prompts/DEFAULT.md",
        required=False,
        default="./prompts/DEFAULT.md",
    )
    _ = parser_bench.add_argument(
        "--model",
        help="MODEL to be used. Defaults to `haiku`",
        required=False,
        default="haiku",
        type=str
    )
    _ = parser_bench.add_argument("-v", "--verbose", action="store_true")

    # Jasper subcommands
    _ = parser_jg.add_argument("result_dir", type=str,
                               metavar="RESULT_DIR",
                               help="Path to a results dir. Defaults to ./results/<most recent>",
                               nargs="?", default=minnetonkas.result.most_recent())

    # Results subcommands
    _ = parser_results.add_argument("result_dir", type=str,
                                    metavar="RESULT_DIR",
                                    help="Path to a results dir. Defaults to ./results/<most recent>",
                                    nargs="?", default=minnetonkas.result.most_recent())

    args = parser.parse_args()

    ret = 0
    match args.command:
        case "bench":
            ret = bench_handler(args)
        case "jg":
            ret = jg_handler(args)
        case "results":
            ret = results_handler(args)

    return ret
