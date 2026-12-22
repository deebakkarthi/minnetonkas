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

from minnetonkas.claude import claude_path_get, _project_dir
# import minnetonkas.claude

PROGNAME = "minnetonkas"


@dataclass
class Benchmark:
    name: str
    path: pathlib.Path
    tmpdirname: pathlib.Path
    session_id: str


def main() -> int:
    # Do this first so that we don't have to worry about it anymore.
    os.environ.pop("ANTHROPIC_API_KEY", None)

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
    _ = parser.add_argument(
        "--model",
        help="MODEL to be used. Defaults to `haiku`",
        required=False,
        default="haiku",
        type=str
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

    for p in procs:
        p.wait()

    for p in procs:
        if p.returncode != 0:
            raise subprocess.CalledProcessError

    # Cleanup
    for b in benchmarks:
        # Move the jsonl file into cwd
        (_project_dir(b.tmpdirname) / f"{b.session_id}.jsonl").move_into(
            b.tmpdirname)

        # Copy over the files
        # dst should look like ./results/20261221T0753/sockit_owm
        shutil.copytree(b.tmpdirname, results_dir_root / b.name)

        # Cleanup because we used mkdtemp instead of TemporaryDirectory
        shutil.rmtree(b.tmpdirname)

        # cleanup ~/.claude/projects dir too
        shutil.rmtree(_project_dir(b.tmpdirname), ignore_errors=True)

    return 0
