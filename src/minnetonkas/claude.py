import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import uuid


def _sanitize_path(path: str) -> str:
    """
    Path sanitization logic from
    claude-code:src/utils/sessionStoragePortable.ts:311

    Arguements
    ----------
    path: str
        Taking input as a str because the output is also a str
        It is not a path. It could be made to be a path

    Returns
    -------
    str
        Sanitized path
    """

    # TODO(dbk): there is additional logic in claude's source code to handle
    # paths larger than 200 (Most file system's limit is 256)
    # It truncates the sanitized string to 200 chars and appends a 36 char hash
    # of the path
    # It either uses bun.Hash (WyHash) or a SimpleHash() function that it
    # defines itself.
    # I'm assuming that most claude code instances would support hashing and
    # hence WyHash is the most likely used.
    # To use WyHash in python I would have to add an extra package which is not
    # worth the hassle. So, just don't have long ass names and you will be fine
    return re.sub(pattern=r"[^a-zA-Z0-9]", string=path, repl="-")


def _project_dir(path) -> pathlib.Path:
    """
    Returns the path of claude's project folder

    Arguements
    ----------
    path: str | os.Pathlike
        The path of the CWD that claude was spanned in
        Anything that pathlib.Path() would take as an argument works here

    Returns
    -------
    pathlib.Path
        The path to the project folder
    """
    # Use the resolved path (just like claude does)
    # Particularly important in macOS where `mktemp` returns a
    # `/var/folders/T` which is actually `/private/var/folders/T`
    path = pathlib.Path(path).resolve()
    return (
        pathlib.Path.home()
        / ".claude"
        / "projects"
        / _sanitize_path(str(path))
    )


def run(args: list[str], **kwargs) -> None:
    """
    Wrapper around subprocess.run()
    Right now its only use is to remove the ANTHROPIC_API_KEY env var
    In the future, there may be other operations that should be performed.

    Arguments
    ---------
    args: list[str]
        cmdline args
    **kwargs: dict
        Keyword arguments for subprocess.run()

    Returns
    -------
    None
    """
    os.environ.pop("ANTHROPIC_API_KEY", None)
    with subprocess.Popen(
        [
            claude_path_get(),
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
        ]
        + args,
        # To view the realtime output
        text=True,
        # Line buffer the output. I believe claude already
        # line buffers i.e it splits out line by line
        # internally, you will not get chunks that require
        # manually '\n' searching. Setting this on just
        # to be safe. This way when you use `iter()` over it
        # you get neat lines.
        bufsize=1,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        **kwargs,
    ) as proc:
        in_thinking = False
        in_tool = False

        for line in proc.stdout:
            msg = json.loads(line)
            if msg["type"] == "stream_event":
                event = msg["event"]

                match event.get("type"):
                    case "content_block_start":
                        content_block = event.get("content_block")
                        match content_block.get("type"):
                            case "thinking" | "redacted_thinking" :
                                in_thinking = True
                            case "tool_use":
                                in_tool = True
                                print(f"Tool Use {content_block.get('name')}",
                                        flush=True)
                    case "content_block_delta":
                        delta = event.get("delta", {})
                        match delta.get("type"):
                            case "text_delta":
                                print(delta.get("text", ""), end="", flush=True)
                            case "thinking_delta":
                                print(f"\rThinking", end="", flush=True)
                            case "input_json_delta":
                                print(delta.get("partial_json"), end="",
                                        flush=True)
                    case "content_block_stop":
                        # We don't really get the type of stop in
                        # ContentBlockStop. That is why we have to keep track
                        # of which block we are in ourselves.
                        if in_tool:
                            in_tool = False
                        if in_thinking:
                            in_thinking = False

                        # We have to print a new line for all the blocks
                        print(f"\n{'-'*80}", flush=True)

    # Explicitly wait here
    proc.wait()

    # Claude may not output a newline at the end
    print()
    return


def is_logged_in() -> bool:
    """
    The actual logged in status of claude. Tests it with a sample message
    to be sure.
    """
    if run(["auth", "status"], capture_output=True, text=True).returncode == 1:
        return False
    return (
        _simple_complete("Say 'POTATO' and only 'POTATO'").strip() == "POTATO"
    )


def claude_path_get():
    """
    I don't know if this is actually necessary.
    But if you don't raise an exception from shutil.which(), then you would
    be passing `None` to subprocess.run() which would result in a
    FileNotFoundError but with `None` as the filename. When you are calling
    subprocess.run()  with different commands it is useful to know which
    command is missing. Hence the existence of this despite paining my soul
    to use exceptions.
    """
    ret = shutil.which("claude")
    if ret is None:
        raise FileNotFoundError("claude is not in $PATH")
    else:
        return ret


def _simple_complete(user_prompt: str, model="haiku") -> str:
    """
    A simple prompt-in-text-out function

    Parameters
    ----------
    user_prompt: str

    Returns
    -------
    str
        As we invoke subprocess.run() with text=True, the stdout attribute
        should be `not None`. Hence we should always have a valid str
    """
    # We don't check for login here.
    # The is_logged_in() function itself uses this to check if we are logged
    # in. Hence don't use it else where. A general rule of thumb would be
    # to assume that `_*()` functions don't check for login.
    # All the publically exposed functions should check for login
    return run(
        [
            "--no-session-persistence",  # We don't need the jsonl file
            "--print",
            user_prompt,
            # Empty system prompt. This doesn't prevent the
            # <system_reminder> prompts from being injected.
            "--system-prompt",
            "",
            "--tools",  # Don't allow any tools
            "",
            # Disable skills and commands
            "--disable-slash-commands",
            # Disable WebFetch, built-in tools for running
            # commands
            "--restricted",
            "--safe-mode",  # Disables all customizations
            "--model",
            model,  # Use haiku by default
        ],
        capture_output=True,
        text=True,
    ).stdout


def agent(
    user_prompt: str,
    model: str = "haiku",
    cwd: os.PathLike = None,
    verbose: bool = False,
) -> pathlib.Path:
    """
    Run claude in agentic mode with the given prompt. Returns the path of
    the workspace used.
    """

    # TODO(dbk):
    # I want claude to not touch things outside $PWD but the following
    # settings also block the usage of python. I understand why they
    # do that - you can write to python script to circumvent the blocked
    # Read/Write tools.
    #
    # This has to be fixed. Right now we are just gonna allow R/W and
    # hope that claude follows instructions.
    SETTINGS_JSON = {
            #"permissions": {
            #    "blockReadsOutsideWorkingDirectories": True,
            #    "blockWritesOutsideWorkingDirectories": True,
            #}
            }

    # Cleanup the dir yourself
    if not cwd:
        cwd = pathlib.Path(tempfile.mkdtemp(prefix="minnetonkas-"))
    else:
        cwd = pathlib.Path(cwd)

    (cwd / ".claude").mkdir()
    (cwd / ".claude" / "settings.json").touch()

    with open(pathlib.Path(cwd) / ".claude" / "settings.json", "w") as f:
        json.dump(obj=SETTINGS_JSON, fp=f)

    session_id = str(uuid.uuid4())

    run(
        [
            "--print",
            user_prompt,
            "--session-id",
            session_id,
            "--dangerously-skip-permissions",
            "--model",
            model,
        ],
        cwd=cwd,
    )

    # Move the jsonl file into cwd
    (_project_dir(cwd) / f"{session_id}.jsonl").move_into(cwd)

    # cleanup ~/.claude/projects dir too
    shutil.rmtree(_project_dir(cwd), ignore_errors=True)

    return cwd
