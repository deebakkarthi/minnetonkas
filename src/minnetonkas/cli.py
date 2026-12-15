import argparse

def main() -> int:
    parser = argparse.ArgumentParser(prog="minnetonkas",
            description="SystemVerilog Assertion generation benchmark for\
                    agents")
    args = parser.parse_args()
    return 0
